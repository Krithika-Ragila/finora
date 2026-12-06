"""Specialist agents.

Each agent is a function ``(gateway, llm, state) -> (output_model, engine_label)``. Agents act
only through their ToolGateway. When ``llm`` is None the deterministic engine runs and the
execution is labelled ``rule-based``. When an LLM is configured its output is validated
against the deterministic result before use.
"""
from __future__ import annotations

import logging
import re
from datetime import date
from decimal import Decimal

from sqlalchemy import or_, select

from app.agents.llm import LLMClient, LLMError
from app.agents.schemas import (
    AnomalyFinding, AnomalyOutput, CategorizedExpense, ComplianceOutput, ExpenseManagerOutput,
    ExtractedInvoiceResult, FinancialAnalystOutput, Insight, InvoiceIntelligenceOutput, LLMCategory, LLMDraft,
    LLMExplanation, LLMInsights, LLMInvoiceExtraction, PaymentTrackingOutput, ReminderDraft,
)
from app.agents.tools import ToolGateway
from app.models import AnomalyReport, Business
from app.services.anomalies import Finding, compare_pair, unusual_amount
from app.services.categorization import CATEGORIES, categorize
from app.services.finance import d2s
from app.services.invoice_parser import InvoiceFields, money, parse_date, parse_invoice_text, validate_fields
from app.services.pdf_extraction import ExtractionError

log = logging.getLogger("finora.agents")
RULE = "rule-based"


def _engine(llm: LLMClient | None, used_llm: bool) -> str:
    return f"{llm.engine_label}+rules" if (llm and used_llm) else RULE


# =========================================================== Invoice Intelligence
def _grounded(value: str | None, text: str) -> bool:
    if not value:
        return False
    norm = lambda s: re.sub(r"[\s,]", "", s.lower())  # noqa: E731
    return norm(str(value)) in norm(text)


def _merge_llm_extraction(fields: InvoiceFields, llm_out: LLMInvoiceExtraction, text: str) -> list[str]:
    """Fill gaps from the LLM only when the value is literally present in the document."""
    uncertain: list[str] = []
    for name in ["invoice_number", "vendor_name", "vendor_gstin"]:
        lv = getattr(llm_out, name)
        rv = getattr(fields, name)
        if rv is None and lv and _grounded(lv, text):
            setattr(fields, name, lv.strip())
            fields.field_confidence[name] = 0.75
        elif rv and lv and lv.strip().lower() != rv.strip().lower():
            fields.field_confidence[name] = min(fields.field_confidence.get(name, 0.95), 0.5)
            uncertain.append(name)
    for name in ["taxable_amount", "cgst_amount", "sgst_amount", "igst_amount", "total_amount"]:
        lv, rv = money(getattr(llm_out, name)), getattr(fields, name)
        if rv is None and lv is not None and (_grounded(f"{lv:,.2f}", text) or _grounded(str(lv), text)):
            setattr(fields, name, lv)
            fields.field_confidence[name] = 0.75
        elif rv is not None and lv is not None and lv != rv:
            fields.field_confidence[name] = 0.5
            uncertain.append(name)
    for name in ["invoice_date", "due_date"]:
        lv = parse_date(getattr(llm_out, name))
        if getattr(fields, name) is None and lv is not None:
            setattr(fields, name, lv)
            fields.field_confidence[name] = 0.6  # date formats differ, so grounding is approximate
    if fields.gst_amount is None and any(getattr(fields, n) for n in ("cgst_amount", "sgst_amount", "igst_amount")):
        fields.gst_amount = sum((getattr(fields, n) or Decimal("0") for n in ("cgst_amount", "sgst_amount", "igst_amount")), Decimal("0.00"))
    return uncertain


def invoice_intelligence(gw: ToolGateway, llm: LLMClient | None, state: dict):
    docs = gw.call("documents.list_pending", document_ids=state.get("document_ids") or None)
    out = InvoiceIntelligenceOutput(documents_in_scope=len(docs))
    used_llm = False
    for doc in docs:
        try:
            ext = gw.call("documents.extract_text", document_id=doc.id)
        except ExtractionError as exc:
            doc.status, doc.error_message = "failed", str(exc)
            gw.db.commit()
            out.failed.append({"document_id": doc.id, "filename": doc.original_filename, "error": str(exc)})
            continue
        fields = parse_invoice_text(ext.text)
        uncertain = [k for k, v in fields.field_confidence.items() if v < 0.6]
        if llm:
            try:
                llm_out = llm.structured(
                    "Extract invoice fields from the document. Use null for anything not printed in the document.",
                    f"<document>\n{ext.text[:12000]}\n</document>", LLMInvoiceExtraction)
                uncertain += _merge_llm_extraction(fields, llm_out, ext.text)
                used_llm = True
                fields = validate_fields(fields)
            except LLMError as exc:
                log.warning("LLM extraction failed, rule-based result kept: %s", exc)
        inv = gw.call("invoices.save_extraction", document_id=doc.id, fields=fields,
                      engine=_engine(llm, used_llm))
        res = ExtractedInvoiceResult(
            document_id=doc.id, filename=doc.original_filename, invoice_id=inv.id,
            invoice_number=inv.invoice_number, vendor_name=inv.vendor_name, total_amount=d2s(inv.total_amount),
            direction=inv.direction, missing_fields=fields.missing_fields, validation_issues=fields.validation_issues,
            uncertain_fields=sorted(set(uncertain)), needs_review=fields.needs_review(),
            extraction_method=ext.method, security_flags=ext.security_flags,
        )
        if res.needs_review or ext.security_flags:
            problems = list(fields.validation_issues)
            if fields.missing_fields:
                problems.append(f"Missing: {', '.join(fields.missing_fields)}")
            if ext.security_flags:
                problems = problems + ["Document contains instruction-like text, which was ignored."]
            critical_missing = [f for f in ["invoice_number", "vendor_name", "invoice_date", "total_amount"] if f in fields.missing_fields]
            if fields.validation_issues or critical_missing or res.uncertain_fields or ext.security_flags:
                req = gw.call("approvals.request", action_type="verify_extraction",
                              title=f"Verify extracted data for {doc.original_filename}",
                              reason="; ".join(problems) or "Some fields have low extraction confidence.",
                              risk_explanation="Unverified figures could misstate expenses or tax. Approve if the "
                                               "extracted values match the document, or reject and correct them.",
                              invoice_id=inv.id, document_id=doc.id,
                              payload={"uncertain_fields": res.uncertain_fields, "missing_fields": fields.missing_fields})
                res.approval_id = req.id
        out.processed.append(res)
        out.invoice_ids.append(inv.id)
    return out, _engine(llm, used_llm)


# =========================================================== Expense Manager
def expense_manager(gw: ToolGateway, llm: LLMClient | None, state: dict):
    scope = state.get("new_invoice_ids")
    invoices = gw.call("invoices.list", invoice_ids=scope, without_expense=scope is None)
    out = ExpenseManagerOutput()
    used_llm = False
    for inv in invoices:
        if inv.total_amount is None:
            out.skipped.append({"invoice_id": inv.id, "reason": "Total amount missing; cannot record expense."})
            continue
        if inv.direction == "receivable":
            gw.call("expenses.record", invoice_id=inv.id, category="other", confidence=1.0,
                    rationale="Sales invoice issued by this business", engine=RULE)
            out.income_recorded.append(inv.id)
            continue
        texts = [inv.vendor_name or ""] + [it.description for it in inv.items]
        rule = categorize(texts)
        category, confidence, rationale = rule.category, rule.confidence, rule.rationale
        if llm:
            try:
                ans = llm.structured(
                    "Classify this business expense into exactly one category key and explain briefly.",
                    f"<data>Vendor: {inv.vendor_name}\nLine items: {'; '.join(t for t in texts[1:])}\n"
                    f"Categories: {', '.join(CATEGORIES)}</data>", LLMCategory)
                used_llm = True
                if ans.category == rule.category:
                    confidence = max(confidence, min(ans.confidence, 0.98))
                    rationale = f"{rule.rationale} Model agreed: {ans.rationale}"
                elif rule.confidence >= 0.8:
                    confidence = 0.5
                    rationale = f"{rule.rationale} Model suggested {ans.category}: {ans.rationale}. Disagreement flagged."
                else:
                    category, confidence = ans.category, min(ans.confidence, 0.75)
                    rationale = f"Model classification: {ans.rationale} (keyword rules were inconclusive)."
            except LLMError as exc:
                log.warning("LLM categorization failed: %s", exc)
        gw.call("expenses.record", invoice_id=inv.id, category=category, confidence=confidence,
                rationale=rationale, engine=_engine(llm, used_llm))
        item = CategorizedExpense(invoice_id=inv.id, vendor_name=inv.vendor_name, amount=d2s(inv.total_amount),
                                  category=category, confidence=round(confidence, 2), rationale=rationale,
                                  needs_review=confidence < 0.6)
        if item.needs_review:
            req = gw.call("approvals.request", action_type="confirm_category",
                          title=f"Confirm category for {inv.vendor_name or 'invoice'} ({d2s(inv.total_amount)})",
                          reason=rationale, invoice_id=inv.id, document_id=inv.document_id,
                          risk_explanation="An incorrect category distorts the expense breakdown. Approve the "
                                           "suggested category or choose another one.",
                          payload={"suggested_category": category, "categories": list(CATEGORIES)})
            item.approval_id = req.id
        out.categorized.append(item)
    return out, _engine(llm, used_llm)


# =========================================================== Anomaly Detection
def anomaly_detection(gw: ToolGateway, llm: LLMClient | None, state: dict):
    history = gw.call("invoices.history")
    scope_ids = set(state.get("new_invoice_ids") or [i.id for i in history])
    ordered = sorted(history, key=lambda i: (i.created_at, i.id))
    business = gw.db.get(Business, gw.business_id)
    threshold = money((business.settings or {}).get("large_transaction_threshold"))
    out = AnomalyOutput()
    used_llm = False

    def already_reported(a_id: str, b_id: str | None, kind: str) -> bool:
        q = select(AnomalyReport.id).where(AnomalyReport.business_id == gw.business_id,
                                           AnomalyReport.anomaly_type == kind)
        if b_id:
            q = q.where(or_((AnomalyReport.invoice_id == a_id) & (AnomalyReport.related_invoice_id == b_id),
                            (AnomalyReport.invoice_id == b_id) & (AnomalyReport.related_invoice_id == a_id)))
        else:
            q = q.where(AnomalyReport.invoice_id == a_id)
        return gw.db.scalars(q).first() is not None

    findings = []
    for idx, a in enumerate(ordered):
        if a.id not in scope_ids or a.duplicate_status == "confirmed":
            continue
        out.invoices_checked += 1
        for b in ordered[:idx]:
            if b.duplicate_status == "confirmed":
                continue
            out.pairs_compared += 1
            f = compare_pair(a, b)
            if f and not already_reported(a.id, b.id, f.anomaly_type):
                findings.append(f)
                break  # one finding per invoice: the earliest matching original
        u = unusual_amount(a, ordered, threshold)
        if u and not already_reported(a.id, None, u.anomaly_type):
            findings.append(u)
        if a.validation_issues and not already_reported(a.id, None, "inconsistent_totals"):
            findings.append(Finding("inconsistent_totals", "medium", a.id, None,
                                    "Extracted figures are internally inconsistent: " + " ".join(a.validation_issues), {}))
        if a.document is not None and a.document.security_flags and not already_reported(a.id, None, "suspicious_text"):
            findings.append(Finding("suspicious_text", "high", a.id, None,
                                    "The document contains text that looks like instructions to an AI system. It was "
                                    "ignored and treated purely as data. Verify the document's origin.",
                                    {"patterns": a.document.security_flags}))

    for f in findings:
        rep = gw.call("anomalies.record", anomaly_type=f.anomaly_type, severity=f.severity, invoice_id=f.invoice_id,
                      related_invoice_id=f.related_invoice_id, explanation=f.explanation, evidence=f.evidence)
        ai_text = None
        if llm and f.anomaly_type == "duplicate_suspected":
            try:
                ai_text = llm.structured(
                    "Explain this possible duplicate invoice finding to a business owner in two sentences. Do not "
                    "claim fraud; describe what matched and what to check.",
                    f"<data>{f.evidence}</data>", LLMExplanation).explanation
                used_llm = True
            except LLMError as exc:
                log.warning("LLM explanation failed: %s", exc)
        finding = AnomalyFinding(anomaly_id=rep.id, anomaly_type=f.anomaly_type, severity=f.severity, status=rep.status,
                                 invoice_id=f.invoice_id, related_invoice_id=f.related_invoice_id,
                                 explanation=f.explanation, ai_explanation=ai_text, evidence=f.evidence)
        if f.requires_approval:
            a = next(i for i in ordered if i.id == f.invoice_id)
            req = gw.call("approvals.request", action_type="confirm_duplicate",
                          title=f"Possible duplicate: {a.vendor_name} {a.invoice_number or ''} ({d2s(a.total_amount)})",
                          reason=f.explanation, invoice_id=f.invoice_id, document_id=a.document_id,
                          risk_explanation="Approving confirms the duplicate and excludes it from totals. Rejecting "
                                           "keeps both invoices in the ledger. Check with the vendor if unsure.",
                          payload={"related_invoice_id": f.related_invoice_id, "anomaly_id": rep.id,
                                   "evidence": f.evidence, "severity": f.severity})
            finding.approval_id = req.id
        out.findings.append(finding)
    return out, _engine(llm, used_llm)


# =========================================================== Financial Analyst
_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _norm_num(n: str) -> str:
    """Canonical form: drop thousands separators and trailing decimal zeros only."""
    n = n.replace(",", "")
    if "." in n:
        n = n.rstrip("0").rstrip(".")
    return n


def _facts_numbers(obj) -> set[str]:
    nums: set[str] = set()

    def walk(o):
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, (int, float, Decimal)) and not isinstance(o, bool):
            walk(str(o))
        elif isinstance(o, str):
            for m in _NUM.findall(o):
                n = m.replace(",", "")
                nums.add(_norm_num(n))
                if "." in n and set(n.split(".")[1]) <= {"0"}:
                    nums.add(n.split(".")[0])  # "41000.00" may be quoted as "41000"
    walk(obj)
    return nums


def grounded_insights(texts: list[str], facts: dict) -> tuple[list[str], int]:
    """Keep only insight sentences whose numbers all appear in the computed facts."""
    allowed = _facts_numbers(facts)
    kept, dropped = [], 0
    for t in texts:
        nums = [_norm_num(m) for m in _NUM.findall(t)]
        if all(n in allowed for n in nums):
            kept.append(t)
        else:
            dropped += 1
    return kept, dropped


def rule_insights(s: dict, outstanding: dict) -> list[str]:
    out = []
    if s["invoice_count"]:
        out.append(f"{s['invoice_count']} vendor invoices recorded with a submitted value of INR {s['submitted_invoice_value']}.")
    if s["suspected_duplicate_count"]:
        out.append(f"{s['suspected_duplicate_count']} invoice(s) worth INR {s['suspected_duplicate_value']} are suspected "
                   "duplicates awaiting owner confirmation.")
    if s["confirmed_duplicate_count"]:
        out.append(f"{s['confirmed_duplicate_count']} confirmed duplicate(s) worth INR {s['confirmed_duplicate_value']} were "
                   f"excluded, leaving a distinct invoice value of INR {s['distinct_invoice_value']}.")
    if s["category_breakdown"]:
        top = s["category_breakdown"][0]
        out.append(f"{top['label']} is the largest expense category at INR {top['amount']} ({top['share_pct']}% of categorized spend).")
    if s["top_vendors"]:
        v = s["top_vendors"][0]
        out.append(f"Highest spend is with {v['vendor']} at INR {v['amount']}.")
    od = [i for i in outstanding["items"] if i["status"] == "overdue"]
    if od:
        out.append(f"{len(od)} invoice(s) are past their due date, totalling INR "
                   f"{outstanding['totals']['overdue_payable']} payable and INR {outstanding['totals']['overdue_receivable']} receivable.")
    if s["total_income"] == "0.00":
        out.append("No income records exist for this period, so net position reflects expenses only.")
    prev = s.get("previous_period")
    if prev and not prev["has_data"]:
        out.append("No records exist for the previous period, so a period comparison is not available.")
    return out


def financial_analyst(gw: ToolGateway, llm: LLMClient | None, state: dict):
    period = state.get("period") or {}
    start = date.fromisoformat(period["start"]) if period.get("start") else None
    end = date.fromisoformat(period["end"]) if period.get("end") else None
    summary = gw.call("finance.summary", start=start, end=end)
    outstanding = gw.call("finance.outstanding")
    insights = [Insight(text=t, source="rule_observation") for t in rule_insights(summary, outstanding)]
    dropped = 0
    used_llm = False
    if llm and summary["transaction_count"]:
        try:
            facts = {"summary": summary, "outstanding_totals": outstanding["totals"]}
            ans = llm.structured(
                "Write up to four short, practical observations for a small-business owner based only on these "
                "computed figures. Quote numbers exactly as given. Do not calculate new numbers.",
                f"<data>{facts}</data>", LLMInsights)
            kept, dropped = grounded_insights(ans.insights, facts)
            insights += [Insight(text=t, source="ai_observation") for t in kept]
            used_llm = True
        except LLMError as exc:
            log.warning("LLM insights failed: %s", exc)
    return FinancialAnalystOutput(summary=summary, outstanding=outstanding, insights=insights,
                                  dropped_insights=dropped), _engine(llm, used_llm)


# =========================================================== Compliance Assistant
def compliance_assistant(gw: ToolGateway, llm: LLMClient | None, state: dict):
    checklist = gw.call("compliance.checklist", invoice_ids=state.get("new_invoice_ids") or None)
    deadlines = gw.call("compliance.deadlines")
    reminders = []
    for item in checklist["invoices"]:
        if item["missing"]:
            reminders.append(f"{item['vendor'] or 'Unknown vendor'} {item['invoice_number'] or ''}: missing "
                             f"{', '.join(item['missing'])}. Request the information from the vendor.")
    for d in checklist["failed_documents"]:
        reminders.append(f"{d['filename']} could not be processed: {d['error']}")
    if checklist["unprocessed_documents"]:
        reminders.append(f"{len(checklist['unprocessed_documents'])} uploaded document(s) are not processed yet.")
    for dl in deadlines:
        if dl["urgency"] == "due_soon":
            reminders.append(f"{dl['name']} is due on {dl['next_due']} ({dl['days_remaining']} day(s) remaining).")
    return ComplianceOutput(checklist=checklist, deadlines=deadlines, reminders=reminders,
                            disclaimer=checklist["disclaimer"]), RULE


# =========================================================== Payment Tracking
def payment_tracking(gw: ToolGateway, llm: LLMClient | None, state: dict):
    outstanding = gw.call("finance.outstanding")
    overdue = [i for i in outstanding["items"] if i["status"] == "overdue"]
    drafts: list[ReminderDraft] = []
    used_llm = False
    for item in overdue:
        if item["direction"] == "payable":
            drafts.append(ReminderDraft(
                invoice_id=item["invoice_id"], audience="owner", requires_approval=False,
                subject=f"Overdue payable: {item['party']} {item['invoice_number'] or ''}",
                body=f"Invoice {item['invoice_number'] or '(no number)'} from {item['party']} for INR {item['outstanding']} "
                     f"was due on {item['due_date']} and is {item['days_overdue']} day(s) overdue. Schedule payment "
                     "through your bank after verifying the invoice."))
            continue
        subject = f"Payment reminder: invoice {item['invoice_number'] or ''}"
        body = (f"Dear {item['party']},\n\nThis is a reminder that invoice {item['invoice_number'] or ''} for INR "
                f"{item['outstanding']} was due on {item['due_date']}. Please arrange payment at your earliest "
                "convenience, or let us know if it has already been paid.\n\nRegards")
        if llm:
            try:
                ans = llm.structured("Draft a short, polite payment reminder email. Use only the provided facts.",
                                     f"<data>{item}</data>", LLMDraft)
                if grounded_insights([ans.body], item)[1] == 0:
                    subject, body, used_llm = ans.subject, ans.body, True
            except LLMError as exc:
                log.warning("LLM draft failed: %s", exc)
        req = gw.call("approvals.request", action_type="approve_reminder",
                      title=f"Approve reminder to {item['party']} for INR {item['outstanding']}",
                      reason=f"Invoice is {item['days_overdue']} day(s) overdue.", invoice_id=item["invoice_id"],
                      risk_explanation="Customer communication needs owner approval. Finora does not send emails; "
                                       "approving marks the draft ready for you to send.",
                      payload={"subject": subject, "body": body})
        drafts.append(ReminderDraft(invoice_id=item["invoice_id"], audience="customer", subject=subject, body=body,
                                    requires_approval=True, approval_id=req.id))
    return PaymentTrackingOutput(outstanding=outstanding, overdue_count=len(overdue), drafts=drafts), _engine(llm, used_llm)


SPECIALIST_FUNCS = {
    "invoice_intelligence": invoice_intelligence,
    "expense_manager": expense_manager,
    "anomaly_detection": anomaly_detection,
    "financial_analyst": financial_analyst,
    "compliance_assistant": compliance_assistant,
    "payment_tracking": payment_tracking,
}
