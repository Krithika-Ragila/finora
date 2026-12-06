"""Deterministic financial calculations.

Every figure Finora shows is computed here from database rows using ``Decimal``. LLMs never
perform arithmetic; they may only describe numbers produced by this module. Sums are done in
Python with Decimal (not SQL SUM) so results are identical on PostgreSQL and SQLite.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Expense, Invoice, Transaction
from app.services.categorization import CATEGORIES

ZERO = Decimal("0.00")


def d2s(v: Decimal | None) -> str | None:
    return None if v is None else str(v.quantize(Decimal("0.01")))


def _in_period(d: date | None, start: date | None, end: date | None) -> bool:
    if d is None:
        return start is None and end is None
    return (start is None or d >= start) and (end is None or d <= end)


def _sum(values) -> Decimal:
    return sum((v for v in values if v is not None), ZERO)


def financial_summary(db: Session, business_id: str, start: date | None = None, end: date | None = None) -> dict:
    txns = db.scalars(select(Transaction).where(Transaction.business_id == business_id)).all()
    txns = [t for t in txns if _in_period(t.txn_date, start, end)]
    included = [t for t in txns if not t.is_excluded]
    income = _sum(t.amount for t in included if t.txn_type == "income")
    expense = _sum(t.amount for t in included if t.txn_type == "expense")

    invoices = db.scalars(select(Invoice).where(Invoice.business_id == business_id)).all()
    invoices = [i for i in invoices if _in_period(i.invoice_date, start, end)]
    payables = [i for i in invoices if i.direction == "payable"]
    submitted = _sum(i.total_amount for i in payables)
    confirmed_dup = _sum(i.total_amount for i in payables if i.duplicate_status == "confirmed")
    suspected_dup = _sum(i.total_amount for i in payables if i.duplicate_status == "suspected")

    expenses = db.scalars(select(Expense).where(Expense.business_id == business_id, Expense.is_excluded.is_(False))).all()
    expenses = [e for e in expenses if _in_period(e.expense_date, start, end)]
    by_cat: dict[str, Decimal] = defaultdict(lambda: ZERO)
    counts: dict[str, int] = defaultdict(int)
    for e in expenses:
        by_cat[e.category] += e.amount
        counts[e.category] += 1
    cat_total = _sum(by_cat.values())
    breakdown = [
        {
            "category": c,
            "label": CATEGORIES.get(c, c.replace("_", " ").title()),
            "amount": d2s(v),
            "count": counts[c],
            "share_pct": str((v / cat_total * 100).quantize(Decimal("0.1"))) if cat_total else "0.0",
        }
        for c, v in sorted(by_cat.items(), key=lambda kv: kv[1], reverse=True)
    ]

    monthly: dict[str, dict[str, Decimal]] = defaultdict(lambda: {"income": ZERO, "expense": ZERO})
    weekly: dict[str, dict[str, Decimal]] = defaultdict(lambda: {"income": ZERO, "expense": ZERO})
    for t in included:
        monthly[t.txn_date.strftime("%Y-%m")][t.txn_type] += t.amount
        iso = t.txn_date.isocalendar()
        weekly[f"{iso.year}-W{iso.week:02d}"][t.txn_type] += t.amount

    vendors: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for i in payables:
        if i.duplicate_status != "confirmed" and i.total_amount is not None:
            vendors[i.vendor_name or "Unknown vendor"] += i.total_amount

    result = {
        "period": {"start": start.isoformat() if start else None, "end": end.isoformat() if end else None},
        "currency": "INR",
        "total_income": d2s(income),
        "total_expenses": d2s(expense),
        "net": d2s(income - expense),
        "invoice_count": len(payables),
        "submitted_invoice_value": d2s(submitted),
        "confirmed_duplicate_value": d2s(confirmed_dup),
        "suspected_duplicate_value": d2s(suspected_dup),
        "distinct_invoice_value": d2s(submitted - confirmed_dup),
        "confirmed_duplicate_count": sum(1 for i in payables if i.duplicate_status == "confirmed"),
        "suspected_duplicate_count": sum(1 for i in payables if i.duplicate_status == "suspected"),
        "category_breakdown": breakdown,
        "monthly": [{"period": k, "income": d2s(v["income"]), "expense": d2s(v["expense"])} for k, v in sorted(monthly.items())],
        "weekly": [{"period": k, "income": d2s(v["income"]), "expense": d2s(v["expense"])} for k, v in sorted(weekly.items())],
        "top_vendors": [{"vendor": k, "amount": d2s(v)} for k, v in sorted(vendors.items(), key=lambda kv: kv[1], reverse=True)[:5]],
        "transaction_count": len(included),
    }
    if start and end:
        length = (end - start).days + 1
        prev_end = start - timedelta(days=1)
        prev_start = prev_end - timedelta(days=length - 1)
        prev = [t for t in db.scalars(select(Transaction).where(Transaction.business_id == business_id)).all()
                if not t.is_excluded and _in_period(t.txn_date, prev_start, prev_end)]
        result["previous_period"] = {
            "start": prev_start.isoformat(), "end": prev_end.isoformat(),
            "total_income": d2s(_sum(t.amount for t in prev if t.txn_type == "income")),
            "total_expenses": d2s(_sum(t.amount for t in prev if t.txn_type == "expense")),
            "has_data": bool(prev),
        }
    return result


def outstanding_payments(db: Session, business_id: str, today: date | None = None) -> dict:
    today = today or date.today()
    invoices = db.scalars(
        select(Invoice).where(Invoice.business_id == business_id, Invoice.duplicate_status != "confirmed")
        .options(selectinload(Invoice.payments))
    ).all()
    rows = []
    totals = {"payable": ZERO, "receivable": ZERO, "overdue_payable": ZERO, "overdue_receivable": ZERO}
    for inv in invoices:
        if inv.total_amount is None:
            continue
        paid = _sum(p.amount for p in inv.payments)
        outstanding = inv.total_amount - paid
        if outstanding <= ZERO:
            status = "paid"
        elif inv.due_date is None:
            status = "no_due_date"
        elif inv.due_date < today:
            status = "overdue"
        elif inv.due_date <= today + timedelta(days=7):
            status = "due_soon"
        else:
            status = "upcoming"
        if outstanding > ZERO:
            totals[inv.direction] += outstanding
            if status == "overdue":
                totals[f"overdue_{inv.direction}"] += outstanding
        rows.append({
            "invoice_id": inv.id, "invoice_number": inv.invoice_number, "party": inv.vendor_name,
            "direction": inv.direction, "total": d2s(inv.total_amount), "paid": d2s(paid),
            "outstanding": d2s(max(outstanding, ZERO)), "due_date": inv.due_date.isoformat() if inv.due_date else None,
            "days_overdue": (today - inv.due_date).days if status == "overdue" else 0, "status": status,
            "duplicate_status": inv.duplicate_status,
        })
    rows.sort(key=lambda r: (r["status"] != "overdue", r["due_date"] or "9999"))
    return {"as_of": today.isoformat(), "items": rows, "totals": {k: d2s(v) for k, v in totals.items()}}


def payment_status_for(inv: Invoice) -> str:
    if inv.total_amount is None:
        return "unpaid"
    paid = _sum(p.amount for p in inv.payments)
    if paid <= ZERO:
        return "unpaid"
    return "paid" if paid >= inv.total_amount else "partial"
