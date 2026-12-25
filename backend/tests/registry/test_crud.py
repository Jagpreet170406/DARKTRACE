import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models.evidence import Evidence
from app.crud.registry import (
    create_registry_artifacts,
    get_registry_artifacts,
    get_registry_artifact,
)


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
def evidence(db_session):
    record = Evidence(
        evidence_name="Registry Test Evidence",
        source_tool="RECmd",
        file_name="NTUSER.DAT",
        file_path="test/NTUSER.DAT",
        file_hash="test-hash",
        evidence_type="Registry Hive",
    )

    db_session.add(record)
    db_session.commit()
    db_session.refresh(record)

    return record


def make_artifact(**overrides):
    artifact = {
        "source_tool": "RECmd",
        "artifact_type": "Registry Key",
        "source_file": "NTUSER.DAT",
        "source_row_number": 1,
        "key_path": "Software\\Test",
        "value_name": "Example",
        "value_type": "REG_SZ",
        "value_data": "Test Value",
    }

    artifact.update(overrides)
    return artifact


def test_create_and_retrieve_registry_artifact(db_session, evidence):
    created = create_registry_artifacts(
        db_session,
        evidence.id,
        [make_artifact()],
    )

    assert len(created) == 1
    assert created[0].evidence_id == evidence.id

    retrieved = get_registry_artifacts(db_session, evidence.id)

    assert len(retrieved) == 1
    assert retrieved[0].value_data == "Test Value"
    assert retrieved[0].source_tool == "RECmd"


def test_retrieve_artifact_by_id_and_evidence(
    db_session,
    evidence,
):
    created = create_registry_artifacts(
        db_session,
        evidence.id,
        [make_artifact()],
    )

    artifact = get_registry_artifact(
        db_session,
        created[0].id,
        evidence.id,
    )

    assert artifact is not None
    assert artifact.id == created[0].id


def test_artifact_cannot_be_retrieved_under_different_evidence(
    db_session,
    evidence,
):
    created = create_registry_artifacts(
        db_session,
        evidence.id,
        [make_artifact()],
    )

    other_evidence = Evidence(
        evidence_name="Other Evidence",
        source_tool="RECmd",
        file_name="OTHER.DAT",
        file_path="test/OTHER.DAT",
    )

    db_session.add(other_evidence)
    db_session.commit()
    db_session.refresh(other_evidence)

    result = get_registry_artifact(
        db_session,
        created[0].id,
        other_evidence.id,
    )

    assert result is None


def test_create_registry_artifacts_rejects_missing_evidence(
    db_session,
):
    with pytest.raises(ValueError, match="Evidence record not found"):
        create_registry_artifacts(
            db_session,
            999999,
            [make_artifact()],
        )


def test_create_registry_artifacts_rejects_empty_batch(
    db_session,
    evidence,
):
    with pytest.raises(ValueError, match="At least one Registry artifact"):
        create_registry_artifacts(
            db_session,
            evidence.id,
            [],
        )


def test_create_registry_artifacts_rejects_invalid_row_number(
    db_session,
    evidence,
):
    with pytest.raises(ValueError, match="source_row_number"):
        create_registry_artifacts(
            db_session,
            evidence.id,
            [make_artifact(source_row_number=0)],
        )

    assert get_registry_artifacts(db_session, evidence.id) == []


def test_artifacts_are_ordered_by_source_row_number(
    db_session,
    evidence,
):
    create_registry_artifacts(
        db_session,
        evidence.id,
        [
            make_artifact(source_row_number=3),
            make_artifact(source_row_number=1),
            make_artifact(source_row_number=2),
        ],
    )

    results = get_registry_artifacts(db_session, evidence.id)

    assert [item.source_row_number for item in results] == [1, 2, 3]


def test_create_registry_artifacts_serializes_raw_data(
    db_session,
    evidence,
):
    created = create_registry_artifacts(
        db_session,
        evidence.id,
        [
            make_artifact(
                raw_data={
                    "original_key": "Software\\Test",
                    "original_value": "Example",
                }
            )
        ],
    )

    assert created[0].raw_data is not None
    assert '"original_key":"Software\\\\Test"' in created[0].raw_data
