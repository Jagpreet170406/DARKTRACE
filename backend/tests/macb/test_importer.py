
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.database import Base
from app.models.macb import MACBArtifact, MACBFinding, MACBImport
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


def import_test_csv(db_session, csv_file, stored_filename="stored.csv"):
    rows = list(parse_autopsy_macb_csv(csv_file))

    return create_macb_import(
        db=db_session,
        source_filename=csv_file.name,
        stored_filename=stored_filename,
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
            source_sha256="invalid",
            rows=rows,
        )

    assert db_session.query(MACBImport).count() == 0
    assert db_session.query(MACBArtifact).count() == 0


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

    assert db_session.query(MACBImport).count() == 0
    assert db_session.query(MACBArtifact).count() == 0
    assert db_session.query(MACBFinding).count() == 0
