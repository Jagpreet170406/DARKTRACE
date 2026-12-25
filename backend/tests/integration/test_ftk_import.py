import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.database import Base
from app.models.evidence import Evidence
from app.models.artifact import Artifact
from app.services.ftk.importer import import_ftk_csv


@pytest.fixture
def db_session():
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

    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


def create_test_evidence(db_session):
    evidence = Evidence(
        evidence_name="Synthetic FTK Test Evidence",
        source_tool="FTK Imager",
        file_name="synthetic.E01",
        file_path="/test/evidence/synthetic.E01",
        file_hash="a" * 40,
        evidence_type="Disk Image",
        description="Synthetic integration test",
    )

    db_session.add(evidence)
    db_session.commit()
    db_session.refresh(evidence)

    return evidence


def write_valid_csv(tmp_path, filename="valid_ftk.csv"):
    csv_file = tmp_path / filename

    csv_file.write_text(
        "MD5,SHA1,FileNames\n"
        '"6f88afa83887559fb29f29be4e600783",'
        '"06c4b248d62b26d28966d5eb8b31c50c0eb5d01b",'
        '"Partition1\\System\\file1.txt"\n'
        '"754922f2c7a050e068b4bfe40161dbf2",'
        '"16132ee0f52e8680e1f79ecf44a66fedf57829e2",'
        '"Partition1\\System\\file2.txt"\n',
        encoding="utf-8",
    )

    return csv_file


def test_import_valid_ftk_csv(db_session, tmp_path):
    evidence = create_test_evidence(db_session)
    csv_file = write_valid_csv(tmp_path)

    result = import_ftk_csv(
        db_session,
        evidence.id,
        csv_file,
    )

    artifacts = (
        db_session.query(Artifact)
        .filter(Artifact.evidence_id == evidence.id)
        .order_by(Artifact.source_row_number)
        .all()
    )

    assert result["imported_count"] == 2
    assert len(artifacts) == 2
    assert artifacts[0].source_row_number == 2
    assert artifacts[1].source_row_number == 3
    assert artifacts[0].file_path == "Partition1\\System\\file1.txt"
    assert all(a.evidence_id == evidence.id for a in artifacts)


def test_invalid_row_rolls_back_entire_import(db_session, tmp_path):
    evidence = create_test_evidence(db_session)

    csv_file = tmp_path / "invalid_ftk.csv"

    csv_file.write_text(
        "MD5,SHA1,FileNames\n"
        '"6f88afa83887559fb29f29be4e600783",'
        '"06c4b248d62b26d28966d5eb8b31c50c0eb5d01b",'
        '"valid.txt"\n'
        '"INVALID",'
        '"16132ee0f52e8680e1f79ecf44a66fedf57829e2",'
        '"invalid.txt"\n',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Validation failed"):
        import_ftk_csv(db_session, evidence.id, csv_file)

    assert db_session.query(Artifact).count() == 0


def test_failed_import_preserves_existing_artifacts(db_session, tmp_path):
    evidence = create_test_evidence(db_session)

    initial_csv = tmp_path / "initial.csv"

    initial_csv.write_text(
        "MD5,SHA1,FileNames\n"
        '"6f88afa83887559fb29f29be4e600783",'
        '"06c4b248d62b26d28966d5eb8b31c50c0eb5d01b",'
        '"existing_evidence.txt"\n',
        encoding="utf-8",
    )

    import_ftk_csv(db_session, evidence.id, initial_csv)

    existing = (
        db_session.query(Artifact)
        .filter(Artifact.evidence_id == evidence.id)
        .one()
    )

    original_values = (
        existing.md5,
        existing.sha1,
        existing.file_path,
        existing.source_row_number,
    )

    failed_csv = tmp_path / "failed_import.csv"

    failed_csv.write_text(
        "MD5,SHA1,FileNames\n"
        '"754922f2c7a050e068b4bfe40161dbf2",'
        '"16132ee0f52e8680e1f79ecf44a66fedf57829e2",'
        '"new_file.txt"\n'
        '"INVALID",'
        '"16132ee0f52e8680e1f79ecf44a66fedf57829e2",'
        '"invalid_file.txt"\n',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Validation failed"):
        import_ftk_csv(db_session, evidence.id, failed_csv)

    artifacts = (
        db_session.query(Artifact)
        .filter(Artifact.evidence_id == evidence.id)
        .all()
    )

    assert len(artifacts) == 1

    assert (
        artifacts[0].md5,
        artifacts[0].sha1,
        artifacts[0].file_path,
        artifacts[0].source_row_number,
    ) == original_values


def test_duplicate_ftk_rows_are_preserved(db_session, tmp_path):
    evidence = create_test_evidence(db_session)

    csv_file = tmp_path / "duplicate_rows.csv"

    csv_file.write_text(
        "MD5,SHA1,FileNames\n"
        '"6f88afa83887559fb29f29be4e600783",'
        '"06c4b248d62b26d28966d5eb8b31c50c0eb5d01b",'
        '"duplicate.txt"\n'
        '"6f88afa83887559fb29f29be4e600783",'
        '"06c4b248d62b26d28966d5eb8b31c50c0eb5d01b",'
        '"duplicate.txt"\n',
        encoding="utf-8",
    )

    result = import_ftk_csv(db_session, evidence.id, csv_file)

    artifacts = (
        db_session.query(Artifact)
        .filter(Artifact.evidence_id == evidence.id)
        .order_by(Artifact.source_row_number)
        .all()
    )

    assert result["imported_count"] == 2
    assert len(artifacts) == 2

    assert artifacts[0].file_path == artifacts[1].file_path
    assert artifacts[0].md5 == artifacts[1].md5

    assert artifacts[0].source_row_number == 2
    assert artifacts[1].source_row_number == 3

    assert artifacts[0].id != artifacts[1].id


def test_malformed_csv_rolls_back_entire_import(db_session, tmp_path):
    evidence = create_test_evidence(db_session)

    # First import a valid record so we can verify that a later
    # parsing failure does not damage previously imported evidence.
    initial_csv = tmp_path / "initial_before_malformed.csv"

    initial_csv.write_text(
        "MD5,SHA1,FileNames\n"
        '"6f88afa83887559fb29f29be4e600783",'
        '"06c4b248d62b26d28966d5eb8b31c50c0eb5d01b",'
        '"existing_evidence.txt"\n',
        encoding="utf-8",
    )

    import_ftk_csv(db_session, evidence.id, initial_csv)

    existing = (
        db_session.query(Artifact)
        .filter(Artifact.evidence_id == evidence.id)
        .one()
    )

    original_values = (
        existing.md5,
        existing.sha1,
        existing.file_path,
        existing.source_row_number,
    )

    # The first row is valid, but the second row contains
    # unterminated CSV quoting.
    csv_file = tmp_path / "malformed_ftk.csv"

    csv_file.write_text(
        "MD5,SHA1,FileNames\n"
        '"754922f2c7a050e068b4bfe40161dbf2",'
        '"16132ee0f52e8680e1f79ecf44a66fedf57829e2",'
        '"valid_before_parse_error.txt"\n'
        '"6f88afa83887559fb29f29be4e600783",'
        '"06c4b248d62b26d28966d5eb8b31c50c0eb5d01b",'
        '"unterminated_filename\n',
        encoding="utf-8",
    )

    from app.services.ftk.csv_parser import FTKCSVError

    with pytest.raises(FTKCSVError):
        import_ftk_csv(db_session, evidence.id, csv_file)

    artifacts = (
        db_session.query(Artifact)
        .filter(Artifact.evidence_id == evidence.id)
        .all()
    )

    # The failed import must not add partial records or modify
    # any previously committed forensic artifacts.
    assert len(artifacts) == 1

    assert (
        artifacts[0].md5,
        artifacts[0].sha1,
        artifacts[0].file_path,
        artifacts[0].source_row_number,
    ) == original_values


def test_import_rejects_nonexistent_evidence(db_session, tmp_path):
    csv_file = tmp_path / "empty_ftk.csv"

    csv_file.write_text(
        "MD5,SHA1,FileNames\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="does not exist"):
        import_ftk_csv(db_session, 9999, csv_file)

    assert db_session.query(Artifact).count() == 0
