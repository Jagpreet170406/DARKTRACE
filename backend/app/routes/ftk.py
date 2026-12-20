import hashlib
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
from sqlalchemy.orm import Session

from app.core.config import EVIDENCE_ROOT, MAX_UPLOAD_SIZE_BYTES
from app.core.database import get_db
from app.core.security import verify_api_key

from app.crud import artifact as artifact_crud
from app.crud import evidence as evidence_crud

from app.schemas.evidence import (
    FTKArtifactSummaryResponse,
    FTKImportResponse,
)

from app.services.ftk.csv_parser import FTKCSVError, parse_ftk_csv
from app.services.ftk.validator import validate_ftk_row
from app.services.normalizer import normalize_ftk_row


router = APIRouter(
    prefix="/ftk",
    tags=["FTK"],
    dependencies=[Depends(verify_api_key)],
)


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
