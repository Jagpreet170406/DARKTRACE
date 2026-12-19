from pathlib import Path

from sqlalchemy.orm import Session

from app.crud.artifact import create_artifact
from app.models.evidence import Evidence
from app.services.ftk.csv_parser import parse_ftk_csv
from app.services.ftk.validator import validate_ftk_row
from app.services.normalizer import normalize_ftk_row


def import_ftk_csv(
    db: Session,
    evidence_id: int,
    file_path: str | Path,
) -> dict:
    """
    Import validated FTK hash-list records into an existing Evidence record.

    The entire import is committed as one transaction.
    Invalid rows abort the import to avoid partial or misleading results.
    """

    evidence = db.query(Evidence).filter(
        Evidence.id == evidence_id
    ).first()

    if evidence is None:
        raise ValueError(f"Evidence record {evidence_id} does not exist.")

    imported_count = 0

    try:
        for row in parse_ftk_csv(file_path):
            issues = validate_ftk_row(row)

            if issues:
                details = "; ".join(
                    f"{issue.field}: {issue.message}"
                    for issue in issues
                )
                raise ValueError(
                    f"Validation failed at CSV row {row.row_number}: {details}"
                )

            artifact_data = normalize_ftk_row(row)
            create_artifact(db, evidence_id, artifact_data)
            imported_count += 1

        db.commit()

    except Exception:
        db.rollback()
        raise

    return {
        "evidence_id": evidence_id,
        "imported_count": imported_count,
    }
