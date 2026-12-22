import hashlib
import json
import uuid
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
)
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.config import EVIDENCE_ROOT, MAX_UPLOAD_SIZE_BYTES
from app.core.database import get_db
from app.core.security import verify_api_key

from app.crud import artifact as artifact_crud
from app.crud import evidence as evidence_crud

from app.models.artifact import Artifact

from app.schemas.evidence import (
    FTKArtifactSummaryResponse,
    FTKImportResponse,
)

from app.services.ftk.csv_parser import FTKCSVError, parse_ftk_csv
from app.services.ftk.triage import classify_file
from app.services.ftk.validator import validate_ftk_row
from app.services.normalizer import normalize_ftk_row


router = APIRouter(
    prefix="/ftk",
    tags=["FTK"],
    dependencies=[Depends(verify_api_key)],
)


def _triage_artifact(artifact: Artifact) -> dict:
    """Build a triage response from cached classification metadata."""

    alternative_categories = artifact.alternative_categories or "[]"

    try:
        alternative_categories = json.loads(alternative_categories)
    except (TypeError, json.JSONDecodeError):
        alternative_categories = []

    return {
        "id": artifact.id,
        "evidence_id": artifact.evidence_id,
        "source_row_number": artifact.source_row_number,
        "filename": artifact.filename,
        "file_path": artifact.file_path,
        "md5": artifact.md5,
        "sha1": artifact.sha1,
        "extension": artifact.extension,
        "extension_status": artifact.extension_status,
        "category": artifact.category,
        "alternative_categories": alternative_categories,
        "recommendation": artifact.recommendation,
        "recommendation_reason": artifact.recommendation_reason,
    }


def _apply_triage_metadata(artifact_data: dict) -> dict:
    """Classify an FTK artifact once and attach cached metadata."""

    classification = classify_file(artifact_data["file_path"])

    return {
        **artifact_data,
        "filename": classification["filename"],
        "extension": classification["extension"],
        "extension_status": classification["extension_status"],
        "category": classification["category"],
        "alternative_categories": json.dumps(
            classification["alternative_categories"]
        ),
        "recommendation": classification["recommendation"],
        "recommendation_reason": classification["recommendation_reason"],
    }


def _triage_query(
    db: Session,
    evidence_id: int,
    category: str | None = None,
    extension_status: str | None = None,
    recommendation: str | None = None,
    search: str | None = None,
):
    """Build a database-side FTK triage query."""

    query = db.query(Artifact).filter(
        Artifact.evidence_id == evidence_id
    )

    if category:
        query = query.filter(
            func.lower(Artifact.category) == category.lower()
        )

    if extension_status:
        query = query.filter(
            func.lower(Artifact.extension_status)
            == extension_status.lower()
        )

    if recommendation:
        query = query.filter(
            func.lower(Artifact.recommendation)
            == recommendation.lower()
        )

    if search:
        search_filter = search.strip().lower()

        if search_filter:
            query = query.filter(
                or_(
                    func.lower(Artifact.filename).contains(search_filter),
                    func.lower(Artifact.file_path).contains(search_filter),
                    func.lower(Artifact.md5).contains(search_filter),
                    func.lower(Artifact.sha1).contains(search_filter),
                    func.lower(Artifact.extension).contains(search_filter),
                )
            )

    return query


@router.get(
    "/evidence/{evidence_id}/artifacts",
    response_model=list[FTKArtifactSummaryResponse],
)
def get_ftk_artifacts(
    evidence_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Retrieve paginated FTK artifact summaries."""

    evidence = evidence_crud.get_evidence(db, evidence_id)

    if evidence is None:
        raise HTTPException(
            status_code=404,
            detail="Evidence record not found.",
        )

    return artifact_crud.get_artifacts_paginated(
        db=db,
        evidence_id=evidence_id,
        limit=limit,
        offset=offset,
    )


@router.get("/evidence/{evidence_id}/triage/summary")
def get_ftk_triage_summary(
    evidence_id: int,
    db: Session = Depends(get_db),
):
    """Return extension, category and recommendation counts."""

    evidence = evidence_crud.get_evidence(db, evidence_id)

    if evidence is None:
        raise HTTPException(
            status_code=404,
            detail="Evidence record not found.",
        )

    base_query = db.query(Artifact).filter(
        Artifact.evidence_id == evidence_id
    )

    total_artifacts = base_query.with_entities(
        func.count(Artifact.id)
    ).scalar() or 0

    category_rows = (
        base_query.with_entities(
            Artifact.category,
            func.count(Artifact.id),
        )
        .group_by(Artifact.category)
        .all()
    )

    status_rows = (
        base_query.with_entities(
            Artifact.extension_status,
            func.count(Artifact.id),
        )
        .group_by(Artifact.extension_status)
        .all()
    )

    recommendation_rows = (
        base_query.with_entities(
            Artifact.recommendation,
            func.count(Artifact.id),
        )
        .group_by(Artifact.recommendation)
        .all()
    )

    extension_rows = (
        base_query.with_entities(
            func.coalesce(
                Artifact.extension,
                "(no extension)",
            ),
            func.count(Artifact.id),
        )
        .group_by(Artifact.extension)
        .all()
    )

    category_counts = {
        key: count
        for key, count in category_rows
        if key is not None
    }

    status_counts = {
        key: count
        for key, count in status_rows
        if key is not None
    }

    recommendation_counts = {
        key: count
        for key, count in recommendation_rows
        if key is not None
    }

    extension_counts = {
        key: count
        for key, count in extension_rows
        if key is not None
    }

    return {
        "evidence_id": evidence_id,
        "total_artifacts": total_artifacts,
        "category_counts": dict(sorted(category_counts.items())),
        "extension_status_counts": dict(sorted(status_counts.items())),
        "recommendation_counts": dict(
            sorted(recommendation_counts.items())
        ),
        "extension_counts": dict(sorted(extension_counts.items())),
    }


@router.get("/evidence/{evidence_id}/triage")
def get_ftk_triage_results(
    evidence_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    category: str | None = Query(default=None, max_length=100),
    extension_status: str | None = Query(
        default=None,
        max_length=30,
    ),
    recommendation: str | None = Query(
        default=None,
        max_length=30,
    ),
    search: str | None = Query(default=None, max_length=255),
    db: Session = Depends(get_db),
):
    """
    Retrieve paginated and filterable FTK triage results.

    Filtering, counting and pagination are performed by the database.
    """

    evidence = evidence_crud.get_evidence(db, evidence_id)

    if evidence is None:
        raise HTTPException(
            status_code=404,
            detail="Evidence record not found.",
        )

    query = _triage_query(
        db=db,
        evidence_id=evidence_id,
        category=category.strip() if category else None,
        extension_status=(
            extension_status.strip()
            if extension_status
            else None
        ),
        recommendation=(
            recommendation.strip()
            if recommendation
            else None
        ),
        search=search,
    )

    total_matches = query.with_entities(
        func.count(Artifact.id)
    ).scalar() or 0

    artifacts = (
        query
        .order_by(Artifact.source_row_number.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    results = [
        _triage_artifact(artifact)
        for artifact in artifacts
    ]

    return {
        "evidence_id": evidence_id,
        "total": total_matches,
        "limit": limit,
        "offset": offset,
        "results": results,
    }


@router.post(
    "/import",
    response_model=FTKImportResponse,
    status_code=201,
)
def import_ftk_csv(
    evidence_name: str = Form(...),
    source_tool: str = Form("FTK Imager"),
    evidence_type: str = Form("Hash List"),
    description: str | None = Form(None),
    csv_file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Validate and import an FTK CSV hash-list export."""

    if not csv_file.filename:
        raise HTTPException(
            status_code=400,
            detail="A CSV filename is required.",
        )

    original_filename = Path(
        csv_file.filename.replace("\\", "/")
    ).name

    if not original_filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=400,
            detail="Only CSV files are accepted.",
        )

    EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)

    stored_filename = f"{uuid.uuid4().hex}_{original_filename}"
    stored_path = EVIDENCE_ROOT / stored_filename

    file_hash = hashlib.sha256()
    validation_errors = []
    artifacts_data = []
    total_bytes = 0

    try:
        # Save the original CSV and calculate its SHA-256 hash.
        with stored_path.open("wb") as destination:
            while chunk := csv_file.file.read(1024 * 1024):
                total_bytes += len(chunk)

                if total_bytes > MAX_UPLOAD_SIZE_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail="CSV upload exceeds the maximum allowed size.",
                    )

                file_hash.update(chunk)
                destination.write(chunk)

        # Parse, validate and classify every row before database insertion.
        for row in parse_ftk_csv(stored_path):
            issues = validate_ftk_row(row)

            if issues:
                validation_errors.extend(
                    {
                        "row_number": issue.row_number,
                        "field": issue.field,
                        "message": issue.message,
                    }
                    for issue in issues
                )
                continue

            normalized_artifact = normalize_ftk_row(row)

            artifacts_data.append(
                _apply_triage_metadata(normalized_artifact)
            )

        if validation_errors:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "FTK CSV validation failed. No records were imported.",
                    "errors": validation_errors,
                },
            )

        if not artifacts_data:
            raise HTTPException(
                status_code=422,
                detail="The CSV contains no artifact records.",
            )

        evidence_data = {
            "evidence_name": evidence_name,
            "source_tool": source_tool,
            "file_name": original_filename,
            "file_path": str(stored_path.resolve()),
            "file_hash": file_hash.hexdigest(),
            "evidence_type": evidence_type,
            "description": description,
        }

        db_evidence = evidence_crud.create_ftk_import(
            db=db,
            evidence_data=evidence_data,
            artifacts_data=artifacts_data,
        )

        return {
            "evidence": db_evidence,
            "imported_artifacts": len(artifacts_data),
        }

    except FTKCSVError as error:
        stored_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    except HTTPException:
        stored_path.unlink(missing_ok=True)
        raise

    except Exception:
        stored_path.unlink(missing_ok=True)
        raise

    finally:
        csv_file.file.close()
