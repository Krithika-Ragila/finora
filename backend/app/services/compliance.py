"""Document checklists and configured deadline tracking.

These are organisational reminders, not certified legal, accounting or tax advice. Default
deadlines are editable in Settings and should be confirmed with a qualified professional.
"""
from __future__ import annotations

import calendar
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Business, Document, Invoice

DEFAULT_DEADLINES = [
    {"name": "GSTR-1 (monthly filers)", "day_of_month": 11, "description": "Outward supplies return"},
    {"name": "GSTR-3B (monthly filers)", "day_of_month": 20, "description": "Summary return and tax payment"},
    {"name": "TDS deposit", "day_of_month": 7, "description": "Deposit of tax deducted in the previous month"},
]

CHECKLIST_FIELDS = {
    "invoice_number": "Invoice number",
    "vendor_name": "Vendor name",
    "vendor_gstin": "Vendor GSTIN",
    "invoice_date": "Invoice date",
    "due_date": "Payment due date",
    "taxable_amount": "Taxable value",
    "gst_amount": "GST breakdown",
    "total_amount": "Invoice total",
}

DISCLAIMER = ("Checklist and reminders are generated from configured rules for organisational purposes. "
              "They are not legal, accounting or tax advice; confirm obligations with a qualified professional.")


def _next_occurrence(day: int, today: date) -> date:
    y, m = today.year, today.month
    for _ in range(2):
        last = calendar.monthrange(y, m)[1]
        d = date(y, m, min(day, last))
        if d >= today:
            return d
        m = 1 if m == 12 else m + 1
        y = y + 1 if m == 1 else y
    return d


def deadlines(business: Business, today: date | None = None) -> list[dict]:
    today = today or date.today()
    configured = (business.settings or {}).get("compliance_deadlines") or DEFAULT_DEADLINES
    out = []
    for dl in configured:
        try:
            day = int(dl["day_of_month"])
        except (KeyError, ValueError, TypeError):
            continue
        nxt = _next_occurrence(max(1, min(day, 31)), today)
        days = (nxt - today).days
        out.append({**dl, "next_due": nxt.isoformat(), "days_remaining": days,
                    "urgency": "due_soon" if days <= 5 else "upcoming"})
    return sorted(out, key=lambda x: x["days_remaining"])


def document_checklist(db: Session, business_id: str, invoice_ids: list[str] | None = None) -> dict:
    q = select(Invoice).where(Invoice.business_id == business_id).options(selectinload(Invoice.document))
    if invoice_ids:
        q = q.where(Invoice.id.in_(invoice_ids))
    invoices = db.scalars(q).all()
    items = []
    for inv in invoices:
        if inv.duplicate_status == "confirmed":
            continue
        missing = [label for f, label in CHECKLIST_FIELDS.items() if getattr(inv, f) in (None, "")]
        if inv.document_id is None:
            missing.append("Source document")
        items.append({
            "invoice_id": inv.id, "invoice_number": inv.invoice_number, "vendor": inv.vendor_name,
            "missing": missing, "complete": not missing, "validation_issues": inv.validation_issues or [],
        })
    failed_docs = db.scalars(select(Document).where(Document.business_id == business_id, Document.status == "failed")).all()
    unprocessed = db.scalars(select(Document).where(Document.business_id == business_id, Document.status == "uploaded")).all()
    return {
        "invoices": items,
        "incomplete_count": sum(1 for i in items if not i["complete"]),
        "failed_documents": [{"document_id": d.id, "filename": d.original_filename, "error": d.error_message} for d in failed_docs],
        "unprocessed_documents": [{"document_id": d.id, "filename": d.original_filename} for d in unprocessed],
        "disclaimer": DISCLAIMER,
    }
