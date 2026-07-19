from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import get_current_user, require_accountant, require_freelancer
from app.models.notification import Notification
from app.models.partnership import Partnership
from app.models.user import User
from app.services.email import send_email

router = APIRouter(prefix="/partnerships", tags=["partnerships"])


class InviteRequest(BaseModel):
    accountant_email: EmailStr


class PartnershipOut(BaseModel):
    id: UUID
    status: str
    freelancer_id: UUID
    accountant_id: UUID
    invited_at: datetime
    accepted_at: datetime | None
    accountant_email: str | None = None
    accountant_name: str | None = None
    freelancer_email: str | None = None
    freelancer_name: str | None = None

    model_config = {"from_attributes": True}


class ClientOut(BaseModel):
    partnership_id: str
    freelancer_id: str
    email: str
    full_name: str | None


@router.post("/invite", response_model=PartnershipOut)
def invite_accountant(
    body: InviteRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_freelancer),
):
    """
    Freelancer muhasebeciye davet gönderir.
    Davet onaylanana kadar hesap 'Beklemede' statüsündedir.
    """
    # Zaten aktif ya da bekleyen eşleşme var mı?
    existing = (
        db.query(Partnership)
        .filter(Partnership.freelancer_id == current_user.id, Partnership.status.in_(["pending", "active"]))
        .first()
    )
    if existing:
        raise HTTPException(400, "Zaten bekleyen veya aktif bir eşleşmeniz var")

    accountant = (
        db.query(User).filter(User.email == body.accountant_email, User.role == "accountant").first()
    )
    if not accountant:
        raise HTTPException(404, "Bu e-posta ile kayıtlı bir muhasebeci bulunamadı")

    # Muhasebecinin 10 müşteri limiti
    active_count = (
        db.query(Partnership)
        .filter(Partnership.accountant_id == accountant.id, Partnership.status == "active")
        .count()
    )
    if active_count >= 10:
        raise HTTPException(400, "Bu muhasebeci maksimum müşteri sayısına ulaşmış (10/10)")

    partnership = Partnership(
        freelancer_id=current_user.id,
        accountant_id=accountant.id,
        status="pending",
    )
    db.add(partnership)

    notif = Notification(
        user_id=accountant.id,
        type="partnership_invite",
        message=f"{current_user.email} sizi muhasebeci olarak davet etti",
    )
    db.add(notif)
    db.commit()
    db.refresh(partnership)

    background_tasks.add_task(
        send_email,
        to=accountant.email,
        subject="Artı — Yeni Müşteri Daveti",
        body=f"{current_user.full_name or current_user.email} sizi muhasebeci olarak ekledi.\n"
             "Artı uygulamasına giriş yaparak daveti onaylayabilirsiniz.",
    )

    return partnership


@router.get("/pending", response_model=list[PartnershipOut])
def pending_invites(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    """Muhasebeciye gelen, henüz yanıtlanmamış davetler."""
    rows = (
        db.query(Partnership)
        .options(joinedload(Partnership.freelancer))
        .filter(Partnership.accountant_id == current_user.id, Partnership.status == "pending")
        .all()
    )
    return [
        PartnershipOut(
            id=p.id,
            status=p.status,
            freelancer_id=p.freelancer_id,
            accountant_id=p.accountant_id,
            invited_at=p.invited_at,
            accepted_at=p.accepted_at,
            freelancer_email=p.freelancer.email if p.freelancer else None,
            freelancer_name=p.freelancer.full_name if p.freelancer else None,
        )
        for p in rows
    ]


@router.post("/{partnership_id}/accept", response_model=PartnershipOut)
def accept_invite(
    partnership_id: UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    partnership = (
        db.query(Partnership)
        .filter(Partnership.id == partnership_id, Partnership.accountant_id == current_user.id)
        .first()
    )
    if not partnership:
        raise HTTPException(404, "Davet bulunamadı")
    if partnership.status != "pending":
        raise HTTPException(400, "Bu davet zaten yanıtlandı")

    partnership.status = "active"
    partnership.accepted_at = datetime.utcnow()

    notif = Notification(
        user_id=partnership.freelancer_id,
        type="partnership_accepted",
        message="Muhasebeci davetinizi kabul etti. Artık belge yükleyebilirsiniz.",
    )
    db.add(notif)
    db.commit()
    db.refresh(partnership)

    background_tasks.add_task(
        send_email,
        to=partnership.freelancer.email,
        subject="Artı — Davetiniz Kabul Edildi",
        body="Muhasebeci davetinizi kabul etti. Artık belge yükleyebilirsiniz.",
    )

    return partnership


@router.post("/{partnership_id}/reject", response_model=PartnershipOut)
def reject_invite(
    partnership_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    partnership = (
        db.query(Partnership)
        .filter(Partnership.id == partnership_id, Partnership.accountant_id == current_user.id)
        .first()
    )
    if not partnership:
        raise HTTPException(404, "Davet bulunamadı")
    if partnership.status != "pending":
        raise HTTPException(400, "Bu davet zaten yanıtlandı")

    partnership.status = "rejected"
    db.commit()
    db.refresh(partnership)
    return partnership


@router.get("/me", response_model=PartnershipOut | None)
def my_partnership(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == "freelancer":
        p = (
            db.query(Partnership)
            .filter(Partnership.freelancer_id == current_user.id)
            .options(joinedload(Partnership.accountant))
            .order_by(Partnership.invited_at.desc())
            .first()
        )
        if p is None:
            return None
        return PartnershipOut(
            id=p.id,
            status=p.status,
            freelancer_id=p.freelancer_id,
            accountant_id=p.accountant_id,
            invited_at=p.invited_at,
            accepted_at=p.accepted_at,
            accountant_email=p.accountant.email,
            accountant_name=p.accountant.full_name,
        )
    return (
        db.query(Partnership)
        .filter(Partnership.accountant_id == current_user.id, Partnership.status == "pending")
        .first()
    )


@router.get("/clients", response_model=list[ClientOut])
def my_clients(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    """Muhasebecinin aktif müşteri listesi."""
    partnerships = (
        db.query(Partnership)
        .filter(Partnership.accountant_id == current_user.id, Partnership.status == "active")
        .options(joinedload(Partnership.freelancer))
        .all()
    )
    return [
        ClientOut(
            partnership_id=str(p.id),
            freelancer_id=str(p.freelancer.id),
            email=p.freelancer.email,
            full_name=p.freelancer.full_name,
        )
        for p in partnerships
    ]


class AccountantProfileOut(BaseModel):
    id: str
    email: str
    full_name: str | None
    phone: str | None
    address: str | None
    company_name: str | None
    bio: str | None


@router.get("/accountant-profile", response_model=AccountantProfileOut)
def accountant_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_freelancer),
):
    """Freelancer'ın aktif muhasebecisinin profil bilgileri."""
    partnership = (
        db.query(Partnership)
        .filter(Partnership.freelancer_id == current_user.id, Partnership.status == "active")
        .options(joinedload(Partnership.accountant))
        .first()
    )
    if not partnership:
        raise HTTPException(404, "Aktif muhasebeci eşleşmesi bulunamadı")
    a = partnership.accountant
    return AccountantProfileOut(
        id=str(a.id),
        email=a.email,
        full_name=a.full_name,
        phone=a.phone,
        address=a.address,
        company_name=a.company_name,
        bio=a.bio,
    )
