from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String, Text, func

from app.core.database import Base


class Evidence(Base):
    __tablename__ = "evidence"

    id = Column(Integer, primary_key=True, index=True)

    evidence_name = Column(String(255), nullable=False)
    source_tool = Column(String(100), nullable=False)

    file_name = Column(String(255), nullable=False)
    file_path = Column(String(1024), nullable=False)
    file_hash = Column(String(128), nullable=True)

    evidence_type = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)

    imported_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )