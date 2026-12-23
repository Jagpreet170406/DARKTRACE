
import unittest
from datetime import datetime, timezone

from app.services.macb.analyzer import (
    analyze_macb_records,
    analyze_macb_row,
)
from app.services.macb.csv_parser import MACBCSVRow


def create_row(
    *,
    row_number=2,
    modified=None,
    change=None,
    access=None,
    created=None,
    location="/volume/example.txt",
    flags_dir="Allocated",
    flags_meta="Allocated",
):
    return MACBCSVRow(
        row_number=row_number,
        name="example.txt",
        location=location,
        modified_time_raw="",
        change_time_raw="",
        access_time_raw="",
        created_time_raw="",
        modified_time=modified,
        change_time=change,
        access_time=access,
        created_time=created,
        flags_dir=flags_dir,
        flags_meta=flags_meta,
        size=1024,
        known=None,
        md5=None,
        sha256=None,
        mime_type=None,
        extension="txt",
    )


class TestMACBAnalyzer(unittest.TestCase):

    def test_identical_timestamps_produce_no_divergence(self):
        timestamp = datetime(
            2015, 3, 25, 11, 8, 36,
            tzinfo=timezone.utc,
        )

        row = create_row(
            modified=timestamp,
            change=timestamp,
            access=timestamp,
            created=timestamp,
        )

        findings = analyze_macb_row(row)

        self.assertFalse(
            any(f.category == "timestamp_divergence" for f in findings)
        )

        self.assertFalse(
            any(f.category == "missing_timestamps" for f in findings)
        )

    def test_small_timestamp_difference_is_informational(self):
        base = datetime(
            2015, 3, 25, 11, 8, 36,
            tzinfo=timezone.utc,
        )

        row = create_row(
            modified=base,
            change=base,
            access=base,
            created=base.replace(second=56),
        )

        findings = analyze_macb_row(row)

        divergence = next(
            f for f in findings
            if f.category == "timestamp_divergence"
        )

        self.assertEqual(divergence.severity, "info")
        self.assertEqual(divergence.time_difference_seconds, 20)

    def test_large_timestamp_difference_requires_review(self):
        old = datetime(
            2009, 7, 14, 5, 8, 56,
            tzinfo=timezone.utc,
        )

        recent = datetime(
            2015, 3, 25, 11, 14, 20,
            tzinfo=timezone.utc,
        )

        row = create_row(
            modified=old,
            change=recent,
            access=old,
            created=old,
        )

        findings = analyze_macb_row(row)

        divergence = next(
            f for f in findings
            if f.category == "timestamp_divergence"
        )

        self.assertEqual(divergence.severity, "review")
        self.assertIn("does not establish timestomping", divergence.description)

    def test_missing_timestamps_are_informational(self):
        row = create_row()

        findings = analyze_macb_row(row)

        missing = next(
            f for f in findings
            if f.category == "missing_timestamps"
        )

        self.assertEqual(missing.severity, "info")
        self.assertEqual(
            len(missing.affected_fields),
            4,
        )

    def test_missing_location_is_informational(self):
        row = create_row(location=None)

        findings = analyze_macb_row(row)

        missing = next(
            f for f in findings
            if f.category == "missing_location"
        )

        self.assertEqual(missing.severity, "info")
        self.assertEqual(missing.affected_fields, ("Location",))

    def test_unallocated_record_is_not_automatically_flagged(self):
        row = create_row(
            flags_dir="Unallocated",
            flags_meta="Unallocated",
        )

        findings = analyze_macb_row(row)

        self.assertFalse(
            any(
                f.category in {
                    "malicious_file",
                    "unallocated_suspicious",
                    "confirmed_timestomping",
                }
                for f in findings
            )
        )

    def test_threshold_can_be_configured(self):
        base = datetime(
            2015, 3, 25, 11, 8, 36,
            tzinfo=timezone.utc,
        )

        later = datetime(
            2015, 3, 25, 11, 9, 36,
            tzinfo=timezone.utc,
        )

        row = create_row(
            modified=base,
            change=later,
            access=base,
            created=base,
        )

        default_findings = analyze_macb_row(row)

        default_divergence = next(
            f for f in default_findings
            if f.category == "timestamp_divergence"
        )

        self.assertEqual(default_divergence.severity, "info")

        custom_findings = analyze_macb_row(
            row,
            divergence_threshold_seconds=30,
        )

        custom_divergence = next(
            f for f in custom_findings
            if f.category == "timestamp_divergence"
        )

        self.assertEqual(custom_divergence.severity, "review")

    def test_negative_threshold_is_rejected(self):
        row = create_row()

        with self.assertRaises(ValueError):
            analyze_macb_row(
                row,
                divergence_threshold_seconds=-1,
            )

    def test_boolean_threshold_is_rejected(self):
        row = create_row()

        with self.assertRaises(ValueError):
            analyze_macb_row(
                row,
                divergence_threshold_seconds=True,
            )

    def test_multiple_records_are_analyzed(self):
        rows = [
            create_row(row_number=2),
            create_row(row_number=3, location=None),
        ]

        findings = analyze_macb_records(rows)

        self.assertTrue(
            any(f.source_row_number == 2 for f in findings)
        )

        self.assertTrue(
            any(f.source_row_number == 3 for f in findings)
        )

    def test_non_list_input_is_rejected(self):
        with self.assertRaises(ValueError):
            analyze_macb_records("not a list")


if __name__ == "__main__":
    unittest.main()
