import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.services.ai import vector_store


class TestEvidenceVectorCleanup(unittest.TestCase):

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()

        self.storage_patch = patch.object(
            vector_store,
            "CHROMA_ROOT",
            Path(self.temp_directory.name),
        )

        self.embedding_patch = patch.object(
            vector_store,
            "generate_embeddings",
            side_effect=self.valid_embeddings,
        )

        self.storage_patch.start()
        self.embedding_patch.start()

        vector_store.add_documents(
            ids=["doc-A1", "doc-A2", "doc-B1"],
            documents=[
                "Evidence A1 from investigation A.",
                "Evidence A2 from investigation A.",
                "Evidence B1 from investigation B.",
            ],
            metadatas=[
                self.metadata("case-A", 10, "REF-A1"),
                self.metadata("case-A", 11, "REF-A2"),
                self.metadata("case-B", 10, "REF-B1"),
            ],
        )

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
    def metadata(case_id, evidence_id, reference_id):
        return {
            "case_id": case_id,
            "evidence_id": evidence_id,
            "reference_id": reference_id,
            "source": "FTK",
            "artifact_type": "file",
        }

    def test_deletion_removes_only_target_evidence(self):
        vector_store.delete_evidence_documents("case-A", 10)

        case_a = vector_store.search_documents(
            query="evidence",
            case_id="case-A",
            top_k=20,
        )

        case_b = vector_store.search_documents(
            query="evidence",
            case_id="case-B",
            top_k=20,
        )

        self.assertEqual(len(case_a), 1)
        self.assertEqual(
            case_a[0]["metadata"]["evidence_id"],
            11,
        )
        self.assertEqual(
            case_a[0]["metadata"]["reference_id"],
            "REF-A2",
        )

        self.assertEqual(len(case_b), 1)
        self.assertEqual(
            case_b[0]["metadata"]["evidence_id"],
            10,
        )
        self.assertEqual(
            case_b[0]["metadata"]["reference_id"],
            "REF-B1",
        )

    def test_deleting_nonexistent_evidence_is_safe(self):
        vector_store.delete_evidence_documents("case-A", 999)

        results = vector_store.search_documents(
            query="evidence",
            case_id="case-A",
            top_k=20,
        )

        self.assertEqual(len(results), 2)

    def test_invalid_evidence_ids_are_rejected(self):
        for evidence_id in (0, -1, True, 1.5, "10", None):
            with self.subTest(evidence_id=evidence_id):
                with self.assertRaises(ValueError):
                    vector_store.delete_evidence_documents(
                        "case-A",
                        evidence_id,
                    )

    def test_invalid_case_id_is_rejected(self):
        with self.assertRaises(ValueError):
            vector_store.delete_evidence_documents("   ", 10)


if __name__ == "__main__":
    unittest.main()