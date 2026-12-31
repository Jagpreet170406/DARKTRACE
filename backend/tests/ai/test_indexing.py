import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.database import Base
from app.models.android import AndroidArtifact, AndroidImport
from app.models.artifact import Artifact
from app.models.evidence import Evidence
from app.models.investigation import Investigation
from app.models.investigation_evidence import InvestigationEvidence
from app.models.macb import MACBArtifact, MACBFinding, MACBImport
from app.models.registry_artifact import RegistryArtifact
from app.services.ai import indexing


@pytest.fixture(autouse=True)
def isolate_vector_cleanup(monkeypatch):
    """Keep ordinary indexing tests isolated from persistent ChromaDB data."""
    monkeypatch.setattr(
        indexing,
        "delete_evidence_documents",
        lambda case_id, evidence_id: None,
    )


@pytest.fixture
def db_session():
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

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def create_evidence(db, name="test-evidence.txt"):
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
    return evidence


def create_investigation(db, name="Test investigation"):
    investigation = Investigation(
        name=name,
        description="Indexing test",
    )
    db.add(investigation)
    db.commit()
    db.refresh(investigation)
    return investigation


def create_assignment(db, investigation, evidence):
    assignment = InvestigationEvidence(
        investigation_id=investigation.id,
        evidence_id=evidence.id,
    )
    db.add(assignment)
    db.commit()
    db.refresh(assignment)
    return assignment


def create_ftk_artifact(db, evidence_id, row_number=1):
    artifact = Artifact(
        evidence_id=evidence_id,
        md5="a" * 32,
        sha1="b" * 40,
        file_path=f"/evidence/file-{row_number}.txt",
        source_row_number=row_number,
        filename=f"file-{row_number}.txt",
        extension="txt",
        category="document",
        recommendation="review",
        recommendation_reason="Test artifact",
    )
    db.add(artifact)
    db.commit()
    db.refresh(artifact)
    return artifact


def create_registry_artifact(db, evidence_id, row_number=1):
    artifact = RegistryArtifact(
        evidence_id=evidence_id,
        source_tool="RECmd",
        artifact_type="Run",
        source_file="NTUSER.DAT",
        source_row_number=row_number,
        key_path=r"Software\Microsoft\Windows\CurrentVersion\Run",
        value_name="TestApplication",
        value_data="test.exe",
        raw_data=json.dumps({"value": "test.exe"}),
    )
    db.add(artifact)
    db.commit()
    db.refresh(artifact)
    return artifact


def create_android_artifact(db, evidence_id, row_number=1, raw_data=None):
    imported = AndroidImport(
        evidence_id=evidence_id,
        source_filename="android.csv",
        stored_filename=f"android-{evidence_id}-{row_number}.csv",
        source_sha256="c" * 64,
        record_count=1,
    )
    db.add(imported)
    db.commit()
    db.refresh(imported)

    artifact = AndroidArtifact(
        import_id=imported.id,
        source_row_number=row_number,
        artifact_type="sms",
        raw_data=json.dumps(
            raw_data if raw_data is not None else {
                "message": "Test message",
                "timestamp": "2026-01-01T10:00:00Z",
                "unsupported_private_field": "must not be indexed",
            }
        ),
    )
    db.add(artifact)
    db.commit()
    db.refresh(artifact)
    return artifact


def create_macb_artifact(db, evidence_id, row_number=1):
    imported = MACBImport(
        evidence_id=evidence_id,
        source_filename="macb.csv",
        stored_filename=f"macb-{evidence_id}.csv",
        source_sha256="d" * 64,
        record_count=1,
    )
    db.add(imported)
    db.commit()
    db.refresh(imported)

    artifact = MACBArtifact(
        import_id=imported.id,
        source_row_number=row_number,
        name=f"file-{row_number}.txt",
        location=f"/evidence/file-{row_number}.txt",
        modified_time_raw="2026-01-01 10:00:00",
        change_time_raw="",
        access_time_raw="",
        created_time_raw="",
        flags_dir="",
        flags_meta="",
        size=100,
        known="unknown",
        md5="e" * 32,
        sha256="f" * 64,
        mime_type="text/plain",
        extension=".txt",
    )
    db.add(artifact)
    db.commit()
    db.refresh(artifact)
    return artifact


def test_builds_documents_from_all_supported_sources(db_session):
    evidence = create_evidence(db_session)
    investigation = create_investigation(db_session)
    create_assignment(db_session, investigation, evidence)

    create_ftk_artifact(db_session, evidence.id)
    create_registry_artifact(db_session, evidence.id)
    create_android_artifact(db_session, evidence.id)
    create_macb_artifact(db_session, evidence.id)

    documents = indexing.build_evidence_documents(
        db_session,
        investigation.id,
        evidence.id,
    )

    sources = {item["metadata"]["source"] for item in documents}

    assert {"FTK", "Registry", "Android", "MACB"} <= sources
    assert len(documents) >= 4

    for item in documents:
        metadata = item["metadata"]
        assert metadata["case_id"] == investigation.id
        assert metadata["evidence_id"] == evidence.id
        assert isinstance(metadata["reference_id"], str)
        assert metadata["reference_id"].strip()
        assert isinstance(item["document"], str)
        assert item["document"]
        assert len(item["document"]) <= indexing.MAX_TEXT_LENGTH


def test_only_indexes_artifacts_belonging_to_requested_evidence(db_session):
    evidence_a = create_evidence(db_session, "evidence-a.txt")
    evidence_b = create_evidence(db_session, "evidence-b.txt")
    investigation = create_investigation(db_session)

    create_assignment(db_session, investigation, evidence_a)
    create_ftk_artifact(db_session, evidence_a.id)
    create_ftk_artifact(db_session, evidence_b.id)

    documents = indexing.build_evidence_documents(
        db_session,
        investigation.id,
        evidence_a.id,
    )

    assert documents
    assert all(
        item["metadata"]["evidence_id"] == evidence_a.id
        for item in documents
    )
    assert all(
        item["metadata"]["case_id"] == investigation.id
        for item in documents
    )


def test_android_excludes_unsupported_fields_and_empty_records(db_session):
    evidence = create_evidence(db_session)
    investigation = create_investigation(db_session)

    create_android_artifact(
        db_session,
        evidence.id,
        row_number=1,
        raw_data={
            "message": "Supported message",
            "private_secret": "must not appear",
        },
    )
    create_android_artifact(
        db_session,
        evidence.id,
        row_number=2,
        raw_data={
            "private_secret": "unsupported-only record",
        },
    )

    documents = indexing.build_evidence_documents(
        db_session,
        investigation.id,
        evidence.id,
    )

    android_documents = [
        item for item in documents
        if item["metadata"]["source"] == "Android"
    ]

    assert len(android_documents) == 1
    assert "Supported message" in android_documents[0]["document"]
    assert "must not appear" not in android_documents[0]["document"]
    assert "unsupported-only record" not in android_documents[0]["document"]


@pytest.mark.parametrize(
    ("case_id", "evidence_id"),
    [
        ("", 1),
        ("   ", 1),
        ("x" * 129, 1),
        ("valid-case", 0),
        ("valid-case", -1),
        ("valid-case", True),
        ("valid-case", 1.5),
    ],
)
def test_rejects_invalid_indexing_identifiers(
    db_session,
    case_id,
    evidence_id,
):
    with pytest.raises(ValueError):
        indexing.build_evidence_documents(
            db_session,
            case_id,
            evidence_id,
        )


def test_empty_evidence_returns_no_documents(db_session):
    evidence = create_evidence(db_session)
    investigation = create_investigation(db_session)

    documents = indexing.build_evidence_documents(
        db_session,
        investigation.id,
        evidence.id,
    )

    assert documents == []

    with patch.object(indexing, "add_documents") as add_documents:
        count = indexing.index_evidence_documents(
            db_session,
            investigation.id,
            evidence.id,
        )

    assert count == 0
    add_documents.assert_not_called()


def test_empty_evidence_still_clears_previous_vectors(
    db_session,
):
    evidence = create_evidence(db_session)
    investigation = create_investigation(db_session)

    with patch.object(
        indexing,
        "delete_evidence_documents",
    ) as delete_vectors:
        count = indexing.index_evidence_documents(
            db_session,
            investigation.id,
            evidence.id,
        )

    assert count == 0
    delete_vectors.assert_called_once_with(
        investigation.id,
        evidence.id,
    )


def test_indexing_passes_document_ids_and_metadata_to_storage(db_session):
    evidence = create_evidence(db_session)
    investigation = create_investigation(db_session)
    create_ftk_artifact(db_session, evidence.id)

    with patch.object(indexing, "add_documents") as add_documents:
        count = indexing.index_evidence_documents(
            db_session,
            investigation.id,
            evidence.id,
        )

    assert count == 1
    add_documents.assert_called_once()

    kwargs = add_documents.call_args.kwargs
    assert len(kwargs["ids"]) == 1
    assert len(kwargs["documents"]) == 1
    assert len(kwargs["metadatas"]) == 1
    assert kwargs["metadatas"][0]["case_id"] == investigation.id
    assert kwargs["metadatas"][0]["evidence_id"] == evidence.id


def test_indexing_splits_documents_into_bounded_batches(db_session):
    evidence = create_evidence(db_session)
    investigation = create_investigation(db_session)

    total = indexing.MAX_BATCH_SIZE + 1
    for row_number in range(1, total + 1):
        create_ftk_artifact(db_session, evidence.id, row_number)

    with patch.object(indexing, "add_documents") as add_documents:
        count = indexing.index_evidence_documents(
            db_session,
            investigation.id,
            evidence.id,
        )

    assert count == total
    assert add_documents.call_count == 2

    batch_sizes = [
        len(call.kwargs["ids"])
        for call in add_documents.call_args_list
    ]

    assert batch_sizes == [indexing.MAX_BATCH_SIZE, 1]
    assert all(size <= indexing.MAX_BATCH_SIZE for size in batch_sizes)


def test_macb_derived_finding_has_distinct_provenance(db_session):
    evidence = create_evidence(db_session)
    investigation = create_investigation(db_session)
    artifact = create_macb_artifact(db_session, evidence.id)

    finding = MACBFinding(
        artifact_id=artifact.id,
        category="timestamp_anomaly",
        severity="medium",
        title="Timestamp anomaly",
        description="Test derived finding",
        affected_fields=json.dumps(["modified_time", "access_time"]),
        time_difference_seconds=60.0,
    )
    db_session.add(finding)
    db_session.commit()
    db_session.refresh(finding)

    documents = indexing.build_evidence_documents(
        db_session,
        investigation.id,
        evidence.id,
    )

    original = [
        item for item in documents
        if item["metadata"]["artifact_type"] == "macb_original_artifact"
    ]
    derived = [
        item for item in documents
        if item["metadata"]["artifact_type"] == "macb_derived_finding"
    ]

    assert len(original) == 1
    assert len(derived) == 1
    assert original[0]["metadata"]["derived"] is False
    assert derived[0]["metadata"]["derived"] is True
    assert original[0]["metadata"]["reference_id"] != (
        derived[0]["metadata"]["reference_id"]
    )

def test_later_batch_failure_cleans_all_evidence_vectors(db_session):
    evidence = create_evidence(db_session)
    investigation = create_investigation(db_session)

    total = indexing.MAX_BATCH_SIZE + 1
    for row_number in range(1, total + 1):
        create_ftk_artifact(db_session, evidence.id, row_number)

    with (
        patch.object(
            indexing,
            "add_documents",
            side_effect=[None, RuntimeError("simulated second batch failure")],
        ) as add_documents,
        patch.object(
            indexing,
            "delete_evidence_documents",
        ) as delete_vectors,
    ):
        with pytest.raises(
            RuntimeError,
            match="simulated second batch failure",
        ):
            indexing.index_evidence_documents(
                db_session,
                investigation.id,
                evidence.id,
            )

    assert add_documents.call_count == 2
    assert delete_vectors.call_count == 2
    delete_vectors.assert_any_call(investigation.id, evidence.id)


def test_cleanup_failure_is_reported_after_indexing_failure(db_session):
    evidence = create_evidence(db_session)
    investigation = create_investigation(db_session)
    create_ftk_artifact(db_session, evidence.id)

    with (
        patch.object(
            indexing,
            "add_documents",
            side_effect=RuntimeError("simulated embedding failure"),
        ),
        patch.object(
            indexing,
            "delete_evidence_documents",
            side_effect=[None, RuntimeError("simulated cleanup failure")],
        ) as delete_vectors,
    ):
        with pytest.raises(
            RuntimeError,
            match="Evidence indexing failed and vector cleanup also failed",
        ):
            indexing.index_evidence_documents(
                db_session,
                investigation.id,
                evidence.id,
            )

    assert delete_vectors.call_count == 2


