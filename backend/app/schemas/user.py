from uuid import UUID
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr


class UserCreate(BaseModel):
    email: EmailStr
    password: str
    role: Literal["freelancer", "accountant"]
    full_name: Optional[str] = None
    phone: Optional[str] = None
    invoice_name: Optional[str] = None
    tax_number: Optional[str] = None


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: UUID
    email: str
    role: str
    full_name: Optional[str]
    phone: Optional[str] = None
    address: Optional[str] = None
    tax_number: Optional[str] = None
    invoice_name: Optional[str] = None
    company_name: Optional[str] = None
    bio: Optional[str] = None
    birth_date: Optional[date] = None
    freelancer_start_date: Optional[date] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    tax_number: Optional[str] = None
    invoice_name: Optional[str] = None
    company_name: Optional[str] = None
    bio: Optional[str] = None
    birth_date: Optional[date] = None
    freelancer_start_date: Optional[date] = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str
