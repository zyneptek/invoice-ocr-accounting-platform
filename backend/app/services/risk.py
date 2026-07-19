import re
import unicodedata
from datetime import date, timedelta
from sqlalchemy.orm import Session
from app.models.document import Document


OCR_CONFIDENCE_THRESHOLD = 0.70
IRRELEVANT_CONFIDENCE_MIN = 0.60
AMOUNT_ANOMALY_MULTIPLIER = 3.0
OLD_DOCUMENT_YEARS = 2
STOPAJ_RATE = 0.20
QUARTERLY_SPIKE_MULTIPLIER = 2.0


def detect_risks(
    ocr_data: dict,
    owner_id,
    db: Session,
    doc_category: str = "diger",
    user_invoice_name: str | None = None,
    user_tax_number: str | None = None,
) -> list[str]:
    flags = []

    flags += _check_irrelevant_document(ocr_data)
    flags += _check_duplicate(ocr_data, owner_id, db)
    flags += _check_low_confidence(ocr_data)
    flags += _check_amount_anomaly(ocr_data, owner_id, db)
    flags += _check_old_date(ocr_data)
    flags += _check_vat_mismatch(ocr_data)
    # TEST MODU: Kimlik eşleştirmesi gerçek belgeler için geçici devre dışı
    # flags += _check_wrong_recipient(ocr_data, user_invoice_name, user_tax_number)

    # Gelir belgelerine özel kontroller
    flags += _check_smm_stopaj(ocr_data, doc_category)
    flags += _check_income_sequence(ocr_data, owner_id, db, doc_category)
    flags += _check_quarterly_income_spike(ocr_data, owner_id, db, doc_category)

    return flags


# ---------------------------------------------------------------------------
# Mevcut kontroller (genel)
# ---------------------------------------------------------------------------

def _check_duplicate(ocr_data: dict, owner_id, db: Session) -> list[str]:
    doc_number = ocr_data.get("doc_number")
    total = ocr_data.get("total_amount")
    doc_date = ocr_data.get("doc_date")
    if not (doc_number and total and doc_date):
        return []
    existing = (
        db.query(Document)
        .filter(
            Document.owner_id == owner_id,
            Document.is_deleted == False,
            Document.ocr_data["doc_number"].astext == doc_number,
            Document.ocr_data["doc_date"].astext == doc_date,
        )
        .first()
    )
    return ["duplicate"] if existing else []


_RECEIPT_SIGNALS = re.compile(
    r"\b(fiş\s*no|kasa\s*fişi?|satış\s*fişi?|pos\s*fişi?|kasa\s*no|pos\b|terminal\s*no)\b",
    re.IGNORECASE,
)


def _is_receipt(ocr_data: dict) -> bool:
    """raw_text'te POS/kasa fişi yapısal sinyali varsa True döner."""
    return bool(_RECEIPT_SIGNALS.search(ocr_data.get("raw_text") or ""))


def _check_irrelevant_document(ocr_data: dict) -> list[str]:
    confidence = ocr_data.get("confidence", 0.0)
    if confidence < IRRELEVANT_CONFIDENCE_MIN:
        return []
    if _is_receipt(ocr_data):
        # Fişlerde net_amount ve doc_number olmayabilir; sadece total_amount yoksa alakasız say
        return [] if ocr_data.get("total_amount") else ["irrelevant_document"]
    key_fields = ["doc_number", "net_amount", "total_amount"]
    missing = sum(1 for f in key_fields if not ocr_data.get(f))
    return ["irrelevant_document"] if missing >= 2 else []


def _check_low_confidence(ocr_data: dict) -> list[str]:
    confidence = ocr_data.get("confidence", 1.0)
    return ["low_confidence"] if confidence < OCR_CONFIDENCE_THRESHOLD else []


def _check_amount_anomaly(ocr_data: dict, owner_id, db: Session) -> list[str]:
    total = ocr_data.get("total_amount") or 0
    cutoff = date.today() - timedelta(days=90)
    recent_docs = (
        db.query(Document)
        .filter(
            Document.owner_id == owner_id,
            Document.is_deleted == False,
            Document.ocr_data.isnot(None),
            Document.created_at >= cutoff,
        )
        .all()
    )
    amounts = [
        d.ocr_data.get("total_amount", 0)
        for d in recent_docs
        if d.ocr_data and d.ocr_data.get("total_amount")
    ]
    if not amounts:
        return []
    avg = sum(amounts) / len(amounts)
    return ["amount_anomaly"] if avg > 0 and total > avg * AMOUNT_ANOMALY_MULTIPLIER else []


def _check_old_date(ocr_data: dict) -> list[str]:
    doc_date_str = ocr_data.get("doc_date")
    if not doc_date_str:
        return []
    try:
        doc_date = date.fromisoformat(doc_date_str)
        threshold = date.today() - timedelta(days=365 * OLD_DOCUMENT_YEARS)
        return ["old_document"] if doc_date < threshold else []
    except ValueError:
        return []


def _check_vat_mismatch(ocr_data: dict) -> list[str]:
    net = ocr_data.get("net_amount")
    vat_rate = ocr_data.get("vat_rate")
    vat_amount = ocr_data.get("vat_amount")
    if vat_amount is None:
        return []

    # Çok oranlı: vat_breakdown'daki bireysel tutarların toplamı = vat_amount mi?
    if isinstance(vat_rate, list):
        breakdown = ocr_data.get("vat_breakdown")
        if not breakdown:
            return []
        amounts = [b.get("amount") for b in breakdown]
        if any(a is None for a in amounts):
            return []  # Bireysel tutarlar belgede yoksa doğrulanamaz
        expected_total = round(sum(amounts), 2)
        return ["vat_mismatch"] if abs(expected_total - vat_amount) > 0.02 else []

    # Tek oranlı: net × oran ≈ vat_amount mi?
    if not (net and vat_rate):
        return []
    expected_vat = round(net * vat_rate, 2)
    return ["vat_mismatch"] if abs(expected_vat - vat_amount) > 0.02 else []


def _normalize_name(text: str) -> str:
    """Türkçe karakterleri ASCII karşılıklarına dönüştürür (ç→c, ş→s, vb.)."""
    tr_map = str.maketrans("çşğıöüÇŞĞİÖÜ", "csgiouCSGIOU")
    normalized = text.translate(tr_map)
    return unicodedata.normalize("NFKD", normalized).encode("ascii", "ignore").decode("ascii").lower()


def _check_wrong_recipient(
    ocr_data: dict,
    user_invoice_name: str | None,
    user_tax_number: str | None,
) -> list[str]:
    """
    Belgede geçen isim/vergi no kullanıcınkiyle eşleşmiyorsa flag koyar.
    Sadece OCR'dan en az bir isim alanı çıkarılmışsa çalışır.
    İsim karşılaştırması Türkçe↔ASCII toleranslıdır (ç=c, ş=s, vb.).
    """
    if not (user_invoice_name or user_tax_number):
        return []

    seller = (ocr_data.get("seller_name") or "").lower()
    buyer = (ocr_data.get("buyer_name") or "").lower()
    seller_tax = (ocr_data.get("seller_tax_no") or "").lower()
    buyer_tax = (ocr_data.get("buyer_tax_no") or "").lower()
    company = (ocr_data.get("company_name") or "").lower()

    # OCR herhangi bir isim çıkaramadıysa kontrol etme
    if not any([seller, buyer, company]):
        return []

    name = (user_invoice_name or "").lower().strip()
    tax = (user_tax_number or "").lower().strip()
    name_ascii = _normalize_name(name)

    def _match(user_val: str, user_val_ascii: str, field: str) -> bool:
        if not (user_val and field):
            return False
        field_ascii = _normalize_name(field)
        return (
            user_val in field or field in user_val
            or user_val_ascii in field_ascii or field_ascii in user_val_ascii
        )

    name_found = any(_match(name, name_ascii, f) for f in [seller, buyer, company] if f)
    tax_found = tax and (tax in seller_tax or tax in buyer_tax)

    return [] if (name_found or tax_found) else ["wrong_recipient"]


# ---------------------------------------------------------------------------
# Gelir belgelerine özel kontroller
# ---------------------------------------------------------------------------

def _check_smm_stopaj(ocr_data: dict, doc_category: str) -> list[str]:
    """
    Gelir belgesinde (SMM) stopaj kesintisi yapılmamışsa flag koyar.
    Beklenen tahsilat: net × (1 - 0.20) + KDV
    Eğer total_amount ≈ net + KDV ise stopaj gösterilmemiş demektir.
    """
    if doc_category != "gelir_belgesi":
        return []
    net = ocr_data.get("net_amount")
    vat = ocr_data.get("vat_amount") or 0
    total = ocr_data.get("total_amount")
    if not (net and total):
        return []

    expected_without = round(net + vat, 2)
    expected_with = round(net * (1 - STOPAJ_RATE) + vat, 2)
    diff_without = abs(total - expected_without)
    diff_with = abs(total - expected_with)
    tolerance = net * 0.05  # %5 tolerans

    # Toplam, stopajsız beklentiye yakın VE stopajlı beklentiden uzaksa → uyarı
    if diff_without < tolerance and diff_without < diff_with:
        return ["stopaj_missing"]
    return []


def _check_income_sequence(ocr_data: dict, owner_id, db: Session, doc_category: str) -> list[str]:
    """
    SMM seri numaralarında boşluk varsa flag koyar.
    Örn: SMM-2025-0034 yüklendi, 0033 sistemde yoksa → smm_sequence_gap.
    """
    if doc_category != "gelir_belgesi":
        return []
    doc_number = ocr_data.get("doc_number") or ""
    nums = re.findall(r"\d+", doc_number)
    if not nums:
        return []
    current_num = int(nums[-1])
    if current_num <= 1:
        return []

    income_docs = (
        db.query(Document)
        .filter(
            Document.owner_id == owner_id,
            Document.is_deleted == False,
            Document.doc_category == "gelir_belgesi",
            Document.ocr_data.isnot(None),
        )
        .all()
    )
    existing_nums = set()
    for d in income_docs:
        if d.ocr_data and d.ocr_data.get("doc_number"):
            n = re.findall(r"\d+", d.ocr_data["doc_number"])
            if n:
                existing_nums.add(int(n[-1]))

    # Sistemde hiç gelir belgesi yoksa baseline yok, flag atma
    if not existing_nums:
        return []
    # Var olan en büyük numaradan daha büyük bir numara yükleniyor ve arada boşluk varsa flag
    if current_num > max(existing_nums) and (current_num - 1) not in existing_nums:
        return ["smm_sequence_gap"]
    return []


def _check_quarterly_income_spike(ocr_data: dict, owner_id, db: Session, doc_category: str) -> list[str]:
    """
    Cari çeyrekteki gelir toplamı önceki çeyreğin 2 katını aşarsa
    geçici vergi yükü uyarısı verir.
    """
    if doc_category != "gelir_belgesi":
        return []
    total = ocr_data.get("total_amount") or 0
    if not total:
        return []

    today = date.today()
    q_month = ((today.month - 1) // 3) * 3 + 1
    quarter_start = date(today.year, q_month, 1)
    prev_end = quarter_start - timedelta(days=1)
    prev_q_month = ((prev_end.month - 1) // 3) * 3 + 1
    prev_start = date(prev_end.year, prev_q_month, 1)

    def quarter_income(from_dt, to_dt):
        docs = (
            db.query(Document)
            .filter(
                Document.owner_id == owner_id,
                Document.is_deleted == False,
                Document.doc_category == "gelir_belgesi",
                Document.created_at >= from_dt,
                Document.created_at < to_dt,
                Document.ocr_data.isnot(None),
            )
            .all()
        )
        return sum(d.ocr_data.get("total_amount", 0) for d in docs if d.ocr_data)

    current_income = quarter_income(quarter_start, today) + total
    prev_income = quarter_income(prev_start, quarter_start)

    if prev_income > 0 and current_income > prev_income * QUARTERLY_SPIKE_MULTIPLIER:
        return ["quarterly_income_spike"]
    return []
