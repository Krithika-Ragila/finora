"""Catalog of Finora's AI employees and the tools each one may use."""
from __future__ import annotations

AGENT_SPECS: list[dict] = [
    {
        "key": "operations_manager",
        "name": "Operations Manager",
        "title": "Workflow coordination",
        "description": "Interprets the owner's instruction, plans the workflow, delegates to specialists, "
                       "validates their outputs and consolidates the final result.",
        "responsibilities": [
            "Interpret natural-language instructions", "Build a structured execution plan",
            "Select and delegate to specialist agents", "Validate agent outputs and handle failures",
            "Request human approval when required", "Consolidate the final report",
        ],
        "allowed_tools": ["documents.list_pending", "finance.summary", "reports.create", "approvals.list_for_workflow"],
    },
    {
        "key": "invoice_intelligence",
        "name": "Invoice Intelligence",
        "title": "Document extraction",
        "description": "Reads uploaded PDF invoices and extracts invoice fields, GST details and line items "
                       "into validated structured records. Unreadable or missing fields are flagged, never guessed.",
        "responsibilities": [
            "Extract invoice number, vendor, dates and amounts", "Extract GST breakdown and line items",
            "Validate totals against line items and tax", "Flag missing or uncertain fields for review",
        ],
        "allowed_tools": ["documents.list_pending", "documents.extract_text", "invoices.save_extraction",
                          "approvals.request"],
    },
    {
        "key": "expense_manager",
        "name": "Expense Manager",
        "title": "Expense categorization",
        "description": "Categorizes invoice spend into business expense categories, records the ledger "
                       "entries and explains each decision.",
        "responsibilities": [
            "Categorize expenses (raw materials, packaging, transport and more)", "Record categorized transactions",
            "Explain categorization decisions", "Flag uncertain classifications for review",
        ],
        "allowed_tools": ["invoices.list", "expenses.record", "approvals.request"],
    },
    {
        "key": "anomaly_detection",
        "name": "Anomaly Detection",
        "title": "Duplicate and risk checks",
        "description": "Runs deterministic duplicate and consistency checks across invoices and explains "
                       "each finding. Suspected issues are escalated for human confirmation.",
        "responsibilities": [
            "Detect possible duplicate invoices", "Compare invoice numbers, vendors, dates and amounts",
            "Detect unusual transaction values", "Explain findings without asserting fraud",
        ],
        "allowed_tools": ["invoices.list", "invoices.history", "anomalies.record", "approvals.request"],
    },
    {
        "key": "financial_analyst",
        "name": "Financial Analyst",
        "title": "Financial summaries",
        "description": "Produces financial summaries, category breakdowns and trends from database "
                       "calculations, and writes plain-language observations about them.",
        "responsibilities": [
            "Calculate income and expenses from records", "Prepare weekly and monthly summaries",
            "Break down expenses by category", "Compare periods when data allows", "Write business insights",
        ],
        "allowed_tools": ["finance.summary", "finance.outstanding"],
    },
    {
        "key": "compliance_assistant",
        "name": "Compliance Assistant",
        "title": "Documents and deadlines",
        "description": "Maintains document checklists, finds incomplete invoice information and tracks "
                       "configured compliance deadlines. Provides reminders, not legal or tax advice.",
        "responsibilities": [
            "Check for missing documents and fields", "Maintain document checklists",
            "Track configured compliance deadlines", "Generate review reminders",
        ],
        "allowed_tools": ["compliance.checklist", "compliance.deadlines"],
    },
    {
        "key": "payment_tracking",
        "name": "Payment Tracking",
        "title": "Payables and receivables",
        "description": "Tracks invoice payment status, identifies overdue items and drafts reminders for "
                       "the owner to approve. It never initiates payments or moves money.",
        "responsibilities": [
            "Track payment status per invoice", "Identify overdue invoices from due dates",
            "Summarize outstanding amounts", "Draft reminders for owner approval",
        ],
        "allowed_tools": ["finance.outstanding", "approvals.request"],
    },
]

SPEC_BY_KEY = {s["key"]: s for s in AGENT_SPECS}
SPECIALISTS = [s["key"] for s in AGENT_SPECS if s["key"] != "operations_manager"]
