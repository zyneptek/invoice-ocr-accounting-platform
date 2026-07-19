import uuid
from datetime import datetime

from sqlalchemy import Column, String, Float, DateTime, Boolean, ForeignKey, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from app.core.database import Base


class Document(Base):
    __tablename__ = "documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    file_url = Column(String, nullable=False)
    file_name = Column(String, nullable=False)
    file_type = Column(String, nullable=False)  # pdf, png, jpg
    status = Column(
        SAEnum("uploaded", "processed", "reviewing", "approved", "rejected", name="document_status"),
        default="uploaded",
    )
    is_deleted = Column(Boolean, default=False)

    # OCR results
    ocr_data = Column(JSONB, nullable=True)
    confidence_score = Column(Float, nullable=True)
    risk_flags = Column(JSONB, nullable=True)
    doc_category = Column(String, nullable=True)   # gider_faturasi|gelir_belgesi|kira|ekipman|sozlesme|diger

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    owner = relationship("User", back_populates="documents", foreign_keys=[owner_id])
    accounting_entry = relationship("AccountingEntry", back_populates="document", uselist=False)
    messages = relationship("Message", back_populates="document")
