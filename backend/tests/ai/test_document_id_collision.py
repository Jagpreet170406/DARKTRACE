import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.services.ai import vector_store


class TestDocumentIdCollision(unittest.TestCase):

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()

        self.storage_patch = patch.object(
            vector_store,
            "CHROMA_ROOT",
            Path(self.temp_directory.name)
        )

        self.embedding_patch = patch.object(
            vector_store,
            "generate_embeddings",
            side_effect=self.valid_embeddings
        )

        self.storage_patch.start()
        self.embedding_patch.start()

    def tearDown(self):
        vector_store.close_client()
        self.embedding_patch.stop()
        self.storage_patch.stop()
        self.temp_directory.cleanup()

    @staticmethod
    def valid_embeddings(texts):
        return [
            [1.0] + [0.0] * (
                vector_store.EMBEDDING_DIMENSIONS - 1
            )
            for _ in texts
        ]

    @staticmethod
    def metadata(case_id, reference_id):
        return {
            "case_id": case_id,
            "reference_id": reference_id,
            "source": "FTK",
            "artifact_type": "file",
            "evidence_id": 1
        }

    def test_same_document_id_in_different_cases_is_preserved(self):
        vector_store.add_documents(
            ids=["report_001"],
            documents=["Original evidence from Case A."],
            metadatas=[
                self.metadata("case-A", "REF-A")
            ]
        )

        vector_store.add_documents(
            ids=["report_001"],
            documents=["Different evidence from Case B."],
            metadatas=[
                self.metadata("case-B", "REF-B")
            ]
        )

        case_a = vector_store.search_documents(
            query="evidence",
            case_id="case-A"
        )

        case_b = vector_store.search_documents(
            query="evidence",
            case_id="case-B"
        )

        self.assertEqual(len(case_a), 1)
        self.assertEqual(len(case_b), 1)

        self.assertEqual(
            case_a[0]["document"],
            "Original evidence from Case A."
        )

        self.assertEqual(
            case_b[0]["document"],
            "Different evidence from Case B."
        )

        self.assertEqual(
            case_a[0]["metadata"]["document_id"],
            "report_001"
        )

        self.assertEqual(
            case_b[0]["metadata"]["document_id"],
            "report_001"
        )

    def test_same_document_id_in_different_cases_same_batch(self):
        result = vector_store.add_documents(
            ids=["report_001", "report_001"],
            documents=[
                "Evidence belonging to Case A.",
                "Evidence belonging to Case B."
            ],
            metadatas=[
                self.metadata("case-A", "REF-A"),
                self.metadata("case-B", "REF-B")
            ]
        )

        self.assertEqual(result["stored"], 2)

        case_a = vector_store.search_documents(
            query="evidence",
            case_id="case-A"
        )

        case_b = vector_store.search_documents(
            query="evidence",
            case_id="case-B"
        )

        self.assertEqual(len(case_a), 1)
        self.assertEqual(len(case_b), 1)

    def test_same_document_id_same_case_updates_existing_record(self):
        vector_store.add_documents(
            ids=["report_001"],
            documents=["Original evidence version."],
            metadatas=[
                self.metadata("case-A", "REF-A")
            ]
        )

        vector_store.add_documents(
            ids=["report_001"],
            documents=["Updated evidence version."],
            metadatas=[
                self.metadata("case-A", "REF-A")
            ]
        )

        results = vector_store.search_documents(
            query="evidence",
            case_id="case-A"
        )

        self.assertEqual(len(results), 1)

        self.assertEqual(
            results[0]["document"],
            "Updated evidence version."
        )

    def test_duplicate_document_ids_within_same_case_batch_rejected(self):
        with self.assertRaises(ValueError):
            vector_store.add_documents(
                ids=["report_001", "report_001"],
                documents=[
                    "First document.",
                    "Second document."
                ],
                metadatas=[
                    self.metadata("case-A", "REF-A"),
                    self.metadata("case-A", "REF-B")
                ]
            )

    def test_mismatched_metadata_document_id_rejected(self):
        metadata = self.metadata("case-A", "REF-A")
        metadata["document_id"] = "different_id"

        with self.assertRaises(ValueError):
            vector_store.add_documents(
                ids=["report_001"],
                documents=["Evidence document."],
                metadatas=[metadata]
            )


if __name__ == "__main__":
    unittest.main()
