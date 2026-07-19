from datetime import date
from sqlalchemy.orm import Session
from app.models.accounting_entry import AccountingEntry

# Türkiye tekdüzen hesap planı
ACCOUNT_MAP = {
    "gelir_belgesi":  "600",  # Yurt İçi Satışlar
    "gider_faturasi": "320",  # Satıcılar (alınan fatura)
    "kira":           "770",  # Genel Yönetim Giderleri
    "ekipman":        "255",  # Demirbaşlar (sabit kıymet)
    "sozlesme":       "740",  # Hizmet Üretim Maliyeti
    "diger":          "770",  # Genel Yönetim Giderleri (varsayılan)
}

STOPAJ_RATE = 0.20  # GVK 94/b-1 — serbest meslek stopajı


def create_draft_entry(document_id, ocr_data: dict, db: Session, doc_category: str = "diger", risk_flags: list | None = None) -> AccountingEntry:
    entry_type = "income" if doc_category == "gelir_belgesi" else "expense"
    account_code = ACCOUNT_MAP.get(doc_category, "770")

    doc_date_str = ocr_data.get("doc_date")
    try:
        entry_date = date.fromisoformat(doc_date_str) if doc_date_str else date.today()
    except ValueError:
        entry_date = date.today()

    # Fişlerde net_amount olmaz, total_amount KDV dahil nihai tutardır
    net = ocr_data.get("net_amount") or ocr_data.get("total_amount") or 0
    stopaj_missing = risk_flags and "stopaj_missing" in risk_flags
    ocr_stopaj = ocr_data.get("stopaj_amount")
    if ocr_stopaj:
        stopaj = ocr_stopaj
    elif entry_type == "income" and net and not stopaj_missing:
        stopaj = round(net * STOPAJ_RATE, 2)
    else:
        stopaj = None

    # Çok oranlı belgelerde vat_rate liste gelir; Float kolona None yazılır,
    # oran-tutar kırılımı Document.ocr_data.vat_breakdown'da saklı kalır
    _vat_rate_raw = ocr_data.get("vat_rate")
    entry_vat_rate = None if isinstance(_vat_rate_raw, list) else (_vat_rate_raw if _vat_rate_raw is not None else 0)

    entry = AccountingEntry(
        document_id=document_id,
        entry_type=entry_type,
        account_code=account_code,
        amount=net,
        vat_amount=ocr_data.get("vat_amount", 0),
        vat_rate=entry_vat_rate,
        stopaj_amount=stopaj,
        supplier_name=ocr_data.get("company_name"),
        doc_number=ocr_data.get("doc_number"),
        entry_date=entry_date,
        status="draft",
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
