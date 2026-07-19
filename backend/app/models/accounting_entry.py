import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, String, Float, Date, DateTime, ForeignKey, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class AccountingEntry(Base):
    __tablename__ = "accounting_entries"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id"), nullable=False, unique=True)
    entry_type = Column(SAEnum("income", "expense", name="entry_type"), nullable=False)
    account_code = Column(String, nullable=True)
    amount = Column(Float, nullable=True)
    vat_amount = Column(Float, nullable=True)
    vat_rate = Column(Float, nullable=True)
    stopaj_amount = Column(Float, nullable=True)
    is_foreign = Column(Boolean, nullable=False, default=False, server_default="false")
    supplier_name = Column(String, nullable=True)
    doc_number = Column(String, nullable=True)
    entry_date = Column(Date, nullable=True)
    status = Column(
        SAEnum("draft", "approved", "rejected", name="entry_status"),
        default="draft",
    )
    rejection_reason = Column(String, nullable=True)
    rejection_category = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    document = relationship("Document", back_populates="accounting_entry")
