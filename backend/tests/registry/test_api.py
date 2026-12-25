
from types import SimpleNamespace

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.core.database import Base, get_db
from app.models.evidence import Evidence
from app.routes import registry as registry_routes


TEST_API_KEY = "registry-api-test-key"


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    TestingSession = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )

    db = TestingSession()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    test_client = TestClient(app)

    try:
        yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def evidence(db_session):
    record = Evidence(
        evidence_name="Registry API Test",
        source_tool="RECmd",
        file_name="NTUSER.DAT",
        file_path="test/NTUSER.DAT",
        file_hash="registry-api-test-hash",
        evidence_type="Registry Hive",
    )

    db_session.add(record)
    db_session.commit()
    db_session.refresh(record)

    return record


@pytest.fixture
def api_key(monkeypatch):
    monkeypatch.setenv("DARKTRACE_API_KEY", TEST_API_KEY)
    return TEST_API_KEY


@pytest.fixture
def mock_registry_analysis(monkeypatch):
    calls = []

    def fake_analysis(
        db,
        evidence_id,
        *,
        run_recmd=True,
        run_sbecmd=True,
        batch_file="DFIRBatch.reb",
        timeout_seconds=300,
    ):
        calls.append({
            "evidence_id": evidence_id,
            "run_recmd": run_recmd,
            "run_sbecmd": run_sbecmd,
            "batch_file": batch_file,
            "timeout_seconds": timeout_seconds,
        })

        return SimpleNamespace(
            evidence_id=evidence_id,
            run_id="test-run-123",
            source_tools=tuple(
                tool
                for tool, enabled in (
                    ("RECmd", run_recmd),
                    ("SBECmd", run_sbecmd),
                )
                if enabled
            ),
            imported_artifacts=5,
            rows_skipped=2,
            output_directory="internal-test-path",
        )

    monkeypatch.setattr(
        registry_routes,
        "run_registry_analysis",
        fake_analysis,
    )

    return calls


def artifact_payload():
    return {
        "artifacts": [
            {
                "source_tool": "RECmd",
                "artifact_type": "Registry Key",
                "source_file": "NTUSER.DAT",
                "source_row_number": 1,
                "key_path": "Software\\Test",
                "value_name": "Example",
                "value_type": "REG_SZ",
                "value_data": "Test Value",
            }
        ]
    }


def test_registry_import_requires_api_key(client, evidence, api_key):
    response = client.post(
        f"/registry/evidence/{evidence.id}/artifacts",
        json=artifact_payload(),
    )

    assert response.status_code == 401


def test_registry_import_rejects_invalid_api_key(
    client,
    evidence,
    api_key,
):
    response = client.post(
        f"/registry/evidence/{evidence.id}/artifacts",
        headers={"X-DARKTRACE-API-KEY": "incorrect-key"},
        json=artifact_payload(),
    )

    assert response.status_code == 401


def test_registry_import_rejects_missing_server_api_key(
    client,
    evidence,
    monkeypatch,
):
    monkeypatch.delenv("DARKTRACE_API_KEY", raising=False)

    response = client.post(
        f"/registry/evidence/{evidence.id}/artifacts",
        headers={"X-DARKTRACE-API-KEY": TEST_API_KEY},
        json=artifact_payload(),
    )

    assert response.status_code == 500


def test_registry_import_and_list_artifacts(
    client,
    evidence,
    api_key,
):
    headers = {"X-DARKTRACE-API-KEY": api_key}

    import_response = client.post(
        f"/registry/evidence/{evidence.id}/artifacts",
        headers=headers,
        json=artifact_payload(),
    )

    assert import_response.status_code == 201
    assert import_response.json()["evidence_id"] == evidence.id
    assert import_response.json()["imported_artifacts"] == 1
    assert import_response.json()["source_tool"] == "RECmd"

    list_response = client.get(
        f"/registry/evidence/{evidence.id}/artifacts",
        headers=headers,
    )

    assert list_response.status_code == 200

    results = list_response.json()

    assert len(results) == 1
    assert results[0]["evidence_id"] == evidence.id
    assert results[0]["value_data"] == "Test Value"


def test_registry_get_individual_artifact(
    client,
    evidence,
    api_key,
):
    headers = {"X-DARKTRACE-API-KEY": api_key}

    import_response = client.post(
        f"/registry/evidence/{evidence.id}/artifacts",
        headers=headers,
        json=artifact_payload(),
    )

    assert import_response.status_code == 201

    list_response = client.get(
        f"/registry/evidence/{evidence.id}/artifacts",
        headers=headers,
    )

    saved_id = list_response.json()[0]["id"]

    response = client.get(
        f"/registry/evidence/{evidence.id}/artifacts/{saved_id}",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == saved_id


def test_registry_artifact_cannot_cross_evidence_boundary(
    client,
    db_session,
    evidence,
    api_key,
):
    headers = {"X-DARKTRACE-API-KEY": api_key}

    import_response = client.post(
        f"/registry/evidence/{evidence.id}/artifacts",
        headers=headers,
        json=artifact_payload(),
    )

    assert import_response.status_code == 201

    list_response = client.get(
        f"/registry/evidence/{evidence.id}/artifacts",
        headers=headers,
    )

    artifact_id = list_response.json()[0]["id"]

    other_evidence = Evidence(
        evidence_name="Different Evidence",
        source_tool="RECmd",
        file_name="OTHER.DAT",
        file_path="test/OTHER.DAT",
    )

    db_session.add(other_evidence)
    db_session.commit()
    db_session.refresh(other_evidence)

    response = client.get(
        f"/registry/evidence/{other_evidence.id}/artifacts/{artifact_id}",
        headers=headers,
    )

    assert response.status_code == 404


def test_registry_import_rejects_nonexistent_evidence(
    client,
    api_key,
):
    response = client.post(
        "/registry/evidence/999999/artifacts",
        headers={"X-DARKTRACE-API-KEY": api_key},
        json=artifact_payload(),
    )

    assert response.status_code == 404


def test_registry_import_rejects_empty_artifact_batch(
    client,
    evidence,
    api_key,
):
    response = client.post(
        f"/registry/evidence/{evidence.id}/artifacts",
        headers={"X-DARKTRACE-API-KEY": api_key},
        json={"artifacts": []},
    )

    assert response.status_code == 422


# Registry analysis API tests


def test_registry_analysis_requires_api_key(
    client,
    evidence,
    api_key,
):
    response = client.post(
        f"/registry/evidence/{evidence.id}/analyze",
        json={},
    )

    assert response.status_code == 401


def test_registry_analysis_executes_both_tools(
    client,
    evidence,
    api_key,
    mock_registry_analysis,
):
    response = client.post(
        f"/registry/evidence/{evidence.id}/analyze",
        headers={"X-DARKTRACE-API-KEY": api_key},
        json={},
    )

    assert response.status_code == 200

    result = response.json()

    assert result["evidence_id"] == evidence.id
    assert result["run_id"] == "test-run-123"
    assert result["source_tools"] == ["RECmd", "SBECmd"]
    assert result["imported_artifacts"] == 5
    assert result["rows_skipped"] == 2

    assert len(mock_registry_analysis) == 1
    assert mock_registry_analysis[0]["run_recmd"] is True
    assert mock_registry_analysis[0]["run_sbecmd"] is True
    assert mock_registry_analysis[0]["batch_file"] == "DFIRBatch.reb"

    assert "output_directory" not in result


@pytest.mark.parametrize(
    ("payload", "expected_tools"),
    [
        (
            {"run_recmd": True, "run_sbecmd": False},
            ["RECmd"],
        ),
        (
            {"run_recmd": False, "run_sbecmd": True},
            ["SBECmd"],
        ),
    ],
)
def test_registry_analysis_supports_individual_tools(
    client,
    evidence,
    api_key,
    mock_registry_analysis,
    payload,
    expected_tools,
):
    response = client.post(
        f"/registry/evidence/{evidence.id}/analyze",
        headers={"X-DARKTRACE-API-KEY": api_key},
        json=payload,
    )

    assert response.status_code == 200
    assert response.json()["source_tools"] == expected_tools


def test_registry_analysis_rejects_both_tools_disabled(
    client,
    evidence,
    api_key,
    mock_registry_analysis,
):
    response = client.post(
        f"/registry/evidence/{evidence.id}/analyze",
        headers={"X-DARKTRACE-API-KEY": api_key},
        json={
            "run_recmd": False,
            "run_sbecmd": False,
        },
    )

    assert response.status_code == 422
    assert mock_registry_analysis == []


def test_registry_analysis_rejects_unapproved_batch(
    client,
    evidence,
    api_key,
    mock_registry_analysis,
):
    response = client.post(
        f"/registry/evidence/{evidence.id}/analyze",
        headers={"X-DARKTRACE-API-KEY": api_key},
        json={
            "run_recmd": True,
            "run_sbecmd": False,
            "batch_file": "../outside.reb",
        },
    )

    assert response.status_code == 422
    assert mock_registry_analysis == []


def test_registry_analysis_rejects_invalid_timeout(
    client,
    evidence,
    api_key,
    mock_registry_analysis,
):
    response = client.post(
        f"/registry/evidence/{evidence.id}/analyze",
        headers={"X-DARKTRACE-API-KEY": api_key},
        json={"timeout_seconds": 99999},
    )

    assert response.status_code == 422
    assert mock_registry_analysis == []


def test_registry_analysis_rejects_nonexistent_evidence(
    client,
    api_key,
):
    response = client.post(
        "/registry/evidence/999999/analyze",
        headers={"X-DARKTRACE-API-KEY": api_key},
        json={},
    )

    assert response.status_code == 404


def test_registry_analysis_hides_internal_processing_errors(
    client,
    evidence,
    api_key,
    monkeypatch,
):
    def failing_analysis(*args, **kwargs):
        raise registry_routes.RegistryOrchestrationError(
            "Internal path /app/data/registry/private failed"
        )

    monkeypatch.setattr(
        registry_routes,
        "run_registry_analysis",
        failing_analysis,
    )

    response = client.post(
        f"/registry/evidence/{evidence.id}/analyze",
        headers={"X-DARKTRACE-API-KEY": api_key},
        json={},
    )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Registry analysis could not be completed."
    )
    assert "/app/data" not in response.text
