"""Build bounded, case-associated documents from imported forensic artifacts."""

import json
import math
from datetime import date, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models.android import AndroidArtifact, AndroidImport
from app.models.artifact import Artifact
from app.models.macb import MACBArtifact, MACBFinding, MACBImport
from app.models.registry_artifact import RegistryArtifact
from app.services.ai.embeddings import MAX_TEXT_LENGTH, MAX_BATCH_SIZE
from app.services.ai.vector_store import add_documents, delete_evidence_documents


MAX_FIELD_TEXT_LENGTH = 2048
MAX_METADATA_STRING_LENGTH = 1024

ANDROID_FIELD_ALLOWLIST = {
    "artifact_type", "type", "name", "title", "path", "file_path",
    "package", "package_name", "app_name", "application",
    "timestamp", "datetime", "date", "sender", "recipient",
    "address", "phone_number", "number", "message", "text",
    "url", "email", "account", "username", "user", "source",
    "data_source", "description", "content", "subject",
    "latitude", "longitude", "location", "event", "event_type",
    "action", "protocol", "ip", "hostname", "device", "device_name",
}


def _string(value: Any) -> str | None:
    """Convert supported scalar values into safe bounded display text."""
    if value is None:
        return None

    if isinstance(value, bool):
        return str(value)

    if isinstance(value, float) and not math.isfinite(value):
        return None

    if isinstance(value, (str, int, float, date, datetime)):
        result = str(value).strip()

        if not result:
            return None

        return result[:MAX_FIELD_TEXT_LENGTH]

    return None


def _document(fields: list[tuple[str, Any]]) -> str:
    """Build readable text without exceeding the embedding input limit."""
    lines = []
    remaining = MAX_TEXT_LENGTH

    for label, value in fields:
        if remaining <= 0:
            break

        cleaned = _string(value)

        if cleaned is None:
            continue

        prefix = f"{label}: "
        available = remaining - len(prefix) - 1

        if available <= 0:
            break

        cleaned = cleaned[:available]
        line = prefix + cleaned

        lines.append(line)
        remaining -= len(line) + 1

    return "\n".join(lines).strip()


def _parse_json_object(value: str | None) -> dict:
    if not isinstance(value, str):
        return {}

    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return {}

    return parsed if isinstance(parsed, dict) else {}


def _parse_json_list(value: str | None) -> list:
    if not isinstance(value, str):
        return []

    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return []

    return parsed if isinstance(parsed, list) else []


def _metadata(
    *,
    case_id: str,
    evidence_id: int,
    reference_id: str,
    source: str,
    artifact_type: str,
    artifact_id: int,
    source_row_number: int | None = None,
    import_id: int | None = None,
    source_file: str | None = None,
    derived: bool = False,
) -> dict:
    """Build and validate scalar-only Chroma metadata."""
    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError("A valid investigation ID is required.")

    case_id = case_id.strip()

    if len(case_id) > 128:
        raise ValueError("Investigation ID exceeds the permitted length.")

    required_strings = {
        "reference_id": reference_id,
        "source": source,
        "artifact_type": artifact_type,
    }

    for key, value in required_strings.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Invalid indexing metadata: {key}.")

        if len(value.strip()) > MAX_METADATA_STRING_LENGTH:
            raise ValueError(
                f"Indexing metadata exceeds the permitted length: {key}."
            )

    if type(evidence_id) is not int or evidence_id <= 0:
        raise ValueError("Invalid evidence ID in indexing metadata.")

    if type(artifact_id) is not int or artifact_id <= 0:
        raise ValueError("Invalid artifact ID in indexing metadata.")

    result = {
        "case_id": case_id,
        "evidence_id": evidence_id,
        "reference_id": reference_id.strip(),
        "source": source.strip(),
        "artifact_type": artifact_type.strip(),
        "artifact_id": artifact_id,
        "derived": derived,
    }

    if source_row_number is not None:
        if type(source_row_number) is not int or source_row_number < 1:
            raise ValueError("Invalid source row number.")

        result["source_row_number"] = source_row_number

    if import_id is not None:
        if type(import_id) is not int or import_id <= 0:
            raise ValueError("Invalid import ID.")

        result["import_id"] = import_id

    if source_file:
        result["source_file"] = source_file[
            :MAX_METADATA_STRING_LENGTH
        ]

    return result


def _android_fields(raw_data: str) -> list[tuple[str, Any]]:
    """Extract only explicitly allowlisted scalar Android fields."""
    parsed = _parse_json_object(raw_data)
    fields = []

    for key, value in parsed.items():
        if not isinstance(key, str):
            continue

        normalised_key = key.strip().lower()

        if normalised_key not in ANDROID_FIELD_ALLOWLIST:
            continue

        if isinstance(value, (str, int, float, bool)):
            fields.append((key, value))

    return fields


def _ftk_documents(
    db: Session,
    case_id: str,
    evidence_id: int,
) -> list[dict]:
    records = (
        db.query(Artifact)
        .filter(Artifact.evidence_id == evidence_id)
        .order_by(
            Artifact.source_row_number.asc(),
            Artifact.id.asc(),
        )
        .all()
    )

    documents = []

    for artifact in records:
        fields = [
            ("Source", "FTK"),
            ("Artifact ID", artifact.id),
            ("Evidence ID", evidence_id),
            ("Source row", artifact.source_row_number),
            ("Filename", artifact.filename),
            ("File path", artifact.file_path),
            ("MD5", artifact.md5),
            ("SHA-1", artifact.sha1),
            ("Extension", artifact.extension),
            ("Extension status", artifact.extension_status),
            ("Category", artifact.category),
            ("Recommendation", artifact.recommendation),
            ("Recommendation reason", artifact.recommendation_reason),
        ]

        alternative_categories = _parse_json_list(
            artifact.alternative_categories
        )

        safe_categories = [
            item[:256]
            for item in alternative_categories[:50]
            if isinstance(item, str) and item.strip()
        ]

        if safe_categories:
            fields.append((
                "Alternative categories",
                ", ".join(safe_categories),
            ))

        content = _document(fields)

        if not content:
            continue

        documents.append({
            "id": f"ftk:artifact:{artifact.id}",
            "document": content,
            "metadata": _metadata(
                case_id=case_id,
                evidence_id=evidence_id,
                reference_id=f"FTK-E{evidence_id}-A{artifact.id}",
                source="FTK",
                artifact_type="file_artifact",
                artifact_id=artifact.id,
                source_row_number=artifact.source_row_number,
            ),
        })

    return documents


def _registry_documents(
    db: Session,
    case_id: str,
    evidence_id: int,
) -> list[dict]:
    records = (
        db.query(RegistryArtifact)
        .filter(RegistryArtifact.evidence_id == evidence_id)
        .order_by(
            RegistryArtifact.source_row_number.asc(),
            RegistryArtifact.id.asc(),
        )
        .all()
    )

    documents = []

    for artifact in records:
        fields = [
            ("Source", "Windows Registry"),
            ("Source tool", artifact.source_tool),
            ("Artifact type", artifact.artifact_type),
            ("Artifact ID", artifact.id),
            ("Evidence ID", evidence_id),
            ("Source file", artifact.source_file),
            ("Source row", artifact.source_row_number),
            ("Hive type", artifact.hive_type),
            ("Registry source", artifact.source),
            ("Key path", artifact.key_path),
            ("Value name", artifact.value_name),
            ("Value type", artifact.value_type),
            ("Value data", artifact.value_data),
            ("Folder path", artifact.folder_path),
            ("Folder name", artifact.folder_name),
            ("Timestamp", artifact.timestamp),
            ("Raw timestamp", artifact.timestamp_raw),
            ("Description", artifact.description),
            ("Category", artifact.category),
        ]

        content = _document(fields)

        if not content:
            continue

        documents.append({
            "id": f"registry:artifact:{artifact.id}",
            "document": content,
            "metadata": _metadata(
                case_id=case_id,
                evidence_id=evidence_id,
                reference_id=f"REG-E{evidence_id}-A{artifact.id}",
                source="Registry",
                artifact_type=(
                    _string(artifact.artifact_type)
                    or "registry_artifact"
                ),
                artifact_id=artifact.id,
                source_row_number=artifact.source_row_number,
                source_file=artifact.source_file,
            ),
        })

    return documents


def _android_documents(
    db: Session,
    case_id: str,
    evidence_id: int,
) -> list[dict]:
    records = (
        db.query(AndroidArtifact, AndroidImport)
        .join(
            AndroidImport,
            AndroidArtifact.import_id == AndroidImport.id,
        )
        .filter(AndroidImport.evidence_id == evidence_id)
        .order_by(
            AndroidImport.id.asc(),
            AndroidArtifact.source_row_number.asc(),
            AndroidArtifact.id.asc(),
        )
        .all()
    )

    documents = []

    for artifact, android_import in records:
        fields = [
            ("Source", "Android"),
            ("Source tool", android_import.source_tool),
            ("Artifact type", artifact.artifact_type),
            ("Artifact ID", artifact.id),
            ("Import ID", android_import.id),
            ("Evidence ID", evidence_id),
            ("Source filename", android_import.source_filename),
            ("Source row", artifact.source_row_number),
        ]

        extracted_fields = _android_fields(artifact.raw_data)

        # Require at least one meaningful, supported artifact value.
        # Empty strings, nulls, booleans that are otherwise unsupported,
        # and non-finite numbers must not create metadata-only documents.
        meaningful_fields = [
            (key, value)
            for key, value in extracted_fields
            if _string(value) is not None
        ]

        if not meaningful_fields:
            continue

        fields.extend(meaningful_fields)
        content = _document(fields)

        if not content:
            continue

        documents.append({
            "id": f"android:artifact:{artifact.id}",
            "document": content,
            "metadata": _metadata(
                case_id=case_id,
                evidence_id=evidence_id,
                reference_id=f"ANDROID-E{evidence_id}-A{artifact.id}",
                source="Android",
                artifact_type=(
                    _string(artifact.artifact_type) or "unclassified"
                ),
                artifact_id=artifact.id,
                source_row_number=artifact.source_row_number,
                import_id=android_import.id,
                source_file=android_import.source_filename,
            ),
        })

    return documents


def _macb_documents(
    db: Session,
    case_id: str,
    evidence_id: int,
) -> list[dict]:
    records = (
        db.query(MACBArtifact, MACBImport)
        .join(
            MACBImport,
            MACBArtifact.import_id == MACBImport.id,
        )
        .filter(MACBImport.evidence_id == evidence_id)
        .order_by(
            MACBImport.id.asc(),
            MACBArtifact.source_row_number.asc(),
            MACBArtifact.id.asc(),
        )
        .all()
    )

    documents = []

    for artifact, macb_import in records:
        fields = [
            ("Source", "MACB original artifact"),
            ("Source tool", macb_import.source_tool),
            ("Artifact ID", artifact.id),
            ("Import ID", macb_import.id),
            ("Evidence ID", evidence_id),
            ("Source filename", macb_import.source_filename),
            ("Source row", artifact.source_row_number),
            ("Name", artifact.name),
            ("Location", artifact.location),
            ("Modified time", artifact.modified_time),
            ("Changed time", artifact.change_time),
            ("Accessed time", artifact.access_time),
            ("Created time", artifact.created_time),
            ("Raw modified time", artifact.modified_time_raw),
            ("Raw changed time", artifact.change_time_raw),
            ("Raw accessed time", artifact.access_time_raw),
            ("Raw created time", artifact.created_time_raw),
            ("Directory flags", artifact.flags_dir),
            ("Metadata flags", artifact.flags_meta),
            ("Size", artifact.size),
            ("Known status", artifact.known),
            ("MD5", artifact.md5),
            ("SHA-256", artifact.sha256),
            ("MIME type", artifact.mime_type),
            ("Extension", artifact.extension),
        ]

        content = _document(fields)

        if content:
            documents.append({
                "id": f"macb:artifact:{artifact.id}",
                "document": content,
                "metadata": _metadata(
                    case_id=case_id,
                    evidence_id=evidence_id,
                    reference_id=f"MACB-E{evidence_id}-A{artifact.id}",
                    source="MACB",
                    artifact_type="macb_original_artifact",
                    artifact_id=artifact.id,
                    source_row_number=artifact.source_row_number,
                    import_id=macb_import.id,
                    source_file=macb_import.source_filename,
                ),
            })

    findings = (
        db.query(MACBFinding, MACBArtifact, MACBImport)
        .join(
            MACBArtifact,
            MACBFinding.artifact_id == MACBArtifact.id,
        )
        .join(
            MACBImport,
            MACBArtifact.import_id == MACBImport.id,
        )
        .filter(MACBImport.evidence_id == evidence_id)
        .order_by(MACBFinding.id.asc())
        .all()
    )

    for finding, artifact, macb_import in findings:
        affected_fields = _parse_json_list(finding.affected_fields)

        safe_affected_fields = []

        for item in affected_fields[:50]:
            if isinstance(item, bool):
                continue

            if isinstance(item, float) and not math.isfinite(item):
                continue

            if isinstance(item, (str, int, float)):
                value = str(item).strip()

                if value:
                    safe_affected_fields.append(value[:256])

        fields = [
            ("Source", "MACB derived analysis finding"),
            ("Finding ID", finding.id),
            ("Original artifact ID", artifact.id),
            ("Import ID", macb_import.id),
            ("Evidence ID", evidence_id),
            ("Category", finding.category),
            ("Severity", finding.severity),
            ("Finding title", finding.title),
            ("Finding description", finding.description),
            ("Affected fields", ", ".join(safe_affected_fields)),
            ("Time difference seconds", finding.time_difference_seconds),
            ("Original artifact name", artifact.name),
            ("Original artifact location", artifact.location),
        ]

        content = _document(fields)

        if not content:
            continue

        documents.append({
            "id": f"macb:finding:{finding.id}",
            "document": content,
            "metadata": _metadata(
                case_id=case_id,
                evidence_id=evidence_id,
                reference_id=f"MACB-E{evidence_id}-F{finding.id}",
                source="MACB",
                artifact_type="macb_derived_finding",
                artifact_id=finding.id,
                import_id=macb_import.id,
                source_file=macb_import.source_filename,
                derived=True,
            ),
        })

    return documents


def build_evidence_documents(
    db: Session,
    case_id: str,
    evidence_id: int,
) -> list[dict]:
    """Collect and normalise supported artifacts for one Evidence record."""
    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError("A valid investigation ID is required.")

    case_id = case_id.strip()

    if len(case_id) > 128:
        raise ValueError("Investigation ID exceeds the permitted length.")

    if type(evidence_id) is not int or evidence_id <= 0:
        raise ValueError("A valid evidence ID is required.")

    documents = []
    documents.extend(_ftk_documents(db, case_id, evidence_id))
    documents.extend(_registry_documents(db, case_id, evidence_id))
    documents.extend(_android_documents(db, case_id, evidence_id))
    documents.extend(_macb_documents(db, case_id, evidence_id))

    identifiers = [item["id"] for item in documents]
    references = [
        item["metadata"]["reference_id"]
        for item in documents
    ]

    if len(identifiers) != len(set(identifiers)):
        raise ValueError(
            "Duplicate document IDs detected during indexing."
        )

    if len(references) != len(set(references)):
        raise ValueError(
            "Duplicate citation references detected during indexing."
        )

    return documents


def index_evidence_documents(
    db: Session,
    case_id: str,
    evidence_id: int,
) -> int:
    """Replace one evidence item's vectors using bounded, fail-closed batches."""
    documents = build_evidence_documents(
        db=db,
        case_id=case_id,
        evidence_id=evidence_id,
    )

    # Remove old vectors before indexing, including when the current
    # database state contains no supported artifacts.
    delete_evidence_documents(case_id, evidence_id)

    if not documents:
        return 0

    try:
        for start in range(0, len(documents), MAX_BATCH_SIZE):
            batch = documents[start:start + MAX_BATCH_SIZE]

            add_documents(
                ids=[item["id"] for item in batch],
                documents=[item["document"] for item in batch],
                metadatas=[item["metadata"] for item in batch],
            )
    except Exception:
        # Do not leave a partially indexed evidence item searchable.
        try:
            delete_evidence_documents(case_id, evidence_id)
        except Exception as cleanup_error:
            raise RuntimeError(
                "Evidence indexing failed and vector cleanup also failed."
            ) from cleanup_error

        raise

    return len(documents)
