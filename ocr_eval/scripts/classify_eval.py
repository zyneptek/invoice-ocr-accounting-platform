"""
Belge Sınıflandırma Değerlendirmesi
------------------------------------
classify_document() fonksiyonunu 40 belge üzerinde çalıştırır,
dosya adından türetilen ground-truth kategoriyle karşılaştırır ve
confusion matrix + doğruluk raporu üretir.

Kullanım:
    python scripts/classify_eval.py --model paddleocr
    python scripts/classify_eval.py --model gvision
"""
import json
import re
import sys
import types
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT.parent / "backend"
sys.path.insert(0, str(BACKEND))

_stub = types.ModuleType("app.core.config")
_stub.settings = type("S", (), {"GOOGLE_VISION_API_KEY": ""})()
sys.modules["app.core.config"] = _stub

from app.services.categorize import classify_document  # noqa: E402

GT_DIRS = [ROOT / "ground_truth" / "real", ROOT / "ground_truth" / "synthetic"]
RUNS_DIR = ROOT / "runs"
OUT_DIR = ROOT / "results" / "classification"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Dosya adı prefix → gerçek kategori eşlemesi
FILENAME_TO_GT = [
    (r"^smm",      "gelir_belgesi"),
    (r"^pdf",      "gider_faturasi"),
    (r"^fis",      "gider_faturasi"),
    (r"^kira",     "kira"),
    (r"^ekipman",  "ekipman"),
    (r"^sozlesme", "sozlesme"),
]

CATEGORY_LABELS = [
    "gelir_belgesi",
    "gider_faturasi",
    "kira",
    "ekipman",
    "sozlesme",
    "diger",
]

LABEL_DISPLAY = {
    "gelir_belgesi":  "Gelir\nBelgesi",
    "gider_faturasi": "Gider\nFaturası",
    "kira":           "Kira",
    "ekipman":        "Ekipman",
    "sozlesme":       "Sözleşme",
    "diger":          "Diğer",
}


def gt_category(doc_id: str) -> str | None:
    for pat, cat in FILENAME_TO_GT:
        if re.match(pat, doc_id):
            return cat
    return None


def run_eval(model: str):
    runs_dir = RUNS_DIR / model
    if not runs_dir.exists():
        print(f"Runs klasörü bulunamadı: {runs_dir}")
        sys.exit(1)

    gt_files: list[Path] = []
    for gd in GT_DIRS:
        if gd.exists():
            gt_files.extend(sorted(gd.glob("*.json")))

    records = []
    for gt_path in gt_files:
        doc_id = gt_path.stem
        gt_cat = gt_category(doc_id)
        if gt_cat is None:
            continue

        run_path = runs_dir / f"{doc_id}.json"
        if not run_path.exists():
            continue

        run = json.loads(run_path.read_text())
        if run.get("error"):
            continue

        parsed = run.get("parsed", {})
        raw_text = run.get("raw_text", "")

        pred_cat = classify_document(parsed, ocr_text=raw_text)
        records.append({"doc_id": doc_id, "gt": gt_cat, "pred": pred_cat})

    if not records:
        print("Hiç kayıt bulunamadı.")
        return

    # --- Accuracy ---
    correct = sum(1 for r in records if r["gt"] == r["pred"])
    total = len(records)
    accuracy = correct / total

    print(f"\nModel: {model}")
    print(f"Toplam belge: {total}  |  Doğru: {correct}  |  Doğruluk: {accuracy:.1%}\n")

    # --- Per-category breakdown ---
    from collections import defaultdict
    per_cat = defaultdict(lambda: {"total": 0, "correct": 0})
    for r in records:
        per_cat[r["gt"]]["total"] += 1
        if r["gt"] == r["pred"]:
            per_cat[r["gt"]]["correct"] += 1

    print(f"{'Kategori':<20} {'Toplam':>7} {'Doğru':>7} {'Doğruluk':>9}")
    print("-" * 46)
    for cat in CATEGORY_LABELS:
        if cat not in per_cat:
            continue
        d = per_cat[cat]
        acc = d["correct"] / d["total"] if d["total"] else 0
        print(f"{cat:<20} {d['total']:>7} {d['correct']:>7} {acc:>8.1%}")

    # --- Yanlış sınıflandırmalar ---
    errors = [r for r in records if r["gt"] != r["pred"]]
    if errors:
        print("\nYanlış sınıflandırmalar:")
        for r in errors:
            print(f"  {r['doc_id']:<16} GT={r['gt']:<16} PRED={r['pred']}")

    # --- Confusion matrix ---
    active_labels = [l for l in CATEGORY_LABELS
                     if any(r["gt"] == l or r["pred"] == l for r in records)]
    n = len(active_labels)
    idx = {l: i for i, l in enumerate(active_labels)}
    matrix = np.zeros((n, n), dtype=int)
    for r in records:
        if r["gt"] in idx and r["pred"] in idx:
            matrix[idx[r["gt"]], idx[r["pred"]]] += 1

    display_labels = [LABEL_DISPLAY.get(l, l) for l in active_labels]

    fig, ax = plt.subplots(figsize=(8, 6))
    im = ax.imshow(matrix, cmap="Blues")
    plt.colorbar(im, ax=ax)

    ax.set_xticks(range(n))
    ax.set_yticks(range(n))
    ax.set_xticklabels(display_labels, fontsize=10)
    ax.set_yticklabels(display_labels, fontsize=10)
    ax.set_xlabel("Predicted Category", fontsize=12)
    ax.set_ylabel("True Category", fontsize=12)
    ax.set_title(
        f"Document Classification Confusion Matrix\n"
        f"Model: {model.upper()}  |  Accuracy: {accuracy:.1%}  |  N={total}",
        fontsize=12,
    )

    for i in range(n):
        for j in range(n):
            val = matrix[i, j]
            if val == 0:
                continue
            color = "white" if val > matrix.max() * 0.6 else "black"
            ax.text(j, i, str(val), ha="center", va="center",
                    fontsize=13, fontweight="bold", color=color)

    plt.tight_layout()
    out_path = OUT_DIR / f"confusion_matrix_{model}.png"
    plt.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"\nConfusion matrix kaydedildi: {out_path}")

    # --- JSON özet ---
    summary = {
        "model": model,
        "total": total,
        "correct": correct,
        "accuracy": round(accuracy, 4),
        "per_category": {
            cat: {
                "total": per_cat[cat]["total"],
                "correct": per_cat[cat]["correct"],
                "accuracy": round(per_cat[cat]["correct"] / per_cat[cat]["total"], 4)
                if per_cat[cat]["total"] else 0,
            }
            for cat in CATEGORY_LABELS if cat in per_cat
        },
        "errors": errors,
    }
    json_path = OUT_DIR / f"classification_{model}.json"
    json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"JSON rapor kaydedildi: {json_path}")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="paddleocr",
                    choices=["tesseract", "easyocr", "paddleocr", "gvision", "qwen_vl"])
    args = ap.parse_args()
    run_eval(args.model)
