"""Deterministic duplicate and anomaly checks.

These rules decide *whether* something is suspicious. An LLM may only rephrase the
explanation. A duplicate is only ever "suspected" here; it becomes "confirmed" solely by
a human approval decision.
"""
from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field
from decimal import Decimal

from app.models import Invoice

_SUFFIXES = r"\b(pvt|private|ltd|limited|llp|inc|co|company|corp|enterprises|traders)\b\.?"


def normalize_vendor(name: str | None) -> str:
    if not name:
        return ""
    s = name.lower()
    s = re.sub(_SUFFIXES, " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


def normalize_number(num: str | None) -> str:
    return re.sub(r"[^A-Z0-9]", "", (num or "").upper())


@dataclass
class Finding:
    anomaly_type: str
    severity: str
    invoice_id: str
    related_invoice_id: str | None
    explanation: str
    evidence: dict = field(default_factory=dict)
    requires_approval: bool = False


def compare_pair(a: Invoice, b: Invoice) -> Finding | None:
    """Compare a newer invoice ``a`` against an existing invoice ``b``."""
    same_vendor = bool(normalize_vendor(a.vendor_name)) and normalize_vendor(a.vendor_name) == normalize_vendor(b.vendor_name)
    if not same_vendor:
        return None
    same_number = bool(normalize_number(a.invoice_number)) and normalize_number(a.invoice_number) == normalize_number(b.invoice_number)
    same_amount = a.total_amount is not None and a.total_amount == b.total_amount
    same_date = a.invoice_date is not None and a.invoice_date == b.invoice_date
    same_file = bool(a.document and b.document and a.document.sha256 == b.document.sha256)
    days_apart = abs((a.invoice_date - b.invoice_date).days) if a.invoice_date and b.invoice_date else None
    evidence = {
        "vendor_match": same_vendor, "invoice_number_match": same_number, "amount_match": same_amount,
        "date_match": same_date, "identical_file": same_file, "days_apart": days_apart,
        "invoice_numbers": [a.invoice_number, b.invoice_number],
        "amounts": [str(a.total_amount) if a.total_amount is not None else None,
                    str(b.total_amount) if b.total_amount is not None else None],
        "dates": [a.invoice_date.isoformat() if a.invoice_date else None,
                  b.invoice_date.isoformat() if b.invoice_date else None],
    }
    matched = [k.replace("_match", "").replace("_", " ") for k in ("invoice_number_match", "amount_match", "date_match") if evidence[k]]
    if same_number and same_amount:
        sev = "high" if (same_date or same_file) else "medium"
        return Finding(
            "duplicate_suspected", sev, a.id, b.id,
            f"Possible duplicate: same vendor, and matching {', '.join(matched)}"
            + (" (byte-identical file)" if same_file else "")
            + ". Needs owner confirmation before it is excluded from totals.",
            evidence, requires_approval=True,
        )
    if same_number and not same_amount:
        return Finding(
            "conflicting_invoice_number", "medium", a.id, b.id,
            "Two invoices from this vendor share an invoice number but have different amounts. "
            "One may be a revision or a data-entry error.",
            evidence, requires_approval=False,
        )
    if same_amount and days_apart is not None and days_apart <= 7:
        return Finding(
            "duplicate_suspected", "low", a.id, b.id,
            f"Same vendor and same amount within {days_apart} day(s), but different invoice numbers. "
            "This can be legitimate repeat purchasing; review recommended.",
            evidence, requires_approval=True,
        )
    return None


def unusual_amount(inv: Invoice, history: list[Invoice], threshold: Decimal | None) -> Finding | None:
    if inv.total_amount is None:
        return None
    prior = [h.total_amount for h in history if h.total_amount is not None and h.id != inv.id
             and normalize_vendor(h.vendor_name) == normalize_vendor(inv.vendor_name)]
    if len(prior) >= 3:
        med = Decimal(str(statistics.median(prior)))
        if med > 0 and inv.total_amount > med * 3:
            return Finding(
                "unusual_amount", "medium", inv.id, None,
                f"Amount {inv.total_amount} is more than three times this vendor's median invoice ({med}).",
                {"median": str(med), "history_count": len(prior)},
            )
    if threshold is not None and inv.total_amount >= threshold:
        return Finding(
            "unusual_amount", "low", inv.id, None,
            f"Amount {inv.total_amount} is at or above the configured review threshold ({threshold}).",
            {"threshold": str(threshold)},
        )
    return None
