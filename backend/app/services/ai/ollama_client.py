
import os
from urllib.parse import urlparse

import httpx


OLLAMA_BASE_URL = os.getenv(
    "OLLAMA_BASE_URL",
    "http://host.docker.internal:11434"
).rstrip("/")

LLM_MODEL = os.getenv(
    "DARKTRACE_LLM_MODEL",
    "qwen3:4b-instruct-2507-q4_K_M"
)

EMBEDDING_MODEL = os.getenv(
    "DARKTRACE_EMBEDDING_MODEL",
    "qwen3-embedding:0.6b"
)

TIMEOUT = httpx.Timeout(180.0, connect=10.0)


class OllamaError(RuntimeError):
    """Safe error raised for local Ollama failures."""


def validate_local_endpoint():
    parsed = urlparse(OLLAMA_BASE_URL)

    allowed_hosts = {
        "localhost",
        "127.0.0.1",
        "host.docker.internal"
    }

    if parsed.scheme != "http" or parsed.hostname not in allowed_hosts:
        raise OllamaError("Ollama must use an approved local endpoint.")


def check_ollama():
    """Check local Ollama connectivity and model availability."""
    validate_local_endpoint()

    try:
        response = httpx.get(
            f"{OLLAMA_BASE_URL}/api/tags",
            timeout=10.0
        )
        response.raise_for_status()
        data = response.json()

        if not isinstance(data.get("models"), list):
            raise OllamaError("Invalid Ollama model response.")

        return data

    except (httpx.HTTPError, ValueError) as exc:
        raise OllamaError("Local Ollama service is unavailable.") from exc



def generate_response(
    system_prompt: str,
    user_prompt: str,
    response_format: dict | str | None = None
) -> str:
    """Generate a response using the configured local LLM."""

    validate_local_endpoint()

    if not system_prompt.strip() or not user_prompt.strip():
        raise ValueError("Prompts cannot be empty.")

    if len(user_prompt) > 30000:
        raise ValueError("Prompt exceeds the permitted size.")

    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "stream": False,
        "options": {
            "temperature": 0.1,
            "num_predict": 700
        }
    }

    if response_format is not None:
        payload["format"] = response_format

    try:
        response = httpx.post(
            f"{OLLAMA_BASE_URL}/api/chat",
            json=payload,
            timeout=TIMEOUT
        )

        response.raise_for_status()
        result = response.json()

        answer = result.get("message", {}).get("content")

        if not isinstance(answer, str) or not answer.strip():
            raise OllamaError("Ollama returned an empty response.")

        return answer.strip()

    except (httpx.HTTPError, ValueError) as exc:
        raise OllamaError("Local AI generation failed.") from exc
