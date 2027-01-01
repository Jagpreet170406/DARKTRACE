from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class EvidenceCreate(BaseModel):
    evidence_name: str
    source_tool: str

    file_name: str
    file_path: str
    file_hash: str | None = None

    evidence_type: str | None = None
    description: str | None = None


class ArtifactResponse(BaseModel):
    id: int
    evidence_id: int
    md5: str
    sha1: str
    file_path: str
    source_row_number: int
    imported_at: datetime

    model_config = ConfigDict(from_attributes=True)


class EvidenceResponse(BaseModel):
    id: int

    evidence_name: str
    source_tool: str

    file_name: str
    file_path: str
    file_hash: str | None = None

    evidence_type: str | None = None
    description: str | None = None

    imported_at: datetime
    artifacts: list[ArtifactResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)

class FTKEvidenceSummaryResponse(BaseModel):
    id: int

    evidence_name: str
    source_tool: str

    file_name: str
    file_path: str
    file_hash: str | None = None

    evidence_type: str | None = None
    description: str | None = None

    imported_at: datetime

    model_config = ConfigDict(from_attributes=True)

class FTKImportResponse(BaseModel):
    evidence: FTKEvidenceSummaryResponse
    imported_artifacts: int

class FTKArtifactSummaryResponse(BaseModel):
    id: int
    evidence_id: int
    md5: str
    file_path: str
    source_row_number: int

    model_config = ConfigDict(from_attributes=True)

class EvidenceSummaryResponse(BaseModel):
    id: int
    evidence_name: str
    source_tool: str
    file_name: str
    file_path: str
    file_hash: str | None = None
    evidence_type: str | None = None
    description: str | None = None
    imported_at: datetime

    model_config = ConfigDict(from_attributes=True)
