
import csv

import pytest

from app.services.registry.importer import (
    RegistryImportError,
    import_recmd_csv,
)


@pytest.fixture
def output_directory(tmp_path):
    directory = tmp_path / "output"
    directory.mkdir()
    return directory


@pytest.fixture
def valid_csv(output_directory):
    path = output_directory / "RECmd_Output.csv"

    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "Source",
                "HiveType",
                "KeyPath",
                "ValueName",
                "ValueType",
                "ValueData",
                "LastWriteTimestamp",
                "Description",
                "Category",
            ],
        )
        writer.writeheader()
        writer.writerow({
            "Source": "NTUSER.DAT",
            "HiveType": "NTUSER",
            "KeyPath": "Software\\Microsoft\\Windows\\CurrentVersion\\Run",
            "ValueName": "Example",
            "ValueType": "REG_SZ",
            "ValueData": "example.exe",
            "LastWriteTimestamp": "2026-12-24 10:30:00",
            "Description": "Example startup entry",
            "Category": "Persistence",
        })

    return path


def test_imports_valid_recmd_csv(valid_csv, output_directory):
    result = import_recmd_csv(valid_csv, output_directory)

    assert len(result.records) == 1
    assert result.rows_skipped == 0
    assert result.source_file == "RECmd_Output.csv"


def test_normalizes_record_fields(valid_csv, output_directory):
    result = import_recmd_csv(valid_csv, output_directory)
    record = result.records[0]

    assert record.source == "NTUSER.DAT"
    assert record.hive_type == "NTUSER"
    assert record.key_path.endswith("\\Run")
    assert record.value_name == "Example"
    assert record.value_type == "REG_SZ"
    assert record.value_data == "example.exe"
    assert record.last_write_timestamp == "2026-12-24 10:30:00"
    assert record.description == "Example startup entry"
    assert record.category == "Persistence"


def test_preserves_raw_fields(valid_csv, output_directory):
    result = import_recmd_csv(valid_csv, output_directory)
    record = result.records[0]

    assert record.raw_fields["ValueData"] == "example.exe"
    assert record.raw_fields["HiveType"] == "NTUSER"


def test_records_source_row_number(valid_csv, output_directory):
    result = import_recmd_csv(valid_csv, output_directory)

    assert result.records[0].row_number == 2


def test_accepts_headers_with_different_case(output_directory):
    path = output_directory / "case.csv"
    path.write_text(
        "keypath,VALUENAME,valuedata\n"
        "Software\\Example,Test,value\n",
        encoding="utf-8",
    )

    result = import_recmd_csv(path, output_directory)

    assert len(result.records) == 1
    assert result.records[0].key_path == "Software\\Example"
    assert result.records[0].value_name == "Test"
    assert result.records[0].value_data == "value"


def test_skips_empty_rows(output_directory):
    path = output_directory / "empty_rows.csv"
    path.write_text(
        "KeyPath,ValueName,ValueData\n"
        "Software\\Example,Test,value\n"
        ",,\n",
        encoding="utf-8",
    )

    result = import_recmd_csv(path, output_directory)

    assert len(result.records) == 1
    assert result.rows_skipped == 1


def test_preserves_missing_optional_fields(output_directory):
    path = output_directory / "optional.csv"
    path.write_text(
        "KeyPath,ValueName,ValueData\n"
        "Software\\Example,Test,value\n",
        encoding="utf-8",
    )

    result = import_recmd_csv(path, output_directory)
    record = result.records[0]

    assert record.source is None
    assert record.hive_type is None
    assert record.description is None
    assert record.category is None


def test_rejects_csv_without_recognizable_headers(output_directory):
    path = output_directory / "invalid.csv"
    path.write_text(
        "ColumnA,ColumnB\n"
        "one,two\n",
        encoding="utf-8",
    )

    with pytest.raises(RegistryImportError):
        import_recmd_csv(path, output_directory)


def test_rejects_empty_csv(output_directory):
    path = output_directory / "empty.csv"
    path.write_text("", encoding="utf-8")

    with pytest.raises(RegistryImportError):
        import_recmd_csv(path, output_directory)


def test_rejects_file_outside_allowed_directory(tmp_path):
    allowed = tmp_path / "allowed"
    allowed.mkdir()

    outside = tmp_path / "outside.csv"
    outside.write_text(
        "KeyPath\nSoftware\\Example\n",
        encoding="utf-8",
    )

    with pytest.raises(RegistryImportError):
        import_recmd_csv(outside, allowed)


def test_rejects_non_csv_file(output_directory):
    path = output_directory / "input.txt"
    path.write_text("test", encoding="utf-8")

    with pytest.raises(RegistryImportError):
        import_recmd_csv(path, output_directory)


def test_rejects_missing_file(output_directory):
    path = output_directory / "missing.csv"

    with pytest.raises(RegistryImportError):
        import_recmd_csv(path, output_directory)


def test_rejects_duplicate_normalized_headers(output_directory):
    path = output_directory / "duplicate.csv"
    path.write_text(
        "KeyPath,keypath,ValueData\n"
        "one,two,three\n",
        encoding="utf-8",
    )

    with pytest.raises(RegistryImportError):
        import_recmd_csv(path, output_directory)


def test_rejects_rows_with_extra_columns(output_directory):
    path = output_directory / "extra.csv"
    path.write_text(
        "KeyPath,ValueData\n"
        "Software\\Example,value,unexpected\n",
        encoding="utf-8",
    )

    with pytest.raises(RegistryImportError):
        import_recmd_csv(path, output_directory)


def test_rejects_oversized_csv(output_directory, monkeypatch):
    import app.services.registry.importer as importer

    path = output_directory / "large.csv"
    path.write_text("KeyPath\n", encoding="utf-8")

    monkeypatch.setattr(importer, "MAX_CSV_SIZE_BYTES", 1)

    with pytest.raises(RegistryImportError):
        import_recmd_csv(path, output_directory)


def test_rejects_directory_as_csv_input(output_directory):
    directory = output_directory / "folder.csv"
    directory.mkdir()

    with pytest.raises(RegistryImportError):
        import_recmd_csv(directory, output_directory)


def test_preserves_unicode_values(output_directory):
    path = output_directory / "unicode.csv"
    path.write_text(
        "KeyPath,ValueName,ValueData\n"
        "Software\\Example,User,研究用アプリ.exe\n",
        encoding="utf-8",
    )

    result = import_recmd_csv(path, output_directory)

    assert result.records[0].value_data == "研究用アプリ.exe"


def test_accepts_utf8_bom(valid_csv, output_directory):
    result = import_recmd_csv(valid_csv, output_directory)

    assert len(result.records) == 1
    assert result.records[0].value_name == "Example"


def test_keeps_unparsed_timestamp_as_source_text(valid_csv, output_directory):
    result = import_recmd_csv(valid_csv, output_directory)
    record = result.records[0]

    assert record.last_write_timestamp == "2026-12-24 10:30:00"
    assert record.last_write_timestamp_utc is None
