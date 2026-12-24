
import csv
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.database import Base
from app.models.artifact import Artifact
from app.models.evidence import Evidence
from app.services.ftk.importer import import_ftk_csv


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )

    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def create_test_evidence(db):
    evidence = Evidence(
        evidence_name="Synthetic FTK Batch Test",
        source_tool="FTK Imager",
        file_name="synthetic.E01",
        file_path="/test/evidence/synthetic.E01",
        file_hash="a" * 64,
        evidence_type="Synthetic Benchmark",
        description="Batch rollback integration test",
    )

    db.add(evidence)
    db.commit()
    db.refresh(evidence)

    return evidence


def test_failure_after_first_batch_rolls_back_entire_import(
    db_session,
    tmp_path,
):
    evidence = create_test_evidence(db_session)

    # Establish a previously committed artifact.
    existing = Artifact(
        evidence_id=evidence.id,
        md5="a" * 32,
        sha1="b" * 40,
        file_path="previously_imported.txt",
        source_row_number=2,
    )
    db_session.add(existing)
    db_session.commit()
    db_session.refresh(existing)

    existing_id = existing.id

    csv_path = tmp_path / "batch_rollback.csv"

    # Generate 1,001 valid records followed by an invalid record.
    # The first 1,000 records should be executed as one batch.
    with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["MD5", "SHA1", "FileNames"])

        for index in range(1001):
            writer.writerow([
                f"{index + 1:032x}",
                f"{index + 1:040x}",
                f"synthetic_file_{index}.txt",
            ])

        writer.writerow([
            "INVALID",
            "c" * 40,
            "invalid_file.txt",
        ])

    with pytest.raises(ValueError, match="Validation failed"):
        import_ftk_csv(db_session, evidence.id, csv_path)

    # The previously committed artifact must remain.
    artifacts = (
        db_session.query(Artifact)
        .filter(Artifact.evidence_id == evidence.id)
        .all()
    )

    assert len(artifacts) == 1
    assert artifacts[0].id == existing_id
    assert artifacts[0].file_path == "previously_imported.txt"
