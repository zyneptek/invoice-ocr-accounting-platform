"""
Hybrid Pipeline Accuracy Evaluation
-------------------------------------
Her belgeyi Artı'nın gerçek extract_from_document() pipeline'ından geçirir:
  - XML    → UBL-TR parse  (deterministik)
  - PDF    → pdfminer      (gömülü metin)
  - Image  → runs/gvision/ (production'daki Vision API'yi temsil eder)

Ground truth ile karşılaştırır ve şunları üretir:
  1. Route dağılımı (pie chart)
  2. Per-route field accuracy (bar chart)
  3. Production vs. Google Vision karşılaştırma tablosu (PNG)
  4. JSON rapor

Usage:
    python scripts/pipeline_eval.py
"""
from __future__ import annotations

import json
import re
import sys
import types
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT.parent / "backend"
sys.path.insert(0, str(BACKEND))

_stub = types.ModuleType("app.core.config")
_stub.settings = type("S", (), {"GOOGLE_VISION_API_KEY": ""})()
sys.modules["app.core.config"] = _stub

from app.services.ocr import extract_from_document  # noqa: E402

GT_DIRS = [ROOT / "ground_truth" / "real", ROOT / "ground_truth" / "synthetic"]
DOCS_REAL = ROOT / "docs" / "real"
DOCS_SYNTH = ROOT / "docs" / "synthetic"
GVISION_RUNS = ROOT / "runs" / "gvision"
OUT_DIR = ROOT / "results" / "pipeline"
OUT_DIR.mkdir(parents=True, exist_ok=True)

NUMERIC_FIELDS = {"net_amount", "vat_amount", "vat_rate", "total_amount", "stopaj_amount"}
NUMERIC_TOL = 0.02
SKIP_FIELDS = {"currency", "vat_breakdown", "raw_text", "confidence", "ocr_engine"}


def load_gt() -> dict:
    gt = {}
    for gd in GT_DIRS:
        if gd.exists():
            for f in gd.glob("*.json"):
                gt[f.stem] = json.loads(f.read_text())
    return gt


def field_match(field: str, pred, gold) -> str:
    """TP / FP / FN / TN / hallucination"""
    if gold is None:
        return "hallucination" if pred is not None else "TN"
    if pred is None:
        return "FN"
    if field in NUMERIC_FIELDS:
        # Çok oranlı KDV için liste karşılaştırması (vat_rate = [0.10, 0.20])
        if isinstance(gold, list) or isinstance(pred, list):
            if not (isinstance(gold, list) and isinstance(pred, list)):
                return "FP"
            try:
                gs = sorted(float(x) for x in gold)
                ps = sorted(float(x) for x in pred)
            except (ValueError, TypeError):
                return "FP"
            if len(gs) != len(ps):
                return "FP"
            return "TP" if all(abs(p - g) <= NUMERIC_TOL for p, g in zip(ps, gs)) else "FP"
        try:
            g, p = float(str(gold).replace(",", ".")), float(str(pred).replace(",", "."))
            return "TP" if abs(p - g) <= NUMERIC_TOL * max(abs(g), 1.0) else "FP"
        except (ValueError, TypeError):
            return "FP"
    p = re.sub(r"\s+", " ", str(pred)).strip().lower()
    g = re.sub(r"\s+", " ", str(gold)).strip().lower()
    return "TP" if (p == g or p in g or g in p) else "FP"


def score_doc(parsed: dict, gt: dict) -> dict:
    counts = {"tp": 0, "fp": 0, "fn": 0, "tn": 0, "hall": 0}
    for key, gold_val in gt.items():
        if key in SKIP_FIELDS:
            continue
        status = field_match(key, parsed.get(key), gold_val)
        counts[{"TP": "tp", "FP": "fp", "FN": "fn", "TN": "tn", "hallucination": "hall"}[status]] += 1
    total_fields = counts["tp"] + counts["fp"] + counts["fn"]
    f1_p = counts["tp"] / (counts["tp"] + counts["fp"]) if (counts["tp"] + counts["fp"]) > 0 else 0
    f1_r = counts["tp"] / (counts["tp"] + counts["fn"]) if (counts["tp"] + counts["fn"]) > 0 else 0
    f1 = 2 * f1_p * f1_r / (f1_p + f1_r) if (f1_p + f1_r) > 0 else 0
    hall_rate = counts["hall"] / (counts["hall"] + counts["tn"]) if (counts["hall"] + counts["tn"]) > 0 else 0
    all_correct = counts["fp"] == 0 and counts["fn"] == 0 and counts["hall"] == 0
    return {
        **counts,
        "precision": round(f1_p, 4),
        "recall": round(f1_r, 4),
        "f1": round(f1, 4),
        "hall_rate": round(hall_rate, 4),
        "doc_correct": all_correct,
    }


def collect_docs() -> list[tuple[Path, str]]:
    """(path, doc_id) listesi döner."""
    docs = []
    for p in sorted(DOCS_REAL.rglob("*")):
        if p.is_file() and p.suffix.lower() in {".pdf", ".jpg", ".jpeg", ".png", ".xml"}:
            docs.append((p, p.stem))
    for p in sorted(DOCS_SYNTH.rglob("*")):
        if p.is_file() and p.suffix.lower() in {".pdf"}:
            docs.append((p, p.stem))
    return docs


def run_pipeline(gt: dict) -> list[dict]:
    docs = collect_docs()
    records = []
    print(f"Pipeline eval: {len(docs)} belge")

    for path, doc_id in docs:
        if doc_id not in gt:
            continue

        suffix = path.suffix.lower()
        content_type = {
            ".pdf":  "application/pdf",
            ".xml":  "application/xml",
            ".jpg":  "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png":  "image/png",
        }.get(suffix, "application/octet-stream")

        # Görseller için Vision API çalıştıramıyoruz (API key yok);
        # production davranışını temsil etmek için mevcut gvision run'ını kullan.
        is_image = suffix in {".jpg", ".jpeg", ".png"}
        if is_image:
            gv_path = GVISION_RUNS / f"{doc_id}.json"
            if not gv_path.exists():
                print(f"  [SKIP] {doc_id} — gvision run yok")
                continue
            run = json.loads(gv_path.read_text())
            parsed = run.get("parsed", {})
            route = "vision_api"
        else:
            file_bytes = path.read_bytes()
            result = extract_from_document(file_bytes, content_type)
            parsed = {k: v for k, v in result.items() if k not in SKIP_FIELDS}
            route = result.get("ocr_engine", "unknown")

        scores = score_doc(parsed, gt[doc_id])
        records.append({
            "doc_id": doc_id,
            "route": route,
            "content_type": content_type,
            **scores,
        })
        mark = "✓" if scores["doc_correct"] else "✗"
        print(f"  {mark} {doc_id:<16} route={route:<12} F1={scores['f1']:.2f}")

    return records


def aggregate(records: list[dict], route_filter: str | None = None) -> dict:
    subset = [r for r in records if route_filter is None or r["route"] == route_filter]
    if not subset:
        return {}
    tp = sum(r["tp"] for r in subset)
    fp = sum(r["fp"] for r in subset)
    fn = sum(r["fn"] for r in subset)
    hall = sum(r["hall"] for r in subset)
    tn = sum(r["tn"] for r in subset)
    p = tp / (tp + fp) if (tp + fp) > 0 else 0
    r = tp / (tp + fn) if (tp + fn) > 0 else 0
    f1 = 2 * p * r / (p + r) if (p + r) > 0 else 0
    hall_rate = hall / (hall + tn) if (hall + tn) > 0 else 0
    doc_acc = sum(1 for r in subset if r["doc_correct"]) / len(subset)
    return {
        "n": len(subset),
        "precision": round(p * 100, 1),
        "recall": round(r * 100, 1),
        "f1": round(f1 * 100, 1),
        "hall_rate": round(hall_rate * 100, 1),
        "doc_acc": round(doc_acc * 100, 1),
    }


def load_gvision_aggregate(gt: dict) -> dict:
    """Mevcut gvision run'larından genel skoru hesapla (tüm belgeler)."""
    records = []
    for rf in sorted(GVISION_RUNS.glob("*.json")):
        doc_id = rf.stem
        if doc_id not in gt:
            continue
        run = json.loads(rf.read_text())
        if run.get("error"):
            continue
        parsed = run.get("parsed", {})
        scores = score_doc(parsed, gt[doc_id])
        records.append(scores)
    if not records:
        return {}
    tp = sum(r["tp"] for r in records)
    fp = sum(r["fp"] for r in records)
    fn = sum(r["fn"] for r in records)
    hall = sum(r["hall"] for r in records)
    tn = sum(r["tn"] for r in records)
    p = tp / (tp + fp) if (tp + fp) > 0 else 0
    r_ = tp / (tp + fn) if (tp + fn) > 0 else 0
    f1 = 2 * p * r_ / (p + r_) if (p + r_) > 0 else 0
    hall_rate = hall / (hall + tn) if (hall + tn) > 0 else 0
    doc_acc = sum(1 for r in records if r["doc_correct"]) / len(records)
    return {
        "n": len(records),
        "precision": round(p * 100, 1),
        "recall": round(r_ * 100, 1),
        "f1": round(f1 * 100, 1),
        "hall_rate": round(hall_rate * 100, 1),
        "doc_acc": round(doc_acc * 100, 1),
    }


# ---------------------------------------------------------------------------
# Görseller
# ---------------------------------------------------------------------------

ROUTE_LABELS = {
    "ubl_tr":    "UBL-TR (XML)",
    "pdfminer":  "pdfminer (PDF)",
    "vision_api": "Vision API (Image)",
    "unknown":   "Other",
}
ROUTE_COLORS = {
    "ubl_tr":    "#2196F3",
    "pdfminer":  "#4CAF50",
    "vision_api": "#FF9800",
}


def plot_route_distribution(records: list[dict]):
    from collections import Counter
    counts = Counter(r["route"] for r in records)
    labels = [ROUTE_LABELS.get(k, k) for k in counts]
    sizes = list(counts.values())
    colors = [ROUTE_COLORS.get(k, "#9E9E9E") for k in counts]

    fig, ax = plt.subplots(figsize=(6, 5))
    wedges, texts, autotexts = ax.pie(
        sizes, labels=labels, colors=colors,
        autopct="%1.0f%%", startangle=90,
        textprops={"fontsize": 11},
    )
    for at in autotexts:
        at.set_fontsize(12)
        at.set_fontweight("bold")
    ax.set_title("Extraction Route Distribution (n = 40)", fontsize=12, pad=14)
    plt.tight_layout()
    out = OUT_DIR / "route_distribution.png"
    plt.savefig(out, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"Saved: {out}")


def plot_per_route_accuracy(records: list[dict]):
    routes = ["ubl_tr", "pdfminer", "vision_api"]
    route_names = [ROUTE_LABELS[r] for r in routes]
    colors = [ROUTE_COLORS[r] for r in routes]

    metrics = ["f1", "precision", "recall", "doc_acc"]
    metric_labels = ["F1", "Precision", "Recall", "Doc Acc"]

    x = np.arange(len(routes))
    width = 0.2

    fig, ax = plt.subplots(figsize=(9, 5))
    for i, (m, ml) in enumerate(zip(metrics, metric_labels)):
        vals = [aggregate(records, r).get(m, 0) for r in routes]
        bars = ax.bar(x + i * width, vals, width, label=ml, alpha=0.85)
        for bar, v in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.8,
                    f"{v:.0f}%", ha="center", va="bottom", fontsize=8)

    ax.set_xticks(x + width * 1.5)
    ax.set_xticklabels(route_names, fontsize=10)
    ax.set_ylabel("Score (%)", fontsize=11)
    ax.set_ylim(0, 115)
    ax.set_title("Field Extraction Accuracy by Pipeline Route", fontsize=12)
    ax.legend(fontsize=9)
    ax.yaxis.grid(True, linestyle="--", alpha=0.5)
    ax.set_axisbelow(True)

    plt.tight_layout()
    out = OUT_DIR / "per_route_accuracy.png"
    plt.savefig(out, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"Saved: {out}")


def plot_comparison_table(pipeline: dict, gvision: dict):
    metrics = ["F1", "Precision", "Recall", "Doc Acc (%)", "Hall. (%)"]
    p_vals = [pipeline["f1"], pipeline["precision"], pipeline["recall"],
              pipeline["doc_acc"], pipeline["hall_rate"]]
    g_vals = [gvision["f1"], gvision["precision"], gvision["recall"],
              gvision["doc_acc"], gvision["hall_rate"]]

    fig, ax = plt.subplots(figsize=(8, 3.2))
    ax.axis("off")

    col_labels = ["Metric", "Artı Hybrid Pipeline", "Google Vision (OCR-only)"]
    table_data = [[m, f"{pv:.1f}%", f"{gv:.1f}%"]
                  for m, pv, gv in zip(metrics, p_vals, g_vals)]

    table = ax.table(
        cellText=table_data,
        colLabels=col_labels,
        cellLoc="center",
        loc="center",
    )
    table.auto_set_font_size(False)
    table.set_fontsize(11)
    table.scale(1, 2.0)

    # Header rengi
    for j in range(3):
        table[0, j].set_facecolor("#37474F")
        table[0, j].set_text_props(color="white", fontweight="bold")

    # Artı kolonunu yeşil, gvision kolonunu mavi
    for i in range(1, len(metrics) + 1):
        table[i, 0].set_facecolor("#F5F5F5")
        table[i, 1].set_facecolor("#E8F5E9")
        table[i, 2].set_facecolor("#E3F2FD")
        # Artı kazanıyorsa bold
        pv = p_vals[i - 1]
        gv = g_vals[i - 1]
        metric = metrics[i - 1]
        # Hall% için düşük olan iyi
        if "Hall" in metric:
            if pv < gv:
                table[i, 1].set_text_props(fontweight="bold")
        else:
            if pv > gv:
                table[i, 1].set_text_props(fontweight="bold")

    ax.set_title("Artı Hybrid Pipeline vs. Google Vision (OCR-only)",
                 fontsize=12, pad=16, fontweight="bold")
    plt.tight_layout()
    out = OUT_DIR / "pipeline_vs_gvision.png"
    plt.savefig(out, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"Saved: {out}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    gt = load_gt()
    records = run_pipeline(gt)

    if not records:
        print("Kayıt bulunamadı.")
        sys.exit(1)

    print(f"\n{'='*60}")
    print(f"PIPELINE ÖZET — {len(records)} belge")
    print(f"{'='*60}")
    routes_present = sorted(set(r["route"] for r in records))
    for route in routes_present:
        agg = aggregate(records, route)
        print(f"  {ROUTE_LABELS.get(route, route):<24} n={agg['n']:>2}  "
              f"F1={agg['f1']:>5.1f}%  DocAcc={agg['doc_acc']:>5.1f}%  "
              f"Hall={agg['hall_rate']:>4.1f}%")

    print(f"\n  {'PRODUCTION TOPLAM':<24} n={len(records):>2}  ", end="")
    total = aggregate(records)
    print(f"F1={total['f1']:>5.1f}%  DocAcc={total['doc_acc']:>5.1f}%  "
          f"Hall={total['hall_rate']:>4.1f}%")

    gvision_agg = load_gvision_aggregate(gt)
    print(f"\n  {'GOOGLE VISION (OCR-only)':<24} n={gvision_agg['n']:>2}  "
          f"F1={gvision_agg['f1']:>5.1f}%  DocAcc={gvision_agg['doc_acc']:>5.1f}%  "
          f"Hall={gvision_agg['hall_rate']:>4.1f}%")

    plot_route_distribution(records)
    plot_per_route_accuracy(records)
    plot_comparison_table(total, gvision_agg)

    summary = {
        "pipeline": total,
        "gvision_ocr_only": gvision_agg,
        "per_route": {r: aggregate(records, r) for r in routes_present},
        "records": records,
    }
    json_out = OUT_DIR / "pipeline_eval.json"
    json_out.write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nJSON rapor: {json_out}")
