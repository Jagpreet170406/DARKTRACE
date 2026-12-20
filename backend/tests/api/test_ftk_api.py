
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


def test_oversized_ftk_csv_is_rejected_and_cleaned_up(client, monkeypatch):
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
