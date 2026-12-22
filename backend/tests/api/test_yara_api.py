
import io
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.main import app
import app.routes.yara as yara_route
import app.services.yara.rule_manager as rule_manager


TEST_API_KEY = "darktrace-test-key"

VALID_RULE = """
rule DARKTRACE_API_Test
{
    meta:
        description = "Synthetic API test rule"
        severity = "low"

    strings:
        $marker = "DARKTRACE_SYNTHETIC_TEST"

    condition:
        $marker
}
"""


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DARKTRACE_API_KEY", TEST_API_KEY)

    test_client = TestClient(app)

    try:
        yield test_client
    finally:
        test_client.close()
        app.dependency_overrides.clear()


@pytest.fixture
def isolated_rules(tmp_path, monkeypatch):
    rules_directory = tmp_path / "rules"
    monkeypatch.setattr(
        rule_manager,
        "YARA_RULES_ROOT",
        rules_directory,
    )
    return rules_directory


def auth_headers():
    return {"X-DARKTRACE-API-KEY": TEST_API_KEY}


def test_missing_api_key_returns_401(client):
    response = client.get("/yara/rules")

    assert response.status_code == 401


def test_invalid_api_key_returns_401(client):
    response = client.get(
        "/yara/rules",
        headers={"X-DARKTRACE-API-KEY": "incorrect-test-key"},
    )

    assert response.status_code == 401


def test_yara_health_returns_engine_information(client, isolated_rules):
    response = client.get(
        "/yara/health",
        headers=auth_headers(),
    )

    assert response.status_code == 200

    result = response.json()

    assert result["status"] == "available"
    assert result["engine"] == "yara-python"
    assert result["version"]
    assert result["rules_available"] == 0


def test_list_rules_returns_saved_rules(client, isolated_rules):
    rule_manager.save_rule(
        "api_test.yar",
        VALID_RULE,
    )

    response = client.get(
        "/yara/rules",
        headers=auth_headers(),
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_rules"] == 1
    assert result["rules"][0]["filename"] == "api_test.yar"


def test_upload_valid_rule_saves_it_locally(client, isolated_rules):
    response = client.post(
        "/yara/rules",
        headers=auth_headers(),
        files={
            "file": (
                "uploaded_test.yar",
                io.BytesIO(VALID_RULE.encode("utf-8")),
                "text/plain",
            )
        },
    )

    assert response.status_code == 201

    result = response.json()

    assert result["status"] == "saved"
    assert result["filename"] == "uploaded_test.yar"
    assert (isolated_rules / "uploaded_test.yar").is_file()


def test_upload_invalid_rule_returns_400(client, isolated_rules):
    invalid_rule = "this is not valid YARA syntax"

    response = client.post(
        "/yara/rules",
        headers=auth_headers(),
        files={
            "file": (
                "invalid.yar",
                io.BytesIO(invalid_rule.encode("utf-8")),
                "text/plain",
            )
        },
    )

    assert response.status_code == 400
    assert not (isolated_rules / "invalid.yar").exists()


def test_upload_unsupported_rule_extension_returns_400(client, isolated_rules):
    response = client.post(
        "/yara/rules",
        headers=auth_headers(),
        files={
            "file": (
                "invalid.txt",
                io.BytesIO(VALID_RULE.encode("utf-8")),
                "text/plain",
            )
        },
    )

    assert response.status_code == 400


def test_duplicate_rule_upload_returns_409(client, isolated_rules):
    rule_manager.save_rule(
        "duplicate.yar",
        VALID_RULE,
    )

    response = client.post(
        "/yara/rules",
        headers=auth_headers(),
        files={
            "file": (
                "duplicate.yar",
                io.BytesIO(VALID_RULE.encode("utf-8")),
                "text/plain",
            )
        },
    )

    assert response.status_code == 409


def test_oversized_rule_upload_returns_413(client, isolated_rules, monkeypatch):
    monkeypatch.setattr(
        yara_route,
        "MAX_RULE_SIZE_BYTES",
        10,
    )

    response = client.post(
        "/yara/rules",
        headers=auth_headers(),
        files={
            "file": (
                "large.yar",
                io.BytesIO(b"A" * 20),
                "text/plain",
            )
        },
    )

    assert response.status_code == 413


def test_scan_uploaded_file_returns_scan_result(
    client,
    isolated_rules,
    monkeypatch,
):
    observed_paths = []

    def fake_scan_file(file_path):
        path = Path(file_path)
        observed_paths.append(path)

        assert path.is_file()
        assert path.read_bytes() == b"DARKTRACE synthetic scan content"

        return {
            "filename": path.name,
            "status": "success",
            "scan_result": "match",
            "match_count": 1,
            "matches": [
                {
                    "rule": "DARKTRACE_API_Test",
                    "namespace": "default",
                    "tags": [],
                    "metadata": {"severity": "low"},
                    "matched_strings": [],
                }
            ],
            "interpretation": (
                "YARA matches are investigative indicators, "
                "not proof that a file is malicious."
            ),
        }

    monkeypatch.setattr(
        yara_route,
        "scan_file",
        fake_scan_file,
    )

    response = client.post(
        "/yara/scan",
        headers=auth_headers(),
        files={
            "files": (
                "synthetic.txt",
                io.BytesIO(b"DARKTRACE synthetic scan content"),
                "text/plain",
            )
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_files"] == 1
    assert result["results"][0]["filename"] == "synthetic.txt"
    assert result["results"][0]["scan_result"] == "match"
    assert len(observed_paths) == 1
    assert not observed_paths[0].exists()


def test_multiple_files_are_scanned(client, isolated_rules, monkeypatch):
    scanned_filenames = []

    def fake_scan_file(file_path):
        scanned_filenames.append(Path(file_path).read_bytes())

        return {
            "filename": Path(file_path).name,
            "status": "success",
            "scan_result": "no_match",
            "match_count": 0,
            "matches": [],
            "interpretation": "No matching rules were found.",
        }

    monkeypatch.setattr(
        yara_route,
        "scan_file",
        fake_scan_file,
    )

    response = client.post(
        "/yara/scan",
        headers=auth_headers(),
        files=[
            ("files", ("first.txt", io.BytesIO(b"first synthetic file"), "text/plain")),
            ("files", ("second.txt", io.BytesIO(b"second synthetic file"), "text/plain")),
        ],
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_files"] == 2
    assert len(result["results"]) == 2
    assert scanned_filenames == [
        b"first synthetic file",
        b"second synthetic file",
    ]


def test_scan_failure_returns_safe_error(client, isolated_rules, monkeypatch):
    def fail_scan(file_path):
        raise RuntimeError("Synthetic internal failure with sensitive details")

    monkeypatch.setattr(
        yara_route,
        "scan_file",
        fail_scan,
    )

    response = client.post(
        "/yara/scan",
        headers=auth_headers(),
        files={
            "files": (
                "failure.txt",
                io.BytesIO(b"synthetic test content"),
                "text/plain",
            )
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_files"] == 1
    assert result["results"][0]["filename"] == "failure.txt"
    assert result["results"][0]["status"] == "error"
    assert result["results"][0]["error"] == "YARA scan failed."
    assert "Synthetic internal failure" not in response.text


def test_oversized_scan_upload_returns_413(client, isolated_rules, monkeypatch):
    monkeypatch.setattr(
        yara_route,
        "MAX_UPLOAD_SIZE_BYTES",
        10,
    )

    response = client.post(
        "/yara/scan",
        headers=auth_headers(),
        files={
            "files": (
                "large.txt",
                io.BytesIO(b"A" * 20),
                "text/plain",
            )
        },
    )

    assert response.status_code == 413
    assert "maximum upload size" in response.json()["detail"]


def test_scan_result_does_not_expose_uploaded_content(
    client,
    isolated_rules,
    monkeypatch,
):
    secret_test_content = b"SYNTHETIC_PRIVATE_TEST_CONTENT"

    def fake_scan_file(file_path):
        return {
            "filename": Path(file_path).name,
            "status": "success",
            "scan_result": "no_match",
            "match_count": 0,
            "matches": [],
        }

    monkeypatch.setattr(
        yara_route,
        "scan_file",
        fake_scan_file,
    )

    response = client.post(
        "/yara/scan",
        headers=auth_headers(),
        files={
            "files": (
                "private.txt",
                io.BytesIO(secret_test_content),
                "text/plain",
            )
        },
    )

    assert response.status_code == 200
    assert secret_test_content.decode("utf-8") not in response.text
