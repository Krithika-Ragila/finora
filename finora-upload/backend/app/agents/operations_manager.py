"""Operations Manager: plans workflows, validates specialist outputs and consolidates results."""
from __future__ import annotations

import calendar
import logging
import re
from datetime import date, datetime, timedelta, timezone

from app.agents.llm import LLMClient, LLMError
from app.agents.registry import SPEC_BY_KEY, SPECIALISTS
from app.agents.schemas import ExecutionPlan, LLMPlanProposal, PlanTask
from app.agents.specialists import rule_insights
from app.agents.tools import ToolGateway
from app.models import AnomalyReport, Business
from app.services import finance
from sqlalchemy import select

log = logging.getLogger("finora.ops")

STAGE = {
    "invoice_intelligence": 1,
    "expense_manager": 2, "anomaly_detection": 2,
    "financial_analyst": 3, "compliance_assistant": 3, "payment_tracking": 3,
}
DEPENDS = {
    "expense_manager": ["invoice_intelligence"], "anomaly_detection": ["invoice_intelligence"],
    "financial_analyst": ["expense_manager", "anomaly_detection"],
    "compliance_assistant": ["invoice_intelligence"], "payment_tracking": ["invoice_intelligence"],
}
OBJECTIVES = {
    "invoice_intelligence": "Extract and validate invoice fields from uploaded documents",
    "expense_manager": "Categorize invoice spend and record ledger entries",
    "anomaly_detection": "Check invoices for possible duplicates and inconsistencies",
    "financial_analyst": "Prepare the financial summary from verified records",
    "compliance_assistant": "Check for missing information and upcoming deadlines",
    "payment_tracking": "Identify outstanding and overdue invoices and draft reminders",
}
KEYWORDS = {
    "invoice_intelligence": [r"\bprocess", r"\bextract", r"\bupload", r"\bscan", r"\bread\b.*invoice", r"\bnew invoices?"],
    "expense_manager": [r"categor", r"\bexpense", r"\bspend", r"\bspending", r"highest", r"classif"],
    "anomaly_detection": [r"duplicat", r"anomal", r"unusual", r"suspicious", r"\bfraud", r"inconsisten", r"\bcheck\b.*invoice"],
    "financial_analyst": [r"\breport", r"summary", r"\bfinancial", r"\bincome", r"\btrend", r"\bcompare", r"profit",
                          r"\bhighest", r"breakdown", r"analy"],
    "compliance_assistant": [r"\bmissing", r"complian", r"checklist", r"deadline", r"\bgst\b", r"\bfiling", r"incomplete"],
    "payment_tracking": [r"overdue", r"\bpayment", r"outstanding", r"\bdue\b", r"remind", r"unpaid", r"receivable", r"payable"],
}
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})


def parse_period(text: str, today: date | None = None) -> tuple[date | None, date | None, str | None]:
    today = today or date.today()
    t = text.lower()
    if "this month" in t:
        s = today.replace(day=1)
        return s, today.replace(day=calendar.monthrange(today.year, today.month)[1]), "This month"
    if "last month" in t:
        e = today.replace(day=1) - timedelta(days=1)
        return e.replace(day=1), e, "Last month"
    if "this week" in t:
        s = today - timedelta(days=today.weekday())
        return s, s + timedelta(days=6), "This week"
    if "last week" in t:
        s = today - timedelta(days=today.weekday() + 7)
        return s, s + timedelta(days=6), "Last week"
    if "this year" in t:
        return date(today.year, 1, 1), date(today.year, 12, 31), str(today.year)
    m = re.search(r"\b(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\b(?:\s+(\d{4}))?", t)
    if m and not (m.group(1) == "may" and not m.group(2)):  # "may" is usually a verb
        month = MONTHS[m.group(1)]
        year = int(m.group(2)) if m.group(2) else (today.year if month <= today.month else today.year - 1)
        return (date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1]),
                f"{calendar.month_name[month]} {year}")
    return None, None, None


def rule_based_agents(instruction: str) -> list[str]:
    t = instruction.lower()
    return [a for a, pats in KEYWORDS.items() if any(re.search(p, t) for p in pats)]


def build_plan(gw: ToolGateway, llm: LLMClient | None, instruction: str) -> tuple[ExecutionPlan, str, list[str]]:
    warnings: list[str] = []
    reasoning: list[str] = []
    engine = "rule-based"
    agents = rule_based_agents(instruction)
    objectives: dict[str, str] = {}
    summary = None
    understood = True
    if llm:
        try:
            prop = llm.structured(
                "You are the Operations Manager of a financial operations team. Decide which specialist agents are "
                "needed for the owner's instruction. Agents: " + "; ".join(
                    f"{k}: {SPEC_BY_KEY[k]['description']}" for k in SPECIALISTS)
                + ". Set understood=false if the instruction is not a financial operations task.",
                f"<data>{instruction}</data>", LLMPlanProposal)
            agents, objectives, summary, understood = list(dict.fromkeys(prop.agents)), prop.objectives, prop.intent_summary, prop.understood
            engine = f"{llm.engine_label}+rules"
            reasoning.append("Agents proposed by the language model; dependencies enforced by planning rules.")
        except LLMError as exc:
            warnings.append(f"LLM planner unavailable ({exc}). Fallback: rule-based planner was used.")
            log.warning("planner fallback: %s", exc)
    else:
        reasoning.append("Agents selected by keyword rules (demo mode).")

    pending = gw.call("documents.list_pending")
    t = instruction.lower()
    mentions_docs = bool(re.search(r"invoice|document|upload|bill|process", t))
    downstream = {"expense_manager", "anomaly_detection", "financial_analyst", "compliance_assistant", "payment_tracking"}
    if pending and "invoice_intelligence" not in agents and mentions_docs and (set(agents) & downstream):
        agents.insert(0, "invoice_intelligence")
        reasoning.append(f"{len(pending)} uploaded document(s) are unprocessed, so Invoice Intelligence runs first.")
    elif pending and "invoice_intelligence" not in agents and agents:
        warnings.append(f"{len(pending)} uploaded document(s) are not processed yet; results exclude them.")
    added_by_rule: dict[str, str] = {}
    if "invoice_intelligence" in agents:
        if not pending:
            agents.remove("invoice_intelligence")
            warnings.append("No unprocessed documents were found, so invoice extraction was skipped.")
        else:
            for dep in ("expense_manager", "anomaly_detection"):
                if dep not in agents:
                    agents.append(dep)
                    added_by_rule[dep] = "New invoices are always categorized and duplicate-checked before use."
    disabled = set(((gw.db.get(Business, gw.business_id).settings) or {}).get("disabled_agents") or [])
    for a in [x for x in agents if x in disabled]:
        agents.remove(a)
        warnings.append(f"{SPEC_BY_KEY[a]['name']} is disabled in Settings, so its task was not run.")
    if not agents or not understood:
        understood = False
    start, end, label = parse_period(instruction)
    if label:
        reasoning.append(f"Reporting period detected: {label}.")

    selected = set(agents)
    tasks = [
        PlanTask(agent=a, objective=objectives.get(a) or OBJECTIVES[a], stage=STAGE[a],
                 depends_on=[d for d in DEPENDS.get(a, []) if d in selected], added_by_rule=added_by_rule.get(a))
        for a in sorted(selected, key=lambda k: (STAGE[k], SPECIALISTS.index(k)))
    ]
    plan = ExecutionPlan(
        intent_summary=summary or (
            "Run: " + ", ".join(SPEC_BY_KEY[x.agent]["name"] for x in tasks) if tasks else
            "The instruction did not map to any financial operation."),
        tasks=tasks, period_start=start, period_end=end, period_label=label, reasoning=reasoning,
        planner_engine=engine, understood=understood,
    )
    return plan, engine, warnings


def validate_outputs(gw: ToolGateway, state: dict) -> dict:
    """Deterministic cross-checks of specialist outputs."""
    outputs = state.get("outputs", {})
    checks = []
    for a in state.get("selected_agents", []):
        o = outputs.get(a)
        ok = bool(o) and o.get("_status") != "failed"
        checks.append({"name": f"{SPEC_BY_KEY[a]['name']} produced a valid output", "passed": ok,
                       "detail": None if ok else (o or {}).get("_error", "No output")})
    ii = outputs.get("invoice_intelligence")
    if ii and ii.get("_status") != "failed":
        n = len(ii["processed"]) + len(ii["failed"])
        checks.append({"name": "Every document in scope was processed or reported as failed",
                       "passed": n == ii["documents_in_scope"], "detail": f"{n} of {ii['documents_in_scope']}"})
    em = outputs.get("expense_manager")
    if em and ii and em.get("_status") != "failed" and ii.get("_status") != "failed":
        accounted = len(em["categorized"]) + len(em["income_recorded"]) + len(em["skipped"])
        checks.append({"name": "Every new invoice was categorized or explicitly skipped",
                       "passed": accounted == len(ii["invoice_ids"]), "detail": f"{accounted} of {len(ii['invoice_ids'])}"})
    fa = outputs.get("financial_analyst")
    if fa and fa.get("_status") != "failed":
        p = state.get("period") or {}
        s = date.fromisoformat(p["start"]) if p.get("start") else None
        e = date.fromisoformat(p["end"]) if p.get("end") else None
        again = finance.financial_summary(gw.db, gw.business_id, s, e)
        same = all(again[k] == fa["summary"][k] for k in ("total_income", "total_expenses", "submitted_invoice_value"))
        checks.append({"name": "Financial totals match an independent recalculation", "passed": same,
                       "detail": None if same else "Records changed during the workflow; final report recalculates."})
    return {"checks": checks, "all_passed": all(c["passed"] for c in checks)}


def consolidate(gw: ToolGateway, state: dict, created_by: str | None) -> dict:
    """Build the final result after all approvals are decided. All figures are recomputed."""
    outputs = state.get("outputs", {})
    p = state.get("period") or {}
    start = date.fromisoformat(p["start"]) if p.get("start") else None
    end = date.fromisoformat(p["end"]) if p.get("end") else None
    summary = gw.call("finance.summary", start=start, end=end)
    approvals = gw.call("approvals.list_for_workflow")
    decided = [{"id": a.id, "title": a.title, "action_type": a.action_type, "status": a.status,
                "requesting_agent": a.requesting_agent} for a in approvals]
    lines: list[str] = []
    ii = outputs.get("invoice_intelligence")
    if ii and ii.get("_status") != "failed":
        lines.append(f"Invoice Intelligence processed {len(ii['processed'])} document(s); {len(ii['failed'])} failed.")
    em = outputs.get("expense_manager")
    if em and em.get("_status") != "failed":
        lines.append(f"Expense Manager categorized {len(em['categorized'])} expense(s).")
    an = outputs.get("anomaly_detection")
    if an and an.get("_status") != "failed":
        lines.append(f"Anomaly Detection raised {len(an['findings'])} finding(s) after {an['pairs_compared']} comparison(s).")
    if "financial_analyst" in state.get("selected_agents", []) or summary["invoice_count"]:
        lines.append(f"Submitted invoice value INR {summary['submitted_invoice_value']}; confirmed duplicates INR "
                     f"{summary['confirmed_duplicate_value']}; distinct invoice value INR {summary['distinct_invoice_value']}.")
        if summary["suspected_duplicate_count"]:
            lines.append(f"{summary['suspected_duplicate_count']} invoice(s) remain suspected (not confirmed) duplicates.")
    pt = outputs.get("payment_tracking")
    if pt and pt.get("_status") != "failed":
        lines.append(f"Payment Tracking found {pt['overdue_count']} overdue invoice(s).")
    ca = outputs.get("compliance_assistant")
    if ca and ca.get("_status") != "failed":
        lines.append(f"Compliance Assistant found {ca['checklist']['incomplete_count']} invoice(s) with missing information.")
    approved = sum(1 for a in decided if a["status"] == "approved")
    rejected = sum(1 for a in decided if a["status"] == "rejected")
    if decided:
        lines.append(f"Owner decisions: {approved} approved, {rejected} rejected.")
    failed = [e for e in state.get("errors", [])]

    report_id = None
    financial = {"financial_analyst", "expense_manager", "anomaly_detection", "invoice_intelligence"}
    if set(state.get("selected_agents", [])) & financial:
        outstanding = finance.outstanding_payments(gw.db, gw.business_id)
        agent_outputs = {k: dict(v) for k, v in outputs.items()}
        # Refresh items whose meaning changed after owner decisions.
        if agent_outputs.get("anomaly_detection", {}).get("findings"):
            status = {r.id: r.status for r in gw.db.scalars(
                select(AnomalyReport).where(AnomalyReport.business_id == gw.business_id,
                                            AnomalyReport.workflow_id == gw.workflow_id)).all()}
            agent_outputs["anomaly_detection"]["findings"] = [
                {**f, "status": status.get(f["anomaly_id"], f["status"])}
                for f in agent_outputs["anomaly_detection"]["findings"]]
        fa = agent_outputs.get("financial_analyst")
        if fa and fa.get("_status") != "failed":
            ai = [i for i in fa.get("insights", []) if i["source"] == "ai_observation"]
            keys = ("total_income", "total_expenses", "distinct_invoice_value", "suspected_duplicate_value",
                    "confirmed_duplicate_value")
            if ai and any(fa.get("summary", {}).get(k) != summary.get(k) for k in keys):
                # AI text was written against pre-decision figures; it would now be misleading.
                lines.append(f"{len(ai)} AI observation(s) were written before owner decisions changed the figures "
                             "and were left out of the report.")
                ai = []
            fa["insights"] = [{"text": t, "source": "rule_observation"} for t in rule_insights(summary, outstanding)] + ai
            fa["summary"] = summary
        snapshot = {
            "instruction": state.get("instruction"),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "engine": state.get("engine"),
            "period_label": (state.get("plan") or {}).get("period_label") or "All records",
            "verified": {"summary": summary, "outstanding": outstanding},
            "agent_outputs": agent_outputs,
            "approvals": decided,
            "consolidated": lines,
        }
        label = snapshot["period_label"]
        rep = gw.call("reports.create", title=f"Financial summary: {label}", snapshot=snapshot,
                      start=start, end=end, created_by=created_by)
        report_id = rep.id
    return {"summary_lines": lines, "financial_summary": summary, "approvals": decided, "report_id": report_id,
            "errors": failed}
