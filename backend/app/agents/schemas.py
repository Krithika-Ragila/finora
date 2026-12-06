"""Typed inputs and outputs exchanged between agents through the shared workflow state."""
from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field

SpecialistKey = Literal[
    "invoice_intelligence", "expense_manager", "anomaly_detection", "financial_analyst",
    "compliance_assistant", "payment_tracking",
]
CategoryKey = Literal[
    "raw_materials", "packaging", "transportation", "salaries", "utilities", "rent", "maintenance",
    "professional_services", "office_supplies", "other",
]


# ------------------------------------------------------------------ Operations Manager
class PlanTask(BaseModel):
    agent: SpecialistKey
    objective: str
    stage: int = 1
    depends_on: list[str] = Field(default_factory=list)
    added_by_rule: str | None = None


class ExecutionPlan(BaseModel):
    intent_summary: str
    tasks: list[PlanTask]
    period_start: date | None = None
    period_end: date | None = None
    period_label: str | None = None
    reasoning: list[str] = Field(default_factory=list)
    planner_engine: str = "rule-based"
    understood: bool = True


class LLMPlanProposal(BaseModel):
    """What an LLM may propose. Dependencies, periods and stages are still enforced by code."""
    intent_summary: str
    agents: list[SpecialistKey]
    objectives: dict[str, str] = Field(default_factory=dict)
    understood: bool = True


# ------------------------------------------------------------------ Invoice Intelligence
class ExtractedInvoiceResult(BaseModel):
    document_id: str
    filename: str
    invoice_id: str | None = None
    invoice_number: str | None = None
    vendor_name: str | None = None
    total_amount: str | None = None
    direction: str | None = None
    missing_fields: list[str] = Field(default_factory=list)
    validation_issues: list[str] = Field(default_factory=list)
    uncertain_fields: list[str] = Field(default_factory=list)
    needs_review: bool = False
    extraction_method: str | None = None
    security_flags: list[str] = Field(default_factory=list)
    approval_id: str | None = None


class InvoiceIntelligenceOutput(BaseModel):
    processed: list[ExtractedInvoiceResult] = Field(default_factory=list)
    failed: list[dict[str, Any]] = Field(default_factory=list)
    invoice_ids: list[str] = Field(default_factory=list)
    documents_in_scope: int = 0


class LLMInvoiceExtraction(BaseModel):
    invoice_number: str | None = None
    vendor_name: str | None = None
    vendor_gstin: str | None = None
    invoice_date: str | None = Field(None, description="ISO date YYYY-MM-DD, only if printed")
    due_date: str | None = Field(None, description="ISO date YYYY-MM-DD, only if printed")
    taxable_amount: str | None = None
    cgst_amount: str | None = None
    sgst_amount: str | None = None
    igst_amount: str | None = None
    total_amount: str | None = None


# ------------------------------------------------------------------ Expense Manager
class CategorizedExpense(BaseModel):
    invoice_id: str
    vendor_name: str | None
    amount: str | None
    category: str
    confidence: float
    rationale: str
    needs_review: bool
    approval_id: str | None = None


class ExpenseManagerOutput(BaseModel):
    categorized: list[CategorizedExpense] = Field(default_factory=list)
    income_recorded: list[str] = Field(default_factory=list)
    skipped: list[dict[str, Any]] = Field(default_factory=list)


class LLMCategory(BaseModel):
    category: CategoryKey
    confidence: float = Field(ge=0, le=1)
    rationale: str


# ------------------------------------------------------------------ Anomaly Detection
class AnomalyFinding(BaseModel):
    anomaly_id: str
    anomaly_type: str
    severity: str
    status: str
    invoice_id: str | None
    related_invoice_id: str | None
    explanation: str
    ai_explanation: str | None = None
    evidence: dict[str, Any] = Field(default_factory=dict)
    approval_id: str | None = None


class AnomalyOutput(BaseModel):
    invoices_checked: int = 0
    pairs_compared: int = 0
    findings: list[AnomalyFinding] = Field(default_factory=list)
    note: str = "Findings are suspicions raised by deterministic rules. Nothing is classified as fraud."


class LLMExplanation(BaseModel):
    explanation: str


# ------------------------------------------------------------------ Financial Analyst
class Insight(BaseModel):
    text: str
    source: Literal["ai_observation", "rule_observation"]


class FinancialAnalystOutput(BaseModel):
    summary: dict[str, Any]
    outstanding: dict[str, Any]
    insights: list[Insight] = Field(default_factory=list)
    calculation_method: str = "Deterministic Decimal arithmetic over database records"
    dropped_insights: int = 0


class LLMInsights(BaseModel):
    insights: list[str] = Field(default_factory=list, max_length=6)


# ------------------------------------------------------------------ Compliance Assistant
class ComplianceOutput(BaseModel):
    checklist: dict[str, Any]
    deadlines: list[dict[str, Any]]
    reminders: list[str]
    disclaimer: str


# ------------------------------------------------------------------ Payment Tracking
class ReminderDraft(BaseModel):
    invoice_id: str
    audience: Literal["owner", "customer"]
    subject: str
    body: str
    requires_approval: bool
    approval_id: str | None = None


class PaymentTrackingOutput(BaseModel):
    outstanding: dict[str, Any]
    overdue_count: int
    drafts: list[ReminderDraft] = Field(default_factory=list)
    note: str = "Finora never initiates payments. Drafts are not sent automatically."


class LLMDraft(BaseModel):
    subject: str
    body: str
