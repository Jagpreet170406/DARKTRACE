
"""Normalize RECmd and SBECmd records into common Registry events."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.services.registry.importer import RegistryRecord
from app.services.registry.sbecmd_importer import ShellBagRecord


MAX_TEXT_LENGTH = 100_000


class RegistryNormalizationError(ValueError):
    """Raised when a Registry record cannot be normalized."""


@dataclass(frozen=True)
class NormalizedRegistryEvent:
    """Common event structure for Registry forensic artifacts."""

    source_tool: str
    artifact_type: str
    source_file: str
    source_row_number: int
    hive_type: str | None
    source: str | None
    key_path: str | None
    value_name: str | None
    value_type: str | None
    value_data: str | None
    folder_path: str | None
    folder_name: str | None
    timestamp_raw: str | None
    timestamp: datetime | None
    description: str | None
    category: str | None
    raw_data: dict[str, Any] = field(default_factory=dict)


def _clean_text(
    value: str | None,
    field_name: str,
) -> str | None:
    if value is None:
        return None

    if not isinstance(value, str):
        raise RegistryNormalizationError(
            f"{field_name} must be a string or None."
        )

    cleaned = value.strip()

    if not cleaned:
        return None

    if len(cleaned) > MAX_TEXT_LENGTH:
        raise RegistryNormalizationError(
            f"{field_name} exceeds the maximum permitted length."
        )

    return cleaned


def _parse_timestamp(value: str | None) -> datetime | None:
    """Parse a timestamp without assuming a timezone."""

    cleaned = _clean_text(value, "timestamp")

    if cleaned is None:
        return None

    # Normalize common UTC suffixes while preserving the original string
    # separately in timestamp_raw.
    normalized = cleaned

    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"

    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def _validate_row_number(row_number: int) -> int:
    if (
        isinstance(row_number, bool)
        or not isinstance(row_number, int)
        or row_number < 1
    ):
        raise RegistryNormalizationError(
            "Source row number must be a positive integer."
        )

    return row_number


def normalize_recmd_record(
    record: RegistryRecord,
) -> NormalizedRegistryEvent:
    """Convert one RECmd record into a common Registry event."""

    if not isinstance(record, RegistryRecord):
        raise RegistryNormalizationError(
            "Expected a RegistryRecord from the RECmd importer."
        )

    timestamp_raw = _clean_text(
        record.last_write_timestamp,
        "last_write_timestamp",
    )

    return NormalizedRegistryEvent(
        source_tool="RECmd",
        artifact_type="registry_artifact",
        source_file=_clean_text(record.source_file, "source_file") or "",
        source_row_number=_validate_row_number(record.row_number),
        hive_type=_clean_text(record.hive_type, "hive_type"),
        source=_clean_text(record.source, "source"),
        key_path=_clean_text(record.key_path, "key_path"),
        value_name=_clean_text(record.value_name, "value_name"),
        value_type=_clean_text(record.value_type, "value_type"),
        value_data=_clean_text(record.value_data, "value_data"),
        folder_path=None,
        folder_name=None,
        timestamp_raw=timestamp_raw,
        timestamp=_parse_timestamp(timestamp_raw),
        description=_clean_text(record.description, "description"),
        category=_clean_text(record.category, "category"),
        raw_data=dict(record.raw_fields),
    )


def normalize_sbecmd_record(
    record: ShellBagRecord,
) -> NormalizedRegistryEvent:
    """Convert one SBECmd ShellBag record into a common Registry event."""

    if not isinstance(record, ShellBagRecord):
        raise RegistryNormalizationError(
            "Expected a ShellBagRecord from the SBECmd importer."
        )

    timestamp_raw = (
        _clean_text(
            record.last_write_timestamp,
            "last_write_timestamp",
        )
        or _clean_text(
            record.modified_timestamp,
            "modified_timestamp",
        )
    )

    return NormalizedRegistryEvent(
        source_tool="SBECmd",
        artifact_type="shellbag",
        source_file=_clean_text(record.source_file, "source_file") or "",
        source_row_number=_validate_row_number(record.row_number),
        hive_type=_clean_text(record.hive_type, "hive_type"),
        source=_clean_text(record.source, "source"),
        key_path=_clean_text(record.bag_path, "bag_path"),
        value_name=None,
        value_type=None,
        value_data=None,
        folder_path=_clean_text(record.folder_path, "folder_path"),
        folder_name=_clean_text(record.folder_name, "folder_name"),
        timestamp_raw=timestamp_raw,
        timestamp=_parse_timestamp(timestamp_raw),
        description=_clean_text(record.description, "description"),
        category="ShellBags",
        raw_data=dict(record.raw_fields),
    )


def normalize_registry_records(
    records: list[RegistryRecord | ShellBagRecord],
) -> list[NormalizedRegistryEvent]:
    """Normalize a collection of RECmd and SBECmd records."""

    if not isinstance(records, list):
        raise RegistryNormalizationError(
            "Records must be supplied as a list."
        )

    normalized: list[NormalizedRegistryEvent] = []

    for record in records:
        if isinstance(record, RegistryRecord):
            normalized.append(normalize_recmd_record(record))
        elif isinstance(record, ShellBagRecord):
            normalized.append(normalize_sbecmd_record(record))
        else:
            raise RegistryNormalizationError(
                "Unsupported Registry record type."
            )

    return normalized
