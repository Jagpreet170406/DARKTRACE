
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
    )

    id = Column(Integer, primary_key=True, index=True)

    evidence_id = Column(
        Integer,
        ForeignKey("evidence.id"),
        nullable=False,
        index=True,
    )

    md5 = Column(String(32), nullable=False)
    sha1 = Column(String(40), nullable=False)
    file_path = Column(Text, nullable=False)
    source_row_number = Column(Integer, nullable=False)

    imported_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    evidence = relationship("Evidence", back_populates="artifacts")
