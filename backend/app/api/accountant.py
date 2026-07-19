import io
from datetime import date, datetime
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import require_accountant
from app.models.accounting_entry import AccountingEntry
from app.models.document import Document
from app.models.manual_entry import ManualEntry
from app.models.message import Message
from app.models.notification import Notification
from app.models.partnership import Partnership
from app.models.user import User
from app.services.email import send_email
from app.services.storage import get_signed_url

router = APIRouter(prefix="/accountant", tags=["accountant"])

REJECTION_CATEGORIES = ["eksik_bilgi", "yanlis_belge", "mukerrer", "gecersiz", "diger"]


class AccountingEntryOut(BaseModel):
    id: UUID
    entry_type: str
    account_code: str | None
    amount: float | None
    vat_amount: float | None
    vat_rate: float | None
    stopaj_amount: float | None = None
    is_foreign: bool = False
    supplier_name: str | None
    doc_number: str | None
    entry_date: date | None
    status: str

    model_config = {"from_attributes": True}


class DocumentWithEntry(BaseModel):
    id: UUID
    file_name: str
    file_type: str
    status: str
    confidence_score: float | None
    risk_flags: list | None
    ocr_data: dict | None
    doc_category: str | None
    created_at: datetime
    owner_id: UUID
    owner_email: str
    owner_name: str | None
    accounting_entry: AccountingEntryOut | None

    model_config = {"from_attributes": True}


class ManualEntryCreate(BaseModel):
    freelancer_id: UUID
    related_document_id: UUID | None = None
    entry_type: str   # stopaj|amortisman|kdv_beyan|manuel
    debit_account: str | None = None
    credit_account: str | None = None
    amount: float
    description: str
    period: str       # YYYY-MM
    total_months: int | None = None


class ManualEntryOut(BaseModel):
    id: UUID
    freelancer_id: UUID
    accountant_id: UUID
    related_document_id: UUID | None
    entry_type: str
    debit_account: str | None
    credit_account: str | None
    amount: float
    description: str
    period: str
    total_months: int | None
    month_index: int | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ApproveRequest(BaseModel):
    pass


class RejectRequest(BaseModel):
    category: str
    reason: str = ""


class EntryUpdate(BaseModel):
    entry_type: str | None = None
    account_code: str | None = None
    amount: float | None = None
    vat_amount: float | None = None
    vat_rate: float | None = None
    stopaj_amount: float | None = None
    is_foreign: bool | None = None
    supplier_name: str | None = None
    doc_number: str | None = None


def _get_client_ids(accountant_id, db: Session) -> list:
    partnerships = (
        db.query(Partnership)
        .filter(Partnership.accountant_id == accountant_id, Partnership.status == "active")
        .all()
    )
    return [p.freelancer_id for p in partnerships]


class ClientOut(BaseModel):
    id: UUID
    freelancer_id: UUID
    freelancer_email: str
    freelancer_name: str | None
    accepted_at: datetime | None
    doc_count: int

    model_config = {"from_attributes": True}


@router.get("/dashboard")
def accountant_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    partnerships = (
        db.query(Partnership)
        .filter(Partnership.accountant_id == current_user.id, Partnership.status == "active")
        .options(joinedload(Partnership.freelancer))
        .all()
    )
    client_ids = [p.freelancer_id for p in partnerships]
    p_ids = [p.id for p in partnerships]

    today = date.today()
    month_start = date(today.year, today.month, 1)

    pending_docs = []
    if client_ids:
        docs = (
            db.query(Document)
            .filter(
                Document.owner_id.in_(client_ids),
                Document.is_deleted == False,
                Document.status == "processed",
            )
            .options(joinedload(Document.owner))
            .order_by(Document.created_at.asc())
            .limit(20)
            .all()
        )
        for doc in docs:
            pending_docs.append({
                "id": str(doc.id),
                "file_name": doc.file_name,
                "status": doc.status,
                "risk_flags": doc.risk_flags or [],
                "created_at": doc.created_at.isoformat(),
                "owner_name": doc.owner.full_name or doc.owner.email,
                "owner_id": str(doc.owner_id),
            })

    approved_this_month = db.query(Document).filter(
        Document.owner_id.in_(client_ids) if client_ids else False,
        Document.status == "approved",
        Document.created_at >= datetime.combine(month_start, datetime.min.time()),
    ).count() if client_ids else 0

    rejected_this_month = db.query(Document).filter(
        Document.owner_id.in_(client_ids) if client_ids else False,
        Document.status == "rejected",
        Document.created_at >= datetime.combine(month_start, datetime.min.time()),
    ).count() if client_ids else 0

    from sqlalchemy import func
    risky_documents = db.query(Document).filter(
        Document.owner_id.in_(client_ids) if client_ids else False,
        Document.is_deleted == False,
        Document.risk_flags.isnot(None),
        func.jsonb_array_length(Document.risk_flags) > 0,
    ).count() if client_ids else 0

    # Müşteri başına okunmamış mesaj sayısı
    unread_by_client = []
    for p in partnerships:
        count = db.query(Message).filter(
            Message.partnership_id == p.id,
            Message.document_id == None,
            Message.sender_id != current_user.id,
            Message.is_read == False,
        ).count()
        if count > 0:
            unread_by_client.append({
                "partnership_id": str(p.id),
                "client_name": p.freelancer.full_name or p.freelancer.email,
                "client_email": p.freelancer.email,
                "unread_count": count,
            })

    pending_invites = db.query(Partnership).filter(
        Partnership.accountant_id == current_user.id,
        Partnership.status == "pending",
    ).count()

    return {
        "stats": {
            "active_clients": len(partnerships),
            "pending_documents": len(pending_docs),
            "approved_this_month": approved_this_month,
            "rejected_this_month": rejected_this_month,
            "risky_documents": risky_documents,
            "pending_invites": pending_invites,
        },
        "pending_documents": pending_docs,
        "unread_messages": unread_by_client,
    }


@router.get("/clients", response_model=list[ClientOut])
def list_clients(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    partnerships = (
        db.query(Partnership)
        .filter(Partnership.accountant_id == current_user.id, Partnership.status == "active")
        .options(joinedload(Partnership.freelancer))
        .all()
    )
    result = []
    for p in partnerships:
        doc_count = db.query(Document).filter(
            Document.owner_id == p.freelancer_id,
            Document.is_deleted == False,
        ).count()
        result.append(ClientOut(
            id=p.id,
            freelancer_id=p.freelancer_id,
            freelancer_email=p.freelancer.email,
            freelancer_name=p.freelancer.full_name,
            accepted_at=p.accepted_at,
            doc_count=doc_count,
        ))
    return result


class FreelancerProfileOut(BaseModel):
    id: str
    email: str
    full_name: str | None
    phone: str | None
    address: str | None
    tax_number: str | None
    invoice_name: str | None
    bio: str | None


@router.get("/clients/{freelancer_id}/profile", response_model=FreelancerProfileOut)
def client_profile(
    freelancer_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    """Muhasebecinin aktif müşterisinin profil bilgileri."""
    partnership = db.query(Partnership).filter(
        Partnership.accountant_id == current_user.id,
        Partnership.freelancer_id == freelancer_id,
        Partnership.status == "active",
    ).first()
    if not partnership:
        raise HTTPException(403, "Bu müşteriye erişim yetkiniz yok")
    f = db.query(User).filter(User.id == freelancer_id).first()
    if not f:
        raise HTTPException(404, "Kullanıcı bulunamadı")
    return FreelancerProfileOut(
        id=str(f.id),
        email=f.email,
        full_name=f.full_name,
        phone=f.phone,
        address=f.address,
        tax_number=f.tax_number,
        invoice_name=f.invoice_name,
        bio=f.bio,
    )


@router.get("/documents", response_model=list[DocumentWithEntry])
def list_client_documents(
    status: str | None = None,
    freelancer_id: UUID | None = None,
    risky: bool = False,
    month: str | None = None,   # "YYYY-MM"
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    client_ids = _get_client_ids(current_user.id, db)
    if not client_ids:
        return []

    query = (
        db.query(Document)
        .filter(
            Document.owner_id.in_(client_ids),
            Document.is_deleted == False,
        )
        .options(
            joinedload(Document.owner),
            joinedload(Document.accounting_entry),
        )
    )
    if status:
        query = query.filter(Document.status == status)
    if freelancer_id:
        query = query.filter(Document.owner_id == freelancer_id)
    if risky:
        from sqlalchemy import func as _func
        query = query.filter(
            Document.risk_flags.isnot(None),
            _func.jsonb_array_length(Document.risk_flags) > 0,
        )
    if month:
        try:
            from sqlalchemy import or_ as _or
            import calendar as _cal
            y, m = int(month[:4]), int(month[5:7])
            prefix = f"{y}-{m:02d}"
            since = datetime(y, m, 1)
            _, last = _cal.monthrange(y, m)
            until = datetime(y, m, last, 23, 59, 59)
            query = query.filter(_or(
                Document.ocr_data["doc_date"].astext.startswith(prefix),
                Document.created_at.between(since, until),
            ))
        except (ValueError, IndexError):
            pass

    docs = query.order_by(Document.created_at.desc()).all()

    result = []
    for doc in docs:
        entry = doc.accounting_entry
        result.append(DocumentWithEntry(
            id=doc.id,
            file_name=doc.file_name,
            file_type=doc.file_type,
            status=doc.status,
            confidence_score=doc.confidence_score,
            risk_flags=doc.risk_flags,
            ocr_data=doc.ocr_data,
            doc_category=doc.doc_category,
            created_at=doc.created_at,
            owner_id=doc.owner_id,
            owner_email=doc.owner.email,
            owner_name=doc.owner.full_name,
            accounting_entry=AccountingEntryOut.model_validate(entry) if entry else None,
        ))
    return result


@router.get("/documents/{document_id}/preview-url")
def get_preview_url(
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    client_ids = _get_client_ids(current_user.id, db)
    doc = db.query(Document).filter(Document.id == document_id, Document.owner_id.in_(client_ids)).first()
    if not doc:
        raise HTTPException(404, "Belge bulunamadı")
    return {"signed_url": get_signed_url(doc.file_url)}


@router.put("/documents/{document_id}/approve", response_model=DocumentWithEntry)
def approve_document(
    document_id: UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    client_ids = _get_client_ids(current_user.id, db)
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.owner_id.in_(client_ids),
    ).options(joinedload(Document.owner), joinedload(Document.accounting_entry)).first()

    if not doc:
        raise HTTPException(404, "Belge bulunamadı")
    if doc.status in ("approved", "uploaded"):
        raise HTTPException(400, "Bu belge onaylanamaz")

    doc.status = "approved"
    if doc.accounting_entry:
        doc.accounting_entry.status = "approved"

    # Kira belgesi onaylandığında stopaj fişini otomatik oluştur
    if doc.doc_category == "kira" and doc.accounting_entry:
        net = doc.accounting_entry.amount or 0
        stopaj = round(net * 0.20, 2)
        already_exists = db.query(ManualEntry).filter(
            ManualEntry.related_document_id == doc.id,
            ManualEntry.entry_type == "stopaj",
        ).first()
        if stopaj > 0 and not already_exists:
            entry_date = doc.accounting_entry.entry_date
            period = entry_date.strftime("%Y-%m") if entry_date else datetime.utcnow().strftime("%Y-%m")
            db.add(ManualEntry(
                freelancer_id=doc.owner_id,
                accountant_id=current_user.id,
                related_document_id=doc.id,
                entry_type="stopaj",
                debit_account="360",
                credit_account="100",
                amount=stopaj,
                description=f"Kira stopajı - {doc.file_name}",
                period=period,
            ))

    partnership = db.query(Partnership).filter(
        Partnership.freelancer_id == doc.owner_id,
        Partnership.accountant_id == current_user.id,
        Partnership.status == "active",
    ).first()
    if partnership:
        db.add(Message(
            document_id=doc.id,
            partnership_id=partnership.id,
            sender_id=current_user.id,
            content="✓ Belge onaylandı.",
        ))

    notif = Notification(
        user_id=doc.owner_id,
        type="document_approved",
        message=f'"{doc.file_name}" belgeniz onaylandı.',
        document_id=doc.id,
    )
    db.add(notif)
    db.commit()
    db.refresh(doc)

    background_tasks.add_task(
        send_email,
        to=doc.owner.email,
        subject="Artı — Belgeniz Onaylandı",
        body=f'Merhaba,\n\n"{doc.file_name}" belgeniz muhasebeci tarafından onaylandı.\n\nArtı',
    )

    return DocumentWithEntry(
        id=doc.id, file_name=doc.file_name, file_type=doc.file_type,
        status=doc.status, confidence_score=doc.confidence_score,
        risk_flags=doc.risk_flags, ocr_data=doc.ocr_data, doc_category=doc.doc_category,
        created_at=doc.created_at, owner_id=doc.owner_id, owner_email=doc.owner.email, owner_name=doc.owner.full_name,
        accounting_entry=AccountingEntryOut.model_validate(doc.accounting_entry) if doc.accounting_entry else None,
    )


@router.put("/documents/{document_id}/reject", response_model=DocumentWithEntry)
def reject_document(
    document_id: UUID,
    body: RejectRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    if body.category not in REJECTION_CATEGORIES:
        raise HTTPException(400, f"Geçersiz kategori. Seçenekler: {REJECTION_CATEGORIES}")

    client_ids = _get_client_ids(current_user.id, db)
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.owner_id.in_(client_ids),
    ).options(joinedload(Document.owner), joinedload(Document.accounting_entry)).first()

    if not doc:
        raise HTTPException(404, "Belge bulunamadı")
    if doc.status in ("rejected", "uploaded"):
        raise HTTPException(400, "Bu belge reddedilemez")

    category_labels = {
        "eksik_bilgi": "Eksik Bilgi", "yanlis_belge": "Yanlış Belge",
        "mukerrer": "Mükerrer", "gecersiz": "Geçersiz", "diger": "Diğer",
    }
    display_reason = body.reason.strip() if body.reason.strip() else category_labels.get(body.category, body.category)

    doc.status = "rejected"
    if doc.accounting_entry:
        doc.accounting_entry.status = "rejected"
        doc.accounting_entry.rejection_category = body.category
        doc.accounting_entry.rejection_reason = display_reason

    partnership = db.query(Partnership).filter(
        Partnership.freelancer_id == doc.owner_id,
        Partnership.accountant_id == current_user.id,
        Partnership.status == "active",
    ).first()
    if partnership:
        db.add(Message(
            document_id=doc.id,
            partnership_id=partnership.id,
            sender_id=current_user.id,
            content=f"Red Nedeni: {display_reason}",
        ))

    db.add(Notification(
        user_id=doc.owner_id,
        type="document_rejected",
        message=f'"{doc.file_name}" belgeniz reddedildi: {display_reason}',
        document_id=doc.id,
    ))
    db.commit()
    db.refresh(doc)

    background_tasks.add_task(
        send_email,
        to=doc.owner.email,
        subject="Artı — Belgeniz Reddedildi",
        body=f'Merhaba,\n\n"{doc.file_name}" belgeniz reddedildi.\nNeden: {display_reason}\n\nBelgeyi yeniden düzenleyerek yükleyebilirsiniz.\n\nArtı',
    )

    return DocumentWithEntry(
        id=doc.id, file_name=doc.file_name, file_type=doc.file_type,
        status=doc.status, confidence_score=doc.confidence_score,
        risk_flags=doc.risk_flags, ocr_data=doc.ocr_data, doc_category=doc.doc_category,
        created_at=doc.created_at, owner_id=doc.owner_id, owner_email=doc.owner.email, owner_name=doc.owner.full_name,
        accounting_entry=AccountingEntryOut.model_validate(doc.accounting_entry) if doc.accounting_entry else None,
    )


@router.put("/documents/{document_id}/set-reviewing", response_model=DocumentWithEntry)
def set_reviewing(
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    client_ids = _get_client_ids(current_user.id, db)
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.owner_id.in_(client_ids),
    ).options(joinedload(Document.owner), joinedload(Document.accounting_entry)).first()

    if not doc:
        raise HTTPException(404, "Belge bulunamadı")
    if doc.status not in ("approved", "rejected"):
        raise HTTPException(400, "Sadece onaylanmış veya reddedilmiş belgeler düzenlemeye alınabilir")

    old_status = doc.status
    doc.status = "processed"
    if doc.accounting_entry:
        doc.accounting_entry.status = "draft"

    partnership = db.query(Partnership).filter(
        Partnership.freelancer_id == doc.owner_id,
        Partnership.accountant_id == current_user.id,
        Partnership.status == "active",
    ).first()
    if partnership:
        label = "onay" if old_status == "approved" else "red"
        db.add(Message(
            document_id=doc.id,
            partnership_id=partnership.id,
            sender_id=current_user.id,
            content=f"↩ Belge {label} durumundan düzenlemeye alındı.",
        ))

    db.add(Notification(
        user_id=doc.owner_id,
        type="document_reviewing",
        message=f'"{doc.file_name}" belgeniz tekrar incelemeye alındı.',
        document_id=doc.id,
    ))
    db.commit()
    db.refresh(doc)

    return DocumentWithEntry(
        id=doc.id, file_name=doc.file_name, file_type=doc.file_type,
        status=doc.status, confidence_score=doc.confidence_score,
        risk_flags=doc.risk_flags, ocr_data=doc.ocr_data, doc_category=doc.doc_category,
        created_at=doc.created_at, owner_id=doc.owner_id, owner_email=doc.owner.email, owner_name=doc.owner.full_name,
        accounting_entry=AccountingEntryOut.model_validate(doc.accounting_entry) if doc.accounting_entry else None,
    )


@router.get("/tax/summary")
def accountant_tax_summary(
    freelancer_id: UUID,
    year: int | None = None,
    quarter: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    from dataclasses import asdict
    from datetime import date, datetime, timedelta
    import calendar as cal
    from app.models.accounting_entry import AccountingEntry
    from app.services.tax import compute_tax_summary

    partnership = db.query(Partnership).filter(
        Partnership.accountant_id == current_user.id,
        Partnership.freelancer_id == freelancer_id,
        Partnership.status == "active",
    ).first()
    if not partnership:
        raise HTTPException(403, "Bu müşteriye erişim yetkiniz yok")

    today = date.today()
    y = year or today.year
    q = max(1, min(4, quarter or ((today.month - 1) // 3 + 1)))
    start_month = (q - 1) * 3 + 1
    end_month = start_month + 2
    _, last_day = cal.monthrange(y, end_month)
    since = date(y, start_month, 1)
    until = date(y, end_month, last_day) + timedelta(days=1)
    label = f"{y} Ç{q}"

    entries = (
        db.query(AccountingEntry)
        .join(Document, AccountingEntry.document_id == Document.id)
        .filter(
            Document.owner_id == freelancer_id,
            Document.is_deleted == False,
            AccountingEntry.entry_date >= since,
            AccountingEntry.entry_date < until,
        )
        .all()
    )
    freelancer = db.query(User).filter(User.id == freelancer_id).first()
    return asdict(compute_tax_summary(entries, label, user=freelancer))


class OcrUpdateRequest(BaseModel):
    company_name: str | None = None
    doc_number: str | None = None
    doc_date: str | None = None
    net_amount: float | None = None
    vat_rate: float | None = None
    stopaj_amount: float | None = None
    total_amount: float | None = None


@router.put("/documents/{document_id}/ocr")
def update_ocr(
    document_id: UUID,
    body: OcrUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    client_ids = _get_client_ids(current_user.id, db)
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.owner_id.in_(client_ids),
    ).first()
    if not doc:
        raise HTTPException(404, "Belge bulunamadı")
    ocr_data = dict(doc.ocr_data or {})
    for field, value in body.model_dump(exclude_none=True).items():
        ocr_data[field] = value
    doc.ocr_data = ocr_data
    db.commit()
    return {"ok": True}


@router.put("/entries/{entry_id}", response_model=AccountingEntryOut)
def update_entry(
    entry_id: UUID,
    body: EntryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    client_ids = _get_client_ids(current_user.id, db)
    entry = (
        db.query(AccountingEntry)
        .join(Document, AccountingEntry.document_id == Document.id)
        .filter(
            AccountingEntry.id == entry_id,
            Document.owner_id.in_(client_ids),
            AccountingEntry.status == "draft",
        )
        .first()
    )
    if not entry:
        raise HTTPException(404, "Fiş bulunamadı veya düzenlenemez")

    for field, value in body.model_dump(exclude_none=True).items():
        setattr(entry, field, value)

    db.commit()
    db.refresh(entry)
    return entry


# ---------------------------------------------------------------------------
# Manuel Fişler (Stopaj / Amortisman / Düzeltme)
# ---------------------------------------------------------------------------

@router.post("/manual-entries", response_model=list[ManualEntryOut], status_code=201)
def create_manual_entries(
    body: ManualEntryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    partnership = db.query(Partnership).filter(
        Partnership.accountant_id == current_user.id,
        Partnership.freelancer_id == body.freelancer_id,
        Partnership.status == "active",
    ).first()
    if not partnership:
        raise HTTPException(403, "Bu müşteriye erişim yetkiniz yok")

    created = []
    if body.entry_type == "amortisman" and body.total_months and body.total_months > 1:
        monthly_amount = round(body.amount / body.total_months, 2)
        y, m = int(body.period[:4]), int(body.period[5:7])
        for i in range(body.total_months):
            entry = ManualEntry(
                freelancer_id=body.freelancer_id,
                accountant_id=current_user.id,
                related_document_id=body.related_document_id,
                entry_type=body.entry_type,
                debit_account=body.debit_account,
                credit_account=body.credit_account,
                amount=monthly_amount,
                description=f"{body.description} ({i + 1}/{body.total_months})",
                period=f"{y}-{m:02d}",
                total_months=body.total_months,
                month_index=i + 1,
            )
            db.add(entry)
            created.append(entry)
            m += 1
            if m > 12:
                m = 1
                y += 1
    else:
        entry = ManualEntry(
            freelancer_id=body.freelancer_id,
            accountant_id=current_user.id,
            related_document_id=body.related_document_id,
            entry_type=body.entry_type,
            debit_account=body.debit_account,
            credit_account=body.credit_account,
            amount=body.amount,
            description=body.description,
            period=body.period,
        )
        db.add(entry)
        created.append(entry)

    db.commit()
    for e in created:
        db.refresh(e)
    return created


@router.get("/manual-entries", response_model=list[ManualEntryOut])
def list_manual_entries(
    freelancer_id: UUID | None = None,
    period: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    client_ids = _get_client_ids(current_user.id, db)
    if not client_ids:
        return []
    query = db.query(ManualEntry).filter(ManualEntry.freelancer_id.in_(client_ids))
    if freelancer_id:
        query = query.filter(ManualEntry.freelancer_id == freelancer_id)
    if period:
        query = query.filter(ManualEntry.period == period)
    return query.order_by(ManualEntry.created_at.desc()).all()


@router.delete("/manual-entries/{entry_id}", status_code=204)
def delete_manual_entry(
    entry_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    client_ids = _get_client_ids(current_user.id, db)
    entry = db.query(ManualEntry).filter(
        ManualEntry.id == entry_id,
        ManualEntry.accountant_id == current_user.id,
        ManualEntry.freelancer_id.in_(client_ids) if client_ids else False,
    ).first()
    if not entry:
        raise HTTPException(404, "Kayıt bulunamadı")
    db.delete(entry)
    db.commit()


# ---------------------------------------------------------------------------
# Mizan (Trial Balance)
# ---------------------------------------------------------------------------

@router.get("/mizan")
def mizan(
    year: int = Query(default=None),
    quarter: int = Query(default=None, ge=1, le=4),
    freelancer_id: UUID = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    from datetime import date as date_type
    today = date_type.today()
    y = year or today.year
    q = quarter or ((today.month - 1) // 3 + 1)
    start_month = (q - 1) * 3 + 1
    end_month = start_month + 2
    import calendar
    _, last_day = calendar.monthrange(y, end_month)
    period_start = date_type(y, start_month, 1)
    period_end   = date_type(y, end_month, last_day)

    client_ids = _get_client_ids(current_user.id, db)
    if not client_ids:
        return []
    if freelancer_id:
        if str(freelancer_id) not in [str(c) for c in client_ids]:
            raise HTTPException(403, "Bu müşteriye erişim yetkiniz yok")
        client_ids = [freelancer_id]

    entries = (
        db.query(AccountingEntry)
        .join(Document, AccountingEntry.document_id == Document.id)
        .filter(
            Document.owner_id.in_(client_ids),
            Document.is_deleted == False,
            AccountingEntry.status == "approved",
            AccountingEntry.entry_date >= period_start,
            AccountingEntry.entry_date <= period_end,
        )
        .all()
    )

    accounts: dict[str, dict] = {}

    for e in entries:
        code = e.account_code or "999"
        if code not in accounts:
            accounts[code] = {"account_code": code, "borc": 0.0, "alacak": 0.0}

        if e.entry_type == "expense":
            # Gider: hesap borçlanır
            accounts[code]["borc"] += (e.amount or 0)
            # KDV indirilecek (191)
            if (e.vat_amount or 0) > 0:
                if "191" not in accounts:
                    accounts["191"] = {"account_code": "191", "borc": 0.0, "alacak": 0.0}
                accounts["191"]["borc"] += (e.vat_amount or 0)
        else:
            # Gelir: 600 alacaklanır, stopaj ayrı
            accounts[code]["alacak"] += (e.amount or 0)
            # Hesaplanan KDV (391)
            if (e.vat_amount or 0) > 0:
                if "391" not in accounts:
                    accounts["391"] = {"account_code": "391", "borc": 0.0, "alacak": 0.0}
                accounts["391"]["alacak"] += (e.vat_amount or 0)
            # Stopaj (360)
            if (e.stopaj_amount or 0) > 0:
                if "360" not in accounts:
                    accounts["360"] = {"account_code": "360", "borc": 0.0, "alacak": 0.0}
                accounts["360"]["alacak"] += (e.stopaj_amount or 0)

    period_start_str = f"{y}-{start_month:02d}"
    period_end_str   = f"{y}-{end_month:02d}"
    manual_entries = db.query(ManualEntry).filter(
        ManualEntry.freelancer_id.in_(client_ids),
        ManualEntry.period >= period_start_str,
        ManualEntry.period <= period_end_str,
    ).all()

    for e in manual_entries:
        for side, acct in [("borc", e.debit_account), ("alacak", e.credit_account)]:
            if not acct:
                continue
            if acct not in accounts:
                accounts[acct] = {"account_code": acct, "borc": 0.0, "alacak": 0.0}
            accounts[acct][side] += e.amount

    rows = []
    for row in sorted(accounts.values(), key=lambda x: x["account_code"]):
        row["bakiye"] = round(row["alacak"] - row["borc"], 2)
        row["borc"]   = round(row["borc"], 2)
        row["alacak"] = round(row["alacak"], 2)
        rows.append(row)

    return {"period": f"{y} Ç{q}", "rows": rows}


# ---------------------------------------------------------------------------
# Excel Export
# ---------------------------------------------------------------------------

ACCOUNT_NAMES = {
    "102": "Bankalar", "120": "Alıcılar", "191": "İndirilecek KDV",
    "193": "Peşin Ödenen Vergiler", "255": "Demirbaşlar", "257": "Birikmiş Amortismanlar",
    "320": "Satıcılar", "360": "Ödenecek Vergi ve Fonlar", "391": "Hesaplanan KDV",
    "600": "Yurt İçi Satışlar", "740": "Hizmet Üretim Maliyeti",
    "770": "Genel Yönetim Giderleri",
}

GVK_CODES = {
    "gelir_belgesi": ("94/b-1", 0.20),
    "kira":          ("94/1",   0.20),
}

@router.get("/export")
def export_excel(
    year: int = Query(default=None),
    quarter: int = Query(default=None, ge=1, le=4),
    freelancer_id: UUID = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_accountant),
):
    from datetime import date as date_type
    import calendar
    today = date_type.today()
    y = year or today.year
    q = quarter or ((today.month - 1) // 3 + 1)
    start_month = (q - 1) * 3 + 1
    end_month = start_month + 2
    _, last_day = calendar.monthrange(y, end_month)
    period_start = date_type(y, start_month, 1)
    period_end   = date_type(y, end_month, last_day)

    client_ids = _get_client_ids(current_user.id, db)
    if freelancer_id:
        if str(freelancer_id) not in [str(c) for c in client_ids]:
            raise HTTPException(403, "Bu müşteriye erişim yetkiniz yok")
        client_ids = [freelancer_id]

    period_start_str = f"{y}-{start_month:02d}"
    period_end_str   = f"{y}-{end_month:02d}"

    entries = (
        db.query(AccountingEntry)
        .join(Document, AccountingEntry.document_id == Document.id)
        .filter(
            Document.owner_id.in_(client_ids) if client_ids else False,
            Document.is_deleted == False,
            AccountingEntry.status == "approved",
            AccountingEntry.entry_date >= period_start,
            AccountingEntry.entry_date <= period_end,
        )
        .options(joinedload(AccountingEntry.document).joinedload(Document.owner))
        .all()
    )

    manual_entries = db.query(ManualEntry).filter(
        ManualEntry.freelancer_id.in_(client_ids) if client_ids else False,
        ManualEntry.period >= period_start_str,
        ManualEntry.period <= period_end_str,
    ).options(joinedload(ManualEntry.related_document)).all()

    freelancer_label = ""
    if freelancer_id and client_ids:
        fl_user = db.query(User).filter(User.id == freelancer_id).first()
        if fl_user:
            freelancer_label = f"_{(fl_user.full_name or fl_user.email).replace(' ', '_')}"

    from app.services.tax import compute_tax_summary
    tax = compute_tax_summary(entries, f"{y} Ç{q}")

    income_entries  = [e for e in entries if e.entry_type == "income"]
    expense_entries = [e for e in entries if e.entry_type == "expense"]

    CAT_LABELS = {
        "gider_faturasi": "Gider Faturası", "gelir_belgesi": "Gelir Belgesi",
        "kira": "Kira", "ekipman": "Ekipman", "sozlesme": "Sözleşme", "diger": "Diğer",
    }
    ENTRY_TYPE_LABELS = {"stopaj": "Stopaj", "amortisman": "Amortisman", "manuel": "Manuel"}

    wb = Workbook()

    # ------------------------------------------------------------------
    # Sheet 1: Mizan
    # ------------------------------------------------------------------
    ws_mizan = wb.active
    ws_mizan.title = "Mizan"
    ws_mizan.append([f"Mizan — {y} Ç{q}"])
    ws_mizan.append([])
    ws_mizan.append(["Hesap Kodu", "Hesap Adı", "Borç (₺)", "Alacak (₺)", "Bakiye (₺)"])

    miz: dict[str, dict] = {}

    def _miz(code: str):
        if code not in miz:
            miz[code] = {"borc": 0.0, "alacak": 0.0}
        return miz[code]

    for e in entries:
        code = e.account_code or "999"
        if e.entry_type == "expense":
            _miz(code)["borc"] += (e.amount or 0)
            if (e.vat_amount or 0) > 0:
                _miz("191")["borc"] += (e.vat_amount or 0)
        else:
            _miz(code)["alacak"] += (e.amount or 0)
            if (e.vat_amount or 0) > 0:
                _miz("391")["alacak"] += (e.vat_amount or 0)
            if (e.stopaj_amount or 0) > 0:
                _miz("360")["alacak"] += (e.stopaj_amount or 0)
    for e in manual_entries:
        for side, acct in [("borc", e.debit_account), ("alacak", e.credit_account)]:
            if acct:
                _miz(acct)[side] += e.amount
    for code, vals in sorted(miz.items()):
        bakiye = round(vals["alacak"] - vals["borc"], 2)
        ws_mizan.append([code, ACCOUNT_NAMES.get(code, ""),
                         round(vals["borc"], 2), round(vals["alacak"], 2), bakiye])

    # ------------------------------------------------------------------
    # Sheet 2: Muavin (Logo muavin import formatı — çift satır borç/alacak)
    # ------------------------------------------------------------------
    ws_muavin = wb.create_sheet("Muavin")
    ws_muavin.append([f"Muavin Defteri — {y} Ç{q}"])
    ws_muavin.append([])
    ws_muavin.append(["Tarih", "Belge No", "Hesap Kodu", "Hesap Adı",
                      "Açıklama", "Borç (₺)", "Alacak (₺)", "Müşteri"])

    for e in sorted(entries, key=lambda x: x.entry_date or date_type(2000, 1, 1)):
        owner_email = e.document.owner.email if (e.document and e.document.owner) else ""
        d_str  = str(e.entry_date) if e.entry_date else ""
        doc_no = e.doc_number or ""
        desc   = e.supplier_name or ""

        if e.entry_type == "income":
            ws_muavin.append([d_str, doc_no, e.account_code or "600",
                              ACCOUNT_NAMES.get(e.account_code or "600", ""),
                              desc, 0, round(e.amount or 0, 2), owner_email])
            if (e.vat_amount or 0) > 0:
                ws_muavin.append([d_str, doc_no, "391", ACCOUNT_NAMES["391"],
                                  desc, 0, round(e.vat_amount, 2), owner_email])
            if (e.stopaj_amount or 0) > 0:
                ws_muavin.append([d_str, doc_no, "360", ACCOUNT_NAMES["360"],
                                  desc, 0, round(e.stopaj_amount, 2), owner_email])
            ws_muavin.append([d_str, doc_no, "120", ACCOUNT_NAMES["120"],
                              desc, round((e.amount or 0) + (e.vat_amount or 0), 2),
                              0, owner_email])
        else:
            ws_muavin.append([d_str, doc_no, e.account_code or "770",
                              ACCOUNT_NAMES.get(e.account_code or "770", ""),
                              desc, round(e.amount or 0, 2), 0, owner_email])
            if (e.vat_amount or 0) > 0:
                ws_muavin.append([d_str, doc_no, "191", ACCOUNT_NAMES["191"],
                                  desc, round(e.vat_amount, 2), 0, owner_email])
            ws_muavin.append([d_str, doc_no, "320", ACCOUNT_NAMES["320"],
                              desc, 0,
                              round((e.amount or 0) + (e.vat_amount or 0), 2),
                              owner_email])

    ws_muavin.append([])
    ws_muavin.append(["— Manuel Fişler —"])
    ws_muavin.append(["Dönem", "Tür", "Borç Hesabı", "Borç Hesabı Adı",
                      "Açıklama", "Borç (₺)", "Alacak Hesabı", "Alacak Hesabı Adı", "Alacak (₺)"])
    for e in manual_entries:
        ws_muavin.append([
            e.period, ENTRY_TYPE_LABELS.get(e.entry_type, e.entry_type),
            e.debit_account or "", ACCOUNT_NAMES.get(e.debit_account or "", ""),
            e.description, e.amount,
            e.credit_account or "", ACCOUNT_NAMES.get(e.credit_account or "", ""),
            e.amount,
        ])

    # ------------------------------------------------------------------
    # Sheet 3: KDV Detay (KDV Beyannamesi için — aylık)
    # ------------------------------------------------------------------
    ws_kdv = wb.create_sheet("KDV Detay")
    ws_kdv.append([f"KDV Detayı — {y} Ç{q}"])
    ws_kdv.append(["* KDV beyannamesi aylık verilir. Aylık özeti en altta bulabilirsiniz."])
    ws_kdv.append([])
    ws_kdv.append(["Ay", "Tarih", "Belge No", "Firma",
                   "Net Tutar (₺)", "KDV Oranı (%)", "KDV Tutarı (₺)", "Tür"])

    def _kdv_rows_for_entry(e, kdv_type_label: str) -> list[list]:
        """Bir entry için KDV Detay satır(lar)ı üretir.
        Çok oranlı belgede vat_breakdown'dan oran-bazlı satırlar açılır."""
        ay = e.entry_date.strftime("%Y-%m") if e.entry_date else ""
        base = [ay, str(e.entry_date or ""), e.doc_number or "", e.supplier_name or ""]
        breakdown = None
        if e.document and e.document.ocr_data:
            breakdown = e.document.ocr_data.get("vat_breakdown")
        # Breakdown ve tüm tutarlar dolu → oran başına ayrı satır
        if breakdown and all(b.get("amount") is not None for b in breakdown):
            rows = []
            for b in breakdown:
                rate = b.get("rate") or 0
                amt = round(b["amount"], 2)
                net = round(amt / rate, 2) if rate else 0
                rows.append(base + [net, round(rate * 100), amt, kdv_type_label])
            return rows
        # Tek satır; vat_rate None ama breakdown varsa "Çok oranlı" etiketi
        if e.vat_rate is None and breakdown:
            rate_label = "Çok oranlı"
        elif e.vat_rate:
            rate_label = round(e.vat_rate * 100)
        else:
            rate_label = ""
        return [base + [e.amount or 0, rate_label, round(e.vat_amount, 2), kdv_type_label]]

    for e in sorted(income_entries, key=lambda x: x.entry_date or date_type(2000, 1, 1)):
        if not (e.vat_amount or 0):
            continue
        for row in _kdv_rows_for_entry(e, "Satış KDV (391)"):
            ws_kdv.append(row)

    for e in sorted(expense_entries, key=lambda x: x.entry_date or date_type(2000, 1, 1)):
        if not (e.vat_amount or 0):
            continue
        for row in _kdv_rows_for_entry(e, "Alış KDV (191)"):
            ws_kdv.append(row)

    monthly_kdv: dict[str, dict] = {}
    for e in entries:
        if not (e.vat_amount or 0) or not e.entry_date:
            continue
        ay = e.entry_date.strftime("%Y-%m")
        if ay not in monthly_kdv:
            monthly_kdv[ay] = {"satis": 0.0, "alis": 0.0}
        if e.entry_type == "income":
            monthly_kdv[ay]["satis"] += (e.vat_amount or 0)
        else:
            monthly_kdv[ay]["alis"] += (e.vat_amount or 0)

    ws_kdv.append([])
    ws_kdv.append(["Aylık KDV Özeti"])
    ws_kdv.append(["Ay", "Satış KDV (₺)", "Alış KDV (₺)", "Net Ödenecek (₺)"])
    for ay in sorted(monthly_kdv):
        s = round(monthly_kdv[ay]["satis"], 2)
        a = round(monthly_kdv[ay]["alis"], 2)
        ws_kdv.append([ay, s, a, round(s - a, 2)])

    # ------------------------------------------------------------------
    # Sheet 4: Muhtasar (Muhtasar Beyannamesi — aylık stopaj detayı)
    # ------------------------------------------------------------------
    ws_muhtasar = wb.create_sheet("Muhtasar")
    ws_muhtasar.append([f"Muhtasar (Stopaj) — {y} Ç{q}"])
    ws_muhtasar.append(["* Muhtasar beyannamesi aylık verilir. Aylık özeti en altta bulabilirsiniz."])
    ws_muhtasar.append([])
    ws_muhtasar.append(["Ay", "Tarih", "Belge No", "Kesinti Yapılan Firma",
                        "VKN/TCKN", "Matrah (₺)", "GVK Maddesi", "Oran (%)", "Stopaj (₺)"])

    monthly_stopaj: dict[str, dict] = {}

    for e in sorted(income_entries, key=lambda x: x.entry_date or date_type(2000, 1, 1)):
        if not (e.stopaj_amount or 0):
            continue
        cat = e.document.doc_category if e.document else "gelir_belgesi"
        gvk_code, rate = GVK_CODES.get(cat, ("94/b-1", 0.20))
        ay = e.entry_date.strftime("%Y-%m") if e.entry_date else ""
        ocr = (e.document.ocr_data or {}) if e.document else {}
        # Gelir belgesinde stopajı kesen = alıcı firma → buyer_tax_no
        vkn = ocr.get("buyer_tax_no") or ocr.get("seller_tax_no") or ""
        ws_muhtasar.append([ay, str(e.entry_date or ""), e.doc_number or "",
                            e.supplier_name or "", vkn, e.amount or 0,
                            gvk_code, int(rate * 100), round(e.stopaj_amount, 2)])
        if ay:
            if ay not in monthly_stopaj:
                monthly_stopaj[ay] = {"matrah": 0.0, "stopaj": 0.0}
            monthly_stopaj[ay]["matrah"] += (e.amount or 0)
            monthly_stopaj[ay]["stopaj"] += (e.stopaj_amount or 0)

    for e in manual_entries:
        if e.entry_type != "stopaj":
            continue
        doc = e.related_document
        cat = doc.doc_category if doc else "kira"
        gvk_code, rate = GVK_CODES.get(cat, ("94/1", 0.20))
        matrah = round(e.amount / rate, 2) if rate else e.amount
        # Kira stopajında kiraya verenin VKN'si = seller_tax_no
        ocr = (doc.ocr_data or {}) if doc else {}
        vkn = ocr.get("seller_tax_no") or ocr.get("buyer_tax_no") or ""
        ws_muhtasar.append([e.period, "", "", e.description, vkn, matrah,
                            gvk_code, int(rate * 100), e.amount])
        if e.period not in monthly_stopaj:
            monthly_stopaj[e.period] = {"matrah": 0.0, "stopaj": 0.0}
        monthly_stopaj[e.period]["matrah"] += matrah
        monthly_stopaj[e.period]["stopaj"] += e.amount

    ws_muhtasar.append([])
    ws_muhtasar.append(["Aylık Stopaj Özeti"])
    ws_muhtasar.append(["Ay", "Toplam Matrah (₺)", "Toplam Stopaj (₺)"])
    for ay in sorted(monthly_stopaj):
        ws_muhtasar.append([ay,
                            round(monthly_stopaj[ay]["matrah"], 2),
                            round(monthly_stopaj[ay]["stopaj"], 2)])

    # ------------------------------------------------------------------
    # Sheet 5: Geçici Vergi (Geçici Vergi Beyannamesi için — çeyreklik)
    # ------------------------------------------------------------------
    ws_gecici = wb.create_sheet("Geçici Vergi")
    ws_gecici.append([f"Geçici Vergi Beyannamesi — {y} Ç{q}"])
    ws_gecici.append(["* Çeyreklik olarak beyan edilir."])
    ws_gecici.append([])
    ws_gecici.append(["Kalem", "Tutar (₺)"])
    ws_gecici.append(["Toplam Gelir",                      tax.income])
    ws_gecici.append(["Toplam Gider",                      tax.expense])
    ws_gecici.append(["Net Kazanç (Matrah)",               tax.net_income])
    ws_gecici.append([])
    ws_gecici.append(["Geçici Vergi Brüt (%25)",           tax.provisional_tax])
    ws_gecici.append(["Dönem Stopajı (Mahsup)",            -tax.stopaj_total])
    ws_gecici.append(["Ödenecek Geçici Vergi (Net)",       tax.provisional_tax_after_stopaj])
    ws_gecici.append([])
    ws_gecici.append(["Tahmini Yıllık Net Kazanç (4×)",   round(tax.net_income * 4, 2)])
    ws_gecici.append(["Tahmini Yıllık Gelir Vergisi",     round(tax.income_tax_estimate * 4, 2)])
    ws_gecici.append(["Çeyreklik Gelir Vergisi Karşılığı", tax.income_tax_estimate])

    # ------------------------------------------------------------------
    # Sheet 6: Gelir Özeti (Gelir Vergisi Beyannamesi için — yıllık)
    # ------------------------------------------------------------------
    ws_gelir = wb.create_sheet("Gelir Özeti")
    ws_gelir.append([f"Serbest Meslek Gelir/Gider Özeti — {y} Ç{q}"])
    ws_gelir.append(["* Gelir Vergisi Beyannamesi yıllıktır; muhasebeci 4 çeyreği birleştirir."])
    ws_gelir.append([])
    ws_gelir.append(["Tarih", "Belge No", "Firma", "Kategori", "Gelir (₺)", "Gider (₺)"])
    for e in sorted(entries, key=lambda x: x.entry_date or date_type(2000, 1, 1)):
        doc = e.document
        cat = CAT_LABELS.get(doc.doc_category or "", "") if doc else ""
        ws_gelir.append([
            str(e.entry_date or ""), e.doc_number or "", e.supplier_name or "", cat,
            round(e.amount or 0, 2) if e.entry_type == "income" else 0,
            round(e.amount or 0, 2) if e.entry_type == "expense" else 0,
        ])
    ws_gelir.append([])
    ws_gelir.append(["", "", "", "TOPLAM", round(tax.income, 2), round(tax.expense, 2)])
    ws_gelir.append(["", "", "", "NET KAZANÇ", "", round(tax.net_income, 2)])

    # ------------------------------------------------------------------
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    filename = f"arti_{y}_Q{q}{freelancer_label}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
