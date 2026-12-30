import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app  # noqa: F401
from app.core.database import Base
from app.crud import investigations
from app.models.evidence import Evidence
from app.models.investigation import Investigation
from app.models.investigation_evidence import InvestigationEvidence


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )

    Base.metadata.create_all(bind=engine)

    session = TestingSessionLocal()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def create_test_evidence(db, name="Synthetic Evidence"):
    evidence = Evidence(
        evidence_name=name,
        source_tool="Autopsy",
        file_name="synthetic.E01",
        file_path="/test/evidence/synthetic.E01",
        file_hash="a" * 40,
        evidence_type="Disk Image",
        description="Synthetic investigation test evidence",
    )

    db.add(evidence)
    db.commit()
    db.refresh(evidence)

    return evidence


def test_create_investigation_trims_name_and_description(db):
    investigation = investigations.create_investigation(
        db,
        "  Test Investigation  ",
        "  Synthetic description  ",
    )

    assert investigation.name == "Test Investigation"
    assert investigation.description == "Synthetic description"
    assert investigation.id is not None
    assert investigation.created_at is not None


def test_get_investigations_returns_created_records(db):
    first = investigations.create_investigation(
        db,
        "Investigation One",
    )
    second = investigations.create_investigation(
        db,
        "Investigation Two",
    )

    results = investigations.get_investigations(db)

    result_ids = {item.id for item in results}

    assert first.id in result_ids
    assert second.id in result_ids
    assert len(results) == 2


def test_get_investigation_returns_matching_record(db):
    created = investigations.create_investigation(
        db,
        "Test Investigation",
    )

    result = investigations.get_investigation(db, created.id)

    assert result is not None
    assert result.id == created.id
    assert result.name == "Test Investigation"


def test_get_investigation_returns_none_for_missing_id(db):
    result = investigations.get_investigation(
        db,
        "nonexistent-investigation",
    )

    assert result is None


def test_get_unassigned_evidence_excludes_assigned_records(db):
    investigation = investigations.create_investigation(
        db,
        "Test Investigation",
    )

    assigned = create_test_evidence(db, "Assigned Evidence")
    unassigned = create_test_evidence(db, "Unassigned Evidence")

    assignment = InvestigationEvidence(
        investigation_id=investigation.id,
        evidence_id=assigned.id,
    )

    db.add(assignment)
    db.commit()

    results = investigations.get_unassigned_evidence(db)
    result_ids = {item.id for item in results}

    assert assigned.id not in result_ids
    assert unassigned.id in result_ids


def test_assign_evidence_creates_assignment(db):
    investigation = investigations.create_investigation(
        db,
        "Test Investigation",
    )
    evidence = create_test_evidence(db)

    assignment, error = investigations.assign_evidence(
        db,
        investigation.id,
        evidence.id,
    )

    assert error is None
    assert assignment is not None
    assert assignment.investigation_id == investigation.id
    assert assignment.evidence_id == evidence.id
    assert assignment.index_status == "assigned_not_indexed"
    assert assignment.indexed_at is None
    assert assignment.index_error is None
    assert assignment.document_count == 0


def test_assign_evidence_rejects_missing_investigation(db):
    evidence = create_test_evidence(db)

    assignment, error = investigations.assign_evidence(
        db,
        "nonexistent-investigation",
        evidence.id,
    )

    assert assignment is None
    assert error == "investigation_not_found"


def test_assign_evidence_rejects_missing_evidence(db):
    investigation = investigations.create_investigation(
        db,
        "Test Investigation",
    )

    assignment, error = investigations.assign_evidence(
        db,
        investigation.id,
        999999,
    )

    assert assignment is None
    assert error == "evidence_not_found"


def test_assign_evidence_rejects_duplicate_assignment(db):
    first = investigations.create_investigation(
        db,
        "Investigation One",
    )
    second = investigations.create_investigation(
        db,
        "Investigation Two",
    )
    evidence = create_test_evidence(db)

    assignment, error = investigations.assign_evidence(
        db,
        first.id,
        evidence.id,
    )

    assert assignment is not None
    assert error is None

    duplicate, error = investigations.assign_evidence(
        db,
        second.id,
        evidence.id,
    )

    assert duplicate is None
    assert error == "evidence_already_assigned"

    count = (
        db.query(InvestigationEvidence)
        .filter(InvestigationEvidence.evidence_id == evidence.id)
        .count()
    )

    assert count == 1


def test_get_assigned_evidence_returns_only_matching_records(db):
    first = investigations.create_investigation(
        db,
        "Investigation One",
    )
    second = investigations.create_investigation(
        db,
        "Investigation Two",
    )

    first_evidence = create_test_evidence(db, "First Evidence")
    second_evidence = create_test_evidence(db, "Second Evidence")

    db.add_all([
        InvestigationEvidence(
            investigation_id=first.id,
            evidence_id=first_evidence.id,
        ),
        InvestigationEvidence(
            investigation_id=second.id,
            evidence_id=second_evidence.id,
        ),
    ])
    db.commit()

    results = investigations.get_assigned_evidence(db, first.id)
    result_ids = {item.id for item in results}

    assert first_evidence.id in result_ids
    assert second_evidence.id not in result_ids
    assert len(results) == 1
