
import json
from collections.abc import Iterable
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.evidence import Evidence
from app.models.macb import (
    MACBArtifact,
    MACBFinding as MACBFindingModel,
    MACBImport,
)
from app.services.macb.analyzer import analyze_macb_row
from app.services.macb.csv_parser import MACBCSVRow


def _to_utc_naive(value: datetime | None) -> datetime | None:
    """
    Convert a timestamp to UTC and remove timezone information
    for consistent SQLite storage.
    """

    if value is None:
        return None

    if value.tzinfo is None:
        raise ValueError("MACB timestamps must be timezone-aware.")

    return value.astimezone(timezone.utc).replace(tzinfo=None)


def create_macb_import(
    db: Session,
    source_filename: str,
    stored_filename: str,
    stored_path: str,
    source_sha256: str,
    rows: Iterable[MACBCSVRow],
    divergence_threshold_seconds: int = 86400,
    consistency_tolerance_seconds: int = 2,
) -> MACBImport:
    """
    Persist one complete MACB import and its Evidence record atomically.

    Records are processed one at a time to avoid retaining the entire
    CSV in memory.

    Evidence is created automatically but is not assigned to an
    investigation. Any database or processing failure rolls back
    all database records.
    """

    if not isinstance(source_filename, str) or not source_filename.strip():
        raise ValueError("Source filename is required.")

    if not isinstance(stored_filename, str) or not stored_filename.strip():
        raise ValueError("Stored filename is required.")

    if not isinstance(stored_path, str) or not stored_path.strip():
        raise ValueError("Stored evidence path is required.")

    if (
        not isinstance(source_sha256, str)
        or len(source_sha256) != 64
        or any(
            character not in "0123456789abcdefABCDEF"
            for character in source_sha256
        )
    ):
        raise ValueError("A valid SHA-256 digest is required.")

    if isinstance(rows, (str, bytes, dict)) or rows is None:
        raise ValueError("MACB records must be supplied as an iterable.")

    if (
        isinstance(divergence_threshold_seconds, bool)
        or not isinstance(divergence_threshold_seconds, int)
        or divergence_threshold_seconds < 0
    ):
        raise ValueError(
            "Divergence threshold must be a non-negative integer."
        )

    if (
        isinstance(consistency_tolerance_seconds, bool)
        or not isinstance(consistency_tolerance_seconds, int)
        or consistency_tolerance_seconds < 0
    ):
        raise ValueError(
            "Consistency tolerance must be a non-negative integer."
        )

    try:
        evidence = Evidence(
            evidence_name=source_filename,
            source_tool="Autopsy",
            file_name=stored_filename,
            file_path=stored_path,
            file_hash=source_sha256.lower(),
            evidence_type="MACB CSV",
            description="Autopsy MACB timeline CSV import.",
        )

        db.add(evidence)
        db.flush()

        macb_import = MACBImport(
            evidence_id=evidence.id,
            source_filename=source_filename,
            stored_filename=stored_filename,
            source_tool="Autopsy",
            source_sha256=source_sha256.lower(),
            record_count=0,
            finding_count=0,
        )

        db.add(macb_import)
        db.flush()

        record_count = 0
        total_findings = 0

        for row in rows:
            artifact = MACBArtifact(
                import_id=macb_import.id,
                source_row_number=row.row_number,
                name=row.name,
                location=row.location,
                modified_time_raw=row.modified_time_raw,
                change_time_raw=row.change_time_raw,
                access_time_raw=row.access_time_raw,
                created_time_raw=row.created_time_raw,
                modified_time=_to_utc_naive(row.modified_time),
                change_time=_to_utc_naive(row.change_time),
                access_time=_to_utc_naive(row.access_time),
                created_time=_to_utc_naive(row.created_time),
                flags_dir=row.flags_dir,
                flags_meta=row.flags_meta,
                size=row.size,
                known=row.known,
                md5=row.md5,
                sha256=row.sha256,
                mime_type=row.mime_type,
                extension=row.extension,
            )

            db.add(artifact)
            db.flush()

            findings = analyze_macb_row(
                row,
                divergence_threshold_seconds=divergence_threshold_seconds,
                consistency_tolerance_seconds=consistency_tolerance_seconds,
            )

            for finding in findings:
                db.add(
                    MACBFindingModel(
                        artifact_id=artifact.id,
                        category=finding.category,
                        severity=finding.severity,
                        title=finding.title,
                        description=finding.description,
                        affected_fields=json.dumps(
                            list(finding.affected_fields)
                        ),
                        time_difference_seconds=(
                            finding.time_difference_seconds
                        ),
                    )
                )

            record_count += 1
            total_findings += len(findings)

        if record_count == 0:
            raise ValueError("At least one valid MACB record is required.")

        macb_import.record_count = record_count
        macb_import.finding_count = total_findings

        db.commit()
        db.refresh(macb_import)

        return macb_import

    except Exception:
        db.rollback()
        raise
