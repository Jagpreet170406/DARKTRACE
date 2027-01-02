import hashlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.security import verify_api_key
from app.models.artifact import Artifact  # noqa: F401
from app.models.evidence import Evidence
from app.models.android import AndroidArtifact, AndroidImport  # noqa: F401
from app.routes import android


@pytest.fixture
def android_client(tmp_path, monkeypatch):
    database_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=database_engine,
    )

    Base.metadata.create_all(bind=database_engine)

    evidence_root = tmp_path / "evidence"
    monkeypatch.setattr(android, "EVIDENCE_ROOT", evidence_root)
    monkeypatch.setattr(android, "MAX_UPLOAD_SIZE_BYTES", 1024 * 1024)

    app = FastAPI()
    app.include_router(android.router)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[verify_api_key] = lambda: None

    with TestClient(app) as client:
        yield client, TestingSessionLocal, evidence_root

    Base.metadata.drop_all(bind=database_engine)
    database_engine.dispose()


def create_evidence(session_factory, name="Test Evidence"):
    with session_factory() as db:
        evidence = Evidence(
            evidence_name=name,
            source_tool="Test",
            file_name="evidence.E01",
            file_path="/test/evidence.E01",
            file_hash="test-hash",
        )
        db.add(evidence)
        db.commit()
        db.refresh(evidence)
        return evidence.id


def upload_csv(client, evidence_id, content):
    return client.post(
        "/android/import",
        data={"evidence_id": str(evidence_id)},
        files={
            "csv_file": (
                "android_export.csv",
                content,
                "text/csv",
            )
        },
    )


def test_android_csv_upload_and_artifact_retrieval(android_client):
    client, session_factory, evidence_root = android_client
    evidence_id = create_evidence(session_factory)

    response = upload_csv(
        client,
        evidence_id,
        "Timestamp,Package\n2026-01-01,com.example.app\n"
        "2026-01-02,com.example.test\n",
    )

    assert response.status_code == 201
    result = response.json()

    assert result["evidence_id"] == evidence_id
    assert result["record_count"] == 2
    assert result["source_filename"] == "android_export.csv"
    assert result["source_sha256"]
    assert result["message"] == "Android CSV imported successfully."

    stored_file = evidence_root / result["stored_filename"]
    assert stored_file.is_file()

    artifacts_response = client.get(
        f"/android/imports/{result['id']}/artifacts",
        params={"evidence_id": evidence_id},
    )

    assert artifacts_response.status_code == 200
    artifacts = artifacts_response.json()

    assert artifacts["total"] == 2
    assert artifacts["results"][0]["raw_data"] == {
        "Timestamp": "2026-01-01",
        "Package": "com.example.app",
    }


def test_android_csv_upload_automatically_creates_evidence(android_client):
    client, session_factory, evidence_root = android_client

    csv_content = (
        "Timestamp,Package\n"
        "2026-01-01,com.example.app\n"
        "2026-01-02,com.example.test\n"
    )
    expected_hash = hashlib.sha256(csv_content.encode("utf-8")).hexdigest()

    response = client.post(
        "/android/import",
        files={
            "csv_file": (
                "autopsy_android_export.csv",
                csv_content,
                "text/csv",
            )
        },
    )

    assert response.status_code == 201
    result = response.json()

    assert result["evidence_id"] > 0
    assert result["record_count"] == 2
    assert result["source_filename"] == "autopsy_android_export.csv"
    assert result["source_sha256"] == expected_hash

    stored_file = evidence_root / result["stored_filename"]
    assert stored_file.is_file()

    with session_factory() as db:
        evidence = db.get(Evidence, result["evidence_id"])
        android_import = db.get(AndroidImport, result["id"])

        assert evidence is not None
        assert evidence.evidence_name == "autopsy_android_export.csv"
        assert evidence.source_tool == "Autopsy"
        assert evidence.file_name == "autopsy_android_export.csv"
        assert evidence.file_path == str(stored_file)
        assert evidence.file_hash == expected_hash
        assert evidence.evidence_type == "Autopsy Android"

        assert android_import is not None
        assert android_import.evidence_id == evidence.id
        assert android_import.record_count == 2

        assert db.query(Evidence).count() == 1
        assert db.query(AndroidImport).count() == 1
        assert db.query(AndroidArtifact).count() == 2

def test_android_import_rejects_unknown_evidence(android_client):
    client, _, evidence_root = android_client

    response = upload_csv(
        client,
        999999,
        "Timestamp,Package\n2026-01-01,com.example.app\n",
    )

    assert response.status_code == 404
    assert not evidence_root.exists() or list(evidence_root.iterdir()) == []


def test_android_import_rejects_malformed_csv_and_removes_file(android_client):
    client, session_factory, evidence_root = android_client
    evidence_id = create_evidence(session_factory)

    response = upload_csv(
        client,
        evidence_id,
        "Timestamp,Package\n2026-01-01\n",
    )

    assert response.status_code == 422
    assert not evidence_root.exists() or list(evidence_root.iterdir()) == []

    with session_factory() as db:
        assert db.query(AndroidImport).count() == 0
        assert db.query(AndroidArtifact).count() == 0


def test_android_import_cannot_be_retrieved_through_another_evidence(
    android_client,
):
    client, session_factory, _ = android_client
    evidence_a = create_evidence(session_factory, "Evidence A")
    evidence_b = create_evidence(session_factory, "Evidence B")

    response = upload_csv(
        client,
        evidence_a,
        "Timestamp,Package\n2026-01-01,com.example.app\n",
    )

    assert response.status_code == 201
    import_id = response.json()["id"]

    cross_case_response = client.get(
        f"/android/imports/{import_id}",
        params={"evidence_id": evidence_b},
    )

    assert cross_case_response.status_code == 404


def test_android_artifact_pagination(android_client):
    client, session_factory, _ = android_client
    evidence_id = create_evidence(session_factory)

    response = upload_csv(
        client,
        evidence_id,
        "Timestamp,Package\n"
        "2026-01-01,com.example.one\n"
        "2026-01-02,com.example.two\n"
        "2026-01-03,com.example.three\n",
    )

    assert response.status_code == 201
    import_id = response.json()["id"]

    page_response = client.get(
        f"/android/imports/{import_id}/artifacts",
        params={
            "evidence_id": evidence_id,
            "limit": 2,
            "offset": 1,
        },
    )

    assert page_response.status_code == 200
    page = page_response.json()

    assert page["total"] == 3
    assert len(page["results"]) == 2
    assert page["results"][0]["raw_data"]["Package"] == "com.example.two"
    assert page["results"][1]["raw_data"]["Package"] == "com.example.three"


def test_android_import_rejects_oversized_upload(android_client):
    client, session_factory, evidence_root = android_client
    evidence_id = create_evidence(session_factory)

    response = client.post(
        "/android/import",
        data={"evidence_id": str(evidence_id)},
        files={
            "csv_file": (
                "android_export.csv",
                b"x" * (1024 * 1024 + 1),
                "text/csv",
            )
        },
    )

    assert response.status_code == 413
    assert not evidence_root.exists() or list(evidence_root.iterdir()) == []



def test_android_artifact_type_filter_accepts_supported_values(android_client):
    client, session_factory, _ = android_client
    evidence_id = create_evidence(session_factory)

    response = upload_csv(
        client,
        evidence_id,
        "Timestamp,Package\n2026-01-01,com.example.app\n",
    )

    assert response.status_code == 201
    import_id = response.json()["id"]

    supported_types = [
        "messages",
        "call_logs",
        "contacts",
        "phone",
        "email",
        "unclassified",
    ]

    for artifact_type in supported_types:
        filtered_response = client.get(
            f"/android/imports/{import_id}/artifacts",
            params={
                "evidence_id": evidence_id,
                "artifact_type": artifact_type,
            },
        )

        assert filtered_response.status_code == 200, artifact_type

        result = filtered_response.json()
        if artifact_type == "unclassified":
            assert result["total"] == 1
        else:
            assert result["total"] == 0


def test_android_artifact_type_filter_rejects_unsupported_value(android_client):
    client, session_factory, _ = android_client
    evidence_id = create_evidence(session_factory)

    response = upload_csv(
        client,
        evidence_id,
        "Timestamp,Package\n2026-01-01,com.example.app\n",
    )

    assert response.status_code == 201
    import_id = response.json()["id"]

    filtered_response = client.get(
        f"/android/imports/{import_id}/artifacts",
        params={
            "evidence_id": evidence_id,
            "artifact_type": "unknown_category",
        },
    )

    assert filtered_response.status_code == 400
