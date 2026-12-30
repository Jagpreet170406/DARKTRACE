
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

# Keep these limits compatible with the existing SQLAlchemy model.
MAX_NAME_LENGTH = 1024
MAX_LOCATION_LENGTH = 32768
MAX_TIMESTAMP_LENGTH = 64
MAX_FLAGS_LENGTH = 100
MAX_KNOWN_LENGTH = 255
MAX_MD5_LENGTH = 32
MAX_SHA256_LENGTH = 64
MAX_MIME_TYPE_LENGTH = 255
MAX_EXTENSION_LENGTH = 255

# SQLite INTEGER is a signed 64-bit integer.
MAX_SQLITE_INTEGER = (2**63) - 1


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


def _validate_length(
    value: str | None,
    field: str,
    maximum: int,
) -> None:
    if value is not None and len(value) > maximum:
        raise MACBCSVError(
            f"{field} exceeds the maximum length of {maximum} characters."
        )


def _parse_timestamp(
    value: str | None,
    field: str,
) -> datetime | None:
    """
    Parse an Autopsy timestamp as UTC.

    Zero timestamps and blank values are treated as unavailable.
    Original timestamp strings are retained separately.
    """

    if value is None:
        return None

    _validate_length(value, field, MAX_TIMESTAMP_LENGTH)

    raw_value = value.strip()

    if not raw_value:
        return None

    if raw_value in {
        "0000-00-00 00:00:00",
        "0000-00-00 00:00:00 UTC",
    }:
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
        # Do not expose untrusted CSV contents in the error response.
        raise MACBCSVError(
            f"Invalid {field} timestamp format."
        ) from error

    return parsed.replace(tzinfo=timezone.utc)


def _optional_text(value: str | None) -> str | None:
    if value is None:
        return None

    value = value.strip()

    return value if value else None


def _validate_hash(
    value: str | None,
    field: str,
    expected_length: int,
) -> str | None:
    value = _optional_text(value)

    if value is None:
        return None

    if len(value) != expected_length:
        raise MACBCSVError(
            f"Invalid {field}: expected exactly {expected_length} hexadecimal characters."
        )

    if any(character not in "0123456789abcdefABCDEF" for character in value):
        raise MACBCSVError(
            f"Invalid {field}: only hexadecimal characters are allowed."
        )

    return value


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

    if size > MAX_SQLITE_INTEGER:
        raise MACBCSVError(
            "File size exceeds the supported SQLite integer range."
        )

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
    - Database-compatible field-length validation.
    - Logical record numbering, including multiline CSV records.
    """

    path = Path(file_path)

    if not path.is_file():
        raise MACBCSVError(
            "Autopsy CSV file not found."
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

            # DictReader skips physically blank lines. Enumerating its
            # records gives logical CSV record numbers, even when a
            # quoted field spans multiple physical lines.
            for row_number, row in enumerate(reader, start=2):

                if row is None:
                    continue

                if None in row:
                    raise MACBCSVError(
                        f"Unexpected extra CSV fields at record {row_number}."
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
                        f"Missing file name at record {row_number}."
                    )

                _validate_length(
                    name,
                    "File name",
                    MAX_NAME_LENGTH,
                )

                location = _optional_text(
                    get_value("location")
                )

                _validate_length(
                    location,
                    "File location",
                    MAX_LOCATION_LENGTH,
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

                flags_dir = (
                    _optional_text(get_value("flags(dir)")) or ""
                )
                flags_meta = (
                    _optional_text(get_value("flags(meta)")) or ""
                )

                _validate_length(
                    flags_dir,
                    "Directory flags",
                    MAX_FLAGS_LENGTH,
                )
                _validate_length(
                    flags_meta,
                    "Metadata flags",
                    MAX_FLAGS_LENGTH,
                )

                known = _optional_text(get_value("known"))
                mime_type = _optional_text(get_value("mime type"))
                extension = _optional_text(get_value("extension"))

                _validate_length(
                    known,
                    "Known metadata",
                    MAX_KNOWN_LENGTH,
                )
                _validate_length(
                    mime_type,
                    "MIME type",
                    MAX_MIME_TYPE_LENGTH,
                )
                _validate_length(
                    extension,
                    "Extension",
                    MAX_EXTENSION_LENGTH,
                )

                md5 = _validate_hash(
                    get_value("md5 hash"),
                    "MD5 hash",
                    MAX_MD5_LENGTH,
                )

                sha256 = _validate_hash(
                    get_value("sha-256 hash"),
                    "SHA-256 hash",
                    MAX_SHA256_LENGTH,
                )

                yield MACBCSVRow(
                    row_number=row_number,
                    name=name,
                    location=location,

                    modified_time_raw=raw_timestamps["modified time"],
                    change_time_raw=raw_timestamps["change time"],
                    access_time_raw=raw_timestamps["access time"],
                    created_time_raw=raw_timestamps["created time"],

                    modified_time=parsed_timestamps["modified time"],
                    change_time=parsed_timestamps["change time"],
                    access_time=parsed_timestamps["access time"],
                    created_time=parsed_timestamps["created time"],

                    flags_dir=flags_dir,
                    flags_meta=flags_meta,

                    size=_optional_size(get_value("size")),
                    known=known,
                    md5=md5,
                    sha256=sha256,
                    mime_type=mime_type,
                    extension=extension,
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
            "Unable to read Autopsy CSV."
        ) from error
