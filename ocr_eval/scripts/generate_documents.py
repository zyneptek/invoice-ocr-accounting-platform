"""
OCR Eval — Sentetik Türkçe belge üretici (100 belge)

Tipler: fatura (33), SMM (25), perakende fiş (25), gider pusulası (17)
Templateler: her tip için 4 farklı layout
Fontlar: Arial, Times, Tahoma, Verdana, Trebuchet (+ Courier fişler için)
Zorluk: easy (clean) / medium (hafif gürültü) / hard (eğik + bulanık)
Format: PDF (60) + PNG (40)

Çıktı:
  ocr_eval/docs/<doc_id>.pdf|png
  ocr_eval/ground_truth/<doc_id>.json
  ocr_eval/manifest.json
"""

from __future__ import annotations

import io
import json
import random
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

import fitz  # PyMuPDF
from PIL import Image, ImageEnhance, ImageFilter
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

# ----------------------------------------------------------------------------
# Yollar / config
# ----------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
EVAL_DIR = SCRIPT_DIR.parent
DOCS_DIR = EVAL_DIR / "docs"
GT_DIR = EVAL_DIR / "ground_truth"
DOCS_DIR.mkdir(parents=True, exist_ok=True)
GT_DIR.mkdir(parents=True, exist_ok=True)

random.seed(20260509)
TODAY = date(2026, 5, 9)

# ----------------------------------------------------------------------------
# Fontlar
# ----------------------------------------------------------------------------
FONT_DIR = "/System/Library/Fonts/Supplemental"
FONT_FILES = {
    "Arial":     f"{FONT_DIR}/Arial.ttf",
    "ArialBold": f"{FONT_DIR}/Arial Bold.ttf",
    "Times":     f"{FONT_DIR}/Times New Roman.ttf",
    "TimesBold": f"{FONT_DIR}/Times New Roman Bold.ttf",
    "Tahoma":    f"{FONT_DIR}/Tahoma.ttf",
    "TahomaBold":f"{FONT_DIR}/Tahoma Bold.ttf",
    "Verdana":   f"{FONT_DIR}/Verdana.ttf",
    "VerdanaBold":f"{FONT_DIR}/Verdana Bold.ttf",
    "Trebuchet": f"{FONT_DIR}/Trebuchet MS.ttf",
    "TrebuchetBold": f"{FONT_DIR}/Trebuchet MS Bold.ttf",
    "Courier":   f"{FONT_DIR}/Courier New.ttf",
    "CourierBold":f"{FONT_DIR}/Courier New Bold.ttf",
}

for name, path in FONT_FILES.items():
    pdfmetrics.registerFont(TTFont(name, path))

INVOICE_FONTS = ["Arial", "Times", "Tahoma", "Verdana", "Trebuchet"]
RECEIPT_FONTS = ["Courier", "Tahoma"]

BOLD_OF = {
    "Arial": "ArialBold", "Times": "TimesBold", "Tahoma": "TahomaBold",
    "Verdana": "VerdanaBold", "Trebuchet": "TrebuchetBold", "Courier": "CourierBold",
}

# ----------------------------------------------------------------------------
# Freelancer
# ----------------------------------------------------------------------------
DENIZ = {
    "name": "Deniz Aktaş",
    "tckn": "34567890123",
    "address": "Caferağa Mah. Moda Cad. No:42/5 Kadıköy/İstanbul",
    "iban": "TR12 0006 4000 0011 2345 6789 01",
    "phone": "+90 532 123 45 67",
    "email": "deniz.aktas@gmail.com",
}

# ----------------------------------------------------------------------------
# Tedarikçi havuzları
# ----------------------------------------------------------------------------
TECH_VENDORS = [
    {"name": "Yıldız Bilgi Teknolojileri A.Ş.",  "vkn": "1234567890", "addr": "Levent Mah. Büyükdere Cad. No:34 Şişli/İstanbul"},
    {"name": "Mavinet Yazılım Ltd. Şti.",         "vkn": "2345678901", "addr": "Karşıyaka Mah. Cemal Gürsel Cad. No:128 İzmir"},
    {"name": "Datasoft Bilgisayar Ltd. Şti.",     "vkn": "3456789012", "addr": "Çankaya Mah. Tunalı Hilmi Cad. No:64/3 Ankara"},
    {"name": "Pixel Yazılım ve Donanım Ltd. Şti.","vkn": "4567890123", "addr": "Bağlarbaşı Mah. Atatürk Cad. No:91 Üsküdar/İstanbul"},
    {"name": "Arena Bilişim Ticaret A.Ş.",        "vkn": "5678901234", "addr": "Kozyatağı Mah. Sahrayıcedid Cad. No:55 Kadıköy/İstanbul"},
    {"name": "Atölye Dijital Çözümler Ltd. Şti.", "vkn": "6678901235", "addr": "Bostancı Mah. Bağdat Cad. No:312 Maltepe/İstanbul"},
]

OFFICE_VENDORS = [
    {"name": "Ofis Plus Kırtasiye Ltd. Şti.", "vkn": "6789012345", "addr": "Mecidiyeköy Mah. Büyükdere Cad. No:120 Şişli/İstanbul"},
    {"name": "Tek Bilgisayar San. Tic. A.Ş.", "vkn": "7890123456", "addr": "Yenibosna Mah. 29 Ekim Cad. No:21 Bahçelievler/İstanbul"},
    {"name": "Astra Büro Çözümleri A.Ş.",     "vkn": "8901234567", "addr": "Cevizlibağ Mah. Topkapı Cad. No:34 Zeytinburnu/İstanbul"},
    {"name": "Mobilya Dünyası Ltd. Şti.",     "vkn": "9012345678", "addr": "Anafartalar Mah. Adliye Cad. No:7 Altındağ/Ankara"},
]

UTILITY_VENDORS = [
    {"name": "Türk Telekom Genel Müdürlüğü",    "vkn": "8780005291", "addr": "Turgut Özal Bulv. No:4 Aydınlıkevler/Ankara",  "kind": "internet"},
    {"name": "Vodafone Telekomünikasyon A.Ş.",  "vkn": "9000202770", "addr": "Maslak Mah. Büyükdere Cad. No:251 Sarıyer/İstanbul", "kind": "phone"},
    {"name": "Boğaziçi Elektrik Dağıtım A.Ş.",  "vkn": "1850410461", "addr": "Barbaros Bulv. No:91 Beşiktaş/İstanbul", "kind": "electric"},
    {"name": "İGDAŞ Doğal Gaz Dağıtım A.Ş.",   "vkn": "4810010012", "addr": "Kazlıçeşme Mah. Kennedy Cad. No:14 Zeytinburnu/İstanbul", "kind": "gas"},
]

LANDLORD_VENDORS = [
    {"name": "Yıldız Gayrimenkul Yatırım A.Ş.", "vkn": "1112223334", "addr": "Etiler Mah. Nispetiye Cad. No:12 Beşiktaş/İstanbul"},
    {"name": "Plaza Ticaret Ltd. Şti.",          "vkn": "2223334445", "addr": "Esentepe Mah. Büyükdere Cad. No:201 Şişli/İstanbul"},
]

RETAIL_VENDORS = [
    {"name": "Migros Ticaret A.Ş.",              "vkn": "6210020042", "addr": "Atatürk Mah. Turgut Özal Bulv. No:7 Ataşehir/İstanbul"},
    {"name": "BİM Birleşik Mağazalar A.Ş.",      "vkn": "1750036420", "addr": "Ebulula Mardin Cad. No:36 Akatlar/İstanbul"},
    {"name": "A101 Yeni Mağazacılık A.Ş.",       "vkn": "9270442561", "addr": "Akat Mah. Cumhuriyet Cad. No:47 Beşiktaş/İstanbul"},
    {"name": "Kahve Dünyası",                     "vkn": "5340125780", "addr": "Bağdat Cad. No:213 Kadıköy/İstanbul"},
    {"name": "Starbucks Coffee Türkiye",          "vkn": "7890456123", "addr": "Levent Mah. Büyükdere Cad. No:185 Şişli/İstanbul"},
    {"name": "Petrol Ofisi A.Ş.",                "vkn": "7340092811", "addr": "Bahçeşehir Mah. Hoşdere Cad. No:84 Başakşehir/İstanbul"},
    {"name": "Şok Marketler Ticaret A.Ş.",       "vkn": "8550012394", "addr": "Yenibosna Mah. Kuyumcukent Sit. Bahçelievler/İstanbul"},
]

# Deniz'in müşterileri (SMM için)
SMM_CLIENTS = [
    {"name": "Akın Holding A.Ş.",                  "vkn": "0610065432", "addr": "Esentepe Mah. Büyükdere Cad. No:189 Şişli/İstanbul"},
    {"name": "Bircan Tekstil Ltd. Şti.",           "vkn": "1820019876", "addr": "İkitelli OSB Mah. 4. Cad. No:23 Başakşehir/İstanbul"},
    {"name": "Demir Çelik Sanayi A.Ş.",            "vkn": "2900008541", "addr": "Karadeniz Mah. Bağdat Cad. No:432 Maltepe/İstanbul"},
    {"name": "Üçler İnşaat Ltd. Şti.",             "vkn": "8730054321", "addr": "Çankaya Mah. Cinnah Cad. No:71/4 Çankaya/Ankara"},
    {"name": "Vega Lojistik Hizmetleri Ltd. Şti.", "vkn": "9210044556", "addr": "Çobançeşme Mah. Sanayi Cad. No:34 Yenibosna/İstanbul"},
    {"name": "Karadeniz Gıda Ürünleri A.Ş.",       "vkn": "5410088997", "addr": "Beşiktaş Mah. Sair Nedim Cad. No:8 Beşiktaş/İstanbul"},
    {"name": "İpek Tasarım Ltd. Şti.",             "vkn": "4730022113", "addr": "Cihangir Mah. Akarsu Cad. No:18 Beyoğlu/İstanbul"},
    {"name": "Kuzey Yıldızı Yatırım A.Ş.",         "vkn": "3650077881", "addr": "Maslak Mah. Eski Büyükdere Cad. No:121 Sarıyer/İstanbul"},
    {"name": "Şahinler Endüstri A.Ş.",             "vkn": "7920011556", "addr": "Hadımköy Mah. Yeni Çiftlik Cad. No:5 Arnavutköy/İstanbul"},
    {"name": "Beyaz Çiçek Kozmetik Ltd. Şti.",     "vkn": "6450077334", "addr": "Bahçelievler Mah. Adnan Kahveci Bulv. No:12 İstanbul"},
]

# Gider pusulası — fatura kesemeyen kişiler
PUSULA_RECIPIENTS = [
    {"name": "Hasan Demir",       "tckn": "12345678901", "addr": "Esenler Mah. 1. Cad. No:23 Esenler/İstanbul",     "service": "Tadilat ve boya işçiliği"},
    {"name": "Ayşe Yılmaz",       "tckn": "23456789012", "addr": "Bağcılar Mah. 5. Cad. No:8 Bağcılar/İstanbul",   "service": "Temizlik hizmeti (aylık)"},
    {"name": "Mustafa Kara",      "tckn": "34567890124", "addr": "Sultangazi Mah. Atatürk Cad. No:42 Sultangazi/İstanbul", "service": "Nakliye hizmeti"},
    {"name": "Selma Aksoy",       "tckn": "45678901235", "addr": "Avcılar Mah. Marmara Cad. No:91 Avcılar/İstanbul", "service": "Çeviri hizmeti (İng-Tr)"},
    {"name": "Ali Şahin",         "tckn": "56789012346", "addr": "Pendik Mah. Sahil Yolu No:14 Pendik/İstanbul",   "service": "Kurye hizmeti"},
    {"name": "Fatma Kaya",        "tckn": "67890123457", "addr": "Üsküdar Mah. Hakimiyet Cad. No:7 Üsküdar/İstanbul", "service": "Veri girişi hizmeti"},
    {"name": "Murat Öztürk",      "tckn": "78901234568", "addr": "Kartal Mah. Kordonboyu Cad. No:55 Kartal/İstanbul", "service": "Tasarım çizim hizmeti"},
    {"name": "Zehra Çelik",       "tckn": "89012345679", "addr": "Maltepe Mah. Bağlarbaşı Cad. No:31 Maltepe/İstanbul", "service": "Fotoğrafçılık hizmeti"},
]

# ----------------------------------------------------------------------------
# Açıklama havuzları
# ----------------------------------------------------------------------------
TECH_DESCS = [
    "Yazılım Lisansı (1 yıllık)",
    "SaaS Aboneliği (3 ay)",
    "Bulut Sunucu Hizmeti",
    "Geliştirici Aracı Lisansı",
    "Proje Yönetim Yazılımı",
    "Veritabanı Lisansı",
    "Backup ve Güvenlik Hizmeti",
    "SSL Sertifikası (1 yıl)",
    "Domain Tescil Ücreti",
    "Hosting Hizmeti (yıllık)",
    "API Servis Aboneliği",
    "Geliştirici Aboneliği (Pro)",
]

OFFICE_DESCS = [
    "Laptop - Dell Latitude 5540",
    "Monitör 27 inç IPS",
    "Klavye-Mouse Set",
    "Yazıcı Toner Kartuş",
    "Ofis Sandalyesi (Ergonomik)",
    "Çalışma Masası 120x80",
    "USB-C Hub 7 in 1",
    "Webcam HD 1080p",
    "Ofis Malzeme Paketi",
    "Kırtasiye Toplu Sipariş",
    "Mekanik Klavye",
    "Harici SSD 1 TB",
]

UTILITY_DESCS = {
    "internet": ["Fiber İnternet 100 Mbps", "Fiber İnternet 50 Mbps", "İnternet+TV Paketi"],
    "phone":    ["Faturalı Mobil Hat", "Kurumsal Mobil Hat", "Sabit Hat Aboneliği"],
    "electric": ["Elektrik Tüketim Faturası", "Mesken Aboneliği"],
    "gas":      ["Doğal Gaz Tüketim", "Konut Doğal Gaz Faturası"],
}

LANDLORD_DESCS = ["Aylık Ofis Kira Bedeli", "Co-Working Üyelik Aidatı", "Ofis Yıllık Aidat"]

RETAIL_ITEM_POOLS = {
    "market": [
        ("Süt 1 lt", 28.50), ("Ekmek tam buğday", 15.00), ("Yumurta 30'lu", 89.00),
        ("Tavuk göğüs kg", 142.00), ("Domates kg", 26.50), ("Salatalık kg", 22.00),
        ("Peynir 250 g", 78.50), ("Zeytinyağı 1 lt", 245.00), ("Pirinç 1 kg", 65.00),
        ("Makarna 500 g", 19.90), ("Çay 500 g", 165.00), ("Şeker 1 kg", 35.00),
        ("Su 6'lı 1.5 lt", 39.50), ("Bulaşık deterjanı", 89.00),
    ],
    "cafe": [
        ("Türk kahvesi", 65.00), ("Latte", 95.00), ("Americano", 75.00),
        ("Cappuccino", 90.00), ("Filtre kahve", 70.00), ("Kek dilim", 110.00),
        ("Sandviç", 145.00), ("Tost ikili", 125.00), ("Çay", 35.00),
    ],
    "fuel": [
        ("Kurşunsuz 95", 1.0),  # birim fiyat aşağıda override edilir
        ("Motorin", 1.0),
    ],
}

SMM_SERVICES = [
    "Yazılım Danışmanlık Hizmeti",
    "Backend Geliştirme Hizmeti",
    "Frontend Geliştirme Danışmanlığı",
    "Sistem Mimarisi Danışmanlığı",
    "Kod İnceleme ve Optimizasyon",
    "Veritabanı Performans Danışmanlığı",
    "DevOps Danışmanlığı",
    "Teknik Eğitim Hizmeti",
    "Proje Yönetim Danışmanlığı",
    "API Geliştirme Hizmeti",
    "Mobil Uygulama Geliştirme",
    "Bulut Mimarisi Tasarımı",
]

# ----------------------------------------------------------------------------
# Yardımcılar
# ----------------------------------------------------------------------------

def fmt_tr(n: float, decimals: int = 2) -> str:
    s = f"{n:,.{decimals}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")

def random_date_within(min_days: int = 5, max_days: int = 100) -> date:
    return TODAY - timedelta(days=random.randint(min_days, max_days))

def fmt_date_tr(d: date) -> str:
    return d.strftime("%d.%m.%Y")

def gen_doc_no(prefix: str, idx: int, year: int = 2026) -> str:
    return f"{prefix}{year}{idx:06d}"

def gen_ettn() -> str:
    """Sahte ETTN — gerçek e-Arşiv UUID formatında."""
    hexchars = "0123456789ABCDEF"
    parts = ["".join(random.choices(hexchars, k=k)) for k in (8, 4, 4, 4, 12)]
    return "-".join(parts)

# ----------------------------------------------------------------------------
# Zorluk efektleri
# ----------------------------------------------------------------------------

def apply_noise(img: Image.Image, level: str) -> Image.Image:
    img = img.convert("RGB")
    if level == "easy":
        return img
    if level == "medium":
        img = img.filter(ImageFilter.GaussianBlur(radius=0.5))
        img = ImageEnhance.Contrast(img).enhance(0.92)
        tint = Image.new("RGB", img.size, (245, 245, 240))
        img = Image.blend(img, tint, 0.06)
        img = img.rotate(random.uniform(-1.5, 1.5), fillcolor=(255, 255, 255))
        return img
    # hard
    img = img.filter(ImageFilter.GaussianBlur(radius=0.9))
    img = ImageEnhance.Contrast(img).enhance(0.78)
    img = ImageEnhance.Brightness(img).enhance(0.92)
    tint = Image.new("RGB", img.size, (250, 245, 230))
    img = Image.blend(img, tint, 0.14)
    img = img.rotate(random.uniform(-3.5, 3.5), fillcolor=(250, 245, 230))
    # JPEG benzeri sıkıştırma artefaktı
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=62)
    buf.seek(0)
    img = Image.open(buf).convert("RGB")
    return img

def pdf_to_png(pdf_path: Path, png_path: Path, difficulty: str, dpi: int = 200):
    doc = fitz.open(str(pdf_path))
    page = doc[0]
    mat = fitz.Matrix(dpi / 72, dpi / 72)
    pix = page.get_pixmap(matrix=mat, alpha=False)
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    doc.close()
    img = apply_noise(img, difficulty)
    img.save(str(png_path), "PNG")

# ----------------------------------------------------------------------------
# Canvas yardımcıları
# ----------------------------------------------------------------------------

class C:
    """Canvas wrapper."""
    def __init__(self, path: Path, font: str):
        self.path = path
        self.c = canvas.Canvas(str(path), pagesize=A4)
        self.font = font
        self.bold = BOLD_OF[font]
        self.W, self.H = A4

    def t(self, x, y, txt, size=10, bold=False, color=(0, 0, 0), font=None):
        f = font or (self.bold if bold else self.font)
        self.c.setFillColorRGB(*color)
        self.c.setFont(f, size)
        self.c.drawString(x, y, str(txt))
        self.c.setFillColorRGB(0, 0, 0)

    def t_right(self, xr, y, txt, size=10, bold=False, color=(0, 0, 0)):
        f = self.bold if bold else self.font
        w = self.c.stringWidth(str(txt), f, size)
        self.t(xr - w, y, txt, size, bold, color)

    def t_center(self, xc, y, txt, size=10, bold=False, color=(0, 0, 0)):
        f = self.bold if bold else self.font
        w = self.c.stringWidth(str(txt), f, size)
        self.t(xc - w / 2, y, txt, size, bold, color)

    def line(self, x1, y1, x2, y2, color=(0, 0, 0), width=0.5):
        self.c.setStrokeColorRGB(*color)
        self.c.setLineWidth(width)
        self.c.line(x1, y1, x2, y2)

    def rect(self, x, y, w, h, fill=None, stroke=None, sw=0.5):
        if fill is not None:
            self.c.setFillColorRGB(*fill)
            self.c.rect(x, y, w, h, fill=1, stroke=0)
            self.c.setFillColorRGB(0, 0, 0)
        if stroke is not None:
            self.c.setStrokeColorRGB(*stroke)
            self.c.setLineWidth(sw)
            self.c.rect(x, y, w, h, fill=0, stroke=1)

    def save(self):
        self.c.save()


# ----------------------------------------------------------------------------
# FATURA TEMPLATELERİ (4)
# ----------------------------------------------------------------------------

def render_fatura(c: C, data: dict, template_id: int):
    if template_id == 1:
        _fatura_t1_modern(c, data)
    elif template_id == 2:
        _fatura_t2_klasik(c, data)
    elif template_id == 3:
        _fatura_t3_tablo(c, data)
    else:
        _fatura_t4_minimal(c, data)


def _fatura_t1_modern(c: C, d: dict):
    """Renkli header'lı modern stil."""
    INDIGO = (0.31, 0.27, 0.90)
    GREY = (0.42, 0.45, 0.50)
    LIGHT = (0.95, 0.95, 0.97)

    c.rect(0, c.H - 80, c.W, 80, fill=INDIGO)
    c.t(2 * cm, c.H - 50, d["vendor"]["name"], size=15, bold=True, color=(1, 1, 1))
    c.t(2 * cm, c.H - 65, d["vendor"]["addr"], size=8, color=(0.95, 0.95, 0.95))
    c.t_right(c.W - 2 * cm, c.H - 40, "FATURA", size=22, bold=True, color=(1, 1, 1))
    c.t_right(c.W - 2 * cm, c.H - 60, f"Belge No: {d['doc_no']}", size=9, color=(1, 1, 1))
    c.t_right(c.W - 2 * cm, c.H - 72, f"Tarih: {fmt_date_tr(d['doc_date'])}", size=9, color=(1, 1, 1))

    y = c.H - 110
    c.t(2 * cm, y, "SATICI", size=8, bold=True, color=GREY)
    c.t(2 * cm, y - 14, d["vendor"]["name"], size=10, bold=True)
    c.t(2 * cm, y - 28, f"Vergi No: {d['vendor']['vkn']}", size=9, color=GREY)
    c.t(2 * cm, y - 40, d["vendor"]["addr"], size=9, color=GREY)

    c.t(11 * cm, y, "ALICI", size=8, bold=True, color=GREY)
    c.t(11 * cm, y - 14, d["buyer"]["name"], size=10, bold=True)
    c.t(11 * cm, y - 28, f"TCKN: {d['buyer']['tckn']}", size=9, color=GREY)
    c.t(11 * cm, y - 40, d["buyer"]["addr"], size=9, color=GREY)

    if d.get("ettn"):
        c.t(2 * cm, y - 58, f"ETTN: {d['ettn']}", size=8, color=GREY)

    # Kalem tablosu
    ty = y - 90
    c.rect(2 * cm, ty - 4, c.W - 4 * cm, 22, fill=LIGHT)
    c.t(2.2 * cm, ty + 4, "Açıklama", size=9, bold=True)
    c.t(11 * cm, ty + 4, "Miktar", size=9, bold=True)
    c.t(13.5 * cm, ty + 4, "Birim Fiyat", size=9, bold=True)
    c.t_right(c.W - 2.2 * cm, ty + 4, "Tutar", size=9, bold=True)

    ty -= 22
    for item in d["items"]:
        c.t(2.2 * cm, ty, item["desc"], size=9)
        c.t(11 * cm, ty, str(item["qty"]), size=9)
        c.t(13.5 * cm, ty, fmt_tr(item["unit"]), size=9)
        c.t_right(c.W - 2.2 * cm, ty, fmt_tr(item["total"]), size=9)
        ty -= 18

    # Toplamlar
    ty -= 10
    c.line(11 * cm, ty + 6, c.W - 2 * cm, ty + 6, color=GREY)
    rows = [
        ("Mal/Hizmet Toplam", d["net"]),
        (f"KDV %{int(d['vat_rate']*100)}", d["vat_amount"]),
    ]
    if d.get("stopaj_amount"):
        rows.append((f"Stopaj %{int(d['stopaj_rate']*100)}", -d["stopaj_amount"]))
    rows.append(("GENEL TOPLAM", d["total"]))

    for i, (lbl, val) in enumerate(rows):
        is_last = i == len(rows) - 1
        c.t(11 * cm, ty - 6, lbl, size=10, bold=is_last, color=INDIGO if is_last else (0, 0, 0))
        c.t_right(c.W - 2 * cm, ty - 6, f"{fmt_tr(val)} TL", size=10, bold=is_last,
                  color=INDIGO if is_last else (0, 0, 0))
        ty -= 16


def _fatura_t2_klasik(c: C, d: dict):
    """Siyah-beyaz çerçeveli klasik fatura."""
    BLACK = (0, 0, 0)
    GREY = (0.4, 0.4, 0.4)

    c.rect(1.5 * cm, 1.5 * cm, c.W - 3 * cm, c.H - 3 * cm, stroke=BLACK, sw=1.2)

    c.t_center(c.W / 2, c.H - 3 * cm, "F A T U R A", size=18, bold=True)
    c.line(2 * cm, c.H - 3.4 * cm, c.W - 2 * cm, c.H - 3.4 * cm, color=BLACK, width=0.5)

    y = c.H - 4.2 * cm
    # Sol blok: satıcı
    c.t(2.2 * cm, y, "SATICI:", size=9, bold=True, color=GREY)
    c.t(2.2 * cm, y - 13, d["vendor"]["name"], size=11, bold=True)
    c.t(2.2 * cm, y - 26, d["vendor"]["addr"], size=9)
    c.t(2.2 * cm, y - 38, f"Vergi No: {d['vendor']['vkn']}", size=9)

    # Sağ blok: belge bilgileri (etiket-değer)
    rx = 12.5 * cm
    c.t(rx, y, "Belge No", size=9, color=GREY)
    c.t(rx + 2.5 * cm, y, f": {d['doc_no']}", size=9)
    c.t(rx, y - 13, "Tarih", size=9, color=GREY)
    c.t(rx + 2.5 * cm, y - 13, f": {fmt_date_tr(d['doc_date'])}", size=9)
    c.t(rx, y - 26, "Düzenleme Yeri", size=9, color=GREY)
    c.t(rx + 2.5 * cm, y - 26, ": İstanbul", size=9)
    if d.get("ettn"):
        c.t(rx, y - 39, "ETTN", size=8, color=GREY)
        c.t(rx + 2.5 * cm, y - 39, f": {d['ettn'][:18]}...", size=8)

    # Alıcı bloku
    y -= 60
    c.line(2 * cm, y + 8, c.W - 2 * cm, y + 8, color=GREY, width=0.3)
    c.t(2.2 * cm, y, "ALICI:", size=9, bold=True, color=GREY)
    c.t(2.2 * cm, y - 13, d["buyer"]["name"], size=11, bold=True)
    c.t(2.2 * cm, y - 26, f"TCKN: {d['buyer']['tckn']}", size=9)
    c.t(2.2 * cm, y - 38, d["buyer"]["addr"], size=9)

    # Kalem tablosu (çizgili)
    ty = y - 65
    cols_x = [2.2 * cm, 10 * cm, 12.5 * cm, 14.5 * cm, c.W - 2.2 * cm]
    headers = ["AÇIKLAMA", "MİKTAR", "BİRİM FİYAT", "KDV%", "TUTAR"]
    c.line(2 * cm, ty + 14, c.W - 2 * cm, ty + 14, color=BLACK, width=0.6)
    c.line(2 * cm, ty - 4, c.W - 2 * cm, ty - 4, color=BLACK, width=0.4)
    for x, h in zip(cols_x[:-1], headers[:-1]):
        c.t(x, ty + 2, h, size=8, bold=True)
    c.t_right(cols_x[-1], ty + 2, headers[-1], size=8, bold=True)

    ty -= 18
    for item in d["items"]:
        c.t(cols_x[0], ty, item["desc"], size=9)
        c.t(cols_x[1], ty, str(item["qty"]), size=9)
        c.t(cols_x[2], ty, fmt_tr(item["unit"]), size=9)
        c.t(cols_x[3], ty, f"%{int(d['vat_rate']*100)}", size=9)
        c.t_right(cols_x[-1], ty, fmt_tr(item["total"]), size=9)
        ty -= 14

    # Toplamlar
    ty -= 10
    c.line(10 * cm, ty + 6, c.W - 2 * cm, ty + 6, color=BLACK, width=0.4)
    c.t(10.5 * cm, ty - 6, "Mal Hizmet Toplam Tutarı", size=9)
    c.t_right(c.W - 2.2 * cm, ty - 6, fmt_tr(d["net"]) + " TL", size=9)
    ty -= 14
    c.t(10.5 * cm, ty - 6, f"Hesaplanan KDV %{int(d['vat_rate']*100)}", size=9)
    c.t_right(c.W - 2.2 * cm, ty - 6, fmt_tr(d["vat_amount"]) + " TL", size=9)
    ty -= 14
    c.line(10 * cm, ty + 6, c.W - 2 * cm, ty + 6, color=BLACK, width=0.6)
    c.t(10.5 * cm, ty - 6, "ÖDENECEK TUTAR", size=10, bold=True)
    c.t_right(c.W - 2.2 * cm, ty - 6, fmt_tr(d["total"]) + " TL", size=10, bold=True)


def _fatura_t3_tablo(c: C, d: dict):
    """Tablo ağırlıklı kompakt fatura."""
    DARK = (0.15, 0.15, 0.18)
    LIGHT = (0.93, 0.93, 0.95)

    # Üst banner
    c.rect(0, c.H - 50, c.W, 50, fill=DARK)
    c.t(2 * cm, c.H - 30, d["vendor"]["name"].upper(), size=13, bold=True, color=(1, 1, 1))
    c.t_right(c.W - 2 * cm, c.H - 30, f"e-FATURA  {d['doc_no']}", size=10, color=(1, 1, 1))

    # Bilgiler tablosu (etiket-değer çift kolon)
    rows = [
        ("Düzenleme Tarihi", fmt_date_tr(d["doc_date"]), "Vergi Dairesi", "Şişli"),
        ("Vergi Numarası",   d["vendor"]["vkn"],         "Belge Türü",    "Satış Faturası"),
        ("Alıcı",            d["buyer"]["name"],         "TCKN",          d["buyer"]["tckn"]),
        ("Adres",            d["buyer"]["addr"][:38],    "Para Birimi",   "TRY"),
    ]
    if d.get("ettn"):
        rows.append(("ETTN", d["ettn"], "İrsaliye No", "—"))

    y = c.H - 80
    for i, (l1, v1, l2, v2) in enumerate(rows):
        if i % 2 == 0:
            c.rect(2 * cm, y - 4, c.W - 4 * cm, 18, fill=LIGHT)
        c.t(2.2 * cm, y + 2, l1, size=8, color=(0.4, 0.4, 0.4))
        c.t(5 * cm, y + 2, v1, size=9)
        c.t(11.5 * cm, y + 2, l2, size=8, color=(0.4, 0.4, 0.4))
        c.t(14 * cm, y + 2, v2, size=9)
        y -= 18

    # Kalem tablosu
    y -= 20
    c.rect(2 * cm, y - 4, c.W - 4 * cm, 22, fill=DARK)
    cols = [2.2 * cm, 10.5 * cm, 12.5 * cm, c.W - 2.2 * cm]
    c.t(cols[0], y + 4, "Hizmet/Mal", size=9, bold=True, color=(1, 1, 1))
    c.t(cols[1], y + 4, "Miktar", size=9, bold=True, color=(1, 1, 1))
    c.t(cols[2], y + 4, "Birim Fiyat", size=9, bold=True, color=(1, 1, 1))
    c.t_right(cols[3], y + 4, "Tutar", size=9, bold=True, color=(1, 1, 1))

    y -= 22
    for item in d["items"]:
        c.t(cols[0], y, item["desc"], size=9)
        c.t(cols[1], y, str(item["qty"]), size=9)
        c.t(cols[2], y, fmt_tr(item["unit"]), size=9)
        c.t_right(cols[3], y, fmt_tr(item["total"]), size=9)
        y -= 16

    # Sağ alt: özet kutusu
    y -= 10
    c.rect(11 * cm, y - 90, c.W - 2 * cm - 11 * cm, 86, stroke=DARK, sw=0.6)
    c.t(11.3 * cm, y - 14, f"KDV Hariç Toplam:", size=9)
    c.t_right(c.W - 2.2 * cm, y - 14, fmt_tr(d["net"]) + " TL", size=9)
    c.t(11.3 * cm, y - 32, f"KDV (%{int(d['vat_rate']*100)}):", size=9)
    c.t_right(c.W - 2.2 * cm, y - 32, fmt_tr(d["vat_amount"]) + " TL", size=9)
    c.line(11.3 * cm, y - 44, c.W - 2.2 * cm, y - 44, color=DARK, width=0.5)
    c.t(11.3 * cm, y - 60, "ÖDENECEK", size=11, bold=True)
    c.t_right(c.W - 2.2 * cm, y - 60, fmt_tr(d["total"]) + " TL", size=12, bold=True)
    c.t(11.3 * cm, y - 78, "(KDV Dahil)", size=8, color=(0.5, 0.5, 0.5))


def _fatura_t4_minimal(c: C, d: dict):
    """Çizgisiz, sade tek kolon."""
    GREY = (0.4, 0.4, 0.4)

    c.t(2 * cm, c.H - 2.5 * cm, d["vendor"]["name"], size=16, bold=True)
    c.t(2 * cm, c.H - 3.2 * cm, d["vendor"]["addr"], size=9, color=GREY)
    c.t(2 * cm, c.H - 3.7 * cm, f"VKN: {d['vendor']['vkn']}", size=9, color=GREY)

    c.line(2 * cm, c.H - 4.3 * cm, c.W - 2 * cm, c.H - 4.3 * cm, color=GREY, width=0.4)

    # Sağ üst — fatura no & tarih
    c.t_right(c.W - 2 * cm, c.H - 2.5 * cm, "FATURA", size=14, bold=True, color=GREY)
    c.t_right(c.W - 2 * cm, c.H - 3.3 * cm, d["doc_no"], size=10)
    c.t_right(c.W - 2 * cm, c.H - 3.9 * cm, fmt_date_tr(d["doc_date"]), size=10, color=GREY)

    y = c.H - 5.2 * cm
    c.t(2 * cm, y, "Sayın", size=9, color=GREY)
    c.t(2 * cm, y - 14, d["buyer"]["name"], size=11, bold=True)
    c.t(2 * cm, y - 26, f"{d['buyer']['addr']}", size=9, color=GREY)
    c.t(2 * cm, y - 38, f"TCKN: {d['buyer']['tckn']}", size=9, color=GREY)

    # Kalemler — çizgisiz, sadece spacing
    y -= 70
    c.t(2 * cm, y, "AÇIKLAMA", size=8, bold=True, color=GREY)
    c.t_right(c.W - 2 * cm, y, "TUTAR", size=8, bold=True, color=GREY)
    c.line(2 * cm, y - 4, c.W - 2 * cm, y - 4, color=GREY, width=0.3)

    y -= 18
    for item in d["items"]:
        c.t(2 * cm, y, f"{item['desc']}  ×{item['qty']}", size=10)
        c.t_right(c.W - 2 * cm, y, fmt_tr(item["total"]) + " TL", size=10)
        y -= 18

    y -= 12
    c.line(2 * cm, y + 8, c.W - 2 * cm, y + 8, color=GREY, width=0.3)
    c.t(2 * cm, y - 6, "Ara Toplam", size=10, color=GREY)
    c.t_right(c.W - 2 * cm, y - 6, fmt_tr(d["net"]) + " TL", size=10)
    c.t(2 * cm, y - 22, f"KDV %{int(d['vat_rate']*100)}", size=10, color=GREY)
    c.t_right(c.W - 2 * cm, y - 22, fmt_tr(d["vat_amount"]) + " TL", size=10)

    y -= 38
    c.line(2 * cm, y + 8, c.W - 2 * cm, y + 8, color=(0, 0, 0), width=0.6)
    c.t(2 * cm, y - 6, "TOPLAM", size=12, bold=True)
    c.t_right(c.W - 2 * cm, y - 6, fmt_tr(d["total"]) + " TL", size=14, bold=True)


# ----------------------------------------------------------------------------
# SMM (Serbest Meslek Makbuzu) TEMPLATELERİ (4)
# ----------------------------------------------------------------------------

def render_smm(c: C, data: dict, template_id: int):
    if template_id == 1:
        _smm_t1_standart(c, data)
    elif template_id == 2:
        _smm_t2_bolge(c, data)
    elif template_id == 3:
        _smm_t3_kompakt(c, data)
    else:
        _smm_t4_form(c, data)


def _smm_t1_standart(c: C, d: dict):
    GREEN = (0.04, 0.45, 0.34)
    GREY = (0.4, 0.4, 0.4)
    LIGHT = (0.94, 0.97, 0.94)

    c.rect(0, c.H - 70, c.W, 70, fill=GREEN)
    c.t(2 * cm, c.H - 30, d["vendor"]["name"], size=14, bold=True, color=(1, 1, 1))
    c.t(2 * cm, c.H - 47, "Yazılım Danışmanı", size=9, color=(0.92, 0.96, 0.92))
    c.t(2 * cm, c.H - 60, f"TCKN: {d['vendor']['tckn']}", size=9, color=(0.92, 0.96, 0.92))
    c.t_right(c.W - 2 * cm, c.H - 30, "SERBEST MESLEK", size=12, bold=True, color=(1, 1, 1))
    c.t_right(c.W - 2 * cm, c.H - 45, "M A K B U Z U", size=12, bold=True, color=(1, 1, 1))
    c.t_right(c.W - 2 * cm, c.H - 62, f"Seri/Sıra: {d['doc_no']}", size=9, color=(0.92, 0.96, 0.92))

    y = c.H - 100
    c.t(2 * cm, y, "MÜŞTERİ BİLGİLERİ", size=8, bold=True, color=GREY)
    c.line(2 * cm, y - 4, c.W - 2 * cm, y - 4, color=GREY, width=0.4)
    c.t(2 * cm, y - 18, d["buyer"]["name"], size=11, bold=True)
    c.t(2 * cm, y - 32, d["buyer"]["addr"], size=9)
    c.t(2 * cm, y - 44, f"Vergi No: {d['buyer']['vkn']}", size=9)
    c.t_right(c.W - 2 * cm, y - 18, f"Tarih: {fmt_date_tr(d['doc_date'])}", size=10, bold=True)

    # Hizmet açıklaması
    y -= 75
    c.rect(2 * cm, y - 4, c.W - 4 * cm, 22, fill=LIGHT)
    c.t(2.2 * cm, y + 4, "HİZMET TÜRÜ", size=9, bold=True)
    c.t_right(c.W - 2.2 * cm, y + 4, "TUTAR (TL)", size=9, bold=True)

    y -= 26
    for item in d["items"]:
        c.t(2.2 * cm, y, item["desc"], size=10)
        c.t_right(c.W - 2.2 * cm, y, fmt_tr(item["total"]), size=10)
        y -= 18

    # Hesaplama
    y -= 16
    c.line(11 * cm, y + 8, c.W - 2 * cm, y + 8, color=GREY, width=0.3)
    rows = [
        ("Brüt Tutar", d["net"]),
        (f"Stopaj %{int(d['stopaj_rate']*100)} (-)", -d["stopaj_amount"]),
        (f"KDV %{int(d['vat_rate']*100)} (+)", d["vat_amount"]),
    ]
    for lbl, val in rows:
        c.t(11 * cm, y, lbl, size=10)
        c.t_right(c.W - 2 * cm, y, fmt_tr(val) + " TL", size=10)
        y -= 16

    c.line(11 * cm, y + 8, c.W - 2 * cm, y + 8, color=GREEN, width=1.0)
    c.t(11 * cm, y - 4, "TAHSİL EDİLEN", size=11, bold=True, color=GREEN)
    c.t_right(c.W - 2 * cm, y - 4, fmt_tr(d["payable"]) + " TL", size=12, bold=True, color=GREEN)


def _smm_t2_bolge(c: C, d: dict):
    """Üst-alt bölgeli, çerçeveli klasik SMM."""
    BLACK = (0, 0, 0)
    GREY = (0.5, 0.5, 0.5)

    c.rect(1.5 * cm, 1.5 * cm, c.W - 3 * cm, c.H - 3 * cm, stroke=BLACK, sw=1.5)
    c.line(1.5 * cm, c.H - 4.2 * cm, c.W - 1.5 * cm, c.H - 4.2 * cm, color=BLACK, width=0.8)

    c.t_center(c.W / 2, c.H - 2.7 * cm, "SERBEST MESLEK MAKBUZU", size=15, bold=True)
    c.t_right(c.W - 2 * cm, c.H - 3.7 * cm, f"No: {d['doc_no']}", size=10, bold=True)
    c.t(2 * cm, c.H - 3.7 * cm, fmt_date_tr(d["doc_date"]), size=10)

    # Üst: meslek erbabı
    y = c.H - 5 * cm
    c.t(2 * cm, y, "Meslek Erbabı:", size=9, color=GREY)
    c.t(2 * cm, y - 14, d["vendor"]["name"], size=11, bold=True)
    c.t(2 * cm, y - 26, "Yazılım Danışmanı", size=9)
    c.t(2 * cm, y - 38, d["vendor"]["addr"], size=9)
    c.t(2 * cm, y - 50, f"TCKN: {d['vendor']['tckn']}", size=9)

    # Alt: müşteri
    y -= 75
    c.line(1.5 * cm, y + 5, c.W - 1.5 * cm, y + 5, color=GREY, width=0.4)
    c.t(2 * cm, y - 8, "Müşteri:", size=9, color=GREY)
    c.t(2 * cm, y - 22, d["buyer"]["name"], size=11, bold=True)
    c.t(2 * cm, y - 34, d["buyer"]["addr"], size=9)
    c.t(2 * cm, y - 46, f"VKN: {d['buyer']['vkn']}", size=9)

    # Hizmet
    y -= 75
    c.t(2 * cm, y, "Verilen Hizmet:", size=9, color=GREY)
    c.t(2 * cm, y - 14, d["items"][0]["desc"], size=11)

    # Hesaplama tablosu
    y -= 50
    c.rect(2 * cm, y - 110, c.W - 4 * cm, 110, stroke=BLACK, sw=0.5)

    rows = [
        ("Hizmet Bedeli (Brüt)", fmt_tr(d["net"]) + " TL"),
        (f"Gelir Vergisi Stopajı (%{int(d['stopaj_rate']*100)})", "- " + fmt_tr(d["stopaj_amount"]) + " TL"),
        ("Net Tutar", fmt_tr(d["net"] - d["stopaj_amount"]) + " TL"),
        (f"KDV (%{int(d['vat_rate']*100)})", "+ " + fmt_tr(d["vat_amount"]) + " TL"),
    ]
    ry = y - 20
    for lbl, val in rows:
        c.t(2.3 * cm, ry, lbl, size=10)
        c.t_right(c.W - 2.3 * cm, ry, val, size=10)
        c.line(2 * cm, ry - 6, c.W - 2 * cm, ry - 6, color=GREY, width=0.2)
        ry -= 18

    c.t(2.3 * cm, ry - 4, "TAHSİL EDİLEN TUTAR", size=11, bold=True)
    c.t_right(c.W - 2.3 * cm, ry - 4, fmt_tr(d["payable"]) + " TL", size=12, bold=True)


def _smm_t3_kompakt(c: C, d: dict):
    """Kompakt tek bloklu SMM."""
    NAVY = (0.10, 0.18, 0.36)
    GREY = (0.45, 0.45, 0.50)

    # Üst etiket
    c.line(2 * cm, c.H - 2 * cm, c.W - 2 * cm, c.H - 2 * cm, color=NAVY, width=2)
    c.t(2 * cm, c.H - 2.7 * cm, "SERBEST MESLEK MAKBUZU", size=13, bold=True, color=NAVY)
    c.t_right(c.W - 2 * cm, c.H - 2.7 * cm, f"#{d['doc_no']}", size=12, bold=True, color=NAVY)
    c.t_right(c.W - 2 * cm, c.H - 3.5 * cm, fmt_date_tr(d["doc_date"]), size=9, color=GREY)

    # Bilgi gridi
    y = c.H - 4.5 * cm
    info = [
        ("MESLEK ERBABI", d["vendor"]["name"], "TCKN", d["vendor"]["tckn"]),
        ("MÜŞTERİ", d["buyer"]["name"], "VKN", d["buyer"]["vkn"]),
        ("ADRES", d["buyer"]["addr"][:36], "TARİH", fmt_date_tr(d["doc_date"])),
    ]
    for l1, v1, l2, v2 in info:
        c.t(2 * cm, y, l1, size=8, color=GREY)
        c.t(2 * cm, y - 12, v1, size=10, bold=True)
        c.t(11 * cm, y, l2, size=8, color=GREY)
        c.t(11 * cm, y - 12, v2, size=10, bold=True)
        y -= 30

    # Hizmet kutusu
    y -= 8
    c.rect(2 * cm, y - 36, c.W - 4 * cm, 36, fill=(0.96, 0.97, 1.0))
    c.t(2.2 * cm, y - 12, "VERİLEN HİZMET", size=8, color=GREY)
    c.t(2.2 * cm, y - 26, d["items"][0]["desc"], size=11, bold=True)

    # Hesaplama tek satır
    y -= 60
    rows = [
        ("Brüt:",       fmt_tr(d["net"])),
        (f"Stopaj %{int(d['stopaj_rate']*100)}:", "- " + fmt_tr(d["stopaj_amount"])),
        (f"KDV %{int(d['vat_rate']*100)}:",       "+ " + fmt_tr(d["vat_amount"])),
        ("NET:",        fmt_tr(d["payable"])),
    ]
    for lbl, val in rows:
        c.t(2 * cm, y, lbl, size=10, color=GREY if "NET" not in lbl else NAVY,
            bold="NET" in lbl)
        c.t_right(c.W - 2 * cm, y, val + " TL", size=11 if "NET" in lbl else 10,
                  bold="NET" in lbl, color=NAVY if "NET" in lbl else (0, 0, 0))
        y -= 16


def _smm_t4_form(c: C, d: dict):
    """Resmi form tarzı (etiket-değer satırları)."""
    BLACK = (0, 0, 0)
    GREY = (0.4, 0.4, 0.4)

    c.t_center(c.W / 2, c.H - 2.5 * cm, "SERBEST MESLEK MAKBUZU", size=14, bold=True)
    c.t_center(c.W / 2, c.H - 3.0 * cm, "(VUK 240. madde gereği)", size=8, color=GREY)
    c.line(2 * cm, c.H - 3.4 * cm, c.W - 2 * cm, c.H - 3.4 * cm, color=BLACK, width=0.5)

    fields = [
        ("Makbuz No",                d["doc_no"]),
        ("Tarih",                    fmt_date_tr(d["doc_date"])),
        ("",                         ""),
        ("Meslek erbabının adı soyadı", d["vendor"]["name"]),
        ("Mesleği / Unvanı",            "Yazılım Danışmanı"),
        ("Adresi",                      d["vendor"]["addr"]),
        ("TCKN",                        d["vendor"]["tckn"]),
        ("",                            ""),
        ("Müşterinin adı / unvanı",     d["buyer"]["name"]),
        ("Müşterinin adresi",           d["buyer"]["addr"]),
        ("Müşterinin VKN",              d["buyer"]["vkn"]),
        ("",                            ""),
        ("Verilen hizmetin türü",       d["items"][0]["desc"]),
    ]

    y = c.H - 4.2 * cm
    for lbl, val in fields:
        if lbl:
            c.t(2 * cm, y, lbl + ":", size=9, color=GREY)
            c.t(7.5 * cm, y, val, size=10)
            c.line(7.5 * cm, y - 4, c.W - 2 * cm, y - 4, color=(0.85, 0.85, 0.85), width=0.2)
        y -= 16

    # Hesaplama
    y -= 12
    c.line(2 * cm, y + 4, c.W - 2 * cm, y + 4, color=BLACK, width=0.4)

    rows = [
        ("Brüt Hizmet Tutarı",                          fmt_tr(d["net"])),
        (f"Gelir Vergisi Stopajı (%{int(d['stopaj_rate']*100)})", "(-) " + fmt_tr(d["stopaj_amount"])),
        (f"Hesaplanan KDV (%{int(d['vat_rate']*100)})",        "(+) " + fmt_tr(d["vat_amount"])),
        ("Tahsil Edilen Net Tutar",                     fmt_tr(d["payable"])),
    ]
    for i, (lbl, val) in enumerate(rows):
        is_last = i == len(rows) - 1
        c.t(2 * cm, y, lbl, size=10, bold=is_last)
        c.t_right(c.W - 2 * cm, y, val + " TL", size=10, bold=is_last)
        y -= 16

    # İmza alanı
    y -= 30
    c.line(c.W - 7 * cm, y + 6, c.W - 2 * cm, y + 6, color=GREY, width=0.4)
    c.t_right(c.W - 2 * cm, y - 6, "Meslek Erbabının İmzası", size=8, color=GREY)


# ----------------------------------------------------------------------------
# PERAKENDE FİŞ TEMPLATELERİ (4)
# ----------------------------------------------------------------------------

def render_fis(c: C, data: dict, template_id: int):
    if template_id == 1:
        _fis_t1_termal(c, data)
    elif template_id == 2:
        _fis_t2_kasa(c, data)
    elif template_id == 3:
        _fis_t3_eski(c, data)
    else:
        _fis_t4_yakit(c, data)


def _fis_t1_termal(c: C, d: dict):
    """Termal yazıcı tarzı dar fiş, ortada."""
    cx = c.W / 2
    y = c.H - 2.5 * cm

    c.t_center(cx, y, d["vendor"]["name"], size=11, bold=True)
    c.t_center(cx, y - 14, d["vendor"]["addr"][:50], size=8)
    c.t_center(cx, y - 26, f"VKN: {d['vendor']['vkn']}", size=8)
    c.t_center(cx, y - 38, "=" * 36, size=8)

    y -= 56
    c.t_center(cx, y, "PERAKENDE SATIŞ FİŞİ", size=10, bold=True)
    c.t_center(cx, y - 14, f"FİŞ NO: {d['doc_no']}   {fmt_date_tr(d['doc_date'])}", size=8)
    c.t_center(cx, y - 26, "-" * 50, size=8)

    y -= 42
    for item in d["items"]:
        line = f"{item['desc'][:28]:<28}  {fmt_tr(item['total']):>12}"
        c.t_center(cx, y, line, size=9)
        y -= 12

    c.t_center(cx, y - 6, "-" * 50, size=8)
    y -= 22
    c.t(cx - 5 * cm, y, f"ARA TOPLAM:", size=9)
    c.t_right(cx + 5 * cm, y, fmt_tr(d["net"]) + " TL", size=9)
    y -= 14
    c.t(cx - 5 * cm, y, f"KDV %{int(d['vat_rate']*100)}:", size=9)
    c.t_right(cx + 5 * cm, y, fmt_tr(d["vat_amount"]) + " TL", size=9)
    y -= 16
    c.t(cx - 5 * cm, y, f"TOPLAM:", size=11, bold=True)
    c.t_right(cx + 5 * cm, y, fmt_tr(d["total"]) + " TL", size=12, bold=True)
    y -= 18
    c.t_center(cx, y, "=" * 36, size=8)

    y -= 16
    c.t_center(cx, y, "T E Ş E K K Ü R   E D E R İ Z", size=9, bold=True)
    c.t_center(cx, y - 14, f"İade kodu: {d['doc_no'][-8:]}", size=7)
    c.t_center(cx, y - 26, "MERSİS: 0123456789012345", size=7)


def _fis_t2_kasa(c: C, d: dict):
    """Daha geniş kasa fişi."""
    GREY = (0.4, 0.4, 0.4)
    y = c.H - 2.5 * cm

    c.t(2 * cm, y, d["vendor"]["name"], size=12, bold=True)
    c.t(2 * cm, y - 14, d["vendor"]["addr"], size=8, color=GREY)
    c.t(2 * cm, y - 26, f"Vergi No: {d['vendor']['vkn']}", size=8)
    c.t_right(c.W - 2 * cm, y, "PERAKENDE FİŞ", size=12, bold=True, color=GREY)
    c.t_right(c.W - 2 * cm, y - 14, f"No: {d['doc_no']}", size=9)
    c.t_right(c.W - 2 * cm, y - 26, fmt_date_tr(d["doc_date"]), size=9)

    c.line(2 * cm, y - 38, c.W - 2 * cm, y - 38, color=GREY, width=0.4)

    y -= 54
    c.t(2 * cm, y, "ÜRÜN", size=8, bold=True)
    c.t(11 * cm, y, "MİKTAR", size=8, bold=True)
    c.t(13 * cm, y, "FİYAT", size=8, bold=True)
    c.t_right(c.W - 2 * cm, y, "TUTAR", size=8, bold=True)
    c.line(2 * cm, y - 4, c.W - 2 * cm, y - 4, color=GREY, width=0.3)

    y -= 16
    for item in d["items"]:
        c.t(2 * cm, y, item["desc"], size=9)
        c.t(11 * cm, y, str(item["qty"]), size=9)
        c.t(13 * cm, y, fmt_tr(item["unit"]), size=9)
        c.t_right(c.W - 2 * cm, y, fmt_tr(item["total"]), size=9)
        y -= 14

    y -= 8
    c.line(11 * cm, y + 6, c.W - 2 * cm, y + 6, color=GREY, width=0.3)
    c.t(11 * cm, y, "ARA TOPLAM:", size=9)
    c.t_right(c.W - 2 * cm, y, fmt_tr(d["net"]) + " TL", size=9)
    y -= 14
    c.t(11 * cm, y, f"KDV %{int(d['vat_rate']*100)}:", size=9)
    c.t_right(c.W - 2 * cm, y, fmt_tr(d["vat_amount"]) + " TL", size=9)
    y -= 16
    c.line(11 * cm, y + 6, c.W - 2 * cm, y + 6, color=(0, 0, 0), width=0.5)
    c.t(11 * cm, y, "TOPLAM:", size=11, bold=True)
    c.t_right(c.W - 2 * cm, y, fmt_tr(d["total"]) + " TL", size=12, bold=True)


def _fis_t3_eski(c: C, d: dict):
    """Eski tarz, sıkışık."""
    cx = c.W / 2
    y = c.H - 3 * cm

    c.t_center(cx, y, "*** " + d["vendor"]["name"].upper() + " ***", size=11, bold=True)
    y -= 14
    c.t_center(cx, y, d["vendor"]["addr"][:54], size=8)
    y -= 12
    c.t_center(cx, y, f"VD: ŞİŞLİ  VKN: {d['vendor']['vkn']}", size=8)
    y -= 16
    c.t_center(cx, y, "-" * 56, size=8)
    y -= 14
    c.t(2.5 * cm, y, fmt_date_tr(d["doc_date"]), size=8)
    c.t_right(c.W - 2.5 * cm, y, "FİŞ NO: " + d["doc_no"], size=8)
    y -= 14
    c.t_center(cx, y, "-" * 56, size=8)
    y -= 14

    for item in d["items"]:
        c.t(2.5 * cm, y, f"{item['desc'][:30]}", size=9)
        c.t_right(c.W - 2.5 * cm, y, fmt_tr(item["total"]), size=9)
        y -= 12

    y -= 6
    c.t_center(cx, y, "-" * 56, size=8)
    y -= 14
    c.t(2.5 * cm, y, "TOPKDV%" + str(int(d["vat_rate"] * 100)), size=9)
    c.t_right(c.W - 2.5 * cm, y, fmt_tr(d["vat_amount"]) + " TL", size=9)
    y -= 14
    c.t(2.5 * cm, y, "MAL/HİZMET TOP.", size=9)
    c.t_right(c.W - 2.5 * cm, y, fmt_tr(d["net"]) + " TL", size=9)
    y -= 14
    c.t(2.5 * cm, y, "TOPLAM TUTAR", size=11, bold=True)
    c.t_right(c.W - 2.5 * cm, y, fmt_tr(d["total"]) + " TL", size=12, bold=True)
    y -= 18
    c.t_center(cx, y, "NAKİT", size=10, bold=True)
    y -= 14
    c.t_center(cx, y, "Z NO: 0042   EKÜ NO: " + d["doc_no"][-6:], size=8)
    y -= 12
    c.t_center(cx, y, "MF YN 12345678", size=8)


def _fis_t4_yakit(c: C, d: dict):
    """Akaryakıt fişi tarzı."""
    GREY = (0.5, 0.5, 0.5)
    cx = c.W / 2
    y = c.H - 2.5 * cm

    c.t_center(cx, y, d["vendor"]["name"], size=13, bold=True)
    c.t_center(cx, y - 14, "AKARYAKIT İSTASYONU", size=10)
    c.t_center(cx, y - 28, d["vendor"]["addr"][:50], size=8, color=GREY)
    c.t_center(cx, y - 40, f"VKN: {d['vendor']['vkn']}", size=8, color=GREY)

    y -= 64
    c.line(2.5 * cm, y, c.W - 2.5 * cm, y, color=(0, 0, 0), width=0.5)
    c.t_center(cx, y - 14, "POMPA SATIŞ FİŞİ", size=11, bold=True)
    c.line(2.5 * cm, y - 22, c.W - 2.5 * cm, y - 22, color=(0, 0, 0), width=0.5)

    y -= 40
    c.t(3 * cm, y, "Fiş No:",  size=9, color=GREY); c.t(6 * cm, y, d["doc_no"], size=10)
    c.t(11 * cm, y, "Tarih:",  size=9, color=GREY); c.t(13.5 * cm, y, fmt_date_tr(d["doc_date"]), size=10)
    y -= 16
    c.t(3 * cm, y, "Pompa:",   size=9, color=GREY); c.t(6 * cm, y, "P02 / Tabanca 03", size=10)
    c.t(11 * cm, y, "Plaka:",  size=9, color=GREY); c.t(13.5 * cm, y, "34 ABC 1234", size=10)

    y -= 30
    item = d["items"][0]
    c.t(3 * cm, y, "Yakıt Türü:", size=9, color=GREY); c.t(6 * cm, y, item["desc"], size=10, bold=True)
    y -= 16
    c.t(3 * cm, y, "Birim Fiyat:", size=9, color=GREY); c.t(6 * cm, y, fmt_tr(item["unit"]) + " TL/L", size=10)
    y -= 16
    c.t(3 * cm, y, "Litre:", size=9, color=GREY); c.t(6 * cm, y, fmt_tr(item["qty"], 2), size=10)

    y -= 30
    c.line(2.5 * cm, y + 6, c.W - 2.5 * cm, y + 6, color=GREY, width=0.4)
    c.t(3 * cm, y - 6, "Mal/Hizmet Tutarı", size=10)
    c.t_right(c.W - 3 * cm, y - 6, fmt_tr(d["net"]) + " TL", size=10)
    y -= 18
    c.t(3 * cm, y - 6, f"KDV (%{int(d['vat_rate']*100)})", size=10)
    c.t_right(c.W - 3 * cm, y - 6, fmt_tr(d["vat_amount"]) + " TL", size=10)
    y -= 18
    c.line(2.5 * cm, y + 6, c.W - 2.5 * cm, y + 6, color=(0, 0, 0), width=0.7)
    c.t(3 * cm, y - 6, "GENEL TOPLAM", size=11, bold=True)
    c.t_right(c.W - 3 * cm, y - 6, fmt_tr(d["total"]) + " TL", size=12, bold=True)


# ----------------------------------------------------------------------------
# GİDER PUSULASI TEMPLATELERİ (4)
# ----------------------------------------------------------------------------

def render_pusula(c: C, data: dict, template_id: int):
    if template_id == 1:
        _pusula_t1_form(c, data)
    elif template_id == 2:
        _pusula_t2_tablo(c, data)
    elif template_id == 3:
        _pusula_t3_minimal(c, data)
    else:
        _pusula_t4_klasik(c, data)


def _pusula_t1_form(c: C, d: dict):
    """Form tarzı gider pusulası."""
    BLACK = (0, 0, 0)
    GREY = (0.4, 0.4, 0.4)
    LIGHT = (0.95, 0.95, 0.97)

    c.rect(1.5 * cm, c.H - 3 * cm, c.W - 3 * cm, 1.5 * cm, fill=LIGHT)
    c.t_center(c.W / 2, c.H - 2.5 * cm, "G İ D E R   P U S U L A S I", size=14, bold=True)
    c.t_center(c.W / 2, c.H - 3.0 * cm, "(VUK 234. madde)", size=8, color=GREY)

    y = c.H - 3.7 * cm
    c.t(2 * cm, y, "Pusula No:", size=9, color=GREY); c.t(4.5 * cm, y, d["doc_no"], size=10, bold=True)
    c.t(11 * cm, y, "Tarih:", size=9, color=GREY); c.t(13 * cm, y, fmt_date_tr(d["doc_date"]), size=10)
    c.line(2 * cm, y - 6, c.W - 2 * cm, y - 6, color=BLACK, width=0.4)

    # İşi yapan
    y -= 22
    c.t(2 * cm, y, "İŞİ YAPAN (Fatura kesemeyen)", size=8, bold=True, color=GREY)
    y -= 14
    c.t(2 * cm, y, "Adı Soyadı:", size=9); c.t(5 * cm, y, d["recipient"]["name"], size=10, bold=True)
    y -= 14
    c.t(2 * cm, y, "TCKN:", size=9); c.t(5 * cm, y, d["recipient"]["tckn"], size=10)
    y -= 14
    c.t(2 * cm, y, "Adresi:", size=9); c.t(5 * cm, y, d["recipient"]["addr"], size=10)
    c.line(2 * cm, y - 8, c.W - 2 * cm, y - 8, color=GREY, width=0.3)

    # Ödeyen
    y -= 24
    c.t(2 * cm, y, "ÖDEMEYİ YAPAN", size=8, bold=True, color=GREY)
    y -= 14
    c.t(2 * cm, y, "Adı Soyadı:", size=9); c.t(5 * cm, y, d["payer"]["name"], size=10, bold=True)
    y -= 14
    c.t(2 * cm, y, "Vergi No:", size=9); c.t(5 * cm, y, d["payer"]["tckn"], size=10)
    c.line(2 * cm, y - 8, c.W - 2 * cm, y - 8, color=GREY, width=0.3)

    # İş tanımı
    y -= 24
    c.t(2 * cm, y, "İŞİN/HİZMETİN MAHİYETİ", size=8, bold=True, color=GREY)
    y -= 14
    c.t(2 * cm, y, d["recipient"]["service"], size=11)

    # Tutar tablosu
    y -= 36
    c.rect(2 * cm, y - 80, c.W - 4 * cm, 80, stroke=BLACK, sw=0.6)
    rows = [
        ("Hizmet Bedeli (Brüt)", fmt_tr(d["net"]) + " TL"),
        (f"Stopaj %{int(d['stopaj_rate']*100)} (Gelir Vergisi Kesintisi)", "(-) " + fmt_tr(d["stopaj_amount"]) + " TL"),
        ("ÖDENECEK NET TUTAR", fmt_tr(d["payable"]) + " TL"),
    ]
    ry = y - 18
    for i, (lbl, val) in enumerate(rows):
        is_last = i == len(rows) - 1
        c.t(2.3 * cm, ry, lbl, size=10, bold=is_last)
        c.t_right(c.W - 2.3 * cm, ry, val, size=10 if not is_last else 11, bold=is_last)
        if not is_last:
            c.line(2 * cm, ry - 6, c.W - 2 * cm, ry - 6, color=GREY, width=0.2)
        ry -= 22


def _pusula_t2_tablo(c: C, d: dict):
    """Tablo formatlı gider pusulası."""
    NAVY = (0.13, 0.20, 0.42)
    GREY = (0.45, 0.45, 0.50)

    c.rect(0, c.H - 60, c.W, 60, fill=NAVY)
    c.t(2 * cm, c.H - 28, "GİDER PUSULASI", size=15, bold=True, color=(1, 1, 1))
    c.t(2 * cm, c.H - 47, f"VUK Md. 234 — Belge No: {d['doc_no']}", size=9, color=(0.85, 0.85, 0.95))
    c.t_right(c.W - 2 * cm, c.H - 28, fmt_date_tr(d["doc_date"]), size=12, bold=True, color=(1, 1, 1))

    y = c.H - 80
    table = [
        ("Ödemeyi Yapan",  d["payer"]["name"],     "Vergi No",  d["payer"]["tckn"]),
        ("İşi Yapan",      d["recipient"]["name"], "TCKN",      d["recipient"]["tckn"]),
        ("İşi Yapan Adresi", d["recipient"]["addr"][:40], "İl/İlçe", "İstanbul"),
        ("Hizmet/İş Konusu", d["recipient"]["service"], "Para Birimi", "TRY"),
    ]

    for i, (l1, v1, l2, v2) in enumerate(table):
        if i % 2 == 0:
            c.rect(2 * cm, y - 22, c.W - 4 * cm, 22, fill=(0.96, 0.96, 0.98))
        c.t(2.2 * cm, y - 14, l1, size=8, color=GREY)
        c.t(5.5 * cm, y - 14, v1, size=10)
        c.t(11.5 * cm, y - 14, l2, size=8, color=GREY)
        c.t(14 * cm, y - 14, v2, size=10)
        y -= 22

    y -= 20
    c.rect(2 * cm, y - 90, c.W - 4 * cm, 90, stroke=NAVY, sw=0.7)
    c.rect(2 * cm, y - 30, c.W - 4 * cm, 30, fill=NAVY)
    c.t(2.3 * cm, y - 22, "HESAPLAMA", size=11, bold=True, color=(1, 1, 1))

    rows = [
        (f"Brüt Tutar", fmt_tr(d["net"]) + " TL"),
        (f"Stopaj (%{int(d['stopaj_rate']*100)})", "- " + fmt_tr(d["stopaj_amount"]) + " TL"),
        ("Ödenen Net Tutar", fmt_tr(d["payable"]) + " TL"),
    ]
    ry = y - 50
    for i, (lbl, val) in enumerate(rows):
        is_last = i == len(rows) - 1
        c.t(2.3 * cm, ry, lbl, size=10, bold=is_last)
        c.t_right(c.W - 2.3 * cm, ry, val, size=10 if not is_last else 12, bold=is_last,
                  color=NAVY if is_last else (0, 0, 0))
        ry -= 18


def _pusula_t3_minimal(c: C, d: dict):
    """Sade çizgili minimal."""
    GREY = (0.4, 0.4, 0.4)

    c.t(2 * cm, c.H - 2.5 * cm, "GİDER PUSULASI", size=18, bold=True)
    c.t_right(c.W - 2 * cm, c.H - 2.5 * cm, d["doc_no"], size=12, color=GREY)
    c.t_right(c.W - 2 * cm, c.H - 3.2 * cm, fmt_date_tr(d["doc_date"]), size=10, color=GREY)
    c.line(2 * cm, c.H - 3.6 * cm, c.W - 2 * cm, c.H - 3.6 * cm, color=(0, 0, 0), width=0.4)

    y = c.H - 4.5 * cm
    c.t(2 * cm, y, "Bu pusula, aşağıdaki kişiye ödenen hizmet bedelini belgelemek üzere düzenlenmiştir.",
        size=9, color=GREY)

    y -= 30
    c.t(2 * cm, y, d["recipient"]["name"], size=14, bold=True)
    c.t(2 * cm, y - 16, f"TCKN: {d['recipient']['tckn']}", size=10, color=GREY)
    c.t(2 * cm, y - 30, d["recipient"]["addr"], size=10, color=GREY)

    y -= 60
    c.t(2 * cm, y, "Hizmet Konusu", size=8, color=GREY)
    c.t(2 * cm, y - 14, d["recipient"]["service"], size=12, bold=True)

    y -= 50
    c.line(2 * cm, y + 8, c.W - 2 * cm, y + 8, color=GREY, width=0.3)
    c.t(2 * cm, y, "Brüt Tutar", size=10, color=GREY)
    c.t_right(c.W - 2 * cm, y, fmt_tr(d["net"]) + " TL", size=11)
    y -= 18
    c.t(2 * cm, y, f"Stopaj (%{int(d['stopaj_rate']*100)})", size=10, color=GREY)
    c.t_right(c.W - 2 * cm, y, "- " + fmt_tr(d["stopaj_amount"]) + " TL", size=11)
    y -= 22
    c.line(2 * cm, y + 8, c.W - 2 * cm, y + 8, color=(0, 0, 0), width=0.6)
    c.t(2 * cm, y, "Ödenen Net Tutar", size=12, bold=True)
    c.t_right(c.W - 2 * cm, y, fmt_tr(d["payable"]) + " TL", size=14, bold=True)

    y -= 60
    c.t(2 * cm, y, "Ödemeyi Yapan", size=8, color=GREY)
    c.t(2 * cm, y - 14, d["payer"]["name"], size=10)
    c.t(2 * cm, y - 26, f"Vergi No: {d['payer']['tckn']}", size=9, color=GREY)


def _pusula_t4_klasik(c: C, d: dict):
    """Çerçeveli klasik form."""
    BLACK = (0, 0, 0)
    GREY = (0.5, 0.5, 0.5)

    c.rect(1.5 * cm, 1.5 * cm, c.W - 3 * cm, c.H - 3 * cm, stroke=BLACK, sw=1.0)
    c.line(1.5 * cm, c.H - 3 * cm, c.W - 1.5 * cm, c.H - 3 * cm, color=BLACK, width=1.2)

    c.t_center(c.W / 2, c.H - 2.4 * cm, "G İ D E R   P U S U L A S I", size=15, bold=True)
    c.t_center(c.W / 2, c.H - 2.85 * cm, "(213 sayılı VUK madde 234 gereği)", size=8, color=GREY)

    y = c.H - 3.7 * cm
    # Sol: ödemeyi yapan
    c.t(2 * cm, y, "ÖDEMEYİ YAPAN", size=9, bold=True, color=GREY)
    c.t(2 * cm, y - 14, d["payer"]["name"], size=11, bold=True)
    c.t(2 * cm, y - 28, f"TCKN: {d['payer']['tckn']}", size=9)

    # Sağ: belge bilgileri
    c.t(11 * cm, y, "Pusula No:", size=9, color=GREY)
    c.t(13.5 * cm, y, d["doc_no"], size=10, bold=True)
    c.t(11 * cm, y - 14, "Tarih:", size=9, color=GREY)
    c.t(13.5 * cm, y - 14, fmt_date_tr(d["doc_date"]), size=10)

    y -= 50
    c.line(2 * cm, y, c.W - 2 * cm, y, color=GREY, width=0.4)

    # İşi yapan
    y -= 18
    c.t(2 * cm, y, "İŞİ YAPAN (Belge kesemeyen)", size=9, bold=True, color=GREY)
    y -= 16
    c.t(2 * cm, y, "Adı Soyadı:", size=9); c.t(5 * cm, y, d["recipient"]["name"], size=11, bold=True)
    y -= 16
    c.t(2 * cm, y, "TCKN:", size=9); c.t(5 * cm, y, d["recipient"]["tckn"], size=10)
    y -= 16
    c.t(2 * cm, y, "Adres:", size=9); c.t(5 * cm, y, d["recipient"]["addr"], size=10)
    y -= 16
    c.t(2 * cm, y, "İş/Hizmet:", size=9); c.t(5 * cm, y, d["recipient"]["service"], size=10)

    # Hesaplama
    y -= 32
    c.line(2 * cm, y + 4, c.W - 2 * cm, y + 4, color=BLACK, width=0.4)
    c.t(2 * cm, y - 12, "Hesaplama", size=9, bold=True, color=GREY)

    y -= 30
    c.t(2 * cm, y, "Brüt Hizmet Bedeli", size=10)
    c.t_right(c.W - 2 * cm, y, fmt_tr(d["net"]) + " TL", size=10)
    y -= 18
    c.t(2 * cm, y, f"Gelir Vergisi Stopajı (%{int(d['stopaj_rate']*100)})", size=10)
    c.t_right(c.W - 2 * cm, y, "(-) " + fmt_tr(d["stopaj_amount"]) + " TL", size=10)
    y -= 22
    c.line(2 * cm, y + 8, c.W - 2 * cm, y + 8, color=BLACK, width=0.5)
    c.t(2 * cm, y - 6, "ÖDENEN NET TUTAR", size=11, bold=True)
    c.t_right(c.W - 2 * cm, y - 6, fmt_tr(d["payable"]) + " TL", size=12, bold=True)


# ----------------------------------------------------------------------------
# Belge verisi üretimi
# ----------------------------------------------------------------------------

def make_fatura_data(idx: int) -> dict:
    """Gider faturası — Deniz alıcı."""
    category = random.choice(["tech", "office", "utility", "landlord", "tech"])
    if category == "tech":
        vendor = random.choice(TECH_VENDORS)
        item_descs = random.sample(TECH_DESCS, k=random.randint(1, 3))
        unit_price = random.choice([1450, 2200, 3500, 4800, 6500, 8900, 12000, 18500])
    elif category == "office":
        vendor = random.choice(OFFICE_VENDORS)
        item_descs = random.sample(OFFICE_DESCS, k=random.randint(1, 4))
        unit_price = random.choice([280, 850, 1450, 2900, 4500, 7800, 14500, 22000])
    elif category == "utility":
        v = random.choice(UTILITY_VENDORS)
        vendor = v
        item_descs = [random.choice(UTILITY_DESCS[v["kind"]])]
        unit_price = random.choice([320, 480, 850, 1250, 1750])
    else:  # landlord
        vendor = random.choice(LANDLORD_VENDORS)
        item_descs = [random.choice(LANDLORD_DESCS)]
        unit_price = random.choice([8500, 12000, 15000, 18500, 22000])

    items = []
    for desc in item_descs:
        qty = random.randint(1, 3) if category == "office" else 1
        unit = unit_price + random.randint(-200, 800)
        items.append({"desc": desc, "qty": qty, "unit": float(unit), "total": float(qty * unit)})

    net = sum(it["total"] for it in items)
    vat_rate = random.choice([0.20, 0.20, 0.10, 0.20])  # ağırlıklı %20
    vat_amount = round(net * vat_rate, 2)
    total = round(net + vat_amount, 2)

    return {
        "vendor": vendor,
        "buyer": {"name": DENIZ["name"], "tckn": DENIZ["tckn"], "addr": DENIZ["address"], "vkn": DENIZ["tckn"]},
        "items": items,
        "net": round(net, 2),
        "vat_rate": vat_rate,
        "vat_amount": vat_amount,
        "total": total,
        "stopaj_amount": None,
        "stopaj_rate": None,
        "doc_no": gen_doc_no("FAT", idx),
        "doc_date": random_date_within(),
        "ettn": gen_ettn(),
    }


def make_smm_data(idx: int) -> dict:
    """SMM — Deniz hizmet veren (gelir)."""
    client = random.choice(SMM_CLIENTS)
    service = random.choice(SMM_SERVICES)
    net = random.choice([3500, 5500, 8000, 12000, 18000, 25000, 35000, 50000, 65000, 85000])
    net = float(net + random.randint(-500, 1500))

    stopaj_rate = 0.20  # GVK 94/2 — serbest meslek
    vat_rate = 0.20
    stopaj_amount = round(net * stopaj_rate, 2)
    vat_amount = round(net * vat_rate, 2)
    payable = round(net - stopaj_amount + vat_amount, 2)

    return {
        "vendor": {"name": DENIZ["name"], "tckn": DENIZ["tckn"], "addr": DENIZ["address"]},
        "buyer": {"name": client["name"], "vkn": client["vkn"], "addr": client["addr"], "tckn": client["vkn"]},
        "items": [{"desc": service, "qty": 1, "unit": net, "total": net}],
        "net": net,
        "vat_rate": vat_rate,
        "vat_amount": vat_amount,
        "stopaj_rate": stopaj_rate,
        "stopaj_amount": stopaj_amount,
        "total": round(net + vat_amount, 2),
        "payable": payable,
        "doc_no": gen_doc_no("SMM", idx),
        "doc_date": random_date_within(),
        "ettn": gen_ettn(),
    }


def make_fis_data(idx: int, is_fuel: bool = False) -> dict:
    if is_fuel:
        vendor = next(v for v in RETAIL_VENDORS if "Petrol" in v["name"])
        unit = round(random.uniform(38.5, 47.8), 2)
        litres = round(random.uniform(15, 60), 2)
        total = round(unit * litres, 2)
        vat_rate = 0.20
        net = round(total / (1 + vat_rate), 2)
        vat_amount = round(total - net, 2)
        items = [{"desc": random.choice(["Kurşunsuz 95", "Motorin", "Kurşunsuz 95 Pro"]),
                  "qty": litres, "unit": unit, "total": total}]
    else:
        vendor = random.choice([v for v in RETAIL_VENDORS if "Petrol" not in v["name"]])
        is_cafe = "Kahve" in vendor["name"] or "Starbucks" in vendor["name"]
        pool = RETAIL_ITEM_POOLS["cafe"] if is_cafe else RETAIL_ITEM_POOLS["market"]
        n_items = random.randint(2, 6)
        chosen = random.sample(pool, k=min(n_items, len(pool)))
        items = []
        for desc, base_price in chosen:
            qty = random.randint(1, 3) if not is_cafe else 1
            items.append({"desc": desc, "qty": qty, "unit": base_price, "total": qty * base_price})
        total_with_vat = sum(it["total"] for it in items)
        vat_rate = random.choice([0.10, 0.10, 0.20, 0.01])
        net = round(total_with_vat / (1 + vat_rate), 2)
        vat_amount = round(total_with_vat - net, 2)
        total = round(total_with_vat, 2)

    return {
        "vendor": vendor,
        "items": items,
        "net": net,
        "vat_rate": vat_rate,
        "vat_amount": vat_amount,
        "total": total,
        "stopaj_amount": None,
        "stopaj_rate": None,
        "doc_no": gen_doc_no("FIS", idx)[3:],  # daha kısa
        "doc_date": random_date_within(),
        "ettn": None,
        "buyer": None,
    }


def make_pusula_data(idx: int) -> dict:
    recipient = random.choice(PUSULA_RECIPIENTS)
    net = float(random.choice([1500, 2500, 4000, 6000, 8500, 12000, 15000]))
    stopaj_rate = 0.20  # GVK 94 — vergi mükellefi olmayan kişiye yapılan ödemeler
    stopaj_amount = round(net * stopaj_rate, 2)
    payable = round(net - stopaj_amount, 2)

    return {
        "recipient": recipient,
        "payer": {"name": DENIZ["name"], "tckn": DENIZ["tckn"]},
        "net": net,
        "stopaj_rate": stopaj_rate,
        "stopaj_amount": stopaj_amount,
        "payable": payable,
        "vat_rate": None,
        "vat_amount": None,
        "total": net,
        "doc_no": gen_doc_no("GP", idx)[2:],
        "doc_date": random_date_within(),
        "ettn": None,
        "vendor": None,
        "buyer": None,
        "items": [{"desc": recipient["service"], "qty": 1, "unit": net, "total": net}],
    }


# ----------------------------------------------------------------------------
# Ground truth oluşturma
# ----------------------------------------------------------------------------

def gt_from_fatura(d: dict) -> dict:
    return {
        "doc_type": "fatura",
        "doc_number": d["doc_no"],
        "doc_date": d["doc_date"].isoformat(),
        "vendor_name": d["vendor"]["name"],
        "vendor_tax_number": d["vendor"]["vkn"],
        "vendor_address": d["vendor"]["addr"],
        "buyer_name": d["buyer"]["name"],
        "buyer_tax_number": d["buyer"]["tckn"],
        "ettn": d.get("ettn"),
        "line_items": [{"description": it["desc"], "quantity": it["qty"],
                        "unit_price": it["unit"], "total": it["total"]} for it in d["items"]],
        "net_amount": d["net"],
        "vat_rate": d["vat_rate"],
        "vat_amount": d["vat_amount"],
        "stopaj_rate": None,
        "stopaj_amount": None,
        "total_amount": d["total"],
        "payable_amount": d["total"],
        "currency": "TRY",
    }


def gt_from_smm(d: dict) -> dict:
    return {
        "doc_type": "smm",
        "doc_number": d["doc_no"],
        "doc_date": d["doc_date"].isoformat(),
        "vendor_name": d["vendor"]["name"],
        "vendor_tax_number": d["vendor"]["tckn"],
        "vendor_address": d["vendor"]["addr"],
        "buyer_name": d["buyer"]["name"],
        "buyer_tax_number": d["buyer"]["vkn"],
        "ettn": d.get("ettn"),
        "line_items": [{"description": it["desc"], "quantity": it["qty"],
                        "unit_price": it["unit"], "total": it["total"]} for it in d["items"]],
        "net_amount": d["net"],
        "vat_rate": d["vat_rate"],
        "vat_amount": d["vat_amount"],
        "stopaj_rate": d["stopaj_rate"],
        "stopaj_amount": d["stopaj_amount"],
        "total_amount": d["total"],
        "payable_amount": d["payable"],
        "currency": "TRY",
    }


def gt_from_fis(d: dict) -> dict:
    return {
        "doc_type": "fis",
        "doc_number": d["doc_no"],
        "doc_date": d["doc_date"].isoformat(),
        "vendor_name": d["vendor"]["name"],
        "vendor_tax_number": d["vendor"]["vkn"],
        "vendor_address": d["vendor"]["addr"],
        "buyer_name": None,
        "buyer_tax_number": None,
        "ettn": None,
        "line_items": [{"description": it["desc"], "quantity": it["qty"],
                        "unit_price": it["unit"], "total": it["total"]} for it in d["items"]],
        "net_amount": d["net"],
        "vat_rate": d["vat_rate"],
        "vat_amount": d["vat_amount"],
        "stopaj_rate": None,
        "stopaj_amount": None,
        "total_amount": d["total"],
        "payable_amount": d["total"],
        "currency": "TRY",
    }


def gt_from_pusula(d: dict) -> dict:
    return {
        "doc_type": "pusula",
        "doc_number": d["doc_no"],
        "doc_date": d["doc_date"].isoformat(),
        "vendor_name": d["recipient"]["name"],  # işi yapan
        "vendor_tax_number": d["recipient"]["tckn"],
        "vendor_address": d["recipient"]["addr"],
        "buyer_name": d["payer"]["name"],  # ödemeyi yapan
        "buyer_tax_number": d["payer"]["tckn"],
        "ettn": None,
        "line_items": [{"description": d["recipient"]["service"], "quantity": 1,
                        "unit_price": d["net"], "total": d["net"]}],
        "net_amount": d["net"],
        "vat_rate": None,
        "vat_amount": None,
        "stopaj_rate": d["stopaj_rate"],
        "stopaj_amount": d["stopaj_amount"],
        "total_amount": d["total"],
        "payable_amount": d["payable"],
        "currency": "TRY",
    }


# ----------------------------------------------------------------------------
# Çalıştırma planı
# ----------------------------------------------------------------------------

@dataclass
class Plan:
    doc_id: str
    doc_type: str       # fatura | smm | fis | pusula
    template_id: int    # 1..4
    font: str
    difficulty: str     # easy | medium | hard
    output_format: str  # pdf | png
    is_fuel: bool = False  # sadece fis için


def build_plan() -> list[Plan]:
    """100 belge için stratejik planlama."""
    plan: list[Plan] = []

    # Fatura: 33
    n_fatura = 33
    for i in range(n_fatura):
        plan.append(Plan(
            doc_id=f"fat_{i+1:03d}",
            doc_type="fatura",
            template_id=(i % 4) + 1,
            font=INVOICE_FONTS[i % len(INVOICE_FONTS)],
            difficulty="easy",  # geçici, aşağıda dağıtılacak
            output_format="pdf",
        ))

    # SMM: 25
    n_smm = 25
    for i in range(n_smm):
        plan.append(Plan(
            doc_id=f"smm_{i+1:03d}",
            doc_type="smm",
            template_id=(i % 4) + 1,
            font=INVOICE_FONTS[(i + 1) % len(INVOICE_FONTS)],
            difficulty="easy",
            output_format="pdf",
        ))

    # Fiş: 25 (5 yakıt + 20 perakende)
    n_fis = 25
    for i in range(n_fis):
        plan.append(Plan(
            doc_id=f"fis_{i+1:03d}",
            doc_type="fis",
            template_id=(i % 4) + 1,
            font=RECEIPT_FONTS[i % len(RECEIPT_FONTS)],
            difficulty="easy",
            output_format="pdf",
            is_fuel=(i >= 20),  # son 5 yakıt fişi
        ))

    # Pusula: 17
    n_pusula = 17
    for i in range(n_pusula):
        plan.append(Plan(
            doc_id=f"pus_{i+1:03d}",
            doc_type="pusula",
            template_id=(i % 4) + 1,
            font=INVOICE_FONTS[(i + 2) % len(INVOICE_FONTS)],
            difficulty="easy",
            output_format="pdf",
        ))

    # Difficulty + format dağıtımı (yaklaşık 60% easy/PDF, 25% medium/PNG, 15% hard/PNG)
    rng = random.Random(20260510)
    indices = list(range(len(plan)))
    rng.shuffle(indices)
    n_total = len(plan)
    n_medium = int(n_total * 0.25)  # 25
    n_hard = int(n_total * 0.15)    # 15

    for i, idx in enumerate(indices):
        if i < n_hard:
            plan[idx].difficulty = "hard"
            plan[idx].output_format = "png"
        elif i < n_hard + n_medium:
            plan[idx].difficulty = "medium"
            plan[idx].output_format = "png"
        else:
            plan[idx].difficulty = "easy"
            # 70% PDF, 30% PNG (clean)
            plan[idx].output_format = "pdf" if rng.random() < 0.7 else "png"

    return plan


# ----------------------------------------------------------------------------
# Ana üretim akışı
# ----------------------------------------------------------------------------

def render_doc(plan_item: Plan):
    pdf_path = DOCS_DIR / f"{plan_item.doc_id}.pdf"

    # 1. PDF üret
    c = C(pdf_path, plan_item.font)

    if plan_item.doc_type == "fatura":
        data = make_fatura_data(int(plan_item.doc_id.split("_")[1]))
        render_fatura(c, data, plan_item.template_id)
        gt = gt_from_fatura(data)
    elif plan_item.doc_type == "smm":
        data = make_smm_data(int(plan_item.doc_id.split("_")[1]))
        render_smm(c, data, plan_item.template_id)
        gt = gt_from_smm(data)
    elif plan_item.doc_type == "fis":
        data = make_fis_data(int(plan_item.doc_id.split("_")[1]), is_fuel=plan_item.is_fuel)
        render_fis(c, data, plan_item.template_id)
        gt = gt_from_fis(data)
    else:  # pusula
        data = make_pusula_data(int(plan_item.doc_id.split("_")[1]))
        render_pusula(c, data, plan_item.template_id)
        gt = gt_from_pusula(data)

    c.save()

    # 2. Format → PNG ise dönüştür
    final_path = pdf_path
    if plan_item.output_format == "png":
        png_path = DOCS_DIR / f"{plan_item.doc_id}.png"
        pdf_to_png(pdf_path, png_path, plan_item.difficulty, dpi=200)
        pdf_path.unlink()  # PDF'i sil, sadece PNG kalsın
        final_path = png_path

    # 3. Ground truth yaz
    gt["doc_id"] = plan_item.doc_id
    gt["template_id"] = plan_item.template_id
    gt["font"] = plan_item.font
    gt["difficulty"] = plan_item.difficulty
    gt["format"] = plan_item.output_format
    gt["filename"] = final_path.name

    gt_path = GT_DIR / f"{plan_item.doc_id}.json"
    with gt_path.open("w", encoding="utf-8") as f:
        json.dump(gt, f, ensure_ascii=False, indent=2, default=str)

    return gt


def main():
    plan = build_plan()
    print(f"Plan: {len(plan)} belge üretilecek")
    print(f"  - Fatura:  {sum(1 for p in plan if p.doc_type == 'fatura')}")
    print(f"  - SMM:     {sum(1 for p in plan if p.doc_type == 'smm')}")
    print(f"  - Fiş:     {sum(1 for p in plan if p.doc_type == 'fis')}")
    print(f"  - Pusula:  {sum(1 for p in plan if p.doc_type == 'pusula')}")
    print(f"  - PDF:     {sum(1 for p in plan if p.output_format == 'pdf')}")
    print(f"  - PNG:     {sum(1 for p in plan if p.output_format == 'png')}")
    print(f"  - Easy:    {sum(1 for p in plan if p.difficulty == 'easy')}")
    print(f"  - Medium:  {sum(1 for p in plan if p.difficulty == 'medium')}")
    print(f"  - Hard:    {sum(1 for p in plan if p.difficulty == 'hard')}")

    manifest = []
    for i, p in enumerate(plan, 1):
        try:
            gt = render_doc(p)
            manifest.append({
                "doc_id": p.doc_id,
                "doc_type": p.doc_type,
                "template_id": p.template_id,
                "font": p.font,
                "difficulty": p.difficulty,
                "format": p.output_format,
                "filename": gt["filename"],
            })
            if i % 10 == 0:
                print(f"  [{i:3d}/{len(plan)}] {p.doc_id} ({p.doc_type}/T{p.template_id}/{p.font}/{p.difficulty})")
        except Exception as e:
            print(f"  HATA: {p.doc_id}: {e}")
            raise

    manifest_path = EVAL_DIR / "manifest.json"
    with manifest_path.open("w", encoding="utf-8") as f:
        json.dump({
            "total": len(manifest),
            "freelancer": DENIZ,
            "generated_at": datetime.now().isoformat(),
            "documents": manifest,
        }, f, ensure_ascii=False, indent=2)

    print(f"\nTamamlandı: {len(manifest)} belge")
    print(f"  Belgeler:    {DOCS_DIR}")
    print(f"  Ground truth: {GT_DIR}")
    print(f"  Manifest:     {manifest_path}")


if __name__ == "__main__":
    main()
