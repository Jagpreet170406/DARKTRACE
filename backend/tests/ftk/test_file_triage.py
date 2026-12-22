
import pytest

from app.services.ftk.triage import (
    classify_file,
    extract_extension,
)


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (r"C:\Evidence\malware.exe", "exe"),
        (r"C:\Evidence\report.docx", "docx"),
        ("/evidence/database.sqlite", "sqlite"),
        (r"C:\Evidence\backup.tar.gz", "gz"),
        (r"C:\Evidence\README", None),
        (r"C:\Evidence\.bashrc", None),
        (r"C:\Evidence\folder.with.dots\file.txt", "txt"),
        (r"C:\Evidence\file.", None),
        ("", None),
    ],
)
def test_extract_extension(path, expected):
    assert extract_extension(path) == expected


@pytest.mark.parametrize(
    ("path", "category", "priority"),
    [
        (r"C:\Evidence\malware.exe", "executable", "High"),
        (r"C:\Evidence\report.docx", "document", "Medium"),
        (r"C:\Evidence\database.sqlite", "database", "High"),
        (r"C:\Evidence\backup.tar.gz", "archive", "Medium"),
        (r"C:\Evidence\script.ps1", "script", "High"),
        (r"C:\Evidence\photo.jpg", "image", "Standard"),
        (r"C:\Evidence\recording.mp4", "video", "Standard"),
        (r"C:\Evidence\mailbox.pst", "email", "High"),
        (r"C:\Evidence\system.evtx", "forensic", "High"),
    ],
)
def test_known_extensions(path, category, priority):
    result = classify_file(path)

    assert result["extension_status"] == "known"
    assert result["category"] == category
    assert result["recommendation"] == priority
    assert result["filename"]


@pytest.mark.parametrize(
    ("path", "category", "alternative"),
    [
        (r"C:\Evidence\app.apk", "executable", "archive"),
        (r"C:\Evidence\backup.jar", "executable", "archive"),
        (r"C:\Evidence\disk.raw", "forensic", "image"),
        (r"C:\Evidence\system.vmdk", "virtual_disk", "forensic"),
        (r"C:\Evidence\script.py", "script", "source_code"),
        (r"C:\Evidence\config.reg", "forensic", "configuration"),
    ],
)
def test_ambiguous_extensions(path, category, alternative):
    result = classify_file(path)

    assert result["extension_status"] == "known"
    assert result["category"] == category
    assert alternative in result["alternative_categories"]


def test_unknown_extension_is_retained():
    result = classify_file(r"C:\Evidence\unknown.xyz123")

    assert result["extension"] == "xyz123"
    assert result["extension_status"] == "unknown"
    assert result["category"] == "unknown"
    assert result["recommendation"] == "Review"


@pytest.mark.parametrize(
    "path",
    [
        r"C:\Evidence\README",
        r"C:\Evidence\.bashrc",
        r"C:\Evidence\file.",
    ],
)
def test_extensionless_files_are_retained(path):
    result = classify_file(path)

    assert result["extension"] is None
    assert result["extension_status"] == "no_extension"
    assert result["category"] == "extensionless"
    assert result["recommendation"] == "Review"


def test_compound_extension_is_recognised():
    result = classify_file(r"C:\Evidence\backup.tar.gz")

    assert result["extension"] == ".tar.gz"
    assert result["extension_status"] == "known"
    assert result["category"] == "archive"


def test_original_filename_is_preserved():
    path = r"C:\Evidence\Important_Report.DOCX"

    result = classify_file(path)

    assert result["filename"] == "Important_Report.DOCX"
    assert result["extension"] == "docx"


@pytest.mark.parametrize(
    ("extension", "category"),
    [
        ("rbf", "configuration"),
        ("msc", "configuration"),
        ("icm", "configuration"),
        ("nlp", "configuration"),
        ("rll", "executable"),
        ("ps1xml", "script"),
        ("pak", "archive"),
        ("mo", "document"),
        ("ime", "executable"),
        ("url", "web"),
        ("ascx", "web"),
        ("xap", "archive"),
        ("ttc", "font"),
        ("regtrans-ms", "forensic"),
        ("wpl", "document"),
        ("log1", "forensic"),
        ("log2", "forensic"),
        ("pyd", "executable"),
        ("acm", "executable"),
        ("tsp", "executable"),
        ("inc", "source_code"),
        ("master", "web"),
        ("diagpkg", "forensic"),
    ],
)
def test_newly_recognised_extensions(extension, category):
    result = classify_file(
        rf"C:\Evidence\sample.{extension}"
    )

    assert result["extension_status"] == "known"
    assert result["category"] == category


@pytest.mark.parametrize(
    "extension",
    [
        "bcm",
        "cmb",
        "elm",
        "rom",
        "png0",
        "uce",
        "tmp",
        "rest",
        "trx_dll",
    ],
)
def test_uncertain_extensions_remain_unknown(extension):
    result = classify_file(
        rf"C:\Evidence\sample.{extension}"
    )

    assert result["extension_status"] == "unknown"
    assert result["category"] == "unknown"
    assert result["recommendation"] == "Review"


def test_office_dll_trx_dll_is_classified_as_dll():
    path = r"C:\Evidence\XLSLICER.DLL.trx_dll"

    result = classify_file(path)

    assert result["extension"] == "dll"
    assert result["extension_status"] == "known"
    assert result["category"] == "executable"
    assert result["filename"] == "XLSLICER.DLL.trx_dll"


def test_office_rest_trx_dll_remains_unknown():
    path = r"C:\Evidence\XLINTL32.REST.trx_dll"

    result = classify_file(path)

    assert result["extension"] == "trx_dll"
    assert result["extension_status"] == "unknown"
    assert result["category"] == "unknown"
    assert result["filename"] == "XLINTL32.REST.trx_dll"


@pytest.mark.parametrize(
    ("path", "expected_extension", "expected_category"),
    [
        (
            r"C:\Evidence\kernelbase.dll_ef77984b",
            "dll",
            "executable",
        ),
        (
            r"C:\Evidence\ntoskrnl.exe_0fb0ab79",
            "exe",
            "executable",
        ),
        (
            r"C:\Evidence\file.tar.gz_a1b2c3d4",
            ".tar.gz",
            "archive",
        ),
    ],
)
def test_ftk_hash_suffix_classification(
    path,
    expected_extension,
    expected_category,
):
    result = classify_file(path)

    assert result["extension"] == expected_extension
    assert result["extension_status"] == "known"
    assert result["category"] == expected_category


def test_original_ftk_hash_suffix_filename_is_preserved():
    path = r"C:\Evidence\kernelbase.dll_ef77984b"

    result = classify_file(path)

    assert result["filename"] == "kernelbase.dll_ef77984b"
