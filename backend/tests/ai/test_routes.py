import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.database import Base, get_db
from app.models.android import AndroidArtifact, AndroidImport
from app.models.artifact import Artifact
from app.models.evidence import Evidence
from app.models.investigation import Investigation
from app.models.investigation_evidence import InvestigationEvidence
from app.models.macb import MACBArtifact, MACBFinding, MACBImport
from app.models.registry_artifact import RegistryArtifact
from app.routes.ai import router as ai_router


TEST_API_KEY = "darktrace-test-key"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DARKTRACE_API_KEY", TEST_API_KEY)

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    test_app = FastAPI()
    test_app.include_router(ai_router)
    test_app.dependency_overrides[get_db] = override_get_db

    test_client = TestClient(test_app)

    try:
        yield test_client, TestingSessionLocal
    finally:
        test_client.close()
        test_app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def auth_headers():
    return {"X-DARKTRACE-API-KEY": TEST_API_KEY}


def create_evidence(session_factory, name="test-evidence.txt"):
    db = session_factory()
    try:
        evidence = Evidence(
            evidence_name=name,
            source_tool="Test",
            file_name=name,
            file_path=f"/evidence/{name}",
            evidence_type="File",
        )
        db.add(evidence)
        db.commit()
        db.refresh(evidence)
        return evidence.id
    finally:
        db.close()


def create_investigation(session_factory, name="Test investigation"):
    db = session_factory()
    try:
        investigation = Investigation(
            name=name,
            description="AI route test",
        )
        db.add(investigation)
        db.commit()
        db.refresh(investigation)
        return investigation.id
    finally:
        db.close()


def create_assignment(
    session_factory,
    investigation_id,
    evidence_id,
    index_status="assigned_not_indexed",
    document_count=0,
):
    db = session_factory()
    try:
        assignment = InvestigationEvidence(
            investigation_id=investigation_id,
            evidence_id=evidence_id,
            index_status=index_status,
            document_count=document_count,
        )
        db.add(assignment)
        db.commit()
        db.refresh(assignment)
        assignment_id = assignment.id
        return assignment_id
    finally:
        db.close()


def get_assignment(session_factory, assignment_id):
    db = session_factory()
    try:
        assignment = (
            db.query(InvestigationEvidence)
            .filter(InvestigationEvidence.id == assignment_id)
            .first()
        )
        return {
            "index_status": assignment.index_status,
            "document_count": assignment.document_count,
            "indexed_at": assignment.indexed_at,
            "index_error": assignment.index_error,
        }
    finally:
        db.close()


def test_ai_health_requires_api_key(client):
    test_client, _ = client

    response = test_client.get("/ai/health")

    assert response.status_code == 401


def test_ai_health_reports_available_models(client):
    test_client, _ = client

    fake_models = {
        "models": [
            {"name": "qwen3:4b-instruct-2507-q4_K_M"},
            {"name": "qwen3-embedding:0.6b"},
        ]
    }

    with patch(
        "app.routes.ai.check_ollama",
        return_value=fake_models,
    ):
        response = test_client.get(
            "/ai/health",
            headers=auth_headers(),
        )

    assert response.status_code == 200
    body = response.json()

    assert body["status"] == "available"
    assert body["ollama_connected"] is True
    assert body["llm_model_available"] is True
    assert body["embedding_model_available"] is True
    assert "OLLAMA_BASE_URL" not in body


def test_ai_health_reports_missing_model(client):
    test_client, _ = client

    with patch(
        "app.routes.ai.check_ollama",
        return_value={"models": [{"name": "unrelated-model"}]},
    ):
        response = test_client.get(
            "/ai/health",
            headers=auth_headers(),
        )

    assert response.status_code == 200
    body = response.json()

    assert body["status"] == "unavailable"
    assert body["ollama_connected"] is True
    assert body["llm_model_available"] is False
    assert body["embedding_model_available"] is False


def test_ai_health_handles_ollama_unavailable(client):
    test_client, _ = client

    with patch(
        "app.routes.ai.check_ollama",
        side_effect=Exception("internal connection details"),
    ):
        response = test_client.get(
            "/ai/health",
            headers=auth_headers(),
        )

    assert response.status_code == 500


def test_index_requires_api_key(client):
    test_client, _ = client

    response = test_client.post(
        "/ai/investigations/test-id/evidence/1/index",
    )

    assert response.status_code == 401


def test_index_success(client):
    test_client, session_factory = client

    investigation_id = create_investigation(session_factory)
    evidence_id = create_evidence(session_factory)
    assignment_id = create_assignment(
        session_factory,
        investigation_id,
        evidence_id,
    )

    with patch(
        "app.routes.ai.index_evidence_documents",
        return_value=3,
    ) as mocked_index:
        response = test_client.post(
            f"/ai/investigations/{investigation_id}/evidence/{evidence_id}/index",
            headers=auth_headers(),
        )

    assert response.status_code == 200

    body = response.json()
    assert body["assignment_id"] == assignment_id
    assert body["investigation_id"] == investigation_id
    assert body["evidence_id"] == evidence_id
    assert body["index_status"] == "indexed"
    assert body["document_count"] == 3
    assert body["indexed_at"] is not None
    assert body["index_error"] is None

    mocked_index.assert_called_once()

    stored = get_assignment(session_factory, assignment_id)
    assert stored["index_status"] == "indexed"
    assert stored["document_count"] == 3
    assert stored["indexed_at"] is not None


def test_index_rejects_unassigned_evidence(client):
    test_client, session_factory = client

    investigation_id = create_investigation(session_factory)
    evidence_id = create_evidence(session_factory)

    with patch(
        "app.routes.ai.index_evidence_documents",
    ) as mocked_index:
        response = test_client.post(
            f"/ai/investigations/{investigation_id}/evidence/{evidence_id}/index",
            headers=auth_headers(),
        )

    assert response.status_code == 404
    mocked_index.assert_not_called()


def test_index_rejects_unknown_investigation(client):
    test_client, session_factory = client
    evidence_id = create_evidence(session_factory)

    response = test_client.post(
        f"/ai/investigations/unknown-investigation/evidence/{evidence_id}/index",
        headers=auth_headers(),
    )

    assert response.status_code == 404


def test_index_rejects_already_indexed_assignment(client):
    test_client, session_factory = client

    investigation_id = create_investigation(session_factory)
    evidence_id = create_evidence(session_factory)
    assignment_id = create_assignment(
        session_factory,
        investigation_id,
        evidence_id,
        index_status="indexed",
        document_count=3,
    )

    with patch(
        "app.routes.ai.index_evidence_documents",
    ) as mocked_index:
        response = test_client.post(
            f"/ai/investigations/{investigation_id}/evidence/{evidence_id}/index",
            headers=auth_headers(),
        )

    assert response.status_code == 409
    mocked_index.assert_not_called()

    stored = get_assignment(session_factory, assignment_id)
    assert stored["index_status"] == "indexed"
    assert stored["document_count"] == 3


def test_index_rejects_concurrent_indexing_state(client):
    test_client, session_factory = client

    investigation_id = create_investigation(session_factory)
    evidence_id = create_evidence(session_factory)
    assignment_id = create_assignment(
        session_factory,
        investigation_id,
        evidence_id,
        index_status="indexing",
    )

    with patch(
        "app.routes.ai.index_evidence_documents",
    ) as mocked_index:
        response = test_client.post(
            f"/ai/investigations/{investigation_id}/evidence/{evidence_id}/index",
            headers=auth_headers(),
        )

    assert response.status_code == 409
    mocked_index.assert_not_called()

    stored = get_assignment(session_factory, assignment_id)
    assert stored["index_status"] == "indexing"


def test_index_failure_records_safe_error_and_allows_retry(client):
    test_client, session_factory = client

    investigation_id = create_investigation(session_factory)
    evidence_id = create_evidence(session_factory)
    assignment_id = create_assignment(
        session_factory,
        investigation_id,
        evidence_id,
    )

    with patch(
        "app.routes.ai.index_evidence_documents",
        side_effect=RuntimeError("private internal exception"),
    ):
        response = test_client.post(
            f"/ai/investigations/{investigation_id}/evidence/{evidence_id}/index",
            headers=auth_headers(),
        )

    assert response.status_code == 200

    body = response.json()
    assert body["index_status"] == "indexing_failed"
    assert body["document_count"] == 0
    assert body["indexed_at"] is None
    assert "private internal exception" not in body["index_error"]

    stored = get_assignment(session_factory, assignment_id)
    assert stored["index_status"] == "indexing_failed"
    assert stored["document_count"] == 0
    assert stored["indexed_at"] is None

    with patch(
        "app.routes.ai.index_evidence_documents",
        return_value=2,
    ):
        retry = test_client.post(
            f"/ai/investigations/{investigation_id}/evidence/{evidence_id}/index",
            headers=auth_headers(),
        )

    assert retry.status_code == 200
    assert retry.json()["index_status"] == "indexed"
    assert retry.json()["document_count"] == 2


def test_index_final_commit_failure_cleans_up_vectors(client):
    test_client, session_factory = client

    investigation_id = create_investigation(session_factory)
    evidence_id = create_evidence(session_factory)
    assignment_id = create_assignment(
        session_factory,
        investigation_id,
        evidence_id,
    )

    original_commit = Session.commit
    commit_counts = {}

    def fail_second_commit(db):
        session_key = id(db)
        commit_counts[session_key] = commit_counts.get(session_key, 0) + 1

        if commit_counts[session_key] == 2:
            raise RuntimeError("simulated final database commit failure")

        return original_commit(db)

    with (
        patch.object(Session, "commit", new=fail_second_commit),
        patch(
            "app.routes.ai.index_evidence_documents",
            return_value=3,
        ) as mocked_index,
        patch(
            "app.routes.ai.delete_evidence_documents",
        ) as mocked_cleanup,
    ):
        response = test_client.post(
            f"/ai/investigations/{investigation_id}/evidence/{evidence_id}/index",
            headers=auth_headers(),
        )

    assert response.status_code == 200

    body = response.json()
    assert body["index_status"] == "indexing_failed"
    assert body["document_count"] == 0
    assert body["indexed_at"] is None
    assert "simulated final database commit failure" not in body["index_error"]

    mocked_index.assert_called_once()
    mocked_cleanup.assert_called_once_with(
        investigation_id,
        evidence_id,
    )

    stored = get_assignment(session_factory, assignment_id)
    assert stored["index_status"] == "indexing_failed"
    assert stored["document_count"] == 0
    assert stored["indexed_at"] is None

def test_index_rejects_zero_documents(client):
    test_client, session_factory = client

    investigation_id = create_investigation(session_factory)
    evidence_id = create_evidence(session_factory)
    assignment_id = create_assignment(
        session_factory,
        investigation_id,
        evidence_id,
    )

    with patch(
        "app.routes.ai.index_evidence_documents",
        return_value=0,
    ):
        response = test_client.post(
            f"/ai/investigations/{investigation_id}/evidence/{evidence_id}/index",
            headers=auth_headers(),
        )

    assert response.status_code == 200
    assert response.json()["index_status"] == "indexing_failed"

    stored = get_assignment(session_factory, assignment_id)
    assert stored["index_status"] == "indexing_failed"


def test_ask_requires_api_key(client):
    test_client, _ = client

    response = test_client.post(
        "/ai/ask",
        json={
            "investigation_id": "test-id",
            "question": "What happened?",
        },
    )

    assert response.status_code == 401


def test_ask_rejects_unknown_investigation(client):
    test_client, _ = client

    response = test_client.post(
        "/ai/ask",
        headers=auth_headers(),
        json={
            "investigation_id": "unknown-investigation",
            "question": "What happened?",
        },
    )

    assert response.status_code == 404


def test_ask_rejects_investigation_without_indexed_evidence(client):
    test_client, session_factory = client

    investigation_id = create_investigation(session_factory)

    with patch(
        "app.routes.ai.ask_question",
    ) as mocked_ask:
        response = test_client.post(
            "/ai/ask",
            headers=auth_headers(),
            json={
                "investigation_id": investigation_id,
                "question": "What happened?",
            },
        )

    assert response.status_code == 409
    mocked_ask.assert_not_called()


def test_ask_uses_investigation_uuid_and_returns_citations(client):
    test_client, session_factory = client

    investigation_id = create_investigation(session_factory)
    evidence_id = create_evidence(session_factory)

    create_assignment(
        session_factory,
        investigation_id,
        evidence_id,
        index_status="indexed",
        document_count=2,
    )

    fake_result = {
        "answer": "The evidence shows a test event. [Reference ID: REF-001]",
        "sources": [
            {
                "reference_id": "REF-001",
                "source": "FTK",
                "artifact_type": "file",
                "distance": 0.2,
            }
        ],
        "grounded": True,
        "status": "grounded",
    }

    with patch(
        "app.routes.ai.ask_question",
        return_value=fake_result,
    ) as mocked_ask:
        response = test_client.post(
            "/ai/ask",
            headers=auth_headers(),
            json={
                "investigation_id": investigation_id,
                "question": "What happened?",
                "top_k": 5,
            },
        )

    assert response.status_code == 200
    assert response.json() == fake_result

    mocked_ask.assert_called_once_with(
        question="What happened?",
        case_id=investigation_id,
        indexed_evidence_ids={evidence_id},
        top_k=5,
    )


def test_ask_rejects_invalid_top_k(client):
    test_client, _ = client

    response = test_client.post(
        "/ai/ask",
        headers=auth_headers(),
        json={
            "investigation_id": "test-id",
            "question": "What happened?",
            "top_k": 100,
        },
    )

    assert response.status_code == 422


def test_ask_rejects_empty_question(client):
    test_client, _ = client

    response = test_client.post(
        "/ai/ask",
        headers=auth_headers(),
        json={
            "investigation_id": "test-id",
            "question": "   ",
        },
    )

    assert response.status_code == 422

