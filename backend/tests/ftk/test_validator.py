import unittest

from app.services.ftk.csv_parser import FTKCSVRow
from app.services.ftk.validator import (
    validate_ftk_row,
    is_valid_ftk_row,
)


class TestFTKValidator(unittest.TestCase):

    def create_valid_row(self):
        return FTKCSVRow(
            row_number=2,
            md5="d41d8cd98f00b204e9800998ecf8427e",
            sha1="da39a3ee5e6b4b0d3255bfef95601890afd80709",
            file_names="example.txt",
        )

    def test_valid_row(self):
        row = self.create_valid_row()

        self.assertEqual(validate_ftk_row(row), [])
        self.assertTrue(is_valid_ftk_row(row))

    def test_invalid_md5_length(self):
        row = self.create_valid_row()
        row.md5 = "12345"

        issues = validate_ftk_row(row)

        self.assertTrue(any(issue.field == "MD5" for issue in issues))

    def test_invalid_md5_characters(self):
        row = self.create_valid_row()
        row.md5 = "z" * 32

        issues = validate_ftk_row(row)

        self.assertTrue(any(issue.field == "MD5" for issue in issues))

    def test_invalid_sha1_length(self):
        row = self.create_valid_row()
        row.sha1 = "12345"

        issues = validate_ftk_row(row)

        self.assertTrue(any(issue.field == "SHA1" for issue in issues))

    def test_invalid_sha1_characters(self):
        row = self.create_valid_row()
        row.sha1 = "z" * 40

        issues = validate_ftk_row(row)

        self.assertTrue(any(issue.field == "SHA1" for issue in issues))

    def test_missing_md5(self):
        row = self.create_valid_row()
        row.md5 = None

        issues = validate_ftk_row(row)

        self.assertTrue(any(issue.field == "MD5" for issue in issues))

    def test_missing_sha1(self):
        row = self.create_valid_row()
        row.sha1 = None

        issues = validate_ftk_row(row)

        self.assertTrue(any(issue.field == "SHA1" for issue in issues))

    def test_empty_filename(self):
        row = self.create_valid_row()
        row.file_names = "   "

        issues = validate_ftk_row(row)

        self.assertTrue(any(issue.field == "FileNames" for issue in issues))

    def test_extra_csv_fields(self):
        row = self.create_valid_row()
        row.extra_fields = ("unexpected",)

        issues = validate_ftk_row(row)

        self.assertTrue(any(issue.field == "CSV" for issue in issues))

    def test_multiple_validation_errors(self):
        row = FTKCSVRow(
            row_number=5,
            md5="invalid",
            sha1="invalid",
            file_names="",
        )

        issues = validate_ftk_row(row)

        self.assertGreaterEqual(len(issues), 3)
        self.assertFalse(is_valid_ftk_row(row))

    def test_validation_preserves_original_values(self):
        row = self.create_valid_row()
        original_md5 = row.md5
        original_sha1 = row.sha1
        original_filename = row.file_names

        validate_ftk_row(row)

        self.assertEqual(row.md5, original_md5)
        self.assertEqual(row.sha1, original_sha1)
        self.assertEqual(row.file_names, original_filename)

    def test_hashes_with_surrounding_whitespace_are_validated(self):
        row = self.create_valid_row()
        original_md5 = row.md5
        original_sha1 = row.sha1

        row.md5 = f" {original_md5} "
        row.sha1 = f" {original_sha1} "

        issues = validate_ftk_row(row)

        self.assertEqual(issues, [])
        self.assertEqual(row.md5, f" {original_md5} ")
        self.assertEqual(row.sha1, f" {original_sha1} ")

    def test_uppercase_hashes_are_valid(self):
        row = self.create_valid_row()
        row.md5 = row.md5.upper()
        row.sha1 = row.sha1.upper()

        self.assertEqual(validate_ftk_row(row), [])
        self.assertTrue(is_valid_ftk_row(row))

    def test_long_unicode_forensic_path_is_preserved(self):
        row = self.create_valid_row()
        original_path = (
            "C:\\Evidence\\调查资料\\"
            + ("重要文件" * 300)
            + ".txt"
        )
        row.file_names = original_path

        issues = validate_ftk_row(row)

        self.assertEqual(issues, [])
        self.assertEqual(row.file_names, original_path)


if __name__ == "__main__":
    unittest.main()
