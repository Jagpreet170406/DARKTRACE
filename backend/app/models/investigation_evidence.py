from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)

from app.core.database import Base


class InvestigationEvidence(Base):
    __tablename__ = "investigation_evidence"

    __table_args__ = (
        UniqueConstraint(
            "evidence_id",
            name="uq_investigation_evidence_evidence",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    investigation_id = Column(
        String(36),
        ForeignKey("investigations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    evidence_id = Column(
        Integer,
        ForeignKey("evidence.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    assigned_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    index_status = Column(
        String(30),
        nullable=False,
        default="assigned_not_indexed",
        server_default="assigned_not_indexed",
    )

    indexed_at = Column(DateTime, nullable=True)

    index_error = Column(String(500), nullable=True)

    document_count = Column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
