"""Sentetik Türkçe belge üretici — Kira / Ekipman / Sözleşme.

Üretilen belgeler:
  - Kira sözleşmeleri (5 adet, A4 PDF, çok sayfalı, TBK md. 299 vd. tipik formatı)
  - Ekipman faturaları (5 adet, A4 PDF, VUK standart fatura formatı)
  - Hizmet sözleşmeleri (3 adet, A4 PDF, TBK md. 393-469 vekalet/eser sözleşme)

Çıktı:
  docs/synthetic/kira/kira_01.pdf
  docs/synthetic/ekipman/ekipman_01.pdf
  docs/synthetic/sozlesme/sozlesme_01.pdf
  ground_truth/synthetic/kira_01.json  (vs.)

Kullanım:
  cd arti/ocr_eval
  python scripts/generate_kira_ekipman_sozlesme.py
"""
from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

SCRIPT_DIR = Path(__file__).resolve().parent
EVAL_DIR = SCRIPT_DIR.parent
DOCS_DIR = EVAL_DIR / "docs" / "synthetic"
GT_DIR = EVAL_DIR / "ground_truth" / "synthetic"
(DOCS_DIR / "kira").mkdir(parents=True, exist_ok=True)
(DOCS_DIR / "ekipman").mkdir(parents=True, exist_ok=True)
(DOCS_DIR / "sozlesme").mkdir(parents=True, exist_ok=True)
GT_DIR.mkdir(parents=True, exist_ok=True)

random.seed(20260522)

# ---------------------------------------------------------------------------
# Fontlar — macOS sistem fontları (Türkçe karakter desteği)
# ---------------------------------------------------------------------------
FONT_DIR = "/System/Library/Fonts/Supplemental"
FONTS = {
    "Arial":      f"{FONT_DIR}/Arial.ttf",
    "ArialBold":  f"{FONT_DIR}/Arial Bold.ttf",
    "Times":      f"{FONT_DIR}/Times New Roman.ttf",
    "TimesBold":  f"{FONT_DIR}/Times New Roman Bold.ttf",
}
for name, path in FONTS.items():
    try:
        pdfmetrics.registerFont(TTFont(name, path))
    except Exception as e:
        print(f"[font] {name} yüklenemedi: {e}")

# ---------------------------------------------------------------------------
# Veri havuzları
# ---------------------------------------------------------------------------
TURKISH_NAMES = [
    ("Mehmet", "Yılmaz"), ("Ayşe", "Demir"), ("Mustafa", "Kaya"),
    ("Fatma", "Şahin"), ("Ahmet", "Çelik"), ("Emine", "Yıldız"),
    ("Hasan", "Öztürk"), ("Zeynep", "Aydın"), ("İbrahim", "Aslan"),
    ("Hatice", "Doğan"), ("Mehmet", "Arslan"), ("Elif", "Koç"),
    ("Murat", "Polat"), ("Selin", "Kurt"), ("Burak", "Erdoğan"),
]

COMPANIES_TECH = [
    "Akar Bilişim A.Ş.", "Yıldız Teknoloji Ltd. Şti.",
    "Boğaziçi Yazılım Hizmetleri Ltd.", "Karadeniz Sistem A.Ş.",
    "Marmara Dijital Çözümler Ltd.", "Anadolu Yazılım A.Ş.",
    "Egeli Bilgi Teknolojileri Ltd.", "Toros IT Servisleri A.Ş.",
]

COMPANIES_OFFICE = [
    "Atlas Ofis Ekipmanları Ltd. Şti.", "Mavi Büro Donanım A.Ş.",
    "Kervan Teknoloji Ticaret Ltd.", "Mercan Bilgisayar Sistemleri A.Ş.",
    "Vega Elektronik San. Tic. Ltd.",
]

COMPANIES_SERVICE = [
    "Kuzey Danışmanlık A.Ş.", "Pusula Yönetim Danışmanlığı Ltd.",
    "Akademi Eğitim Hizmetleri A.Ş.", "Ufuk Mali Müşavirlik Ltd.",
    "Hedef Mühendislik ve Danışmanlık A.Ş.",
]

VERGI_DAIRELERI = [
    "Kadıköy Vergi Dairesi", "Beşiktaş Vergi Dairesi",
    "Çankaya Vergi Dairesi", "Bornova Vergi Dairesi",
    "Beyoğlu Vergi Dairesi", "Şişli Vergi Dairesi",
    "Konak Vergi Dairesi", "Etiler Vergi Dairesi",
]

DISTRICTS_IST = ["Kadıköy", "Beşiktaş", "Şişli", "Beyoğlu", "Üsküdar", "Maltepe"]
STREETS_IST = ["Bağdat Caddesi", "Barbaros Bulvarı", "Halaskargazi Caddesi",
               "Mecidiyeköy Caddesi", "Atatürk Caddesi", "Cumhuriyet Caddesi"]

BANKS = ["Türkiye İş Bankası", "Garanti BBVA", "Akbank",
         "Yapı Kredi", "QNB Finansbank", "Ziraat Bankası"]

EQUIPMENT_ITEMS = [
    ("Lenovo ThinkPad X1 Carbon Gen 11 Notebook", 1, 45000.00),
    ("Apple MacBook Pro 14 inch M3 Pro", 1, 78000.00),
    ("Dell Latitude 7440 Notebook 14 inch", 1, 38500.00),
    ("HP EliteBook 840 G10 Notebook", 1, 42000.00),
    ("Logitech MX Master 3S Kablosuz Mouse", 2, 2500.00),
    ("Logitech MX Keys S Kablosuz Klavye", 1, 3800.00),
    ("Dell UltraSharp U2723QE 27 inch 4K Monitör", 2, 18500.00),
    ("LG 32UN880-B 32 inch Ergo 4K UHD Monitör", 1, 22000.00),
    ("HP LaserJet Pro M404dn Yazıcı", 1, 8500.00),
    ("Brother HL-L8360CDW Renkli Lazer Yazıcı", 1, 14500.00),
    ("Cisco Catalyst 1000 24 Port Yönetilebilir Switch", 1, 12500.00),
    ("Ubiquiti UniFi 6 Pro Access Point", 2, 4200.00),
    ("Samsung 990 Pro 2TB NVMe M.2 SSD", 3, 3500.00),
    ("WD Black SN850X 1TB Gaming SSD", 2, 2200.00),
    ("APC Smart-UPS 1500VA LCD Kesintisiz Güç Kaynağı", 1, 18000.00),
    ("Jabra Evolve2 75 USB-C Bluetooth Kulaklık", 2, 6800.00),
]


def rand_name() -> tuple[str, str]:
    return random.choice(TURKISH_NAMES)


def rand_tckn() -> str:
    return "".join(str(random.randint(1, 9)) for _ in range(11))


def rand_vkn() -> str:
    return "".join(str(random.randint(1, 9)) for _ in range(10))


def rand_iban() -> str:
    # TR + 24 hane
    return "TR" + "".join(str(random.randint(0, 9)) for _ in range(24))


def rand_address() -> str:
    district = random.choice(DISTRICTS_IST)
    street = random.choice(STREETS_IST)
    no = random.randint(1, 250)
    daire = random.randint(1, 20)
    return f"{street} No: {no}/{daire}, {district}/İstanbul"


def rand_phone() -> str:
    return f"0{random.randint(530, 549)} {random.randint(100,999)} {random.randint(10,99)} {random.randint(10,99)}"


def fmt_money(amount: float) -> str:
    """1234567.89 → '1.234.567,89'"""
    int_part = f"{int(amount):,}".replace(",", ".")
    dec_part = f"{amount:.2f}".split(".")[1]
    return f"{int_part},{dec_part}"


def num_to_turkish_words(n: int) -> str:
    """Kaba 'yazıyla' çevirici — küçük tutarlar için yeter."""
    ones = ["", "Bir", "İki", "Üç", "Dört", "Beş", "Altı", "Yedi", "Sekiz", "Dokuz"]
    tens = ["", "On", "Yirmi", "Otuz", "Kırk", "Elli", "Altmış", "Yetmiş", "Seksen", "Doksan"]
    if n == 0:
        return "Sıfır"
    parts = []
    if n >= 1_000_000:
        m = n // 1_000_000
        parts.append(_under_thousand(m, ones, tens) + " Milyon")
        n %= 1_000_000
    if n >= 1000:
        k = n // 1000
        if k == 1:
            parts.append("Bin")
        else:
            parts.append(_under_thousand(k, ones, tens) + " Bin")
        n %= 1000
    if n > 0:
        parts.append(_under_thousand(n, ones, tens))
    return " ".join(parts).strip()


def _under_thousand(n: int, ones, tens) -> str:
    parts = []
    if n >= 100:
        h = n // 100
        if h == 1:
            parts.append("Yüz")
        else:
            parts.append(ones[h] + " Yüz")
        n %= 100
    if n >= 10:
        parts.append(tens[n // 10])
        n %= 10
    if n > 0:
        parts.append(ones[n])
    return " ".join(parts)


# ---------------------------------------------------------------------------
# Kira Sözleşmesi
# ---------------------------------------------------------------------------
def build_kira(doc_id: str) -> dict:
    """Kira sözleşmesi PDF'i ve ground truth'unu üretir."""
    # Taraflar
    veren_first, veren_last = rand_name()
    veren_name = f"{veren_first} {veren_last}"
    veren_tckn = rand_tckn()
    veren_address = rand_address()
    veren_iban = rand_iban()
    veren_bank = random.choice(BANKS)

    kiraci_first, kiraci_last = rand_name()
    kiraci_name = f"{kiraci_first} {kiraci_last}"
    kiraci_tckn = rand_tckn()
    kiraci_address = rand_address()

    # Kiralanan
    kiralanan_district = random.choice(DISTRICTS_IST)
    kiralanan_street = random.choice(STREETS_IST)
    kiralanan_no = random.randint(1, 250)
    kiralanan_daire = random.randint(1, 20)
    kiralanan_address = f"{kiralanan_street} No: {kiralanan_no} Daire: {kiralanan_daire}, {kiralanan_district}/İstanbul"
    ada = random.randint(100, 9999)
    parsel = random.randint(1, 200)

    # Tutarlar
    aylik_kira = random.choice([12000, 15000, 18000, 22000, 28000, 35000, 42000])
    depozito = aylik_kira * 2
    yillik_kira = aylik_kira * 12

    # Tarihler
    baslangic = date(2026, random.randint(1, 5), random.randint(1, 28))
    bitis = baslangic.replace(year=baslangic.year + 1)

    # PDF üret
    pdf_path = DOCS_DIR / "kira" / f"{doc_id}.pdf"
    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    W, H = A4

    def write_paragraph(c, text: str, x: float, y: float, max_width: float, font="Times", size=10, leading=14) -> float:
        c.setFont(font, size)
        words = text.split()
        line = ""
        for w in words:
            test = (line + " " + w).strip()
            if c.stringWidth(test, font, size) <= max_width:
                line = test
            else:
                c.drawString(x, y, line)
                y -= leading
                line = w
        if line:
            c.drawString(x, y, line)
            y -= leading
        return y

    # Sayfa 1
    c.setFont("TimesBold", 16)
    c.drawCentredString(W/2, H - 2*cm, "KİRA SÖZLEŞMESİ")
    c.setFont("Times", 10)
    c.drawCentredString(W/2, H - 2.7*cm, f"Sözleşme Tarihi: {baslangic.strftime('%d.%m.%Y')}")

    y = H - 4*cm
    margin = 2*cm
    max_w = W - 2*margin

    # Madde 1 — Taraflar
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 1 — TARAFLAR")
    y -= 0.6*cm
    c.setFont("Times", 10)
    c.drawString(margin, y, "1.1. KİRAYA VEREN (MAL SAHİBİ):")
    y -= 0.5*cm
    c.drawString(margin + 0.5*cm, y, f"Ad Soyad : {veren_name}")
    y -= 0.45*cm
    c.drawString(margin + 0.5*cm, y, f"T.C. Kimlik No : {veren_tckn}")
    y -= 0.45*cm
    c.drawString(margin + 0.5*cm, y, f"Adres : {veren_address}")
    y -= 0.7*cm

    c.drawString(margin, y, "1.2. KİRACI:")
    y -= 0.5*cm
    c.drawString(margin + 0.5*cm, y, f"Ad Soyad : {kiraci_name}")
    y -= 0.45*cm
    c.drawString(margin + 0.5*cm, y, f"T.C. Kimlik No : {kiraci_tckn}")
    y -= 0.45*cm
    c.drawString(margin + 0.5*cm, y, f"Adres : {kiraci_address}")
    y -= 0.8*cm

    # Madde 2 — Kiralanan
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 2 — KİRALANAN ŞEYİN NİTELİĞİ")
    y -= 0.6*cm
    y = write_paragraph(c,
        f"İşbu sözleşmeye konu kiralanan taşınmaz; {kiralanan_address} adresinde "
        f"bulunan, tapunun {ada} ada {parsel} parsel numarasında kayıtlı mesken "
        f"vasfındaki bağımsız bölümdür.",
        margin, y, max_w)
    y -= 0.4*cm

    # Madde 3 — Kira Bedeli
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 3 — KİRA BEDELİ VE ÖDEME ŞEKLİ")
    y -= 0.6*cm
    c.setFont("Times", 10)
    c.drawString(margin, y, f"Aylık Kira Bedeli : {fmt_money(aylik_kira)} TL")
    y -= 0.45*cm
    c.drawString(margin, y, f"Yıllık Kira Bedeli : {fmt_money(yillik_kira)} TL")
    y -= 0.45*cm
    c.drawString(margin, y, f"(Yazıyla aylık : {num_to_turkish_words(aylik_kira)} Türk Lirası)")
    y -= 0.45*cm
    y = write_paragraph(c,
        f"Kira bedeli her ayın ilk 5 günü içerisinde kiraya verenin {veren_bank} bankası "
        f"nezdindeki {veren_iban} IBAN numaralı hesabına yatırılacaktır.",
        margin, y, max_w)

    # Madde 4 — Süre
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 4 — KİRA SÜRESİ")
    y -= 0.6*cm
    y = write_paragraph(c,
        f"Kira süresi 1 (bir) yıl olup; başlangıç tarihi {baslangic.strftime('%d.%m.%Y')}, "
        f"bitiş tarihi {bitis.strftime('%d.%m.%Y')}'dir. Süre sonunda taraflarca "
        f"feshedilmediği takdirde sözleşme aynı şartlarla uzar.",
        margin, y, max_w)

    # Madde 5 — Depozito
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 5 — DEPOZİTO VE TEMİNAT")
    y -= 0.6*cm
    y = write_paragraph(c,
        f"Kiracı, sözleşmenin imzası ile birlikte 2 aylık kira bedeli olan "
        f"{fmt_money(depozito)} TL'yi depozito olarak kiraya verene nakden ödemiştir. "
        f"Depozito sözleşmenin sona ermesi halinde, kiralananın hasarsız teslimi "
        f"şartıyla iade edilecektir.",
        margin, y, max_w)

    # Sayfa 2
    c.showPage()
    y = H - 2*cm

    # Madde 6 — Kullanım amacı
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 6 — KULLANIM AMACI")
    y -= 0.6*cm
    y = write_paragraph(c,
        "Kiralanan, kiracı ve ailesi tarafından münhasıran mesken (konut) olarak "
        "kullanılacaktır. Başka bir amaçla kullanılması yasaktır.",
        margin, y, max_w)

    # Madde 7 — Aidat & Faturalar
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 7 — AİDAT, ELEKTRİK, SU, DOĞALGAZ VE DİĞER GİDERLER")
    y -= 0.6*cm
    y = write_paragraph(c,
        "Elektrik, su, doğalgaz, internet, telefon abonelikleri kiracı adına alınacak "
        "ve kullanım bedelleri kiracı tarafından ödenecektir. Apartman aidatı kiracıya "
        "aittir. Bina yenileme, çatı, asansör gibi ana yapıyla ilgili masraflar mal "
        "sahibine aittir.",
        margin, y, max_w)

    # Madde 8 — Tadilat
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 8 — TADİLAT VE TAMİRAT")
    y -= 0.6*cm
    y = write_paragraph(c,
        "Kiracı, kiralananda kiraya verenin yazılı onayı olmaksızın tadilat yapamaz. "
        "Olağan kullanımdan doğan küçük tamirler kiracıya aittir.",
        margin, y, max_w)

    # Madde 9 — Tahliye
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 9 — TAHLİYE")
    y -= 0.6*cm
    y = write_paragraph(c,
        "Türk Borçlar Kanunu'nun ilgili hükümleri saklı kalmak kaydıyla, sözleşmenin "
        "sona ermesi halinde kiracı kiralananı hasarsız olarak tahliye edip teslim "
        "edecektir.",
        margin, y, max_w)

    # Madde 10 — Yetkili Mahkeme
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 10 — UYUŞMAZLIKLARIN ÇÖZÜMÜ")
    y -= 0.6*cm
    y = write_paragraph(c,
        "İşbu sözleşmeden doğacak uyuşmazlıklarda İstanbul Mahkemeleri ve İcra "
        "Daireleri yetkilidir.",
        margin, y, max_w)

    # İmza bloku
    y -= 1.5*cm
    c.setFont("TimesBold", 10)
    c.drawString(margin, y, "KİRAYA VEREN")
    c.drawString(W - margin - 4*cm, y, "KİRACI")
    y -= 0.5*cm
    c.setFont("Times", 10)
    c.drawString(margin, y, veren_name)
    c.drawString(W - margin - 4*cm, y, kiraci_name)
    y -= 0.4*cm
    c.drawString(margin, y, "(İmza)")
    c.drawString(W - margin - 4*cm, y, "(İmza)")

    c.save()

    # Ground truth — kira sözleşmesi alanları
    # Konvansiyon: total = net = aylık kira (mesken kirası KDV'siz),
    # company_name = kiraya veren, seller_tax_no = kiraya verenin TCKN,
    # buyer_tax_no = kiracının TCKN
    gt = {
        "company_name": veren_name,
        "doc_number": None,            # Kira sözleşmesinde belge no yok
        "doc_date": baslangic.isoformat(),
        "seller_tax_no": veren_tckn,
        "vat_rate": None,              # Mesken kirası KDV'siz
        "vat_amount": None,
        "total_amount": float(aylik_kira),
        "currency": "TRY",
        "net_amount": float(aylik_kira),
        "buyer_name": kiraci_name,
        "buyer_tax_no": kiraci_tckn,
        "stopaj_amount": None,
    }
    return gt


# ---------------------------------------------------------------------------
# Ekipman Faturası
# ---------------------------------------------------------------------------
def build_ekipman(doc_id: str) -> dict:
    seller_name = random.choice(COMPANIES_TECH + COMPANIES_OFFICE)
    seller_vkn = rand_vkn()
    seller_vd = random.choice(VERGI_DAIRELERI)
    seller_address = rand_address()
    seller_phone = rand_phone()

    buyer_first, buyer_last = rand_name()
    buyer_name = f"{buyer_first} {buyer_last}"
    buyer_vkn = rand_tckn()  # Bireysel müşteri için TCKN
    buyer_vd = random.choice(VERGI_DAIRELERI)
    buyer_address = rand_address()

    fatura_no = f"GIB-2026-{random.randint(100000, 999999)}"
    fatura_date = date(2026, random.randint(1, 5), random.randint(1, 28))
    fatura_time = f"{random.randint(9,17):02d}:{random.randint(0,59):02d}"

    # 1-4 kalem ekipman
    n_items = random.randint(1, 4)
    items = random.sample(EQUIPMENT_ITEMS, n_items)
    line_items = []
    subtotal = 0.0
    for desc, qty, unit_price in items:
        line_total = round(qty * unit_price, 2)
        line_items.append((desc, qty, unit_price, line_total))
        subtotal += line_total

    vat_rate = 0.20
    vat_amount = round(subtotal * vat_rate, 2)
    total = round(subtotal + vat_amount, 2)

    pdf_path = DOCS_DIR / "ekipman" / f"{doc_id}.pdf"
    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    W, H = A4
    margin = 1.5*cm

    # Üst — Satıcı (sol) + Fatura bilgisi (sağ)
    y_top = H - margin
    c.setFont("ArialBold", 14)
    c.drawString(margin, y_top, seller_name)
    c.setFont("Arial", 9)
    c.drawString(margin, y_top - 0.5*cm, f"Vergi Dairesi: {seller_vd}")
    c.drawString(margin, y_top - 0.95*cm, f"VKN: {seller_vkn}")
    c.drawString(margin, y_top - 1.4*cm, f"Adres: {seller_address}")
    c.drawString(margin, y_top - 1.85*cm, f"Tel: {seller_phone}")

    # Fatura bilgisi sağ üst — daha geniş alan, taşmasın
    c.setFont("ArialBold", 18)
    c.drawRightString(W - margin, y_top, "FATURA")
    c.setFont("Arial", 9)
    c.drawRightString(W - margin, y_top - 0.6*cm, f"Fatura No: {fatura_no}")
    c.drawRightString(W - margin, y_top - 1.05*cm, f"Tarih: {fatura_date.strftime('%d.%m.%Y')}")
    c.drawRightString(W - margin, y_top - 1.5*cm, f"Saat: {fatura_time}")
    c.drawRightString(W - margin, y_top - 1.95*cm, "Senaryo: e-Arşiv Fatura")

    # Çizgi
    c.line(margin, y_top - 2.5*cm, W - margin, y_top - 2.5*cm)

    # Alıcı bilgisi
    y = y_top - 3.0*cm
    c.setFont("ArialBold", 10)
    c.drawString(margin, y, "SAYIN")
    c.setFont("Arial", 10)
    c.drawString(margin, y - 0.5*cm, buyer_name)
    c.drawString(margin, y - 0.95*cm, f"Vergi Dairesi: {buyer_vd}")
    c.drawString(margin, y - 1.4*cm, f"VKN/TCKN: {buyer_vkn}")
    c.drawString(margin, y - 1.85*cm, f"Adres: {buyer_address}")

    # Tablo başlık
    y_table = y - 3.0*cm
    c.setFont("ArialBold", 9)
    c.drawString(margin, y_table, "Sıra")
    c.drawString(margin + 1.2*cm, y_table, "Açıklama")
    c.drawString(margin + 10*cm, y_table, "Miktar")
    c.drawString(margin + 11.8*cm, y_table, "Birim")
    c.drawString(margin + 13.4*cm, y_table, "B. Fiyat")
    c.drawRightString(W - margin, y_table, "Tutar")
    c.line(margin, y_table - 0.15*cm, W - margin, y_table - 0.15*cm)

    # Tablo satırları
    y_row = y_table - 0.6*cm
    c.setFont("Arial", 9)
    for i, (desc, qty, up, lt) in enumerate(line_items, 1):
        c.drawString(margin, y_row, str(i))
        # Açıklama uzunsa kes
        desc_short = desc if len(desc) < 55 else desc[:52] + "..."
        c.drawString(margin + 1.2*cm, y_row, desc_short)
        c.drawString(margin + 10*cm, y_row, str(qty))
        c.drawString(margin + 11.8*cm, y_row, "Adet")
        c.drawString(margin + 13.4*cm, y_row, fmt_money(up))
        c.drawRightString(W - margin, y_row, fmt_money(lt))
        y_row -= 0.55*cm

    # Toplam kutusu
    y_tot = y_row - 1*cm
    c.line(margin + 9*cm, y_tot + 0.3*cm, W - margin, y_tot + 0.3*cm)
    c.setFont("Arial", 10)
    c.drawString(margin + 9*cm, y_tot, "Mal/Hizmet Toplam Tutar:")
    c.drawRightString(W - margin, y_tot, f"{fmt_money(subtotal)} TL")
    y_tot -= 0.55*cm
    c.drawString(margin + 9*cm, y_tot, "Hesaplanan KDV (%20):")
    c.drawRightString(W - margin, y_tot, f"{fmt_money(vat_amount)} TL")
    y_tot -= 0.5*cm
    c.line(margin + 9*cm, y_tot + 0.2*cm, W - margin, y_tot + 0.2*cm)
    c.setFont("ArialBold", 11)
    c.drawString(margin + 9*cm, y_tot - 0.1*cm, "Ödenecek Tutar:")
    c.drawRightString(W - margin, y_tot - 0.1*cm, f"{fmt_money(total)} TL")

    # Yazıyla
    c.setFont("Arial", 9)
    c.drawString(margin, y_tot - 1.5*cm,
                 f"Yalnız: {num_to_turkish_words(int(total))} Türk Lirası "
                 f"{int(round((total - int(total))*100))} Kuruş")

    # Alt not
    c.setFont("Arial", 8)
    c.drawString(margin, margin + 0.5*cm,
                 "Bu fatura 213 sayılı VUK ve KDV Kanunu hükümlerine göre düzenlenmiştir.")

    c.save()

    gt = {
        "company_name": seller_name,
        "doc_number": fatura_no,
        "doc_date": fatura_date.isoformat(),
        "seller_tax_no": seller_vkn,
        "vat_rate": vat_rate,
        "vat_amount": vat_amount,
        "total_amount": total,
        "currency": "TRY",
        "net_amount": round(subtotal, 2),
        "buyer_name": buyer_name,
        "buyer_tax_no": buyer_vkn,
        "stopaj_amount": None,
    }
    return gt


# ---------------------------------------------------------------------------
# Hizmet/Danışmanlık Sözleşmesi
# ---------------------------------------------------------------------------
def build_sozlesme(doc_id: str) -> dict:
    hv_name = random.choice(COMPANIES_SERVICE)
    hv_vkn = rand_vkn()
    hv_vd = random.choice(VERGI_DAIRELERI)
    hv_address = rand_address()

    ha_first, ha_last = rand_name()
    ha_name = f"{ha_first} {ha_last}"
    ha_tckn = rand_tckn()
    ha_address = rand_address()

    # Sözleşme — bazılarında tutar açık, bazılarında dolaylı
    has_amount = random.random() > 0.3  # %70 ihtimal tutar açık
    if has_amount:
        net = random.choice([25000, 40000, 60000, 85000, 120000])
        vat_amount = round(net * 0.20, 2)
        total = round(net + vat_amount, 2)
        # Bazı sözleşmelerde stopaj kesintisi var (SMM düzenlenecek)
        has_stopaj = random.random() > 0.5
        stopaj = round(net * 0.20, 2) if has_stopaj else None
    else:
        net = None
        vat_amount = None
        total = None
        stopaj = None

    sozlesme_no = f"SOZ-2026-{random.randint(1000, 9999)}"
    sozlesme_date = date(2026, random.randint(1, 5), random.randint(1, 28))
    sure_ay = random.choice([3, 6, 12])
    bitis = sozlesme_date.replace(year=sozlesme_date.year + (1 if sure_ay == 12 else 0),
                                   month=((sozlesme_date.month - 1 + sure_ay) % 12) + 1)

    konu_list = [
        ("yazılım geliştirme danışmanlığı",
         "mobil ve web tabanlı yazılım projelerinde mimari tasarım, kod kalitesi denetimi ve teknik liderlik"),
        ("mali müşavirlik hizmetleri",
         "muhasebe kayıtlarının tutulması, vergi beyanlarının hazırlanması ve mali raporlamanın yönetimi"),
        ("dijital pazarlama danışmanlığı",
         "marka stratejisi, sosyal medya yönetimi ve dijital reklam kampanyalarının planlanması ve yürütülmesi"),
        ("eğitim ve mentorluk hizmetleri",
         "kurumsal çalışanlara yönelik teknik eğitim modüllerinin hazırlanması ve aktif eğitim verilmesi"),
        ("kurumsal yönetim danışmanlığı",
         "iş süreçlerinin analizi, organizasyon yapısının iyileştirilmesi ve performans yönetimi sistemlerinin kurulması"),
    ]
    konu_kisa, konu_detay = random.choice(konu_list)

    pdf_path = DOCS_DIR / "sozlesme" / f"{doc_id}.pdf"
    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    W, H = A4
    margin = 2*cm
    max_w = W - 2*margin

    def write_paragraph(c, text, x, y, max_width, font="Times", size=10, leading=14):
        c.setFont(font, size)
        words = text.split()
        line = ""
        for w in words:
            test = (line + " " + w).strip()
            if c.stringWidth(test, font, size) <= max_width:
                line = test
            else:
                c.drawString(x, y, line)
                y -= leading
                line = w
        if line:
            c.drawString(x, y, line)
            y -= leading
        return y

    # Başlık
    c.setFont("TimesBold", 16)
    c.drawCentredString(W/2, H - 2*cm, "HİZMET SÖZLEŞMESİ")
    c.setFont("Times", 10)
    c.drawCentredString(W/2, H - 2.7*cm, f"Sözleşme No: {sozlesme_no}   Tarih: {sozlesme_date.strftime('%d.%m.%Y')}")

    y = H - 4*cm

    # Madde 1
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 1 — TARAFLAR")
    y -= 0.6*cm
    c.setFont("Times", 10)
    c.drawString(margin, y, "1.1. HİZMET VEREN:")
    y -= 0.45*cm
    c.drawString(margin + 0.5*cm, y, f"Unvan: {hv_name}")
    y -= 0.4*cm
    c.drawString(margin + 0.5*cm, y, f"Vergi Dairesi / VKN: {hv_vd} / {hv_vkn}")
    y -= 0.4*cm
    c.drawString(margin + 0.5*cm, y, f"Adres: {hv_address}")
    y -= 0.6*cm
    c.drawString(margin, y, "1.2. HİZMET ALAN (MÜŞTERİ):")
    y -= 0.45*cm
    c.drawString(margin + 0.5*cm, y, f"Ad Soyad: {ha_name}")
    y -= 0.4*cm
    c.drawString(margin + 0.5*cm, y, f"T.C. Kimlik No: {ha_tckn}")
    y -= 0.4*cm
    c.drawString(margin + 0.5*cm, y, f"Adres: {ha_address}")
    y -= 0.8*cm

    # Madde 2
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 2 — SÖZLEŞMENİN KONUSU")
    y -= 0.6*cm
    y = write_paragraph(c,
        f"İşbu sözleşmenin konusu; hizmet verenin, hizmet alana {konu_kisa} "
        f"kapsamında {konu_detay} hususlarında profesyonel hizmet sunmasıdır.",
        margin, y, max_w)
    y -= 0.3*cm

    # Madde 3
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 3 — HİZMETİN KAPSAMI")
    y -= 0.6*cm
    c.setFont("Times", 10)
    items_3 = [
        "Müşterinin talep ve ihtiyaçlarının detaylı analizi",
        "Plan ve raporların hazırlanarak müşterinin onayına sunulması",
        "Uygulama aşamasının yürütülmesi ve takibi",
        "Aylık dönemsel ilerleme raporlarının paylaşılması",
    ]
    for i, item in enumerate(items_3, 1):
        c.drawString(margin + 0.3*cm, y, f"3.{i}. {item}")
        y -= 0.45*cm
    y -= 0.3*cm

    # Madde 4
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 4 — SÖZLEŞMENİN SÜRESİ")
    y -= 0.6*cm
    y = write_paragraph(c,
        f"Sözleşme süresi {sure_ay} (yazıyla {num_to_turkish_words(sure_ay).lower()}) aydır. "
        f"Başlangıç tarihi {sozlesme_date.strftime('%d.%m.%Y')} olup; bitiş tarihi "
        f"{bitis.strftime('%d.%m.%Y')}'dir. Taraflar mutabakatı ile süre uzatılabilir.",
        margin, y, max_w)

    # Madde 5 — Ücret
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 5 — ÜCRET VE ÖDEME ŞARTLARI")
    y -= 0.6*cm
    c.setFont("Times", 10)
    if has_amount:
        c.drawString(margin, y, f"Toplam Hizmet Bedeli (KDV Hariç): {fmt_money(net)} TL")
        y -= 0.45*cm
        c.drawString(margin, y, f"Hesaplanan KDV (%20): {fmt_money(vat_amount)} TL")
        y -= 0.45*cm
        c.drawString(margin, y, f"Genel Toplam: {fmt_money(total)} TL")
        y -= 0.45*cm
        if stopaj:
            c.drawString(margin, y, f"Gelir Vergisi Stopajı (%20): {fmt_money(stopaj)} TL")
            y -= 0.45*cm
        c.drawString(margin, y, "Ödeme: Sözleşme süresince eşit aylık taksitler halinde.")
    else:
        y = write_paragraph(c,
            "Hizmet bedeli, hizmet veren tarafından düzenlenecek olan Serbest Meslek "
            "Makbuzu (SMM) ile aylık olarak belgelenecek ve müşteri tarafından SMM'de "
            "belirtilen tutar üzerinden ödenecektir.",
            margin, y, max_w)

    # Sayfa 2
    c.showPage()
    y = H - 2*cm

    # Madde 6
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 6 — GİZLİLİK")
    y -= 0.6*cm
    y = write_paragraph(c,
        "Taraflar, sözleşme süresince ve sonrasında öğrendikleri birbirlerine ait ticari, "
        "mali ve teknik bilgileri üçüncü kişilere açıklamayacaklarını kabul ve taahhüt "
        "ederler.",
        margin, y, max_w)
    y -= 0.3*cm

    # Madde 7
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 7 — FİKRİ MÜLKİYET HAKLARI")
    y -= 0.6*cm
    y = write_paragraph(c,
        "Hizmet kapsamında üretilen tüm çıktı ve eserlerin fikri mülkiyet hakkı, ücretin "
        "tam olarak ödenmesinin ardından müşteriye devredilmiş sayılır.",
        margin, y, max_w)
    y -= 0.3*cm

    # Madde 8
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 8 — SÖZLEŞMENİN FESHİ")
    y -= 0.6*cm
    y = write_paragraph(c,
        "Taraflardan herhangi biri, 30 (otuz) gün önceden yazılı bildirimde bulunmak "
        "şartı ile sözleşmeyi tek taraflı olarak feshedebilir.",
        margin, y, max_w)
    y -= 0.3*cm

    # Madde 9
    c.setFont("TimesBold", 11)
    c.drawString(margin, y, "MADDE 9 — UYUŞMAZLIKLARIN ÇÖZÜMÜ")
    y -= 0.6*cm
    y = write_paragraph(c,
        "İşbu sözleşmeden doğacak uyuşmazlıklarda İstanbul Mahkemeleri ve İcra Daireleri "
        "yetkilidir.",
        margin, y, max_w)

    # İmza
    y -= 1.5*cm
    c.setFont("TimesBold", 10)
    c.drawString(margin, y, "HİZMET VEREN")
    c.drawString(W - margin - 4*cm, y, "HİZMET ALAN")
    y -= 0.5*cm
    c.setFont("Times", 10)
    c.drawString(margin, y, hv_name)
    c.drawString(W - margin - 4*cm, y, ha_name)
    y -= 0.4*cm
    c.drawString(margin, y, "(İmza ve Kaşe)")
    c.drawString(W - margin - 4*cm, y, "(İmza)")

    c.save()

    gt = {
        "company_name": hv_name,
        "doc_number": sozlesme_no,
        "doc_date": sozlesme_date.isoformat(),
        "seller_tax_no": hv_vkn,
        "vat_rate": 0.20 if has_amount else None,
        "vat_amount": vat_amount,
        "total_amount": total,
        "currency": "TRY",
        "net_amount": float(net) if net is not None else None,
        "buyer_name": ha_name,
        "buyer_tax_no": ha_tckn,
        "stopaj_amount": stopaj,
    }
    return gt


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    generated = []

    for i in range(1, 6):
        doc_id = f"kira_{i:02d}"
        gt = build_kira(doc_id)
        (GT_DIR / f"{doc_id}.json").write_text(
            json.dumps(gt, ensure_ascii=False, indent=2)
        )
        generated.append(doc_id)
        print(f"  ✓ {doc_id}.pdf")

    for i in range(1, 6):
        doc_id = f"ekipman_{i:02d}"
        gt = build_ekipman(doc_id)
        (GT_DIR / f"{doc_id}.json").write_text(
            json.dumps(gt, ensure_ascii=False, indent=2)
        )
        generated.append(doc_id)
        print(f"  ✓ {doc_id}.pdf")

    for i in range(1, 4):
        doc_id = f"sozlesme_{i:02d}"
        gt = build_sozlesme(doc_id)
        (GT_DIR / f"{doc_id}.json").write_text(
            json.dumps(gt, ensure_ascii=False, indent=2)
        )
        generated.append(doc_id)
        print(f"  ✓ {doc_id}.pdf")

    print(f"\n  Toplam: {len(generated)} belge oluşturuldu.")
    print(f"  Belgeler: {DOCS_DIR}")
    print(f"  Ground truth: {GT_DIR}")


if __name__ == "__main__":
    main()
