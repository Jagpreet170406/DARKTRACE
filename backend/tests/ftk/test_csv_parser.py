import csv
import tempfile
import unittest
from pathlib import Path

from app.services.ftk.csv_parser import (
    FTKCSVError,
    parse_ftk_csv,
)


class TestFTKCSVParser(unittest.TestCase):

    def create_csv(self, content: str, encoding="utf-8") -> Path:
        """Create a temporary CSV file for testing."""

        temp_file = tempfile.NamedTemporaryFile(
            mode="w",
            encoding=encoding,
            newline="",
            suffix=".csv",
            delete=False,
        )

        temp_file.write(content)
        temp_file.close()

        self.addCleanup(Path(temp_file.name).unlink, missing_ok=True)

        return Path(temp_file.name)

    def create_binary_csv(self, content: bytes) -> Path:
        """Create a temporary CSV file containing raw bytes."""

        temp_file = tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=".csv",
            delete=False,
        )

        temp_file.write(content)
        temp_file.close()

        self.addCleanup(Path(temp_file.name).unlink, missing_ok=True)

        return Path(temp_file.name)

    def test_valid_csv(self):
        content = (
            "MD5,SHA1,FileNames\n"
            "d41d8cd98f00b204e9800998ecf8427e,"
            "da39a3ee5e6b4b0d3255bfef95601890afd80709,"
            "example.txt\n"
        )

        file_path = self.create_csv(content)
        rows = list(parse_ftk_csv(file_path))

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].file_names, "example.txt")

    def test_utf8_bom_support(self):
        content = (
            "MD5,SHA1,FileNames\n"
            "d41d8cd98f00b204e9800998ecf8427e,"
            "da39a3ee5e6b4b0d3255bfef95601890afd80709,"
            "example.txt\n"
        )

        file_path = self.create_csv(content, encoding="utf-8-sig")
        rows = list(parse_ftk_csv(file_path))

        self.assertEqual(len(rows), 1)

    def test_case_insensitive_headers(self):
        content = (
            "md5,sha1,filenames\n"
            "d41d8cd98f00b204e9800998ecf8427e,"
            "da39a3ee5e6b4b0d3255bfef95601890afd80709,"
            "example.txt\n"
        )

        file_path = self.create_csv(content)
        rows = list(parse_ftk_csv(file_path))

        self.assertEqual(len(rows), 1)

    def test_missing_required_header(self):
        content = "MD5,SHA1\nexample,example\n"

        file_path = self.create_csv(content)

        with self.assertRaises(FTKCSVError):
            list(parse_ftk_csv(file_path))

    def test_missing_file(self):
        with self.assertRaises(FTKCSVError):
            list(parse_ftk_csv("nonexistent_ftk_file.csv"))

    def test_extra_csv_fields(self):
        content = (
            "MD5,SHA1,FileNames\n"
            "d41d8cd98f00b204e9800998ecf8427e,"
            "da39a3ee5e6b4b0d3255bfef95601890afd80709,"
            "example.txt,unexpected\n"
        )

        file_path = self.create_csv(content)
        rows = list(parse_ftk_csv(file_path))

        self.assertEqual(rows[0].extra_fields, ("unexpected",))

    def test_empty_csv(self):
        file_path = self.create_csv("")

        with self.assertRaises(FTKCSVError):
            list(parse_ftk_csv(file_path))

    def test_duplicate_records_are_preserved(self):
        record = (
            "d41d8cd98f00b204e9800998ecf8427e,"
            "da39a3ee5e6b4b0d3255bfef95601890afd80709,"
            "example.txt\n"
        )

        content = "MD5,SHA1,FileNames\n" + record + record

        file_path = self.create_csv(content)
        rows = list(parse_ftk_csv(file_path))

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].md5, rows[1].md5)

    def test_short_row_preserves_missing_values(self):
        content = (
            "MD5,SHA1,FileNames\n"
            "d41d8cd98f00b204e9800998ecf8427e\n"
        )

        file_path = self.create_csv(content)
        rows = list(parse_ftk_csv(file_path))

        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0].sha1)
        self.assertIsNone(rows[0].file_names)

    def test_duplicate_headers_are_rejected(self):
        content = (
            "MD5,md5,SHA1,FileNames\n"
            "d41d8cd98f00b204e9800998ecf8427e,"
            "d41d8cd98f00b204e9800998ecf8427e,"
            "da39a3ee5e6b4b0d3255bfef95601890afd80709,"
            "example.txt\n"
        )

        file_path = self.create_csv(content)

        with self.assertRaises(FTKCSVError):
            list(parse_ftk_csv(file_path))

    def test_malformed_csv_quoting_is_rejected(self):
        content = (
            "MD5,SHA1,FileNames\n"
            'd41d8cd98f00b204e9800998ecf8427e,'
            'da39a3ee5e6b4b0d3255bfef95601890afd80709,'
            '"unterminated filename\n'
        )

        file_path = self.create_csv(content)

        with self.assertRaises(FTKCSVError):
            list(parse_ftk_csv(file_path))

    def test_invalid_utf8_is_rejected(self):
        content = (
            b"MD5,SHA1,FileNames\n"
            b"d41d8cd98f00b204e9800998ecf8427e,"
            b"da39a3ee5e6b4b0d3255bfef95601890afd80709,"
            b"invalid-\xff-filename.txt\n"
        )

        file_path = self.create_binary_csv(content)

        with self.assertRaises(FTKCSVError):
            list(parse_ftk_csv(file_path))

    def test_oversized_csv_field_is_rejected(self):
        oversized_value = "A" * (csv.field_size_limit() + 1)

        content = (
            "MD5,SHA1,FileNames\n"
            "d41d8cd98f00b204e9800998ecf8427e,"
            "da39a3ee5e6b4b0d3255bfef95601890afd80709,"
            f"{oversized_value}\n"
        )

        file_path = self.create_csv(content)

        with self.assertRaises(FTKCSVError):
            list(parse_ftk_csv(file_path))


if __name__ == "__main__":
    unittest.main()
