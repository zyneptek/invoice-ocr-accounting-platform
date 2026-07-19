import io
import zipfile
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.core.deps import get_current_user, require_freelancer
from app.models.document import Document
from app.models.message import Message
from app.models.partnership import Partnership
from app.models.user import User
from app.services.accounting import create_draft_entry
from app.services.ocr import extract_from_document
from app.services.risk import detect_risks
from app.services.categorize import classify_document
from app.services.storage import delete_file, get_signed_url, upload_file

router = APIRouter(prefix="/documents", tags=["documents"])

ALLOWED_TYPES = {"application/pdf", "image/png", "image/jpeg", "image/jpg", "application/xml", "text/xml"}
ZIP_TYPES = {"application/zip", "application/x-zip-compressed", "application/octet-stream"}
EXT_TO_MIME = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "xml": "application/xml",
}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
MAX_BATCH = 20


class DocumentOut(BaseModel):
    id: UUID
    file_name: str
    file_type: str
    status: str
    confidence_score: float | None
    risk_flags: list | None
    created_at: datetime

    model_config = {"from_attributes": True}


class DocumentDetail(DocumentOut):
    signed_url: str
    ocr_data: dict | None


def _run_ocr(document_id, file_bytes: bytes, content_type: str, owner_id) -> None:
    """Background task: OCR çalıştır, risk tespiti yap, taslak fiş oluştur."""
    import logging
    log = logging.getLogger("ocr")
    db = SessionLocal()
    try:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            return

        owner = db.query(User).filter(User.id == owner_id).first()
        user_invoice_name = owner.invoice_name if owner else None
        user_tax_number = owner.tax_number if owner else None

        ocr_data = extract_from_document(file_bytes, content_type)
        # Kategoriyi risklerden ÖNCE belirle — risk kontrolleri kategoriye göre dallanır
        doc_category = classify_document(
            ocr_data, ocr_data.get("raw_text", ""),
            user_invoice_name=user_invoice_name,
            user_tax_number=user_tax_number,
        )
        risk_flags = detect_risks(
            ocr_data, owner_id, db, doc_category,
            user_invoice_name=user_invoice_name,
            user_tax_number=user_tax_number,
        )

        doc.ocr_data = ocr_data
        doc.confidence_score = ocr_data.get("confidence")
        doc.risk_flags = risk_flags
        doc.doc_category = doc_category
        doc.status = "processed"
        db.commit()

        create_draft_entry(document_id, ocr_data, db, doc_category, risk_flags=risk_flags)
    except Exception:
        log.exception("OCR task başarısız: document_id=%s", document_id)
    finally:
        db.close()


def _require_active_partnership(user: User, db: Session) -> None:
    """Freelancer'ın aktif eşleşmesi yoksa 403 fırlatır."""
    partnership = (
        db.query(Partnership)
        .filter(Partnership.freelancer_id == user.id, Partnership.status == "active")
        .first()
    )
    if not partnership:
        raise HTTPException(403, "Belge yüklemek için aktif bir muhasebeci eşleşmeniz olmalı")


@router.post("/upload", response_model=list[DocumentOut], status_code=201)
async def upload_documents(
    files: list[UploadFile] = File(...),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_freelancer),
):
    _require_active_partnership(current_user, db)

    # ZIP dosyalarını aç, tek tek dosyalara dönüştür
    expanded: list[tuple[str, bytes, str]] = []
    for file in files:
        is_zip = (file.content_type in ZIP_TYPES) or (file.filename or "").lower().endswith(".zip")
        file_bytes = await file.read()
        if is_zip:
            try:
                with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
                    for name in zf.namelist():
                        basename = name.split("/")[-1]
                        if (name.endswith("/")
                                or basename.startswith(".")
                                or "__MACOSX" in name):
                            continue
                        ext = basename.rsplit(".", 1)[-1].lower() if "." in basename else ""
                        if ext not in EXT_TO_MIME:
                            continue
                        expanded.append((basename, zf.read(name), EXT_TO_MIME[ext]))
            except zipfile.BadZipFile:
                raise HTTPException(400, f"{file.filename}: geçersiz ZIP dosyası")
        else:
            ct = file.content_type or ""
            if ct == "image/jpg":
                ct = "image/jpeg"
            expanded.append((file.filename or "dosya", file_bytes, ct))

    if not expanded:
        raise HTTPException(400, "Yüklenecek geçerli dosya bulunamadı (PDF, PNG, JPG desteklenir)")
    if len(expanded) > MAX_BATCH:
        raise HTTPException(400, f"Tek seferde en fazla {MAX_BATCH} dosya yüklenebilir (ZIP içindekiler dahil)")

    created = []
    for filename, file_bytes, content_type in expanded:
        if content_type not in ALLOWED_TYPES:
            raise HTTPException(400, f"{filename}: yalnızca PDF, PNG, JPG veya XML yüklenebilir")
        if len(file_bytes) > MAX_FILE_SIZE:
            raise HTTPException(400, f"{filename}: dosya boyutu 10 MB'ı aşıyor")

        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
        storage_path = upload_file(file_bytes, filename, content_type)

        doc = Document(
            owner_id=current_user.id,
            file_url=storage_path,
            file_name=filename,
            file_type=ext,
            status="uploaded",
        )
        db.add(doc)
        created.append((doc, file_bytes, content_type))

    db.commit()
    result = []
    for doc, file_bytes, content_type in created:
        db.refresh(doc)
        background_tasks.add_task(_run_ocr, doc.id, file_bytes, content_type, current_user.id)
        result.append(doc)

    return result


@router.get("", response_model=list[DocumentOut])
def list_documents(
    status: str | None = None,
    month: str | None = None,   # "YYYY-MM"
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Document).filter(
        Document.owner_id == current_user.id,
        Document.is_deleted == False,
    )
    if status:
        query = query.filter(Document.status == status)
    if month:
        try:
            from sqlalchemy import or_
            import calendar as _cal
            from datetime import datetime as _dt
            y, m = int(month[:4]), int(month[5:7])
            prefix = f"{y}-{m:02d}"
            since = _dt(y, m, 1)
            _, last = _cal.monthrange(y, m)
            until = _dt(y, m, last, 23, 59, 59)
            # doc_date varsa belge tarihine, yoksa yükleme tarihine göre filtrele
            query = query.filter(or_(
                Document.ocr_data["doc_date"].astext.startswith(prefix),
                Document.created_at.between(since, until),
            ))
        except (ValueError, IndexError):
            pass
    return query.order_by(Document.created_at.desc()).offset(skip).limit(limit).all()


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document(
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.owner_id == current_user.id,
        Document.is_deleted == False,
    ).first()
    if not doc:
        raise HTTPException(404, "Belge bulunamadı")

    signed_url = get_signed_url(doc.file_url)
    return DocumentDetail(
        id=doc.id,
        file_name=doc.file_name,
        file_type=doc.file_type,
        status=doc.status,
        confidence_score=doc.confidence_score,
        risk_flags=doc.risk_flags,
        created_at=doc.created_at,
        signed_url=signed_url,
        ocr_data=doc.ocr_data,
    )


@router.post("/{document_id}/reupload", response_model=DocumentOut, status_code=201)
async def reupload_document(
    document_id: UUID,
    file: UploadFile = File(...),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_freelancer),
):
    from app.models.notification import Notification

    old_doc = db.query(Document).filter(
        Document.id == document_id,
        Document.owner_id == current_user.id,
        Document.is_deleted == False,
    ).first()
    if not old_doc:
        raise HTTPException(404, "Belge bulunamadı")
    # Onaylanmış belgeler değiştirilemez; reddedilen her zaman değiştirilebilir;
    # diğer durumlarda yalnızca riskli belgeler yeniden yüklenebilir.
    risky = bool(old_doc.risk_flags)
    if old_doc.status == "approved" or (old_doc.status not in ("rejected",) and not risky):
        raise HTTPException(400, "Bu belge için yeni versiyon yüklenemez")

    file_bytes = await file.read()
    ct = file.content_type or ""
    if ct == "image/jpg":
        ct = "image/jpeg"
    if ct not in ALLOWED_TYPES:
        raise HTTPException(400, "Yalnızca PDF, PNG veya JPG yüklenebilir")
    if len(file_bytes) > MAX_FILE_SIZE:
        raise HTTPException(400, "Dosya boyutu 10 MB'ı aşıyor")

    filename = file.filename or old_doc.file_name
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    storage_path = upload_file(file_bytes, filename, ct)

    new_doc = Document(
        owner_id=current_user.id,
        file_url=storage_path,
        file_name=filename,
        file_type=ext,
        status="uploaded",
    )
    db.add(new_doc)
    old_doc.is_deleted = True
    db.commit()
    db.refresh(new_doc)

    partnership = db.query(Partnership).filter(
        Partnership.freelancer_id == current_user.id,
        Partnership.status == "active",
    ).first()

    if partnership:
        # Eski belgeden geçmiş mesajlarını yeni belgeye kopyala
        old_messages = (
            db.query(Message)
            .filter(Message.document_id == old_doc.id)
            .order_by(Message.created_at.asc())
            .all()
        )
        if old_messages:
            db.add(Message(
                document_id=new_doc.id,
                partnership_id=partnership.id,
                sender_id=current_user.id,
                content=f"↩ Önceki reddedilen belge ({old_doc.file_name}) geçmişi:",
            ))
            for msg in old_messages:
                db.add(Message(
                    document_id=new_doc.id,
                    partnership_id=partnership.id,
                    sender_id=msg.sender_id,
                    content=msg.content,
                    created_at=msg.created_at,
                ))

        db.add(Notification(
            user_id=partnership.accountant_id,
            type="document_reuploaded",
            message=f'"{current_user.full_name or current_user.email}" kullanıcısı reddedilen "{old_doc.file_name}" belgesi için yeni versiyon yükledi.',
            document_id=new_doc.id,
        ))
        db.commit()

    background_tasks.add_task(_run_ocr, new_doc.id, file_bytes, ct, current_user.id)
    return new_doc


@router.delete("/{document_id}", status_code=204)
def delete_document(
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_freelancer),
):
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.owner_id == current_user.id,
        Document.is_deleted == False,
    ).first()
    if not doc:
        raise HTTPException(404, "Belge bulunamadı")
    if doc.status == "approved":
        raise HTTPException(400, "Onaylanmış belgeler silinemez")

    try:
        delete_file(doc.file_url)
    except Exception:
        pass
    doc.is_deleted = True
    db.commit()
