"""
Test PDF'leri üretir — v2 (OCR dostu, düz paragraf düzeni).
Çıktı: scripts/test_docs_v2/
Kullanım: venv/bin/python scripts/generate_test_docs_v2.py
"""

import os
import sys

# Fonts klasörü yoksa uyar
FONT_PATH = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
if not os.path.exists(FONT_PATH):
    # Alternatif: DejaVuSans (macOS'ta genellikle yoktur, Linux container'da olabilir)
    ALT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    if os.path.exists(ALT):
        FONT_PATH = ALT
    else:
        print("UYARI: Arial Unicode.ttf veya DejaVuSans.ttf bulunamadı, varsayılan font kullanılacak")
        FONT_PATH = None

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, HRFlowable, Table, TableStyle
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# ---------------------------------------------------------------------------
# Font kaydı
# ---------------------------------------------------------------------------
FONT_NAME = "Helvetica"  # fallback
if FONT_PATH:
    try:
        pdfmetrics.registerFont(TTFont("ArialUni", FONT_PATH))
        pdfmetrics.registerFont(TTFont("ArialUni-Bold", FONT_PATH))  # same file, bold via HTML tags
        pdfmetrics.registerFontFamily(
            "ArialUni",
            normal="ArialUni",
            bold="ArialUni-Bold",
            italic="ArialUni",
            boldItalic="ArialUni-Bold",
        )
        FONT_NAME = "ArialUni"
    except Exception as e:
        print(f"Font yüklenemedi: {e}, Helvetica kullanılacak")

# ---------------------------------------------------------------------------
# Renkler
# ---------------------------------------------------------------------------
INDIGO = colors.HexColor("#4F46E5")
GREY = colors.HexColor("#6B7280")
LIGHT = colors.HexColor("#F3F4F6")
RED = colors.HexColor("#DC2626")
GREEN = colors.HexColor("#059669")

# ---------------------------------------------------------------------------
# Yardımcı: Türkçe sayı formatı  65000.00 → "65.000,00"
# ---------------------------------------------------------------------------
def fmt(n: float) -> str:
    s = f"{n:,.2f}"               # 65,000.00  (English)
    s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return s                       # 65.000,00  (Turkish)

# ---------------------------------------------------------------------------
# Yardımcı: paragraf oluştur
# ---------------------------------------------------------------------------
styles = getSampleStyleSheet()

def P(text, size=10, bold=False, color=colors.black, align="LEFT"):
    alignment = {"LEFT": 0, "CENTER": 1, "RIGHT": 2}.get(align, 0)
    style = ParagraphStyle(
        name=f"p_{size}_{bold}_{align}",
        fontName=FONT_NAME,
        fontSize=size,
        textColor=color,
        alignment=alignment,
        spaceAfter=2,
        leading=size * 1.4,
    )
    content = f"<b>{text}</b>" if bold else text
    return Paragraph(content, style)

def HR():
    return HRFlowable(width="100%", thickness=1, color=GREY, spaceAfter=4)

# ---------------------------------------------------------------------------
# Ortak bölümler
# ---------------------------------------------------------------------------
def invoice_header(company, address, tax_no, doc_no, doc_date):
    """Fatura başlık bilgileri — düz paragraflar (OCR dostu)."""
    return [
        P(company, size=13, bold=True),
        P(address, size=9, color=GREY),
        P(f"Vergi No: {tax_no}", size=9, color=GREY),
        Spacer(1, 0.3*cm),
        P("FATURA", size=20, bold=True, color=INDIGO),
        Spacer(1, 0.2*cm),
        P(f"Fatura No: {doc_no}"),
        P(f"Tarih: {doc_date}"),
        Spacer(1, 0.4*cm),
        HR(),
        Spacer(1, 0.3*cm),
    ]

def totals_para(sub, vat_rate, vat_override=None):
    """
    Finansal tutarları düz paragraf olarak yazar.
    Anahtar kelime ve değer AYNI satırda → OCR regex çalışır.
    """
    vat = vat_override if vat_override is not None else round(sub * vat_rate, 2)
    grand = round(sub + vat, 2)
    pct = int(vat_rate * 100)
    return [
        Spacer(1, 0.4*cm),
        HR(),
        Spacer(1, 0.3*cm),
        P(f"Matrah: TL {fmt(sub)}", align="RIGHT"),
        P(f"KDV Orani: %{pct}", align="RIGHT"),
        P(f"KDV Tutari: TL {fmt(vat)}", align="RIGHT"),
        Spacer(1, 0.2*cm),
        P(f"Genel Toplam: TL {fmt(grand)}", size=12, bold=True, align="RIGHT"),
        Spacer(1, 0.5*cm),
    ]

def items_table(rows):
    """Kalem tablosu (satır: [açıklama, miktar, birim fiyat, tutar])."""
    header = ["Aciklama", "Miktar", "Birim Fiyat (TL)", "Tutar (TL)"]
    data = [header] + [[r[0], str(r[1]), fmt(r[2]), fmt(r[3])] for r in rows]
    col_widths = [9*cm, 2*cm, 4*cm, 4*cm]
    tbl = Table(data, colWidths=col_widths)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), INDIGO),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, -1), FONT_NAME),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ("BACKGROUND", (0, 1), (-1, -1), LIGHT),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
    ]))
    return [tbl]

def build_pdf(path, elements):
    doc = SimpleDocTemplate(
        path, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm,
    )
    doc.build(elements)
    print(f"  OK  {path}")

# ---------------------------------------------------------------------------
# 13 Test senaryosu
# ---------------------------------------------------------------------------
OUT = os.path.join(os.path.dirname(__file__), "test_docs_v2")
os.makedirs(OUT, exist_ok=True)

def doc01():
    """Normal yazilim danismanlik faturasi — temiz."""
    elems = invoice_header(
        "Gelisim Yazilim ve Teknoloji A.S.",
        "Maslak Mah. Buyukdere Cad. No:225 Sisli/Istanbul",
        "3820194567",
        "GYT-2025-00341",
        "15.03.2025",
    )
    elems += items_table([
        ["Yazilim Danismanlik Hizmeti", 1, 28000.00, 28000.00],
    ])
    elems += totals_para(28000.00, 0.20)
    build_pdf(f"{OUT}/01_yazilim_danismanlik.pdf", elems)

def doc02():
    """Ofis kira faturasi — stopaj tetikler."""
    elems = invoice_header(
        "Doruk Gayrimenkul Yatirim A.S.",
        "Levent Mah. Kanyon Is Merkezi No:11 Besiktas/Istanbul",
        "4610238750",
        "DGY-2025-00892",
        "01.04.2025",
    )
    elems += items_table([
        ["Ofis Kira Bedeli - Nisan 2025", 1, 18500.00, 18500.00],
    ])
    elems += totals_para(18500.00, 0.20)
    build_pdf(f"{OUT}/02_kira_faturasi.pdf", elems)

def doc03():
    """Bilgisayar ekipman faturasi — amortisman tetikler (>6900 TL)."""
    elems = invoice_header(
        "Teknosa Bilisim Urunleri Ltd. Sti.",
        "Umraniye Sanayi Mah. Aymerkez No:3 Umraniye/Istanbul",
        "7234561890",
        "TKN-2025-04421",
        "10.03.2025",
    )
    elems += items_table([
        ["Apple MacBook Pro 14 M3 Pro", 1, 65000.00, 65000.00],
        ["USB-C Hub Aksesuar", 1, 850.00, 850.00],
    ])
    elems += totals_para(65850.00, 0.20)
    build_pdf(f"{OUT}/03_ekipman_faturasi.pdf", elems)

def doc04():
    """Ikinci ayni belge numarasi — duplicate risk."""
    elems = invoice_header(
        "Gelisim Yazilim ve Teknoloji A.S.",
        "Maslak Mah. Buyukdere Cad. No:225 Sisli/Istanbul",
        "3820194567",
        "GYT-2025-00341",   # <-- ayni belge no
        "15.03.2025",
    )
    elems += items_table([
        ["Yazilim Danismanlik Hizmeti", 1, 28000.00, 28000.00],
    ])
    elems += totals_para(28000.00, 0.20)
    build_pdf(f"{OUT}/04_duplicate_belge.pdf", elems)

def doc05():
    """Cok yuksek tutarli belge — tutar anomalisi risk."""
    elems = invoice_header(
        "Titan Insaat ve Muhendislik A.S.",
        "Atataturk Bulvari No:89 Cankaya/Ankara",
        "5901847362",
        "TIT-2025-00017",
        "20.03.2025",
    )
    elems += items_table([
        ["Yapi Denetim ve Proje Yonetim Hizmeti", 1, 980000.00, 980000.00],
    ])
    elems += totals_para(980000.00, 0.20)
    build_pdf(f"{OUT}/05_tutar_anomalisi.pdf", elems)

def doc06():
    """Eski tarihli belge — old_document risk (2022)."""
    elems = invoice_header(
        "Klasik Muhasebe Hizmetleri Ltd.",
        "Eski Buyukdere Cad. No:14 Kagithane/Istanbul",
        "2347891056",
        "KMH-2022-03391",
        "12.06.2022",
    )
    elems += items_table([
        ["Muhasebe Danismanlik Hizmeti Q2 2022", 1, 7500.00, 7500.00],
    ])
    elems += totals_para(7500.00, 0.10)
    build_pdf(f"{OUT}/06_eski_tarihli.pdf", elems)

def doc07():
    """KDV tutarsizligi — vat_mismatch risk."""
    sub = 15000.00
    vat_rate = 0.20
    wrong_vat = 2000.00  # dogru: 3000
    elems = invoice_header(
        "Hizli Lojistik ve Tasimacılik A.S.",
        "Ikitelli OSB Mah. No:55 Bagcilar/Istanbul",
        "6123456780",
        "HLT-2025-01183",
        "05.04.2025",
    )
    elems += items_table([
        ["Sehir Ici Lojistik Hizmet", 1, 15000.00, 15000.00],
    ])
    elems += totals_para(sub, vat_rate, vat_override=wrong_vat)
    build_pdf(f"{OUT}/07_kdv_tutarsizligi.pdf", elems)

def doc08():
    """Grafik tasarim hizmeti — gelir faturasi, temiz."""
    elems = invoice_header(
        "Kreatif Tasarim Stüdyosu",
        "Beyoglu Mah. Istiklal Cad. No:210 Beyoglu/Istanbul",
        "8901234567",
        "KTS-2025-00156",
        "22.03.2025",
    )
    elems += items_table([
        ["Logo ve Marka Kimlik Tasarimi", 1, 12500.00, 12500.00],
        ["Sosyal Medya Gorsel Paketi", 1, 4500.00, 4500.00],
    ])
    elems += totals_para(17000.00, 0.20)
    build_pdf(f"{OUT}/08_grafik_tasarim.pdf", elems)

def doc09():
    """Elektrik faturasi — gider, kamu hizmet."""
    elems = invoice_header(
        "BEDAS Baskent Elektrik Dagitim A.S.",
        "Baglica Mah. Fatih Sultan Mehmet Cad. No:7 Etimesgut/Ankara",
        "0012345679",
        "BED-2025-987654",
        "28.03.2025",
    )
    elems += [
        P("ELEKTRIK FATURASI", size=14, bold=True, color=INDIGO),
        Spacer(1, 0.3*cm),
        P("Abone No: 123456789"),
        P("Donem: Mart 2025"),
        P("Tuketim: 487 kWh"),
        Spacer(1, 0.3*cm),
    ]
    elems += totals_para(3850.00, 0.20)
    build_pdf(f"{OUT}/09_elektrik_faturasi.pdf", elems)

def doc10():
    """Eglence masrafi — ozel/kisisel gider (yemek ve eglence)."""
    elems = invoice_header(
        "Lezzetli Restoran ve Cafe",
        "Nisantasi Mah. Tesvikiye Cad. No:88 Sisli/Istanbul",
        "3456789012",
        "LRC-2025-00524",
        "14.04.2025",
    )
    elems += items_table([
        ["Is Yemegi - 8 Kisi", 8, 450.00, 3600.00],
        ["Icecek ve Meyve Suyu", 8, 85.00, 680.00],
    ])
    elems += totals_para(4280.00, 0.10)
    build_pdf(f"{OUT}/10_eglence_masrafi.pdf", elems)

def doc11():
    """Yazilim aboneligi — SaaS, dusuk KDV."""
    elems = invoice_header(
        "CloudSoft Yazilim Hizmetleri A.S.",
        "Cyberpark Bilkent No:12 Cankaya/Ankara",
        "9012345678",
        "CSW-2025-00731",
        "01.04.2025",
    )
    elems += items_table([
        ["Proje Yonetim Yazilimi - Yillik Lisans", 1, 9800.00, 9800.00],
        ["Bulut Depolama - 500GB", 1, 1200.00, 1200.00],
    ])
    elems += totals_para(11000.00, 0.20)
    build_pdf(f"{OUT}/11_yazilim_aboneligi.pdf", elems)

def doc12():
    """Egitim ve seminer faturasi."""
    elems = invoice_header(
        "Uzman Egitim Akademisi Ltd. Sti.",
        "Bahariye Cad. No:34 Kadikoy/Istanbul",
        "1234509876",
        "UEA-2025-00289",
        "08.04.2025",
    )
    elems += items_table([
        ["Python ile Veri Bilimi Egitimi (5 Gun)", 1, 8500.00, 8500.00],
        ["Egitim Materyalleri ve Sertifika", 1, 500.00, 500.00],
    ])
    elems += totals_para(9000.00, 0.20)
    build_pdf(f"{OUT}/12_egitim_faturasi.pdf", elems)

def doc13():
    """Eski tarihli ekipman faturasi — eski belge + amortisman."""
    elems = invoice_header(
        "Diyalog Elektronik Ticaret A.S.",
        "Dudullu OSB 1. Cadde No:14 Umraniye/Istanbul",
        "5678901234",
        "DET-2022-08841",
        "25.09.2022",
    )
    elems += items_table([
        ["Dell XPS 15 Dizustu Bilgisayar", 1, 32000.00, 32000.00],
        ["Garantili Is Istasyonu Paketi", 1, 8500.00, 8500.00],
    ])
    elems += totals_para(40500.00, 0.20)
    build_pdf(f"{OUT}/13_eski_ekipman.pdf", elems)

# ---------------------------------------------------------------------------
# Ana akis
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print(f"PDFler uretiliyor → {OUT}/\n")
    doc01(); doc02(); doc03(); doc04(); doc05()
    doc06(); doc07(); doc08(); doc09(); doc10()
    doc11(); doc12(); doc13()
    print("\nTamamlandi. 13 PDF olusturuldu.")
    print("\nBeklenen sonuclar:")
    print("  01 → temiz, yazilim_danismanlik/diger_hizmet")
    print("  02 → stopaj onerisi, kira")
    print("  03 → amortisman onerisi, ekipman")
    print("  04 → duplicate risk (ayni no/tutar ile 01)")
    print("  05 → tutar anomalisi risk")
    print("  06 → eski belge risk (2022)")
    print("  07 → kdv tutarsizligi risk")
    print("  08 → temiz, grafik_tasarim/diger_hizmet")
    print("  09 → elektrik/kamu hizmet")
    print("  10 → eglence masrafi/diger")
    print("  11 → yazilim aboneligi/diger_hizmet")
    print("  12 → egitim/diger_hizmet")
    print("  13 → eski belge risk (2022) + amortisman onerisi")
