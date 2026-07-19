import uuid
from datetime import datetime

from sqlalchemy import Column, ForeignKey, DateTime, Enum as SAEnum, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class Partnership(Base):
    __tablename__ = "partnerships"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    freelancer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, unique=True)
    accountant_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    status = Column(SAEnum("pending", "active", "rejected", name="partnership_status"), default="pending")
    invited_at = Column(DateTime, default=datetime.utcnow)
    accepted_at = Column(DateTime, nullable=True)

    freelancer = relationship("User", back_populates="freelancer_partnership", foreign_keys=[freelancer_id])
    accountant = relationship("User", back_populates="accountant_partnerships", foreign_keys=[accountant_id])

    __table_args__ = (
        Index("ix_partnership_accountant_status", "accountant_id", "status"),
    )
