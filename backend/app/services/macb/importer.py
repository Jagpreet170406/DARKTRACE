import json
from datetime import datetime, timezone

from sqlalchemy.orm import Session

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

    The parser already produces timezone-aware UTC timestamps.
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
    source_sha256: str,
    rows: list[MACBCSVRow],
    divergence_threshold_seconds: int = 86400,
    consistency_tolerance_seconds: int = 2,
) -> MACBImport:
    """
    Persist one complete Autopsy MACB CSV import atomically.

    The import record, original artifact records and analysis
    findings are committed together. Any database failure rolls
    back the entire transaction.

    Original timestamp strings and allocation flags are preserved.
    Parsed timestamps are stored as UTC-naive values for SQLite.
    """

    if not isinstance(source_filename, str) or not source_filename.strip():
        raise ValueError("Source filename is required.")

    if not isinstance(stored_filename, str) or not stored_filename.strip():
        raise ValueError("Stored filename is required.")

    if (
        not isinstance(source_sha256, str)
        or len(source_sha256) != 64
        or any(character not in "0123456789abcdefABCDEF" for character in source_sha256)
    ):
        raise ValueError("A valid SHA-256 digest is required.")

    if not isinstance(rows, list) or not rows:
        raise ValueError("At least one valid MACB record is required.")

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
        macb_import = MACBImport(
            source_filename=source_filename,
            stored_filename=stored_filename,
            source_tool="Autopsy",
            source_sha256=source_sha256.lower(),
            record_count=len(rows),
            finding_count=0,
        )

        db.add(macb_import)
        db.flush()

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

            total_findings += len(findings)

        macb_import.finding_count = total_findings

        db.commit()
        db.refresh(macb_import)

        return macb_import

    except Exception:
        db.rollback()
        raise