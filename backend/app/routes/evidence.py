
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.crud import evidence as evidence_crud
from app.schemas.evidence import EvidenceCreate, EvidenceResponse, EvidenceSummaryResponse

from app.core.security import verify_api_key

router = APIRouter(
    prefix="/evidence",
    tags=["Evidence"],
    dependencies=[Depends(verify_api_key)],
)


@router.post(
    "/",
    response_model=EvidenceResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_evidence(
    evidence: EvidenceCreate,
    db: Session = Depends(get_db),
):
    return evidence_crud.create_evidence(db, evidence)


@router.get(
    "/",
    response_model=list[EvidenceSummaryResponse],
)
def get_all_evidence(
    db: Session = Depends(get_db),
):
    return evidence_crud.get_all_evidence(db)


@router.get(
    "/{evidence_id}",
    response_model=EvidenceSummaryResponse,
)
def get_evidence(
    evidence_id: int,
    db: Session = Depends(get_db),
):
    evidence = evidence_crud.get_evidence(db, evidence_id)

    if evidence is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence record not found",
        )

    return evidence
