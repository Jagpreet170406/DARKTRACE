
from sqlalchemy.orm import Session

from app.models.evidence import Evidence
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
