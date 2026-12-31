import hashlib
import math
from pathlib import Path

import chromadb

from app.core.config import CHROMA_ROOT
from app.services.ai.embeddings import (
    EMBEDDING_DIMENSIONS,
    MAX_BATCH_SIZE,
    generate_embeddings,
)


COLLECTION_NAME = "darktrace_knowledge"
MAX_DISTANCE = 0.45

MAX_CASE_ID_LENGTH = 128
MAX_DOCUMENT_ID_LENGTH = 256
MAX_QUERY_LENGTH = 2000
MAX_METADATA_STRING_LENGTH = 1024

_client = None
_collection = None
_client_path = None


def close_client() -> None:
    """Close the cached Chroma client and release persistent storage handles."""
    global _client, _collection, _client_path

    client = _client

    _client = None
    _collection = None
    _client_path = None

    if client is not None:
        client.close()


def _get_storage_path() -> Path:
    """Return the resolved Chroma storage directory."""
    return Path(CHROMA_ROOT).expanduser().resolve()


def _validate_case_id(case_id: str) -> str:
    """Validate and normalise an investigation identifier."""
    if not isinstance(case_id, str):
        raise ValueError("A valid case_id is required.")

    case_id = case_id.strip()

    if not case_id:
        raise ValueError("A valid case_id is required.")

    if len(case_id) > MAX_CASE_ID_LENGTH:
        raise ValueError("case_id exceeds the permitted length.")

    return case_id


def _validate_document_id(document_id: str) -> str:
    """Validate and normalise a document identifier."""
    if not isinstance(document_id, str):
        raise ValueError("Document IDs must be strings.")

    document_id = document_id.strip()

    if not document_id:
        raise ValueError("Document IDs cannot be empty.")

    if len(document_id) > MAX_DOCUMENT_ID_LENGTH:
        raise ValueError("Document ID exceeds the permitted length.")

    return document_id


def _generate_storage_id(case_id: str, document_id: str) -> str:
    """Generate a deterministic ChromaDB ID scoped to an investigation."""
    scoped_identifier = f"{case_id}\0{document_id}"

    return hashlib.sha256(
        scoped_identifier.encode("utf-8")
    ).hexdigest()


def _validate_metadata(metadata: dict) -> dict:
    """Validate metadata before it is stored in ChromaDB."""
    if not isinstance(metadata, dict):
        raise ValueError("Every document must have valid metadata.")

    required_fields = (
        "case_id",
        "reference_id",
        "source",
        "artifact_type",
    )

    for field in required_fields:
        value = metadata.get(field)

        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"Metadata field '{field}' is required and must be non-empty."
            )

        if len(value.strip()) > MAX_METADATA_STRING_LENGTH:
            raise ValueError(
                f"Metadata field '{field}' exceeds the permitted length."
            )

    evidence_id = metadata.get("evidence_id")
    if type(evidence_id) is not int or evidence_id <= 0:
        raise ValueError(
            "Metadata field 'evidence_id' is required and must be a positive integer."
        )

    validated_metadata = dict(metadata)
    validated_metadata["case_id"] = _validate_case_id(
        metadata["case_id"]
    )

    for key, value in validated_metadata.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError("Metadata keys must be non-empty strings.")

        if value is None:
            raise ValueError("Metadata values cannot be None.")

        if isinstance(value, str):
            if len(value) > MAX_METADATA_STRING_LENGTH:
                raise ValueError(
                    "Metadata string exceeds the permitted length."
                )
        elif isinstance(value, bool):
            continue
        elif isinstance(value, int):
            continue
        elif isinstance(value, float):
            if not math.isfinite(value):
                raise ValueError(
                    "Metadata numeric values must be finite."
                )
        else:
            raise ValueError(
                "Metadata values must be strings, integers, floats or booleans."
            )

    return validated_metadata


def _validate_embeddings(embeddings: list, expected_count: int) -> None:
    """Validate embedding response shape and numeric values."""
    if not isinstance(embeddings, list):
        raise RuntimeError("Invalid embedding response.")

    if len(embeddings) != expected_count:
        raise RuntimeError("Embedding count does not match document count.")

    for vector in embeddings:
        if not isinstance(vector, list):
            raise RuntimeError("Invalid embedding vector.")

        if len(vector) != EMBEDDING_DIMENSIONS:
            raise RuntimeError("Unexpected embedding dimensions.")

        for value in vector:
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise RuntimeError(
                    "Embedding contains invalid numeric values."
                )


def get_collection():
    """Get or create the persistent DARKTRACE knowledge collection."""
    global _client, _collection, _client_path

    storage_path = _get_storage_path()

    if _client is not None and _client_path != storage_path:
        close_client()

    if _client is None:
        storage_path.mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(path=str(storage_path))
        _client_path = storage_path

    if _collection is None:
        _collection = _client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

    return _collection


def add_documents(
    ids: list[str],
    documents: list[str],
    metadatas: list[dict],
):
    """Generate embeddings and store validated case-associated documents."""
    if not isinstance(ids, list) or not isinstance(documents, list):
        raise ValueError("IDs and documents must be lists.")

    if not isinstance(metadatas, list):
        raise ValueError("Metadata must be a list.")

    if not ids or len(ids) != len(documents):
        raise ValueError("IDs and documents must have matching lengths.")

    if len(metadatas) != len(documents):
        raise ValueError("Metadata count must match document count.")

    if len(documents) > MAX_BATCH_SIZE:
        raise ValueError("Document batch exceeds the permitted size.")

    validated_ids = [
        _validate_document_id(document_id)
        for document_id in ids
    ]

    if not all(
        isinstance(document, str) and document.strip()
        for document in documents
    ):
        raise ValueError("Documents must contain non-empty text.")

    validated_metadatas = [
        _validate_metadata(metadata)
        for metadata in metadatas
    ]

    # The same source ID is permitted across different cases,
    # but not more than once within the same case in one batch.
    scoped_identifiers = [
        (metadata["case_id"], document_id)
        for document_id, metadata in zip(
            validated_ids,
            validated_metadatas,
        )
    ]

    if len(scoped_identifiers) != len(set(scoped_identifiers)):
        raise ValueError(
            "Document IDs must be unique within each case in a batch."
        )

    # Preserve the original source ID in metadata.
    for document_id, metadata in zip(
        validated_ids,
        validated_metadatas,
    ):
        existing_document_id = metadata.get("document_id")

        if (
            existing_document_id is not None
            and existing_document_id != document_id
        ):
            raise ValueError(
                "Metadata document_id must match the supplied document ID."
            )

        metadata["document_id"] = document_id

    # Generate deterministic internal IDs scoped to each case.
    storage_ids = [
        _generate_storage_id(metadata["case_id"], document_id)
        for document_id, metadata in zip(
            validated_ids,
            validated_metadatas,
        )
    ]

    embeddings = generate_embeddings(documents)

    _validate_embeddings(
        embeddings,
        expected_count=len(documents),
    )

    collection = get_collection()

    collection.upsert(
        ids=storage_ids,
        documents=documents,
        metadatas=validated_metadatas,
        embeddings=embeddings,
    )

    return {
        "stored": len(storage_ids),
        "collection": COLLECTION_NAME,
    }


def delete_evidence_documents(case_id: str, evidence_id: int) -> None:
    """Delete vectors belonging to one evidence item in one investigation."""
    case_id = _validate_case_id(case_id)

    if type(evidence_id) is not int or evidence_id <= 0:
        raise ValueError("A valid evidence ID is required.")

    collection = get_collection()
    collection.delete(
        where={"$and": [
            {"case_id": case_id},
            {"evidence_id": evidence_id},
        ]}
    )

def search_documents(
    query: str,
    case_id: str,
    top_k: int = 5,
):
    """Retrieve relevant documents belonging to one investigation only."""
    if not isinstance(query, str):
        raise ValueError("Search query must be a string.")

    query = query.strip()

    if not query:
        raise ValueError("Search query cannot be empty.")

    if len(query) > MAX_QUERY_LENGTH:
        raise ValueError("Search query exceeds the permitted length.")

    case_id = _validate_case_id(case_id)

    if type(top_k) is not int or not 1 <= top_k <= 20:
        raise ValueError("top_k must be an integer between 1 and 20.")

    collection = get_collection()
    total_documents = collection.count()

    if total_documents == 0:
        return []

    query_embeddings = generate_embeddings([query])
    _validate_embeddings(query_embeddings, expected_count=1)
    query_embedding = query_embeddings[0]

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(top_k, total_documents),
        where={"case_id": case_id},
        include=["documents", "metadatas", "distances"],
    )

    if not isinstance(results, dict):
        return []

    documents = results.get("documents")
    metadatas = results.get("metadatas")
    distances = results.get("distances")

    # A single query embedding must produce exactly one outer result batch.
    if not (
        isinstance(documents, list)
        and isinstance(metadatas, list)
        and isinstance(distances, list)
        and len(documents) == 1
        and len(metadatas) == 1
        and len(distances) == 1
    ):
        return []

    documents = documents[0]
    metadatas = metadatas[0]
    distances = distances[0]

    if not (
        isinstance(documents, list)
        and isinstance(metadatas, list)
        and isinstance(distances, list)
    ):
        return []

    if not (
        len(documents) == len(metadatas) == len(distances)
    ):
        return []

    retrieved = []

    for document, metadata, distance in zip(
        documents,
        metadatas,
        distances,
    ):
        # Fail closed on malformed results.
        if not isinstance(document, str) or not document.strip():
            continue

        if not isinstance(metadata, dict):
            continue

        # Defence in depth: never return another case's document.
        if metadata.get("case_id") != case_id:
            continue

        if (
            isinstance(distance, bool)
            or not isinstance(distance, (int, float))
            or not math.isfinite(distance)
        ):
            continue

        if distance < 0 or distance > MAX_DISTANCE:
            continue

        retrieved.append({
            "document": document,
            "metadata": metadata,
            "distance": distance,
        })

    return retrieved
