
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class RegistryArtifactResponse(BaseModel):
    id: int
    evidence_id: int

    source_tool: str
    artifact_type: str

    source_file: str
    source_row_number: int

    hive_type: str | None = None
    source: str | None = None

    key_path: str | None = None
    value_name: str | None = None
    value_type: str | None = None
    value_data: str | None = None

    folder_path: str | None = None
    folder_name: str | None = None

    timestamp_raw: str | None = None
    timestamp: datetime | None = None

    description: str | None = None
    category: str | None = None

    raw_data: str | None = None
    imported_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RegistryImportResponse(BaseModel):
    evidence_id: int
    imported_artifacts: int
    source_tool: str
