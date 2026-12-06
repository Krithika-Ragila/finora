export type Money = string | null;

export interface Business {
  id: string;
  name: string;
  industry: string | null;
  gstin: string | null;
  currency: string;
  is_demo: boolean;
  role: string | null;
  settings: {
    large_transaction_threshold: string | null;
    compliance_deadlines: Deadline[] | null;
    disabled_agents: string[];
  };
}

export interface Deadline {
  name: string;
  day_of_month: number;
  description?: string | null;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
}

export interface DocumentRow {
  id: string;
  filename: string;
  size_bytes: number;
  page_count: number | null;
  status: "uploaded" | "processing" | "processed" | "needs_review" | "failed";
  extraction_method: string | null;
  error_message: string | null;
  security_flags: string[];
  created_at: string;
  processed_at: string | null;
  invoice_id: string | null;
  extracted_text?: string | null;
}

export interface Invoice {
  id: string;
  document_id: string | null;
  direction: "payable" | "receivable";
  invoice_number: string | null;
  vendor_name: string | null;
  vendor_gstin: string | null;
  buyer_gstin: string | null;
  invoice_date: string | null;
  due_date: string | null;
  taxable_amount: Money;
  cgst_amount: Money;
  sgst_amount: Money;
  igst_amount: Money;
  gst_amount: Money;
  total_amount: Money;
  field_confidence: Record<string, number>;
  missing_fields: string[];
  validation_issues: string[];
  review_status: string;
  duplicate_status: "none" | "suspected" | "confirmed" | "not_duplicate";
  duplicate_of_id: string | null;
  payment_status: string;
  extraction_engine: string | null;
  created_at: string;
  items?: { description: string; hsn_code: string | null; quantity: string | null; unit_price: Money; amount: Money }[];
  payments?: { id: string; amount: Money; paid_on: string; method: string | null; reference: string | null }[];
  expense?: Expense | null;
}

export interface Expense {
  id: string;
  invoice_id: string | null;
  category: string;
  description: string;
  amount: Money;
  expense_date: string | null;
  confidence: number;
  rationale: string;
  categorized_by: string;
  needs_review: boolean;
  is_excluded: boolean;
  exclusion_reason: string | null;
}

export interface Task {
  id: string;
  agent_key: string;
  title: string;
  objective: string;
  stage: number;
  depends_on: string[];
  status: "pending" | "running" | "completed" | "failed" | "skipped";
}

export interface Execution {
  id: string;
  agent_key: string;
  status: "running" | "completed" | "failed";
  attempt: number;
  engine: string;
  input_summary: Record<string, unknown> & { tools_used?: string[]; step?: string };
  output: any;
  error: string | null;
  started_at: string;
  finished_at: string | null;
  duration_ms: number | null;
  task_id: string | null;
}

export interface Approval {
  id: string;
  workflow_id: string | null;
  requesting_agent: string;
  action_type: "confirm_duplicate" | "verify_extraction" | "confirm_category" | "approve_reminder";
  title: string;
  reason: string;
  risk_explanation: string;
  document_id: string | null;
  invoice_id: string | null;
  payload: any;
  status: "pending" | "approved" | "rejected";
  created_at: string;
  decided_at: string | null;
  decision: { decision: string; comment: string | null; decided_by: string | null; created_at: string } | null;
  invoice?: Invoice | null;
  related_invoice?: Invoice | null;
  document_filename?: string | null;
}

export interface Summary {
  period: { start: string | null; end: string | null };
  currency: string;
  total_income: string;
  total_expenses: string;
  net: string;
  invoice_count: number;
  submitted_invoice_value: string;
  confirmed_duplicate_value: string;
  suspected_duplicate_value: string;
  distinct_invoice_value: string;
  confirmed_duplicate_count: number;
  suspected_duplicate_count: number;
  category_breakdown: { category: string; label: string; amount: string; count: number; share_pct: string }[];
  monthly: { period: string; income: string; expense: string }[];
  weekly: { period: string; income: string; expense: string }[];
  top_vendors: { vendor: string; amount: string }[];
  transaction_count: number;
  previous_period?: { start: string; end: string; total_income: string; total_expenses: string; has_data: boolean };
}

export interface OutstandingItem {
  invoice_id: string;
  invoice_number: string | null;
  party: string | null;
  direction: string;
  total: string;
  paid: string;
  outstanding: string;
  due_date: string | null;
  days_overdue: number;
  status: "paid" | "overdue" | "due_soon" | "upcoming" | "no_due_date";
  duplicate_status: string;
}

export interface Outstanding {
  as_of: string;
  items: OutstandingItem[];
  totals: Record<string, string>;
}

export interface Workflow {
  id: string;
  instruction: string;
  status: "queued" | "planning" | "running" | "awaiting_approval" | "finalizing" | "completed" | "failed";
  current_stage: string | null;
  engine_mode: string;
  selected_agents: string[];
  warnings: string[];
  error: string | null;
  created_at: string;
  completed_at: string | null;
  report_id: string | null;
  plan?: {
    intent_summary: string;
    tasks: { agent: string; objective: string; stage: number; depends_on: string[]; added_by_rule: string | null }[];
    period_label: string | null;
    reasoning: string[];
    planner_engine: string;
    understood: boolean;
  } | null;
  result?: {
    summary_lines: string[];
    financial_summary: Summary;
    approvals: { id: string; title: string; status: string }[];
    report_id: string | null;
    errors: { agent: string; error: string }[];
  } | null;
  tasks?: Task[];
  executions?: Execution[];
  approvals?: Approval[];
  validation?: { checks: { name: string; passed: boolean; detail: string | null }[]; all_passed: boolean } | null;
}

export interface AuditEntry {
  id: string;
  event_type: string;
  actor: string;
  message: string;
  entity_type: string | null;
  entity_id: string | null;
  workflow_id: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface AgentInfo {
  key: string;
  name: string;
  title: string;
  description: string;
  responsibilities: string[];
  allowed_tools: string[];
  is_active: boolean;
  tasks_completed: number;
  tasks_failed: number;
  current_status: "working" | "idle";
  recent: { id: string; workflow_id: string; status: string; engine: string; started_at: string; duration_ms: number | null }[];
}

export interface ReportRow {
  id: string;
  title: string;
  workflow_id: string | null;
  period_start: string | null;
  period_end: string | null;
  created_at: string;
}

export interface SystemStatus {
  product: string;
  engine: { mode: "live" | "demo"; provider: string | null; model: string | null; label: string };
  max_upload_mb: number;
}
