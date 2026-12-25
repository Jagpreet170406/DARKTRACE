import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator


MAX_COLUMNS = 256
MAX_FIELD_SIZE = 1024 * 1024
MAX_RECORDS = 1_000_000

# csv.field_size_limit is process-global. Set a conservative limit
# when this module is loaded.
csv.field_size_limit(MAX_FIELD_SIZE)


@dataclass(frozen=True)
class AndroidCSVRow:
    row_number: int
    raw_data: dict[str, str]


def parse_android_csv(
    file_path: str | Path,
) -> Iterator[AndroidCSVRow]:
    """
    Parse a generic Autopsy Android CSV export.

    Original header names and cell values are preserved.
    No artifact-specific fields are inferred.

    The parser rejects malformed rows, duplicate headers,
    excessive columns and oversized fields.
    """

    path = Path(file_path)

    if not path.is_file():
        raise ValueError("Android CSV export does not exist.")

    try:
        with path.open(
            mode="r",
            encoding="utf-8-sig",
            newline="",
        ) as csv_file:

            reader = csv.reader(
                csv_file,
                strict=True,
            )

            try:
                headers = next(reader)
            except StopIteration:
                raise ValueError("Android CSV export is empty.")

            if not headers:
                raise ValueError("Android CSV header is missing.")

            if len(headers) > MAX_COLUMNS:
                raise ValueError("Android CSV contains too many columns.")

            cleaned_headers = []

            for header in headers:
                if not isinstance(header, str):
                    raise ValueError("Android CSV contains an invalid header.")

                cleaned = header.strip()

                if not cleaned:
                    raise ValueError("Android CSV contains an empty header.")

                cleaned_headers.append(cleaned)

            normalised_headers = [
                header.casefold()
                for header in cleaned_headers
            ]

            if len(set(normalised_headers)) != len(normalised_headers):
                raise ValueError("Android CSV contains duplicate headers.")

            record_count = 0

            for values in reader:
                row_number = reader.line_num

                # Ignore entirely blank lines, but never silently
                # discard a partially populated record.
                if not values or all(value == "" for value in values):
                    continue

                if len(values) != len(cleaned_headers):
                    raise ValueError(
                        f"Malformed Android CSV record near line {row_number}: "
                        "column count does not match the header."
                    )

                record_count += 1

                if record_count > MAX_RECORDS:
                    raise ValueError(
                        "Android CSV exceeds the maximum record count."
                    )

                raw_data = dict(zip(cleaned_headers, values))

                yield AndroidCSVRow(
                    row_number=row_number,
                    raw_data=raw_data,
                )

            if record_count == 0:
                raise ValueError(
                    "Android CSV contains no data records."
                )

    except UnicodeDecodeError as exc:
        raise ValueError(
            "Android CSV must use UTF-8 encoding."
        ) from exc

    except csv.Error as exc:
        raise ValueError(
            "Android CSV is malformed or contains an oversized field."
        ) from exc
