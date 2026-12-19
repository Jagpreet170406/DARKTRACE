
from sqlalchemy.orm import Session

from app.models.evidence import Evidence
from app.models.artifact import Artifact
from app.schemas.evidence import EvidenceCreate


def create_evidence(db: Session, evidence: EvidenceCreate):
    db_evidence = Evidence(
        evidence_name=evidence.evidence_name,
        source_tool=evidence.source_tool,
        file_name=evidence.file_name,
        file_path=evidence.file_path,
        file_hash=evidence.file_hash,
        evidence_type=evidence.evidence_type,
        description=evidence.description,
    )

    db.add(db_evidence)
    db.commit()
    db.refresh(db_evidence)

    return db_evidence


def create_ftk_import(
    db: Session,
    evidence_data: dict,
    artifacts_data: list[dict],
):
    """Create evidence and its FTK artifacts atomically."""

    try:
        db_evidence = Evidence(**evidence_data)
        db.add(db_evidence)
        db.flush()

        for artifact_data in artifacts_data:
            db_artifact = Artifact(
                evidence_id=db_evidence.id,
                **artifact_data,
            )
            db.add(db_artifact)

        db.commit()
        db.refresh(db_evidence)

        return db_evidence

    except Exception:
        db.rollback()
        raise


def get_evidence(db: Session, evidence_id: int):
    return (
        db.query(Evidence)
        .filter(Evidence.id == evidence_id)
        .first()
    )


def get_all_evidence(db: Session):
    return (
        db.query(Evidence)
        .order_by(Evidence.imported_at.desc())
        .all()
    )