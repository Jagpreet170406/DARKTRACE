from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


class Artifact(Base):
    __tablename__ = "artifacts"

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
