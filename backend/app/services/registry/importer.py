
"""Import and normalize RECmd CSV output."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


MAX_CSV_SIZE_BYTES = 100 * 1024 * 1024
MAX_FIELD_SIZE = 10 * 1024 * 1024


class RegistryImportError(ValueError):
    """Raised when Registry CSV data cannot be safely imported."""


@dataclass(frozen=True)
class RegistryRecord:
    """Normalized Registry artifact extracted by RECmd."""

    source_file: str
    row_number: int
    source: str | None
    hive_type: str | None
    key_path: str | None
    value_name: str | None
    value_type: str | None
    value_data: str | None
    last_write_timestamp: str | None
    last_write_timestamp_utc: str | None
    description: str | None
    category: str | None
    raw_fields: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RegistryImportResult:
    """Summary of a completed RECmd CSV import."""

    source_file: str
    records: list[RegistryRecord]
    rows_skipped: int


# RECmd field names are normalized to lowercase before matching.
FIELD_ALIASES = {
    "source": ("source", "sourcefile", "hive"),
    "hive_type": ("hivetype", "hive_type"),
    "key_path": ("keypath", "key_path", "key"),
    "value_name": ("valuename", "value_name", "name"),
    "value_type": ("valuetype", "value_type", "type"),
    "value_data": ("valuedata", "value_data", "data"),
    "last_write_timestamp": (
        "lastwritetimestamp",
        "last_write_timestamp",
        "lastwritetime",
    ),
    "last_write_timestamp_utc": (
        "lastwritetimestamputc",
        "last_write_timestamp_utc",
    ),
    "description": ("description",),
    "category": ("category",),
}


def _normalize_headers(headers: list[str | None]) -> dict[str, str]:
    """Build a normalized header lookup and reject ambiguous columns."""

    normalized: dict[str, str] = {}

    for header in headers:
        if header is None:
            continue

        cleaned = header.strip()

        if not cleaned:
            continue

        key = cleaned.casefold().replace(" ", "").replace("-", "")

        if key in normalized:
            raise RegistryImportError(
                f"Duplicate CSV column after normalization: {cleaned}"
            )

        normalized[key] = cleaned

    return normalized


def _get_field(
    row: dict[str, str | None],
    normalized_headers: dict[str, str],
    aliases: tuple[str, ...],
) -> str | None:
    """Read a field using known RECmd header aliases."""

    for alias in aliases:
        key = alias.casefold().replace(" ", "").replace("-", "")
        original_header = normalized_headers.get(key)

        if original_header is not None:
            value = row.get(original_header)

            if value is not None:
                value = value.strip()

                if value:
                    return value

    return None


def _validate_csv_path(
    csv_path: str | Path,
    allowed_directory: str | Path,
) -> Path:
    """Ensure the CSV file is inside the specified output directory."""

    try:
        allowed_root = Path(allowed_directory).resolve(strict=True)
        resolved_file = Path(csv_path).resolve(strict=True)
        resolved_file.relative_to(allowed_root)
    except (OSError, ValueError, TypeError) as exc:
        raise RegistryImportError(
            "CSV file must be inside the permitted output directory."
        ) from exc

    if not allowed_root.is_dir():
        raise RegistryImportError(
            "The permitted output path must be a directory."
        )

    if not resolved_file.is_file():
        raise RegistryImportError("CSV input must be a regular file.")

    if resolved_file.suffix.casefold() != ".csv":
        raise RegistryImportError("Input file must have a .csv extension.")

    if resolved_file.stat().st_size > MAX_CSV_SIZE_BYTES:
        raise RegistryImportError("CSV file exceeds the 100 MiB limit.")

    return resolved_file


def import_recmd_csv(
    csv_path: str | Path,
    allowed_directory: str | Path,
) -> RegistryImportResult:
    """Read an RECmd CSV export and return normalized records."""

    path = _validate_csv_path(csv_path, allowed_directory)

    records: list[RegistryRecord] = []
    rows_skipped = 0

    try:
        csv.field_size_limit(MAX_FIELD_SIZE)

        with path.open(
            "r",
            encoding="utf-8-sig",
            newline="",
        ) as csv_file:
            reader = csv.DictReader(csv_file)

            if not reader.fieldnames:
                raise RegistryImportError(
                    "CSV file is empty or has no header row."
                )

            normalized_headers = _normalize_headers(reader.fieldnames)

            required_alias_groups = (
                FIELD_ALIASES["key_path"],
                FIELD_ALIASES["value_name"],
                FIELD_ALIASES["value_data"],
            )

            if not any(
                any(
                    alias.casefold().replace(" ", "").replace("-", "")
                    in normalized_headers
                    for alias in aliases
                )
                for aliases in required_alias_groups
            ):
                raise RegistryImportError(
                    "CSV does not contain recognizable RECmd columns."
                )

            for row_number, row in enumerate(reader, start=2):
                if None in row:
                    raise RegistryImportError(
                        f"CSV row {row_number} contains unexpected extra columns."
                    )

                if not any(
                    value and value.strip()
                    for value in row.values()
                    if value is not None
                ):
                    rows_skipped += 1
                    continue

                raw_fields = {
                    str(key): value
                    for key, value in row.items()
                    if key is not None
                }

                records.append(
                    RegistryRecord(
                        source_file=path.name,
                        row_number=row_number,
                        source=_get_field(
                            row,
                            normalized_headers,
                            FIELD_ALIASES["source"],
                        ),
                        hive_type=_get_field(
                            row,
                            normalized_headers,
                            FIELD_ALIASES["hive_type"],
                        ),
                        key_path=_get_field(
                            row,
                            normalized_headers,
                            FIELD_ALIASES["key_path"],
                        ),
                        value_name=_get_field(
                            row,
                            normalized_headers,
                            FIELD_ALIASES["value_name"],
                        ),
                        value_type=_get_field(
                            row,
                            normalized_headers,
                            FIELD_ALIASES["value_type"],
                        ),
                        value_data=_get_field(
                            row,
                            normalized_headers,
                            FIELD_ALIASES["value_data"],
                        ),
                        last_write_timestamp=_get_field(
                            row,
                            normalized_headers,
                            FIELD_ALIASES["last_write_timestamp"],
                        ),
                        last_write_timestamp_utc=_get_field(
                            row,
                            normalized_headers,
                            FIELD_ALIASES["last_write_timestamp_utc"],
                        ),
                        description=_get_field(
                            row,
                            normalized_headers,
                            FIELD_ALIASES["description"],
                        ),
                        category=_get_field(
                            row,
                            normalized_headers,
                            FIELD_ALIASES["category"],
                        ),
                        raw_fields=raw_fields,
                    )
                )

    except RegistryImportError:
        raise
    except (OSError, UnicodeError, csv.Error) as exc:
        raise RegistryImportError(
            f"Unable to read RECmd CSV: {exc}"
        ) from exc

    return RegistryImportResult(
        source_file=path.name,
        records=records,
        rows_skipped=rows_skipped,
    )
