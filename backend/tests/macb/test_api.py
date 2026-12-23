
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
from app.models.macb import MACBArtifact, MACBFinding, MACBImport
import app.routes.macb as macb_route


TEST_API_KEY = "darktrace-test-key"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("DARKTRACE_API_KEY", TEST_API_KEY)
    monkeypatch.setattr(macb_route, "EVIDENCE_ROOT", tmp_path)

    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    testing_session_local = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
    )

    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    test_client = TestClient(app)

    try:
        yield test_client, testing_session_local, tmp_path
    finally:
        test_client.close()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


def auth_headers():
    return {"X-DARKTRACE-API-KEY": TEST_API_KEY}


def valid_macb_csv():
    """Synthetic Autopsy export with one review-pattern record."""

    return (
        "Name,Modified Time,Change Time,Access Time,Created Time,"
        "Size,Flags(Dir),Flags(Meta),Known,MD5 Hash,SHA-256 Hash,"
        "MIME Type,Extension,Location\n"
        '"review.txt",'
        '"2024-01-02 12:00:00 UTC",'
        '"2024-01-01 12:00:00 UTC",'
        '"2024-01-02 12:00:01 UTC",'
        '"2024-01-02 12:00:00 UTC",'
        '100,Allocated,Allocated,Unknown,,,text/plain,txt,'
        '"/Evidence/review.txt"\n'
        '"normal.txt",'
        '"2024-01-02 12:00:00 UTC",'
        '"2024-01-02 12:00:00 UTC",'
        '"2024-01-02 12:00:00 UTC",'
        '"2024-01-02 12:00:00 UTC",'
        '200,Allocated,Allocated,Unknown,,,text/plain,txt,'
        '"/Evidence/normal.txt"\n'
        '"deleted.txt",'
        '"0000-00-00 00:00:00",'
        '"0000-00-00 00:00:00",'
        '"0000-00-00 00:00:00",'
        '"0000-00-00 00:00:00",'
        '50,Unallocated,,Unknown,,,text/plain,txt,'
        '"/Evidence/deleted.txt"\n'
    )


def upload_macb_csv(
    test_client,
    content,
    filename="autopsy_macb.csv",
    headers=None,
    params=None,
):
    return test_client.post(
        "/macb/import",
        headers=headers or auth_headers(),
        params=params,
        files={
            "csv_file": (
                filename,
                io.BytesIO(content.encode("utf-8")),
                "text/csv",
            )
        },
    )


def import_test_data(test_client):
    response = upload_macb_csv(
        test_client,
        valid_macb_csv(),
    )

    assert response.status_code == 201

    return response.json()["id"]


# ---------------------------------------------------------
# MACB import API tests
# ---------------------------------------------------------


def test_missing_api_key_returns_401(client):
    test_client, _, _ = client

    response = test_client.post(
        "/macb/import",
        files={
            "csv_file": (
                "test.csv",
                io.BytesIO(valid_macb_csv().encode("utf-8")),
                "text/csv",
            )
        },
    )

    assert response.status_code == 401


def test_successful_macb_import(client):
    test_client, session_factory, upload_directory = client

    response = upload_macb_csv(
        test_client,
        valid_macb_csv(),
    )

    assert response.status_code == 201

    result = response.json()

    assert result["message"] == "MACB CSV imported successfully."
    assert result["source_filename"] == "autopsy_macb.csv"
    assert result["source_tool"] == "Autopsy"
    assert len(result["source_sha256"]) == 64
    assert result["record_count"] == 3
    assert result["finding_count"] >= 1

    assert result["analysis"]["records_imported"] == 3
    assert result["analysis"]["divergence_threshold_seconds"] == 86400

    assert result["imported_at"].endswith("Z")

    with session_factory() as db:
        assert db.query(MACBImport).count() == 1
        assert db.query(MACBArtifact).count() == 3
        assert db.query(MACBFinding).count() == result["finding_count"]

    stored_files = list(upload_directory.iterdir())

    assert len(stored_files) == 1
    assert stored_files[0].name == result["stored_filename"]


def test_successful_import_preserves_original_timestamps(client):
    test_client, session_factory, _ = client

    import_id = import_test_data(test_client)

    with session_factory() as db:
        artifact = (
            db.query(MACBArtifact)
            .filter(
                MACBArtifact.import_id == import_id,
                MACBArtifact.name == "review.txt",
            )
            .first()
        )

        assert artifact is not None
        assert artifact.change_time_raw == "2024-01-01 12:00:00 UTC"
        assert artifact.modified_time_raw == "2024-01-02 12:00:00 UTC"

        assert artifact.change_time is not None
        assert artifact.change_time.isoformat() == "2024-01-01T12:00:00"


def test_missing_required_header_is_rejected(client):
    test_client, session_factory, upload_directory = client

    invalid_csv = (
        "Name,Modified Time,Change Time\n"
        "test.txt,2024-01-01 12:00:00 UTC,"
        "2024-01-01 12:00:00 UTC\n"
    )

    response = upload_macb_csv(test_client, invalid_csv)

    assert response.status_code == 422

    with session_factory() as db:
        assert db.query(MACBImport).count() == 0
        assert db.query(MACBArtifact).count() == 0
        assert db.query(MACBFinding).count() == 0

    assert list(upload_directory.iterdir()) == []


def test_invalid_timestamp_is_rejected_without_partial_import(client):
    test_client, session_factory, upload_directory = client

    invalid_csv = valid_macb_csv().replace(
        "2024-01-01 12:00:00 UTC",
        "not-a-valid-timestamp",
        1,
    )

    response = upload_macb_csv(test_client, invalid_csv)

    assert response.status_code == 422

    with session_factory() as db:
        assert db.query(MACBImport).count() == 0
        assert db.query(MACBArtifact).count() == 0
        assert db.query(MACBFinding).count() == 0

    assert list(upload_directory.iterdir()) == []


def test_empty_csv_is_rejected(client):
    test_client, session_factory, upload_directory = client

    response = upload_macb_csv(
        test_client,
        "",
    )

    assert response.status_code == 422

    with session_factory() as db:
        assert db.query(MACBImport).count() == 0

    assert list(upload_directory.iterdir()) == []


def test_csv_with_headers_but_no_records_is_rejected(client):
    test_client, session_factory, upload_directory = client

    empty_records_csv = (
        "Name,Modified Time,Change Time,Access Time,Created Time,"
        "Flags(Dir),Flags(Meta),Location\n"
    )

    response = upload_macb_csv(
        test_client,
        empty_records_csv,
    )

    assert response.status_code == 422

    with session_factory() as db:
        assert db.query(MACBImport).count() == 0

    assert list(upload_directory.iterdir()) == []


def test_non_csv_filename_is_rejected(client):
    test_client, session_factory, upload_directory = client

    response = upload_macb_csv(
        test_client,
        valid_macb_csv(),
        filename="evidence.txt",
    )

    assert response.status_code == 400

    with session_factory() as db:
        assert db.query(MACBImport).count() == 0

    assert list(upload_directory.iterdir()) == []


def test_oversized_macb_csv_is_rejected_and_cleaned_up(
    client,
    monkeypatch,
):
    test_client, session_factory, upload_directory = client

    monkeypatch.setattr(
        macb_route,
        "MAX_UPLOAD_SIZE_BYTES",
        10,
    )

    response = upload_macb_csv(
        test_client,
        valid_macb_csv(),
    )

    assert response.status_code == 413

    with session_factory() as db:
        assert db.query(MACBImport).count() == 0
        assert db.query(MACBArtifact).count() == 0

    assert list(upload_directory.iterdir()) == []


def test_invalid_divergence_threshold_is_rejected(client):
    test_client, session_factory, upload_directory = client

    response = upload_macb_csv(
        test_client,
        valid_macb_csv(),
        params={"divergence_threshold_seconds": -1},
    )

    assert response.status_code == 422

    with session_factory() as db:
        assert db.query(MACBImport).count() == 0

    assert list(upload_directory.iterdir()) == []


# ---------------------------------------------------------
# MACB import listing tests
# ---------------------------------------------------------


def test_list_macb_imports(client):
    test_client, _, _ = client

    import_test_data(test_client)

    response = test_client.get(
        "/macb/imports",
        headers=auth_headers(),
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total"] == 1
    assert len(result["results"]) == 1
    assert result["results"][0]["source_tool"] == "Autopsy"


def test_list_macb_imports_supports_pagination(client):
    test_client, _, _ = client

    import_test_data(test_client)
    import_test_data(test_client)

    first_page = test_client.get(
        "/macb/imports",
        headers=auth_headers(),
        params={"limit": 1, "offset": 0},
    )

    second_page = test_client.get(
        "/macb/imports",
        headers=auth_headers(),
        params={"limit": 1, "offset": 1},
    )

    assert first_page.status_code == 200
    assert second_page.status_code == 200

    assert first_page.json()["total"] == 2
    assert len(first_page.json()["results"]) == 1
    assert len(second_page.json()["results"]) == 1

    assert (
        first_page.json()["results"][0]["id"]
        != second_page.json()["results"][0]["id"]
    )


def test_list_macb_imports_requires_api_key(client):
    test_client, _, _ = client

    response = test_client.get("/macb/imports")

    assert response.status_code == 401


# ---------------------------------------------------------
# MACB artifact retrieval tests
# ---------------------------------------------------------


def test_get_macb_artifacts(client):
    test_client, _, _ = client

    import_id = import_test_data(test_client)

    response = test_client.get(
        f"/macb/imports/{import_id}/artifacts",
        headers=auth_headers(),
    )

    assert response.status_code == 200

    result = response.json()

    assert result["import_id"] == import_id
    assert result["total"] == 3
    assert len(result["results"]) == 3

    first = result["results"][0]

    assert first["name"] == "review.txt"
    assert first["modified_time"].endswith("Z")
    assert first["modified_time_raw"] == "2024-01-02 12:00:00 UTC"


def test_get_macb_artifacts_supports_pagination(client):
    test_client, _, _ = client

    import_id = import_test_data(test_client)

    first_page = test_client.get(
        f"/macb/imports/{import_id}/artifacts",
        headers=auth_headers(),
        params={"limit": 1, "offset": 0},
    )

    second_page = test_client.get(
        f"/macb/imports/{import_id}/artifacts",
        headers=auth_headers(),
        params={"limit": 1, "offset": 1},
    )

    assert first_page.status_code == 200
    assert second_page.status_code == 200

    assert first_page.json()["total"] == 3
    assert len(first_page.json()["results"]) == 1
    assert len(second_page.json()["results"]) == 1

    assert (
        first_page.json()["results"][0]["source_row_number"]
        < second_page.json()["results"][0]["source_row_number"]
    )


def test_get_macb_artifacts_supports_name_search(client):
    test_client, _, _ = client

    import_id = import_test_data(test_client)

    response = test_client.get(
        f"/macb/imports/{import_id}/artifacts",
        headers=auth_headers(),
        params={"search": "review"},
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["results"][0]["name"] == "review.txt"


def test_get_macb_artifacts_filters_allocated_records(client):
    test_client, _, _ = client

    import_id = import_test_data(test_client)

    response = test_client.get(
        f"/macb/imports/{import_id}/artifacts",
        headers=auth_headers(),
        params={"allocation": "allocated"},
    )

    assert response.status_code == 200
    assert response.json()["total"] == 2

    assert all(
        item["flags_dir"] == "Allocated"
        for item in response.json()["results"]
    )


def test_get_macb_artifacts_filters_unallocated_records(client):
    test_client, _, _ = client

    import_id = import_test_data(test_client)

    response = test_client.get(
        f"/macb/imports/{import_id}/artifacts",
        headers=auth_headers(),
        params={"allocation": "unallocated"},
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1

    result = response.json()["results"][0]

    assert result["name"] == "deleted.txt"
    assert result["flags_dir"] == "Unallocated"


def test_get_macb_artifacts_rejects_invalid_allocation(client):
    test_client, _, _ = client

    import_id = import_test_data(test_client)

    response = test_client.get(
        f"/macb/imports/{import_id}/artifacts",
        headers=auth_headers(),
        params={"allocation": "suspicious"},
    )

    assert response.status_code == 400


def test_get_macb_artifacts_returns_404_for_missing_import(client):
    test_client, _, _ = client

    response = test_client.get(
        "/macb/imports/9999/artifacts",
        headers=auth_headers(),
    )

    assert response.status_code == 404


def test_get_macb_artifacts_requires_api_key(client):
    test_client, _, _ = client

    response = test_client.get(
        "/macb/imports/1/artifacts",
    )

    assert response.status_code == 401


# ---------------------------------------------------------
# MACB findings retrieval tests
# ---------------------------------------------------------


def test_get_macb_findings(client):
    test_client, _, _ = client

    import_id = import_test_data(test_client)

    response = test_client.get(
        f"/macb/imports/{import_id}/findings",
        headers=auth_headers(),
    )

    assert response.status_code == 200

    result = response.json()

    assert result["import_id"] == import_id
    assert result["total"] >= 1
    assert len(result["results"]) >= 1

    assert all(
        "description" in finding
        and "affected_fields" in finding
        for finding in result["results"]
    )


def test_get_macb_findings_filters_review_severity(client):
    test_client, _, _ = client

    import_id = import_test_data(test_client)

    response = test_client.get(
        f"/macb/imports/{import_id}/findings",
        headers=auth_headers(),
        params={"severity": "review"},
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total"] >= 1
    assert all(
        finding["severity"] == "review"
        for finding in result["results"]
    )


def test_get_macb_findings_filters_info_severity(client):
    test_client, _, _ = client

    import_id = import_test_data(test_client)

    response = test_client.get(
        f"/macb/imports/{import_id}/findings",
        headers=auth_headers(),
        params={"severity": "info"},
    )

    assert response.status_code == 200

    result = response.json()

    assert all(
        finding["severity"] == "info"
        for finding in result["results"]
    )


def test_get_macb_findings_rejects_invalid_severity(client):
    test_client, _, _ = client

    import_id = import_test_data(test_client)

    response = test_client.get(
        f"/macb/imports/{import_id}/findings",
        headers=auth_headers(),
        params={"severity": "critical"},
    )

    assert response.status_code == 400


def test_get_macb_findings_supports_pagination(client):
    test_client, _, _ = client

    import_id = import_test_data(test_client)

    first_page = test_client.get(
        f"/macb/imports/{import_id}/findings",
        headers=auth_headers(),
        params={"limit": 1, "offset": 0},
    )

    second_page = test_client.get(
        f"/macb/imports/{import_id}/findings",
        headers=auth_headers(),
        params={"limit": 1, "offset": 1},
    )

    assert first_page.status_code == 200
    assert second_page.status_code == 200

    if first_page.json()["total"] > 1:
        assert len(first_page.json()["results"]) == 1
        assert len(second_page.json()["results"]) == 1

        assert (
            first_page.json()["results"][0]["id"]
            < second_page.json()["results"][0]["id"]
        )


def test_get_macb_findings_returns_404_for_missing_import(client):
    test_client, _, _ = client

    response = test_client.get(
        "/macb/imports/9999/findings",
        headers=auth_headers(),
    )

    assert response.status_code == 404


def test_get_macb_findings_requires_api_key(client):
    test_client, _, _ = client

    response = test_client.get(
        "/macb/imports/1/findings",
    )

    assert response.status_code == 401


# ---------------------------------------------------------
# Import isolation and data integrity tests
# ---------------------------------------------------------


def test_macb_imports_are_isolated(client):
    test_client, _, _ = client

    first_import_id = import_test_data(test_client)
    second_import_id = import_test_data(test_client)

    first_response = test_client.get(
        f"/macb/imports/{first_import_id}/artifacts",
        headers=auth_headers(),
    )

    second_response = test_client.get(
        f"/macb/imports/{second_import_id}/artifacts",
        headers=auth_headers(),
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    first_ids = {
        item["id"]
        for item in first_response.json()["results"]
    }

    second_ids = {
        item["id"]
        for item in second_response.json()["results"]
    }

    assert first_ids.isdisjoint(second_ids)


def test_macb_findings_are_isolated_between_imports(client):
    test_client, _, _ = client

    first_import_id = import_test_data(test_client)
    second_import_id = import_test_data(test_client)

    first_response = test_client.get(
        f"/macb/imports/{first_import_id}/findings",
        headers=auth_headers(),
    )

    second_response = test_client.get(
        f"/macb/imports/{second_import_id}/findings",
        headers=auth_headers(),
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    first_ids = {
        item["id"]
        for item in first_response.json()["results"]
    }

    second_ids = {
        item["id"]
        for item in second_response.json()["results"]
    }

    assert first_ids.isdisjoint(second_ids)


def test_unallocated_record_is_not_automatically_marked_review(client):
    test_client, _, _ = client

    import_id = import_test_data(test_client)

    artifacts_response = test_client.get(
        f"/macb/imports/{import_id}/artifacts",
        headers=auth_headers(),
        params={"search": "deleted"},
    )

    assert artifacts_response.status_code == 200

    artifact = artifacts_response.json()["results"][0]

    findings_response = test_client.get(
        f"/macb/imports/{import_id}/findings",
        headers=auth_headers(),
    )

    assert findings_response.status_code == 200

    artifact_findings = [
        finding
        for finding in findings_response.json()["results"]
        if finding["artifact_id"] == artifact["id"]
    ]

    assert all(
        finding["severity"] == "info"
        for finding in artifact_findings
    )
