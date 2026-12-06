"""Start, resume and finish workflows; apply human approval decisions."""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models import (
    AnomalyReport, ApprovalDecision, ApprovalRequest, Document, Expense, Invoice, Transaction, Workflow,
)
from app.services.audit import audit
from app.services.categorization import CATEGORIES

log = logging.getLogger("finora.runner")


def _jsonable_state(state: dict) -> dict:
    return {k: v for k, v in state.items() if k != "mode"}


def _execute(workflow_id: str, mode: str) -> None:
    from app.orchestration.graph import GRAPH

    db = SessionLocal()
    try:
        wf = db.get(Workflow, workflow_id)
        if mode == "resume":
            state = dict(wf.state or {})
        else:
            state = {"workflow_id": wf.id, "business_id": wf.business_id, "user_id": wf.created_by,
                     "instruction": wf.instruction, "outputs": {}, "warnings": [], "errors": [],
                     "document_ids": (wf.state or {}).get("document_ids") or []}
        state["mode"] = mode
        audit(db, "workflow_resumed" if mode == "resume" else "workflow_started", "system",
              business_id=wf.business_id, workflow_id=wf.id)
        db.commit()
    finally:
        db.close()

    try:
        final_state = GRAPH.invoke(state)
    except Exception as exc:  # noqa: BLE001
        log.exception("workflow %s crashed", workflow_id)
        db = SessionLocal()
        try:
            wf = db.get(Workflow, workflow_id)
            wf.status, wf.error, wf.completed_at = "failed", f"{exc.__class__.__name__}: {exc}", datetime.now(timezone.utc)
            audit(db, "workflow_failed", "system", str(exc)[:500], business_id=wf.business_id, workflow_id=wf.id)
            db.commit()
        finally:
            db.close()
        return

    db = SessionLocal()
    try:
        wf = db.get(Workflow, workflow_id)
        wf.state = _jsonable_state(final_state)
        wf.warnings = list(dict.fromkeys(final_state.get("warnings", [])))
        if final_state.get("final"):
            wf.result = final_state["final"]
            errors = final_state.get("errors") or []
            wf.status = "completed"
            wf.current_stage = "completed"
            wf.error = "; ".join(f"{e['agent']}: {e['error']}" for e in errors) or None
            wf.completed_at = datetime.now(timezone.utc)
            audit(db, "workflow_completed", "agent:operations_manager",
                  "Workflow completed" + (" with agent failures" if errors else ""),
                  business_id=wf.business_id, workflow_id=wf.id, details={"errors": len(errors)})
        else:
            wf.status = "awaiting_approval"
            wf.current_stage = "awaiting_approval"
            audit(db, "workflow_paused", "agent:operations_manager",
                  f"Waiting for {final_state.get('pending_approvals', 0)} approval(s)",
                  business_id=wf.business_id, workflow_id=wf.id)
        db.commit()
    finally:
        db.close()


def launch(workflow_id: str, mode: str = "start") -> None:
    if get_settings().workflow_execution == "inline":
        _execute(workflow_id, mode)
    else:
        threading.Thread(target=_execute, args=(workflow_id, mode), daemon=True, name=f"wf-{workflow_id[:8]}").start()


def recover_interrupted() -> int:
    """Mark workflows that were running when the server stopped as failed (honest status)."""
    db = SessionLocal()
    try:
        res = db.execute(update(Workflow).where(Workflow.status.in_(["queued", "planning", "running", "finalizing"]))
                         .values(status="failed", error="Interrupted by a server restart. Run the instruction again."))
        db.commit()
        return res.rowcount or 0
    finally:
        db.close()


class ApprovalError(ValueError):
    pass


def apply_decision(db: Session, req: ApprovalRequest, decision: str, user_id: str, comment: str | None,
                   category: str | None = None) -> None:
    """Persist a decision and apply its effect to business records."""
    if req.status != "pending":
        raise ApprovalError("This request has already been decided.")
    if decision not in ("approved", "rejected"):
        raise ApprovalError("Decision must be 'approved' or 'rejected'.")
    approved = decision == "approved"
    inv = db.get(Invoice, req.invoice_id) if req.invoice_id else None
    if inv is not None and inv.business_id != req.business_id:
        raise ApprovalError("Invoice does not belong to this business.")

    def set_excluded(invoice_id: str, excluded: bool, reason: str | None) -> None:
        for e in db.scalars(select(Expense).where(Expense.invoice_id == invoice_id)).all():
            e.is_excluded, e.exclusion_reason = excluded, reason
        for t in db.scalars(select(Transaction).where(Transaction.invoice_id == invoice_id)).all():
            t.is_excluded = excluded

    if req.action_type == "confirm_duplicate" and inv:
        anomaly = db.get(AnomalyReport, req.payload.get("anomaly_id")) if req.payload.get("anomaly_id") else None
        if approved:
            inv.duplicate_status = "confirmed"
            inv.duplicate_of_id = req.payload.get("related_invoice_id")
            set_excluded(inv.id, True, "Confirmed duplicate by owner")
        else:
            inv.duplicate_status = "not_duplicate"
            set_excluded(inv.id, False, None)
        if anomaly:
            anomaly.status = "confirmed" if approved else "dismissed"
    elif req.action_type == "verify_extraction" and inv:
        if approved:
            inv.review_status = "verified"
            set_excluded(inv.id, inv.duplicate_status == "confirmed", None)
            if inv.document_id:
                doc = db.get(Document, inv.document_id)
                if doc:
                    doc.status = "processed"
        else:
            inv.review_status = "needs_correction"
            set_excluded(inv.id, True, "Extraction rejected by owner; correct the fields to include it")
    elif req.action_type == "confirm_category" and inv:
        exp = db.scalars(select(Expense).where(Expense.invoice_id == inv.id)).first()
        if exp and approved:
            chosen = category or req.payload.get("suggested_category")
            if chosen not in CATEGORIES:
                raise ApprovalError("Unknown category.")
            exp.category, exp.needs_review, exp.confidence, exp.categorized_by = chosen, False, 1.0, f"user:{user_id}"
            for t in db.scalars(select(Transaction).where(Transaction.expense_id == exp.id)).all():
                t.category = chosen
    elif req.action_type == "approve_reminder":
        req.payload = {**req.payload, "send_status": "approved_ready_to_send" if approved else "discarded"}

    now = datetime.now(timezone.utc)
    req.status, req.decided_at = decision, now
    db.add(ApprovalDecision(approval_request_id=req.id, decided_by=user_id, decision=decision, comment=comment))
    audit(db, "approval_decided", f"user:{user_id}", f"{decision.title()}: {req.title}", business_id=req.business_id,
          user_id=user_id, workflow_id=req.workflow_id, entity_type="approval_request", entity_id=req.id,
          details={"action_type": req.action_type, "decision": decision, "comment": comment, "category": category})
    db.commit()


def maybe_resume(workflow_id: str | None) -> bool:
    """Resume a paused workflow once no approvals are pending. Exactly one caller wins the race."""
    if not workflow_id:
        return False
    db = SessionLocal()
    try:
        pending = db.scalars(select(ApprovalRequest.id).where(ApprovalRequest.workflow_id == workflow_id,
                                                               ApprovalRequest.status == "pending")).first()
        if pending:
            return False
        res = db.execute(update(Workflow).where(Workflow.id == workflow_id, Workflow.status == "awaiting_approval")
                         .values(status="finalizing"))
        db.commit()
        won = (res.rowcount or 0) == 1
    finally:
        db.close()
    if won:
        launch(workflow_id, "resume")
    return won
