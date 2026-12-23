
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from app.services.macb.csv_parser import (
    MACBCSVError,
    parse_autopsy_macb_csv,
)


HEADER = (
    "Name,Modified Time,Change Time,Access Time,Created Time,"
    "Size,Flags(Dir),Flags(Meta),Known,MD5 Hash,SHA-256 Hash,"
    "MIME Type,Extension,Location\n"
)

VALID_ROW = (
    "example.txt,"
    "2015-03-25 11:08:36 UTC,"
    "2015-03-25 11:08:36 UTC,"
    "2015-03-25 11:08:36 UTC,"
    "2015-03-25 11:08:36 UTC,"
    "1024,Allocated,Allocated,Known,"
    ",,text/plain,txt,/volume/example.txt\n"
)


class TestAutopsyMACBCSVParser(unittest.TestCase):

    def create_csv(self, content: str, encoding="utf-8") -> Path:
        temp_file = tempfile.NamedTemporaryFile(
            mode="w",
            encoding=encoding,
            newline="",
            suffix=".csv",
            delete=False,
        )

        temp_file.write(content)
        temp_file.close()

        path = Path(temp_file.name)

        self.addCleanup(path.unlink, missing_ok=True)

        return path

    def test_valid_autopsy_csv(self):
        path = self.create_csv(HEADER + VALID_ROW)

        rows = list(parse_autopsy_macb_csv(path))

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].name, "example.txt")
        self.assertEqual(rows[0].location, "/volume/example.txt")
        self.assertEqual(rows[0].size, 1024)

    def test_timestamp_is_parsed_as_utc(self):
        path = self.create_csv(HEADER + VALID_ROW)

        row = list(parse_autopsy_macb_csv(path))[0]

        self.assertEqual(
            row.modified_time,
            datetime(
                2015, 3, 25, 11, 8, 36,
                tzinfo=timezone.utc,
            ),
        )

        self.assertEqual(
            row.modified_time.tzinfo,
            timezone.utc,
        )

    def test_original_timestamp_is_preserved(self):
        path = self.create_csv(HEADER + VALID_ROW)

        row = list(parse_autopsy_macb_csv(path))[0]

        self.assertEqual(
            row.modified_time_raw,
            "2015-03-25 11:08:36 UTC",
        )

    def test_zero_timestamps_are_unavailable(self):
        zero_row = (
            "orphan.txt,"
            "0000-00-00 00:00:00,"
            "0000-00-00 00:00:00,"
            "0000-00-00 00:00:00,"
            "0000-00-00 00:00:00,"
            "0,Unallocated,Unallocated,Unknown,"
            ",,,,"
            "/volume/orphan.txt\n"
        )

        path = self.create_csv(HEADER + zero_row)

        row = list(parse_autopsy_macb_csv(path))[0]

        self.assertIsNone(row.modified_time)
        self.assertIsNone(row.change_time)
        self.assertIsNone(row.access_time)
        self.assertIsNone(row.created_time)

        self.assertEqual(
            row.modified_time_raw,
            "0000-00-00 00:00:00",
        )

    def test_zero_timestamp_with_utc_suffix(self):
        zero_row = VALID_ROW.replace(
            "2015-03-25 11:08:36 UTC",
            "0000-00-00 00:00:00 UTC",
        )

        path = self.create_csv(HEADER + zero_row)

        row = list(parse_autopsy_macb_csv(path))[0]

        self.assertIsNone(row.modified_time)

    def test_invalid_timestamp_is_rejected(self):
        invalid_row = VALID_ROW.replace(
            "2015-03-25 11:08:36 UTC",
            "not-a-date",
            1,
        )

        path = self.create_csv(HEADER + invalid_row)

        with self.assertRaises(MACBCSVError):
            list(parse_autopsy_macb_csv(path))

    def test_timestamp_without_utc_suffix_is_rejected(self):
        invalid_row = VALID_ROW.replace(
            "2015-03-25 11:08:36 UTC",
            "2015-03-25 11:08:36",
            1,
        )

        path = self.create_csv(HEADER + invalid_row)

        with self.assertRaises(MACBCSVError):
            list(parse_autopsy_macb_csv(path))

    def test_missing_required_header(self):
        content = (
            "Name,Modified Time,Location\n"
            "example.txt,2015-03-25 11:08:36 UTC,/example.txt\n"
        )

        path = self.create_csv(content)

        with self.assertRaises(MACBCSVError):
            list(parse_autopsy_macb_csv(path))

    def test_duplicate_headers_are_rejected(self):
        content = HEADER.replace(
            "Name,Modified Time",
            "Name,Name,Modified Time",
        )

        path = self.create_csv(content)

        with self.assertRaises(MACBCSVError):
            list(parse_autopsy_macb_csv(path))

    def test_utf8_bom_support(self):
        path = self.create_csv(
            HEADER + VALID_ROW,
            encoding="utf-8-sig",
        )

        rows = list(parse_autopsy_macb_csv(path))

        self.assertEqual(len(rows), 1)

    def test_case_insensitive_headers(self):
        content = HEADER.lower() + VALID_ROW

        path = self.create_csv(content)

        rows = list(parse_autopsy_macb_csv(path))

        self.assertEqual(len(rows), 1)

    def test_optional_hashes_can_be_empty(self):
        path = self.create_csv(HEADER + VALID_ROW)

        row = list(parse_autopsy_macb_csv(path))[0]

        self.assertIsNone(row.md5)
        self.assertIsNone(row.sha256)

    def test_allocated_and_unallocated_flags_are_preserved(self):
        allocated = list(
            parse_autopsy_macb_csv(
                self.create_csv(HEADER + VALID_ROW)
            )
        )[0]

        unallocated_row = VALID_ROW.replace(
            "Allocated,Allocated",
            "Unallocated,Unallocated",
        )

        unallocated = list(
            parse_autopsy_macb_csv(
                self.create_csv(HEADER + unallocated_row)
            )
        )[0]

        self.assertEqual(allocated.flags_dir, "Allocated")
        self.assertEqual(allocated.flags_meta, "Allocated")

        self.assertEqual(unallocated.flags_dir, "Unallocated")
        self.assertEqual(unallocated.flags_meta, "Unallocated")

    def test_duplicate_records_are_preserved(self):
        path = self.create_csv(HEADER + VALID_ROW + VALID_ROW)

        rows = list(parse_autopsy_macb_csv(path))

        self.assertEqual(len(rows), 2)

    def test_blank_rows_are_skipped(self):
        path = self.create_csv(
            HEADER + "\n" + VALID_ROW
        )

        rows = list(parse_autopsy_macb_csv(path))

        self.assertEqual(len(rows), 1)

    def test_missing_file_is_rejected(self):
        with self.assertRaises(MACBCSVError):
            list(
                parse_autopsy_macb_csv(
                    "nonexistent_autopsy_macb.csv"
                )
            )

    def test_negative_file_size_is_rejected(self):
        invalid_row = VALID_ROW.replace(",1024,", ",-1,")

        path = self.create_csv(HEADER + invalid_row)

        with self.assertRaises(MACBCSVError):
            list(parse_autopsy_macb_csv(path))

    def test_extra_csv_fields_are_rejected(self):
        invalid_row = VALID_ROW.rstrip("\n") + ",unexpected\n"

        path = self.create_csv(HEADER + invalid_row)

        with self.assertRaises(MACBCSVError):
            list(parse_autopsy_macb_csv(path))


if __name__ == "__main__":
    unittest.main()