import io
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.main import app
from app.core.database import Base, get_db
from app.models.artifact import Artifact
from app.models.evidence import Evidence
import app.routes.ftk as ftk_route


TEST_API_KEY = "darktrace-test-key"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("DARKTRACE_API_KEY", TEST_API_KEY)
    monkeypatch.setattr(ftk_route, "EVIDENCE_ROOT", tmp_path)

    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
    )

    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    test_client = TestClient(app)

    try:
        yield test_client, TestingSessionLocal
    finally:
        test_client.close()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


def auth_headers():
    return {"X-DARKTRACE-API-KEY": TEST_API_KEY}


def valid_csv():
    return (
        "MD5,SHA1,FileNames\n"
        "d41d8cd98f00b204e9800998ecf8427e,"
        "da39a3ee5e6b4b0d3255bfef95601890afd80709,"
        "C:\\Evidence\\file1.txt\n"
        "098f6bcd4621d373cade4e832627b4f6,"
        "a94a8fe5ccb19ba61c4c0873d391e987982fbbd3,"
        "C:\\Evidence\\file2.txt\n"
    )


def triage_csv():
    """Synthetic FTK export containing different extension types."""

    return (
        "MD5,SHA1,FileNames\n"
        "d41d8cd98f00b204e9800998ecf8427e,"
        "da39a3ee5e6b4b0d3255bfef95601890afd80709,"
        "C:\\Evidence\\malware.exe\n"
        "098f6bcd4621d373cade4e832627b4f6,"
        "a94a8fe5ccb19ba61c4c0873d391e987982fbbd3,"
        "C:\\Evidence\\report.docx\n"
        "5d41402abc4b2a76b9719d911017c592,"
        "aaf4c61ddcc5e8a2dabede0f3b482cd9aea9434d,"
        "C:\\Evidence\\unknown.xyz123\n"
        "7d793037a0760186574b0282f2f435e7,"
        "7c211433f02071597741e6ff5a8ea34789abbf43,"
        "C:\\Evidence\\README\n"
        "098f6bcd4621d373cade4e832627b4f6,"
        "a94a8fe5ccb19ba61c4c0873d391e987982fbbd3,"
        "C:\\Evidence\\backup.tar.gz\n"
    )


def upload_csv(client, content, filename="hashes.csv"):
    return client.post(
        "/ftk/import",
        headers=auth_headers(),
        data={
            "evidence_name": "Synthetic FTK Import",
            "source_tool": "FTK Imager",
            "evidence_type": "Hash List",
        },
        files={
            "csv_file": (
                filename,
                io.BytesIO(content.encode("utf-8")),
                "text/csv",
            )
        },
    )


def import_triage_evidence(test_client):
    response = upload_csv(test_client, triage_csv())

    assert response.status_code == 201

    return response.json()["evidence"]["id"]


# ---------------------------------------------------------
# Existing FTK import tests
# ---------------------------------------------------------

def test_missing_api_key_returns_401(client):
    test_client, _ = client

    response = test_client.post(
        "/ftk/import",
        data={"evidence_name": "Test"},
        files={"csv_file": ("test.csv", "MD5,SHA1,FileNames\n")},
    )

    assert response.status_code == 401


def test_successful_ftk_import(client):
    test_client, session_factory = client

    response = upload_csv(test_client, valid_csv())

    assert response.status_code == 201

    result = response.json()

    assert result["imported_artifacts"] == 2
    assert result["evidence"]["evidence_name"] == "Synthetic FTK Import"
    assert "artifacts" not in result["evidence"]
    assert len(result["evidence"]["file_hash"]) == 64

    with session_factory() as db:
        assert db.query(Evidence).count() == 1
        assert db.query(Artifact).count() == 2


def test_get_ftk_artifacts_returns_md5(client):
    test_client, _ = client

    import_response = upload_csv(test_client, valid_csv())
    evidence_id = import_response.json()["evidence"]["id"]

    response = test_client.get(
        f"/ftk/evidence/{evidence_id}/artifacts",
        headers=auth_headers(),
    )

    assert response.status_code == 200

    artifacts = response.json()

    assert len(artifacts) == 2
    assert artifacts[0]["md5"] == "d41d8cd98f00b204e9800998ecf8427e"
    assert artifacts[1]["md5"] == "098f6bcd4621d373cade4e832627b4f6"
    assert "sha1" not in artifacts[0]


def test_get_ftk_artifacts_supports_pagination(client):
    test_client, _ = client

    import_response = upload_csv(test_client, valid_csv())
    evidence_id = import_response.json()["evidence"]["id"]

    first_page = test_client.get(
        f"/ftk/evidence/{evidence_id}/artifacts",
        headers=auth_headers(),
        params={"limit": 1, "offset": 0},
    )

    second_page = test_client.get(
        f"/ftk/evidence/{evidence_id}/artifacts",
        headers=auth_headers(),
        params={"limit": 1, "offset": 1},
    )

    assert first_page.status_code == 200
    assert second_page.status_code == 200

    assert len(first_page.json()) == 1
    assert len(second_page.json()) == 1

    assert (
        first_page.json()[0]["source_row_number"]
        < second_page.json()[0]["source_row_number"]
    )


def test_get_ftk_artifacts_returns_404_for_missing_evidence(client):
    test_client, _ = client

    response = test_client.get(
        "/ftk/evidence/9999/artifacts",
        headers=auth_headers(),
    )

    assert response.status_code == 404


def test_get_ftk_artifacts_requires_api_key(client):
    test_client, _ = client

    response = test_client.get(
        "/ftk/evidence/1/artifacts",
    )

    assert response.status_code == 401


def test_invalid_csv_row_is_rejected_without_partial_import(client):
    test_client, session_factory = client

    invalid_csv = (
        "MD5,SHA1,FileNames\n"
        "invalid-md5,invalid-sha1,C:\\Evidence\\bad.txt\n"
    )

    response = upload_csv(test_client, invalid_csv)

    assert response.status_code == 422
    assert "errors" in response.json()["detail"]

    with session_factory() as db:
        assert db.query(Evidence).count() == 0
        assert db.query(Artifact).count() == 0


def test_missing_required_header_is_rejected(client):
    test_client, session_factory = client

    response = upload_csv(
        test_client,
        "MD5,SHA1\n"
        "d41d8cd98f00b204e9800998ecf8427e,"
        "da39a3ee5e6b4b0d3255bfef95601890afd80709\n",
    )

    assert response.status_code == 422

    with session_factory() as db:
        assert db.query(Evidence).count() == 0
        assert db.query(Artifact).count() == 0


def test_empty_artifact_csv_is_rejected(client):
    test_client, session_factory = client

    response = upload_csv(
        test_client,
        "MD5,SHA1,FileNames\n",
    )

    assert response.status_code == 422

    with session_factory() as db:
        assert db.query(Evidence).count() == 0
        assert db.query(Artifact).count() == 0


def test_oversized_ftk_csv_is_rejected_and_cleaned_up(
    client,
    monkeypatch,
):
    test_client, session_factory = client

    monkeypatch.setattr(ftk_route, "MAX_UPLOAD_SIZE_BYTES", 10)

    response = upload_csv(
        test_client,
        "MD5,SHA1,FileNames\n"
        "d41d8cd98f00b204e9800998ecf8427e,"
        "da39a3ee5e6b4b0d3255bfef95601890afd80709,"
        "C:\\Evidence\\file1.txt\n",
    )

    assert response.status_code == 413
    assert "maximum allowed size" in response.json()["detail"]

    with session_factory() as db:
        assert db.query(Evidence).count() == 0
        assert db.query(Artifact).count() == 0

    assert list(ftk_route.EVIDENCE_ROOT.iterdir()) == []


# ---------------------------------------------------------
# FTK triage summary tests
# ---------------------------------------------------------

def test_triage_summary_returns_category_counts(client):
    test_client, _ = client

    evidence_id = import_triage_evidence(test_client)

    response = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage/summary",
        headers=auth_headers(),
    )

    assert response.status_code == 200

    result = response.json()

    assert result["evidence_id"] == evidence_id
    assert result["total_artifacts"] == 5

    assert result["category_counts"]["executable"] == 1
    assert result["category_counts"]["document"] == 1
    assert result["category_counts"]["unknown"] == 1
    assert result["category_counts"]["extensionless"] == 1
    assert result["category_counts"]["archive"] == 1


def test_triage_summary_returns_extension_status_counts(client):
    test_client, _ = client

    evidence_id = import_triage_evidence(test_client)

    response = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage/summary",
        headers=auth_headers(),
    )

    assert response.status_code == 200

    result = response.json()

    assert result["extension_status_counts"]["known"] == 3
    assert result["extension_status_counts"]["unknown"] == 1
    assert result["extension_status_counts"]["no_extension"] == 1


def test_triage_summary_returns_recommendation_counts(client):
    test_client, _ = client

    evidence_id = import_triage_evidence(test_client)

    response = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage/summary",
        headers=auth_headers(),
    )

    assert response.status_code == 200

    result = response.json()

    assert result["recommendation_counts"]["High"] == 1
    assert result["recommendation_counts"]["Medium"] == 2
    assert result["recommendation_counts"]["Review"] == 2


def test_triage_summary_returns_extension_counts(client):
    test_client, _ = client

    evidence_id = import_triage_evidence(test_client)

    response = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage/summary",
        headers=auth_headers(),
    )

    assert response.status_code == 200

    extensions = response.json()["extension_counts"]

    assert extensions["exe"] == 1
    assert extensions["docx"] == 1
    assert extensions["xyz123"] == 1
    assert extensions["(no extension)"] == 1
    assert ".tar.gz" in extensions


def test_triage_summary_returns_404_for_missing_evidence(client):
    test_client, _ = client

    response = test_client.get(
        "/ftk/evidence/9999/triage/summary",
        headers=auth_headers(),
    )

    assert response.status_code == 404


def test_triage_summary_requires_api_key(client):
    test_client, _ = client

    response = test_client.get(
        "/ftk/evidence/1/triage/summary",
    )

    assert response.status_code == 401


# ---------------------------------------------------------
# FTK triage result tests
# ---------------------------------------------------------

def test_triage_results_return_file_classifications(client):
    test_client, _ = client

    evidence_id = import_triage_evidence(test_client)

    response = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage",
        headers=auth_headers(),
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total"] == 5
    assert len(result["results"]) == 5

    first = result["results"][0]

    assert first["filename"] == "malware.exe"
    assert first["extension"] == "exe"
    assert first["extension_status"] == "known"
    assert first["category"] == "executable"
    assert first["recommendation"] == "High"


def test_triage_results_include_recorded_md5_and_sha1(client):
    test_client, _ = client

    evidence_id = import_triage_evidence(test_client)

    response = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage",
        headers=auth_headers(),
    )

    assert response.status_code == 200

    first = response.json()["results"][0]

    assert first["md5"] == "d41d8cd98f00b204e9800998ecf8427e"
    assert first["sha1"] == "da39a3ee5e6b4b0d3255bfef95601890afd80709"


def test_triage_results_include_original_ftk_path(client):
    test_client, _ = client

    evidence_id = import_triage_evidence(test_client)

    response = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage",
        headers=auth_headers(),
    )

    assert response.status_code == 200

    first = response.json()["results"][0]

    assert first["file_path"] == r"C:\Evidence\malware.exe"


def test_triage_results_include_alternative_categories(client):
    test_client, _ = client

    evidence_id = upload_csv(
        test_client,
        (
            "MD5,SHA1,FileNames\n"
            "d41d8cd98f00b204e9800998ecf8427e,"
            "da39a3ee5e6b4b0d3255bfef95601890afd80709,"
            "C:\\Evidence\\application.apk\n"
        ),
    ).json()["evidence"]["id"]

    response = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage",
        headers=auth_headers(),
    )

    assert response.status_code == 200

    result = response.json()["results"][0]

    assert result["category"] == "executable"
    assert "archive" in result["alternative_categories"]


def test_triage_results_support_pagination(client):
    test_client, _ = client

    evidence_id = import_triage_evidence(test_client)

    first_page = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage",
        headers=auth_headers(),
        params={"limit": 2, "offset": 0},
    )

    second_page = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage",
        headers=auth_headers(),
        params={"limit": 2, "offset": 2},
    )

    assert first_page.status_code == 200
    assert second_page.status_code == 200

    assert first_page.json()["total"] == 5
    assert len(first_page.json()["results"]) == 2
    assert len(second_page.json()["results"]) == 2

    assert (
        first_page.json()["results"][0]["source_row_number"]
        < second_page.json()["results"][0]["source_row_number"]
    )


def test_triage_results_filter_by_category(client):
    test_client, _ = client

    evidence_id = import_triage_evidence(test_client)

    response = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage",
        headers=auth_headers(),
        params={"category": "executable"},
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total"] == 1
    assert result["results"][0]["category"] == "executable"


def test_triage_results_filter_by_extension_status(client):
    test_client, _ = client

    evidence_id = import_triage_evidence(test_client)

    response = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage",
        headers=auth_headers(),
        params={"extension_status": "unknown"},
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total"] == 1
    assert result["results"][0]["extension_status"] == "unknown"


def test_triage_results_filter_by_recommendation(client):
    test_client, _ = client

    evidence_id = import_triage_evidence(test_client)

    response = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage",
        headers=auth_headers(),
        params={"recommendation": "High"},
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total"] == 1
    assert result["results"][0]["recommendation"] == "High"


def test_triage_results_support_search(client):
    test_client, _ = client

    evidence_id = import_triage_evidence(test_client)

    response = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage",
        headers=auth_headers(),
        params={"search": "malware.exe"},
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total"] == 1
    assert result["results"][0]["filename"] == "malware.exe"


def test_triage_results_search_supports_hashes(client):
    test_client, _ = client

    evidence_id = import_triage_evidence(test_client)

    response = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage",
        headers=auth_headers(),
        params={"search": "d41d8cd98f00b204e9800998ecf8427e"},
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total"] == 1
    assert result["results"][0]["filename"] == "malware.exe"


def test_triage_results_combine_filters(client):
    test_client, _ = client

    evidence_id = import_triage_evidence(test_client)

    response = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage",
        headers=auth_headers(),
        params={
            "category": "executable",
            "recommendation": "High",
            "search": "malware",
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total"] == 1
    assert result["results"][0]["filename"] == "malware.exe"


def test_triage_results_filter_before_pagination(client):
    test_client, _ = client

    evidence_id = import_triage_evidence(test_client)

    response = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage",
        headers=auth_headers(),
        params={
            "category": "document",
            "limit": 1,
            "offset": 0,
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total"] == 1
    assert len(result["results"]) == 1
    assert result["results"][0]["filename"] == "report.docx"


def test_triage_results_return_404_for_missing_evidence(client):
    test_client, _ = client

    response = test_client.get(
        "/ftk/evidence/9999/triage",
        headers=auth_headers(),
    )

    assert response.status_code == 404


def test_triage_results_require_api_key(client):
    test_client, _ = client

    response = test_client.get(
        "/ftk/evidence/1/triage",
    )

    assert response.status_code == 401


def test_triage_results_preserve_unknown_and_extensionless_files(client):
    test_client, _ = client

    evidence_id = import_triage_evidence(test_client)

    response = test_client.get(
        f"/ftk/evidence/{evidence_id}/triage",
        headers=auth_headers(),
    )

    assert response.status_code == 200

    results = response.json()["results"]

    unknown = next(
        item for item in results
        if item["filename"] == "unknown.xyz123"
    )

    extensionless = next(
        item for item in results
        if item["filename"] == "README"
    )

    assert unknown["extension_status"] == "unknown"
    assert unknown["recommendation"] == "Review"

    assert extensionless["extension_status"] == "no_extension"
    assert extensionless["recommendation"] == "Review"


# ---------------------------------------------------------
# FTK evidence isolation tests
# ---------------------------------------------------------

def test_ftk_artifacts_and_triage_are_isolated_by_evidence(client):
    test_client, _ = client

    evidence_a_csv = (
        "MD5,SHA1,FileNames\n"
        "d41d8cd98f00b204e9800998ecf8427e,"
        "da39a3ee5e6b4b0d3255bfef95601890afd80709,"
        "C:\\EvidenceA\\evidence_A.exe\n"
    )

    evidence_b_csv = (
        "MD5,SHA1,FileNames\n"
        "098f6bcd4621d373cade4e832627b4f6,"
        "a94a8fe5ccb19ba61c4c0873d391e987982fbbd3,"
        "C:\\EvidenceB\\evidence_B.docx\n"
    )

    import_a = upload_csv(test_client, evidence_a_csv)
    import_b = upload_csv(test_client, evidence_b_csv)

    assert import_a.status_code == 201
    assert import_b.status_code == 201

    evidence_a_id = import_a.json()["evidence"]["id"]
    evidence_b_id = import_b.json()["evidence"]["id"]

    assert evidence_a_id != evidence_b_id

    artifacts_a = test_client.get(
        f"/ftk/evidence/{evidence_a_id}/artifacts",
        headers=auth_headers(),
    )

    artifacts_b = test_client.get(
        f"/ftk/evidence/{evidence_b_id}/artifacts",
        headers=auth_headers(),
    )

    triage_a = test_client.get(
        f"/ftk/evidence/{evidence_a_id}/triage",
        headers=auth_headers(),
    )

    triage_b = test_client.get(
        f"/ftk/evidence/{evidence_b_id}/triage",
        headers=auth_headers(),
    )

    assert artifacts_a.status_code == 200
    assert artifacts_b.status_code == 200
    assert triage_a.status_code == 200
    assert triage_b.status_code == 200

    assert len(artifacts_a.json()) == 1
    assert len(artifacts_b.json()) == 1

    assert artifacts_a.json()[0]["file_path"] == (
        r"C:\EvidenceA\evidence_A.exe"
    )
    assert artifacts_b.json()[0]["file_path"] == (
        r"C:\EvidenceB\evidence_B.docx"
    )

    triage_a_results = triage_a.json()["results"]
    triage_b_results = triage_b.json()["results"]

    assert len(triage_a_results) == 1
    assert len(triage_b_results) == 1

    assert triage_a_results[0]["filename"] == "evidence_A.exe"
    assert triage_b_results[0]["filename"] == "evidence_B.docx"

    assert all(
        "evidence_B" not in item["file_path"]
        for item in artifacts_a.json()
    )
    assert all(
        "evidence_A" not in item["file_path"]
        for item in artifacts_b.json()
    )

    assert all(
        item["filename"] != "evidence_B.docx"
        for item in triage_a_results
    )
    assert all(
        item["filename"] != "evidence_A.exe"
        for item in triage_b_results
    )
