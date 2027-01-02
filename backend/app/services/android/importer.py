import json
from collections.abc import Iterable

from sqlalchemy.orm import Session

from app.models.android import AndroidArtifact, AndroidImport
from app.models.evidence import Evidence
from app.services.android.csv_parser import AndroidCSVRow


BATCH_SIZE = 500
MAX_FILENAME_LENGTH = 255
MAX_RAW_RECORD_BYTES = 2 * 1024 * 1024


def _validate_filename(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} is required.")

    value = value.strip()

    if (
        len(value) > MAX_FILENAME_LENGTH
        or value in {".", ".."}
        or "/" in value
        or "\\" in value
        or any(ord(character) < 32 or ord(character) == 127 for character in value)
    ):
        raise ValueError(f"{field_name} is invalid.")

    return value


def _validate_sha256(value: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdefABCDEF" for character in value)
    ):
        raise ValueError("A valid SHA-256 digest is required.")

    return value.lower()


def _validate_evidence_id(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("A valid evidence ID is required.")

    return value


def _classify_artifact(raw_data: dict[str, str]) -> str:
    """
    Classify only verified Autopsy Android export formats.

    Unknown or unsupported records remain unclassified.
    """

    normalized = {
        key.strip().casefold(): value.strip().casefold()
        for key, value in raw_data.items()
    }

    source_name = normalized.get("source name", "")
    message_type = normalized.get("message type", "")

    if (
        source_name == "mmssms.db"
        and message_type in {
            "android message",
            "sms messages",
            "mms messages",
        }
    ):
        return "messages"

    return "unclassified"


def _serialise_record(row: AndroidCSVRow) -> str:
    if not isinstance(row, AndroidCSVRow):
        raise ValueError("Invalid Android CSV record.")

    if (
        isinstance(row.row_number, bool)
        or not isinstance(row.row_number, int)
        or row.row_number < 1
    ):
        raise ValueError("Android CSV record has an invalid source row number.")

    if not isinstance(row.raw_data, dict) or not row.raw_data:
        raise ValueError("Android CSV record contains no source fields.")

    for key, value in row.raw_data.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError("Android CSV record contains an invalid field name.")

        if not isinstance(value, str):
            raise ValueError("Android CSV record contains a non-text field value.")

    try:
        raw_json = json.dumps(
            row.raw_data,
            ensure_ascii=False,
            separators=(",", ":"),
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("Android CSV record cannot be serialised.") from exc

    if len(raw_json.encode("utf-8")) > MAX_RAW_RECORD_BYTES:
        raise ValueError("Android CSV record exceeds the maximum allowed size.")

    return raw_json


def create_android_import(
    db: Session,
    evidence_id: int,
    source_filename: str,
    stored_filename: str,
    source_sha256: str,
    rows: Iterable[AndroidCSVRow],
) -> AndroidImport:
    """
    Persist one complete Android CSV import atomically.

    Every import must reference an existing evidence record.
    Original CSV field names and values are preserved as JSON.
    Records are inserted in bounded batches within one transaction.
    Any failure rolls back the complete database operation.
    """

    try:
        evidence_id = _validate_evidence_id(evidence_id)
        source_filename = _validate_filename(source_filename, "Source filename")
        stored_filename = _validate_filename(stored_filename, "Stored filename")
        source_sha256 = _validate_sha256(source_sha256)

        if rows is None:
            raise ValueError("Android CSV records are required.")

        evidence = db.get(Evidence, evidence_id)

        if evidence is None:
            raise ValueError("The specified evidence record does not exist.")

        android_import = AndroidImport(
            evidence_id=evidence_id,
            source_tool="Autopsy",
            source_filename=source_filename,
            stored_filename=stored_filename,
            source_sha256=source_sha256,
            record_count=0,
        )

        db.add(android_import)
        db.flush()

        batch = []
        record_count = 0
        previous_row_number = 0

        for row in rows:
            raw_json = _serialise_record(row)

            if row.row_number <= previous_row_number:
                raise ValueError(
                    "Android CSV source row numbers must be strictly increasing."
                )

            previous_row_number = row.row_number

            batch.append(
                AndroidArtifact(
                    import_id=android_import.id,
                    source_row_number=row.row_number,
                    artifact_type=_classify_artifact(row.raw_data),
                    raw_data=raw_json,
                )
            )

            record_count += 1

            if len(batch) >= BATCH_SIZE:
                db.add_all(batch)
                db.flush()
                batch.clear()

        if batch:
            db.add_all(batch)
            db.flush()

        if record_count == 0:
            raise ValueError("At least one valid Android record is required.")

        android_import.record_count = record_count

        db.commit()
        db.refresh(android_import)

        return android_import

    except Exception:
        db.rollback()
        raise

