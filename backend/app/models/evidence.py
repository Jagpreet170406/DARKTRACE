from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String, Text, func
from sqlalchemy.orm import relationship

from app.core.database import Base


class Evidence(Base):
    __tablename__ = "evidence"

    id = Column(Integer, primary_key=True, index=True)

    evidence_name = Column(String(255), nullable=False)
    source_tool = Column(String(100), nullable=False)

    file_name = Column(String(255), nullable=False)
    file_path = Column(Text, nullable=False)
    file_hash = Column(String(128), nullable=True)

    evidence_type = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)

    imported_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )

    artifacts = relationship(
        "Artifact",
        back_populates="evidence",
    )

    registry_artifacts = relationship(
        "RegistryArtifact",
        back_populates="evidence",
        cascade="all, delete-orphan",
    )

    macb_imports = relationship(
        "MACBImport",
        back_populates="evidence",
    )