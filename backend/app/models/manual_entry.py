import uuid
from datetime import datetime

from sqlalchemy import Column, String, Float, Integer, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class ManualEntry(Base):
    __tablename__ = "manual_entries"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    freelancer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    accountant_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    related_document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id"), nullable=True)

    entry_type = Column(String, nullable=False)   # stopaj|amortisman|kdv_beyan|manuel
    debit_account = Column(String, nullable=True)
    credit_account = Column(String, nullable=True)
    amount = Column(Float, nullable=False)
    description = Column(String, nullable=False)
    period = Column(String, nullable=False)        # YYYY-MM
    total_months = Column(Integer, nullable=True)  # amortisman serisi uzunluğu
    month_index = Column(Integer, nullable=True)   # amortisman: 1..N

    created_at = Column(DateTime, default=datetime.utcnow)

    freelancer = relationship("User", foreign_keys=[freelancer_id])
    accountant = relationship("User", foreign_keys=[accountant_id])
    related_document = relationship("Document", foreign_keys=[related_document_id])
