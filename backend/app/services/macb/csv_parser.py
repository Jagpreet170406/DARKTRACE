
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator


class MACBCSVError(Exception):
    """Raised when an Autopsy MACB CSV cannot be parsed."""


REQUIRED_COLUMNS = {
    "name",
    "modified time",
    "change time",
    "access time",
    "created time",
    "flags(dir)",
    "flags(meta)",
    "location",
}

OPTIONAL_COLUMNS = {
    "size",
    "known",
    "md5 hash",
    "sha-256 hash",
    "mime type",
    "extension",
}

TIMESTAMP_FIELDS = (
    "modified time",
    "change time",
    "access time",
    "created time",
)


@dataclass(frozen=True)
class MACBCSVRow:
    """One original record from an Autopsy CSV export."""

    row_number: int
    name: str
    location: str | None

    modified_time_raw: str
    change_time_raw: str
    access_time_raw: str
    created_time_raw: str

    modified_time: datetime | None
    change_time: datetime | None
    access_time: datetime | None
    created_time: datetime | None

    flags_dir: str
    flags_meta: str

    size: int | None
    known: str | None
    md5: str | None
    sha256: str | None
    mime_type: str | None
    extension: str | None


def _parse_timestamp(value: str | None, field: str) -> datetime | None:
    """
    Parse an Autopsy timestamp as UTC.

    Zero timestamps and blank values are treated as unavailable.
    Original timestamp strings are retained separately.
    """

    if value is None:
        return None

    raw_value = value.strip()

    if not raw_value:
        return None

    if raw_value == "0000-00-00 00:00:00":
        return None

    if raw_value == "0000-00-00 00:00:00 UTC":
        return None

    if not raw_value.endswith(" UTC"):
        raise MACBCSVError(
            f"Invalid {field} timestamp: expected UTC suffix."
        )

    timestamp_value = raw_value[:-4]

    try:
        parsed = datetime.strptime(
            timestamp_value,
            "%Y-%m-%d %H:%M:%S",
        )
    except ValueError as error:
        raise MACBCSVError(
            f"Invalid {field} timestamp: {raw_value}"
        ) from error

    return parsed.replace(tzinfo=timezone.utc)


def _optional_text(value: str | None) -> str | None:
    if value is None:
        return None

    value = value.strip()

    return value if value else None


def _optional_size(value: str | None) -> int | None:
    value = _optional_text(value)

    if value is None:
        return None

    try:
        size = int(value)
    except ValueError as error:
        raise MACBCSVError(
            f"Invalid file size: {value}"
        ) from error

    if size < 0:
        raise MACBCSVError("File size cannot be negative.")

    return size


def parse_autopsy_macb_csv(
    file_path: str | Path,
) -> Iterator[MACBCSVRow]:
    """
    Stream and validate an Autopsy MACB CSV export.

    Features:
    - UTF-8 and UTF-8 BOM support.
    - Case-insensitive column matching.
    - Required-header validation.
    - Duplicate-header rejection.
    - Strict CSV quotation handling.
    - UTC timestamp parsing.
    - Zero timestamps represented as unavailable.
    - Original timestamp strings preserved.
    - Optional hashes and metadata.
    - Duplicate records preserved.
    - Unexpected extra fields rejected.
    """

    path = Path(file_path)

    if not path.is_file():
        raise MACBCSVError(
            f"Autopsy CSV file not found: {path}"
        )

    try:
        with path.open(
            mode="r",
            encoding="utf-8-sig",
            newline="",
        ) as csv_file:

            reader = csv.DictReader(
                csv_file,
                strict=True,
            )

            if not reader.fieldnames:
                raise MACBCSVError(
                    "CSV file is empty or has no header."
                )

            headers = {}

            for original_name in reader.fieldnames:
                if original_name is None:
                    raise MACBCSVError(
                        "CSV contains an invalid header."
                    )

                normalized_name = original_name.strip().lower()

                if not normalized_name:
                    raise MACBCSVError(
                        "CSV contains an empty column header."
                    )

                if normalized_name in headers:
                    raise MACBCSVError(
                        f"Duplicate CSV column header: {original_name}"
                    )

                headers[normalized_name] = original_name

            missing_columns = REQUIRED_COLUMNS - headers.keys()

            if missing_columns:
                missing = ", ".join(sorted(missing_columns))

                raise MACBCSVError(
                    f"Missing required CSV columns: {missing}"
                )

            for row in reader:
                row_number = reader.line_num

                if row is None:
                    continue

                if None in row:
                    raise MACBCSVError(
                        f"Unexpected extra CSV fields at row {row_number}."
                    )

                if all(
                    value is None or not value.strip()
                    for value in row.values()
                ):
                    continue

                def get_value(column: str) -> str | None:
                    return row.get(headers.get(column, ""))

                name = _optional_text(get_value("name"))

                if name is None:
                    raise MACBCSVError(
                        f"Missing file name at row {row_number}."
                    )

                raw_timestamps = {
                    field: get_value(field) or ""
                    for field in TIMESTAMP_FIELDS
                }

                parsed_timestamps = {
                    field: _parse_timestamp(
                        raw_timestamps[field],
                        field,
                    )
                    for field in TIMESTAMP_FIELDS
                }

                yield MACBCSVRow(
                    row_number=row_number,
                    name=name,
                    location=_optional_text(
                        get_value("location")
                    ),

                    modified_time_raw=raw_timestamps["modified time"],
                    change_time_raw=raw_timestamps["change time"],
                    access_time_raw=raw_timestamps["access time"],
                    created_time_raw=raw_timestamps["created time"],

                    modified_time=parsed_timestamps["modified time"],
                    change_time=parsed_timestamps["change time"],
                    access_time=parsed_timestamps["access time"],
                    created_time=parsed_timestamps["created time"],

                    flags_dir=(
                        _optional_text(get_value("flags(dir)")) or ""
                    ),
                    flags_meta=(
                        _optional_text(get_value("flags(meta)")) or ""
                    ),

                    size=_optional_size(get_value("size")),
                    known=_optional_text(get_value("known")),
                    md5=_optional_text(get_value("md5 hash")),
                    sha256=_optional_text(get_value("sha-256 hash")),
                    mime_type=_optional_text(get_value("mime type")),
                    extension=_optional_text(get_value("extension")),
                )

    except csv.Error as error:
        raise MACBCSVError(
            f"Unable to parse Autopsy CSV: {error}"
        ) from error

    except UnicodeDecodeError as error:
        raise MACBCSVError(
            "Autopsy CSV contains invalid UTF-8 data."
        ) from error

    except OSError as error:
        raise MACBCSVError(
            f"Unable to read Autopsy CSV: {error}"
        ) from error
