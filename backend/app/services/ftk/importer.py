from pathlib import Path

from sqlalchemy import insert
from sqlalchemy.orm import Session

from app.models.artifact import Artifact
from app.models.evidence import Evidence
from app.services.ftk.csv_parser import parse_ftk_csv
from app.services.ftk.validator import validate_ftk_row
from app.services.normalizer import normalize_ftk_row


# Bound the number of mappings held in memory before database execution.
# All batches remain within the same database transaction.
IMPORT_BATCH_SIZE = 1_000


def import_ftk_csv(
    db: Session,
    evidence_id: int,
    file_path: str | Path,
) -> dict:
    """
    Import validated FTK hash-list records into an existing Evidence record.

    Records are inserted in bounded batches to reduce ORM object overhead.
    All batches are committed together in one transaction.

    Any parsing, validation, or database error rolls back the entire import.
    """

    evidence = (
        db.query(Evidence)
        .filter(Evidence.id == evidence_id)
        .first()
    )

    if evidence is None:
        raise ValueError(
            f"Evidence record {evidence_id} does not exist."
        )

    imported_count = 0
    batch: list[dict] = []

    try:
        for row in parse_ftk_csv(file_path):
            issues = validate_ftk_row(row)

            if issues:
                details = "; ".join(
                    f"{issue.field}: {issue.message}"
                    for issue in issues
                )
                raise ValueError(
                    f"Validation failed at CSV row "
                    f"{row.row_number}: {details}"
                )

            artifact_data = normalize_ftk_row(row)

            batch.append({
                "evidence_id": evidence_id,
                **artifact_data,
            })

            imported_count += 1

            if len(batch) >= IMPORT_BATCH_SIZE:
                db.execute(
                    insert(Artifact.__table__),
                    batch,
                )
                batch.clear()

        # Insert any remaining records.
        if batch:
            db.execute(
                insert(Artifact.__table__),
                batch,
            )
            batch.clear()

        # One commit for the entire import.
        db.commit()

    except Exception:
        db.rollback()
        raise

    return {
        "evidence_id": evidence_id,
        "imported_count": imported_count,
    }
