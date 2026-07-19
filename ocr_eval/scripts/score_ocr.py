"""OCR benchmark scorer.

Reads runs/<model>/*.json and ground_truth/*.json, computes:
  Doğruluk:  per-field exact match accuracy + CER for text fields
  Kalite:    confidence vs accuracy correlation, None rate
  Performans: latency mean/min/max/std

Usage:
    python scripts/score_ocr.py [--model NAME ...]
"""
from __future__ import annotations

import argparse
import json
import re
import statistics as stats
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GT_DIR = ROOT / "ground_truth"
RUNS_DIR = ROOT / "runs"
RESULTS_DIR = ROOT / "results"

# Ground truth → parsed key mapping
FIELD_MAP = {
    "company_name": "vendor_name",
    "doc_number": "doc_number",
    "doc_date": "doc_date",
    "net_amount": "net_amount",
    "vat_rate": "vat_rate",
    "vat_amount": "vat_amount",
    "stopaj_rate": "stopaj_rate",
    "stopaj_amount": "stopaj_amount",
    "total_amount": "total_amount",
}
NUMERIC_FIELDS = {"net_amount", "vat_rate", "vat_amount", "stopaj_rate", "stopaj_amount", "total_amount"}
TEXT_FIELDS_FOR_CER = {"company_name", "doc_number"}
NUMERIC_TOL = 0.02  # 2% tolerance


def cer(pred: str, gold: str) -> float:
    """Character Error Rate (Levenshtein / len(gold))."""
    if not gold:
        return 0.0 if not pred else 1.0
    pred = pred or ""
    m, n = len(pred), len(gold)
    if m == 0:
        return 1.0
    dp = list(range(n + 1))
    for i in range(1, m + 1):
        prev, dp[0] = dp[0], i
        for j in range(1, n + 1):
            cur = dp[j]
            if pred[i - 1] == gold[j - 1]:
                dp[j] = prev
            else:
                dp[j] = 1 + min(prev, dp[j], dp[j - 1])
            prev = cur
    return round(dp[n] / max(n, 1), 4)


def field_match(pred, gold, field: str) -> bool:
    if gold is None:
        return pred is None
    if pred is None:
        return False
    if field in NUMERIC_FIELDS:
        try:
            return abs(float(pred) - float(gold)) <= NUMERIC_TOL * max(abs(float(gold)), 1.0)
        except (TypeError, ValueError):
            return False
    p = re.sub(r"\s+", " ", str(pred)).strip().rstrip(",;:.").lower()
    g = re.sub(r"\s+", " ", str(gold)).strip().rstrip(",;:.").lower()
    return p == g


def pearson(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    mx, my = sum(xs) / n, sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = (sum((x - mx) ** 2 for x in xs)) ** 0.5
    dy = (sum((y - my) ** 2 for y in ys)) ** 0.5
    return round(num / (dx * dy), 3) if dx and dy else 0.0


def score_model(model: str) -> dict:
    model_dir = RUNS_DIR / model
    if not model_dir.exists():
        return {"model": model, "error": "no runs directory"}

    per_field = {f: {"correct": 0, "total": 0, "none": 0} for f in FIELD_MAP}
    cer_scores = {f: [] for f in TEXT_FIELDS_FOR_CER}
    latencies, confidences, doc_accuracies = [], [], []
    error_count = 0

    run_files = sorted(model_dir.glob("*.json"))
    for rf in run_files:
        run = json.loads(rf.read_text())
        gt_path = GT_DIR / f"{run['doc_id']}.json"
        if not gt_path.exists():
            continue
        gt = json.loads(gt_path.read_text())

        if run.get("error"):
            error_count += 1
            continue

        if run.get("latency_ms") is not None:
            latencies.append(run["latency_ms"])

        parsed = run.get("parsed", {})
        doc_correct = 0
        doc_total = 0
        for parsed_key, gt_key in FIELD_MAP.items():
            pred = parsed.get(parsed_key)
            gold = gt.get(gt_key)
            per_field[parsed_key]["total"] += 1
            if pred is None:
                per_field[parsed_key]["none"] += 1
            if field_match(pred, gold, parsed_key):
                per_field[parsed_key]["correct"] += 1
                doc_correct += 1
            doc_total += 1
            if parsed_key in TEXT_FIELDS_FOR_CER and gold:
                cer_scores[parsed_key].append(cer(str(pred or ""), str(gold)))

        doc_accuracy = doc_correct / doc_total if doc_total else 0.0
        doc_accuracies.append(doc_accuracy)
        confidences.append(run.get("confidence") or 0.0)

    # Aggregate
    field_accuracy = {
        f: round(d["correct"] / d["total"], 3) if d["total"] else 0.0
        for f, d in per_field.items()
    }
    field_none_rate = {
        f: round(d["none"] / d["total"], 3) if d["total"] else 0.0
        for f, d in per_field.items()
    }
    overall_accuracy = round(
        sum(d["correct"] for d in per_field.values())
        / max(sum(d["total"] for d in per_field.values()), 1),
        3,
    )

    cer_avg = {
        f: round(sum(v) / len(v), 4) if v else None
        for f, v in cer_scores.items()
    }

    latency_stats = (
        {
            "mean_ms": round(stats.mean(latencies), 1),
            "min_ms": round(min(latencies), 1),
            "max_ms": round(max(latencies), 1),
            "std_ms": round(stats.stdev(latencies), 1) if len(latencies) > 1 else 0.0,
        }
        if latencies
        else None
    )

    return {
        "model": model,
        "doc_count": len(run_files),
        "errors": error_count,
        "overall_field_accuracy": overall_accuracy,
        "field_accuracy": field_accuracy,
        "field_none_rate": field_none_rate,
        "cer": cer_avg,
        "latency": latency_stats,
        "confidence_vs_accuracy_corr": pearson(confidences, doc_accuracies),
        "avg_confidence": round(sum(confidences) / len(confidences), 3) if confidences else 0.0,
    }


def print_report(reports: list[dict]):
    fields = list(FIELD_MAP.keys())
    print("\n" + "=" * 80)
    print(f"{'Field':<18}" + "".join(f"{r['model']:>14}" for r in reports))
    print("-" * 80)
    for f in fields:
        row = f"{f:<18}"
        for r in reports:
            acc = r.get("field_accuracy", {}).get(f, 0.0)
            row += f"{acc * 100:>13.1f}%"
        print(row)
    print("-" * 80)
    print(f"{'OVERALL':<18}" + "".join(f"{r['overall_field_accuracy'] * 100:>13.1f}%" for r in reports))
    print("=" * 80)
    print(f"{'CER company':<18}" + "".join(f"{(r['cer'].get('company_name') or 0):>14.3f}" for r in reports))
    print(f"{'CER doc_number':<18}" + "".join(f"{(r['cer'].get('doc_number') or 0):>14.3f}" for r in reports))
    print("-" * 80)
    print(f"{'Latency mean':<18}" + "".join(f"{(r['latency']['mean_ms'] if r['latency'] else 0):>12.0f}ms" for r in reports))
    print(f"{'Conf vs Acc r':<18}" + "".join(f"{r['confidence_vs_accuracy_corr']:>14.3f}" for r in reports))
    print(f"{'Errors':<18}" + "".join(f"{r['errors']:>14}" for r in reports))
    print("=" * 80 + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", action="append", help="Filter to specific models")
    args = ap.parse_args()

    RESULTS_DIR.mkdir(exist_ok=True)
    models = args.model or sorted([d.name for d in RUNS_DIR.iterdir() if d.is_dir()]) if RUNS_DIR.exists() else []
    if not models:
        print("No model runs found.")
        return

    reports = [score_model(m) for m in models]
    for r in reports:
        out = RESULTS_DIR / f"{r['model']}.json"
        out.write_text(json.dumps(r, ensure_ascii=False, indent=2))
    print_report(reports)


if __name__ == "__main__":
    main()
