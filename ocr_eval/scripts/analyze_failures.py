"""Analyze failure patterns in tesseract runs to guide parser fixes."""
import json
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parent.parent
runs = sorted((ROOT / "runs/tesseract").glob("*.json"))

field_failures = {}
for rf in runs:
    run = json.loads(rf.read_text())
    gt = json.loads((ROOT / f"ground_truth/{run['doc_id']}.json").read_text())
    parsed = run["parsed"]
    for parsed_key, gt_key in [
        ("company_name", "vendor_name"),
        ("doc_number", "doc_number"),
        ("net_amount", "net_amount"),
        ("vat_amount", "vat_amount"),
        ("total_amount", "total_amount"),
    ]:
        gold = gt.get(gt_key)
        pred = parsed.get(parsed_key)
        if gold is not None and pred != gold:
            try:
                if isinstance(gold, (int, float)) and pred is not None and abs(float(pred) - float(gold)) <= 0.02 * max(abs(gold), 1):
                    continue
            except Exception:
                pass
            field_failures.setdefault(parsed_key, []).append((run["doc_id"], pred, gold, run["raw_text"]))

for field in ["company_name", "doc_number", "net_amount", "vat_amount", "total_amount"]:
    fails = field_failures.get(field, [])
    print(f"\n=== {field}: {len(fails)} failures ===")
    for doc_id, pred, gold, raw in fails[:5]:
        print(f"  [{doc_id}]")
        print(f"    pred: {repr(pred)[:80]}")
        print(f"    gold: {repr(gold)[:80]}")
        # First 2 occurrences of the gold value substring in raw text
        if isinstance(gold, str):
            idx = raw.lower().find(gold.lower()[:15])
            if idx >= 0:
                ctx = raw[max(0, idx-30):idx+len(gold)+30].replace("\n", " | ")
                print(f"    raw ctx: ...{ctx}...")
