
"""Import and normalize SBECmd ShellBags CSV output."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


MAX_CSV_SIZE_BYTES = 100 * 1024 * 1024
MAX_FIELD_SIZE = 10 * 1024 * 1024


class ShellBagsImportError(ValueError):
    """Raised when ShellBags CSV data cannot be safely imported."""


@dataclass(frozen=True)
class ShellBagRecord:
    """Normalized ShellBags artifact extracted by SBECmd."""

    source_file: str
    row_number: int
    source: str | None
    hive_type: str | None
    user_name: str | None
    folder_path: str | None
    folder_name: str | None
    bag_path: str | None
    last_write_timestamp: str | None
    modified_timestamp: str | None
    description: str | None
    raw_fields: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ShellBagsImportResult:
    """Summary of a completed SBECmd CSV import."""

    source_file: str
    records: list[ShellBagRecord]
    rows_skipped: int


FIELD_ALIASES = {
    "source": ("source", "sourcefile", "hive", "hivefile"),
    "hive_type": ("hivetype", "hive_type"),
    "user_name": ("username", "user", "user_name", "sid"),
    "folder_path": (
        "folderpath",
        "folder_path",
        "fullpath",
        "full_path",
        "path",
        "shellbagpath",
    ),
    "folder_name": (
        "foldername",
        "folder_name",
        "name",
        "displayname",
    ),
    "bag_path": (
        "bagpath",
        "bag_path",
        "registrykey",
        "registrypath",
        "keypath",
    ),
    "last_write_timestamp": (
        "lastwritetimestamp",
        "last_write_timestamp",
        "lastwritetime",
    ),
    "modified_timestamp": (
        "modifiedtimestamp",
        "modified_timestamp",
        "modifiedtime",
        "lastmodified",
    ),
    "description": ("description",),
}


def _normalize_header(header: str) -> str:
    return (
        header.strip()
        .casefold()
        .replace(" ", "")
        .replace("-", "")
    )


def _normalize_headers(headers: list[str | None]) -> dict[str, str]:
    normalized: dict[str, str] = {}

    for header in headers:
        if header is None:
            continue

        cleaned = header.strip()

        if not cleaned:
            continue

        key = _normalize_header(cleaned)

        if key in normalized:
            raise ShellBagsImportError(
                f"Duplicate CSV column after normalization: {cleaned}"
            )

        normalized[key] = cleaned

    return normalized


def _get_field(
    row: dict[str, str | None],
    normalized_headers: dict[str, str],
    aliases: tuple[str, ...],
) -> str | None:
    for alias in aliases:
        original_header = normalized_headers.get(
            _normalize_header(alias)
        )

        if original_header is None:
            continue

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
    try:
        allowed_root = Path(allowed_directory).resolve(strict=True)
        resolved_file = Path(csv_path).resolve(strict=True)
        resolved_file.relative_to(allowed_root)
    except (OSError, ValueError, TypeError) as exc:
        raise ShellBagsImportError(
            "CSV file must be inside the permitted output directory."
        ) from exc

    if not allowed_root.is_dir():
        raise ShellBagsImportError(
            "The permitted output path must be a directory."
        )

    if not resolved_file.is_file():
        raise ShellBagsImportError(
            "CSV input must be a regular file."
        )

    if resolved_file.suffix.casefold() != ".csv":
        raise ShellBagsImportError(
            "Input file must have a .csv extension."
        )

    if resolved_file.stat().st_size > MAX_CSV_SIZE_BYTES:
        raise ShellBagsImportError(
            "CSV file exceeds the 100 MiB limit."
        )

    return resolved_file


def import_sbecmd_csv(
    csv_path: str | Path,
    allowed_directory: str | Path,
) -> ShellBagsImportResult:
    """Read an SBECmd CSV export and return normalized ShellBags records."""

    path = _validate_csv_path(csv_path, allowed_directory)

    records: list[ShellBagRecord] = []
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
                raise ShellBagsImportError(
                    "CSV file is empty or has no header row."
                )

            normalized_headers = _normalize_headers(
                reader.fieldnames
            )

            has_folder_field = any(
                any(
                    _normalize_header(alias) in normalized_headers
                    for alias in FIELD_ALIASES[field]
                )
                for field in ("folder_path", "folder_name", "bag_path")
            )

            if not has_folder_field:
                raise ShellBagsImportError(
                    "CSV does not contain recognizable ShellBags columns."
                )

            for row_number, row in enumerate(reader, start=2):
                if None in row:
                    raise ShellBagsImportError(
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
                    ShellBagRecord(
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
                        user_name=_get_field(
                            row,
                            normalized_headers,
                            FIELD_ALIASES["user_name"],
                        ),
                        folder_path=_get_field(
                            row,
                            normalized_headers,
                            FIELD_ALIASES["folder_path"],
                        ),
                        folder_name=_get_field(
                            row,
                            normalized_headers,
                            FIELD_ALIASES["folder_name"],
                        ),
                        bag_path=_get_field(
                            row,
                            normalized_headers,
                            FIELD_ALIASES["bag_path"],
                        ),
                        last_write_timestamp=_get_field(
                            row,
                            normalized_headers,
                            FIELD_ALIASES["last_write_timestamp"],
                        ),
                        modified_timestamp=_get_field(
                            row,
                            normalized_headers,
                            FIELD_ALIASES["modified_timestamp"],
                        ),
                        description=_get_field(
                            row,
                            normalized_headers,
                            FIELD_ALIASES["description"],
                        ),
                        raw_fields=raw_fields,
                    )
                )

    except ShellBagsImportError:
        raise
    except (OSError, UnicodeError, csv.Error) as exc:
        raise ShellBagsImportError(
            f"Unable to read SBECmd CSV: {exc}"
        ) from exc

    return ShellBagsImportResult(
        source_file=path.name,
        records=records,
        rows_skipped=rows_skipped,
    )
