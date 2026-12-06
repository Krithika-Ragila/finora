"""Deterministic invoice field extraction and validation.

The parser only returns values it can locate in the document text. Anything not found is
``None`` and listed in ``missing_fields``; nothing is guessed.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from pydantic import BaseModel, Field

GSTIN_RE = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")
AMOUNT = r"(?:INR|Rs\.?|₹)?\s*([0-9]{1,3}(?:,[0-9]{2,3})*(?:\.[0-9]{1,2})|[0-9]+(?:\.[0-9]{1,2}))"
DATE_PATTERNS = [
    "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%Y-%m-%d", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%d-%b-%Y",
]
DATE_TOKEN = r"(\d{1,2}[-/.]\d{1,2}[-/.]\d{4}|\d{4}-\d{2}-\d{2}|\d{1,2}[ -][A-Za-z]{3,9}[ -]\d{4}|[A-Za-z]{3,9} \d{1,2}, \d{4})"
CENT = Decimal("0.01")
CRITICAL_FIELDS = ["invoice_number", "vendor_name", "invoice_date", "total_amount"]


def money(value: str | Decimal | float | int | None) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value).replace(",", "").strip()).quantize(CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return None


def parse_date(raw: str | None) -> date | None:
    if not raw:
        return None
    raw = raw.strip().rstrip(".")
    for fmt in DATE_PATTERNS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


class LineItem(BaseModel):
    description: str
    hsn_code: str | None = None
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    amount: Decimal


class InvoiceFields(BaseModel):
    """Structured output of the Invoice Intelligence agent for one document."""
    invoice_number: str | None = None
    vendor_name: str | None = None
    vendor_gstin: str | None = None
    buyer_name: str | None = None
    buyer_gstin: str | None = None
    invoice_date: date | None = None
    due_date: date | None = None
    taxable_amount: Decimal | None = None
    cgst_amount: Decimal | None = None
    sgst_amount: Decimal | None = None
    igst_amount: Decimal | None = None
    gst_amount: Decimal | None = None
    total_amount: Decimal | None = None
    line_items: list[LineItem] = Field(default_factory=list)
    field_confidence: dict[str, float] = Field(default_factory=dict)
    missing_fields: list[str] = Field(default_factory=list)
    validation_issues: list[str] = Field(default_factory=list)

    def needs_review(self, threshold: float = 0.6) -> bool:
        if any(f in self.missing_fields for f in CRITICAL_FIELDS):
            return True
        if self.validation_issues:
            return True
        return any(c < threshold for c in self.field_confidence.values())


def _first(pattern: str, text: str, flags=re.IGNORECASE) -> str | None:
    m = re.search(pattern, text, flags)
    return m.group(1).strip() if m else None


def _amount_after(label: str, lines: list[str]) -> Decimal | None:
    """Find the amount on the last line matching ``label`` (totals usually appear last)."""
    rx = re.compile(label + r"[^0-9\n]*?(?:@\s*[0-9.]+\s*%\s*)?[:\-]?\s*" + AMOUNT + r"\s*$", re.IGNORECASE)
    found = None
    for ln in lines:
        m = rx.search(ln)
        if m:
            found = money(m.group(1))
    return found


ITEM_RE = re.compile(
    r"^(?:\d{1,3}\s+)?(?P<desc>[A-Za-z][A-Za-z0-9 &()/,'.-]*?)\s+(?:(?P<hsn>\d{4,8})\s+)?"
    r"(?P<qty>\d+(?:\.\d+)?)\s+(?P<rate>[0-9,]+\.\d{2})\s+(?P<amt>[0-9,]+\.\d{2})$"
)


def _line_items(lines: list[str]) -> list[LineItem]:
    items: list[LineItem] = []
    in_table = False
    for ln in lines:
        low = ln.lower()
        if not in_table and "description" in low and "amount" in low:
            in_table = True
            continue
        if in_table and re.match(r"^(taxable|sub\s*-?total|cgst|sgst|igst|total)", low):
            break
        if in_table:
            m = ITEM_RE.match(ln.strip())
            if m:
                items.append(LineItem(
                    description=m.group("desc").strip(),
                    hsn_code=m.group("hsn"),
                    quantity=Decimal(m.group("qty")),
                    unit_price=money(m.group("rate")),
                    amount=money(m.group("amt")),
                ))
    return items


_HEADER_SKIP = re.compile(r"^(tax\s+invoice|invoice|bill\s+of\s+supply|original|duplicate|page\s+\d)", re.IGNORECASE)


def _vendor(lines: list[str]) -> tuple[str | None, float]:
    for ln in lines:
        m = re.match(r"^(?:supplier|seller|vendor|from|billed\s+by)\s*[:\-]\s*(.+)$", ln, re.IGNORECASE)
        if m:
            return m.group(1).strip(), 0.95
    for ln in lines[:4]:
        s = ln.strip()
        if s and not _HEADER_SKIP.match(s) and not GSTIN_RE.search(s) and re.search(r"[A-Za-z]{3}", s):
            return s, 0.7  # heuristic: business name printed as the document heading
    return None, 0.0


def parse_invoice_text(text: str) -> InvoiceFields:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    joined = "\n".join(lines)
    conf: dict[str, float] = {}

    number = _first(r"invoice\s*(?:no\.?|number|#)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]{2,40})", joined)
    vendor, vconf = _vendor(lines)

    bill_to_idx = next((i for i, ln in enumerate(lines) if re.match(r"^(bill(ed)?\s+to|buyer)", ln, re.I)), None)
    vendor_gstin = buyer_gstin = None
    for i, ln in enumerate(lines):
        for g in GSTIN_RE.findall(ln):
            if bill_to_idx is None or i < bill_to_idx:
                vendor_gstin = vendor_gstin or g
            else:
                buyer_gstin = buyer_gstin or g
    buyer_name = None
    if bill_to_idx is not None:
        m = re.match(r"^(?:bill(?:ed)?\s+to|buyer)\s*[:\-]\s*(.+)$", lines[bill_to_idx], re.I)
        buyer_name = m.group(1).strip() if m else None

    inv_date = parse_date(_first(r"invoice\s*date\s*[:\-]?\s*" + DATE_TOKEN, joined))
    due = parse_date(_first(r"due\s*date\s*[:\-]?\s*" + DATE_TOKEN, joined))

    taxable = _amount_after(r"(?:taxable\s*(?:value|amount)|sub\s*-?\s*total)", lines)
    cgst = _amount_after(r"cgst", lines)
    sgst = _amount_after(r"sgst", lines)
    igst = _amount_after(r"igst", lines)
    total = _amount_after(r"(?:grand\s*total|invoice\s*total|total\s*amount|amount\s*payable|total\s*payable)", lines)
    items = _line_items(lines)

    gst = None
    if any(v is not None for v in (cgst, sgst, igst)):
        gst = sum((v for v in (cgst, sgst, igst) if v is not None), Decimal("0.00"))

    fields = InvoiceFields(
        invoice_number=number, vendor_name=vendor, vendor_gstin=vendor_gstin, buyer_name=buyer_name,
        buyer_gstin=buyer_gstin, invoice_date=inv_date, due_date=due, taxable_amount=taxable, cgst_amount=cgst,
        sgst_amount=sgst, igst_amount=igst, gst_amount=gst, total_amount=total, line_items=items,
    )
    for name in ["invoice_number", "vendor_gstin", "invoice_date", "due_date", "taxable_amount", "gst_amount",
                 "total_amount"]:
        if getattr(fields, name) is not None:
            conf[name] = 0.95
    if vendor:
        conf["vendor_name"] = vconf
    fields.field_confidence = conf
    return validate_fields(fields)


def validate_fields(f: InvoiceFields) -> InvoiceFields:
    """Deterministic consistency checks. Adds issues and lowers confidence; never edits values."""
    issues: list[str] = []
    tol = Decimal("1.00")
    missing = [n for n in ["invoice_number", "vendor_name", "vendor_gstin", "invoice_date", "due_date",
                           "taxable_amount", "gst_amount", "total_amount"] if getattr(f, n) in (None, "")]
    if f.taxable_amount is not None and f.gst_amount is not None and f.total_amount is not None:
        if abs(f.taxable_amount + f.gst_amount - f.total_amount) > tol:
            issues.append(
                f"Taxable value ({f.taxable_amount}) plus GST ({f.gst_amount}) does not equal total ({f.total_amount})."
            )
            f.field_confidence["total_amount"] = min(f.field_confidence.get("total_amount", 0.5), 0.4)
    if f.cgst_amount is not None and f.sgst_amount is not None and abs(f.cgst_amount - f.sgst_amount) > tol:
        issues.append("CGST and SGST amounts differ; they are normally equal for intra-state supply.")
    if f.line_items and f.taxable_amount is not None:
        s = sum((i.amount for i in f.line_items), Decimal("0.00"))
        if abs(s - f.taxable_amount) > tol:
            issues.append(f"Line items sum to {s} but taxable value is {f.taxable_amount}.")
    for it in f.line_items:
        if it.quantity is not None and it.unit_price is not None:
            if abs((it.quantity * it.unit_price).quantize(CENT) - it.amount) > tol:
                issues.append(f"Line '{it.description}': quantity x rate does not match amount.")
    if f.invoice_date and f.due_date and f.due_date < f.invoice_date:
        issues.append("Due date is earlier than the invoice date.")
    if f.total_amount is not None and f.total_amount <= 0:
        issues.append("Total amount is zero or negative.")
    if f.vendor_gstin and not GSTIN_RE.fullmatch(f.vendor_gstin):
        issues.append("Vendor GSTIN format is invalid.")
    f.missing_fields = missing
    f.validation_issues = issues
    return f
