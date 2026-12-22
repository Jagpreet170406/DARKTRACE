
import io
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.main import app
import app.routes.magika as magika_route


TEST_API_KEY = "darktrace-test-key"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DARKTRACE_API_KEY", TEST_API_KEY)


    test_client = TestClient(app)

    try:
        yield test_client
    finally:
        test_client.close()
        app.dependency_overrides.clear()


def auth_headers():
    return {"X-DARKTRACE-API-KEY": TEST_API_KEY}


def test_missing_api_key_returns_401(client):
    response = client.post(
        "/magika/analyze",
        files={
            "files": (
                "test.txt",
                io.BytesIO(b"synthetic test content"),
                "text/plain",
            )
        },
    )

    assert response.status_code == 401


def test_oversized_file_returns_413(client, monkeypatch):
    monkeypatch.setattr(
        magika_route,
        "MAX_UPLOAD_SIZE_BYTES",
        10,
    )

    response = client.post(
        "/magika/analyze",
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


def test_multiple_files_are_processed(client, monkeypatch):
    def fake_analyse_file(file_stream, filename, max_bytes):
        return {
            "filename": filename,
            "status": "success",
            "detected_type": "Synthetic test file",
            "detected_label": "test",
            "mime_type": "text/plain",
            "group": "text",
            "valid_extensions": ["txt"],
            "actual_extension": "txt",
            "extension_matches": True,
            "mismatch": False,
            "confidence": 0.99,
        }

    monkeypatch.setattr(
        magika_route,
        "analyse_file",
        fake_analyse_file,
    )

    response = client.post(
        "/magika/analyze",
        headers=auth_headers(),
        files=[
            ("files", ("first.txt", io.BytesIO(b"first"), "text/plain")),
            ("files", ("second.txt", io.BytesIO(b"second"), "text/plain")),
        ],
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_files"] == 2
    assert len(result["results"]) == 2
    assert result["results"][0]["filename"] == "first.txt"
    assert result["results"][1]["filename"] == "second.txt"


def test_analysis_error_is_reported_without_crashing(client, monkeypatch):
    def fake_analyse_file(file_stream, filename, max_bytes):
        raise RuntimeError("Synthetic analysis failure")

    monkeypatch.setattr(
        magika_route,
        "analyse_file",
        fake_analyse_file,
    )

    response = client.post(
        "/magika/analyze",
        headers=auth_headers(),
        files={
            "files": (
                "failure.txt",
                io.BytesIO(b"synthetic content"),
                "text/plain",
            )
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total_files"] == 1
    assert result["results"][0]["status"] == "error"
    assert result["results"][0]["error"] == "File analysis failed."
