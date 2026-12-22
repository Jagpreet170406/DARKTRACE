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


class Artifact(Base):
    __tablename__ = "artifacts"

    __table_args__ = (
        Index(
            "ix_artifacts_evidence_source_row",
            "evidence_id",
            "source_row_number",
        ),
        Index(
            "ix_artifacts_evidence_category",
            "evidence_id",
            "category",
        ),
        Index(
            "ix_artifacts_evidence_extension_status",
            "evidence_id",
            "extension_status",
        ),
        Index(
            "ix_artifacts_evidence_recommendation",
            "evidence_id",
            "recommendation",
        ),
        Index(
            "ix_artifacts_evidence_extension",
            "evidence_id",
            "extension",
        ),
    )

    # Primary identifiers
    id = Column(Integer, primary_key=True, index=True)

    evidence_id = Column(
        Integer,
        ForeignKey("evidence.id"),
        nullable=False,
        index=True,
    )

    # Original FTK source data - preserved unchanged
    md5 = Column(String(32), nullable=False)
    sha1 = Column(String(40), nullable=False)
    file_path = Column(Text, nullable=False)
    source_row_number = Column(Integer, nullable=False)

    imported_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Cached triage metadata
    # Populated during import or by the database migration.
    filename = Column(String(1024), nullable=True)
    extension = Column(String(255), nullable=True)
    extension_status = Column(String(32), nullable=True)
    category = Column(String(100), nullable=True)

    # JSON-encoded list of alternative categories.
    alternative_categories = Column(Text, nullable=True)

    recommendation = Column(String(32), nullable=True)
    recommendation_reason = Column(Text, nullable=True)

    # Relationship
    evidence = relationship(
        "Evidence",
        back_populates="artifacts",
    )
