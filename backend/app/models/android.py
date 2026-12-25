from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


class AndroidImport(Base):
    __tablename__ = "android_imports"

    id = Column(Integer, primary_key=True, index=True)
    evidence_id = Column(Integer, ForeignKey("evidence.id"), nullable=False, index=True)
    source_tool = Column(String(50), nullable=False, default="Autopsy")
    source_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False, unique=True)
    source_sha256 = Column(String(64), nullable=False)
    record_count = Column(Integer, nullable=False, default=0)
    imported_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    artifacts = relationship(
        "AndroidArtifact",
        back_populates="android_import",
        cascade="all, delete-orphan",
    )


class AndroidArtifact(Base):
    __tablename__ = "android_artifacts"

    __table_args__ = (
        UniqueConstraint(
            "import_id",
            "source_row_number",
            name="uq_android_artifact_import_row",
        ),
        Index(
            "ix_android_artifacts_import_type",
            "import_id",
            "artifact_type",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    import_id = Column(
        Integer,
        ForeignKey("android_imports.id"),
        nullable=False,
        index=True,
    )
    source_row_number = Column(Integer, nullable=False)
    artifact_type = Column(String(64), nullable=False, default="unclassified")
    raw_data = Column(Text, nullable=False)
    imported_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    android_import = relationship(
        "AndroidImport",
        back_populates="artifacts",
    )
