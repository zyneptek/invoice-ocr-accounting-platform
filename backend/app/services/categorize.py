"""
Belge kategorisi tahmini — keyword tabanlı sınıflandırıcı.

Kategoriler:
  gelir_belgesi  — freelancer'ın düzenlediği SMM veya fatura
  gider_faturasi — alınan fatura / gider belgesi (varsayılan iki-taraflı belge)
  kira           — kira sözleşmesi veya kira ödemesi
  ekipman        — demirbaş / ekipman alımı
  sozlesme       — hizmet/iş sözleşmesi (kira değil)
  diger          — hiçbir kurala uymayan (tutar bile içermeyen serbest belge)

Strateji:
  - Strong keyword listeleri (örn. "kira sözleşmesi", "hizmet sözleşmesi")
    zayıf kelimelerden ve tutar varlığından bağımsız öncelikli karar verir.
  - Substring değil kelime sınırı eşleşmesi — "alet" kelimesi "sandalet"
    içinde rastgele yakalanmaz.
  - Kimlik (user_invoice_name / user_tax_number) verilirse alıcı/satıcı yönü
    belirlenir; verilmezse iki-taraflı belge varsayılan olarak gider_faturasi
    sayılır (freelancer akışında yüklenen belgelerin büyük çoğunluğu gider).
"""
from __future__ import annotations

import re

# --- Strong markers ---------------------------------------------------------

RENTAL_STRONG_KEYWORDS = [
    "kira sözleşmesi",
    "kiraya veren",
    "kiracı",
    "kira bedeli",
    "kiralanan",
    "aylık kira",
    "mecur",
]

CONTRACT_STRONG_KEYWORDS = [
    "hizmet sözleşmesi",
    "iş sözleşmesi",
    "danışmanlık sözleşmesi",
    "hizmet veren",
    "hizmet alan",
]

# --- Weak markers -----------------------------------------------------------

RENTAL_KEYWORDS = [
    "kira", "kiralık", "lease", "konut kirası", "ofis kirası", "işyeri kirası",
]

CONTRACT_KEYWORDS = [
    "sözleşme", "kontrat", "anlaşma", "protokol",
]

EQUIPMENT_KEYWORDS = [
    "bilgisayar", "laptop", "notebook", "tablet", "monitor", "monitör",
    "yazıcı", "printer", "scanner", "tarayıcı", "kamera", "ekran",
    "donanım", "hardware", "sunucu", "server", "ekipman", "cihaz",
    "makine", "demirbaş", "klavye", "fare", "mouse", "kulaklık",
    "macbook", "thinkpad", "imac", "ipad", "iphone", "ssd", "harddisk",
    "yazılım lisansı",
]

INCOME_KEYWORDS = [
    "serbest meslek makbuzu",
    "smm",
    "smmm",
    "tarafımızca düzenlenmiştir",
    "gelir belgesi",
    "tahsilat makbuzu",
    "tahsilat fişi",
    "hizmet bedeli alındı",
    "serbest meslek",
]


def _wb_match(text: str, keywords: list[str]) -> bool:
    """Kelime sınırı eşleşmesi — 'alet' kelimesi 'sandalet' içinde eşleşmez."""
    for kw in keywords:
        pattern = rf"(?<!\w){re.escape(kw)}(?!\w)"
        if re.search(pattern, text, flags=re.UNICODE):
            return True
    return False


def _wb_count(text: str, keywords: list[str]) -> int:
    """Farklı keyword'lerden kaç tanesi metinde geçiyor (kelime sınırlı)."""
    n = 0
    for kw in keywords:
        pattern = rf"(?<!\w){re.escape(kw)}(?!\w)"
        if re.search(pattern, text, flags=re.UNICODE):
            n += 1
    return n


def _name_match(user_val: str | None, ocr_val: str | None) -> bool:
    """Kullanıcı ismi OCR alanında geçiyor mu (substring, case-insensitive)."""
    if not user_val or not ocr_val:
        return False
    u = user_val.lower().strip()
    o = ocr_val.lower().strip()
    return u in o or o in u


def classify_document(
    ocr_data: dict,
    ocr_text: str = "",
    user_invoice_name: str | None = None,
    user_tax_number: str | None = None,
) -> str:
    """OCR verisi ve ham metin kullanarak belge kategorisini tahmin eder."""
    text = (ocr_text or "").lower()

    fields_text = " ".join(
        str(v).lower()
        for v in ocr_data.values()
        if v and isinstance(v, str)
    )
    combined = text + " " + fields_text

    has_amount = bool(ocr_data.get("total_amount") or ocr_data.get("net_amount"))
    total = ocr_data.get("total_amount") or 0

    # 1. KİRA — en güçlü işaretler (kira sözleşmesinde "sözleşme" de geçer,
    #    bu yüzden sözleşmeden önce kontrol edilir). Strong phrase substring
    #    eşleşmesi yeterli — "kiracı", "kiracının" gibi çekimler için.
    if any(kw in combined for kw in RENTAL_STRONG_KEYWORDS):
        return "kira"

    # 2. SÖZLEŞME — güçlü işaretler tutar varlığını override eder.
    #    "Hizmet Sözleşmesi" başlığı olan belge, içinde tutar geçse bile sözleşmedir.
    if any(kw in combined for kw in CONTRACT_STRONG_KEYWORDS):
        return "sozlesme"

    # 3. STOPAJ — gelir belgesi (SMM veya SMM-benzeri fatura).
    if ocr_data.get("stopaj_amount") is not None:
        return "gelir_belgesi"

    # 4. KİMLİK tabanlı sınıflandırma — keyword'den daha güvenilir.
    if user_invoice_name or user_tax_number:
        seller = ocr_data.get("seller_name") or ""
        seller_tax = ocr_data.get("seller_tax_no") or ""
        buyer = ocr_data.get("buyer_name") or ""
        buyer_tax = ocr_data.get("buyer_tax_no") or ""
        company = ocr_data.get("company_name") or ""

        name_as_seller = (
            _name_match(user_invoice_name, seller)
            or _name_match(user_invoice_name, company)
        )
        tax_as_seller = bool(user_tax_number and user_tax_number.strip() in seller_tax)
        is_seller = name_as_seller or tax_as_seller

        name_as_buyer = _name_match(user_invoice_name, buyer)
        tax_as_buyer = bool(user_tax_number and user_tax_number.strip() in buyer_tax)
        is_buyer = name_as_buyer or tax_as_buyer

        if is_seller:
            return "gelir_belgesi"

        if is_buyer:
            if _wb_match(combined, RENTAL_KEYWORDS):
                return "kira"
            eq_hits = _wb_count(combined, EQUIPMENT_KEYWORDS)
            if (eq_hits >= 1 and total > 1000) or eq_hits >= 2:
                return "ekipman"
            return "gider_faturasi"

    # 5. GELİR keywords (SMM / kendi düzenlediği fatura).
    if any(kw in combined for kw in INCOME_KEYWORDS):
        return "gelir_belgesi"

    # 6. EKIPMAN — tutar > 1000 TL veya birden fazla ekipman keyword'ü
    #    (OCR tutar çıkaramadığı durumda 2+ keyword tek başına yeterli sinyaldir).
    eq_hits = _wb_count(combined, EQUIPMENT_KEYWORDS)
    if eq_hits >= 1 and total > 1000:
        return "ekipman"
    if eq_hits >= 2:
        return "ekipman"

    # 7. KİRA zayıf işaret.
    if _wb_match(combined, RENTAL_KEYWORDS):
        return "kira"

    # 8. SÖZLEŞME zayıf işaret — tutar yoksa sözleşmedir.
    if any(kw in combined for kw in CONTRACT_KEYWORDS) and not has_amount:
        return "sozlesme"

    # 9. Tutar varsa varsayılan gider faturası — freelancer akışında yüklenen
    #    belgelerin büyük çoğunluğu gider faturasıdır; kimlik bilgisi geldiğinde
    #    kimlik tabanlı sınıflandırma (madde 4) yön belirler.
    if has_amount:
        return "gider_faturasi"

    return "diger"
