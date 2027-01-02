import tempfile
import unittest
from pathlib import Path

from app.models.android import AndroidArtifact, AndroidImport
from app.models.evidence import Evidence
from app.services.android.csv_parser import (
    AndroidCSVRow,
    parse_android_csv,
)
from app.services.android.importer import create_android_import


class FakeDatabase:
    """Small database substitute for testing importer behaviour."""

    def __init__(self, evidence_exists=True):
        self.evidence_exists = evidence_exists
        self.added = []
        self.artifacts = []
        self.committed = False
        self.rolled_back = False
        self.refreshed = False

    def get(self, model, record_id):
        if model is Evidence and self.evidence_exists:
            return Evidence()
        return None

    def add(self, record):
        self.added.append(record)

    def add_all(self, records):
        self.artifacts.extend(records)

    def flush(self):
        for record in self.added:
            if isinstance(record, AndroidImport) and record.id is None:
                record.id = 1

    def commit(self):
        self.committed = True

    def refresh(self, record):
        self.refreshed = True

    def rollback(self):
        self.rolled_back = True


class TestAndroidCSVParser(unittest.TestCase):

    def test_preserves_headers_and_values(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "android.csv"
            path.write_text(
                "Message ID,Sender,Message\n"
                '1,+6512345678,"Hello, world"\n',
                encoding="utf-8",
            )

            rows = list(parse_android_csv(path))

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].raw_data["Sender"], "+6512345678")
        self.assertEqual(rows[0].raw_data["Message"], "Hello, world")

    def test_rejects_duplicate_headers(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "duplicate.csv"
            path.write_text(
                "Name,name\nAlice,Bob\n",
                encoding="utf-8",
            )

            with self.assertRaises(ValueError):
                list(parse_android_csv(path))

    def test_rejects_malformed_column_count(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "malformed.csv"
            path.write_text(
                "Name,Number\nAlice,123,unexpected\n",
                encoding="utf-8",
            )

            with self.assertRaises(ValueError):
                list(parse_android_csv(path))

    def test_rejects_empty_export(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty.csv"
            path.write_text("", encoding="utf-8")

            with self.assertRaises(ValueError):
                list(parse_android_csv(path))


class TestAndroidImporter(unittest.TestCase):

    def setUp(self):
        self.source_filename = "autopsy-export.csv"
        self.stored_filename = "test-upload.csv"
        self.source_sha256 = "a" * 64

    def test_imports_records_and_preserves_raw_data(self):
        db = FakeDatabase()

        rows = [
            AndroidCSVRow(
                row_number=2,
                raw_data={"Sender": "+6512345678", "Message": "Hello"},
            ),
            AndroidCSVRow(
                row_number=3,
                raw_data={"Sender": "+6598765432", "Message": "World"},
            ),
        ]

        result = create_android_import(
            db=db,
            evidence_id=1,
            source_filename=self.source_filename,
            stored_filename=self.stored_filename,
            source_sha256=self.source_sha256,
            rows=rows,
        )

        self.assertIsInstance(result, AndroidImport)
        self.assertEqual(result.record_count, 2)
        self.assertEqual(len(db.artifacts), 2)
        self.assertEqual(db.artifacts[0].artifact_type, "unclassified")
        self.assertIn("+6512345678", db.artifacts[0].raw_data)
        self.assertTrue(db.committed)
        self.assertTrue(db.refreshed)
        self.assertFalse(db.rolled_back)

    def test_rejects_nonexistent_evidence(self):
        db = FakeDatabase(evidence_exists=False)

        with self.assertRaises(ValueError):
            create_android_import(
                db=db,
                evidence_id=999,
                source_filename=self.source_filename,
                stored_filename=self.stored_filename,
                source_sha256=self.source_sha256,
                rows=[
                    AndroidCSVRow(2, {"Name": "Test"}),
                ],
            )

        self.assertTrue(db.rolled_back)
        self.assertFalse(db.committed)

    def test_rejects_invalid_evidence_id(self):
        db = FakeDatabase()

        for evidence_id in (0, -1, True, "1", None):
            with self.subTest(evidence_id=evidence_id):
                with self.assertRaises(ValueError):
                    create_android_import(
                        db=db,
                        evidence_id=evidence_id,
                        source_filename=self.source_filename,
                        stored_filename=self.stored_filename,
                        source_sha256=self.source_sha256,
                        rows=[AndroidCSVRow(2, {"Name": "Test"})],
                    )

    def test_rejects_duplicate_source_row_numbers(self):
        db = FakeDatabase()

        rows = [
            AndroidCSVRow(2, {"Name": "First"}),
            AndroidCSVRow(2, {"Name": "Duplicate"}),
        ]

        with self.assertRaises(ValueError):
            create_android_import(
                db=db,
                evidence_id=1,
                source_filename=self.source_filename,
                stored_filename=self.stored_filename,
                source_sha256=self.source_sha256,
                rows=rows,
            )

        self.assertTrue(db.rolled_back)
        self.assertFalse(db.committed)

    def test_rolls_back_when_parser_fails_mid_import(self):
        db = FakeDatabase()

        def broken_rows():
            yield AndroidCSVRow(2, {"Name": "First"})
            raise ValueError("Malformed record")

        with self.assertRaises(ValueError):
            create_android_import(
                db=db,
                evidence_id=1,
                source_filename=self.source_filename,
                stored_filename=self.stored_filename,
                source_sha256=self.source_sha256,
                rows=broken_rows(),
            )

        self.assertTrue(db.rolled_back)
        self.assertFalse(db.committed)

    def test_rejects_invalid_sha256(self):
        db = FakeDatabase()

        with self.assertRaises(ValueError):
            create_android_import(
                db=db,
                evidence_id=1,
                source_filename=self.source_filename,
                stored_filename=self.stored_filename,
                source_sha256="not-a-valid-hash",
                rows=[AndroidCSVRow(2, {"Name": "Test"})],
            )

        self.assertTrue(db.rolled_back)
        self.assertFalse(db.committed)

    def test_rejects_path_traversal_filename(self):
        db = FakeDatabase()

        with self.assertRaises(ValueError):
            create_android_import(
                db=db,
                evidence_id=1,
                source_filename="../outside.csv",
                stored_filename=self.stored_filename,
                source_sha256=self.source_sha256,
                rows=[AndroidCSVRow(2, {"Name": "Test"})],
            )

        self.assertTrue(db.rolled_back)
        self.assertFalse(db.committed)


    def test_classifies_verified_autopsy_message_types(self):
        message_types = [
            "Android Message",
            "SMS messages",
            "MMS messages",
        ]

        for message_type in message_types:
            with self.subTest(message_type=message_type):
                db = FakeDatabase()

                result = create_android_import(
                    db=db,
                    evidence_id=1,
                    source_filename=self.source_filename,
                    stored_filename=self.stored_filename,
                    source_sha256=self.source_sha256,
                    rows=[
                        AndroidCSVRow(
                            2,
                            {
                                "Source Name": "mmssms.db",
                                "Message Type": message_type,
                                "Text": "Test message",
                            },
                        ),
                    ],
                )

                self.assertEqual(result.record_count, 1)
                self.assertEqual(len(db.artifacts), 1)
                self.assertEqual(db.artifacts[0].artifact_type, "messages")
                self.assertIn("Test message", db.artifacts[0].raw_data)

    def test_keeps_unverified_android_formats_unclassified(self):
        unsupported_records = [
            {
                "Source Name": "contacts.db",
                "Message Type": "SMS messages",
            },
            {
                "Source Name": "mmssms.db",
                "Message Type": "Unknown",
            },
            {
                "Name": "example.txt",
                "Location": "/data/example.txt",
            },
        ]

        for raw_data in unsupported_records:
            with self.subTest(raw_data=raw_data):
                db = FakeDatabase()

                create_android_import(
                    db=db,
                    evidence_id=1,
                    source_filename=self.source_filename,
                    stored_filename=self.stored_filename,
                    source_sha256=self.source_sha256,
                    rows=[AndroidCSVRow(2, raw_data)],
                )

                self.assertEqual(
                    db.artifacts[0].artifact_type,
                    "unclassified",
                )
if __name__ == "__main__":
    unittest.main()

