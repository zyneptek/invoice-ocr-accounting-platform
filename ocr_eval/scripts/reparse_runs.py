"""Re-run _parse_invoice on existing run files (no OCR re-execution)."""
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT.parent / "backend"))
_stub = types.ModuleType("app.core.config")
_stub.settings = type("S", (), {"GOOGLE_VISION_API_KEY": ""})()
sys.modules["app.core.config"] = _stub

from app.services.ocr import _parse_invoice  # noqa: E402


def main(model: str):
    if model == "qwen_vl":
        print("qwen_vl: parsed alanı modelden doğrudan geliyor, reparse atlandı.")
        return
    run_dir = ROOT / "runs" / model
    for rf in sorted(run_dir.glob("*.json")):
        run = json.loads(rf.read_text())
        if run.get("error"):
            continue
        run["parsed"] = _parse_invoice(run.get("raw_text", ""))
        rf.write_text(json.dumps(run, ensure_ascii=False, indent=2))
    print(f"Reparsed {model}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tesseract")
