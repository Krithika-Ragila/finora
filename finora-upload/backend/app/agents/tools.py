"""Permission-checked tools that agents use to read and write business data.

Agents never receive a database session or raw SQL. Every tool is bound to one business
(tenant) and one workflow by the gateway, checks the calling agent's allow-list, and writes
an audit record. The LLM never calls tools directly; agent code calls them with validated
values.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.agents.registry import SPEC_BY_KEY
from app.models import (
    AnomalyReport, ApprovalRequest, Business, Document, Expense, Invoice, InvoiceItem, Report, Transaction,
)
from app.services import compliance, finance, storage
from app.services.audit import audit
from app.services.categorization import CATEGORIES
from app.services.invoice_parser import InvoiceFields
from app.services.pdf_extraction import ExtractedText, extract_text


class ToolPermissionError(PermissionError):
    pass


def _summarize(kwargs: dict) -> dict:
    out = {}
    for k, v in kwargs.items():
        if isinstance(v, (str, int, float, bool)) or v is None:
            out[k] = v if not isinstance(v, str) else v[:120]
        elif isinstance(v, list):
            out[k] = f"list[{len(v)}]"
        else:
            out[k] = type(v).__name__
    return out


class ToolGateway:
    def __init__(self, db: Session, agent_key: str, business_id: str, workflow_id: str):
        self.db = db
        self.agent_key = agent_key
        self.business_id = business_id
        self.workflow_id = workflow_id
        self.allowed = set(SPEC_BY_KEY[agent_key]["allowed_tools"])
        self.calls: list[str] = []

    def call(self, name: str, **kwargs: Any) -> Any:
        fn = TOOLS.get(name)
        if fn is None or name not in self.allowed:
            audit(self.db, "permission_denied", f"agent:{self.agent_key}", f"Tool '{name}' denied",
                  business_id=self.business_id, workflow_id=self.workflow_id, details={"tool": name})
            self.db.commit()
            raise ToolPermissionError(f"Agent '{self.agent_key}' is not permitted to use tool '{name}'")
        audit(self.db, "tool_call", f"agent:{self.agent_key}", f"Called {name}",
              business_id=self.business_id, workflow_id=self.workflow_id,
              details={"tool": name, "permission": "granted", "args": _summarize(kwargs)})
        self.calls.append(name)
        return fn(self, **kwargs)


# ----------------------------------------------------------------- tool implementations
def _docs_pending(gw: ToolGateway, document_ids: list[str] | None = None) -> list[Document]:
    q = select(Document).where(Document.business_id == gw.business_id)
    if document_ids:
        q = q.where(Document.id.in_(document_ids))
    else:
        q = q.where(Document.status.in_(["uploaded", "failed"]))
    return list(gw.db.scalars(q.order_by(Document.created_at)).all())


def _docs_extract(gw: ToolGateway, document_id: str) -> ExtractedText:
    doc = gw.db.scalars(select(Document).where(Document.id == document_id, Document.business_id == gw.business_id)).one()
    doc.status = "processing"
    gw.db.commit()
    result = extract_text(storage.file_path(gw.business_id, doc.storage_key))
    doc.extracted_text = result.text[:200_000]
    doc.extraction_method = result.method
    doc.page_count = result.page_count
    doc.security_flags = result.security_flags
    gw.db.commit()
    return result


def _save_extraction(gw: ToolGateway, document_id: str, fields: InvoiceFields, engine: str) -> Invoice:
    db = gw.db
    doc = db.scalars(select(Document).where(Document.id == document_id, Document.business_id == gw.business_id)).one()
    business = db.get(Business, gw.business_id)
    inv = db.scalars(select(Invoice).where(Invoice.document_id == doc.id)).first() or Invoice(
        business_id=gw.business_id, document_id=doc.id)
    # Direction: an invoice issued by this business (seller GSTIN or name matches) is a receivable.
    is_ours = bool(business.gstin and fields.vendor_gstin == business.gstin) or (
        fields.vendor_name and business.name and fields.vendor_name.lower().startswith(business.name.lower()))
    inv.direction = "receivable" if is_ours else "payable"
    for f in ["invoice_number", "vendor_name", "vendor_gstin", "buyer_gstin", "invoice_date", "due_date",
              "taxable_amount", "cgst_amount", "sgst_amount", "igst_amount", "gst_amount", "total_amount"]:
        setattr(inv, f, getattr(fields, f))
    inv.field_confidence = fields.field_confidence
    inv.missing_fields = fields.missing_fields
    inv.validation_issues = fields.validation_issues
    inv.review_status = "pending_review" if fields.needs_review() else "verified"
    inv.extraction_engine = engine
    inv.workflow_id = gw.workflow_id
    inv.items = [InvoiceItem(position=i, description=li.description[:300], hsn_code=li.hsn_code,
                             quantity=li.quantity, unit_price=li.unit_price, amount=li.amount)
                 for i, li in enumerate(fields.line_items)]
    db.add(inv)
    doc.status = "needs_review" if fields.needs_review() or doc.security_flags else "processed"
    doc.error_message = None
    doc.processed_at = datetime.now(timezone.utc)
    db.commit()
    return inv


def _invoices_list(gw: ToolGateway, invoice_ids: list[str] | None = None, without_expense: bool = False) -> list[Invoice]:
    q = select(Invoice).where(Invoice.business_id == gw.business_id).options(
        selectinload(Invoice.items), selectinload(Invoice.document))
    if invoice_ids is not None:
        q = q.where(Invoice.id.in_(invoice_ids))
    invs = list(gw.db.scalars(q.order_by(Invoice.created_at)).all())
    if without_expense:
        have = set(gw.db.scalars(select(Expense.invoice_id).where(Expense.business_id == gw.business_id)).all())
        invs = [i for i in invs if i.id not in have]
    return invs


def _invoices_history(gw: ToolGateway) -> list[Invoice]:
    return _invoices_list(gw)


def _expense_record(gw: ToolGateway, invoice_id: str, category: str, confidence: float, rationale: str,
                    engine: str) -> Expense | None:
    if category not in CATEGORIES:
        raise ValueError(f"Unknown category '{category}'")
    db = gw.db
    inv = db.scalars(select(Invoice).where(Invoice.id == invoice_id, Invoice.business_id == gw.business_id)).one()
    if inv.total_amount is None:
        return None
    exp = db.scalars(select(Expense).where(Expense.invoice_id == inv.id)).first()
    txn_date = inv.invoice_date or date.today()
    desc = f"{inv.vendor_name or 'Unknown vendor'} invoice {inv.invoice_number or '(no number)'}"
    if inv.invoice_date is None:
        desc += " (invoice date missing; dated on processing day)"
    if inv.direction == "receivable":
        txn = db.scalars(select(Transaction).where(Transaction.invoice_id == inv.id)).first() or Transaction(
            business_id=gw.business_id, invoice_id=inv.id, txn_type="income", source="invoice")
        txn.amount, txn.txn_date, txn.description, txn.category = inv.total_amount, txn_date, desc, "sales"
        db.add(txn)
        db.commit()
        return None
    exp = exp or Expense(business_id=gw.business_id, invoice_id=inv.id)
    exp.category, exp.amount, exp.expense_date, exp.description = category, inv.total_amount, inv.invoice_date, desc
    exp.confidence, exp.rationale, exp.categorized_by = confidence, rationale, engine
    exp.needs_review = confidence < 0.6
    exp.is_excluded = inv.duplicate_status == "confirmed"
    db.add(exp)
    db.flush()
    txn = db.scalars(select(Transaction).where(Transaction.invoice_id == inv.id)).first() or Transaction(
        business_id=gw.business_id, invoice_id=inv.id, txn_type="expense", source="invoice")
    txn.amount, txn.txn_date, txn.description, txn.category, txn.expense_id = inv.total_amount, txn_date, desc, category, exp.id
    txn.is_excluded = exp.is_excluded
    db.add(txn)
    db.commit()
    return exp


def _anomaly_record(gw: ToolGateway, anomaly_type: str, severity: str, invoice_id: str | None,
                    related_invoice_id: str | None, explanation: str, evidence: dict) -> AnomalyReport:
    rep = AnomalyReport(business_id=gw.business_id, workflow_id=gw.workflow_id, invoice_id=invoice_id,
                        related_invoice_id=related_invoice_id, anomaly_type=anomaly_type, severity=severity,
                        explanation=explanation, evidence=evidence)
    gw.db.add(rep)
    if anomaly_type == "duplicate_suspected" and invoice_id:
        inv = gw.db.get(Invoice, invoice_id)
        if inv and inv.business_id == gw.business_id and inv.duplicate_status == "none":
            inv.duplicate_status = "suspected"
            inv.duplicate_of_id = related_invoice_id
    gw.db.commit()
    return rep


def _approval_request(gw: ToolGateway, action_type: str, title: str, reason: str, risk_explanation: str,
                      invoice_id: str | None = None, document_id: str | None = None,
                      payload: dict | None = None) -> ApprovalRequest:
    if invoice_id:
        existing = gw.db.scalars(select(ApprovalRequest).where(
            ApprovalRequest.business_id == gw.business_id, ApprovalRequest.invoice_id == invoice_id,
            ApprovalRequest.action_type == action_type, ApprovalRequest.status == "pending")).first()
        if existing:
            return existing
    req = ApprovalRequest(business_id=gw.business_id, workflow_id=gw.workflow_id, requesting_agent=gw.agent_key,
                          action_type=action_type, title=title[:240], reason=reason, risk_explanation=risk_explanation,
                          invoice_id=invoice_id, document_id=document_id, payload=payload or {})
    gw.db.add(req)
    gw.db.flush()
    audit(gw.db, "approval_requested", f"agent:{gw.agent_key}", title, business_id=gw.business_id,
          workflow_id=gw.workflow_id, entity_type="approval_request", entity_id=req.id,
          details={"action_type": action_type})
    gw.db.commit()
    return req


def _approvals_for_workflow(gw: ToolGateway) -> list[ApprovalRequest]:
    return list(gw.db.scalars(select(ApprovalRequest).where(
        ApprovalRequest.business_id == gw.business_id, ApprovalRequest.workflow_id == gw.workflow_id)).all())


def _finance_summary(gw: ToolGateway, start: date | None = None, end: date | None = None) -> dict:
    return finance.financial_summary(gw.db, gw.business_id, start, end)


def _finance_outstanding(gw: ToolGateway) -> dict:
    return finance.outstanding_payments(gw.db, gw.business_id)


def _compliance_checklist(gw: ToolGateway, invoice_ids: list[str] | None = None) -> dict:
    return compliance.document_checklist(gw.db, gw.business_id, invoice_ids)


def _compliance_deadlines(gw: ToolGateway) -> list[dict]:
    return compliance.deadlines(gw.db.get(Business, gw.business_id))


def _report_create(gw: ToolGateway, title: str, snapshot: dict, start: date | None, end: date | None,
                   created_by: str | None) -> Report:
    rep = Report(business_id=gw.business_id, workflow_id=gw.workflow_id, title=title, snapshot=snapshot,
                 period_start=start, period_end=end, created_by=created_by)
    gw.db.add(rep)
    gw.db.commit()
    return rep


TOOLS: dict[str, Callable[..., Any]] = {
    "documents.list_pending": _docs_pending,
    "documents.extract_text": _docs_extract,
    "invoices.save_extraction": _save_extraction,
    "invoices.list": _invoices_list,
    "invoices.history": _invoices_history,
    "expenses.record": _expense_record,
    "anomalies.record": _anomaly_record,
    "approvals.request": _approval_request,
    "approvals.list_for_workflow": _approvals_for_workflow,
    "finance.summary": _finance_summary,
    "finance.outstanding": _finance_outstanding,
    "compliance.checklist": _compliance_checklist,
    "compliance.deadlines": _compliance_deadlines,
    "reports.create": _report_create,
}
