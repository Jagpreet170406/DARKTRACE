
import chromadb

from app.core.config import CHROMA_ROOT
from app.services.ai.embeddings import generate_embeddings


COLLECTION_NAME = "darktrace_knowledge"
MAX_DISTANCE = 0.45


def get_collection():
    """Get or create the persistent DARKTRACE knowledge collection."""

    client = chromadb.PersistentClient(
        path=str(CHROMA_ROOT)
    )

    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"}
    )


def add_documents(
    ids: list[str],
    documents: list[str],
    metadatas: list[dict]
):
    """Generate embeddings and store knowledge documents."""

    if not ids or len(ids) != len(documents):
        raise ValueError("IDs and documents must have matching lengths.")

    if len(metadatas) != len(documents):
        raise ValueError("Metadata count must match document count.")

    embeddings = generate_embeddings(documents)
    collection = get_collection()

    collection.upsert(
        ids=ids,
        documents=documents,
        metadatas=metadatas,
        embeddings=embeddings
    )

    return {
        "stored": len(ids),
        "collection": COLLECTION_NAME
    }


def search_documents(query: str, top_k: int = 5):
    """Retrieve relevant knowledge using vector similarity."""

    if not query.strip():
        raise ValueError("Search query cannot be empty.")

    if not 1 <= top_k <= 20:
        raise ValueError("top_k must be between 1 and 20.")

    query_embedding = generate_embeddings([query])[0]
    collection = get_collection()

    if collection.count() == 0:
        return []

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(top_k, collection.count()),
        include=["documents", "metadatas", "distances"]
    )

    retrieved = []

    for i, document in enumerate(results["documents"][0]):
        distance = results["distances"][0][i]

        # Reject documents that are insufficiently relevant.
        if distance > MAX_DISTANCE:
            continue

        retrieved.append({
            "document": document,
            "metadata": results["metadatas"][0][i],
            "distance": distance
        })

    return retrieved
