
import hashlib
import json
import uuid
from datetime import timezone
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
)
from sqlalchemy.orm import Session

from app.core.config import EVIDENCE_ROOT, MAX_UPLOAD_SIZE_BYTES
from app.core.database import get_db
from app.core.security import verify_api_key

from app.models.macb import MACBArtifact, MACBFinding, MACBImport

from app.services.macb.csv_parser import (
    MACBCSVError,
    parse_autopsy_macb_csv,
)
from app.services.macb.importer import create_macb_import


router = APIRouter(
    prefix="/macb",
    tags=["MACB"],
    dependencies=[Depends(verify_api_key)],
)


def _serialize_import(macb_import: MACBImport) -> dict:
    imported_at = macb_import.imported_at

    if imported_at is not None:
        if imported_at.tzinfo is None:
            imported_at = imported_at.replace(tzinfo=timezone.utc)
        else:
            imported_at = imported_at.astimezone(timezone.utc)

    return {
        "id": macb_import.id,
        "evidence_id": macb_import.evidence_id,
        "source_filename": macb_import.source_filename,
        "stored_filename": macb_import.stored_filename,
        "source_tool": macb_import.source_tool,
        "source_sha256": macb_import.source_sha256,
        "imported_at": (
            imported_at.isoformat().replace("+00:00", "Z")
            if imported_at
            else None
        ),
        "record_count": macb_import.record_count,
        "finding_count": macb_import.finding_count,
    }


def _serialize_artifact(artifact: MACBArtifact) -> dict:
    timestamp_fields = (
        "modified_time",
        "change_time",
        "access_time",
        "created_time",
    )

    result = {
        "id": artifact.id,
        "import_id": artifact.import_id,
        "source_row_number": artifact.source_row_number,
        "name": artifact.name,
        "location": artifact.location,
        "modified_time_raw": artifact.modified_time_raw,
        "change_time_raw": artifact.change_time_raw,
        "access_time_raw": artifact.access_time_raw,
        "created_time_raw": artifact.created_time_raw,
        "flags_dir": artifact.flags_dir,
        "flags_meta": artifact.flags_meta,
        "size": artifact.size,
        "known": artifact.known,
        "md5": artifact.md5,
        "sha256": artifact.sha256,
        "mime_type": artifact.mime_type,
        "extension": artifact.extension,
    }

    for field in timestamp_fields:
        value = getattr(artifact, field)

        result[field] = (
            value.replace(tzinfo=None).isoformat() + "Z"
            if value is not None
            else None
        )

    return result


def _serialize_finding(finding: MACBFinding) -> dict:
    try:
        affected_fields = json.loads(finding.affected_fields)
    except (TypeError, json.JSONDecodeError):
        affected_fields = []

    if not isinstance(affected_fields, list):
        affected_fields = []

    return {
        "id": finding.id,
        "artifact_id": finding.artifact_id,
        "category": finding.category,
        "severity": finding.severity,
        "title": finding.title,
        "description": finding.description,
        "affected_fields": affected_fields,
        "time_difference_seconds": finding.time_difference_seconds,
    }


def _require_import(db: Session, import_id: int) -> MACBImport:
    macb_import = (
        db.query(MACBImport)
        .filter(MACBImport.id == import_id)
        .first()
    )

    if macb_import is None:
        raise HTTPException(
            status_code=404,
            detail="MACB import not found.",
        )

    return macb_import


@router.post("/import", status_code=201)
def import_macb_csv(
    csv_file: UploadFile = File(...),
    divergence_threshold_seconds: int = Query(
        default=86400,
        ge=0,
        le=31536000,
    ),
    consistency_tolerance_seconds: int = Query(
        default=2,
        ge=0,
        le=3600,
    ),
    db: Session = Depends(get_db),
):
    """Upload, validate, analyse and store an Autopsy MACB CSV."""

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
        or any(ord(character) < 32 for character in original_filename)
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

    stored_filename = (
        f"macb_{uuid.uuid4().hex}_{original_filename}"
    )
    stored_path = EVIDENCE_ROOT / stored_filename

    file_hash = hashlib.sha256()
    total_bytes = 0
    import_committed = False

    try:
        # Save the original CSV and calculate its SHA-256.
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

        # First pass: validate the complete CSV without retaining rows.
        record_count = sum(
            1 for _ in parse_autopsy_macb_csv(stored_path)
        )

        if record_count == 0:
            raise HTTPException(
                status_code=422,
                detail="The CSV contains no artifact records.",
            )

        # Second pass: stream records into the atomic database import.
        macb_import = create_macb_import(
            db=db,
            source_filename=original_filename,
            stored_filename=stored_filename,
            stored_path=str(stored_path.resolve()),
            source_sha256=file_hash.hexdigest(),
            rows=parse_autopsy_macb_csv(stored_path),
            divergence_threshold_seconds=divergence_threshold_seconds,
            consistency_tolerance_seconds=consistency_tolerance_seconds,
        )
        import_committed = True

        result = _serialize_import(macb_import)

        result["message"] = "MACB CSV imported successfully."
        result["analysis"] = {
            "records_imported": macb_import.record_count,
            "findings_generated": macb_import.finding_count,
            "divergence_threshold_seconds": divergence_threshold_seconds,
            "consistency_tolerance_seconds": consistency_tolerance_seconds,
        }

        return result

    except MACBCSVError as error:
        if not import_committed:
            stored_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    except HTTPException:
        if not import_committed:
            stored_path.unlink(missing_ok=True)
        raise

    except Exception:
        if not import_committed:
            stored_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=500,
            detail="MACB import failed. No records were imported.",
        )

    finally:
        csv_file.file.close()


@router.get("/imports")
def get_macb_imports(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """List MACB CSV imports with pagination."""

    total = db.query(MACBImport).count()

    imports = (
        db.query(MACBImport)
        .order_by(MACBImport.imported_at.desc(), MACBImport.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "results": [
            _serialize_import(item)
            for item in imports
        ],
    }


@router.get("/imports/{import_id}/artifacts")
def get_macb_artifacts(
    import_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=255),
    allocation: str | None = Query(default=None, max_length=30),
    db: Session = Depends(get_db),
):
    """Retrieve paginated MACB artifacts belonging to one import."""

    _require_import(db, import_id)

    query = db.query(MACBArtifact).filter(
        MACBArtifact.import_id == import_id
    )

    if search:
        search_value = search.strip()

        if search_value:
            query = query.filter(
                MACBArtifact.name.ilike(f"%{search_value}%")
            )

    if allocation:
        allocation_value = allocation.strip().lower()

        if allocation_value not in {"allocated", "unallocated"}:
            raise HTTPException(
                status_code=400,
                detail="Allocation must be allocated or unallocated.",
            )

        query = query.filter(
            MACBArtifact.flags_dir.ilike(allocation_value)
        )

    total = query.count()

    artifacts = (
        query
        .order_by(MACBArtifact.source_row_number.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "import_id": import_id,
        "total": total,
        "limit": limit,
        "offset": offset,
        "results": [
            _serialize_artifact(item)
            for item in artifacts
        ],
    }


@router.get("/imports/{import_id}/findings")
def get_macb_findings(
    import_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    severity: str | None = Query(default=None, max_length=20),
    category: str | None = Query(default=None, max_length=100),
    db: Session = Depends(get_db),
):
    """Retrieve paginated findings belonging to one MACB import."""

    _require_import(db, import_id)

    # Join once so every finding is restricted to this import.
    query = (
        db.query(MACBFinding)
        .join(
            MACBArtifact,
            MACBFinding.artifact_id == MACBArtifact.id,
        )
        .filter(MACBArtifact.import_id == import_id)
    )

    if severity:
        severity_value = severity.strip().lower()

        if severity_value not in {"info", "review"}:
            raise HTTPException(
                status_code=400,
                detail="Severity must be info or review.",
            )

        query = query.filter(
            MACBFinding.severity == severity_value
        )

    if category:
        query = query.filter(
            MACBFinding.category == category.strip()
        )

    total = query.count()

    findings = (
        query
        .order_by(MACBFinding.id.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "import_id": import_id,
        "total": total,
        "limit": limit,
        "offset": offset,
        "results": [
            _serialize_finding(item)
            for item in findings
        ],
    }
