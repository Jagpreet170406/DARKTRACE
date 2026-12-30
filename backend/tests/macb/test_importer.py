import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.database import Base
from app.models.evidence import Evidence
from app.models.investigation import Investigation
from app.models.investigation_evidence import InvestigationEvidence
from app.models.macb import MACBArtifact, MACBFinding, MACBImport
from app.services.macb import importer as importer_service
from app.services.macb.csv_parser import parse_autopsy_macb_csv
from app.services.macb.importer import create_macb_import


@pytest.fixture
def db_session():
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    testing_session = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
    )

    Base.metadata.create_all(bind=test_engine)
    db = testing_session()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


def create_test_csv(tmp_path, filename="autopsy_macb.csv"):
    csv_file = tmp_path / filename

    csv_file.write_text(
        "Name,Modified Time,Change Time,Access Time,Created Time,"
        "Size,Flags(Dir),Flags(Meta),Known,MD5 Hash,SHA-256 Hash,"
        "MIME Type,Extension,Location\n"
        '"normal.txt",'
        '"2026-01-01 10:00:00 UTC",'
        '"2026-01-01 10:00:00 UTC",'
        '"2026-01-01 10:00:00 UTC",'
        '"2026-01-01 10:00:00 UTC",'
        '"100","Allocated","Allocated","Unknown",'
        '"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",'
        '"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",'
        '"text/plain","txt","/Users/test/normal.txt"\n'
        '"review.txt",'
        '"2026-01-03 10:00:00 UTC",'
        '"2026-01-01 10:00:00 UTC",'
        '"2026-01-03 10:00:00 UTC",'
        '"2026-01-03 10:00:00 UTC",'
        '"200","Unallocated","Unallocated","Unknown",'
        '"","","text/plain","txt","/Users/test/review.txt"\n',
        encoding="utf-8",
    )

    return csv_file


def import_test_csv(
    db_session,
    csv_file,
    stored_filename="stored.csv",
    stored_path=None,
):
    rows = list(parse_autopsy_macb_csv(csv_file))

    if stored_path is None:
        stored_path = str(
            (csv_file.parent / stored_filename).resolve()
        )

    return create_macb_import(
        db=db_session,
        source_filename=csv_file.name,
        stored_filename=stored_filename,
        stored_path=stored_path,
        source_sha256="a" * 64,
        rows=rows,
    )


def test_import_valid_macb_csv(db_session, tmp_path):
    csv_file = create_test_csv(tmp_path)

    result = import_test_csv(db_session, csv_file)

    artifacts = (
        db_session.query(MACBArtifact)
        .filter(MACBArtifact.import_id == result.id)
        .order_by(MACBArtifact.source_row_number)
        .all()
    )

    assert result.source_filename == "autopsy_macb.csv"
    assert result.source_tool == "Autopsy"
    assert result.source_sha256 == "a" * 64
    assert result.record_count == 2
    assert len(artifacts) == 2

    assert artifacts[0].name == "normal.txt"
    assert artifacts[0].location == "/Users/test/normal.txt"
    assert artifacts[0].flags_dir == "Allocated"
    assert artifacts[0].flags_meta == "Allocated"
    assert artifacts[0].modified_time_raw == (
        "2026-01-01 10:00:00 UTC"
    )

    assert artifacts[1].flags_dir == "Unallocated"
    assert artifacts[1].flags_meta == "Unallocated"


def test_import_creates_and_links_evidence_record(
    db_session,
    tmp_path,
):
    csv_file = create_test_csv(tmp_path)
    expected_path = str(
        (tmp_path / "stored.csv").resolve()
    )

    result = import_test_csv(
        db_session,
        csv_file,
        stored_filename="stored.csv",
        stored_path=expected_path,
    )

    evidence = (
        db_session.query(Evidence)
        .filter(Evidence.id == result.evidence_id)
        .one()
    )

    assert result.evidence_id is not None
    assert result.evidence is evidence

    assert evidence.evidence_name == csv_file.name
    assert evidence.source_tool == "Autopsy"
    assert evidence.file_name == "stored.csv"
    assert evidence.file_path == expected_path
    assert evidence.file_hash == "a" * 64
    assert evidence.evidence_type == "MACB CSV"
    assert evidence.description == (
        "Autopsy MACB timeline CSV import."
    )


def test_new_evidence_is_not_automatically_assigned_to_investigation(
    db_session,
    tmp_path,
):
    csv_file = create_test_csv(tmp_path)

    result = import_test_csv(db_session, csv_file)

    assignment_count = (
        db_session.query(InvestigationEvidence)
        .filter(
            InvestigationEvidence.evidence_id == result.evidence_id
        )
        .count()
    )

    assert assignment_count == 0


def test_import_preserves_utc_timestamp_values(db_session, tmp_path):
    csv_file = create_test_csv(tmp_path)

    result = import_test_csv(db_session, csv_file)

    artifact = (
        db_session.query(MACBArtifact)
        .filter(
            MACBArtifact.import_id == result.id,
            MACBArtifact.name == "normal.txt",
        )
        .one()
    )

    assert artifact.modified_time.year == 2026
    assert artifact.modified_time.month == 1
    assert artifact.modified_time.day == 1
    assert artifact.modified_time.hour == 10


def test_import_persists_analysis_findings(db_session, tmp_path):
    csv_file = create_test_csv(tmp_path)

    result = import_test_csv(db_session, csv_file)

    findings = (
        db_session.query(MACBFinding)
        .join(MACBArtifact)
        .filter(MACBArtifact.import_id == result.id)
        .all()
    )

    assert result.finding_count == len(findings)
    assert any(
        finding.category == "timestamp_divergence"
        and finding.severity == "review"
        for finding in findings
    )


def test_unallocated_records_are_preserved_without_automatic_flagging(
    db_session,
    tmp_path,
):
    csv_file = create_test_csv(tmp_path)

    result = import_test_csv(db_session, csv_file)

    artifact = (
        db_session.query(MACBArtifact)
        .filter(
            MACBArtifact.import_id == result.id,
            MACBArtifact.name == "review.txt",
        )
        .one()
    )

    assert artifact.flags_dir == "Unallocated"
    assert artifact.flags_meta == "Unallocated"

    findings = (
        db_session.query(MACBFinding)
        .filter(MACBFinding.artifact_id == artifact.id)
        .all()
    )

    assert not any(
        finding.category == "unallocated_malicious"
        for finding in findings
    )


def test_separate_imports_remain_isolated(db_session, tmp_path):
    first_csv = create_test_csv(tmp_path, "first.csv")
    second_csv = create_test_csv(tmp_path, "second.csv")

    first = import_test_csv(
        db_session,
        first_csv,
        "first_stored.csv",
    )

    second = import_test_csv(
        db_session,
        second_csv,
        "second_stored.csv",
    )

    assert first.id != second.id
    assert first.evidence_id != second.evidence_id

    first_artifacts = (
        db_session.query(MACBArtifact)
        .filter(MACBArtifact.import_id == first.id)
        .count()
    )

    second_artifacts = (
        db_session.query(MACBArtifact)
        .filter(MACBArtifact.import_id == second.id)
        .count()
    )

    assert first_artifacts == 2
    assert second_artifacts == 2
    assert db_session.query(MACBImport).count() == 2
    assert db_session.query(Evidence).count() == 2

    first_evidence = (
        db_session.query(Evidence)
        .filter(Evidence.id == first.evidence_id)
        .one()
    )
    second_evidence = (
        db_session.query(Evidence)
        .filter(Evidence.id == second.evidence_id)
        .one()
    )

    assert first_evidence.file_name == "first_stored.csv"
    assert second_evidence.file_name == "second_stored.csv"


def test_invalid_sha256_is_rejected_without_database_changes(
    db_session,
    tmp_path,
):
    csv_file = create_test_csv(tmp_path)
    rows = list(parse_autopsy_macb_csv(csv_file))

    with pytest.raises(ValueError, match="SHA-256"):
        create_macb_import(
            db=db_session,
            source_filename=csv_file.name,
            stored_filename="stored.csv",
            stored_path=str((tmp_path / "stored.csv").resolve()),
            source_sha256="invalid",
            rows=rows,
        )

    assert db_session.query(Evidence).count() == 0
    assert db_session.query(MACBImport).count() == 0
    assert db_session.query(MACBArtifact).count() == 0
    assert db_session.query(MACBFinding).count() == 0


def test_database_failure_rolls_back_entire_import(
    db_session,
    tmp_path,
    monkeypatch,
):
    csv_file = create_test_csv(tmp_path)

    def fail_commit():
        raise RuntimeError("Simulated database commit failure")

    monkeypatch.setattr(db_session, "commit", fail_commit)

    with pytest.raises(
        RuntimeError,
        match="Simulated database commit failure",
    ):
        import_test_csv(db_session, csv_file)

    assert db_session.query(Evidence).count() == 0
    assert db_session.query(MACBImport).count() == 0
    assert db_session.query(MACBArtifact).count() == 0
    assert db_session.query(MACBFinding).count() == 0


def test_analysis_failure_rolls_back_evidence_and_import(
    db_session,
    tmp_path,
    monkeypatch,
):
    csv_file = create_test_csv(tmp_path)

    def fail_analysis(*args, **kwargs):
        raise RuntimeError("Simulated MACB analysis failure")

    monkeypatch.setattr(
        importer_service,
        "analyze_macb_row",
        fail_analysis,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated MACB analysis failure",
    ):
        import_test_csv(db_session, csv_file)

    assert db_session.query(Evidence).count() == 0
    assert db_session.query(MACBImport).count() == 0
    assert db_session.query(MACBArtifact).count() == 0
    assert db_session.query(MACBFinding).count() == 0
