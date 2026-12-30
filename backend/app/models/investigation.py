from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Column, DateTime, String, Text, func

from app.core.database import Base


class Investigation(Base):
    __tablename__ = "investigations"

    id = Column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)

    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )
