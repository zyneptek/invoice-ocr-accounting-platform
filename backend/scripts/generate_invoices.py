"""
Gerçekçi Türkçe fatura PDF'leri oluşturur.
Kullanım: python scripts/generate_invoices.py
Çıktı: scripts/invoices/ klasörüne 15 PDF
"""

import os
import random
from datetime import date, timedelta

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

# Türkçe karakter desteği için Arial TTF kaydet
_FONT_DIR = "/System/Library/Fonts/Supplemental"
pdfmetrics.registerFont(TTFont("F",      f"{_FONT_DIR}/Arial.ttf"))
pdfmetrics.registerFont(TTFont("F-Bold", f"{_FONT_DIR}/Arial Bold.ttf"))
FONT       = "F"
FONT_BOLD  = "F-Bold"

OUT_DIR = os.path.join(os.path.dirname(__file__), "invoices")
os.makedirs(OUT_DIR, exist_ok=True)

COMPANIES = [
    ("Yıldız Teknoloji A.Ş.", "İstanbul"),
    ("Demir İnşaat Ltd. Şti.", "Ankara"),
    ("Güneş Lojistik Hiz. A.Ş.", "İzmir"),
    ("Akar Danışmanlık Ltd.", "Bursa"),
    ("Boğaziçi Yazılım A.Ş.", "İstanbul"),
    ("Karadeniz Tarım Ltd. Şti.", "Trabzon"),
    ("Marmara Tekstil San. A.Ş.", "İstanbul"),
    ("Ege Gıda Paz. Ltd. Şti.", "İzmir"),
]

BUYERS = [
    "Ali Yılmaz", "Zeynep Kara", "Mehmet Demir", "Fatma Çelik",
    "Ahmet Koç", "Ayşe Şahin", "Mustafa Kurt", "Emine Yıldız",
]

ITEMS = [
    "Danışmanlık Hizmeti",
    "Yazılım Geliştirme",
    "Lojistik Hizmet",
    "İnşaat Malzemesi",
    "Tekstil Ürünleri",
    "Gıda Maddesi",
    "Teknik Servis",
    "Reklam Hizmeti",
]

VAT_RATES = [10, 20]


def fmt_money(amount: float) -> str:
    return f"{amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def make_invoice(
    filename: str,
    company: tuple,
    buyer: str,
    doc_number: str,
    doc_date: date,
    net: float,
    vat_rate: int,
    item: str,
    corrupt_vat: bool = False,
) -> None:
    vat = round(net * vat_rate / 100, 2)
    if corrupt_vat:
        vat = round(vat * 1.15, 2)  # intentional mismatch
    total = round(net + vat, 2)

    c = canvas.Canvas(filename, pagesize=A4)
    W, H = A4

    # Header band
    c.setFillColor(colors.HexColor("#1e3a5f"))
    c.rect(0, H - 60 * mm, W, 60 * mm, fill=1, stroke=0)

    c.setFillColor(colors.white)
    c.setFont(FONT_BOLD, 20)
    c.drawString(15 * mm, H - 20 * mm, company[0])
    c.setFont(FONT, 9)
    c.drawString(15 * mm, H - 28 * mm, f"{company[1]}, Türkiye")

    c.setFont(FONT_BOLD, 28)
    c.drawRightString(W - 15 * mm, H - 22 * mm, "FATURA")
    c.setFont(FONT, 9)
    c.drawRightString(W - 15 * mm, H - 30 * mm, f"Fatura No: {doc_number}")
    c.drawRightString(W - 15 * mm, H - 37 * mm, f"Tarih: {doc_date.strftime('%d.%m.%Y')}")

    # Buyer block
    c.setFillColor(colors.HexColor("#f0f4f8"))
    c.rect(15 * mm, H - 90 * mm, W - 30 * mm, 25 * mm, fill=1, stroke=0)
    c.setFillColor(colors.black)
    c.setFont(FONT_BOLD, 9)
    c.drawString(18 * mm, H - 70 * mm, "Alıcı:")
    c.setFont(FONT, 9)
    c.drawString(18 * mm, H - 78 * mm, buyer)

    # Table header
    y = H - 105 * mm
    c.setFillColor(colors.HexColor("#1e3a5f"))
    c.rect(15 * mm, y - 7 * mm, W - 30 * mm, 8 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont(FONT_BOLD, 9)
    c.drawString(17 * mm, y - 4 * mm, "Açıklama")
    c.drawRightString(W - 55 * mm, y - 4 * mm, "Miktar")
    c.drawRightString(W - 30 * mm, y - 4 * mm, "Tutar (₺)")
    c.drawRightString(W - 15 * mm, y - 4 * mm, "KDV %")

    # Item row
    y -= 18 * mm
    c.setFillColor(colors.HexColor("#f8f9fa"))
    c.rect(15 * mm, y - 3 * mm, W - 30 * mm, 8 * mm, fill=1, stroke=0)
    c.setFillColor(colors.black)
    c.setFont(FONT, 9)
    c.drawString(17 * mm, y + 1 * mm, item)
    c.drawRightString(W - 55 * mm, y + 1 * mm, "1")
    c.drawRightString(W - 30 * mm, y + 1 * mm, fmt_money(net))
    c.drawRightString(W - 15 * mm, y + 1 * mm, f"%{vat_rate}")

    # Totals
    y -= 20 * mm
    def total_row(label, value, bold=False):
        nonlocal y
        c.setFont(FONT_BOLD if bold else FONT, 9)
        c.drawRightString(W - 40 * mm, y, label)
        c.drawRightString(W - 15 * mm, y, f"{value} ₺")
        y -= 7 * mm

    total_row(f"Matrah:", fmt_money(net))
    total_row(f"KDV Oranı: %{vat_rate}", "")
    total_row(f"KDV Tutarı:", fmt_money(vat))

    c.setFillColor(colors.HexColor("#1e3a5f"))
    c.rect(W - 80 * mm, y - 1 * mm, 65 * mm, 8 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont(FONT_BOLD, 10)
    c.drawRightString(W - 41 * mm, y + 3 * mm, "Genel Toplam:")
    c.drawRightString(W - 15 * mm, y + 3 * mm, f"{fmt_money(total)} ₺")

    # Footer
    c.setFillColor(colors.HexColor("#cccccc"))
    c.rect(0, 15 * mm, W, 0.3 * mm, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#888888"))
    c.setFont(FONT, 7)
    c.drawCentredString(W / 2, 10 * mm, "Bu belge elektronik olarak oluşturulmuştur.")

    c.save()


def run():
    today = date.today()
    invoices = []

    # 10 normal fatura
    for i in range(1, 11):
        company = random.choice(COMPANIES)
        net = round(random.uniform(1_000, 30_000), 2)
        vat_rate = random.choice(VAT_RATES)
        doc_date = today - timedelta(days=random.randint(0, 60))
        doc_number = f"FTR-2025-{1000 + i:04d}"
        invoices.append(dict(
            filename=os.path.join(OUT_DIR, f"fatura_{i:02d}_normal.pdf"),
            company=company,
            buyer=random.choice(BUYERS),
            doc_number=doc_number,
            doc_date=doc_date,
            net=net,
            vat_rate=vat_rate,
            item=random.choice(ITEMS),
        ))

    # 1 çift — mükerrer tespiti için aynı no+tarih
    dup_base = invoices[0]
    invoices.append(dict(
        filename=os.path.join(OUT_DIR, "fatura_11_mukerrer.pdf"),
        company=dup_base["company"],
        buyer=dup_base["buyer"],
        doc_number=dup_base["doc_number"],
        doc_date=dup_base["doc_date"],
        net=dup_base["net"],
        vat_rate=dup_base["vat_rate"],
        item=dup_base["item"],
    ))

    # 1 eski belge (>2 yıl)
    old_net = round(random.uniform(500, 5_000), 2)
    invoices.append(dict(
        filename=os.path.join(OUT_DIR, "fatura_12_eski.pdf"),
        company=random.choice(COMPANIES),
        buyer=random.choice(BUYERS),
        doc_number="FTR-2022-0042",
        doc_date=today - timedelta(days=800),
        net=old_net,
        vat_rate=20,
        item="Eski Danışmanlık Hizmeti",
    ))

    # 1 tutar anomalisi (çok yüksek)
    high_net = round(random.uniform(200_000, 400_000), 2)
    invoices.append(dict(
        filename=os.path.join(OUT_DIR, "fatura_13_yuksek_tutar.pdf"),
        company=random.choice(COMPANIES),
        buyer=random.choice(BUYERS),
        doc_number="FTR-2025-9999",
        doc_date=today - timedelta(days=3),
        net=high_net,
        vat_rate=20,
        item="Büyük Proje Teslimi",
    ))

    # 1 KDV tutarsızlığı
    kdv_net = round(random.uniform(5_000, 20_000), 2)
    invoices.append(dict(
        filename=os.path.join(OUT_DIR, "fatura_14_kdv_uyumsuz.pdf"),
        company=random.choice(COMPANIES),
        buyer=random.choice(BUYERS),
        doc_number="FTR-2025-7777",
        doc_date=today - timedelta(days=10),
        net=kdv_net,
        vat_rate=10,
        item="Danışmanlık Hizmeti",
        corrupt_vat=True,
    ))

    for inv in invoices:
        make_invoice(**inv)
        print(f"  ✓ {os.path.basename(inv['filename'])}")

    print(f"\n{len(invoices)} fatura oluşturuldu → {OUT_DIR}")


if __name__ == "__main__":
    run()
