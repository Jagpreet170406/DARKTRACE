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


TEST_API_KEY = "darktrace-test-key"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DARKTRACE_API_KEY", TEST_API_KEY)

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

    # Do not use a context manager: that would start the real app lifespan.
    test_client = TestClient(app)

    try:
        yield test_client
    finally:
        test_client.close()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


def valid_evidence():
    return {
        "evidence_name": "Synthetic Test Evidence",
        "source_tool": "FTK Imager",
        "file_name": "synthetic.E01",
        "file_path": "/test/evidence/synthetic.E01",
        "file_hash": "a" * 40,
        "evidence_type": "Disk Image",
        "description": "Synthetic API test record",
    }


def auth_headers():
    return {"X-DARKTRACE-API-KEY": TEST_API_KEY}


def test_missing_api_key_returns_401(client):
    response = client.get("/evidence/")
    assert response.status_code == 401


def test_invalid_api_key_returns_401(client):
    response = client.get(
        "/evidence/",
        headers={"X-DARKTRACE-API-KEY": "wrong-test-key"},
    )
    assert response.status_code == 401


def test_valid_api_key_returns_evidence_list(client):
    response = client.get(
        "/evidence/",
        headers=auth_headers(),
    )
    assert response.status_code == 200
    assert response.json() == []


def test_create_valid_evidence(client):
    response = client.post(
        "/evidence/",
        headers=auth_headers(),
        json=valid_evidence(),
    )

    assert response.status_code == 201
    assert response.json()["evidence_name"] == "Synthetic Test Evidence"


def test_missing_required_field_returns_422(client):
    payload = valid_evidence()
    del payload["file_name"]

    response = client.post(
        "/evidence/",
        headers=auth_headers(),
        json=payload,
    )

    assert response.status_code == 422


def test_retrieve_nonexistent_evidence_returns_404(client):
    response = client.get(
        "/evidence/999999",
        headers=auth_headers(),
    )

    assert response.status_code == 404
