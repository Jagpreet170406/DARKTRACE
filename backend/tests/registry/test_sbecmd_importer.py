
import csv

import pytest

from app.services.registry.sbecmd_importer import (
    ShellBagsImportError,
    import_sbecmd_csv,
)


@pytest.fixture
def output_directory(tmp_path):
    directory = tmp_path / "output"
    directory.mkdir()
    return directory


@pytest.fixture
def valid_csv(output_directory):
    path = output_directory / "SBECmd_Output.csv"

    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "Source",
                "HiveType",
                "UserName",
                "FolderPath",
                "FolderName",
                "BagPath",
                "LastWriteTimestamp",
                "ModifiedTimestamp",
                "Description",
            ],
        )
        writer.writeheader()
        writer.writerow({
            "Source": "NTUSER.DAT",
            "HiveType": "NTUSER",
            "UserName": "TestUser",
            "FolderPath": "C:\\Users\\TestUser\\Documents",
            "FolderName": "Documents",
            "BagPath": "Software\\Microsoft\\Windows\\Shell\\BagMRU",
            "LastWriteTimestamp": "2026-12-24 10:30:00",
            "ModifiedTimestamp": "2026-12-24 10:30:00",
            "Description": "ShellBag folder entry",
        })

    return path


def test_imports_valid_sbecmd_csv(valid_csv, output_directory):
    result = import_sbecmd_csv(valid_csv, output_directory)

    assert len(result.records) == 1
    assert result.rows_skipped == 0
    assert result.source_file == "SBECmd_Output.csv"


def test_normalizes_shellbag_fields(valid_csv, output_directory):
    result = import_sbecmd_csv(valid_csv, output_directory)
    record = result.records[0]

    assert record.source == "NTUSER.DAT"
    assert record.hive_type == "NTUSER"
    assert record.user_name == "TestUser"
    assert record.folder_path == "C:\\Users\\TestUser\\Documents"
    assert record.folder_name == "Documents"
    assert record.bag_path.endswith("BagMRU")
    assert record.last_write_timestamp == "2026-12-24 10:30:00"
    assert record.modified_timestamp == "2026-12-24 10:30:00"
    assert record.description == "ShellBag folder entry"


def test_preserves_raw_fields(valid_csv, output_directory):
    result = import_sbecmd_csv(valid_csv, output_directory)
    record = result.records[0]

    assert record.raw_fields["FolderPath"] == (
        "C:\\Users\\TestUser\\Documents"
    )
    assert record.raw_fields["UserName"] == "TestUser"


def test_records_source_row_number(valid_csv, output_directory):
    result = import_sbecmd_csv(valid_csv, output_directory)

    assert result.records[0].row_number == 2


def test_accepts_case_insensitive_headers(output_directory):
    path = output_directory / "case.csv"
    path.write_text(
        "folderpath,FOLDERNAME,bagpath\n"
        "C:\\Users\\Test,Test,BagMRU\n",
        encoding="utf-8",
    )

    result = import_sbecmd_csv(path, output_directory)

    assert len(result.records) == 1
    assert result.records[0].folder_path == "C:\\Users\\Test"
    assert result.records[0].folder_name == "Test"


def test_accepts_alternative_folder_path_header(output_directory):
    path = output_directory / "alternative.csv"
    path.write_text(
        "FullPath,Name\n"
        "C:\\Users\\Test\\Downloads,Downloads\n",
        encoding="utf-8",
    )

    result = import_sbecmd_csv(path, output_directory)

    assert result.records[0].folder_path == (
        "C:\\Users\\Test\\Downloads"
    )
    assert result.records[0].folder_name == "Downloads"


def test_skips_empty_rows(output_directory):
    path = output_directory / "empty_rows.csv"
    path.write_text(
        "FolderPath,FolderName\n"
        "C:\\Users\\Test,Test\n"
        ",\n",
        encoding="utf-8",
    )

    result = import_sbecmd_csv(path, output_directory)

    assert len(result.records) == 1
    assert result.rows_skipped == 1


def test_preserves_missing_optional_fields(output_directory):
    path = output_directory / "optional.csv"
    path.write_text(
        "FolderPath\n"
        "C:\\Users\\Test\n",
        encoding="utf-8",
    )

    result = import_sbecmd_csv(path, output_directory)
    record = result.records[0]

    assert record.source is None
    assert record.hive_type is None
    assert record.user_name is None
    assert record.folder_name is None
    assert record.bag_path is None
    assert record.last_write_timestamp is None
    assert record.modified_timestamp is None


def test_rejects_unrecognized_headers(output_directory):
    path = output_directory / "invalid.csv"
    path.write_text(
        "ColumnA,ColumnB\n"
        "one,two\n",
        encoding="utf-8",
    )

    with pytest.raises(ShellBagsImportError):
        import_sbecmd_csv(path, output_directory)


def test_rejects_empty_csv(output_directory):
    path = output_directory / "empty.csv"
    path.write_text("", encoding="utf-8")

    with pytest.raises(ShellBagsImportError):
        import_sbecmd_csv(path, output_directory)


def test_rejects_file_outside_allowed_directory(tmp_path):
    allowed = tmp_path / "allowed"
    allowed.mkdir()

    outside = tmp_path / "outside.csv"
    outside.write_text(
        "FolderPath\n"
        "C:\\Users\\Test\n",
        encoding="utf-8",
    )

    with pytest.raises(ShellBagsImportError):
        import_sbecmd_csv(outside, allowed)


def test_rejects_non_csv_file(output_directory):
    path = output_directory / "input.txt"
    path.write_text("test", encoding="utf-8")

    with pytest.raises(ShellBagsImportError):
        import_sbecmd_csv(path, output_directory)


def test_rejects_missing_file(output_directory):
    path = output_directory / "missing.csv"

    with pytest.raises(ShellBagsImportError):
        import_sbecmd_csv(path, output_directory)


def test_rejects_duplicate_normalized_headers(output_directory):
    path = output_directory / "duplicate.csv"
    path.write_text(
        "FolderPath,folderpath,Name\n"
        "one,two,three\n",
        encoding="utf-8",
    )

    with pytest.raises(ShellBagsImportError):
        import_sbecmd_csv(path, output_directory)


def test_rejects_rows_with_extra_columns(output_directory):
    path = output_directory / "extra.csv"
    path.write_text(
        "FolderPath,FolderName\n"
        "C:\\Users\\Test,Test,unexpected\n",
        encoding="utf-8",
    )

    with pytest.raises(ShellBagsImportError):
        import_sbecmd_csv(path, output_directory)


def test_rejects_oversized_csv(output_directory, monkeypatch):
    import app.services.registry.sbecmd_importer as importer

    path = output_directory / "large.csv"
    path.write_text("FolderPath\n", encoding="utf-8")

    monkeypatch.setattr(importer, "MAX_CSV_SIZE_BYTES", 1)

    with pytest.raises(ShellBagsImportError):
        import_sbecmd_csv(path, output_directory)


def test_rejects_directory_as_csv_input(output_directory):
    directory = output_directory / "folder.csv"
    directory.mkdir()

    with pytest.raises(ShellBagsImportError):
        import_sbecmd_csv(directory, output_directory)


def test_preserves_unicode_folder_names(output_directory):
    path = output_directory / "unicode.csv"
    path.write_text(
        "FolderPath,FolderName\n"
        "C:\\Users\\Test,研究資料\n",
        encoding="utf-8",
    )

    result = import_sbecmd_csv(path, output_directory)

    assert result.records[0].folder_name == "研究資料"


def test_accepts_utf8_bom(valid_csv, output_directory):
    result = import_sbecmd_csv(valid_csv, output_directory)

    assert len(result.records) == 1
    assert result.records[0].user_name == "TestUser"


def test_preserves_unparsed_timestamps(valid_csv, output_directory):
    result = import_sbecmd_csv(valid_csv, output_directory)
    record = result.records[0]

    assert record.last_write_timestamp == "2026-12-24 10:30:00"
    assert record.modified_timestamp == "2026-12-24 10:30:00"
