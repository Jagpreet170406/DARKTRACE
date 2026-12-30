from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


IndexStatus = Literal[
    "assigned_not_indexed",
    "indexing",
    "indexed",
    "indexing_failed",
]


class InvestigationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)


class InvestigationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None
    created_at: datetime


class EvidenceAssignmentCreate(BaseModel):
    evidence_id: int = Field(gt=0)


class EvidenceSummaryResponse(BaseModel):
    id: int
    evidence_name: str
    source_tool: str
    file_name: str
    evidence_type: str | None
    imported_at: datetime

    model_config = ConfigDict(from_attributes=True)


class EvidenceAssignmentResponse(BaseModel):
    id: int
    investigation_id: str
    evidence_id: int
    assigned_at: datetime
    index_status: IndexStatus
    indexed_at: datetime | None
    index_error: str | None
    document_count: int

    model_config = ConfigDict(from_attributes=True)


class AssignedEvidenceResponse(BaseModel):
    evidence: EvidenceSummaryResponse
    assignment: EvidenceAssignmentResponse
