r"""LangGraph workflow for Finora.

Graph shape::

    START -> entry --(resume)--> finalize -> END
               \--(new)--> make_plan --(needs extraction)--> extract --> stage2
                                 \--------------------------------> stage2
    stage2 fans out in parallel to [categorize, detect_anomalies] (as planned) -> stage3
    stage3 fans out in parallel to [analyze, compliance, payments] (as planned) -> validate
    validate -> approval_gate --(pending approvals)--> END (workflow waits for humans)
                              \--(none pending)----> finalize -> END

Human-in-the-loop: when approvals are pending the run ends with status ``awaiting_approval``
and the full graph state is persisted on the Workflow row. When the last approval is decided,
the same graph is invoked again with ``mode="resume"`` and routes straight to ``finalize``.
Persisting in our own table (rather than an in-memory checkpointer) lets a workflow wait for
hours and survive server restarts.
"""
from __future__ import annotations

import logging
import operator
import time
import traceback
from datetime import datetime, timezone
from typing import Annotated, Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel
from sqlalchemy import select, update

from app.agents import operations_manager as om
from app.agents.llm import get_llm
from app.agents.registry import SPEC_BY_KEY
from app.agents.specialists import SPECIALIST_FUNCS
from app.agents.tools import ToolGateway, ToolPermissionError
from app.config import get_settings
from app.database import SessionLocal
from app.models import AgentExecution, ApprovalRequest, Workflow, WorkflowTask
from app.services.audit import audit

log = logging.getLogger("finora.graph")


def merge_dicts(a: dict | None, b: dict | None) -> dict:
    return {**(a or {}), **(b or {})}


class FinoraState(TypedDict, total=False):
    workflow_id: str
    business_id: str
    user_id: str | None
    instruction: str
    mode: str
    engine: str
    plan: dict
    selected_agents: list[str]
    period: dict
    document_ids: list[str]
    new_invoice_ids: list[str] | None
    outputs: Annotated[dict, merge_dicts]
    warnings: Annotated[list, operator.add]
    errors: Annotated[list, operator.add]
    validation: dict
    pending_approvals: int
    final: dict


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _set_workflow(workflow_id: str, **fields: Any) -> None:
    db = SessionLocal()
    try:
        db.execute(update(Workflow).where(Workflow.id == workflow_id).values(**fields))
        db.commit()
    finally:
        db.close()


def _dump(model: Any) -> dict:
    return model.model_dump(mode="json") if isinstance(model, BaseModel) else model


# ------------------------------------------------------------------ agent node wrapper
def run_agent(state: FinoraState, agent_key: str, fn: Callable) -> dict:
    """Execute one specialist with retries, recording every attempt as an AgentExecution."""
    wf_id, biz = state["workflow_id"], state["business_id"]
    max_attempts = get_settings().agent_max_retries + 1
    llm = get_llm()
    _set_workflow(wf_id, current_stage=agent_key)
    db = SessionLocal()
    try:
        task = db.scalars(select(WorkflowTask).where(WorkflowTask.workflow_id == wf_id,
                                                     WorkflowTask.agent_key == agent_key)).first()
        if task:
            task.status = "running"
        audit(db, "agent_assigned", "agent:operations_manager", f"Delegated to {SPEC_BY_KEY[agent_key]['name']}",
              business_id=biz, workflow_id=wf_id, entity_type="workflow_task", entity_id=task.id if task else None)
        db.commit()
        last_error = None
        for attempt in range(1, max_attempts + 1):
            ex = AgentExecution(workflow_id=wf_id, business_id=biz, task_id=task.id if task else None,
                                agent_key=agent_key, attempt=attempt, status="running",
                                engine=llm.engine_label if llm else "rule-based",
                                input_summary={"new_invoice_ids": len(state.get("new_invoice_ids") or []),
                                               "period": state.get("period")})
            db.add(ex)
            db.commit()
            t0 = time.perf_counter()
            gw = ToolGateway(db, agent_key, biz, wf_id)
            try:
                output, engine = fn(gw, llm, state)
                data = _dump(output)
                ex.status, ex.output, ex.engine = "completed", data, engine
                ex.input_summary = {**ex.input_summary, "tools_used": sorted(set(gw.calls))}
                ex.finished_at, ex.duration_ms = _now(), int((time.perf_counter() - t0) * 1000)
                if task:
                    task.status = "completed"
                audit(db, "agent_executed", f"agent:{agent_key}", f"{SPEC_BY_KEY[agent_key]['name']} completed",
                      business_id=biz, workflow_id=wf_id, entity_type="agent_execution", entity_id=ex.id,
                      details={"attempt": attempt, "engine": engine, "duration_ms": ex.duration_ms})
                db.commit()
                result: dict = {"outputs": {agent_key: data}}
                if agent_key == "invoice_intelligence":
                    result["new_invoice_ids"] = data["invoice_ids"]
                return result
            except Exception as exc:  # noqa: BLE001 - record and retry
                db.rollback()
                last_error = f"{exc.__class__.__name__}: {exc}"
                log.warning("agent %s attempt %s failed: %s", agent_key, attempt, last_error)
                ex = db.get(AgentExecution, ex.id)
                ex.status, ex.error = "failed", last_error
                ex.finished_at, ex.duration_ms = _now(), int((time.perf_counter() - t0) * 1000)
                audit(db, "task_failed", f"agent:{agent_key}", f"Attempt {attempt} failed",
                      business_id=biz, workflow_id=wf_id, entity_type="agent_execution", entity_id=ex.id,
                      details={"error": last_error[:500], "trace": traceback.format_exc()[-1500:]})
                db.commit()
                if isinstance(exc, ToolPermissionError):
                    break  # permission errors are not transient
        if task:
            task = db.get(WorkflowTask, task.id)
            task.status = "failed"
            db.commit()
        out: dict = {"outputs": {agent_key: {"_status": "failed", "_error": last_error}},
                     "errors": [{"agent": agent_key, "error": last_error}]}
        if agent_key == "invoice_intelligence":
            out["new_invoice_ids"] = []
        return out
    finally:
        db.close()


def _agent_node(agent_key: str):
    def node(state: FinoraState) -> dict:
        return run_agent(state, agent_key, SPECIALIST_FUNCS[agent_key])
    node.__name__ = f"node_{agent_key}"
    return node


# ------------------------------------------------------------------ manager nodes
def node_entry(state: FinoraState) -> dict:
    return {}


def node_plan(state: FinoraState) -> dict:
    wf_id, biz = state["workflow_id"], state["business_id"]
    _set_workflow(wf_id, status="planning", current_stage="operations_manager")
    db = SessionLocal()
    try:
        llm = get_llm()
        t0 = time.perf_counter()
        ex = AgentExecution(workflow_id=wf_id, business_id=biz, agent_key="operations_manager", status="running",
                            engine=llm.engine_label if llm else "rule-based",
                            input_summary={"instruction": state["instruction"][:300], "step": "plan"})
        db.add(ex)
        db.commit()
        gw = ToolGateway(db, "operations_manager", biz, wf_id)
        plan, engine, warnings = om.build_plan(gw, llm, state["instruction"])
        selected = [t.agent for t in plan.tasks]
        for i, t in enumerate(plan.tasks):
            db.add(WorkflowTask(workflow_id=wf_id, agent_key=t.agent, title=SPEC_BY_KEY[t.agent]["name"],
                                objective=t.objective, stage=t.stage, position=i, depends_on=t.depends_on))
        plan_json = plan.model_dump(mode="json")
        ex.status, ex.output, ex.engine = "completed", plan_json, engine
        ex.finished_at, ex.duration_ms = _now(), int((time.perf_counter() - t0) * 1000)
        wf = db.get(Workflow, wf_id)
        wf.plan, wf.selected_agents, wf.status = plan_json, selected, "running" if selected else "completed"
        wf.engine_mode = engine
        audit(db, "workflow_planned", "agent:operations_manager", plan.intent_summary, business_id=biz,
              workflow_id=wf_id, details={"agents": selected, "engine": engine})
        db.commit()
        period = {"start": plan_json["period_start"], "end": plan_json["period_end"]}
        return {"plan": plan_json, "selected_agents": selected, "period": period, "engine": engine,
                "warnings": warnings, "new_invoice_ids": None}
    finally:
        db.close()


def route_entry(state: FinoraState) -> str:
    return "finalize" if state.get("mode") == "resume" else "make_plan"


def route_after_plan(state: FinoraState) -> str:
    sel = state.get("selected_agents", [])
    if not sel:
        return "finalize"
    return "extract" if "invoice_intelligence" in sel else "stage2"


def route_stage2(state: FinoraState) -> list[str]:
    sel = state.get("selected_agents", [])
    nodes = [n for a, n in (("expense_manager", "categorize"), ("anomaly_detection", "detect_anomalies")) if a in sel]
    return nodes or ["stage3"]


def route_stage3(state: FinoraState) -> list[str]:
    sel = state.get("selected_agents", [])
    pairs = (("financial_analyst", "analyze"), ("compliance_assistant", "compliance"), ("payment_tracking", "payments"))
    nodes = [n for a, n in pairs if a in sel]
    return nodes or ["validate"]


def node_validate(state: FinoraState) -> dict:
    wf_id, biz = state["workflow_id"], state["business_id"]
    _set_workflow(wf_id, current_stage="validation")
    db = SessionLocal()
    try:
        gw = ToolGateway(db, "operations_manager", biz, wf_id)
        result = om.validate_outputs(gw, state)
        db.add(AgentExecution(workflow_id=wf_id, business_id=biz, agent_key="operations_manager", status="completed",
                              engine="rule-based", input_summary={"step": "validate"}, output=result,
                              finished_at=_now(), duration_ms=0))
        audit(db, "outputs_validated", "agent:operations_manager",
              "All validation checks passed" if result["all_passed"] else "Some validation checks failed",
              business_id=biz, workflow_id=wf_id, details={"failed": [c["name"] for c in result["checks"] if not c["passed"]]})
        db.commit()
        warn = [f"Validation: {c['name']} ({c['detail']})" for c in result["checks"] if not c["passed"]]
        return {"validation": result, "warnings": warn}
    finally:
        db.close()


def node_approval_gate(state: FinoraState) -> dict:
    wf_id = state["workflow_id"]
    db = SessionLocal()
    try:
        pending = db.scalars(select(ApprovalRequest.id).where(ApprovalRequest.workflow_id == wf_id,
                                                               ApprovalRequest.status == "pending")).all()
    finally:
        db.close()
    return {"pending_approvals": len(pending)}


def route_approval(state: FinoraState) -> str:
    return END if state.get("pending_approvals") else "finalize"


def node_finalize(state: FinoraState) -> dict:
    wf_id, biz = state["workflow_id"], state["business_id"]
    _set_workflow(wf_id, status="finalizing", current_stage="consolidation")
    db = SessionLocal()
    try:
        t0 = time.perf_counter()
        gw = ToolGateway(db, "operations_manager", biz, wf_id)
        final = om.consolidate(gw, state, state.get("user_id"))
        db.add(AgentExecution(workflow_id=wf_id, business_id=biz, agent_key="operations_manager", status="completed",
                              engine="rule-based", input_summary={"step": "consolidate"}, output=final,
                              finished_at=_now(), duration_ms=int((time.perf_counter() - t0) * 1000)))
        db.commit()
        return {"final": final}
    finally:
        db.close()


def build_graph():
    g = StateGraph(FinoraState)
    g.add_node("entry", node_entry)
    g.add_node("make_plan", node_plan)
    g.add_node("extract", _agent_node("invoice_intelligence"))
    g.add_node("stage2", node_entry)
    g.add_node("categorize", _agent_node("expense_manager"))
    g.add_node("detect_anomalies", _agent_node("anomaly_detection"))
    g.add_node("stage3", node_entry)
    g.add_node("analyze", _agent_node("financial_analyst"))
    g.add_node("compliance", _agent_node("compliance_assistant"))
    g.add_node("payments", _agent_node("payment_tracking"))
    g.add_node("validate", node_validate)
    g.add_node("approval_gate", node_approval_gate)
    g.add_node("finalize", node_finalize)

    g.add_edge(START, "entry")
    g.add_conditional_edges("entry", route_entry, ["make_plan", "finalize"])
    g.add_conditional_edges("make_plan", route_after_plan, ["extract", "stage2", "finalize"])
    g.add_edge("extract", "stage2")
    g.add_conditional_edges("stage2", route_stage2, ["categorize", "detect_anomalies", "stage3"])
    g.add_edge("categorize", "stage3")
    g.add_edge("detect_anomalies", "stage3")
    g.add_conditional_edges("stage3", route_stage3, ["analyze", "compliance", "payments", "validate"])
    g.add_edge("analyze", "validate")
    g.add_edge("compliance", "validate")
    g.add_edge("payments", "validate")
    g.add_edge("validate", "approval_gate")
    g.add_conditional_edges("approval_gate", route_approval, ["finalize", END])
    g.add_edge("finalize", END)
    return g.compile()


GRAPH = build_graph()
