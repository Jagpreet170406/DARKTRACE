
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


class RegistryArtifact(Base):
    __tablename__ = "registry_artifacts"

    __table_args__ = (
        Index(
            "ix_registry_artifacts_evidence_source_row",
            "evidence_id",
            "source_row_number",
        ),
        Index(
            "ix_registry_artifacts_evidence_timestamp",
            "evidence_id",
            "timestamp",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    evidence_id = Column(
        Integer,
        ForeignKey("evidence.id"),
        nullable=False,
        index=True,
    )

    source_tool = Column(String(50), nullable=False)
    artifact_type = Column(String(100), nullable=False)

    source_file = Column(String(1024), nullable=False)
    source_row_number = Column(Integer, nullable=False)

    hive_type = Column(String(100), nullable=True)
    source = Column(String(255), nullable=True)

    key_path = Column(Text, nullable=True)
    value_name = Column(Text, nullable=True)
    value_type = Column(String(100), nullable=True)
    value_data = Column(Text, nullable=True)

    folder_path = Column(Text, nullable=True)
    folder_name = Column(Text, nullable=True)

    timestamp_raw = Column(String(255), nullable=True)
    timestamp = Column(DateTime, nullable=True)

    description = Column(Text, nullable=True)
    category = Column(String(100), nullable=True)

    # Original imported fields, serialized as JSON.
    raw_data = Column(Text, nullable=True)

    imported_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    evidence = relationship(
        "Evidence",
        back_populates="registry_artifacts",
    )
