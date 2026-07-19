from dataclasses import dataclass
from datetime import date

# Turkey 2026 income tax brackets (GVK Md.103, cumulative limits)
_BRACKETS = [
    (190_000,   0.15),
    (400_000,   0.20),
    (1_000_000, 0.27),
    (5_300_000, 0.35),
    (float("inf"), 0.40),
]

# GVK Mükerrer Md.20 genç girişimci exemption cap (2026)
GENC_GIRISIMCI_LIMIT = 230_000.0
GENC_GIRISIMCI_MAX_AGE = 29
GENC_GIRISIMCI_MAX_YEARS = 3

# GVK Md.89/14 yurtdışı kazanç istisnası oranı
FOREIGN_EXEMPTION_RATE = 0.50


def calculate_income_tax(annual_income: float) -> float:
    tax = 0.0
    prev = 0.0
    for limit, rate in _BRACKETS:
        if annual_income <= prev:
            break
        taxable = min(annual_income, limit) - prev
        tax += taxable * rate
        prev = limit
    return tax


def _genc_girisimci_eligible(user) -> bool:
    if user is None or user.role != "freelancer":
        return False
    birth = getattr(user, "birth_date", None)
    start = getattr(user, "freelancer_start_date", None)
    if not (birth and start):
        return False
    today = date.today()
    age_at_start = (start - birth).days // 365
    years_since_start = (today - start).days // 365
    return age_at_start <= GENC_GIRISIMCI_MAX_AGE and years_since_start < GENC_GIRISIMCI_MAX_YEARS


@dataclass
class TaxSummary:
    period_label: str
    income: float
    expense: float
    net_income: float
    foreign_income: float
    foreign_exemption: float
    genc_girisimci_eligible: bool
    genc_girisimci_exemption: float
    taxable_income: float
    vat_collected: float
    vat_deductible: float
    vat_payable: float
    stopaj_total: float
    provisional_tax: float
    provisional_tax_after_stopaj: float
    income_tax_estimate: float


def compute_tax_summary(entries, period_label: str, user=None) -> TaxSummary:
    active = [e for e in entries if e.status in ("approved", "draft")]

    income         = sum(e.amount or 0 for e in active if e.entry_type == "income")
    expense        = sum(e.amount or 0 for e in active if e.entry_type == "expense")
    vat_collected  = sum(e.vat_amount or 0 for e in active if e.entry_type == "income")
    vat_deductible = sum(e.vat_amount or 0 for e in active if e.entry_type == "expense")
    stopaj_total   = sum(e.stopaj_amount or 0 for e in active if e.entry_type == "income")

    # Yurtdışı kazanç istisnası — GVK Md.89/14: %50 oranında istisna
    foreign_income = sum(
        e.amount or 0
        for e in active
        if e.entry_type == "income" and getattr(e, "is_foreign", False)
    )
    foreign_exemption = round(foreign_income * FOREIGN_EXEMPTION_RATE, 2)

    net_income = income - expense

    # Genç girişimci muafiyeti — GVK Mükerrer Md.20
    eligible = _genc_girisimci_eligible(user)
    if eligible:
        # Quarterly net after foreign exemption
        after_foreign = max(0.0, net_income - foreign_exemption)
        quarterly_limit = GENC_GIRISIMCI_LIMIT / 4
        genc_exemption = round(min(after_foreign, quarterly_limit), 2)
    else:
        genc_exemption = 0.0

    taxable_income = max(0.0, net_income - foreign_exemption - genc_exemption)

    vat_payable   = max(0.0, vat_collected - vat_deductible)
    provisional   = round(taxable_income * 0.25, 2)
    provisional_after = max(0.0, provisional - stopaj_total)

    # Gelir vergisi: yıllık tahmin (çeyreği ×4 yapıp dilimle, ÷4)
    annual_taxable = taxable_income * 4
    income_tax     = calculate_income_tax(annual_taxable) / 4

    return TaxSummary(
        period_label=period_label,
        income=round(income, 2),
        expense=round(expense, 2),
        net_income=round(net_income, 2),
        foreign_income=round(foreign_income, 2),
        foreign_exemption=round(foreign_exemption, 2),
        genc_girisimci_eligible=eligible,
        genc_girisimci_exemption=round(genc_exemption, 2),
        taxable_income=round(taxable_income, 2),
        vat_collected=round(vat_collected, 2),
        vat_deductible=round(vat_deductible, 2),
        vat_payable=round(vat_payable, 2),
        stopaj_total=round(stopaj_total, 2),
        provisional_tax=round(provisional, 2),
        provisional_tax_after_stopaj=round(provisional_after, 2),
        income_tax_estimate=round(income_tax, 2),
    )
