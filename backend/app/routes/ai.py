import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import verify_api_key
from app.models.investigation import Investigation
from app.models.investigation_evidence import InvestigationEvidence
from app.schemas.ai import (
    AIAskRequest,
    AIAskResponse,
    AIHealthResponse,
    EvidenceIndexResponse,
)
from app.services.ai.indexing import index_evidence_documents
from app.services.ai.vector_store import delete_evidence_documents
from app.services.ai.ollama_client import (
    EMBEDDING_MODEL,
    LLM_MODEL,
    OllamaError,
    check_ollama,
)
from app.services.ai.rag_service import ask_question


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/ai",
    tags=["AI"],
    dependencies=[Depends(verify_api_key)],
)


def _model_is_available(models: list, expected_model: str) -> bool:
    """Check whether an exact configured model is installed."""

    for model in models:
        if not isinstance(model, dict):
            continue

        name = model.get("name") or model.get("model")

        if isinstance(name, str) and name == expected_model:
            return True

    return False


@router.get(
    "/health",
    response_model=AIHealthResponse,
)
def ai_health():
    """Return safe local AI service health information."""

    try:
        data = check_ollama()
        models = data.get("models", [])

        llm_available = _model_is_available(models, LLM_MODEL)
        embedding_available = _model_is_available(models, EMBEDDING_MODEL)

        return {
            "status": (
                "available"
                if llm_available and embedding_available
                else "unavailable"
            ),
            "ollama_connected": True,
            "llm_model": LLM_MODEL,
            "llm_model_available": llm_available,
            "embedding_model": EMBEDDING_MODEL,
            "embedding_model_available": embedding_available,
        }

    except OllamaError:
        logger.warning("Local Ollama service is unavailable.")

        return {
            "status": "unavailable",
            "ollama_connected": False,
            "llm_model": LLM_MODEL,
            "llm_model_available": False,
            "embedding_model": EMBEDDING_MODEL,
            "embedding_model_available": False,
        }

    except Exception:
        logger.exception("Unexpected local AI health-check failure.")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Local AI health check failed.",
        )

@router.post(
    "/investigations/{investigation_id}/evidence/{evidence_id}/index",
    response_model=EvidenceIndexResponse,
)
def index_investigation_evidence(
    investigation_id: str,
    evidence_id: int,
    db: Session = Depends(get_db),
):
    """Index evidence only when assigned to the requested investigation."""

    if not investigation_id.strip() or len(investigation_id) > 128:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid investigation identifier.",
        )

    if evidence_id <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid evidence identifier.",
        )

    investigation = (
        db.query(Investigation)
        .filter(Investigation.id == investigation_id)
        .first()
    )

    if investigation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Investigation not found.",
        )

    assignment = (
        db.query(InvestigationEvidence)
        .filter(
            InvestigationEvidence.investigation_id == investigation_id,
            InvestigationEvidence.evidence_id == evidence_id,
        )
        .first()
    )

    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence is not assigned to this investigation.",
        )

    claim = db.execute(
        update(InvestigationEvidence)
        .where(
            InvestigationEvidence.id == assignment.id,
            InvestigationEvidence.index_status.in_(
                ["assigned_not_indexed", "indexing_failed"]
            ),
        )
        .values(
            index_status="indexing",
            indexed_at=None,
            index_error=None,
            document_count=0,
        )
        .execution_options(synchronize_session=False)
    )

    if claim.rowcount != 1:
        db.rollback()

        current_assignment = (
            db.query(InvestigationEvidence)
            .filter(
                InvestigationEvidence.id == assignment.id
            )
            .first()
        )

        if (
            current_assignment is not None
            and current_assignment.index_status == "indexed"
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Evidence has already been indexed.",
            )

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Evidence indexing is already in progress.",
        )

    db.commit()

    try:
        document_count = index_evidence_documents(
            db=db,
            case_id=investigation_id,
            evidence_id=evidence_id,
        )

        if type(document_count) is not int or document_count < 0:
            raise ValueError("Invalid indexing result.")

        if document_count == 0:
            raise ValueError("No supported evidence documents were produced.")

        completed_at = datetime.now(timezone.utc)

        result = db.execute(
            update(InvestigationEvidence)
            .where(
                InvestigationEvidence.id == assignment.id,
                InvestigationEvidence.index_status == "indexing",
            )
            .values(
                index_status="indexed",
                indexed_at=completed_at,
                index_error=None,
                document_count=document_count,
            )
            .execution_options(synchronize_session=False)
        )

        if result.rowcount != 1:
            raise RuntimeError("Indexing assignment state changed unexpectedly.")

        db.commit()

        return {
            "assignment_id": assignment.id,
            "investigation_id": investigation_id,
            "evidence_id": evidence_id,
            "index_status": "indexed",
            "document_count": document_count,
            "indexed_at": completed_at,
            "index_error": None,
        }

    except Exception:
        logger.exception(
            "Evidence indexing failed for assignment %s.",
            assignment.id,
        )

        db.rollback()

        try:
            delete_evidence_documents(
                investigation_id,
                evidence_id,
            )
        except Exception:
            logger.exception(
                "Vector cleanup failed for evidence %s in investigation %s.",
                evidence_id,
                investigation_id,
            )

        safe_error = (
            "Evidence indexing failed. Check local AI service "
            "availability and backend logs."
        )

        db.execute(
            update(InvestigationEvidence)
            .where(
                InvestigationEvidence.id == assignment.id,
                InvestigationEvidence.index_status == "indexing",
            )
            .values(
                index_status="indexing_failed",
                indexed_at=None,
                index_error=safe_error,
                document_count=0,
            )
            .execution_options(synchronize_session=False)
        )

        db.commit()

        return {
            "assignment_id": assignment.id,
            "investigation_id": investigation_id,
            "evidence_id": evidence_id,
            "index_status": "indexing_failed",
            "document_count": 0,
            "indexed_at": None,
            "index_error": safe_error,
        }


@router.post(
    "/ask",
    response_model=AIAskResponse,
)
def ask_investigation_question(
    data: AIAskRequest,
    db: Session = Depends(get_db),
):
    """Ask a question using only indexed evidence for one investigation."""

    investigation_id = data.investigation_id

    investigation = (
        db.query(Investigation)
        .filter(Investigation.id == investigation_id)
        .first()
    )

    if investigation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Investigation not found.",
        )

    indexed_assignments = (
        db.query(InvestigationEvidence.evidence_id)
        .filter(
            InvestigationEvidence.investigation_id == investigation_id,
            InvestigationEvidence.index_status == "indexed",
            InvestigationEvidence.document_count > 0,
        )
        .all()
    )

    indexed_evidence_ids = {
        row[0] for row in indexed_assignments
    }

    if not indexed_evidence_ids:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This investigation has no successfully indexed evidence.",
        )

    return ask_question(
        question=data.question,
        case_id=investigation_id,
        indexed_evidence_ids=indexed_evidence_ids,
        top_k=data.top_k,
    )


