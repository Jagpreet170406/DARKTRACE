import tempfile
import unittest
from pathlib import Path

from app.services.android.csv_parser import parse_android_csv


class TestAndroidCSVParser(unittest.TestCase):

    def parse_content(self, content):
        temporary_file = tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            suffix=".csv",
            delete=False,
        )

        try:
            temporary_file.write(content)
            temporary_file.close()

            return list(parse_android_csv(temporary_file.name))
        finally:
            Path(temporary_file.name).unlink(missing_ok=True)

    def test_parses_valid_csv_and_preserves_values(self):
        rows = self.parse_content(
            'Name,Phone,Message\n'
            'Alice,+6591234567,"Hello, world"\n'
            'Bob,+6587654321,"Second message"\n'
        )

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].raw_data["Name"], "Alice")
        self.assertEqual(rows[0].raw_data["Phone"], "+6591234567")
        self.assertEqual(rows[0].raw_data["Message"], "Hello, world")
        self.assertEqual(rows[1].raw_data["Name"], "Bob")

    def test_preserves_utf8_bom_compatibility(self):
        rows = self.parse_content(
            '\ufeffName,Message\n'
            'Alice,"你好"\n'
        )

        self.assertEqual(rows[0].raw_data["Name"], "Alice")
        self.assertEqual(rows[0].raw_data["Message"], "你好")

    def test_rejects_duplicate_headers_case_insensitively(self):
        with self.assertRaises(ValueError):
            self.parse_content(
                'Name,name\n'
                'Alice,Bob\n'
            )

    def test_rejects_empty_header(self):
        with self.assertRaises(ValueError):
            self.parse_content(
                'Name,,Phone\n'
                'Alice,Test,123\n'
            )

    def test_rejects_mismatched_column_count(self):
        with self.assertRaises(ValueError):
            self.parse_content(
                'Name,Phone\n'
                'Alice,123,Extra\n'
            )

    def test_rejects_empty_file(self):
        with self.assertRaises(ValueError):
            self.parse_content("")

    def test_rejects_header_without_records(self):
        with self.assertRaises(ValueError):
            self.parse_content("Name,Phone\n")

    def test_rejects_too_many_columns(self):
        headers = ",".join(
            f"Column{i}" for i in range(257)
        )

        values = ",".join(
            f"Value{i}" for i in range(257)
        )

        with self.assertRaises(ValueError):
            self.parse_content(f"{headers}\n{values}\n")

    def test_rejects_oversized_field(self):
        oversized_value = "A" * (1024 * 1024 + 1)

        with self.assertRaises(ValueError):
            self.parse_content(
                f"Name\n{oversized_value}\n"
            )


if __name__ == "__main__":
    unittest.main()
