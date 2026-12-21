
import hashlib
import uuid
from collections import Counter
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
    """Combine stored FTK metadata with extension-based triage."""

    classification = classify_file(artifact.file_path)

    return {
        "id": artifact.id,
        "evidence_id": artifact.evidence_id,
        "source_row_number": artifact.source_row_number,
        "filename": classification["filename"],
        "file_path": artifact.file_path,
        "md5": artifact.md5,
        "sha1": artifact.sha1,
        "extension": classification["extension"],
        "extension_status": classification["extension_status"],
        "category": classification["category"],
        "alternative_categories": classification[
            "alternative_categories"
        ],
        "recommendation": classification["recommendation"],
        "recommendation_reason": classification[
            "recommendation_reason"
        ],
    }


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

    category_counts = Counter()
    extension_counts = Counter()
    status_counts = Counter()
    recommendation_counts = Counter()

    total_artifacts = 0

    artifacts = (
        db.query(Artifact)
        .filter(Artifact.evidence_id == evidence_id)
        .order_by(Artifact.source_row_number.asc())
        .yield_per(1000)
    )

    for artifact in artifacts:
        result = _triage_artifact(artifact)

        total_artifacts += 1
        category_counts[result["category"]] += 1
        status_counts[result["extension_status"]] += 1
        recommendation_counts[result["recommendation"]] += 1

        extension = result["extension"] or "(no extension)"
        extension_counts[extension] += 1

    return {
        "evidence_id": evidence_id,
        "total_artifacts": total_artifacts,
        "category_counts": dict(sorted(category_counts.items())),
        "extension_status_counts": dict(sorted(status_counts.items())),
        "recommendation_counts": dict(
            sorted(recommendation_counts.items())
        ),
        "extension_counts": dict(
            sorted(extension_counts.items())
        ),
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

    Filtering is performed before pagination so that page totals
    represent the filtered results rather than raw database rows.
    """

    evidence = evidence_crud.get_evidence(db, evidence_id)

    if evidence is None:
        raise HTTPException(
            status_code=404,
            detail="Evidence record not found.",
        )

    category_filter = category.lower() if category else None
    status_filter = (
        extension_status.lower()
        if extension_status
        else None
    )
    recommendation_filter = (
        recommendation.lower()
        if recommendation
        else None
    )
    search_filter = search.strip().lower() if search else None

    total_matches = 0
    results = []

    artifacts = (
        db.query(Artifact)
        .filter(Artifact.evidence_id == evidence_id)
        .order_by(Artifact.source_row_number.asc())
        .yield_per(1000)
    )

    for artifact in artifacts:
        result = _triage_artifact(artifact)

        if (
            category_filter
            and result["category"].lower() != category_filter
        ):
            continue

        if (
            status_filter
            and result["extension_status"].lower() != status_filter
        ):
            continue

        if (
            recommendation_filter
            and result["recommendation"].lower()
            != recommendation_filter
        ):
            continue

        if search_filter:
            searchable_values = (
                result["filename"],
                result["file_path"],
                result["md5"],
                result["sha1"],
                result["extension"] or "",
            )

            if not any(
                search_filter in str(value).lower()
                for value in searchable_values
            ):
                continue

        if total_matches >= offset and len(results) < limit:
            results.append(result)

        total_matches += 1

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

        # Parse and validate every row before database insertion.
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

            artifacts_data.append(normalize_ftk_row(row))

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
