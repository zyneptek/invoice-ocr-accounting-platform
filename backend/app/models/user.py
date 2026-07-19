import uuid
from datetime import datetime

from sqlalchemy import Column, Date, String, DateTime, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    role = Column(SAEnum("freelancer", "accountant", name="user_role"), nullable=False)
    full_name = Column(String, nullable=True)
    phone = Column(String, nullable=True)
    address = Column(String, nullable=True)
    tax_number = Column(String, nullable=True)
    invoice_name = Column(String, nullable=True)
    company_name = Column(String, nullable=True)
    bio = Column(String, nullable=True)
    birth_date = Column(Date, nullable=True)
    freelancer_start_date = Column(Date, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # relationships
    documents = relationship("Document", back_populates="owner", foreign_keys="Document.owner_id")
    sent_messages = relationship("Message", back_populates="sender")
    notifications = relationship("Notification", back_populates="user")

    freelancer_partnership = relationship(
        "Partnership", back_populates="freelancer", foreign_keys="Partnership.freelancer_id", uselist=False
    )
    accountant_partnerships = relationship(
        "Partnership", back_populates="accountant", foreign_keys="Partnership.accountant_id"
    )
