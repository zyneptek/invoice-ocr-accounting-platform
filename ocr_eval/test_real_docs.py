"""
Gerçek belgelerle OCR pipeline testi.

Kullanım:
    cd arti/ocr_eval
    python test_real_docs.py --dir docs/real/

Çıktılar:
    results/real/<dosyaadı>.json      — her belge için OCR JSON
    preprocessed/<dosyaadı>.png       — fiş fotoğrafları için preprocessing sonrası görüntü
"""
import sys
import json
import argparse
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))

# Backend .env dosyasını yükle
from dotenv import load_dotenv
load_dotenv(BACKEND / ".env")

MIME_MAP = {
    ".pdf":  "application/pdf",
    ".png":  "image/png",
    ".jpg":  "image/jpeg",
    ".jpeg": "image/jpeg",
    ".JPG":  "image/jpeg",
    ".xml":  "application/xml",
}

FIELDS = [
    "company_name", "doc_number", "doc_date",
    "net_amount", "vat_rate", "vat_amount",
    "stopaj_amount", "total_amount", "currency",
    "seller_name", "seller_tax_no", "buyer_name", "buyer_tax_no",
    "confidence", "ocr_engine",
]


def save_preprocessed(path: Path, out_dir: Path) -> None:
    """Görüntüyü preprocessing'den geçirip PNG olarak kaydet."""
    from app.services.preprocess import preprocess_receipt
    try:
        raw = path.read_bytes()
        processed = preprocess_receipt(raw)
        out_path = out_dir / (path.stem + "_preprocessed.png")
        out_path.write_bytes(processed)
        print(f"  [preprocessing] kaydedildi → {out_path.name}")
    except Exception as e:
        print(f"  [preprocessing HATA] {e}")


def test_file(path: Path, results_dir: Path, preprocessed_dir: Path) -> dict | None:
    from app.services.ocr import extract_from_document

    suffix = path.suffix
    content_type = MIME_MAP.get(suffix) or MIME_MAP.get(suffix.lower())
    if not content_type:
        print(f"\n[SKIP] Desteklenmeyen format: {path.name}")
        return None

    file_bytes = path.read_bytes()

    print("\n" + "=" * 60)
    print(f"Dosya : {path.name}  ({len(file_bytes) // 1024} KB)")
    print(f"Format: {content_type}")

    # Görüntü dosyaları için preprocessing'i önce kaydet
    if content_type in ("image/jpeg", "image/png"):
        save_preprocessed(path, preprocessed_dir)

    print("-" * 60)

    try:
        result = extract_from_document(file_bytes, content_type)
    except Exception as e:
        print(f"[OCR HATA] {e}")
        return None

    # Alan bazlı konsol çıktısı
    for field in FIELDS:
        val = result.get(field)
        if val is None:
            continue
        if field == "vat_rate":
            display = f"%{val * 100:.0f}"
        elif field in ("net_amount", "vat_amount", "stopaj_amount", "total_amount"):
            display = f"₺{val:,.2f}"
        elif field == "confidence":
            display = f"%{val * 100:.1f}"
        else:
            display = str(val)
        print(f"  {field:<20}: {display}")

    if result.get("stopaj_amount") and result.get("net_amount"):
        rate = result["stopaj_amount"] / result["net_amount"] * 100
        print(f"  {'stopaj_rate (türetilen)':<20}: %{rate:.0f}")

    # net_amount fişlerde total_amount'tan türetilir, yoksa uyarı verme
    critical = ["total_amount", "doc_date"]
    if not result.get("total_amount"):
        critical.append("net_amount")
    missing = [f for f in critical if not result.get(f)]
    if missing:
        print(f"\n  [UYARI] Eksik kritik alanlar: {', '.join(missing)}")

    raw = result.get("raw_text", "")
    if raw and len(raw) > 10:
        preview = raw[:400].replace("\n", "\n  ")
        print(f"\n  --- Ham metin (ilk 400 karakter) ---\n  {preview}")

    # JSON kaydet — raw_text hariç (dosya boyutunu şişirmesin)
    out = {k: v for k, v in result.items() if k != "raw_text"}
    out_path = results_dir / (path.stem + ".json")
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2))
    print(f"\n  [JSON] kaydedildi → {out_path.name}")

    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--dir", default="docs/real/")
    args = ap.parse_args()

    root = Path(__file__).parent
    results_dir = root / "results" / "real"
    preprocessed_dir = root / "preprocessed"
    results_dir.mkdir(parents=True, exist_ok=True)
    preprocessed_dir.mkdir(parents=True, exist_ok=True)

    if args.files:
        paths = [Path(f) for f in args.files]
    else:
        d = Path(args.dir) if Path(args.dir).is_absolute() else root / args.dir
        paths = sorted(
            p for p in d.iterdir()
            if (MIME_MAP.get(p.suffix) or MIME_MAP.get(p.suffix.lower()))
        )

    if not paths:
        print("Test edilecek dosya bulunamadı.")
        return

    ok, fail, skip = 0, 0, 0
    for p in paths:
        if not p.exists():
            print(f"[HATA] Bulunamadı: {p}")
            fail += 1
            continue
        r = test_file(p, results_dir, preprocessed_dir)
        if r is None:
            skip += 1
        else:
            ok += 1

    print("\n" + "=" * 60)
    print(f"Tamamlandı: {ok} başarılı, {fail} hata, {skip} atlandı")
    print(f"JSON sonuçları: {results_dir}")
    print(f"Preprocessing:  {preprocessed_dir}")


if __name__ == "__main__":
    main()
