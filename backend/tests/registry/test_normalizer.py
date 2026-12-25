
from datetime import datetime, timezone

import pytest

from app.services.registry.importer import RegistryRecord
from app.services.registry.sbecmd_importer import ShellBagRecord
from app.services.registry.normalizer import (
    MAX_TEXT_LENGTH,
    NormalizedRegistryEvent,
    RegistryNormalizationError,
    normalize_recmd_record,
    normalize_sbecmd_record,
    normalize_registry_records,
)



def make_recmd_record(**overrides):
    data = {
        "source_file": "NTUSER.DAT",
        "row_number": 2,
        "source": "NTUSER.DAT",
        "hive_type": "NTUSER",
        "key_path": r"Software\Microsoft\Windows\CurrentVersion\Run",
        "value_name": "Updater",
        "value_type": "REG_SZ",
        "value_data": r"C:\Tools\updater.exe",
        "last_write_timestamp": "2026-12-24T10:30:00Z",
        "last_write_timestamp_utc": "2026-12-24T10:30:00Z",
        "description": "Run entry",
        "category": "Persistence",
        "raw_fields": {
            "KeyPath": r"Software\Microsoft\Windows\CurrentVersion\Run"
        },
    }
    data.update(overrides)
    return RegistryRecord(**data)

def make_sbecmd_record(**overrides):
    data = {
        "source_file": "UsrClass.dat",
        "row_number": 3,
        "source": "UsrClass.dat",
        "hive_type": "USRCLASS",
        "user_name": "analyst",
        "folder_path": r"C:\Users\analyst\Documents",
        "folder_name": "Documents",
        "bag_path": r"Local Settings\Software\Microsoft\Windows\Shell\BagMRU",
        "last_write_timestamp": "2026-12-24T11:00:00Z",
        "modified_timestamp": None,
        "description": "ShellBag folder",
        "raw_fields": {"FolderPath": r"C:\Users\analyst\Documents"},
    }
    data.update(overrides)
    return ShellBagRecord(**data)


def test_normalize_recmd_record():
    record = make_recmd_record()

    result = normalize_recmd_record(record)

    assert isinstance(result, NormalizedRegistryEvent)
    assert result.source_tool == "RECmd"
    assert result.artifact_type == "registry_artifact"
    assert result.source_file == "NTUSER.DAT"
    assert result.source_row_number == 2
    assert result.hive_type == "NTUSER"
    assert result.key_path.endswith(r"\Run")
    assert result.value_name == "Updater"
    assert result.value_type == "REG_SZ"
    assert result.value_data.endswith("updater.exe")
    assert result.timestamp == datetime(
        2026, 12, 24, 10, 30, tzinfo=timezone.utc
    )
    assert result.category == "Persistence"


def test_normalize_sbecmd_record():
    record = make_sbecmd_record()

    result = normalize_sbecmd_record(record)

    assert result.source_tool == "SBECmd"
    assert result.artifact_type == "shellbag"
    assert result.source_file == "UsrClass.dat"
    assert result.source_row_number == 3
    assert result.key_path.endswith("BagMRU")
    assert result.folder_path.endswith("Documents")
    assert result.folder_name == "Documents"
    assert result.category == "ShellBags"
    assert result.value_name is None
    assert result.value_data is None


def test_sbecmd_uses_modified_timestamp_when_last_write_missing():
    record = make_sbecmd_record(
        last_write_timestamp=None,
        modified_timestamp="2026-12-23T08:15:00+08:00",
    )

    result = normalize_sbecmd_record(record)

    assert result.timestamp_raw == "2026-12-23T08:15:00+08:00"
    assert result.timestamp == datetime.fromisoformat(
        "2026-12-23T08:15:00+08:00"
    )


def test_invalid_timestamp_is_preserved_but_not_parsed():
    record = make_recmd_record(last_write_timestamp="not-a-timestamp")

    result = normalize_recmd_record(record)

    assert result.timestamp_raw == "not-a-timestamp"
    assert result.timestamp is None


def test_naive_timestamp_remains_timezone_naive():
    record = make_recmd_record(
        last_write_timestamp="2026-12-24T10:30:00"
    )

    result = normalize_recmd_record(record)

    assert result.timestamp == datetime(2026, 12, 24, 10, 30)
    assert result.timestamp.tzinfo is None


def test_raw_fields_are_preserved():
    raw_fields = {
        "KeyPath": r"Software\Example",
        "CustomColumn": "original value",
    }
    record = make_recmd_record(raw_fields=raw_fields)

    result = normalize_recmd_record(record)

    assert result.raw_data == raw_fields
    assert result.raw_data is not raw_fields


def test_optional_fields_are_normalized_to_none():
    record = make_recmd_record(
        source=None,
        hive_type=None,
        key_path=None,
        value_name=None,
        value_type=None,
        value_data=None,
        last_write_timestamp=None,
        description=None,
        category=None,
    )

    result = normalize_recmd_record(record)

    assert result.source is None
    assert result.hive_type is None
    assert result.key_path is None
    assert result.value_name is None
    assert result.value_type is None
    assert result.value_data is None
    assert result.timestamp_raw is None
    assert result.timestamp is None
    assert result.description is None
    assert result.category is None


def test_blank_text_is_normalized_to_none():
    record = make_recmd_record(
        source="   ",
        key_path=" ",
        value_data="",
        description="\t",
    )

    result = normalize_recmd_record(record)

    assert result.source is None
    assert result.key_path is None
    assert result.value_data is None
    assert result.description is None


@pytest.mark.parametrize("row_number", [0, -1, True, 1.5, "2", None])
def test_invalid_row_number_is_rejected(row_number):
    record = make_recmd_record(row_number=row_number)

    with pytest.raises(RegistryNormalizationError):
        normalize_recmd_record(record)


def test_wrong_record_type_is_rejected_by_recmd_normalizer():
    with pytest.raises(RegistryNormalizationError):
        normalize_recmd_record("not a record")


def test_wrong_record_type_is_rejected_by_sbecmd_normalizer():
    with pytest.raises(RegistryNormalizationError):
        normalize_sbecmd_record("not a record")


@pytest.mark.parametrize(
    "field_name",
    [
        "source_file",
        "source",
        "hive_type",
        "key_path",
        "value_name",
        "value_type",
        "value_data",
        "description",
        "category",
        "last_write_timestamp",
    ],
)
def test_oversized_recmd_fields_are_rejected(field_name):
    record = make_recmd_record(
        **{field_name: "x" * (MAX_TEXT_LENGTH + 1)}
    )

    with pytest.raises(RegistryNormalizationError):
        normalize_recmd_record(record)


def test_oversized_sbecmd_folder_path_is_rejected():
    record = make_sbecmd_record(
        folder_path="x" * (MAX_TEXT_LENGTH + 1)
    )

    with pytest.raises(RegistryNormalizationError):
        normalize_sbecmd_record(record)


def test_normalize_mixed_record_collection():
    recmd = make_recmd_record()
    sbecmd = make_sbecmd_record()

    results = normalize_registry_records([recmd, sbecmd])

    assert len(results) == 2
    assert results[0].source_tool == "RECmd"
    assert results[1].source_tool == "SBECmd"


def test_normalize_empty_collection():
    assert normalize_registry_records([]) == []


def test_normalize_rejects_non_list_collection():
    with pytest.raises(RegistryNormalizationError):
        normalize_registry_records((make_recmd_record(),))


def test_normalize_rejects_unsupported_collection_item():
    with pytest.raises(RegistryNormalizationError):
        normalize_registry_records([make_recmd_record(), "invalid"])


def test_sbecmd_blank_last_write_falls_back_to_modified_timestamp():
    record = make_sbecmd_record(
        last_write_timestamp=" ",
        modified_timestamp="2026-12-24T09:00:00Z",
    )

    result = normalize_sbecmd_record(record)

    assert result.timestamp_raw == "2026-12-24T09:00:00Z"
    assert result.timestamp == datetime(
        2026, 12, 24, 9, 0, tzinfo=timezone.utc
    )
