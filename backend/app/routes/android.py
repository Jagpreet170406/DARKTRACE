import hashlib
import json
import uuid
from datetime import timezone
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
from app.models.android import AndroidArtifact, AndroidImport
from app.models.evidence import Evidence
from app.services.android.csv_parser import parse_android_csv
from app.services.android.importer import create_android_import


router = APIRouter(
    prefix="/android",
    tags=["Android"],
    dependencies=[Depends(verify_api_key)],
)


def _serialize_import(android_import: AndroidImport) -> dict:
    imported_at = android_import.imported_at

    if imported_at is not None:
        if imported_at.tzinfo is None:
            imported_at = imported_at.replace(tzinfo=timezone.utc)
        else:
            imported_at = imported_at.astimezone(timezone.utc)

    return {
        "id": android_import.id,
        "evidence_id": android_import.evidence_id,
        "source_tool": android_import.source_tool,
        "source_filename": android_import.source_filename,
        "stored_filename": android_import.stored_filename,
        "source_sha256": android_import.source_sha256,
        "record_count": android_import.record_count,
        "imported_at": (
            imported_at.isoformat().replace("+00:00", "Z")
            if imported_at
            else None
        ),
    }


def _serialize_artifact(artifact: AndroidArtifact) -> dict:
    try:
        raw_data = json.loads(artifact.raw_data)
    except (TypeError, json.JSONDecodeError):
        raw_data = {}

    if not isinstance(raw_data, dict):
        raw_data = {}

    return {
        "id": artifact.id,
        "import_id": artifact.import_id,
        "source_row_number": artifact.source_row_number,
        "artifact_type": artifact.artifact_type,
        "raw_data": raw_data,
        "imported_at": (
            artifact.imported_at.isoformat()
            if artifact.imported_at
            else None
        ),
    }


def _require_import(
    db: Session,
    import_id: int,
    evidence_id: int,
) -> AndroidImport:
    android_import = (
        db.query(AndroidImport)
        .filter(
            AndroidImport.id == import_id,
            AndroidImport.evidence_id == evidence_id,
        )
        .first()
    )

    if android_import is None:
        raise HTTPException(
            status_code=404,
            detail="Android import not found for the specified evidence.",
        )

    return android_import


@router.post("/import", status_code=201)
def import_android_csv(
    evidence_id: int | None = Form(default=None, gt=0),
    csv_file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Upload and preserve an Autopsy Android CSV export."""

    if not csv_file.filename:
        raise HTTPException(
            status_code=400,
            detail="A CSV filename is required.",
        )

    original_filename = Path(
        csv_file.filename.replace("\\", "/")
    ).name

    if (
        not original_filename
        or original_filename in {".", ".."}
        or len(original_filename) > 200
        or any(
            ord(character) < 32 or ord(character) == 127
            for character in original_filename
        )
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid CSV filename.",
        )

    if not original_filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=400,
            detail="Only CSV files are accepted.",
        )

    EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)

    stored_filename = f"android_{uuid.uuid4().hex}_{original_filename}"
    stored_path = EVIDENCE_ROOT / stored_filename

    file_hash = hashlib.sha256()
    total_bytes = 0

    try:
        with stored_path.open("xb") as destination:
            while True:
                chunk = csv_file.file.read(1024 * 1024)

                if not chunk:
                    break

                total_bytes += len(chunk)

                if total_bytes > MAX_UPLOAD_SIZE_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail="CSV upload exceeds the maximum allowed size.",
                    )

                file_hash.update(chunk)
                destination.write(chunk)

        if total_bytes == 0:
            raise HTTPException(
                status_code=422,
                detail="The uploaded CSV is empty.",
            )

        # The parser is consumed by the importer. A parsing error at any
        # point causes the database transaction to roll back.
        rows = parse_android_csv(stored_path)

        source_sha256 = file_hash.hexdigest()

        if evidence_id is None:
            evidence = Evidence(
                evidence_name=original_filename,
                source_tool="Autopsy",
                file_name=original_filename,
                file_path=str(stored_path),
                file_hash=source_sha256,
                evidence_type="Autopsy Android",
                description="Automatically created from an uploaded Autopsy Android CSV export.",
            )
            db.add(evidence)
            db.flush()
            evidence_id = evidence.id
        else:
            evidence = db.get(Evidence, evidence_id)

            if evidence is None:
                raise HTTPException(
                    status_code=404,
                    detail="Evidence record not found.",
                )

        android_import = create_android_import(
            db=db,
            evidence_id=evidence_id,
            source_filename=original_filename,
            stored_filename=stored_filename,
            source_sha256=source_sha256,
            rows=rows,
        )

        result = _serialize_import(android_import)
        result["message"] = "Android CSV imported successfully."

        return result

    except HTTPException:
        db.rollback()
        stored_path.unlink(missing_ok=True)
        raise

    except ValueError as error:
        db.rollback()
        stored_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    except Exception:
        db.rollback()
        stored_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=500,
            detail="Android import failed. No records were imported.",
        )

    finally:
        csv_file.file.close()


@router.get("/imports")
def get_android_imports(
    evidence_id: int = Query(..., gt=0),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """List Android imports belonging to one evidence record."""

    if db.get(Evidence, evidence_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Evidence record not found.",
        )

    query = db.query(AndroidImport).filter(
        AndroidImport.evidence_id == evidence_id
    )

    total = query.count()

    imports = (
        query
        .order_by(
            AndroidImport.imported_at.desc(),
            AndroidImport.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "evidence_id": evidence_id,
        "total": total,
        "limit": limit,
        "offset": offset,
        "results": [
            _serialize_import(item)
            for item in imports
        ],
    }


@router.get("/imports/{import_id}")
def get_android_import(
    import_id: int,
    evidence_id: int = Query(..., gt=0),
    db: Session = Depends(get_db),
):
    """Retrieve one Android import within its evidence record."""

    android_import = _require_import(
        db,
        import_id,
        evidence_id,
    )

    return _serialize_import(android_import)


@router.get("/imports/{import_id}/artifacts")
def get_android_artifacts(
    import_id: int,
    evidence_id: int = Query(..., gt=0),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=255),
    artifact_type: str | None = Query(default=None, max_length=64),
    db: Session = Depends(get_db),
):
    """Retrieve paginated Android records within one evidence import."""

    _require_import(db, import_id, evidence_id)

    query = (
        db.query(AndroidArtifact)
        .join(
            AndroidImport,
            AndroidArtifact.import_id == AndroidImport.id,
        )
        .filter(
            AndroidArtifact.import_id == import_id,
            AndroidImport.evidence_id == evidence_id,
        )
    )

    if search:
        search_value = search.strip()

        if search_value:
            query = query.filter(
                AndroidArtifact.raw_data.ilike(
                    f"%{search_value}%"
                )
            )

    if artifact_type:
        type_value = artifact_type.strip().lower()

        supported_types = {
            "messages",
            "call_logs",
            "contacts",
            "phone",
            "email",
            "unclassified",
        }

        if type_value not in supported_types:
            raise HTTPException(
                status_code=400,
                detail="Unsupported Android artifact type.",
            )

        query = query.filter(
            AndroidArtifact.artifact_type == type_value
        )

    total = query.count()

    artifacts = (
        query
        .order_by(AndroidArtifact.source_row_number.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "import_id": import_id,
        "evidence_id": evidence_id,
        "total": total,
        "limit": limit,
        "offset": offset,
        "results": [
            _serialize_artifact(item)
            for item in artifacts
        ],
    }

