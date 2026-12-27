
import math

import httpx

from app.services.ai.ollama_client import (
    OLLAMA_BASE_URL,
    EMBEDDING_MODEL,
    validate_local_endpoint,
)


EMBEDDING_DIMENSIONS = 1024
MAX_BATCH_SIZE = 32
MAX_TEXT_LENGTH = 8000


def generate_embeddings(texts: list[str]) -> list[list[float]]:
    """Generate and validate local embeddings using Ollama."""

    if not isinstance(texts, list):
        raise ValueError("Embedding input must be a list.")

    if not texts:
        return []

    if len(texts) > MAX_BATCH_SIZE:
        raise ValueError("Embedding batch exceeds the permitted size.")

    for item in texts:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("Embedding input cannot be empty.")

        if len(item) > MAX_TEXT_LENGTH:
            raise ValueError("Embedding text exceeds the permitted size.")

    validate_local_endpoint()

    try:
        response = httpx.post(
            f"{OLLAMA_BASE_URL}/api/embed",
            json={
                "model": EMBEDDING_MODEL,
                "input": texts
            },
            timeout=120.0
        )
        response.raise_for_status()
        payload = response.json()

    except (httpx.HTTPError, ValueError) as exc:
        raise RuntimeError(
            "Local embedding generation failed."
        ) from exc

    if not isinstance(payload, dict):
        raise RuntimeError("Invalid embedding response format.")

    embeddings = payload.get("embeddings")

    if not isinstance(embeddings, list) or len(embeddings) != len(texts):
        raise RuntimeError("Invalid embedding response count.")

    for vector in embeddings:
        if (
            not isinstance(vector, list)
            or len(vector) != EMBEDDING_DIMENSIONS
        ):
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

    return embeddings
