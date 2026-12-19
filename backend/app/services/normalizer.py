from app.services.ftk.csv_parser import FTKCSVRow
from app.services.ftk.validator import is_valid_ftk_row


def normalize_ftk_row(row: FTKCSVRow) -> dict[str, str | int]:
    """
    Convert a validated FTK CSV row into a consistent artifact structure.

    Original forensic values are preserved. No unsupported metadata
    is inferred from the hash-list export.
    """

    if not is_valid_ftk_row(row):
        raise ValueError(
            f"FTK CSV row {row.row_number} failed validation."
        )

    return {
        "md5": row.md5.strip(),
        "sha1": row.sha1.strip(),
        "file_path": row.file_names,
        "source_row_number": row.row_number,
    }
