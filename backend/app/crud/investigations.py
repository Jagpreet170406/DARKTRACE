from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.evidence import Evidence
from app.models.investigation import Investigation
from app.models.investigation_evidence import InvestigationEvidence


def create_investigation(db: Session, name: str, description: str | None = None):
    investigation = Investigation(
        name=name.strip(),
        description=description.strip() if description else None,
    )
    db.add(investigation)
    db.commit()
    db.refresh(investigation)
    return investigation


def get_investigations(db: Session):
    return (
        db.query(Investigation)
        .order_by(Investigation.created_at.desc())
        .all()
    )


def get_investigation(db: Session, investigation_id: str):
    return (
        db.query(Investigation)
        .filter(Investigation.id == investigation_id)
        .first()
    )


def get_unassigned_evidence(db: Session):
    assigned_ids = select(InvestigationEvidence.evidence_id)

    return (
        db.query(Evidence)
        .filter(~Evidence.id.in_(assigned_ids))
        .order_by(Evidence.imported_at.desc())
        .all()
    )


def get_assigned_evidence(db: Session, investigation_id: str):
    return (
        db.query(Evidence)
        .join(
            InvestigationEvidence,
            InvestigationEvidence.evidence_id == Evidence.id,
        )
        .filter(
            InvestigationEvidence.investigation_id == investigation_id
        )
        .order_by(Evidence.imported_at.desc())
        .all()
    )


def assign_evidence(
    db: Session,
    investigation_id: str,
    evidence_id: int,
):
    investigation = get_investigation(db, investigation_id)
    if investigation is None:
        return None, "investigation_not_found"

    evidence = (
        db.query(Evidence)
        .filter(Evidence.id == evidence_id)
        .first()
    )
    if evidence is None:
        return None, "evidence_not_found"

    existing = (
        db.query(InvestigationEvidence)
        .filter(InvestigationEvidence.evidence_id == evidence_id)
        .first()
    )
    if existing is not None:
        return None, "evidence_already_assigned"

    assignment = InvestigationEvidence(
        investigation_id=investigation_id,
        evidence_id=evidence_id,
    )

    try:
        db.add(assignment)
        db.commit()
        db.refresh(assignment)
        return assignment, None
    except SQLAlchemyError:
        db.rollback()
        raise
