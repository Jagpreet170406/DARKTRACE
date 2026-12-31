from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


AIStatus = Literal[
    "grounded",
    "insufficient_context",
    "generation_error",
    "invalid_response_format",
    "citation_validation_failed",
    "evidence_assignment_validation_failed",
]


class AIAskRequest(BaseModel):
    investigation_id: str = Field(min_length=1, max_length=128)
    question: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)

    @field_validator("investigation_id", "question")
    @classmethod
    def reject_blank_strings(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("This field cannot be empty.")
        return value.strip()


class AISourceResponse(BaseModel):
    reference_id: str = Field(min_length=1, max_length=1024)
    source: str = Field(min_length=1, max_length=1024)
    artifact_type: str = Field(min_length=1, max_length=1024)
    distance: float = Field(ge=0)


class AIAskResponse(BaseModel):
    answer: str
    sources: list[AISourceResponse]
    grounded: bool
    status: AIStatus


class AIHealthResponse(BaseModel):
    status: Literal["available", "unavailable"]
    ollama_connected: bool
    llm_model: str
    llm_model_available: bool
    embedding_model: str
    embedding_model_available: bool


class EvidenceIndexResponse(BaseModel):
    assignment_id: int
    investigation_id: str
    evidence_id: int
    index_status: Literal[
        "indexed",
        "indexing_failed",
    ]
    document_count: int = Field(ge=0)
    indexed_at: datetime | None
    index_error: str | None

    model_config = ConfigDict(from_attributes=True)
