"""Dashboard, analytics, AI employees, anomalies, audit logs and reports."""
from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.agents.registry import AGENT_SPECS
from app.agents.specialists import rule_insights
from app.api import serializers as S
from app.api.schemas import ReportIn
from app.database import get_db
from app.deps import BusinessContext, get_business_context
from app.models import (
    AgentExecution, AnomalyReport, ApprovalRequest, AuditLog, Document, Invoice, Report, Workflow,
)
from app.services import compliance, finance, reports
from app.services.audit import audit

router = APIRouter(tags=["insights"])


@router.get("/dashboard")
def dashboard(ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    b = ctx.business_id
    summary = finance.financial_summary(db, b)
    outstanding = finance.outstanding_payments(db, b)
    doc_counts = dict(db.execute(select(Document.status, func.count()).where(Document.business_id == b)
                                 .group_by(Document.status)).all())
    pending = db.scalar(select(func.count()).select_from(ApprovalRequest)
                        .where(ApprovalRequest.business_id == b, ApprovalRequest.status == "pending"))
    activity = db.scalars(select(AuditLog).where(AuditLog.business_id == b, AuditLog.actor.like("agent:%"),
                                                 AuditLog.event_type != "tool_call")
                          .order_by(AuditLog.created_at.desc()).limit(8)).all()
    recent = db.scalars(select(Workflow).where(Workflow.business_id == b).order_by(Workflow.created_at.desc()).limit(5)).all()
    return {
        "documents": {"total": sum(doc_counts.values()), "by_status": doc_counts},
        "invoices_processed": summary["invoice_count"],
        "pending_approvals": pending,
        "suspected_duplicates": summary["suspected_duplicate_count"],
        "confirmed_duplicates": summary["confirmed_duplicate_count"],
        "summary": summary,
        "outstanding": {"totals": outstanding["totals"],
                        "overdue_count": sum(1 for i in outstanding["items"] if i["status"] == "overdue"),
                        "open_count": sum(1 for i in outstanding["items"] if i["status"] != "paid")},
        "recent_activity": [S.audit_log(a) for a in activity],
        "recent_workflows": [S.workflow(w) for w in recent],
    }


@router.get("/analytics/summary")
def analytics(start: date | None = None, end: date | None = None,
              ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    if start and end and end < start:
        raise HTTPException(422, "End date must be on or after start date")
    s = finance.financial_summary(db, ctx.business_id, start, end)
    status_counts = dict(db.execute(select(Invoice.review_status, func.count()).where(
        Invoice.business_id == ctx.business_id).group_by(Invoice.review_status)).all())
    doc_counts = dict(db.execute(select(Document.status, func.count()).where(
        Document.business_id == ctx.business_id).group_by(Document.status)).all())
    return {**s, "invoice_review_status": status_counts, "document_status": doc_counts,
            "outstanding": finance.outstanding_payments(db, ctx.business_id)}


@router.get("/compliance")
def compliance_view(ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    return {"checklist": compliance.document_checklist(db, ctx.business_id),
            "deadlines": compliance.deadlines(ctx.business)}


@router.get("/anomalies")
def anomalies(ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    rows = db.scalars(select(AnomalyReport).where(AnomalyReport.business_id == ctx.business_id)
                      .order_by(AnomalyReport.created_at.desc())).all()
    return [S.anomaly(r) for r in rows]


@router.get("/agents")
def agents(ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    b = ctx.business_id
    disabled = set((ctx.business.settings or {}).get("disabled_agents") or [])
    stats = {k: (c, f) for k, c, f in db.execute(
        select(AgentExecution.agent_key,
               func.sum(case((AgentExecution.status == "completed", 1), else_=0)),
               func.sum(case((AgentExecution.status == "failed", 1), else_=0)))
        .where(AgentExecution.business_id == b).group_by(AgentExecution.agent_key)).all()}
    running = set(db.scalars(select(AgentExecution.agent_key).where(AgentExecution.business_id == b,
                                                                    AgentExecution.status == "running")).all())
    out = []
    for spec in AGENT_SPECS:
        k = spec["key"]
        last = db.scalars(select(AgentExecution).where(AgentExecution.business_id == b, AgentExecution.agent_key == k)
                          .order_by(AgentExecution.started_at.desc()).limit(5)).all()
        completed, failed = stats.get(k, (0, 0))
        out.append({**spec, "is_active": k not in disabled, "tasks_completed": int(completed or 0),
                    "tasks_failed": int(failed or 0), "current_status": "working" if k in running else "idle",
                    "recent": [{"id": x.id, "workflow_id": x.workflow_id, "status": x.status, "engine": x.engine,
                                "started_at": S._v(x.started_at), "duration_ms": x.duration_ms} for x in last]})
    return out


@router.get("/audit-logs")
def audit_logs(event_type: str | None = None, workflow_id: str | None = None,
               limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
               include_tool_calls: bool = True,
               ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    q = select(AuditLog).where(AuditLog.business_id == ctx.business_id)
    if event_type:
        q = q.where(AuditLog.event_type == event_type)
    if workflow_id:
        q = q.where(AuditLog.workflow_id == workflow_id)
    if not include_tool_calls:
        q = q.where(AuditLog.event_type != "tool_call")
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit)).all()
    types = db.scalars(select(AuditLog.event_type).where(AuditLog.business_id == ctx.business_id).distinct()).all()
    return {"total": total, "items": [S.audit_log(a) for a in rows], "event_types": sorted(types)}


# ------------------------------------------------------------------ reports
def _report(db: Session, ctx: BusinessContext, rid: str) -> Report:
    r = db.scalars(select(Report).where(Report.id == rid, Report.business_id == ctx.business_id)).first()
    if not r:
        raise HTTPException(404, "Report not found")
    return r


@router.get("/reports")
def list_reports(ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    rows = db.scalars(select(Report).where(Report.business_id == ctx.business_id).order_by(Report.created_at.desc())).all()
    return [S.report(r) for r in rows]


@router.post("/reports", status_code=201)
def create_report(body: ReportIn, ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    """Generate a report directly from current records (no agent workflow)."""
    if body.period_start and body.period_end and body.period_end < body.period_start:
        raise HTTPException(422, "End date must be on or after start date")
    summary = finance.financial_summary(db, ctx.business_id, body.period_start, body.period_end)
    outstanding = finance.outstanding_payments(db, ctx.business_id)
    label = (f"{body.period_start} to {body.period_end}" if body.period_start or body.period_end else "All records")
    anomalies_rows = db.scalars(select(AnomalyReport).where(AnomalyReport.business_id == ctx.business_id)).all()
    snapshot = {
        "instruction": None, "generated_at": datetime.now(timezone.utc).isoformat(), "engine": "deterministic",
        "period_label": label, "verified": {"summary": summary, "outstanding": outstanding},
        "agent_outputs": {
            "anomaly_detection": {"findings": [{"anomaly_type": a.anomaly_type, "severity": a.severity, "status": a.status,
                                                "explanation": a.explanation} for a in anomalies_rows]},
            "financial_analyst": {"insights": [{"text": t, "source": "rule_observation"} for t in rule_insights(summary, outstanding)]},
        },
        "approvals": [],
    }
    r = Report(business_id=ctx.business_id, created_by=ctx.user.id, title=f"Financial summary: {label}",
               period_start=body.period_start, period_end=body.period_end, snapshot=snapshot)
    db.add(r)
    db.flush()
    audit(db, "report_generated", ctx.actor, r.title, business_id=ctx.business_id, user_id=ctx.user.id,
          entity_type="report", entity_id=r.id)
    db.commit()
    return S.report(r)


@router.get("/reports/{rid}")
def get_report(rid: str, ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    r = _report(db, ctx, rid)
    return {**S.report(r), "snapshot": r.snapshot}


@router.get("/reports/{rid}/pdf")
def report_pdf(rid: str, ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    r = _report(db, ctx, rid)
    return Response(reports.render_pdf(r, ctx.business), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="finora-report-{r.id[:8]}.pdf"'})


@router.get("/reports/{rid}/csv")
def report_csv(rid: str, ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    r = _report(db, ctx, rid)
    return Response(reports.render_csv(r, ctx.business), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="finora-report-{r.id[:8]}.csv"'})
