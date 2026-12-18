
import re
from dataclasses import dataclass

from app.services.ftk.csv_parser import FTKCSVRow


@dataclass
class ValidationIssue:
    """Describes a validation problem in an FTK CSV row."""

    row_number: int
    field: str
    message: str


def validate_ftk_row(row: FTKCSVRow) -> list[ValidationIssue]:
    """
    Validate one FTK CSV record.

    Checks:
    - MD5 must contain exactly 32 hexadecimal characters.
    - SHA1 must contain exactly 40 hexadecimal characters.
    - FileNames must not be empty.
    - Unexpected extra fields are reported as malformed row data.

    Original values are not modified.
    """

    issues = []

    # Validate MD5
    if row.md5 is None or not row.md5.strip():
        issues.append(
            ValidationIssue(
                row_number=row.row_number,
                field="MD5",
                message="MD5 value is missing or empty.",
            )
        )
    elif not re.fullmatch(r"[0-9a-fA-F]{32}", row.md5.strip()):
        issues.append(
            ValidationIssue(
                row_number=row.row_number,
                field="MD5",
                message="MD5 must contain exactly 32 hexadecimal characters.",
            )
        )

    # Validate SHA1
    if row.sha1 is None or not row.sha1.strip():
        issues.append(
            ValidationIssue(
                row_number=row.row_number,
                field="SHA1",
                message="SHA1 value is missing or empty.",
            )
        )
    elif not re.fullmatch(r"[0-9a-fA-F]{40}", row.sha1.strip()):
        issues.append(
            ValidationIssue(
                row_number=row.row_number,
                field="SHA1",
                message="SHA1 must contain exactly 40 hexadecimal characters.",
            )
        )

    # Validate file path/name
    if row.file_names is None or not row.file_names.strip():
        issues.append(
            ValidationIssue(
                row_number=row.row_number,
                field="FileNames",
                message="FileNames value is missing or empty.",
            )
        )

    # Report malformed rows containing unexpected extra values.
    if row.extra_fields:
        issues.append(
            ValidationIssue(
                row_number=row.row_number,
                field="CSV",
                message="Row contains unexpected extra fields.",
            )
        )

    return issues


def is_valid_ftk_row(row: FTKCSVRow) -> bool:
    """Return True if an FTK CSV row has no validation issues."""

    return len(validate_ftk_row(row)) == 0
