
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import verify_api_key
from app.crud import registry as registry_crud
from app.schemas.registry import (
    RegistryArtifactResponse,
    RegistryImportResponse,
)
from app.services.registry.orchestrator import (
    ALLOWED_RECMD_BATCHES,
    DEFAULT_RECMD_BATCH,
    RegistryOrchestrationError,
    run_registry_analysis,
)


router = APIRouter(
    prefix="/registry",
    tags=["Windows Registry"],
    dependencies=[Depends(verify_api_key)],
)


class RegistryArtifactImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    artifacts: list[dict] = Field(
        min_length=1,
        max_length=10000,
    )


class RegistryAnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_recmd: bool = True
    run_sbecmd: bool = True

    batch_file: str = Field(
        default=DEFAULT_RECMD_BATCH,
        min_length=1,
        max_length=255,
    )

    timeout_seconds: int = Field(
        default=300,
        ge=1,
        le=1800,
    )


class RegistryAnalysisResponse(BaseModel):
    evidence_id: int
    run_id: str
    source_tools: list[str]
    imported_artifacts: int
    rows_skipped: int


@router.post(
    "/evidence/{evidence_id}/analyze",
    response_model=RegistryAnalysisResponse,
    status_code=status.HTTP_200_OK,
)
def analyze_registry_evidence(
    evidence_id: int,
    payload: RegistryAnalysisRequest,
    db: Session = Depends(get_db),
):
    if not payload.run_recmd and not payload.run_sbecmd:
        raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail="At least one Registry analysis tool must be selected.",
    )

    if payload.run_recmd and payload.batch_file not in ALLOWED_RECMD_BATCHES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="The selected RECmd batch is not approved.",
        )

    try:
        result = run_registry_analysis(
            db=db,
            evidence_id=evidence_id,
            run_recmd=payload.run_recmd,
            run_sbecmd=payload.run_sbecmd,
            batch_file=payload.batch_file,
            timeout_seconds=payload.timeout_seconds,
        )

    except RegistryOrchestrationError as exc:
        if str(exc) == "Evidence record not found.":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Evidence record not found.",
            ) from exc

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Registry analysis could not be completed.",
        ) from exc

    return RegistryAnalysisResponse(
        evidence_id=result.evidence_id,
        run_id=result.run_id,
        source_tools=list(result.source_tools),
        imported_artifacts=result.imported_artifacts,
        rows_skipped=result.rows_skipped,
    )


@router.post(
    "/evidence/{evidence_id}/artifacts",
    response_model=RegistryImportResponse,
    status_code=status.HTTP_201_CREATED,
)
def import_registry_artifacts(
    evidence_id: int,
    payload: RegistryArtifactImportRequest,
    db: Session = Depends(get_db),
):
    try:
        artifacts = registry_crud.create_registry_artifacts(
            db=db,
            evidence_id=evidence_id,
            artifacts_data=payload.artifacts,
        )

    except ValueError as exc:
        if str(exc) == "Evidence record not found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Evidence record not found",
            ) from exc

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    source_tools = sorted({
        artifact.source_tool for artifact in artifacts
    })

    source_tool = (
        source_tools[0]
        if len(source_tools) == 1
        else "multiple"
    )

    return RegistryImportResponse(
        evidence_id=evidence_id,
        imported_artifacts=len(artifacts),
        source_tool=source_tool,
    )


@router.get(
    "/evidence/{evidence_id}/artifacts",
    response_model=list[RegistryArtifactResponse],
)
def list_registry_artifacts(
    evidence_id: int,
    db: Session = Depends(get_db),
):
    from app.models.evidence import Evidence

    evidence = (
        db.query(Evidence)
        .filter(Evidence.id == evidence_id)
        .first()
    )

    if evidence is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence record not found",
        )

    return registry_crud.get_registry_artifacts(
        db=db,
        evidence_id=evidence_id,
    )


@router.get(
    "/evidence/{evidence_id}/artifacts/{artifact_id}",
    response_model=RegistryArtifactResponse,
)
def get_registry_artifact(
    evidence_id: int,
    artifact_id: int,
    db: Session = Depends(get_db),
):
    from app.models.evidence import Evidence

    evidence = (
        db.query(Evidence)
        .filter(Evidence.id == evidence_id)
        .first()
    )

    if evidence is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence record not found",
        )

    artifact = registry_crud.get_registry_artifact(
        db=db,
        artifact_id=artifact_id,
        evidence_id=evidence_id,
    )

    if artifact is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Registry artifact not found",
        )

    return artifact

