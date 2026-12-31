
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.services.ai import rag_service, vector_store


class TestVectorStoreCaseIsolation(unittest.TestCase):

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

        self.add_documents(
            ids=["doc-A", "doc-B"],
            documents=[
                "Evidence from investigation A.",
                "Evidence from investigation B."
            ],
            metadatas=[
                {
                    "case_id": "case-A",
                    "reference_id": "REF-A",
                    "source": "FTK",
                    "artifact_type": "file",
                    "evidence_id": 1
                },
                {
                    "case_id": "case-B",
                    "reference_id": "REF-B",
                    "source": "Autopsy",
                    "artifact_type": "registry",
                    "evidence_id": 1
                }
            ]
        )

    def tearDown(self):
        vector_store.close_client()
        self.embedding_patch.stop()
        self.storage_patch.stop()
        self.temp_directory.cleanup()

    @staticmethod
    def valid_embeddings(texts):
        return [
            [1.0] + [0.0] * (vector_store.EMBEDDING_DIMENSIONS - 1)
            for _ in texts
        ]

    @staticmethod
    def valid_metadata(case_id="case-A"):
        return {
            "case_id": case_id,
            "reference_id": "REF-TEST",
            "source": "FTK",
            "artifact_type": "file",
            "evidence_id": 1
        }

    @staticmethod
    def add_documents(ids, documents, metadatas):
        return vector_store.add_documents(
            ids=ids,
            documents=documents,
            metadatas=metadatas
        )

    def test_case_a_only_retrieves_case_a_documents(self):
        results = vector_store.search_documents(
            query="investigation evidence",
            case_id="case-A"
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0]["metadata"]["case_id"],
            "case-A"
        )
        self.assertEqual(
            results[0]["metadata"]["reference_id"],
            "REF-A"
        )

    def test_case_b_only_retrieves_case_b_documents(self):
        results = vector_store.search_documents(
            query="investigation evidence",
            case_id="case-B"
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0]["metadata"]["case_id"],
            "case-B"
        )

    def test_unknown_case_returns_no_documents(self):
        results = vector_store.search_documents(
            query="investigation evidence",
            case_id="case-UNKNOWN"
        )

        self.assertEqual(results, [])

    def test_missing_case_metadata_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "case_id"):
            self.add_documents(
                ids=["doc-invalid"],
                documents=["Document without a case."],
                metadatas=[
                    {
                        "reference_id": "REF-INVALID",
                        "source": "FTK",
                        "artifact_type": "file"
                    }
                ]
            )

    def test_blank_case_id_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "case_id"):
            self.add_documents(
                ids=["doc-blank"],
                documents=["Document with blank case ID."],
                metadatas=[
                    self.valid_metadata("   ")
                ]
            )

    def test_overlong_case_id_is_rejected_during_ingestion(self):
        metadata = self.valid_metadata(
            "A" * (vector_store.MAX_CASE_ID_LENGTH + 1)
        )

        with self.assertRaisesRegex(ValueError, "case_id"):
            self.add_documents(
                ids=["doc-long-case"],
                documents=["Evidence with an oversized case ID."],
                metadatas=[metadata]
            )

    def test_overlong_case_id_is_rejected_during_search(self):
        with self.assertRaisesRegex(ValueError, "case_id"):
            vector_store.search_documents(
                query="investigation evidence",
                case_id="A" * (vector_store.MAX_CASE_ID_LENGTH + 1)
            )

    def test_case_id_is_trimmed(self):
        metadata = self.valid_metadata("  case-C  ")

        self.add_documents(
            ids=["doc-C"],
            documents=["Evidence from case C."],
            metadatas=[metadata]
        )

        results = vector_store.search_documents(
            query="case C evidence",
            case_id="case-C"
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0]["metadata"]["case_id"],
            "case-C"
        )

    def test_blank_search_case_id_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "case_id"):
            vector_store.search_documents(
                query="investigation evidence",
                case_id="   "
            )

    def test_missing_search_case_id_is_rejected(self):
        with self.assertRaises(TypeError):
            vector_store.search_documents(
                query="investigation evidence"
            )

    def test_blank_search_query_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "query"):
            vector_store.search_documents(
                query="   ",
                case_id="case-A"
            )

    def test_non_string_search_query_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "query"):
            vector_store.search_documents(
                query=123,
                case_id="case-A"
            )

    def test_overlong_search_query_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "length"):
            vector_store.search_documents(
                query="A" * (vector_store.MAX_QUERY_LENGTH + 1),
                case_id="case-A"
            )

    def test_missing_document_id_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Document IDs"):
            self.add_documents(
                ids=[""],
                documents=["Evidence."],
                metadatas=[self.valid_metadata()]
            )

    def test_whitespace_document_id_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Document IDs"):
            self.add_documents(
                ids=["   "],
                documents=["Evidence."],
                metadatas=[self.valid_metadata()]
            )

    def test_non_string_document_id_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Document IDs"):
            self.add_documents(
                ids=[123],
                documents=["Evidence."],
                metadatas=[self.valid_metadata()]
            )

    def test_overlong_document_id_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Document ID"):
            self.add_documents(
                ids=["A" * (vector_store.MAX_DOCUMENT_ID_LENGTH + 1)],
                documents=["Evidence."],
                metadatas=[self.valid_metadata()]
            )

    def test_duplicate_document_ids_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "unique"):
            self.add_documents(
                ids=["duplicate", "duplicate"],
                documents=["Evidence one.", "Evidence two."],
                metadatas=[
                    self.valid_metadata(),
                    self.valid_metadata()
                ]
            )

    def test_missing_reference_id_is_rejected(self):
        metadata = self.valid_metadata()
        metadata.pop("reference_id")

        with self.assertRaisesRegex(ValueError, "reference_id"):
            self.add_documents(
                ids=["doc-no-ref"],
                documents=["Evidence."],
                metadatas=[metadata]
            )

    def test_missing_source_is_rejected(self):
        metadata = self.valid_metadata()
        metadata.pop("source")

        with self.assertRaisesRegex(ValueError, "source"):
            self.add_documents(
                ids=["doc-no-source"],
                documents=["Evidence."],
                metadatas=[metadata]
            )

    def test_missing_artifact_type_is_rejected(self):
        metadata = self.valid_metadata()
        metadata.pop("artifact_type")

        with self.assertRaisesRegex(ValueError, "artifact_type"):
            self.add_documents(
                ids=["doc-no-type"],
                documents=["Evidence."],
                metadatas=[metadata]
            )

    def test_missing_evidence_id_is_rejected(self):
        metadata = self.valid_metadata()
        metadata.pop("evidence_id")

        with self.assertRaisesRegex(ValueError, "evidence_id"):
            self.add_documents(
                ids=["doc-no-evidence-id"],
                documents=["Evidence without an evidence assignment."],
                metadatas=[metadata]
            )

    def test_invalid_evidence_id_types_are_rejected(self):
        invalid_values = (True, False, "1", 1.0, None)

        for index, evidence_id in enumerate(invalid_values):
            with self.subTest(evidence_id=evidence_id):
                metadata = self.valid_metadata()
                metadata["evidence_id"] = evidence_id

                with self.assertRaisesRegex(ValueError, "evidence_id"):
                    self.add_documents(
                        ids=[f"doc-invalid-evidence-id-{index}"],
                        documents=["Evidence with invalid assignment metadata."],
                        metadatas=[metadata]
                    )

    def test_non_positive_evidence_ids_are_rejected(self):
        for evidence_id in (0, -1):
            with self.subTest(evidence_id=evidence_id):
                metadata = self.valid_metadata()
                metadata["evidence_id"] = evidence_id

                with self.assertRaisesRegex(ValueError, "evidence_id"):
                    self.add_documents(
                        ids=[f"doc-evidence-id-{evidence_id}"],
                        documents=["Evidence with a non-positive assignment ID."],
                        metadatas=[metadata]
                    )

    def test_empty_metadata_value_is_rejected(self):
        metadata = self.valid_metadata()
        metadata["source"] = "   "

        with self.assertRaisesRegex(ValueError, "source"):
            self.add_documents(
                ids=["doc-empty-source"],
                documents=["Evidence."],
                metadatas=[metadata]
            )

    def test_nested_metadata_value_is_rejected(self):
        metadata = self.valid_metadata()
        metadata["extra"] = {"nested": "value"}

        with self.assertRaisesRegex(ValueError, "Metadata values"):
            self.add_documents(
                ids=["doc-nested"],
                documents=["Evidence."],
                metadatas=[metadata]
            )

    def test_none_metadata_value_is_rejected(self):
        metadata = self.valid_metadata()
        metadata["extra"] = None

        with self.assertRaisesRegex(ValueError, "None"):
            self.add_documents(
                ids=["doc-none"],
                documents=["Evidence."],
                metadatas=[metadata]
            )

    def test_non_finite_metadata_value_is_rejected(self):
        metadata = self.valid_metadata()
        metadata["score"] = math.inf

        with self.assertRaisesRegex(ValueError, "finite"):
            self.add_documents(
                ids=["doc-infinite"],
                documents=["Evidence."],
                metadatas=[metadata]
            )

    def test_non_string_metadata_key_is_rejected(self):
        metadata = self.valid_metadata()
        metadata[123] = "invalid"

        with self.assertRaisesRegex(ValueError, "keys"):
            self.add_documents(
                ids=["doc-invalid-key"],
                documents=["Evidence."],
                metadatas=[metadata]
            )

    def test_empty_document_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "non-empty"):
            self.add_documents(
                ids=["doc-empty"],
                documents=["   "],
                metadatas=[self.valid_metadata()]
            )

    def test_non_list_inputs_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "lists"):
            vector_store.add_documents(
                ids="doc-A",
                documents=["Evidence."],
                metadatas=[self.valid_metadata()]
            )

    def test_embedding_count_mismatch_is_rejected(self):
        with patch.object(
            vector_store,
            "generate_embeddings",
            return_value=[]
        ):
            with self.assertRaisesRegex(RuntimeError, "count"):
                self.add_documents(
                    ids=["doc-count"],
                    documents=["Evidence."],
                    metadatas=[self.valid_metadata()]
                )

    def test_embedding_dimension_mismatch_is_rejected(self):
        with patch.object(
            vector_store,
            "generate_embeddings",
            return_value=[[1.0, 0.0, 0.0]]
        ):
            with self.assertRaisesRegex(RuntimeError, "dimensions"):
                self.add_documents(
                    ids=["doc-dim"],
                    documents=["Evidence."],
                    metadatas=[self.valid_metadata()]
                )

    def test_boolean_embedding_value_is_rejected(self):
        invalid_vector = [1.0] * vector_store.EMBEDDING_DIMENSIONS
        invalid_vector[0] = True

        with patch.object(
            vector_store,
            "generate_embeddings",
            return_value=[invalid_vector]
        ):
            with self.assertRaisesRegex(RuntimeError, "numeric"):
                self.add_documents(
                    ids=["doc-bool"],
                    documents=["Evidence."],
                    metadatas=[self.valid_metadata()]
                )

    def test_non_finite_embedding_value_is_rejected(self):
        invalid_vector = [1.0] * vector_store.EMBEDDING_DIMENSIONS
        invalid_vector[0] = math.nan

        with patch.object(
            vector_store,
            "generate_embeddings",
            return_value=[invalid_vector]
        ):
            with self.assertRaisesRegex(RuntimeError, "numeric"):
                self.add_documents(
                    ids=["doc-nan"],
                    documents=["Evidence."],
                    metadatas=[self.valid_metadata()]
                )

    def test_non_numeric_embedding_value_is_rejected(self):
        invalid_vector = [1.0] * vector_store.EMBEDDING_DIMENSIONS
        invalid_vector[0] = "invalid"

        with patch.object(
            vector_store,
            "generate_embeddings",
            return_value=[invalid_vector]
        ):
            with self.assertRaisesRegex(RuntimeError, "numeric"):
                self.add_documents(
                    ids=["doc-text"],
                    documents=["Evidence."],
                    metadatas=[self.valid_metadata()]
                )

    def test_boolean_top_k_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "top_k"):
            vector_store.search_documents(
                query="investigation evidence",
                case_id="case-A",
                top_k=True
            )

    def test_float_top_k_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "top_k"):
            vector_store.search_documents(
                query="investigation evidence",
                case_id="case-A",
                top_k=2.5
            )

    def test_out_of_range_top_k_is_rejected(self):
        for invalid_value in (0, 21, -1):
            with self.subTest(top_k=invalid_value):
                with self.assertRaisesRegex(ValueError, "top_k"):
                    vector_store.search_documents(
                        query="investigation evidence",
                        case_id="case-A",
                        top_k=invalid_value
                    )

    def test_malformed_query_result_fails_closed(self):
        class FakeCollection:
            def count(self):
                return 1

            def query(self, **kwargs):
                return {
                    "documents": [["Evidence."]],
                    "metadatas": [[None]],
                    "distances": [[0.1]]
                }

        with patch.object(
            vector_store,
            "get_collection",
            return_value=FakeCollection()
        ):
            results = vector_store.search_documents(
                query="investigation evidence",
                case_id="case-A"
            )

        self.assertEqual(results, [])

    def test_mismatched_query_result_lengths_fail_closed(self):
        class FakeCollection:
            def count(self):
                return 1

            def query(self, **kwargs):
                return {
                    "documents": [["Evidence."]],
                    "metadatas": [[]],
                    "distances": [[0.1]]
                }

        with patch.object(
            vector_store,
            "get_collection",
            return_value=FakeCollection()
        ):
            results = vector_store.search_documents(
                query="investigation evidence",
                case_id="case-A"
            )

        self.assertEqual(results, [])

    def test_non_finite_distance_is_rejected(self):
        class FakeCollection:
            def count(self):
                return 1

            def query(self, **kwargs):
                return {
                    "documents": [["Evidence."]],
                    "metadatas": [[
                        {
                            "case_id": "case-A",
                            "reference_id": "REF-A",
                            "source": "FTK",
                            "artifact_type": "file"
                        }
                    ]],
                    "distances": [[math.nan]]
                }

        with patch.object(
            vector_store,
            "get_collection",
            return_value=FakeCollection()
        ):
            results = vector_store.search_documents(
                query="investigation evidence",
                case_id="case-A"
            )

        self.assertEqual(results, [])


class TestRAGCaseIsolation(unittest.TestCase):

    @staticmethod
    def valid_result(
        reference_id="REF-A",
        document="A Windows Run key was documented.",
        case_id="case-A",
        distance=0.1
    ):
        return {
            "document": document,
            "metadata": {
                "case_id": case_id,
                "evidence_id": 1,
                "reference_id": reference_id,
                "source": "FTK",
                "artifact_type": "registry"
            },
            "distance": distance
        }

    @staticmethod
    def valid_response(
        answer="A Windows Run key was documented.",
        citations=None
    ):
        if citations is None:
            citations = ["REF-A"]

        return json.dumps({
            "answer": answer,
            "citations": citations
        })

    def run_rag_with_result(
        self,
        result,
        response=None,
        question="Explain the finding.",
        case_id="case-A",
        top_k=5
    ):
        if response is None:
            response = self.valid_response()

        with (
            patch.object(
                rag_service,
                "search_documents",
                return_value=result
            ),
            patch.object(
                rag_service,
                "generate_response",
                return_value=response
            ) as mock_llm
        ):
            output = rag_service.ask_question(
                indexed_evidence_ids={1},
                question=question,
                case_id=case_id,
                top_k=top_k
            )

        return output, mock_llm

    def test_cross_case_result_is_rejected_before_llm_call(self):
        cross_case_result = [
            self.valid_result(case_id="case-B")
        ]

        result, mock_llm = self.run_rag_with_result(
            cross_case_result
        )

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "case_isolation_failed"
        )
        mock_llm.assert_not_called()

    def test_missing_case_id_is_rejected(self):
        with self.assertRaises(TypeError):
            rag_service.ask_question(
                indexed_evidence_ids={1},
                question="What happened?"
            )

    def test_blank_case_id_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "case_id"):
            rag_service.ask_question(
                indexed_evidence_ids={1},
                question="What happened?",
                case_id="   "
            )

    def test_overlong_case_id_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "case_id"):
            rag_service.ask_question(
                indexed_evidence_ids={1},
                question="What happened?",
                case_id="A" * (
                    rag_service.MAX_CASE_ID_LENGTH + 1
                )
            )

    def test_blank_question_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Question"):
            rag_service.ask_question(
                indexed_evidence_ids={1},
                question="   ",
                case_id="case-A"
            )

    def test_non_string_question_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Question"):
            rag_service.ask_question(
                indexed_evidence_ids={1},
                question=123,
                case_id="case-A"
            )

    def test_overlong_question_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "permitted size"):
            rag_service.ask_question(
                indexed_evidence_ids={1},
                question="A" * (
                    rag_service.MAX_QUESTION_LENGTH + 1
                ),
                case_id="case-A"
            )

    def test_boolean_top_k_is_rejected_before_retrieval(self):
        with patch.object(
            rag_service,
            "search_documents"
        ) as mock_search:
            with self.assertRaisesRegex(ValueError, "top_k"):
                rag_service.ask_question(
                indexed_evidence_ids={1},
                    question="Explain the finding.",
                    case_id="case-A",
                    top_k=True
                )

        mock_search.assert_not_called()

    def test_float_top_k_is_rejected_before_retrieval(self):
        with patch.object(
            rag_service,
            "search_documents"
        ) as mock_search:
            with self.assertRaisesRegex(ValueError, "top_k"):
                rag_service.ask_question(
                indexed_evidence_ids={1},
                    question="Explain the finding.",
                    case_id="case-A",
                    top_k=2.5
                )

        mock_search.assert_not_called()

    def test_out_of_range_top_k_is_rejected_before_retrieval(self):
        for invalid_value in (0, -1, 21):
            with self.subTest(top_k=invalid_value):
                with patch.object(
                    rag_service,
                    "search_documents"
                ) as mock_search:
                    with self.assertRaisesRegex(ValueError, "top_k"):
                        rag_service.ask_question(
                indexed_evidence_ids={1},
                            question="Explain the finding.",
                            case_id="case-A",
                            top_k=invalid_value
                        )

                mock_search.assert_not_called()

    def test_non_list_retrieval_result_is_rejected(self):
        result, mock_llm = self.run_rag_with_result(
            {"document": "Malformed result"}
        )

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "invalid_retrieval_results"
        )
        mock_llm.assert_not_called()

    def test_non_dictionary_retrieval_item_is_rejected(self):
        result, mock_llm = self.run_rag_with_result(
            ["malformed item"]
        )

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "invalid_retrieval_results"
        )
        mock_llm.assert_not_called()

    def test_missing_metadata_is_rejected(self):
        malformed = self.valid_result()
        malformed.pop("metadata")

        result, mock_llm = self.run_rag_with_result([malformed])

        self.assertEqual(
            result["status"],
            "invalid_source_metadata"
        )
        mock_llm.assert_not_called()

    def test_missing_evidence_id_is_rejected(self):
        malformed = self.valid_result()
        malformed["metadata"].pop("evidence_id")

        result, mock_llm = self.run_rag_with_result([malformed])

        self.assertEqual(
            result["status"],
            "evidence_assignment_validation_failed"
        )
        mock_llm.assert_not_called()

    def test_invalid_evidence_id_types_are_rejected(self):
        for evidence_id in (True, False, "1", 1.0, None):
            with self.subTest(evidence_id=evidence_id):
                malformed = self.valid_result()
                malformed["metadata"]["evidence_id"] = evidence_id

                result, mock_llm = self.run_rag_with_result([malformed])

                self.assertEqual(
                    result["status"],
                    "evidence_assignment_validation_failed"
                )
                mock_llm.assert_not_called()

    def test_non_positive_evidence_ids_are_rejected(self):
        for evidence_id in (0, -1):
            with self.subTest(evidence_id=evidence_id):
                malformed = self.valid_result()
                malformed["metadata"]["evidence_id"] = evidence_id

                result, mock_llm = self.run_rag_with_result([malformed])

                self.assertEqual(
                    result["status"],
                    "evidence_assignment_validation_failed"
                )
                mock_llm.assert_not_called()

    def test_unassigned_evidence_id_is_rejected(self):
        malformed = self.valid_result()
        malformed["metadata"]["evidence_id"] = 999

        result, mock_llm = self.run_rag_with_result([malformed])

        self.assertEqual(
            result["status"],
            "evidence_assignment_validation_failed"
        )
        mock_llm.assert_not_called()

    def test_missing_reference_id_is_rejected(self):
        malformed = self.valid_result()
        malformed["metadata"].pop("reference_id")

        result, mock_llm = self.run_rag_with_result([malformed])

        self.assertEqual(
            result["status"],
            "invalid_source_metadata"
        )
        mock_llm.assert_not_called()

    def test_blank_source_is_rejected(self):
        malformed = self.valid_result()
        malformed["metadata"]["source"] = "   "

        result, mock_llm = self.run_rag_with_result([malformed])

        self.assertEqual(
            result["status"],
            "invalid_source_metadata"
        )
        mock_llm.assert_not_called()

    def test_overlong_metadata_string_is_rejected(self):
        malformed = self.valid_result()
        malformed["metadata"]["source"] = (
            "A" * (rag_service.MAX_METADATA_STRING_LENGTH + 1)
        )

        result, mock_llm = self.run_rag_with_result([malformed])

        self.assertEqual(
            result["status"],
            "invalid_source_metadata"
        )
        mock_llm.assert_not_called()

    def test_empty_document_is_rejected(self):
        malformed = self.valid_result(document="   ")

        result, mock_llm = self.run_rag_with_result([malformed])

        self.assertEqual(
            result["status"],
            "invalid_source_document"
        )
        mock_llm.assert_not_called()

    def test_overlong_document_is_rejected(self):
        malformed = self.valid_result(
            document="A" * (rag_service.MAX_TEXT_LENGTH + 1)
        )

        result, mock_llm = self.run_rag_with_result([malformed])

        self.assertEqual(
            result["status"],
            "invalid_source_document"
        )
        mock_llm.assert_not_called()

    def test_boolean_distance_is_rejected(self):
        malformed = self.valid_result(distance=True)

        result, mock_llm = self.run_rag_with_result([malformed])

        self.assertEqual(
            result["status"],
            "invalid_source_metadata"
        )
        mock_llm.assert_not_called()

    def test_non_finite_distance_is_rejected(self):
        malformed = self.valid_result(distance=math.nan)

        result, mock_llm = self.run_rag_with_result([malformed])

        self.assertEqual(
            result["status"],
            "invalid_source_metadata"
        )
        mock_llm.assert_not_called()

    def test_out_of_range_distance_is_rejected(self):
        malformed = self.valid_result(
            distance=rag_service.MAX_DISTANCE + 0.01
        )

        result, mock_llm = self.run_rag_with_result([malformed])

        self.assertEqual(
            result["status"],
            "invalid_source_metadata"
        )
        mock_llm.assert_not_called()

    def test_duplicate_reference_ids_are_rejected(self):
        duplicate_results = [
            self.valid_result(reference_id="REF-DUP"),
            self.valid_result(reference_id="REF-DUP")
        ]

        result, mock_llm = self.run_rag_with_result(
            duplicate_results
        )

        self.assertEqual(
            result["status"],
            "duplicate_reference_id"
        )
        mock_llm.assert_not_called()

    def test_too_many_retrieval_results_are_rejected(self):
        results = [
            self.valid_result(reference_id=f"REF-{index}")
            for index in range(6)
        ]

        result, mock_llm = self.run_rag_with_result(
            results,
            top_k=5
        )

        self.assertEqual(
            result["status"],
            "invalid_retrieval_results"
        )
        mock_llm.assert_not_called()

    def test_oversized_prompt_is_rejected_before_llm_call(self):
        results = [
            self.valid_result(
                reference_id=f"REF-{index}",
                document="A" * 8000
            )
            for index in range(4)
        ]

        result, mock_llm = self.run_rag_with_result(results)

        self.assertEqual(
            result["status"],
            "prompt_too_large"
        )
        mock_llm.assert_not_called()

    def test_fabricated_citation_is_rejected(self):
        result, _ = self.run_rag_with_result(
            [self.valid_result()],
            response=self.valid_response(
                citations=["FAKE-REFERENCE"]
            )
        )

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "citation_validation_failed"
        )

    def test_duplicate_citations_are_rejected(self):
        result, _ = self.run_rag_with_result(
            [self.valid_result()],
            response=self.valid_response(
                citations=["REF-A", "REF-A"]
            )
        )

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "citation_validation_failed"
        )

    def test_empty_citations_are_not_grounded(self):
        result, _ = self.run_rag_with_result(
            [self.valid_result()],
            response=self.valid_response(citations=[])
        )

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "insufficient_context"
        )

    def test_whitespace_modified_citation_is_rejected(self):
        result, _ = self.run_rag_with_result(
            [self.valid_result()],
            response=self.valid_response(
                citations=[" REF-A "]
            )
        )

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "invalid_response_format"
        )

    def test_malformed_json_response_is_rejected(self):
        result, _ = self.run_rag_with_result(
            [self.valid_result()],
            response="This is not JSON."
        )

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "invalid_response_format"
        )

    def test_non_string_llm_response_is_rejected(self):
        result, _ = self.run_rag_with_result(
            [self.valid_result()],
            response={"answer": "Not a string response"}
        )

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "invalid_response_format"
        )

    def test_oversized_llm_response_is_rejected(self):
        result, _ = self.run_rag_with_result(
            [self.valid_result()],
            response="A" * (
                rag_service.MAX_RESPONSE_LENGTH + 1
            )
        )

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "invalid_response_format"
        )

    def test_empty_answer_is_rejected(self):
        result, _ = self.run_rag_with_result(
            [self.valid_result()],
            response=self.valid_response(answer="   ")
        )

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "invalid_response_format"
        )

    def test_overlong_answer_is_rejected(self):
        result, _ = self.run_rag_with_result(
            [self.valid_result()],
            response=self.valid_response(
                answer="A" * (
                    rag_service.MAX_ANSWER_LENGTH + 1
                )
            )
        )

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "invalid_response_format"
        )

    def test_missing_response_key_is_rejected(self):
        response = json.dumps({
            "answer": "A finding was documented."
        })

        result, _ = self.run_rag_with_result(
            [self.valid_result()],
            response=response
        )

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "invalid_response_format"
        )

    def test_unexpected_response_key_is_rejected(self):
        response = json.dumps({
            "answer": "A finding was documented.",
            "citations": ["REF-A"],
            "extra": "unexpected"
        })

        result, _ = self.run_rag_with_result(
            [self.valid_result()],
            response=response
        )

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "invalid_response_format"
        )

    def test_non_string_citation_is_rejected(self):
        result, _ = self.run_rag_with_result(
            [self.valid_result()],
            response=self.valid_response(citations=[123])
        )

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "invalid_response_format"
        )

    def test_too_many_citations_are_rejected(self):
        result, _ = self.run_rag_with_result(
            [self.valid_result()],
            response=self.valid_response(
                citations=["REF-A"] * 6
            )
        )

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "invalid_response_format"
        )

    def test_ollama_error_fails_closed(self):
        with (
            patch.object(
                rag_service,
                "search_documents",
                return_value=[self.valid_result()]
            ),
            patch.object(
                rag_service,
                "generate_response",
                side_effect=rag_service.OllamaError(
                    "Local AI failure"
                )
            )
        ):
            result = rag_service.ask_question(
                indexed_evidence_ids={1},
                question="Explain the finding.",
                case_id="case-A"
            )

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "generation_error"
        )

    def test_valid_citation_produces_grounded_response(self):
        result, mock_llm = self.run_rag_with_result(
            [self.valid_result()]
        )

        self.assertTrue(result["grounded"])
        self.assertEqual(result["status"], "grounded")
        self.assertIn("REF-A", result["answer"])
        self.assertEqual(len(result["sources"]), 1)
        self.assertEqual(
            result["sources"][0]["reference_id"],
            "REF-A"
        )
        mock_llm.assert_called_once()

    def test_no_retrieved_results_returns_insufficient_context(self):
        result, mock_llm = self.run_rag_with_result([])

        self.assertFalse(result["grounded"])
        self.assertEqual(
            result["status"],
            "insufficient_context"
        )
        self.assertEqual(result["sources"], [])
        mock_llm.assert_not_called()

    def test_multiple_query_result_batches_fail_closed(self):
        class FakeCollection:
            def count(self):
                return 1

            def query(self, **kwargs):
                return {
                    "documents": [
                        ["Evidence."],
                        ["Unexpected evidence."]
                    ],
                    "metadatas": [
                        [{
                            "case_id": "case-A",
                            "reference_id": "REF-A",
                            "source": "FTK",
                            "artifact_type": "file"
                        }],
                        [{
                            "case_id": "case-A",
                            "reference_id": "REF-B",
                            "source": "FTK",
                            "artifact_type": "file"
                        }]
                    ],
                    "distances": [
                        [0.1],
                        [0.2]
                    ]
                }

        with patch.object(
            vector_store,
            "generate_embeddings",
            return_value=[[0.1] * vector_store.EMBEDDING_DIMENSIONS]
        ), patch.object(
            vector_store,
            "get_collection",
            return_value=FakeCollection()
        ):
            results = vector_store.search_documents(
                query="investigation evidence",
                case_id="case-A"
            )

        self.assertEqual(results, [])


if __name__ == "__main__":
    unittest.main()
