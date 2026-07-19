from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.document import Document
from app.models.message import Message
from app.models.notification import Notification
from app.models.partnership import Partnership
from app.models.user import User

router = APIRouter(prefix="/messages", tags=["messages"])


class MessageIn(BaseModel):
    content: str
    document_id: UUID | None = None
    partnership_id: UUID | None = None  # muhasebeci hangi müşteriyle konuşuyor


class MessageOut(BaseModel):
    id: UUID
    document_id: UUID | None
    partnership_id: UUID | None
    sender_id: UUID
    sender_email: str
    sender_name: str | None
    content: str
    is_read: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationSummary(BaseModel):
    partnership_id: UUID
    other_name: str | None
    other_email: str
    last_message: str | None
    last_message_at: datetime | None
    unread_count: int


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------

def _active_partnership(user: User, db: Session) -> Partnership:
    """Kullanıcının aktif ortaklığını döner; yoksa 403."""
    if user.role == "freelancer":
        p = db.query(Partnership).filter(
            Partnership.freelancer_id == user.id, Partnership.status == "active"
        ).first()
    else:
        p = db.query(Partnership).filter(
            Partnership.accountant_id == user.id, Partnership.status == "active"
        ).first()
    if not p:
        raise HTTPException(403, "Aktif bir eşleşmeniz yok")
    return p


def _can_access_document(document_id: UUID, user: User, db: Session) -> Document:
    doc = db.query(Document).filter(Document.id == document_id, Document.is_deleted == False).first()
    if not doc:
        raise HTTPException(404, "Belge bulunamadı")
    if doc.owner_id == user.id:
        return doc
    if user.role == "accountant":
        p = db.query(Partnership).filter(
            Partnership.accountant_id == user.id,
            Partnership.freelancer_id == doc.owner_id,
            Partnership.status == "active",
        ).first()
        if p:
            return doc
    raise HTTPException(403, "Bu belgeye erişim yetkiniz yok")


def _other_user_id(partnership: Partnership, current_user_id) -> UUID:
    if partnership.freelancer_id == current_user_id:
        return partnership.accountant_id
    return partnership.freelancer_id


def _serialize(msg: Message, sender: User) -> MessageOut:
    return MessageOut(
        id=msg.id,
        document_id=msg.document_id,
        partnership_id=msg.partnership_id,
        sender_id=msg.sender_id,
        sender_email=sender.email,
        sender_name=sender.full_name,
        content=msg.content,
        is_read=msg.is_read,
        created_at=msg.created_at,
    )


# ---------------------------------------------------------------------------
# Sohbet Listesi (muhasebeci için)
# ---------------------------------------------------------------------------

@router.get("/conversations", response_model=list[ConversationSummary])
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Muhasebeciinin tüm müşterileriyle sohbet özeti."""
    if current_user.role == "freelancer":
        raise HTTPException(403, "Yalnızca muhasebeciler kullanabilir")

    partnerships = (
        db.query(Partnership)
        .filter(Partnership.accountant_id == current_user.id, Partnership.status == "active")
        .options(joinedload(Partnership.freelancer))
        .all()
    )

    result = []
    for p in partnerships:
        last_msg = (
            db.query(Message)
            .filter(Message.partnership_id == p.id, Message.document_id == None)
            .order_by(Message.created_at.desc())
            .first()
        )
        unread = db.query(Message).filter(
            Message.partnership_id == p.id,
            Message.document_id == None,
            Message.sender_id != current_user.id,
            Message.is_read == False,
        ).count()
        result.append(ConversationSummary(
            partnership_id=p.id,
            other_name=p.freelancer.full_name,
            other_email=p.freelancer.email,
            last_message=last_msg.content if last_msg else None,
            last_message_at=last_msg.created_at if last_msg else None,
            unread_count=unread,
        ))

    result.sort(key=lambda x: x.last_message_at or datetime.min, reverse=True)
    return result


# ---------------------------------------------------------------------------
# Genel Sohbet
# ---------------------------------------------------------------------------

@router.get("/general", response_model=list[MessageOut])
def get_general_messages(
    partnership_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if partnership_id:
        p = db.query(Partnership).filter(
            Partnership.id == partnership_id,
            Partnership.status == "active",
        ).filter(
            (Partnership.accountant_id == current_user.id) |
            (Partnership.freelancer_id == current_user.id)
        ).first()
        if not p:
            raise HTTPException(403, "Bu sohbete erişim yetkiniz yok")
    else:
        p = _active_partnership(current_user, db)

    db.query(Message).filter(
        Message.partnership_id == p.id,
        Message.document_id == None,
        Message.sender_id != current_user.id,
        Message.is_read == False,
    ).update({"is_read": True})
    db.commit()

    messages = (
        db.query(Message)
        .filter(Message.partnership_id == p.id, Message.document_id == None)
        .order_by(Message.created_at.asc())
        .all()
    )
    return [_serialize(m, m.sender) for m in messages]


@router.get("/unread-count")
def unread_count(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        if current_user.role == "accountant":
            # Tüm müşterilerden gelen okunmamış
            partnerships = db.query(Partnership).filter(
                Partnership.accountant_id == current_user.id, Partnership.status == "active"
            ).all()
            p_ids = [p.id for p in partnerships]
            count = db.query(Message).filter(
                Message.partnership_id.in_(p_ids),
                Message.document_id == None,
                Message.sender_id != current_user.id,
                Message.is_read == False,
            ).count() if p_ids else 0
        else:
            p = _active_partnership(current_user, db)
            count = db.query(Message).filter(
                Message.partnership_id == p.id,
                Message.document_id == None,
                Message.sender_id != current_user.id,
                Message.is_read == False,
            ).count()
    except HTTPException:
        count = 0
    return {"count": count}


# ---------------------------------------------------------------------------
# Belgeye Bağlı Mesajlar
# ---------------------------------------------------------------------------

@router.get("/{document_id}", response_model=list[MessageOut])
def get_messages(
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _can_access_document(document_id, current_user, db)
    messages = (
        db.query(Message)
        .filter(Message.document_id == document_id)
        .order_by(Message.created_at.asc())
        .all()
    )
    return [_serialize(m, m.sender) for m in messages]


# ---------------------------------------------------------------------------
# Mesaj Gönder
# ---------------------------------------------------------------------------

@router.post("", response_model=MessageOut, status_code=201)
def send_message(
    body: MessageIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not body.content.strip():
        raise HTTPException(400, "Mesaj boş olamaz")

    if body.partnership_id:
        partnership = db.query(Partnership).filter(
            Partnership.id == body.partnership_id,
            Partnership.status == "active",
        ).filter(
            (Partnership.accountant_id == current_user.id) |
            (Partnership.freelancer_id == current_user.id)
        ).first()
        if not partnership:
            raise HTTPException(403, "Bu sohbete erişim yetkiniz yok")
    else:
        partnership = _active_partnership(current_user, db)

    notify_user_id = _other_user_id(partnership, current_user.id)

    if body.document_id:
        # Belgeye bağlı mesaj
        _can_access_document(body.document_id, current_user, db)
        msg = Message(
            document_id=body.document_id,
            partnership_id=partnership.id,
            sender_id=current_user.id,
            content=body.content.strip(),
        )
        notif_msg = f"{current_user.full_name or current_user.email} bir belge hakkında yorum gönderdi"
    else:
        # Genel sohbet
        msg = Message(
            document_id=None,
            partnership_id=partnership.id,
            sender_id=current_user.id,
            content=body.content.strip(),
        )
        notif_msg = f"{current_user.full_name or current_user.email} size mesaj gönderdi"

    db.add(msg)

    notif = Notification(
        user_id=notify_user_id,
        type="new_message",
        message=notif_msg,
        document_id=body.document_id,
    )
    db.add(notif)
    db.commit()
    db.refresh(msg)

    return _serialize(msg, current_user)
