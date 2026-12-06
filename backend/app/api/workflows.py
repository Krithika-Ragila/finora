from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.agents.llm import engine_mode
from app.api import serializers as S
from app.api.schemas import DecisionIn, WorkflowIn
from app.config import get_settings
from app.database import get_db
from app.deps import BusinessContext, get_business_context
from app.models import ApprovalRequest, Document, Invoice, Workflow
from app.orchestration import runner
from app.services.audit import audit
from app.services.rate_limit import limiter

router = APIRouter(tags=["workflows"])

ACTIVE = ("queued", "planning", "running", "finalizing")


@router.post("/workflows", status_code=202)
def create_workflow(body: WorkflowIn, request: Request, ctx: BusinessContext = Depends(get_business_context),
                    db: Session = Depends(get_db)):
    limiter.check(f"wf:{ctx.user.id}", get_settings().rate_limit_workflows_per_minute)
    running = db.scalars(select(Workflow.id).where(Workflow.business_id == ctx.business_id,
                                                   Workflow.status.in_(ACTIVE))).first()
    if running:
        raise HTTPException(409, "Another workflow is still running for this business. Wait for it to finish.")
    if body.document_ids:
        owned = set(db.scalars(select(Document.id).where(Document.business_id == ctx.business_id,
                                                         Document.id.in_(body.document_ids))).all())
        if owned != set(body.document_ids):
            raise HTTPException(404, "One or more documents were not found")
    mode = engine_mode()
    wf = Workflow(business_id=ctx.business_id, created_by=ctx.user.id, instruction=body.instruction,
                  status="queued", engine_mode=mode["mode"],
                  state={"document_ids": body.document_ids} if body.document_ids else None)
    db.add(wf)
    db.flush()
    audit(db, "workflow_created", ctx.actor, body.instruction[:200], business_id=ctx.business_id,
          user_id=ctx.user.id, workflow_id=wf.id, entity_type="workflow", entity_id=wf.id, details={"mode": mode["mode"]})
    db.commit()
    runner.launch(wf.id)
    db.expire_all()
    return S.workflow(db.get(Workflow, wf.id))


@router.get("/workflows")
def list_workflows(limit: int = Query(30, ge=1, le=200), ctx: BusinessContext = Depends(get_business_context),
                   db: Session = Depends(get_db)):
    rows = db.scalars(select(Workflow).where(Workflow.business_id == ctx.business_id)
                      .order_by(Workflow.created_at.desc()).limit(limit)).all()
    return [S.workflow(w) for w in rows]


@router.get("/workflows/{wf_id}")
def get_workflow(wf_id: str, ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    wf = db.scalars(select(Workflow).where(Workflow.id == wf_id, Workflow.business_id == ctx.business_id)
                    .options(selectinload(Workflow.tasks), selectinload(Workflow.executions))).first()
    if not wf:
        raise HTTPException(404, "Workflow not found")
    approvals = db.scalars(select(ApprovalRequest).where(ApprovalRequest.workflow_id == wf.id)
                           .options(selectinload(ApprovalRequest.decision))
                           .order_by(ApprovalRequest.created_at)).all()
    return {**S.workflow(wf, detail=True), "approvals": [S.approval(a) for a in approvals]}


# ------------------------------------------------------------------ approvals
@router.get("/approvals")
def list_approvals(status: str | None = Query(None, pattern="^(pending|approved|rejected)$"),
                   ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    q = select(ApprovalRequest).where(ApprovalRequest.business_id == ctx.business_id).options(
        selectinload(ApprovalRequest.decision))
    if status:
        q = q.where(ApprovalRequest.status == status)
    rows = db.scalars(q.order_by(ApprovalRequest.created_at.desc())).all()
    inv_ids = {a.invoice_id for a in rows if a.invoice_id} | {
        a.payload.get("related_invoice_id") for a in rows if a.payload.get("related_invoice_id")}
    invoices = {i.id: i for i in db.scalars(select(Invoice).where(Invoice.id.in_(inv_ids),
                                                                  Invoice.business_id == ctx.business_id)).all()}
    docs = {d.id: d.original_filename for d in db.scalars(
        select(Document).where(Document.business_id == ctx.business_id,
                               Document.id.in_({a.document_id for a in rows if a.document_id}))).all()}
    out = []
    for a in rows:
        item = S.approval(a)
        inv = invoices.get(a.invoice_id)
        rel = invoices.get(a.payload.get("related_invoice_id"))
        item["invoice"] = S.invoice(inv) if inv else None
        item["related_invoice"] = S.invoice(rel) if rel else None
        item["document_filename"] = docs.get(a.document_id)
        out.append(item)
    return out


@router.post("/approvals/{approval_id}/decision")
def decide(approval_id: str, body: DecisionIn, ctx: BusinessContext = Depends(get_business_context),
           db: Session = Depends(get_db)):
    ctx.require_role("owner", "admin")
    req = db.scalars(select(ApprovalRequest).where(ApprovalRequest.id == approval_id,
                                                   ApprovalRequest.business_id == ctx.business_id)).first()
    if not req:
        raise HTTPException(404, "Approval request not found")
    try:
        runner.apply_decision(db, req, body.decision, ctx.user.id, body.comment, body.category)
    except runner.ApprovalError as exc:
        raise HTTPException(409, str(exc)) from exc
    resumed = runner.maybe_resume(req.workflow_id)
    db.expire_all()
    return {**S.approval(db.get(ApprovalRequest, approval_id)), "workflow_resumed": resumed}
