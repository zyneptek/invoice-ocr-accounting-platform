import base64
import re
from datetime import date

import httpx

from app.core.config import settings

# Gömülü metin için minimum karakter eşiği — bu kadar metin varsa Vision API'ye gitme
_PDF_TEXT_MIN_CHARS = 150


def extract_from_document(file_bytes: bytes, content_type: str) -> dict:
    """Kademeli OCR pipeline:
    1. XML      → UBL-TR parse (deterministik, güven=0.99)
    2. PDF      → pdfminer (gömülü metin) → başarısızsa Vision API
    3. PNG/JPG  → preprocessing → Vision API
    """
    if content_type == "application/xml" or content_type == "text/xml":
        return _extract_xml(file_bytes)

    if content_type == "application/pdf":
        pdf_result = _extract_pdf_embedded(file_bytes)
        if pdf_result:
            return pdf_result

    if not settings.GOOGLE_VISION_API_KEY:
        return _mock_extract()
    try:
        # Fiş/fotoğraf görüntülerinde Vision API öncesi preprocessing uygula
        processed_bytes = file_bytes
        preprocessed = False
        if content_type in ("image/jpeg", "image/jpg", "image/png"):
            try:
                from app.services.preprocess import preprocess_receipt
                processed_bytes = preprocess_receipt(file_bytes)
                preprocessed = True
            except Exception:
                pass   # preprocessing başarısız → ham görüntüyle devam et

        image_b64 = _to_image_b64(processed_bytes, "image/png" if preprocessed else content_type)
        text, confidence = _call_vision(image_b64)
        result = _parse_invoice(text)
        result["confidence"] = confidence
        result["raw_text"] = text
        result["ocr_engine"] = "vision_api_preprocessed" if preprocessed else "vision_api"
        return result
    except Exception:
        return _mock_extract()


# ---------------------------------------------------------------------------
# Katman 1: UBL-TR XML parse
# ---------------------------------------------------------------------------

def _extract_xml(file_bytes: bytes) -> dict:
    """GİB e-fatura UBL-TR formatını deterministik olarak ayrıştırır."""
    try:
        from lxml import etree

        root = etree.fromstring(file_bytes)
        ns = {
            "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
            "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
        }

        def _text(xpath: str) -> str | None:
            nodes = root.xpath(xpath, namespaces=ns)
            return nodes[0].text.strip() if nodes and nodes[0].text else None

        def _float(xpath: str) -> float | None:
            t = _text(xpath)
            return float(t) if t else None

        doc_number = _text("cbc:ID")
        issue_date = _text("cbc:IssueDate")

        # --- Tax ID (VKN/TCKN) PartyIdentification[schemeID]'den ---
        def _party_tax_id(party_xpath: str) -> str | None:
            party = root.find(party_xpath, namespaces=ns)
            if party is None:
                return None
            for pi in party.findall("cac:PartyIdentification", ns):
                sid = pi.find("cbc:ID", ns)
                if sid is not None and sid.get("schemeID") in ("VKN", "TCKN"):
                    return sid.text
            return None

        # --- Satıcı: tüzel kişilik adını tercih et (SellerSupplierParty veya
        #     PartyLegalEntity), yoksa PartyName/Name'e düş ---
        seller_name = (
            _text("cac:AdditionalDocumentReference/cac:Attachment/cbc:EmbeddedDocumentBinaryObject/../../../cac:Party/cac:PartyName/cbc:Name")
            or _text("cac:Signature/cac:SignatoryParty/cac:PartyName/cbc:Name")
        )
        # SellerSupplierParty (tüzel kişilik) önceliği
        ssp = root.find("cac:AccountingSupplierParty/cac:SellerSupplierParty/cac:Party/cac:PartyName/cbc:Name", ns)
        if ssp is None:
            # bazı XML'lerde SellerSupplierParty kök altında olur
            ssp = root.find(".//cac:SellerSupplierParty/cac:Party/cac:PartyName/cbc:Name", ns)
        if ssp is not None and ssp.text:
            seller_name = ssp.text.strip()
        else:
            seller_name = (
                _text("cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName")
                or _text("cac:AccountingSupplierParty/cac:Party/cac:PartyName/cbc:Name")
            )
        seller_tax = (
            _party_tax_id("cac:AccountingSupplierParty/cac:Party")
            or _text("cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID")
        )

        # --- Alıcı: PartyName yoksa Person.FirstName + FamilyName ---
        buyer_name = _text("cac:AccountingCustomerParty/cac:Party/cac:PartyName/cbc:Name")
        if not buyer_name:
            first = _text("cac:AccountingCustomerParty/cac:Party/cac:Person/cbc:FirstName")
            family = _text("cac:AccountingCustomerParty/cac:Party/cac:Person/cbc:FamilyName")
            if first or family:
                buyer_name = " ".join(filter(None, [first, family]))
        buyer_tax = (
            _party_tax_id("cac:AccountingCustomerParty/cac:Party")
            or _text("cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID")
        )

        # Tutarlar
        net_amount  = _float("cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount")
        total_amount = _float("cac:LegalMonetaryTotal/cbc:PayableAmount")
        vat_amount  = _float("cac:TaxTotal/cbc:TaxAmount")

        # --- KDV oranları: tüm TaxSubtotal nodelarını tara, çok oranlıyı destekle ---
        subtotals = root.findall("cac:TaxTotal/cac:TaxSubtotal", ns)
        rate_breakdown: list[dict] = []
        for sub in subtotals:
            rate_t = sub.findtext("cac:TaxCategory/cbc:Percent", namespaces=ns)
            amt_t  = sub.findtext("cbc:TaxAmount", namespaces=ns)
            base_t = sub.findtext("cbc:TaxableAmount", namespaces=ns)
            try:
                r = float(rate_t) / 100 if rate_t else None
                a = float(amt_t) if amt_t else None
                b = float(base_t) if base_t else None
            except ValueError:
                continue
            # Percent boşsa amount/base oranından türet
            if r is None and a is not None and b not in (None, 0):
                r = round(a / b, 2)
            if r is None and a is None:
                continue
            rate_breakdown.append({"rate": r, "amount": a, "base": b})

        # Oranı satır öğelerinden de çıkar (TaxSubtotal yoksa fallback)
        if not rate_breakdown:
            vat_rate_str = _text("cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:Percent")
            vat_rate = float(vat_rate_str) / 100 if vat_rate_str else None
            vat_breakdown = None
        elif len(rate_breakdown) == 1:
            vat_rate = rate_breakdown[0]["rate"]
            vat_breakdown = None
        else:
            # Çok oranlı: vat_rate = liste, vat_breakdown = detay
            vat_rate = [b["rate"] for b in rate_breakdown if b["rate"] is not None]
            vat_breakdown = [
                {"rate": b["rate"], "amount": round(b["amount"], 2) if b["amount"] else None}
                for b in rate_breakdown
            ]

        # Para birimi
        currency = _text("cbc:DocumentCurrencyCode") or "TRY"

        # Firma adı: satıcı adı
        company_name = seller_name

        result = {
            "company_name": company_name,
            "doc_number": doc_number,
            "doc_date": issue_date,
            "net_amount": net_amount,
            "vat_rate": vat_rate,
            "vat_amount": vat_amount,
            "vat_breakdown": vat_breakdown,
            "stopaj_amount": None,
            "total_amount": total_amount,
            "currency": currency,
            "seller_name": seller_name,
            "seller_tax_no": seller_tax,
            "buyer_name": buyer_name,
            "buyer_tax_no": buyer_tax,
            "confidence": 0.99,
            "raw_text": "",
            "ocr_engine": "ubl_xml",
        }

        # Eksik alanları türet
        if total_amount and not net_amount and vat_rate:
            result["net_amount"] = round(total_amount / (1 + vat_rate), 2)
        if net_amount and vat_rate and not vat_amount:
            result["vat_amount"] = round(net_amount * vat_rate, 2)
        if net_amount and vat_amount and not total_amount:
            result["total_amount"] = round(net_amount + vat_amount, 2)

        return result
    except Exception:
        return _mock_extract()


# ---------------------------------------------------------------------------
# Katman 2: PDF gömülü metin (pdfminer)
# ---------------------------------------------------------------------------

# Finansal etiket → gösterim adı eşlemesi (pdfminer 2-sütunlu layout için)
_PDF_FINANCIAL_LABELS: list[tuple[str, str]] = [
    (r"ödenecek\s*tutar",        "Ödenecek Tutar"),
    (r"genel\s*toplam",          "Genel Toplam"),
    (r"mal\s*/?\s*hizmet\s*toplam", "Mal/Hizmet Toplam"),
    (r"toplam\s*hizmet\s*bedel", "Toplam Hizmet Bedeli"),
    (r"toplam\s*tutar",          "Toplam Tutar"),
    (r"matrah",                  "Matrah"),
    (r"kdv\s*hari[çc]",          "KDV Hariç Toplam"),
    (r"hesaplanan\s*kdv",        "Hesaplanan KDV"),
    (r"kdv\s*tutar",             "KDV Tutarı"),
    (r"gelir\s*vergisi\s*stopaj","Gelir Vergisi Stopajı"),
    (r"stopaj\s*tutar",          "Stopaj Tutarı"),
    (r"net\s*tutar",             "Net Tutar"),
    (r"brüt\s*tutar",            "Brüt Tutar"),
    (r"aylık\s*kira\s*bedel",    "Aylık Kira Bedeli"),
]

_AMOUNT_VALUE_RE = re.compile(
    r"^[*#]?\d{1,3}(?:[.\s]\d{3})*[.,]\d{2}\s*(?:tl|₺)?$", re.IGNORECASE
)


def _pair_pdf_columns(text: str) -> str:
    """pdfminer 2-sütunlu PDF'de finansal etiketleri değerleriyle eşleştirir.

    İki layout senaryosu desteklenir:
    1. Karışık layout: "Label: Value" veya "Label\nValue" — etiket sırasıyla taranır,
       her etiketten sonraki ilk kullanılmamış değer alınır.
    2. Block layout: tüm etiketler arka arkaya, sonra tüm değerler arka arkaya
       (örn. fatura alt totals bloğu). Block tespit edilirse pozisyonel eşleştirme
       yapılır (i-inci etiket → i-inci değer).
    """
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return text

    amount_indices = [i for i, l in enumerate(lines) if _AMOUNT_VALUE_RE.match(l)]
    if not amount_indices:
        return text

    # Etiket pozisyonlarını belge sırasıyla topla
    label_hits: list[tuple[int, str]] = []  # (line_idx, display_name)
    seen_labels: set[str] = set()
    for i, line in enumerate(lines):
        if _AMOUNT_VALUE_RE.match(line):
            continue
        for label_re_str, label_display in _PDF_FINANCIAL_LABELS:
            if label_display in seen_labels:
                continue
            if re.search(label_re_str, line, re.IGNORECASE):
                label_hits.append((i, label_display))
                seen_labels.add(label_display)
                break  # bir satır - bir etiket

    if not label_hits:
        return text

    label_hits.sort(key=lambda x: x[0])
    paired: list[str] = []
    used: set[int] = set()

    # Block layout tespiti: son etiket indeksinden sonra >=N tutar varsa pozisyonel eşle
    last_label_idx = label_hits[-1][0]
    amounts_after_block = [ai for ai in amount_indices if ai > last_label_idx]

    if len(amounts_after_block) >= len(label_hits):
        # Pozisyonel eşleştirme — i-inci etiket → i-inci tutar
        for (label_idx, label_display), ai in zip(label_hits, amounts_after_block):
            paired.append(f"{label_display}: {lines[ai]}")
            used.add(ai)
    else:
        # Karışık layout — etiketten sonraki ilk kullanılmamış tutarı al
        for label_idx, label_display in label_hits:
            for ai in amount_indices:
                if ai > label_idx and ai not in used:
                    paired.append(f"{label_display}: {lines[ai]}")
                    used.add(ai)
                    break

    if not paired:
        return text

    return "\n".join(paired) + "\n" + text


def _extract_pdf_embedded(file_bytes: bytes) -> dict | None:
    """PDF'de gömülü selektable metin varsa pdfminer ile çıkar ve parse et.
    Metin yetersizse veya finansal alan bulunamazsa None döner → Vision API'ye düşer.
    """
    try:
        from pdfminer.high_level import extract_text
        import io

        text = extract_text(io.BytesIO(file_bytes))
        if not text or len(text.strip()) < _PDF_TEXT_MIN_CHARS:
            return None

        # 2-sütunlu PDF düzenini düzelt
        import re as _re
        normalized_text = _re.sub(r'\n{2,}', '\n', text)
        normalized_text = _pair_pdf_columns(normalized_text)

        result = _parse_invoice(normalized_text)

        # Anlamlı bir alan çıkarıldıysa pdfminer çıktısını kullan.
        # (Bazı belgeler — örn. tutarsız sözleşme — finansal alan içermez ama
        #  taraflar/tarih/doc_number gibi bilgiler doğru çıkarılabilir.)
        meaningful_fields = [
            "total_amount", "net_amount", "vat_amount",
            "company_name", "doc_number", "doc_date", "seller_tax_no",
        ]
        if not any(result.get(f) for f in meaningful_fields):
            return None

        # Anahtar alan sayısına göre güven skoru
        key_fields = ["doc_number", "doc_date", "total_amount", "net_amount"]
        found = sum(1 for f in key_fields if result.get(f))
        confidence = 0.70 + found * 0.07   # 0.70 – 0.98 arası
        result["confidence"] = round(confidence, 2)
        result["raw_text"] = normalized_text
        result["ocr_engine"] = "pdfminer"
        return result
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Görüntü hazırlama (Vision API için)
# ---------------------------------------------------------------------------

def _to_image_b64(file_bytes: bytes, content_type: str) -> str:
    if content_type == "application/pdf":
        import fitz
        pdf = fitz.open(stream=file_bytes, filetype="pdf")
        pix = pdf[0].get_pixmap(matrix=fitz.Matrix(2, 2))
        return base64.b64encode(pix.tobytes("png")).decode()
    return base64.b64encode(file_bytes).decode()


# ---------------------------------------------------------------------------
# Vision API çağrısı
# ---------------------------------------------------------------------------

def _call_vision(image_b64: str) -> tuple[str, float]:
    resp = httpx.post(
        f"https://vision.googleapis.com/v1/images:annotate?key={settings.GOOGLE_VISION_API_KEY}",
        json={"requests": [{
            "image": {"content": image_b64},
            "features": [{"type": "DOCUMENT_TEXT_DETECTION"}],
        }]},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()["responses"][0]

    full_text = data.get("fullTextAnnotation", {}).get("text", "")

    # Ortalama güven skoru
    words = [
        w
        for page in data.get("fullTextAnnotation", {}).get("pages", [])
        for block in page.get("blocks", [])
        for para in block.get("paragraphs", [])
        for w in para.get("words", [])
        if "confidence" in w
    ]
    confidence = round(sum(w["confidence"] for w in words) / len(words), 3) if words else 0.80

    return full_text, confidence


# ---------------------------------------------------------------------------
# Metin ayrıştırma — Türkçe fatura desenleri
# ---------------------------------------------------------------------------

def _parse_number(s: str) -> float | None:
    s = s.strip().lstrip("*#").replace(" ", "")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):          # 1.234,56
            s = s.replace(".", "").replace(",", ".")
        else:                                      # 1,234.56
            s = s.replace(",", "")
    elif "," in s:                                 # 1234,56
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


_COMPANY_SKIP = {
    'fatura', 'invoice', 'irsaliye', 'makbuz', 'serbest meslek',
    'e-fatura', 'e-arsiv', 'e-arşiv', 'ettn', 'tarih', 'date',
    'sayı', 'numara', 'kdv', 'toplam', 'matrah', 'vergi no',
    'vkn', 'tckn', 'adres', 'tel:', 'e-posta', 'iban',
    'düzenleme yeri', 'düzenlenme yeri', 'açıklama', 'miktar',
    'birim fiyat', 'satıcı', 'alıcı', 'sayın', 'müşteri bilgileri',
    'hizmet türü', 'makbuzu', 'mal/hizmet', 'mal hizmet', 'brüt',
    'stopaj', 'tevkifat', 'tahsil',
    # Kira / sözleşme başlık ve madde satırları company_name olmamalı
    'sözleşme', 'sozlesme', 'kira sözleşmesi', 'hizmet sözleşmesi',
    'madde', 'taraflar', 'kiraya veren', 'kiracı', 'hizmet veren',
    'hizmet alan', 'mal sahibi', 'ad soyad', 't.c. kimlik',
    'unvan:', 'vergi dairesi', 'yazıyla', 'türk lirası',
    'ödenecek', 'hesaplanan', 'aylık kira', 'yıllık kira',
    'mal/hizmet toplam', 'toplam hizmet bedeli',
}

_COMPANY_SUFFIX = re.compile(
    r"(.{3,80}?(?:A\.Ş\.|A\.S\.|Ltd\.\s*Şti\.?|Ltd\.\s*Sti\.?|Ltd\.|Şti\.|Sti\.|Tic\.|San\.|Şirketi))",
    re.IGNORECASE,
)
# Ltd. Şti. compound önce kontrol için ayrı pattern
_COMPANY_SUFFIX_LONG = re.compile(
    r"(.{3,80}?(?:Ltd\.\s*Şti\.?|Ltd\.\s*Sti\.?|San\.\s*Tic\.\s*A\.Ş\.|San\.\s*Tic\.\s*Ltd\.\s*Şti\.?))",
    re.IGNORECASE,
)


def _normalize_text(text: str) -> str:
    """OCR kaynaklı sembol hatalarını normalize et."""
    # ₺ sembolünün yaygın OCR yanlış okumaları
    text = re.sub(r'\bF\.?L\.?\b', '₺', text)                      # FL, F.L.
    text = re.sub(r'\bT\.L\.?\b', '₺', text, flags=re.IGNORECASE)  # TL, T.L, T.L.
    text = re.sub(r'\bTRY\b', '₺', text, flags=re.IGNORECASE)      # TRY
    # Sayının hemen ardından gelen para birimi: "44.842,80TL" → "44.842,80 ₺"
    text = re.sub(r'([0-9])(?:TL|T\.L\.?|tl)\b', r'\1 ₺', text, flags=re.IGNORECASE)
    return text


# ---------------------------------------------------------------------------
# Layout normalizasyonu — model-specific text düzeltme
# ---------------------------------------------------------------------------

_AMOUNT_LABEL_KEYS = (
    "toplam", "tutar", "kdv", "stopaj", "matrah", "brüt", "brut",
    "tahsil", "ödenecek", "odenecek", "hizmet toplam", "tevkifat",
    "kesinti", "ara toplam",
)

_AMOUNT_LINE_RE = re.compile(r"^[*#]?-?\s*\d{1,3}(?:[.\s]\d{3})*[.,]\d{2}\s*(?:tl|₺)?$", re.IGNORECASE)


def _is_amount_line(line: str) -> bool:
    return bool(_AMOUNT_LINE_RE.match(line.strip()))


def _is_amount_label(line: str) -> bool:
    s = line.strip().lower()
    if not s or _AMOUNT_LINE_RE.match(s):
        return False
    return any(k in s for k in _AMOUNT_LABEL_KEYS)


def normalize_layout(text: str) -> str:
    """OCR çıktılarında label-block + value-block düzenini satır-satıra eşleştir.

    Bazı OCR motorları (Google Vision, EasyOCR) önce tüm etiketleri sonra tüm
    değerleri yazıyor. Bu fonksiyon, bu blokları yakalayıp eşleştirilmiş satırları
    metnin sonuna ekler — orijinal metni bozmaz, sadece parser'a yardımcı olur.
    """
    lines = [l.strip() for l in text.splitlines()]
    paired: list[str] = []
    i = 0
    while i < len(lines):
        # Etiket bloğu (en az 2 ardışık etiket)
        labels: list[str] = []
        j = i
        while j < len(lines) and _is_amount_label(lines[j]):
            labels.append(lines[j])
            j += 1
        if len(labels) < 2:
            i += 1
            continue
        # Kompozit label birleştirme: ardışık tek-kelimelik kısa label'ları birleştir
        # ("TOPLAM" + "TUTAR" → "TOPLAM TUTAR")
        merged: list[str] = []
        for lbl in labels:
            if merged and len(lbl) <= 10 and " " not in lbl and len(merged[-1]) <= 10 and " " not in merged[-1]:
                merged[-1] = f"{merged[-1]} {lbl}"
            else:
                merged.append(lbl)
        labels = merged

        # Sonra value bloğu (boşluk satırlarını atla)
        k = j
        while k < len(lines) and not lines[k]:
            k += 1
        values: list[str] = []
        while k < len(lines) and _is_amount_line(lines[k]):
            values.append(lines[k])
            k += 1
        if len(values) >= len(labels):
            # Fazla değer varsa (line item value'ları) son N değeri al — summary değerleri sondadır
            tail_values = values[-len(labels):]
            for lbl, val in zip(labels, tail_values):
                paired.append(f"{lbl}: {val}")
            i = k
        else:
            i = j

    if paired:
        # Paired satırları başa ekle — regex önce doğru çiftleri bulur,
        # orijinal label-block'tan sonraki yanlış sayıyı seçemez.
        return "\n".join(paired) + "\n" + text
    return text


def _is_company_candidate(line: str) -> bool:
    if len(line) < 3 or re.match(r'^[\d+\-*/=₺#@]', line):
        return False
    # Para tutarı içeren satırlar şirket adı olmaz (pair_pdf_columns'un ürettiği
    # "Aylık Kira Bedeli: 18.000,00 TL" gibi etiket+değer satırları)
    if re.search(r'\d+[.,]\d{2}\s*(?:tl|₺)', line, re.IGNORECASE):
        return False
    # Şirket son ekli satırlar her zaman aday — skip kelime içerse bile (FATURA gibi)
    if _COMPANY_SUFFIX.match(line):
        return True
    ll = line.lower()
    return not any(skip in ll for skip in _COMPANY_SKIP)


def _parse_invoice(text: str) -> dict:
    text = _normalize_text(text)
    text = normalize_layout(text)
    lower = text.lower()
    result: dict = {
        "company_name": None,
        "doc_number": None,
        "doc_date": None,
        "net_amount": None,
        "vat_rate": None,
        "vat_amount": None,
        "vat_breakdown": None,
        "stopaj_amount": None,
        "total_amount": None,
        "currency": "TRY",
        "seller_name": None,
        "seller_tax_no": None,
        "buyer_name": None,
        "buyer_tax_no": None,
    }

    # --- Firma adı: 4 kademeli strateji ---
    lines = text.splitlines()

    def _trim_company(name: str) -> str:
        """A.Ş./Ltd./Şti. ekinden sonra yan sütundan yapışan metni at."""
        s = name.strip().rstrip(",;:")
        m = _COMPANY_SUFFIX_LONG.match(s)
        if m:
            return m.group(1).strip().rstrip(",;:")
        m = _COMPANY_SUFFIX.match(s)
        if m:
            return m.group(1).strip().rstrip(",;:")
        # FATURA başlık kelimesinden önce kes
        for kw in ("FATURA", "Fatura", "fatura", "MAKBUZU", "Makbuzu"):
            if kw in s:
                pre = s.split(kw, 1)[0].strip(" -|:.,")
                if len(pre) >= 3:
                    return pre
        return s

    # 1. Açık etiket varsa kullan
    for pat in [
        r"(?:satıcı|firma|şirket|unvan)\s*[:\-]\s*([^\n]{3,120})",
        r"(?:düzenleyen|fatura\s*kesen)\s*[:\-]\s*([^\n]{3,120})",
    ]:
        m2 = re.search(pat, text, re.IGNORECASE)
        if m2:
            result["company_name"] = _trim_company(m2.group(1))
            break

    # 2. "SATICI" header satırından sonraki ilk anlamlı satır
    if not result["company_name"]:
        for i, line in enumerate(lines):
            if re.match(r"^\s*satıcı\s*:?\s*$", line, re.IGNORECASE):
                for j in range(i + 1, min(i + 4, len(lines))):
                    cand = lines[j].strip()
                    if _is_company_candidate(cand):
                        result["company_name"] = _trim_company(cand)
                        break
                if result["company_name"]:
                    break

    # 3. İlk 15 satırda A.Ş./Ltd./Şti. eki olan satır (en sağlam ipucu)
    if not result["company_name"]:
        for line in lines[:15]:
            line = line.strip()
            if line and _is_company_candidate(line) and _COMPANY_SUFFIX.match(line):
                result["company_name"] = _trim_company(line)
                break

    # 4. VKN'nin üstündeki satır — sadece şirket eki içeriyorsa kabul
    if not result["company_name"]:
        vkn_m = re.search(r"(?:vergi\s*(?:kimlik\s*)?no|vkn)\b", lower)
        if vkn_m:
            line_idx = lower[:vkn_m.start()].count('\n')
            for i in range(line_idx - 1, max(-1, line_idx - 3), -1):
                if 0 <= i < len(lines):
                    cand = lines[i].strip()
                    if _is_company_candidate(cand) and _COMPANY_SUFFIX.match(cand):
                        result["company_name"] = _trim_company(cand)
                        break

    # 5. Son çare: ilk anlamlı satır
    if not result["company_name"]:
        for line in lines:
            line = line.strip()
            if _is_company_candidate(line):
                result["company_name"] = _trim_company(line)
                break

    # --- Belge numarası ---
    # Türk fatura/SMM formatları: FAT2026000001, SMM2026000005, FTR-2024-0001
    _DOC_BLOCKED = {"VKN", "TCKN", "ETTN", "MERSIS", "TEL", "GSM"}

    def _normalize_doc(raw: str) -> str | None:
        s = re.sub(r"\s+", "", raw.upper())
        # Önde digit varsa at: "1FAT2026..." → "FAT2026..."
        s = re.sub(r"^\d+(?=[A-Z])", "", s)
        m = re.match(r"^([A-Z]{2,5})[-/]?(\d{4})[-/]?(\d{3,10})$", s)
        if m:
            prefix = m.group(1)
            if prefix in _DOC_BLOCKED:
                return None
            # Tireler kaynaktan geliyorsa koru (örn. "GIB-2026-903822")
            return s
        m = re.match(r"^([A-Z]{2,5})(\d{6,15})$", s)
        if m and m.group(1) not in _DOC_BLOCKED:
            return s
        return None

    doc_num_candidates: list[str] = []
    # 1. Etiketli ara
    label_pat = r"(?:fatura\s*no|fi[şs]\s*no|belge\s*no|seri\s*[/\-\s]?\s*s[ıi]ra|seri\s*no)\s*[:\-#]?\s*([A-Za-z0-9\-/\s]{3,40})"
    for m in re.finditer(label_pat, text, re.IGNORECASE):
        tail = m.group(1)
        for tok in re.findall(r"[A-Za-z0-9\-/]+", tail):
            norm = _normalize_doc(tok)
            if norm:
                doc_num_candidates.append(norm)
                break
        if doc_num_candidates:
            break
    # 2. Standalone — tüm word-token'ları tarayıp ilk geçerliyi al
    if not doc_num_candidates:
        for tok in re.findall(r"[A-Za-z0-9\-/]+", text):
            norm = _normalize_doc(tok)
            if norm:
                doc_num_candidates.append(norm)
                break
    if doc_num_candidates:
        result["doc_number"] = doc_num_candidates[0]

    # --- Tarih ---
    for pat, fmt in [
        (r"\b(\d{2})[-./](\d{2})[-./](\d{4})\b", "dmy"),  # DD.MM.YYYY veya DD-MM-YYYY
        (r"\b(\d{4})[.\-](\d{2})[.\-](\d{2})\b", "ymd"),  # YYYY-MM-DD
    ]:
        m = re.search(pat, text)
        if m:
            g = m.groups()
            try:
                d = date(int(g[2]), int(g[1]), int(g[0])) if fmt == "dmy" else date(int(g[0]), int(g[1]), int(g[2]))
                result["doc_date"] = d.isoformat()
                break
            except ValueError:
                continue

    # Tutar formatı — ondalık zorunlu (rate ile karışmasın): 1.234,56 / 1234,56
    # Fiş fotoğraflarında Vision API * veya # işaretini prefix olarak okuyabilir
    NUM = r"([*#]?\d{1,3}(?:[.\s]\d{3})+[.,]\d{2}|[*#]?\d+[.,]\d{2})"

    # --- Tutarlar ---
    amount_patterns = {
        "total_amount": [
            # Fatura formatları
            rf"(?:ödenecek\s*tutar|ödenecek|tahsil\s*edilen|genel\s*toplam|grand\s*total)[\s:₺tl\n]*{NUM}",
            rf"(?<![a-zçğıöşü])toplam\s*tutar[\s:₺tl\n]*{NUM}",
            # Kira sözleşmesi — aylık kira bedeli
            rf"aylık\s*kira\s*bedel[ıi]?[\s:₺tl\n]*{NUM}",
            # e-Arşiv fatura: "Fatura Toplamı"
            rf"fatura\s*toplam[ıi][\s:₺tl\n]*{NUM}",
            # Fiş: TOPLAM/TOP — ama TOPKDV değil
            # Önce spesifik: "KDV'Lİ TOPLAM" / "KDV DAHİL TOPLAM" etiketi → 1 satır atla → tutar
            rf"kdv[^\n]*li\s*toplam[^\n]*\n[^\n]*\n\s*{NUM}",
            rf"kdv\s*dahil[^\n]*toplam[^\n]*\n\s*{NUM}",
            # Etiketler-önce layout: TOPKDV\nTOPLAM\n<topkdv_tutar>\n<toplam_tutar>
            rf"(?:^|\n)\s*toplam(?!\s*kdv)\s*[:\s*₺tl]*\n[^\n]*\n\s*{NUM}",  # 1 satır atla
            rf"(?:^|\n)\s*toplam(?!\s*kdv)\s*[:\s*₺tl]*\n?\s*{NUM}",          # aynı/sonraki satır
            rf"(?:^|\n)\s*top(?!kdv)(?!\s*kdv)\s*[:\s*₺tl]*\n?\s*{NUM}",
            # "ISLEM TUTARI 1.699,95 TL" gibi ödeme onay satırı
            rf"(?:işlem\s*tutar[ıi]|islem\s*tutar[ıi])\s*[:\s]*{NUM}",
        ],
        "net_amount": [
            rf"(?:kdv\s*hari[çc]\s*toplam|hari[çc]\s*toplam)[\s:₺tl\n]*{NUM}",
            rf"(?:mal\s*[/]?\s*hizmet\s*toplam(?:\s*tutar[ıi]?)?)[\s:₺tl\n]*{NUM}",
            # Hizmet sözleşmesi — KDV hariç hizmet bedeli
            rf"toplam\s*hizmet\s*bedel[ıi]?\s*\(?kdv\s*hari[çc]\)?[\s:₺tl\n]*{NUM}",
            rf"toplam\s*hizmet\s*bedel[ıi]?[\s:₺tl\n]*{NUM}",
            rf"(?:brüt\s*tutar)[\s:₺tl\n]*{NUM}",
            # "net tutar" faturalarda KDV matrahı anlamına gelir (tevkifat sonrası değil)
            rf"(?:matrah|kdv\s*matrah[ıi]|vergisiz\s*tutar|net\s*tutar|alt\s*toplam)[\s:₺tl\n]*{NUM}",
            # NOT: "ara toplam" fiş indirimi öncesi ara toplam olabilir → net_amount değil
        ],
        "vat_amount": [
            rf"(?:hesaplanan\s*kdv|kdv\s*tutar[ıi]|vergi\s*tutar[ıi]|toplam\s*kdv)[\s%₺tl():0-9\-+]*?{NUM}\s*(?:tl|₺)?",
            rf"(?:^|\n)\s*kdv[\s%0-9()+\-:]*?{NUM}\s*(?:tl|₺)",
            # KDV TUTARI tablo formatı: başlık satırı + değer satırı (örn. McDonald's fiş alt tablosu)
            # [^\n:] — kolon varsa değer zaten aynı satırda, \n'ye geçme
            rf"kdv\s*tutar[ıi][^\n:]*\n[^\n]*?{NUM}",
            # Fiş: TOPKDV (ve OCR hatası: TQPKDV, #/~ prefix'li tutar)
            # Format 1: TOPKDV\n<tutar>  (aynı/sonraki satır)
            rf"(?:^|\n)\s*t[oq0]p\s*kdv\s*[:\s*₺tl]*\n?\s*{NUM}",
            # Format 2: TOPKDV\nTOPLAM\n<topkdv_tutar>\n<toplam_tutar>  (1 satır atla)
            rf"(?:^|\n)\s*t[oq0]p\s*kdv\s*[:\s*₺tl]*\n[^\n]*\n\s*{NUM}",
        ],
        "vat_rate": [
            r"kdv\s*oran[ıi]?\s*[:%]?\s*%?(\d+)",
            r"%\s*(\d+)\s*kdv",
            r"kdv\s*%(\d+)",
        ],
        "stopaj_amount": [
            rf"(?:stopaj\s*tutar[ıi]|gelir\s*vergisi\s*stopaj[ıi]|tevkifat\s*tutar[ıi]|kesinti\s*tutar[ıi])[\s:₺tl%()\-+0-9]*?{NUM}",
            rf"(?:vergi\s*kesinti[si]*|stopaj\s*kesinti[si]*)[\s:₺tl()\-+0-9]*?{NUM}",
            rf"\bstopaj[\s%()0-9\-+:]*?{NUM}\s*(?:tl|₺)",
        ],
    }

    for field, patterns in amount_patterns.items():
        if field == "vat_rate":
            continue
        for pat in patterns:
            m = re.search(pat, lower)
            if m:
                val = _parse_number(m.group(1))
                if val is not None:
                    result[field] = val
                    break

    # vat_rate: tüm eşleşmeleri topla — birden fazlaysa liste döndür
    _rate_set: set[float] = set()
    for pat in amount_patterns["vat_rate"]:
        for _mr in re.finditer(pat, lower):
            try:
                _r = int(_mr.group(1))
                if 1 <= _r <= 40:
                    _rate_set.add(round(_r / 100, 2))
            except (ValueError, IndexError):
                pass
    if _rate_set:
        _sorted_rates = sorted(_rate_set)
        result["vat_rate"] = _sorted_rates[0] if len(_sorted_rates) == 1 else _sorted_rates

    # Bireysel KDV satırları: oran + tutar çiftlerini yakala
    _indiv_kdv_pat = rf"kdv\s*%\s*(\d+)[:\s]+{NUM}"
    _rate_amount_map: dict[float, float] = {}
    for _mi in re.finditer(_indiv_kdv_pat, lower):
        try:
            _r_int = int(_mi.group(1))
            _a = _parse_number(_mi.group(2))
            if _a is not None and 1 <= _r_int <= 40:
                _r = round(_r_int / 100, 2)
                _rate_amount_map[_r] = _rate_amount_map.get(_r, 0) + _a
        except (ValueError, IndexError):
            pass

    # vat_amount fallback: Toplam KDV satırı yoksa bireysel tutarları topla
    if result["vat_amount"] is None and _rate_amount_map:
        result["vat_amount"] = round(sum(_rate_amount_map.values()), 2)

    # vat_breakdown: çok oranlı belgelerde oran-tutar eşleşmesi
    if isinstance(result["vat_rate"], list):
        result["vat_breakdown"] = [
            {"rate": r, "amount": round(_rate_amount_map[r], 2) if r in _rate_amount_map else None}
            for r in result["vat_rate"]
        ]

    # --- Satıcı / alıcı kimlik bilgileri ---
    seller_patterns = [
        r"(?:düzenleyen|duzenleyen|fatura\s*kesen|satıcı|satan|tarafımdan)[:\s]+([^\n]{3,60})",
        r"(?:serbest\s*meslek\s*makbuzu.*?\n)([^\n]{3,60})",
        # Kira sözleşmesi: "KİRAYA VEREN (MAL SAHİBİ):" header → "Ad Soyad : X" satırı
        r"kiraya\s*veren[^\n]*\n[\s\S]{0,80}?ad\s*soyad[\s:]+([^\n]{3,60})",
        # Hizmet sözleşmesi: "HİZMET VEREN:" → "Unvan: X" veya "Ad Soyad: X"
        r"hizmet\s*veren[^\n]*\n[\s\S]{0,80}?(?:unvan|ad\s*soyad)[\s:]+([^\n]{3,60})",
    ]
    # Türkçe karakterler için doğrudan text üzerinde IGNORECASE arama
    # (lower() ile "İ" → "i̇" combining dot above oluştuğundan pattern eşleşmez)
    for pat in seller_patterns:
        m = re.search(pat, text, re.IGNORECASE | re.MULTILINE)
        if m:
            if m.lastindex:
                result["seller_name"] = m.group(1).strip()
            break

    # company_name boşsa veya kaçak değer aldıysa seller_name'i kullan.
    # Strateji 3 (Ltd./A.Ş./Şti. ek) güvenilir → ezilmez. Strateji 5 (gövde satırı)
    # ise zayıf → seller_name varsa o tercih edilir.
    is_smm_doc = bool(re.search(r"serbest\s*meslek|makbuzu|düzenleyen", text, re.IGNORECASE))
    if result.get("seller_name"):
        cn = result.get("company_name") or ""
        has_company_suffix = bool(_COMPANY_SUFFIX.match(cn))
        seller_is_individual = not bool(_COMPANY_SUFFIX.match(result["seller_name"]))
        if is_smm_doc and seller_is_individual:
            # SMM'de satıcı her zaman bireydir; company_name null olmalı
            result["company_name"] = None
        elif not has_company_suffix:
            # Şirket eki yoksa seller_name daha güvenilir
            result["company_name"] = result["seller_name"]
        elif seller_is_individual:
            # Satıcı birey ama company_name alıcının şirketini yakaladı → null
            result["company_name"] = None

    # e-Arşiv: "SAYIN\n<alıcı adı>" — diğer etiketlerden önce dene
    buyer_patterns = [
        r"(?:^|\n)\s*say[ıi]n\s*\n\s*([^\n]{3,60})",
        r"(?:alıcı|alici|mükellef|mukellef)[:\s]+([^\n]{3,60})",
        # Kira sözleşmesi: "KİRACI:" header → "Ad Soyad : X" satırı
        r"(?:^|\n)\s*1\.2[.\s]*kirac[ıi][^\n]*\n[\s\S]{0,80}?ad\s*soyad[\s:]+([^\n]{3,60})",
        r"kirac[ıi][^\n]*\n[\s\S]{0,80}?ad\s*soyad[\s:]+([^\n]{3,60})",
        # Hizmet sözleşmesi: "HİZMET ALAN (MÜŞTERİ):" → "Ad Soyad: X"
        r"hizmet\s*alan[^\n]*\n[\s\S]{0,80}?ad\s*soyad[\s:]+([^\n]{3,60})",
    ]
    for pat in buyer_patterns:
        m2 = re.search(pat, text, re.IGNORECASE | re.MULTILINE)
        if m2:
            result["buyer_name"] = m2.group(1).strip()
            break

    # Satıcı vergi no: çeşitli formatlar
    # — "Vergi No: 1234567890" (fatura/SMM)
    # — "VKN: 1234567890"
    # — "VD.KOZYATAĞI VN.1920034516" (Carrefoursa fişi)
    # — "B.MUKELLEFLER V.D.BSK 6130398713" (McDonald's fişi)
    seller_tax_patterns = [
        r"(?:vergi\s*no|vkn)[:\s]+(\d{10,11})",
        # "Vergi Dairesi / VKN: Etiler Vergi Dairesi / 8773974517" — etiket ve rakam arasında metin var
        r"(?:vergi\s*no|vkn)[:\s][^\d\n]{0,80}?(\d{10,11})",
        r"\bvn[.\s]+(\d{10,11})",
        r"v[.\s]*d[.\s]*\w*\s+(\d{10,11})",
        # CEYO fişi: numara satırı → ardından "ETİMESGUT V.D" gibi VD satırı
        r"(\d{10,11})\s*\n[^\n]*\bv[.\s]*d\b",
    ]
    for pat in seller_tax_patterns:
        m2 = re.search(pat, lower)
        if m2:
            result["seller_tax_no"] = m2.group(1).strip()
            break

    # MERSİS No'dan VKN türet (16 hane, baştaki 0'lar atılınca ilk 10 hane = VKN)
    if not result["seller_tax_no"]:
        _mersis_m = re.search(r"mersis\s*(?:no|numaras[ıi])?[:\s]+(\d{16})", lower)
        if _mersis_m:
            _mersis_stripped = _mersis_m.group(1).lstrip('0')
            if len(_mersis_stripped) >= 10:
                result["seller_tax_no"] = _mersis_stripped[:10]

    # Kira/sözleşme fallback: VKN yoksa ilk T.C. Kimlik No'yu seller olarak al
    # (metinde önce kiraya veren / hizmet veren bloğu geldiği için ilk eşleşme satıcı)
    if not result["seller_tax_no"]:
        _tckn_m = re.search(
            r"(?:t\.?\s*c\.?\s*kimlik\s*no|tckn)[:\s./]+(\d{10,11})",
            text, re.IGNORECASE,
        )
        if _tckn_m:
            result["seller_tax_no"] = _tckn_m.group(1).strip()

    # Alıcı vergi no:
    # — "Alıcı VKN:" / "Alıcı Vergi No:" (SMM/fatura etiketi)
    # — e-Arşiv: "SAYIN" bloğundan sonra gelen ilk "Vergi No / VKN" (satıcı bloğundaki ilk değil)
    buyer_tax_patterns = [
        r"(?:alıcı\s*vkn|alici\s*vkn|alıcı\s*vergi\s*no|alici\s*vergi\s*no)[:\s]+(\d{10,11})",
    ]
    for pat in buyer_tax_patterns:
        m2 = re.search(pat, lower)
        if m2:
            result["buyer_tax_no"] = m2.group(1).strip()
            break
    # e-Arşiv fallback: SAYIN'dan sonraki Vergi No veya TCKN (bireysel alıcı)
    if not result["buyer_tax_no"]:
        sayin_m = re.search(r"say[ıi]n\b", lower)
        if sayin_m:
            after = lower[sayin_m.end():]
            vno_m = re.search(r"(?:vergi\s*no|vkn|tckn)[:\s\n]+(\d{10,11})", after)
            if vno_m:
                result["buyer_tax_no"] = vno_m.group(1).strip()

    # Sözleşme/kira fallback: HİZMET ALAN / KİRACI bloğundan sonraki T.C. Kimlik No
    if not result["buyer_tax_no"]:
        for header_pat in (r"hizmet\s*alan", r"kirac[ıi]", r"müşteri", r"mukellef"):
            hm = re.search(header_pat, text, re.IGNORECASE)
            if hm:
                after = text[hm.end():hm.end() + 400]
                vno_m = re.search(r"(?:t\.?\s*c\.?\s*kimlik\s*no|tckn|vkn|vergi\s*no)[\s:./]+(\d{10,11})",
                                  after, re.IGNORECASE)
                if vno_m:
                    result["buyer_tax_no"] = vno_m.group(1).strip()
                    break

    # --- Eksik alanları türet ---
    # Önce vat_amount ile: net = total - vat_amount (her belge tipi için geçerli)
    if result["total_amount"] and not result["net_amount"] and result["vat_amount"]:
        result["net_amount"] = round(result["total_amount"] - result["vat_amount"], 2)
    # Fallback: tek oran varsa net = total / (1 + rate)
    elif result["total_amount"] and not result["net_amount"] and result["vat_rate"] and not isinstance(result["vat_rate"], list):
        result["net_amount"] = round(result["total_amount"] / (1 + result["vat_rate"]), 2)
    # KDV içermeyen belge (mesken kirası vb.): vat_amount ve vat_rate ikisi de None → net = total
    elif result["total_amount"] and not result["net_amount"] and result["vat_amount"] is None and result["vat_rate"] is None:
        result["net_amount"] = result["total_amount"]

    # total = net + vat_amount
    if result["net_amount"] and result["vat_amount"] and not result["total_amount"]:
        result["total_amount"] = round(result["net_amount"] + result["vat_amount"], 2)

    # --- Fallback: ödeme yöntemi sinyali ---
    # Türetme de başarısız olursa: ödeme yöntemi satırından hemen önceki tutarı al.
    # Fatura/SMM'de ödeme yöntemi yazmaz → bu fallback yalnızca fişlerde devreye girer.
    if not result["total_amount"]:
        _PAYMENT_SIGNALS = [
            r"\bkredi\s*kart[ıi]\b", r"\beft[-\s]?pos\b", r"\bnakit\b",
            r"\btemassiz\b", r"\bprovizyon\b", r"\bmaster\s*card\b", r"\bvisa\b",
            r"\bvakifbank\b", r"\bgaranti\b", r"\bisbank\b", r"\bziraat\b",
            r"\byapi\s*kredi\b", r"\bhalk\s*bank\b", r"\bqnb\b", r"\bing\s*bank\b",
        ]
        lines = lower.splitlines()
        payment_line_idx = None
        for i, line in enumerate(lines):
            if any(re.search(p, line) for p in _PAYMENT_SIGNALS):
                payment_line_idx = i
                break
        if payment_line_idx is not None:
            for line in reversed(lines[:payment_line_idx]):
                m = re.search(NUM, line)
                if m:
                    val = _parse_number(m.group(1))
                    if val and val > 1:
                        result["total_amount"] = val
                        break


    # --- Para birimi tespiti — keyword sayımı, semboller dahil değil ---
    _CURRENCY_KEYWORDS = {
        "USD": [r"\busd\b", r"\bdolar\b", r"\bdollar\b"],
        "EUR": [r"\beur\b", r"\beuro\b"],
        "GBP": [r"\bgbp\b", r"\bpound\b", r"\bsterling\b"],
        "TRY": [r"\btry\b", r"\btl\b", r"₺", r"\blira\b", r"\bturk(ish)?\s*lira\b"],
    }
    currency_counts = {code: 0 for code in _CURRENCY_KEYWORDS}
    for code, patterns in _CURRENCY_KEYWORDS.items():
        for pat in patterns:
            currency_counts[code] += len(re.findall(pat, lower))
    best = max(currency_counts, key=lambda c: currency_counts[c])
    if currency_counts[best] > 0 and best != "TRY":
        result["currency"] = best

    if result["net_amount"] and result["vat_rate"] and not result["vat_amount"] and not isinstance(result["vat_rate"], list):
        result["vat_amount"] = round(result["net_amount"] * result["vat_rate"], 2)

    # vat_rate yoksa net + vat'tan türet (en yakın bilinen orana yuvarla)
    if not result["vat_rate"] and result["net_amount"] and result["vat_amount"]:
        try:
            ratio = result["vat_amount"] / result["net_amount"]
            for rate in (0.01, 0.08, 0.10, 0.18, 0.20):
                if abs(ratio - rate) <= 0.01:
                    result["vat_rate"] = rate
                    break
        except ZeroDivisionError:
            pass

    if result["net_amount"] and result["vat_amount"] and not result["total_amount"]:
        result["total_amount"] = round(result["net_amount"] + result["vat_amount"], 2)

    return result


# ---------------------------------------------------------------------------
# Mock (API key yokken)
# ---------------------------------------------------------------------------

def _mock_extract() -> dict:
    import random
    from datetime import timedelta

    companies = ["Yıldız Teknoloji A.Ş.", "Demir İnşaat Ltd.", "Güneş Lojistik",
                 "Akar Danışmanlık", "Boğaziçi Yazılım", "Karadeniz Tarım Ltd."]
    smm_clients = ["Tekno Yazılım Ltd.", "Dijital Çözümler A.Ş.", "Beta Danışmanlık"]
    doc_date = date.today() - timedelta(days=random.randint(1, 30))
    net = round(random.uniform(500, 50_000), 2)
    vat_rate = 0.20
    vat = round(net * vat_rate, 2)
    is_smm = random.random() < 0.3
    stopaj_amount = round(net * 0.20, 2) if is_smm else None
    return {
        "company_name": random.choice(smm_clients if is_smm else companies),
        "doc_number": f"{'SMM' if is_smm else 'FTR'}-2024-{random.randint(1000, 9999)}",
        "doc_date": doc_date.isoformat(),
        "net_amount": net,
        "vat_rate": vat_rate,
        "vat_amount": vat,
        "vat_breakdown": None,
        "stopaj_amount": stopaj_amount,
        "total_amount": round(net + vat, 2),
        "currency": "TRY",
        "confidence": round(random.uniform(0.72, 0.98), 3),
    }
