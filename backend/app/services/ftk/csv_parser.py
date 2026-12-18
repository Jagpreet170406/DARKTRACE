
import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator


class FTKCSVError(Exception):
    """Raised when an FTK CSV file cannot be parsed."""


@dataclass
class FTKCSVRow:
    """One row extracted from an FTK hash-list export."""

    row_number: int
    md5: str | None
    sha1: str | None
    file_names: str | None
    extra_fields: tuple[str, ...] = ()


def parse_ftk_csv(file_path: str | Path) -> Iterator[FTKCSVRow]:
    """
    Read an FTK CSV export one row at a time.

    Supports:
    - UTF-8 and UTF-8 BOM encoded CSV files.
    - Case-insensitive column names.
    - Large CSV files through streaming.
    - Strict CSV quotation handling.
    - Duplicate header detection.
    - Missing values and extra fields without silently discarding them.
    - Preservation of repeated hashes and file paths.
    - Controlled handling of malformed CSV and invalid UTF-8.
    """

    path = Path(file_path)

    if not path.is_file():
        raise FTKCSVError(f"CSV file not found: {path}")

    try:
        with path.open(
            mode="r",
            encoding="utf-8-sig",
            newline="",
        ) as csv_file:

            reader = csv.DictReader(csv_file, strict=True)

            if not reader.fieldnames:
                raise FTKCSVError("CSV file is empty or has no header.")

            # Normalise header names, not the actual forensic data.
            headers = {}

            for name in reader.fieldnames:
                if name is None:
                    continue

                normalized_name = name.strip().lower()

                if normalized_name in headers:
                    raise FTKCSVError(
                        f"Duplicate CSV column header: {name.strip()}"
                    )

                headers[normalized_name] = name

            required_columns = {"md5", "sha1", "filenames"}
            missing_columns = required_columns - headers.keys()

            if missing_columns:
                missing = ", ".join(sorted(missing_columns))
                raise FTKCSVError(
                    f"Missing required CSV columns: {missing}"
                )

            for row in reader:
                row_number = reader.line_num

                # Skip completely blank rows.
                if not row or all(
                    value is None or not value.strip()
                    for value in row.values()
                    if value is not None
                ):
                    continue

                # DictReader stores unexpected extra values under None.
                extra_fields = tuple(row.get(None) or ())

                yield FTKCSVRow(
                    row_number=row_number,
                    md5=row.get(headers["md5"]),
                    sha1=row.get(headers["sha1"]),
                    file_names=row.get(headers["filenames"]),
                    extra_fields=extra_fields,
                )

    except csv.Error as error:
        raise FTKCSVError(
            f"Unable to parse CSV file: {error}"
        ) from error

    except UnicodeDecodeError as error:
        raise FTKCSVError(
            "CSV file contains invalid UTF-8 data."
        ) from error

    except OSError as error:
        raise FTKCSVError(
            f"Unable to read CSV file: {error}"
        ) from error
