# Artı

Artı is an accounting and tax app that connects Turkish freelancers with their accountants. A freelancer uploads an invoice or receipt, OCR reads it, the backend drafts the bookkeeping entry, and the accountant reviews and approves it from a dashboard instead of chasing files over WhatsApp and email threads.

It's my graduation project built end to end: FastAPI backend, React/TypeScript frontend, PostgreSQL, Supabase for storage, and a separate OCR benchmark comparing four engines on real Turkish invoices.

## Table of Contents

- [Features](#features)
- [Screenshots](#screenshots)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [OCR Benchmark](#ocr-benchmark)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Documentation](#documentation)

## Features

Freelancers drag and drop invoices, receipts and e-documents (PDF, PNG/JPG, UBL-TR XML), and the amounts, VAT, withholding tax and dates come out the other side already filled in. The dashboard tracks income, expenses and an estimated tax position, calculated against the real 2026 Turkish income tax brackets (GVK Md.103), the young entrepreneur exemption (GVK Mükerrer Md.20) and the foreign income exemption (GVK Md.89/14). Freelancers can also message their accountant directly from a document.

Accountants work from a review screen: a document preview sits next to the extracted fields, so approving or rejecting is one click. Every document gets checked against a set of risk rules first: duplicate submissions, low OCR confidence, amount anomalies, VAT mismatches, missing withholding tax, stale documents, gaps in invoice numbering, sudden income spikes, wrong issuer or recipient. An accountant can manage up to ten clients at a time, pull a trial balance (mizan), generate VAT return entries automatically, and export a four sheet Excel workbook covering the general ledger, VAT, withholding and manual entries.

Underneath, uploads go through a three tier extraction pipeline that prefers structured data (XML, embedded PDF text) and only reaches for image OCR when it has to. Documents are auto-categorized by type (rent, equipment, utilities, subscriptions, education, and so on), and access is role based, with each freelancer tied to a single accountant.

## Screenshots

This is the accountant's document review screen, the core of the whole workflow: a preview on the left, extracted fields and risk flags on the right.

![Accountant document review](figures/ui/documents_accountant.png)

| | |
|---|---|
| Accountant home, with client, pending and risk counters | Freelancer dashboard, income/expense summary and upcoming filings |
| ![Accountant panel](figures/ui/accountant_panel.png) | ![Freelancer panel](figures/ui/freelancer_panel.png) |
| Freelancer's own document list and status | Accountant's client portfolio |
| ![Freelancer documents](figures/ui/documents_freelancer.png) | ![Active clients](figures/ui/active_clients.png) |
| Tax summary, VAT, withholding mahsup and estimated income tax | Trial balance (Mizan) |
| ![Tax summary](figures/ui/tax_summary.png) | ![Trial balance](figures/ui/trial_balance.png) |

A few more screens (login, registration, messaging, Excel export) live in [figures/ui/](figures/ui/).

## Architecture

![System architecture](figures/diagrams/system_architecture.png)

Document processing runs through a three tier pipeline, structured data first and OCR only as a last resort:

![Document extraction pipeline](figures/document_extraction_pipeline.png)

```
UBL-TR XML  →  structured XPath parsing (confidence 0.99)
PDF         →  embedded text extraction (pdfminer), falls back to OCR if fields are missing
PNG/JPG     →  8-step image preprocessing + Google Cloud Vision OCR
```

Uploads run in the background (`POST /documents/upload` returns immediately), get classified, pass through the risk engine, and land as a draft accounting entry waiting for the accountant.

![Risk detection engine](figures/diagrams/risk_detection_engine.png)

The full flow is written up in [docs/document-lifecycle.md](docs/document-lifecycle.md), and the rest of the UML set (class, ER, sequence, use case diagrams) is in [figures/diagrams/](figures/diagrams/).

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI, SQLAlchemy, Alembic, PostgreSQL |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, Zustand, Recharts |
| OCR / documents | Google Cloud Vision, pdfminer.six, PyMuPDF, lxml (UBL-TR), OpenCV preprocessing |
| Storage | Supabase Storage |
| Auth | JWT (python-jose, passlib/bcrypt) |
| Exports | openpyxl (multi-sheet Excel) |

## OCR Benchmark

`ocr_eval/` is a standalone benchmark comparing Tesseract, EasyOCR, PaddleOCR and Google Cloud Vision on Turkish invoices. All four run through the same format-agnostic parser so the comparison stays fair. The full methodology, plus a log of every parser change and what it did to accuracy, is in [ocr_eval/parser_improvements.md](ocr_eval/parser_improvements.md).

Final numbers, same parser, four engines, field-level accuracy:

| Metric | Tesseract | EasyOCR | PaddleOCR | Google Vision |
|---|---|---|---|---|
| Overall field accuracy | 64.6% | 64.9% | **71.7%** | 63.9% |
| Avg. latency | 1.6s | 17.3s | 9.2s | **0.46s** |
| Company name | 43% | 24% | 30% | **51%** |
| VAT rate | 62% | 72% | **86%** | 74% |
| VAT amount | 66% | 73% | **86%** | 57% |
| Withholding (stopaj) amount | 80% | 89% | **89%** | 68% |
| Cost / 100 docs | ₺0 | ₺0 | ₺0 | ~₺5 |

![Field accuracy heatmap](figures/heatmap_field_accuracy.png)
![Latency comparison](figures/latency_boxplot.png)

A few things came out of this that shaped how Artı uses OCR. Parser quality turned out to matter about as much as the OCR engine itself: tuning the parser alone took Tesseract from 48.1% to 64.6% field accuracy on the exact same OCR output. Raw OCR accuracy and field extraction accuracy also aren't the same thing; a parser that isn't layout-aware can cut real world accuracy in half even when the underlying text recognition is nearly perfect. PaddleOCR ended up the best offline trade-off between speed and accuracy for Turkish invoices, while Google Vision is by far the fastest and needed a layout-normalization step to show its real accuracy on label/value table formats. In production, Artı defaults to PaddleOCR offline, falls back to Google Vision when speed matters more, and only drops to Tesseract on constrained hardware.

The raw datasets and virtual environments used for this benchmark aren't in the repo, they're too large. What's here is the evaluation code, config, and the result summaries and charts.

## Project Structure

```
arti/
├── backend/                  # FastAPI application
│   ├── app/
│   │   ├── api/               # auth, documents, accountant, tax, partnerships, messages, notifications
│   │   ├── models/             # SQLAlchemy models
│   │   ├── services/           # OCR, categorization, risk detection, accounting, tax
│   │   └── core/                # config, database, security, deps
│   ├── alembic/                # database migrations
│   └── scripts/                 # synthetic test-invoice generators
├── frontend/                  # React + TypeScript (Vite)
│   └── src/
│       ├── pages/               # Dashboard, Upload, Documents, AccountantPanel, TaxSummary, Mizan, ...
│       ├── components/
│       └── services/            # API client
├── ocr_eval/                  # OCR engine benchmark (code + curated results, see above)
├── figures/                    # UI screenshots and architecture/UML diagrams (used in this README)
└── docs/                       # PRD, document lifecycle, accounting notes
```

## Getting Started

You'll need Python 3.12+, Node.js 18+, a PostgreSQL database, a Supabase project for storage, and a Google Cloud Vision service account for OCR.

### Backend

```bash
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in DATABASE_URL, SUPABASE_*, GOOGLE_APPLICATION_CREDENTIALS, SMTP_*
alembic upgrade head
uvicorn app.main:app --reload
```

The API comes up at `http://localhost:8000`, with interactive docs at `http://localhost:8000/docs`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The app runs at `http://localhost:5173`.

## Documentation

Most of the supporting documentation is still in Turkish, since it started life as thesis material:

[docs/prd.md](docs/prd.md) is the product requirements document. [docs/document-lifecycle.md](docs/document-lifecycle.md) walks through what happens to a document from upload to approval. [docs/accounting-notes.md](docs/accounting-notes.md) has the debit/credit reference notes used while building the accounting engine. [ocr_eval/parser_improvements.md](ocr_eval/parser_improvements.md) covers the OCR benchmark methodology and findings in detail. The full UML diagram set (class, ER, sequence, use case) is in [figures/diagrams/](figures/diagrams/).

## License

All rights reserved. This code is shared publicly for portfolio purposes only; see [LICENSE](LICENSE) for the terms.
