from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


def utc_now():
    """Return the current UTC time."""
    return datetime.now(timezone.utc)


class MACBImport(Base):
    """Metadata for one imported Autopsy MACB CSV."""

    __tablename__ = "macb_imports"

    id = Column(Integer, primary_key=True, index=True)

    evidence_id = Column(
        Integer,
        ForeignKey("evidence.id"),
        nullable=True,
        index=True,
    )

    source_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False)
    source_tool = Column(String(50), nullable=False, default="Autopsy")

    source_sha256 = Column(String(64), nullable=False, index=True)

    imported_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    record_count = Column(Integer, nullable=False, default=0)
    finding_count = Column(Integer, nullable=False, default=0)

    evidence = relationship(
        "Evidence",
        back_populates="macb_imports",
    )

    artifacts = relationship(
        "MACBArtifact",
        back_populates="macb_import",
        cascade="all, delete-orphan",
    )


class MACBArtifact(Base):
    """An original record imported from an Autopsy MACB CSV."""

    __tablename__ = "macb_artifacts"

    __table_args__ = (
        Index(
            "ix_macb_artifacts_import_row",
            "import_id",
            "source_row_number",
        ),
        Index(
            "ix_macb_artifacts_import_location",
            "import_id",
            "location",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    import_id = Column(
        Integer,
        ForeignKey("macb_imports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    source_row_number = Column(Integer, nullable=False)
    name = Column(String(1024), nullable=False)
    location = Column(Text, nullable=True)

    modified_time_raw = Column(String(64), nullable=False, default="")
    change_time_raw = Column(String(64), nullable=False, default="")
    access_time_raw = Column(String(64), nullable=False, default="")
    created_time_raw = Column(String(64), nullable=False, default="")

    modified_time = Column(DateTime, nullable=True)
    change_time = Column(DateTime, nullable=True)
    access_time = Column(DateTime, nullable=True)
    created_time = Column(DateTime, nullable=True)

    flags_dir = Column(String(100), nullable=False, default="")
    flags_meta = Column(String(100), nullable=False, default="")

    size = Column(Integer, nullable=True)
    known = Column(String(255), nullable=True)
    md5 = Column(String(32), nullable=True)
    sha256 = Column(String(64), nullable=True)
    mime_type = Column(String(255), nullable=True)
    extension = Column(String(255), nullable=True)

    macb_import = relationship(
        "MACBImport",
        back_populates="artifacts",
    )

    findings = relationship(
        "MACBFinding",
        back_populates="artifact",
        cascade="all, delete-orphan",
    )


class MACBFinding(Base):
    """An explainable MACB analysis finding."""

    __tablename__ = "macb_findings"

    __table_args__ = (
        Index(
            "ix_macb_findings_category_severity",
            "category",
            "severity",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    artifact_id = Column(
        Integer,
        ForeignKey("macb_artifacts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    category = Column(String(100), nullable=False)
    severity = Column(String(20), nullable=False)

    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)

    affected_fields = Column(Text, nullable=False, default="[]")
    time_difference_seconds = Column(Float, nullable=True)

    artifact = relationship(
        "MACBArtifact",
        back_populates="findings",
    )