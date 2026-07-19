"""
Gelir belgesi (SMM) test PDFleri — v1
Çıktı: scripts/income_test_docs/
Kullanım: venv/bin/python scripts/generate_income_test_docs.py

Yükleme sırası önemlidir (aşağıdaki tabloya bakın).
"""

import os, sys

FONT_PATH = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
if not os.path.exists(FONT_PATH):
    ALT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    FONT_PATH = ALT if os.path.exists(ALT) else None

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable, Table, TableStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT_NAME = "Helvetica"
if FONT_PATH:
    try:
        pdfmetrics.registerFont(TTFont("ArialUni", FONT_PATH))
        pdfmetrics.registerFont(TTFont("ArialUni-Bold", FONT_PATH))
        pdfmetrics.registerFontFamily("ArialUni", normal="ArialUni", bold="ArialUni-Bold",
                                       italic="ArialUni", boldItalic="ArialUni-Bold")
        FONT_NAME = "ArialUni"
    except Exception:
        pass

INDIGO = colors.HexColor("#4F46E5")
GREY   = colors.HexColor("#6B7280")
GREEN  = colors.HexColor("#059669")
LIGHT  = colors.HexColor("#F3F4F6")

def fmt(n):
    s = f"{n:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")

def P(text, size=10, bold=False, color=colors.black, align="LEFT"):
    a = {"LEFT": 0, "CENTER": 1, "RIGHT": 2}.get(align, 0)
    style = ParagraphStyle(
        name=f"p_{size}_{bold}_{align}",
        fontName=FONT_NAME,
        fontSize=size, textColor=color, alignment=a,
        spaceAfter=2, leading=size * 1.4,
    )
    return Paragraph(f"<b>{text}</b>" if bold else text, style)

def HR():
    return HRFlowable(width="100%", thickness=1, color=GREY, spaceAfter=4)

def smm_header(company, tax_no, doc_no, doc_date):
    return [
        P("SERBEST MESLEK MAKBUZU", size=16, bold=True, color=INDIGO, align="CENTER"),
        Spacer(1, 0.3*cm),
        P(f"Duzenleyen: {company}", size=11, bold=True),
        P(f"Vergi No: {tax_no}", size=9, color=GREY),
        Spacer(1, 0.2*cm),
        P(f"Makbuz No: {doc_no}"),
        P(f"Tarih: {doc_date}"),
        Spacer(1, 0.3*cm), HR(), Spacer(1, 0.3*cm),
    ]

def smm_service(alici, alici_vkn, hizmet, brut):
    return [
        P(f"Alan (Alici): {alici}"),
        P(f"Alici VKN: {alici_vkn}", size=9, color=GREY),
        Spacer(1, 0.3*cm),
        P(f"Hizmetin Konusu: {hizmet}"),
        Spacer(1, 0.4*cm),
    ]

def smm_totals_with_stopaj(brut, vat_rate=0.20):
    """Stopaj KESILMIS SMM — dogru format."""
    stopaj = round(brut * 0.20, 2)
    net_tahsilat = round(brut - stopaj, 2)
    kdv = round(brut * vat_rate, 2)
    genel_toplam = round(net_tahsilat + kdv, 2)
    pct = int(vat_rate * 100)
    return [
        HR(), Spacer(1, 0.3*cm),
        P(f"Matrah: TL {fmt(brut)}", align="RIGHT"),
        P(f"Stopaj Orani: %20 (GVK 94. madde)", align="RIGHT"),
        P(f"Stopaj Tutari: TL {fmt(stopaj)}", align="RIGHT"),
        P(f"Net Tahsilat: TL {fmt(net_tahsilat)}", align="RIGHT"),
        P(f"KDV Orani: %{pct}", align="RIGHT"),
        P(f"KDV Tutari: TL {fmt(kdv)}", align="RIGHT"),
        Spacer(1, 0.2*cm),
        P(f"Genel Toplam: TL {fmt(genel_toplam)}", size=12, bold=True, align="RIGHT"),
        Spacer(1, 0.5*cm),
    ]

def smm_totals_without_stopaj(brut, vat_rate=0.20):
    """Stopaj KESILMEMIS SMM — stopaj_missing riski tetikler."""
    kdv = round(brut * vat_rate, 2)
    genel_toplam = round(brut + kdv, 2)  # Stopaj yok, tam brut + KDV
    pct = int(vat_rate * 100)
    return [
        HR(), Spacer(1, 0.3*cm),
        P(f"Matrah: TL {fmt(brut)}", align="RIGHT"),
        P(f"KDV Orani: %{pct}", align="RIGHT"),
        P(f"KDV Tutari: TL {fmt(kdv)}", align="RIGHT"),
        Spacer(1, 0.2*cm),
        P(f"Genel Toplam: TL {fmt(genel_toplam)}", size=12, bold=True, align="RIGHT"),
        Spacer(1, 0.5*cm),
    ]

def build(path, elems):
    doc = SimpleDocTemplate(path, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm)
    doc.build(elems)
    print(f"  OK  {path}")

OUT = os.path.join(os.path.dirname(__file__), "income_test_docs")
os.makedirs(OUT, exist_ok=True)

# ---------------------------------------------------------------------------
# GRUP A — Stopaj testleri (tek tek yukle, sirada)
# ---------------------------------------------------------------------------

def smm_a01():
    """A01: Temiz SMM — stopaj dogru kesilmis. (Makbuz No: SMM-2025-0001)"""
    e = smm_header("Ahmet Yilmaz Serbest Danismanlik", "12345678901", "SMM-2025-0001", "10.03.2025")
    e += smm_service("Alfa Teknoloji A.S.", "1234567890", "Web Yazilim Danismanlik Hizmeti - Mart 2025", 12000)
    e += smm_totals_with_stopaj(12000.00, 0.20)
    build(f"{OUT}/A01_smm_temiz_stopajli.pdf", e)

def smm_a02():
    """A02: Stopaj kesilmemis SMM — stopaj_missing riski. (Makbuz No: SMM-2025-0002)"""
    e = smm_header("Ahmet Yilmaz Serbest Danismanlik", "12345678901", "SMM-2025-0002", "15.03.2025")
    e += smm_service("Beta Holding Ltd.", "9876543210", "Kurumsal Egitim ve Kocluk Hizmeti - Mart 2025", 20000)
    e += smm_totals_without_stopaj(20000.00, 0.20)
    build(f"{OUT}/A02_smm_stopaj_yok.pdf", e)

def smm_a03():
    """A03: SMM sira bolugu — smm_sequence_gap riski.
    0001 ve 0002 yuklu, bu 0004 (0003 atlandi).
    Bu belgeyi A01 ve A02 yukledikten SONRA yukle."""
    e = smm_header("Ahmet Yilmaz Serbest Danismanlik", "12345678901", "SMM-2025-0004", "20.03.2025")
    e += smm_service("Gama Sigorta A.S.", "5556667778", "Risk Analiz ve Danismanlik Hizmeti", 8500)
    e += smm_totals_with_stopaj(8500.00, 0.20)
    build(f"{OUT}/A03_smm_sira_bolugu.pdf", e)

# ---------------------------------------------------------------------------
# GRUP B — Ceyreklik gelir artisi (quarterly_income_spike)
# Once B01-B03 yukle (kucuk tutarlar, baseline olusturur),
# sonra B04 yukle (buyuk tutar — spike tetikler).
# ---------------------------------------------------------------------------

def smm_b01():
    """B01: Kucuk tutarli SMM — baseline (Makbuz No: SMM-2025-0005)"""
    e = smm_header("Zeynep Kaya UX Tasarim", "98765432109", "SMM-2025-0005", "02.01.2025")
    e += smm_service("Delta Medya Ltd.", "1112223334", "Mobil Uygulama UI Tasarimi - Ocak", 5000)
    e += smm_totals_with_stopaj(5000.00, 0.20)
    build(f"{OUT}/B01_ceyrek_baseline_1.pdf", e)

def smm_b02():
    """B02: Kucuk tutarli SMM — baseline (Makbuz No: SMM-2025-0006)"""
    e = smm_header("Zeynep Kaya UX Tasarim", "98765432109", "SMM-2025-0006", "05.01.2025")
    e += smm_service("Epsilon E-Ticaret A.S.", "4445556667", "E-Ticaret Site Tasarimi - Ocak", 6000)
    e += smm_totals_with_stopaj(6000.00, 0.20)
    build(f"{OUT}/B02_ceyrek_baseline_2.pdf", e)

def smm_b03():
    """B03: Kucuk tutarli SMM — baseline (Makbuz No: SMM-2025-0007)"""
    e = smm_header("Zeynep Kaya UX Tasarim", "98765432109", "SMM-2025-0007", "10.01.2025")
    e += smm_service("Zeta Yatirim Holding", "7778889990", "Marka Kimlik Tasarimi - Ocak", 4500)
    e += smm_totals_with_stopaj(4500.00, 0.20)
    build(f"{OUT}/B03_ceyrek_baseline_3.pdf", e)

def smm_b04():
    """B04: Buyuk tutarli SMM — quarterly_income_spike tetikler.
    Onceki ceyrek toplami ~15.500 TL, bu tek belge 45.000 TL (3x).
    Bu belgeyi B01-B03 yukledikten SONRA yukle."""
    e = smm_header("Zeynep Kaya UX Tasarim", "98765432109", "SMM-2025-0008", "12.04.2025")
    e += smm_service("Eta Fintech A.S.", "1231231230", "Kurumsal Dijital Donusum Danismanligi Q2", 45000)
    e += smm_totals_with_stopaj(45000.00, 0.20)
    build(f"{OUT}/B04_ceyrek_spike.pdf", e)

# ---------------------------------------------------------------------------
# GRUP C — UI testleri icin ek belgeler
# ---------------------------------------------------------------------------

def smm_c01():
    """C01: Dusuk KDV oranli SMM — temiz, farkli musteri."""
    e = smm_header("Can Demir Tercume Hizmetleri", "11122233344", "SMM-2025-0011", "25.03.2025")
    e += smm_service("Theta Import Export Ltd.", "9990001112", "Teknik Tercume ve Lokalizasyon Hizmeti", 7200)
    e += smm_totals_with_stopaj(7200.00, 0.10)
    build(f"{OUT}/C01_smm_dusuk_kdv.pdf", e)

def smm_c02():
    """C02: Yuksek tutarli SMM — temiz ama tutar anomalisi olabilir."""
    e = smm_header("Can Demir Tercume Hizmetleri", "11122233344", "SMM-2025-0012", "28.03.2025")
    e += smm_service("Iota Danisman A.S.", "3332221110", "Uluslararasi Proje Koordinasyon Danismanligi", 95000)
    e += smm_totals_with_stopaj(95000.00, 0.20)
    build(f"{OUT}/C02_smm_yuksek_tutar.pdf", e)

# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print(f"PDFler uretiliyor → {OUT}/\n")
    print("=== GRUP A: Stopaj Testleri ===")
    smm_a01(); smm_a02(); smm_a03()
    print("\n=== GRUP B: Ceyreklik Spike Testleri ===")
    smm_b01(); smm_b02(); smm_b03(); smm_b04()
    print("\n=== GRUP C: Ek UI Testleri ===")
    smm_c01(); smm_c02()
    print(f"\nToplam 8 PDF olusturuldu.")
