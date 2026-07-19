"""OCR Benchmark Scorer — Çok-modelli, belge tipi kırılımlı metrikler.

Hesaplanan metrikler:
  - Precision, Recall, F1, F2 (hem mikro hem makro)
  - Hallucination Rate (ayrı metrik)
  - Document-level Accuracy (tam doğru belge oranı)

Kırılımlar:
  - Genel (tüm belgeler, tüm alanlar)
  - Belge tipi (e-Fatura / SMM / Fiş / Kira / Ekipman / Sözleşme)
  - Alan bazlı (company_name, vat_amount, ...)
  - Model bazlı (runs/<model>/ altında her engine)

Kullanım:
  python score.py                     # Tüm modeller
  python score.py --model paddleocr   # Tek model
  python score.py --detail            # Belge bazlı detayları da göster
  python score.py --json out.json     # JSON rapor üret
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).parent
GT_DIRS = [
    ROOT / "ground_truth" / "real",
    ROOT / "ground_truth" / "synthetic",
]
RUNS_DIR = ROOT / "runs"
INTEGRATED_RESULTS = ROOT / "results" / "real"  # test_real_docs.py çıktısı

# ---------------------------------------------------------------------------
# Alan sınıflandırması ve tolerans
# ---------------------------------------------------------------------------
NUMERIC_FIELDS = {"net_amount", "vat_amount", "vat_rate", "total_amount", "stopaj_amount"}
DATE_FIELDS = {"doc_date"}
TEXT_FIELDS = {"company_name", "doc_number", "currency",
               "seller_name", "seller_tax_no", "buyer_name", "buyer_tax_no"}
SKIP_FIELDS = {"currency", "vat_breakdown"}  # currency hep TRY; breakdown ayrı analiz

NUM_TOL_REL = 0.02
NUM_TOL_ABS = 0.02

# Belge tipi tespiti (dosya adı prefix'inden)
DOC_TYPE_PATTERNS = [
    (r"^pdf\d+",   "e-Fatura"),
    (r"^xml\d+",   "e-Fatura"),
    (r"^fis\d+",   "Fiş"),
    (r"^smm\d+",   "SMM"),
    (r"^kira",     "Kira"),
    (r"^ekipman",  "Ekipman"),
    (r"^sozlesme", "Sözleşme"),
    # Eski sentetik (eski benchmark, ayrı kategori)
    (r"^fat_",     "Fatura (eski sentetik)"),
    (r"^fis_",     "Fiş (eski sentetik)"),
    (r"^smm_",     "SMM (eski sentetik)"),
    (r"^pus_",     "Gider Pusulası (eski sentetik)"),
]


def doc_type_of(doc_id: str) -> str:
    for pat, name in DOC_TYPE_PATTERNS:
        if re.match(pat, doc_id):
            return name
    return "Diğer"


# ---------------------------------------------------------------------------
# Eşleştirme
# ---------------------------------------------------------------------------
def _norm(s) -> str:
    return " ".join(str(s).lower().strip().split())


def text_match(pred, truth) -> bool:
    p, t = _norm(pred), _norm(truth)
    return p == t or (p in t) or (t in p)


def num_match(pred, truth) -> bool:
    p, t = float(pred), float(truth)
    if t == 0:
        return abs(p) <= NUM_TOL_ABS
    return abs(p - t) / abs(t) <= NUM_TOL_REL or abs(p - t) <= NUM_TOL_ABS


def field_match(field: str, pred, truth) -> bool:
    if field in NUMERIC_FIELDS:
        # vat_rate liste olabilir (çok oranlı belgeler)
        if isinstance(truth, list):
            if not isinstance(pred, list):
                return False
            try:
                p_sorted = sorted(float(x) for x in pred)
                t_sorted = sorted(float(x) for x in truth)
            except (ValueError, TypeError):
                return False
            if len(p_sorted) != len(t_sorted):
                return False
            return all(num_match(a, b) for a, b in zip(p_sorted, t_sorted))
        if isinstance(pred, list):
            return False  # GT tek, pred liste → uyumsuz
        try:
            return num_match(float(pred), float(truth))
        except (ValueError, TypeError):
            return False
    if field in DATE_FIELDS:
        return str(pred) == str(truth)
    return text_match(pred, truth)


def score_field(field: str, pred, truth) -> str:
    """TP / FP / FN / TN / hallucination döner."""
    if truth is None:
        return "hallucination" if pred is not None else "TN"
    if pred is None:
        return "FN"
    return "TP" if field_match(field, pred, truth) else "FP"


# ---------------------------------------------------------------------------
# Metrik hesaplama
# ---------------------------------------------------------------------------
def metrics_from_counts(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    r = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * p * r / (p + r) if (p + r) > 0 else 0.0
    f2 = 5 * p * r / (4 * p + r) if (4 * p + r) > 0 else 0.0
    return {"precision": p, "recall": r, "f1": f1, "f2": f2,
            "tp": tp, "fp": fp, "fn": fn}


def hall_rate(hall: int, tn: int) -> float:
    """Hall / (Hall + TN) — null alanlarda OCR yanlış değer üretme oranı."""
    total = hall + tn
    return hall / total if total > 0 else 0.0


# ---------------------------------------------------------------------------
# Model skorlama
# ---------------------------------------------------------------------------
def _empty_counts():
    return {"tp": 0, "fp": 0, "fn": 0, "hall": 0, "tn": 0}


def _add_status(counts: dict, status: str):
    key = {"TP": "tp", "FP": "fp", "FN": "fn", "TN": "tn", "hallucination": "hall"}[status]
    counts[key] += 1


def score_model(results_dir: Path, gt_files: list[Path]) -> dict:
    per_doc: dict[str, dict] = {}
    per_type = defaultdict(_empty_counts)
    per_field = defaultdict(_empty_counts)
    overall = _empty_counts()
    doc_correct = 0
    doc_total = 0
    per_type_docs = defaultdict(lambda: {"total": 0, "correct": 0})

    for gt_path in gt_files:
        doc_id = gt_path.stem
        result_path = results_dir / f"{doc_id}.json"
        if not result_path.exists():
            continue
        doc_total += 1
        gt = json.loads(gt_path.read_text())
        raw = json.loads(result_path.read_text())
        # runs/<model>/<doc>.json formatı "parsed" alt-anahtarı içerir;
        # results/real/<doc>.json düz dict
        ocr = raw.get("parsed", raw)
        dtype = doc_type_of(doc_id)

        per_doc[doc_id] = {"_type": dtype, "fields": {}}
        all_correct = True
        for field, gt_val in gt.items():
            if field in SKIP_FIELDS:
                continue
            status = score_field(field, ocr.get(field), gt_val)
            per_doc[doc_id]["fields"][field] = status
            _add_status(per_type[dtype], status)
            _add_status(per_field[field], status)
            _add_status(overall, status)
            if status in ("FP", "FN", "hallucination"):
                all_correct = False
        per_type_docs[dtype]["total"] += 1
        if all_correct:
            doc_correct += 1
            per_type_docs[dtype]["correct"] += 1

    if doc_total == 0:
        return {"doc_count": 0}

    overall_m = metrics_from_counts(overall["tp"], overall["fp"], overall["fn"])
    overall_m["hallucination_rate"] = hall_rate(overall["hall"], overall["tn"])
    overall_m["doc_accuracy"] = doc_correct / doc_total

    by_type = {}
    for dtype, c in per_type.items():
        m = metrics_from_counts(c["tp"], c["fp"], c["fn"])
        m["hallucination_rate"] = hall_rate(c["hall"], c["tn"])
        dt_total = per_type_docs[dtype]["total"]
        m["doc_accuracy"] = per_type_docs[dtype]["correct"] / dt_total if dt_total else 0
        m["doc_count"] = dt_total
        by_type[dtype] = m

    by_field = {}
    for fld, c in per_field.items():
        m = metrics_from_counts(c["tp"], c["fp"], c["fn"])
        m["hallucination_rate"] = hall_rate(c["hall"], c["tn"])
        by_field[fld] = m

    # Makro F1: belge tipleri üzerinden F1 ortalaması
    macro_f1 = sum(m["f1"] for m in by_type.values()) / len(by_type) if by_type else 0
    macro_f2 = sum(m["f2"] for m in by_type.values()) / len(by_type) if by_type else 0

    return {
        "overall_micro": overall_m,
        "macro_f1": macro_f1,
        "macro_f2": macro_f2,
        "by_type": by_type,
        "by_field": by_field,
        "per_doc": per_doc,
        "doc_count": doc_total,
        "doc_correct": doc_correct,
    }


# ---------------------------------------------------------------------------
# Yazdırma
# ---------------------------------------------------------------------------
def _pct(x: float) -> str:
    return f"{x*100:5.1f}%"


def print_model_summary(model_name: str, r: dict, detail: bool = False):
    om = r["overall_micro"]
    print(f"\n{'='*78}")
    print(f"  MODEL: {model_name}")
    print(f"  Belge: {r['doc_count']}   Tam doğru belge: {r['doc_correct']}")
    print('='*78)

    print(f"\n  GENEL (mikro):")
    print(f"    Precision : {_pct(om['precision'])}    F1     : {_pct(om['f1'])}")
    print(f"    Recall    : {_pct(om['recall'])}    F2     : {_pct(om['f2'])}")
    print(f"    Doc Acc.  : {_pct(om['doc_accuracy'])}    Hall%  : {_pct(om['hallucination_rate'])}")
    print(f"    Makro F1  : {_pct(r['macro_f1'])}    Makro F2: {_pct(r['macro_f2'])}")
    print(f"    TP/FP/FN  : {om['tp']}/{om['fp']}/{om['fn']}")

    print(f"\n  BELGE TİPİ KIRILIMI:")
    print(f"  {'Tip':<24} {'N':>3}  {'P':>6} {'R':>6} {'F1':>6} {'F2':>6} {'Hall%':>6} {'DocAcc':>7}")
    print(f"  {'-'*24} {'-'*3}  {'-'*6} {'-'*6} {'-'*6} {'-'*6} {'-'*6} {'-'*7}")
    for dtype in sorted(r["by_type"]):
        m = r["by_type"][dtype]
        print(f"  {dtype:<24} {m['doc_count']:>3}  {_pct(m['precision'])} {_pct(m['recall'])} "
              f"{_pct(m['f1'])} {_pct(m['f2'])} {_pct(m['hallucination_rate'])} {_pct(m['doc_accuracy'])}")

    print(f"\n  ALAN KIRILIMI:")
    print(f"  {'Alan':<22} {'P':>6} {'R':>6} {'F1':>6} {'F2':>6} {'Hall%':>6}   TP/FP/FN")
    print(f"  {'-'*22} {'-'*6} {'-'*6} {'-'*6} {'-'*6} {'-'*6}   --------")
    for fld in sorted(r["by_field"]):
        m = r["by_field"][fld]
        if m["tp"] + m["fp"] + m["fn"] == 0:
            continue
        print(f"  {fld:<22} {_pct(m['precision'])} {_pct(m['recall'])} "
              f"{_pct(m['f1'])} {_pct(m['f2'])} {_pct(m['hallucination_rate'])}   "
              f"{m['tp']}/{m['fp']}/{m['fn']}")

    if detail:
        print(f"\n  BELGE BAZLI DETAYLAR:")
        for doc_id in sorted(r["per_doc"]):
            entry = r["per_doc"][doc_id]
            tps = sum(1 for v in entry["fields"].values() if v == "TP")
            total = sum(1 for v in entry["fields"].values() if v != "TN")
            mark = "✓" if all(v in ("TP", "TN") for v in entry["fields"].values()) else "✗"
            print(f"    {mark} {doc_id:<14} [{entry['_type']:<20}] {tps}/{total}")
            for fld, st in entry["fields"].items():
                if st in ("TP", "TN"):
                    continue
                print(f"        {st:<14} {fld}")


def print_cross_model(all_results: dict):
    if len(all_results) <= 1:
        return
    print(f"\n{'='*78}")
    print(f"  MODELLER ARASI KARŞILAŞTIRMA (F1'e göre sıralı)")
    print('='*78)
    print(f"  {'Model':<14} {'F1':>7} {'F2':>7} {'MacroF1':>8} {'MacroF2':>8} {'DocAcc':>7} {'Hall%':>7}")
    print(f"  {'-'*14} {'-'*7} {'-'*7} {'-'*8} {'-'*8} {'-'*7} {'-'*7}")
    for name, r in sorted(all_results.items(), key=lambda x: -x[1]['overall_micro']['f1']):
        om = r['overall_micro']
        print(f"  {name:<14} {_pct(om['f1']):>7} {_pct(om['f2']):>7} "
              f"{_pct(r['macro_f1']):>8} {_pct(r['macro_f2']):>8} "
              f"{_pct(om['doc_accuracy']):>7} {_pct(om['hallucination_rate']):>7}")


def find_models() -> dict[str, Path]:
    models: dict[str, Path] = {}
    if RUNS_DIR.exists():
        for d in RUNS_DIR.iterdir():
            if d.is_dir() and any(d.glob("*.json")):
                models[d.name] = d
    if INTEGRATED_RESULTS.exists() and any(INTEGRATED_RESULTS.glob("*.json")):
        models["integrated"] = INTEGRATED_RESULTS
    return models


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", help="Belirli bir modeli skorla")
    parser.add_argument("--detail", action="store_true", help="Belge bazlı detayları göster")
    parser.add_argument("--json", help="JSON rapor dosyası")
    args = parser.parse_args()

    gt_files: list[Path] = []
    for gd in GT_DIRS:
        if gd.exists():
            gt_files.extend(sorted(gd.glob("*.json")))
    if not gt_files:
        print("Ground truth bulunamadı!", file=sys.stderr)
        sys.exit(1)

    models = find_models()
    if not models:
        print("Hiç model çıktısı bulunamadı (runs/ veya results/real/ boş).", file=sys.stderr)
        sys.exit(1)
    if args.model:
        if args.model not in models:
            print(f"Model bulunamadı: {args.model}. Mevcut: {list(models)}", file=sys.stderr)
            sys.exit(1)
        models = {args.model: models[args.model]}

    all_results: dict[str, dict] = {}
    for name, path in models.items():
        r = score_model(path, gt_files)
        if r.get("doc_count", 0) > 0:
            all_results[name] = r
            print_model_summary(name, r, detail=args.detail)

    print_cross_model(all_results)

    if args.json:
        out = {name: {k: v for k, v in r.items() if k != "per_doc"}
               for name, r in all_results.items()}
        Path(args.json).write_text(json.dumps(out, indent=2, ensure_ascii=False, default=str))
        print(f"\n  JSON rapor: {args.json}")


if __name__ == "__main__":
    main()
