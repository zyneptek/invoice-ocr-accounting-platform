import calendar
from collections import defaultdict
from dataclasses import asdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_freelancer
from app.models.accounting_entry import AccountingEntry
from app.models.document import Document
from app.models.user import User
from app.services.tax import compute_tax_summary

router = APIRouter(prefix="/tax", tags=["tax"])


def _quarter_dates(y: int, q: int) -> tuple[date, date, str]:
    """Returns (since, until_exclusive, label) for the given year/quarter."""
    start_month = (q - 1) * 3 + 1
    end_month = start_month + 2
    _, last_day = calendar.monthrange(y, end_month)
    since = date(y, start_month, 1)
    until = date(y, end_month, last_day) + timedelta(days=1)
    return since, until, f"{y} Ç{q}"


def _entries_for_owner(owner_id, since: date, until: date, db: Session):
    """Fetch accounting entries for a given owner whose entry_date (doc date) falls in [since, until)."""
    return (
        db.query(AccountingEntry)
        .join(Document, AccountingEntry.document_id == Document.id)
        .filter(
            Document.owner_id == owner_id,
            Document.is_deleted == False,
            AccountingEntry.entry_date >= since,
            AccountingEntry.entry_date < until,
        )
        .all()
    )


@router.get("/summary")
def tax_summary(
    year: int | None = None,
    quarter: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_freelancer),
):
    today = date.today()
    y = year or today.year
    q = max(1, min(4, quarter or ((today.month - 1) // 3 + 1)))
    since, until, label = _quarter_dates(y, q)
    entries = _entries_for_owner(current_user.id, since, until, db)
    return asdict(compute_tax_summary(entries, label, user=current_user))


@router.get("/stats")
def dashboard_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    docs = (
        db.query(Document)
        .filter(Document.owner_id == current_user.id, Document.is_deleted == False)
        .all()
    )

    status_counts: dict[str, int] = defaultdict(int)
    monthly_counts: dict[str, int] = defaultdict(int)

    for doc in docs:
        status_counts[doc.status] += 1
        monthly_counts[doc.created_at.strftime("%Y-%m")] += 1

    today = date.today()
    monthly = []
    for i in range(5, -1, -1):
        m = today.month - i
        y = today.year
        while m <= 0:
            m += 12
            y -= 1
        key = f"{y}-{m:02d}"
        label_tr = ["Oca","Şub","Mar","Nis","May","Haz","Tem","Ağu","Eyl","Eki","Kas","Ara"][m - 1]
        monthly.append({"month": key, "label": f"{label_tr} {y}", "count": monthly_counts.get(key, 0)})

    return {"by_status": dict(status_counts), "monthly": monthly, "total": len(docs)}


@router.get("/dashboard")
def dashboard_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    today = date.today()
    q = (today.month - 1) // 3 + 1
    since, until, label = _quarter_dates(today.year, q)
    entries = _entries_for_owner(current_user.id, since, until, db)
    summary = compute_tax_summary(entries, label)
    return {
        "period": summary.period_label,
        "income": summary.income,
        "expense": summary.expense,
        "vat_payable": summary.vat_payable,
        "provisional_tax": summary.provisional_tax,
        "income_tax_estimate": summary.income_tax_estimate,
    }
