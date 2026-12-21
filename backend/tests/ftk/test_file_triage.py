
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
