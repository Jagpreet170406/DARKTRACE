from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import verify_api_key
from app.crud import investigations as investigation_crud
from app.models.evidence import Evidence
from app.models.investigation_evidence import InvestigationEvidence
from app.schemas.investigation import (
    InvestigationCreate,
    InvestigationResponse,
    EvidenceAssignmentCreate,
    EvidenceAssignmentResponse,
    EvidenceSummaryResponse,
    AssignedEvidenceResponse,
)


router = APIRouter(
    prefix="/investigations",
    tags=["Investigations"],
    dependencies=[Depends(verify_api_key)],
)


@router.post(
    "/",
    response_model=InvestigationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_investigation(
    data: InvestigationCreate,
    db: Session = Depends(get_db),
):
    name = data.name.strip()

    if not name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Investigation name cannot be empty.",
        )

    return investigation_crud.create_investigation(
        db,
        name,
        data.description,
    )


@router.get(
    "/",
    response_model=list[InvestigationResponse],
)
def list_investigations(
    db: Session = Depends(get_db),
):
    return investigation_crud.get_investigations(db)


@router.get(
    "/unassigned-evidence",
    response_model=list[EvidenceSummaryResponse],
)
def list_unassigned_evidence(
    db: Session = Depends(get_db),
):
    return investigation_crud.get_unassigned_evidence(db)


@router.get(
    "/{investigation_id}/evidence",
    response_model=list[AssignedEvidenceResponse],
)
def list_assigned_evidence(
    investigation_id: str,
    db: Session = Depends(get_db),
):
    investigation = investigation_crud.get_investigation(
        db,
        investigation_id,
    )

    if investigation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Investigation not found.",
        )

    records = (
        db.query(Evidence, InvestigationEvidence)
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

    return [
        {
            "evidence": evidence,
            "assignment": assignment,
        }
        for evidence, assignment in records
    ]


@router.post(
    "/{investigation_id}/evidence",
    response_model=EvidenceAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def assign_evidence(
    investigation_id: str,
    data: EvidenceAssignmentCreate,
    db: Session = Depends(get_db),
):
    try:
        assignment, error = investigation_crud.assign_evidence(
            db,
            investigation_id,
            data.evidence_id,
        )
    except IntegrityError:
        db.rollback()

        existing_assignment = (
            db.query(InvestigationEvidence)
            .filter(
                InvestigationEvidence.evidence_id == data.evidence_id
            )
            .first()
        )

        if existing_assignment is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Evidence is already assigned to an investigation.",
            )

        raise

    if error == "investigation_not_found":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Investigation not found.",
        )

    if error == "evidence_not_found":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence record not found.",
        )

    if error == "evidence_already_assigned":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Evidence is already assigned to an investigation.",
        )

    return assignment


