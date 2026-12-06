"""Model to JSON converters. Money is serialized as strings to preserve exact decimals."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from app.models import (
    AgentExecution, AnomalyReport, ApprovalRequest, AuditLog, Business, Document, Expense, Invoice, Report,
    Transaction, User, Workflow, WorkflowTask,
)


def _v(x):
    if isinstance(x, Decimal):
        return str(x.quantize(Decimal("0.01")))
    if isinstance(x, (date, datetime)):
        return x.isoformat()
    return x


def user(u: User) -> dict:
    return {"id": u.id, "email": u.email, "full_name": u.full_name}


def business(b: Business, role: str | None = None) -> dict:
    s = b.settings or {}
    return {"id": b.id, "name": b.name, "industry": b.industry, "gstin": b.gstin, "currency": b.currency,
            "is_demo": b.is_demo, "role": role,
            "settings": {"large_transaction_threshold": s.get("large_transaction_threshold"),
                         "compliance_deadlines": s.get("compliance_deadlines"),
                         "disabled_agents": s.get("disabled_agents", [])}}


def document(d: Document, with_text: bool = False) -> dict:
    out = {"id": d.id, "filename": d.original_filename, "size_bytes": d.size_bytes, "page_count": d.page_count,
           "status": d.status, "extraction_method": d.extraction_method, "error_message": d.error_message,
           "security_flags": d.security_flags, "created_at": _v(d.created_at), "processed_at": _v(d.processed_at),
           "invoice_id": d.invoice.id if d.invoice else None}
    if with_text:
        out["extracted_text"] = d.extracted_text
    return out


INVOICE_FIELDS = ["invoice_number", "vendor_name", "vendor_gstin", "buyer_gstin", "invoice_date", "due_date",
                  "taxable_amount", "cgst_amount", "sgst_amount", "igst_amount", "gst_amount", "total_amount"]


def invoice(i: Invoice, detail: bool = False) -> dict:
    out = {"id": i.id, "document_id": i.document_id, "direction": i.direction,
           **{f: _v(getattr(i, f)) for f in INVOICE_FIELDS},
           "field_confidence": i.field_confidence, "missing_fields": i.missing_fields,
           "validation_issues": i.validation_issues, "review_status": i.review_status,
           "duplicate_status": i.duplicate_status, "duplicate_of_id": i.duplicate_of_id,
           "payment_status": i.payment_status, "extraction_engine": i.extraction_engine,
           "created_at": _v(i.created_at)}
    if detail:
        out["items"] = [{"description": it.description, "hsn_code": it.hsn_code, "quantity": _v(it.quantity),
                         "unit_price": _v(it.unit_price), "amount": _v(it.amount)} for it in i.items]
        out["payments"] = [{"id": p.id, "amount": _v(p.amount), "paid_on": _v(p.paid_on), "method": p.method,
                            "reference": p.reference} for p in i.payments]
    return out


def expense(e: Expense) -> dict:
    return {"id": e.id, "invoice_id": e.invoice_id, "category": e.category, "description": e.description,
            "amount": _v(e.amount), "expense_date": _v(e.expense_date), "confidence": e.confidence,
            "rationale": e.rationale, "categorized_by": e.categorized_by, "needs_review": e.needs_review,
            "is_excluded": e.is_excluded, "exclusion_reason": e.exclusion_reason}


def transaction(t: Transaction) -> dict:
    return {"id": t.id, "txn_type": t.txn_type, "amount": _v(t.amount), "txn_date": _v(t.txn_date),
            "description": t.description, "category": t.category, "source": t.source, "invoice_id": t.invoice_id,
            "is_excluded": t.is_excluded}


def task(t: WorkflowTask) -> dict:
    return {"id": t.id, "agent_key": t.agent_key, "title": t.title, "objective": t.objective, "stage": t.stage,
            "depends_on": t.depends_on, "status": t.status}


def execution(x: AgentExecution) -> dict:
    return {"id": x.id, "agent_key": x.agent_key, "status": x.status, "attempt": x.attempt, "engine": x.engine,
            "input_summary": x.input_summary, "output": x.output, "error": x.error, "started_at": _v(x.started_at),
            "finished_at": _v(x.finished_at), "duration_ms": x.duration_ms, "task_id": x.task_id}


def approval(a: ApprovalRequest) -> dict:
    return {"id": a.id, "workflow_id": a.workflow_id, "requesting_agent": a.requesting_agent,
            "action_type": a.action_type, "title": a.title, "reason": a.reason,
            "risk_explanation": a.risk_explanation, "document_id": a.document_id, "invoice_id": a.invoice_id,
            "payload": a.payload, "status": a.status, "created_at": _v(a.created_at), "decided_at": _v(a.decided_at),
            "decision": ({"decision": a.decision.decision, "comment": a.decision.comment,
                          "decided_by": a.decision.decided_by, "created_at": _v(a.decision.created_at)}
                         if a.decision else None)}


def anomaly(r: AnomalyReport) -> dict:
    return {"id": r.id, "workflow_id": r.workflow_id, "invoice_id": r.invoice_id,
            "related_invoice_id": r.related_invoice_id, "anomaly_type": r.anomaly_type, "severity": r.severity,
            "status": r.status, "explanation": r.explanation, "evidence": r.evidence, "created_at": _v(r.created_at)}


def workflow(w: Workflow, detail: bool = False) -> dict:
    out = {"id": w.id, "instruction": w.instruction, "status": w.status, "current_stage": w.current_stage,
           "engine_mode": w.engine_mode, "selected_agents": w.selected_agents, "warnings": w.warnings,
           "error": w.error, "created_at": _v(w.created_at), "completed_at": _v(w.completed_at),
           "report_id": (w.result or {}).get("report_id")}
    if detail:
        out["plan"] = w.plan
        out["result"] = w.result
        out["tasks"] = [task(t) for t in w.tasks]
        out["executions"] = [execution(x) for x in w.executions]
        out["validation"] = (w.state or {}).get("validation")
    return out


def audit_log(a: AuditLog) -> dict:
    return {"id": a.id, "event_type": a.event_type, "actor": a.actor, "message": a.message,
            "entity_type": a.entity_type, "entity_id": a.entity_id, "workflow_id": a.workflow_id,
            "details": a.details, "created_at": _v(a.created_at)}


def report(r: Report) -> dict:
    return {"id": r.id, "title": r.title, "workflow_id": r.workflow_id, "period_start": _v(r.period_start),
            "period_end": _v(r.period_end), "created_at": _v(r.created_at)}
