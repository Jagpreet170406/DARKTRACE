
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class EvidenceCreate(BaseModel):
    evidence_name: str
    source_tool: str

    file_name: str
    file_path: str
    file_hash: str | None = None

    evidence_type: str | None = None
    description: str | None = None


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

    model_config = ConfigDict(from_attributes=True)
