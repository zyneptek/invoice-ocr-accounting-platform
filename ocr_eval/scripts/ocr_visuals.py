"""
OCR Benchmark Görselleri
------------------------
1. Heatmap  — model × alan doğruluğu
2. Latency box plot — model bazlı gecikme dağılımı
3. Radar chart — model bazlı çok-metrik karşılaştırma

Usage:
    python scripts/ocr_visuals.py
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
GT_DIRS = [ROOT / "ground_truth" / "real", ROOT / "ground_truth" / "synthetic"]
RUNS_DIR = ROOT / "runs"
OUT_DIR = ROOT / "results" / "visuals"
OUT_DIR.mkdir(parents=True, exist_ok=True)

MODELS = ["paddleocr", "gvision", "easyocr", "tesseract", "qwen_vl"]
MODEL_LABELS = {
    "paddleocr": "PaddleOCR",
    "gvision":   "Google Vision",
    "easyocr":   "EasyOCR",
    "tesseract": "Tesseract",
    "qwen_vl":   "Qwen2.5-VL",
}

FIELDS = [
    "company_name", "doc_number", "doc_date",
    "net_amount", "vat_rate", "vat_amount",
    "stopaj_amount", "total_amount",
]
FIELD_LABELS = {
    "company_name":  "Company Name",
    "doc_number":    "Document No",
    "doc_date":      "Date",
    "net_amount":    "Net Amount",
    "vat_rate":      "VAT Rate",
    "vat_amount":    "VAT Amount",
    "stopaj_amount": "Withholding",
    "total_amount":  "Total Amount",
}
NUMERIC_FIELDS = {"net_amount", "vat_rate", "vat_amount", "stopaj_amount", "total_amount"}
NUMERIC_TOL = 0.02


def field_match(pred, gold, field: str) -> bool:
    if gold is None:
        return pred is None
    if pred is None:
        return False
    if field in NUMERIC_FIELDS:
        try:
            g = float(str(gold).replace(",", ".").replace(" ", ""))
            p = float(str(pred).replace(",", ".").replace(" ", ""))
            return abs(p - g) <= NUMERIC_TOL * max(abs(g), 1.0)
        except (TypeError, ValueError):
            return False
    p = re.sub(r"\s+", " ", str(pred)).strip().lower()
    g = re.sub(r"\s+", " ", str(gold)).strip().lower()
    return p == g


def load_gt() -> dict:
    gt = {}
    for gd in GT_DIRS:
        for f in gd.glob("*.json"):
            gt[f.stem] = json.loads(f.read_text())
    return gt


def compute_field_accuracy(gt: dict) -> dict[str, dict[str, float]]:
    """Returns {model: {field: accuracy_0_to_1}}."""
    result = {}
    for m in MODELS:
        per_field = {f: {"c": 0, "t": 0} for f in FIELDS}
        run_dir = RUNS_DIR / m
        if not run_dir.exists():
            result[m] = {f: 0.0 for f in FIELDS}
            continue
        for rf in sorted(run_dir.glob("*.json")):
            run = json.loads(rf.read_text())
            if run.get("error"):
                continue
            doc_gt = gt.get(rf.stem)
            if not doc_gt:
                continue
            parsed = run.get("parsed", {})
            for f in FIELDS:
                per_field[f]["t"] += 1
                if field_match(parsed.get(f), doc_gt.get(f), f):
                    per_field[f]["c"] += 1
        result[m] = {
            f: round(v["c"] / v["t"], 3) if v["t"] else 0.0
            for f, v in per_field.items()
        }
    return result


def compute_latencies() -> dict[str, list[float]]:
    result = {}
    for m in MODELS:
        lats = []
        run_dir = RUNS_DIR / m
        if not run_dir.exists():
            result[m] = []
            continue
        for rf in sorted(run_dir.glob("*.json")):
            run = json.loads(rf.read_text())
            if run.get("latency_ms") is not None and not run.get("error"):
                lats.append(run["latency_ms"] / 1000)  # ms → s
        result[m] = lats
    return result


def compute_overall_accuracy(field_acc: dict[str, dict[str, float]]) -> dict[str, float]:
    return {
        m: round(sum(field_acc[m].values()) / len(FIELDS), 3)
        for m in MODELS
    }


# ---------------------------------------------------------------------------
# 1. HEATMAP
# ---------------------------------------------------------------------------

def plot_heatmap(field_acc: dict[str, dict[str, float]]):
    m_labels = [MODEL_LABELS[m] for m in MODELS]
    f_labels = [FIELD_LABELS[f] for f in FIELDS]

    data = np.array([[field_acc[m][f] * 100 for f in FIELDS] for m in MODELS])

    fig, ax = plt.subplots(figsize=(11, 4.5))
    im = ax.imshow(data, cmap="YlGn", vmin=0, vmax=100, aspect="auto")
    plt.colorbar(im, ax=ax, label="Accuracy (%)")

    ax.set_xticks(range(len(FIELDS)))
    ax.set_yticks(range(len(MODELS)))
    ax.set_xticklabels(f_labels, fontsize=10, rotation=30, ha="right")
    ax.set_yticklabels(m_labels, fontsize=10)

    for i in range(len(MODELS)):
        for j in range(len(FIELDS)):
            val = data[i, j]
            color = "white" if val < 40 else "black"
            ax.text(j, i, f"{val:.0f}%", ha="center", va="center",
                    fontsize=9, fontweight="bold", color=color)

    ax.set_title("Field-Level Extraction Accuracy by OCR Model", fontsize=12, pad=12)
    plt.tight_layout()
    out = OUT_DIR / "heatmap_field_accuracy.png"
    plt.savefig(out, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"Saved: {out}")


# ---------------------------------------------------------------------------
# 2. LATENCY BOX PLOT
# ---------------------------------------------------------------------------

def plot_latency_boxplot(latencies: dict[str, list[float]]):
    labels = [MODEL_LABELS[m] for m in MODELS]
    data = [latencies[m] for m in MODELS]

    fig, ax = plt.subplots(figsize=(8, 5))
    bp = ax.boxplot(data, labels=labels, patch_artist=True, notch=False,
                    medianprops=dict(color="black", linewidth=2))

    colors = ["#4C72B0", "#DD8452", "#55A868", "#C44E52", "#8172B2"]
    for patch, color in zip(bp["boxes"], colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.7)

    ax.set_ylabel("Latency (seconds)", fontsize=11)
    ax.set_title("OCR Latency Distribution per Model (n = 40)", fontsize=12)
    ax.tick_params(axis="x", labelsize=10)
    ax.yaxis.grid(True, linestyle="--", alpha=0.6)
    ax.set_axisbelow(True)

    # Annotate means
    for i, m in enumerate(MODELS):
        if latencies[m]:
            mean_val = sum(latencies[m]) / len(latencies[m])
            ax.text(i + 1, mean_val, f" {mean_val:.1f}s",
                    va="center", fontsize=8, color="darkred")

    plt.tight_layout()
    out = OUT_DIR / "latency_boxplot.png"
    plt.savefig(out, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"Saved: {out}")


# ---------------------------------------------------------------------------
# 3. RADAR CHART
# ---------------------------------------------------------------------------

def plot_radar(field_acc: dict[str, dict[str, float]], latencies: dict[str, list[float]]):
    # 5 dimensions: Date, Total Amount, Company Name, Withholding, Speed (inverse latency)
    DIMS = ["Date", "Total\nAmount", "Company\nName", "Withholding", "Speed"]
    dim_keys = ["doc_date", "total_amount", "company_name", "stopaj_amount", "_speed"]

    max_lat = max(
        (sum(v) / len(v)) for v in latencies.values() if v
    )

    def get_scores(m):
        acc = field_acc[m]
        mean_lat = sum(latencies[m]) / len(latencies[m]) if latencies[m] else max_lat
        speed = 1.0 - (mean_lat / (max_lat * 1.05))  # 0–1, higher = faster
        return [
            acc["doc_date"],
            acc["total_amount"],
            acc["company_name"],
            acc["stopaj_amount"],
            max(0.0, speed),
        ]

    N = len(DIMS)
    angles = [n / N * 2 * np.pi for n in range(N)]
    angles += angles[:1]

    colors = ["#4C72B0", "#DD8452", "#55A868", "#C44E52", "#8172B2"]

    fig, ax = plt.subplots(figsize=(7, 7), subplot_kw=dict(polar=True))

    for m, color in zip(MODELS, colors):
        scores = get_scores(m)
        values = scores + scores[:1]
        ax.plot(angles, values, "o-", linewidth=1.8, color=color, label=MODEL_LABELS[m])
        ax.fill(angles, values, alpha=0.08, color=color)

    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(DIMS, fontsize=11)
    ax.set_ylim(0, 1)
    ax.set_yticks([0.25, 0.5, 0.75, 1.0])
    ax.set_yticklabels(["25%", "50%", "75%", "100%"], fontsize=8)
    ax.yaxis.grid(True, linestyle="--", alpha=0.5)

    ax.set_title("OCR Model Comparison — Key Metrics", fontsize=13, pad=20)
    ax.legend(loc="upper right", bbox_to_anchor=(1.35, 1.15), fontsize=9)

    plt.tight_layout()
    out = OUT_DIR / "radar_model_comparison.png"
    plt.savefig(out, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"Saved: {out}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    gt = load_gt()
    field_acc = compute_field_accuracy(gt)
    latencies = compute_latencies()

    plot_heatmap(field_acc)
    plot_latency_boxplot(latencies)
    plot_radar(field_acc, latencies)

    print("\nField accuracy summary:")
    overall = compute_overall_accuracy(field_acc)
    for m in MODELS:
        print(f"  {MODEL_LABELS[m]:<16} overall={overall[m]*100:.1f}%  "
              + "  ".join(f"{f[:4]}={field_acc[m][f]*100:.0f}%" for f in FIELDS))
