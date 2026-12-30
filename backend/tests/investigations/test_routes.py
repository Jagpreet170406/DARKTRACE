import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.main import app
from app.core.database import Base, get_db


TEST_API_KEY = "darktrace-test-key"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DARKTRACE_API_KEY", TEST_API_KEY)

    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(test_engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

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


def create_evidence(session_factory, name="test-evidence.txt"):
    from app.models.evidence import Evidence

    db = session_factory()
    try:
        evidence = Evidence(
            evidence_name=name,
            source_tool="Test Tool",
            file_name=name,
            file_path=f"/test/evidence/{name}",
            evidence_type="File",
        )
        db.add(evidence)
        db.commit()
        db.refresh(evidence)
        return evidence.id
    finally:
        db.close()


def create_investigation(test_client, name="Test Investigation"):
    response = test_client.post(
        "/investigations/",
        headers=auth_headers(),
        json={"name": name, "description": "Test description"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_missing_api_key_returns_401(client):
    test_client, _ = client

    response = test_client.get("/investigations/")

    assert response.status_code == 401


def test_create_investigation(client):
    test_client, _ = client

    response = test_client.post(
        "/investigations/",
        headers=auth_headers(),
        json={
            "name": "  Incident Alpha  ",
            "description": "  Initial investigation  ",
        },
    )

    assert response.status_code == 201
    assert response.json()["name"] == "Incident Alpha"
    assert response.json()["description"] == "Initial investigation"
    assert response.json()["id"]


def test_create_investigation_rejects_whitespace_name(client):
    test_client, _ = client

    response = test_client.post(
        "/investigations/",
        headers=auth_headers(),
        json={"name": "   "},
    )

    assert response.status_code == 422


def test_list_investigations(client):
    test_client, _ = client

    first_id = create_investigation(test_client, "Investigation One")
    second_id = create_investigation(test_client, "Investigation Two")

    response = test_client.get(
        "/investigations/",
        headers=auth_headers(),
    )

    assert response.status_code == 200
    returned_ids = [item["id"] for item in response.json()]
    assert first_id in returned_ids
    assert second_id in returned_ids


def test_list_unassigned_evidence(client):
    test_client, session_factory = client

    evidence_id = create_evidence(session_factory)

    response = test_client.get(
        "/investigations/unassigned-evidence",
        headers=auth_headers(),
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == evidence_id


def test_assign_evidence_and_retrieve_assignment(client):
    test_client, session_factory = client

    investigation_id = create_investigation(test_client)
    evidence_id = create_evidence(session_factory)

    response = test_client.post(
        f"/investigations/{investigation_id}/evidence",
        headers=auth_headers(),
        json={"evidence_id": evidence_id},
    )

    assert response.status_code == 201
    assignment = response.json()
    assert assignment["investigation_id"] == investigation_id
    assert assignment["evidence_id"] == evidence_id
    assert assignment["index_status"] == "assigned_not_indexed"
    assert assignment["document_count"] == 0

    assigned_response = test_client.get(
        f"/investigations/{investigation_id}/evidence",
        headers=auth_headers(),
    )

    assert assigned_response.status_code == 200
    records = assigned_response.json()
    assert len(records) == 1
    assert records[0]["evidence"]["id"] == evidence_id
    assert records[0]["assignment"]["id"] == assignment["id"]


def test_assigned_evidence_is_not_unassigned(client):
    test_client, session_factory = client

    investigation_id = create_investigation(test_client)
    evidence_id = create_evidence(session_factory)

    assignment_response = test_client.post(
        f"/investigations/{investigation_id}/evidence",
        headers=auth_headers(),
        json={"evidence_id": evidence_id},
    )
    assert assignment_response.status_code == 201

    response = test_client.get(
        "/investigations/unassigned-evidence",
        headers=auth_headers(),
    )

    assert response.status_code == 200
    assert all(item["id"] != evidence_id for item in response.json())


def test_assign_evidence_to_missing_investigation_returns_404(client):
    test_client, session_factory = client

    evidence_id = create_evidence(session_factory)

    response = test_client.post(
        "/investigations/missing-investigation/evidence",
        headers=auth_headers(),
        json={"evidence_id": evidence_id},
    )

    assert response.status_code == 404


def test_assign_missing_evidence_returns_404(client):
    test_client, _ = client

    investigation_id = create_investigation(test_client)

    response = test_client.post(
        f"/investigations/{investigation_id}/evidence",
        headers=auth_headers(),
        json={"evidence_id": 999999},
    )

    assert response.status_code == 404


def test_duplicate_evidence_assignment_returns_409(client):
    test_client, session_factory = client

    first_investigation_id = create_investigation(
        test_client,
        "Investigation One",
    )
    second_investigation_id = create_investigation(
        test_client,
        "Investigation Two",
    )
    evidence_id = create_evidence(session_factory)

    first_response = test_client.post(
        f"/investigations/{first_investigation_id}/evidence",
        headers=auth_headers(),
        json={"evidence_id": evidence_id},
    )
    assert first_response.status_code == 201

    second_response = test_client.post(
        f"/investigations/{second_investigation_id}/evidence",
        headers=auth_headers(),
        json={"evidence_id": evidence_id},
    )

    assert second_response.status_code == 409


def test_list_assigned_evidence_for_missing_investigation_returns_404(client):
    test_client, _ = client

    response = test_client.get(
        "/investigations/missing-investigation/evidence",
        headers=auth_headers(),
    )

    assert response.status_code == 404


def test_assignment_rejects_non_positive_evidence_id(client):
    test_client, _ = client

    investigation_id = create_investigation(test_client)

    response = test_client.post(
        f"/investigations/{investigation_id}/evidence",
        headers=auth_headers(),
        json={"evidence_id": 0},
    )

    assert response.status_code == 422
