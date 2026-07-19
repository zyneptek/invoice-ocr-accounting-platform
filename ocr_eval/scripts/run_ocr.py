"""OCR benchmark runner.

Usage:
    python scripts/run_ocr.py --model tesseract [--limit N]
    python scripts/run_ocr.py --model easyocr
    python scripts/run_ocr.py --model paddleocr
    python scripts/run_ocr.py --model gvision

Reads docs/*.{png,pdf}, runs the chosen OCR model, feeds the raw text to
backend's _parse_invoice(), and writes per-doc JSON to runs/<model>/.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT.parent / "backend"
sys.path.insert(0, str(BACKEND))

# Stub app.core.config so we can import the parser without DB/secret env vars.
# (Real `app` and `app.core` packages still get imported from backend/.)
import types as _types  # noqa: E402

_stub_cfg = _types.ModuleType("app.core.config")
_stub_cfg.settings = type("S", (), {"GOOGLE_VISION_API_KEY": ""})()
sys.modules["app.core.config"] = _stub_cfg

from app.services.ocr import _parse_invoice, _extract_xml  # noqa: E402

DOCS_DIR = ROOT / "docs"
RUNS_DIR = ROOT / "runs"

EXTS = {".png", ".pdf", ".jpg", ".jpeg"}  # .xml kapsam dışı (deterministik UBL-TR parse)


def collect_docs(limit: int | None = None) -> list[Path]:
    """Collect benchmark docs from docs/real/ and docs/synthetic/**."""
    paths: list[Path] = []

    for p in sorted((DOCS_DIR / "real").rglob("*")):
        if p.is_file() and p.suffix.lower() in EXTS:
            paths.append(p)

    for p in sorted((DOCS_DIR / "synthetic").rglob("*")):
        if p.is_file() and p.suffix.lower() in EXTS:
            paths.append(p)

    if limit:
        paths = paths[:limit]
    return paths


def load_image(path: Path) -> Image.Image:
    """Load PNG directly or rasterize first PDF page at 200 DPI."""
    if path.suffix.lower() == ".pdf":
        import fitz  # PyMuPDF
        pdf = fitz.open(path)
        pix = pdf[0].get_pixmap(matrix=fitz.Matrix(2, 2))
        img = Image.open(BytesIO(pix.tobytes("png"))).convert("RGB")
        pdf.close()
        return img
    return Image.open(path).convert("RGB")


# -- Model adapters -----------------------------------------------------------

def run_tesseract(img: Image.Image) -> tuple[str, float]:
    import pytesseract
    data = pytesseract.image_to_data(img, lang="tur+eng", output_type=pytesseract.Output.DICT)
    confs = [float(c) for c in data["conf"] if c not in ("-1", -1, "")]
    text = pytesseract.image_to_string(img, lang="tur+eng")
    confidence = round((sum(confs) / len(confs)) / 100, 3) if confs else 0.0
    return text, confidence


_easyocr_reader = None


def run_easyocr(img: Image.Image) -> tuple[str, float]:
    global _easyocr_reader
    if _easyocr_reader is None:
        import easyocr
        _easyocr_reader = easyocr.Reader(["tr", "en"], gpu=False, verbose=False)
    arr = np.array(img)
    results = _easyocr_reader.readtext(arr)
    if not results:
        return "", 0.0
    lines, confs = [], []
    for _bbox, txt, conf in results:
        lines.append(txt)
        confs.append(float(conf))
    return "\n".join(lines), round(sum(confs) / len(confs), 3)


_paddle_ocr = None


def run_paddleocr(img: Image.Image) -> tuple[str, float]:
    global _paddle_ocr
    if _paddle_ocr is None:
        from paddleocr import PaddleOCR
        _paddle_ocr = PaddleOCR(
            text_detection_model_name="PP-OCRv5_mobile_det",
            text_recognition_model_name="latin_PP-OCRv5_mobile_rec",
            use_textline_orientation=False,
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            lang="tr",
        )
    arr = np.array(img)
    res = _paddle_ocr.predict(arr)
    if not res:
        return "", 0.0
    lines, confs = [], []
    for page in res:
        texts = page.get("rec_texts", [])
        scores = page.get("rec_scores", [])
        for t, s in zip(texts, scores):
            lines.append(t)
            confs.append(float(s))
    if not lines:
        return "", 0.0
    return "\n".join(lines), round(sum(confs) / len(confs), 3)


def run_gvision(img: Image.Image) -> tuple[str, float]:
    import httpx
    api_key = os.environ.get("GOOGLE_VISION_API_KEY")
    if not api_key:
        raise RuntimeError("GOOGLE_VISION_API_KEY env var required for gvision")
    buf = BytesIO()
    img.save(buf, format="PNG")
    image_b64 = base64.b64encode(buf.getvalue()).decode()
    resp = httpx.post(
        f"https://vision.googleapis.com/v1/images:annotate?key={api_key}",
        json={"requests": [{
            "image": {"content": image_b64},
            "features": [{"type": "DOCUMENT_TEXT_DETECTION"}],
        }]},
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()["responses"][0]
    text = data.get("fullTextAnnotation", {}).get("text", "")
    words = [
        w for page in data.get("fullTextAnnotation", {}).get("pages", [])
        for block in page.get("blocks", [])
        for para in block.get("paragraphs", [])
        for w in para.get("words", [])
        if "confidence" in w
    ]
    conf = round(sum(w["confidence"] for w in words) / len(words), 3) if words else 0.0
    return text, conf


def run_qwen_vl(img: Image.Image) -> tuple[str, float]:
    """Load results from pre-computed Colab run (qwen_vl is Colab-only)."""
    raise NotImplementedError(
        "qwen_vl runs on Colab. Download results to runs/qwen_vl/ "
        "then use reparse_runs.py qwen_vl to apply the parser."
    )


MODELS = {
    "tesseract": run_tesseract,
    "easyocr": run_easyocr,
    "paddleocr": run_paddleocr,
    "gvision": run_gvision,
    "qwen_vl": run_qwen_vl,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=list(MODELS))
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--skip-existing", action="store_true")
    args = ap.parse_args()

    out_dir = RUNS_DIR / args.model
    out_dir.mkdir(parents=True, exist_ok=True)

    runner = MODELS[args.model]
    docs = collect_docs(limit=args.limit)

    print(f"[{args.model}] {len(docs)} doc")
    for i, doc_path in enumerate(docs, 1):
        doc_id = doc_path.stem
        out_path = out_dir / f"{doc_id}.json"
        if args.skip_existing and out_path.exists():
            continue
        try:
            # XML → UBL-TR deterministik parse (model-agnostic)
            if doc_path.suffix.lower() == ".xml":
                t0 = time.perf_counter()
                parsed = _extract_xml(doc_path.read_bytes())
                latency_ms = round((time.perf_counter() - t0) * 1000, 2)
                result = {
                    "doc_id": doc_id,
                    "model": args.model,
                    "latency_ms": latency_ms,
                    "confidence": 0.99,
                    "raw_text": "",
                    "parsed": parsed,
                    "error": None,
                }
            else:
                img = load_image(doc_path)
                t0 = time.perf_counter()
                text, confidence = runner(img)
                latency_ms = round((time.perf_counter() - t0) * 1000, 2)
                parsed = _parse_invoice(text)
                result = {
                    "doc_id": doc_id,
                    "model": args.model,
                    "latency_ms": latency_ms,
                    "confidence": confidence,
                    "raw_text": text,
                    "parsed": parsed,
                    "error": None,
                }
        except Exception as e:
            result = {
                "doc_id": doc_id,
                "model": args.model,
                "latency_ms": None,
                "confidence": 0.0,
                "raw_text": "",
                "parsed": {},
                "error": f"{type(e).__name__}: {e}",
            }
        out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2))
        print(f"  [{i}/{len(docs)}] {doc_id} {result.get('latency_ms')}ms err={result['error']}")


if __name__ == "__main__":
    main()
