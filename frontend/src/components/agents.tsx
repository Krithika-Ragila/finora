import { ClipboardCheck, FileSearch, ShieldAlert, Tags, TrendingUp, Wallet, Workflow, type LucideIcon } from "lucide-react";

export const AGENT_META: Record<string, { name: string; role: string; icon: LucideIcon }> = {
  operations_manager: { name: "Operations Manager", role: "Plans, delegates, validates", icon: Workflow },
  invoice_intelligence: { name: "Invoice Intelligence", role: "Document extraction", icon: FileSearch },
  expense_manager: { name: "Expense Manager", role: "Categorization", icon: Tags },
  anomaly_detection: { name: "Anomaly Detection", role: "Duplicate and risk checks", icon: ShieldAlert },
  financial_analyst: { name: "Financial Analyst", role: "Summaries and insights", icon: TrendingUp },
  compliance_assistant: { name: "Compliance Assistant", role: "Documents and deadlines", icon: ClipboardCheck },
  payment_tracking: { name: "Payment Tracking", role: "Payables and receivables", icon: Wallet },
};

export function AgentAvatar({ agentKey, size = "md", active }: { agentKey: string; size?: "sm" | "md" | "lg"; active?: boolean }) {
  const meta = AGENT_META[agentKey];
  const Icon = meta?.icon ?? Workflow;
  const box = size === "sm" ? "h-7 w-7" : size === "lg" ? "h-11 w-11" : "h-9 w-9";
  const ic = size === "sm" ? "h-3.5 w-3.5" : size === "lg" ? "h-5 w-5" : "h-4 w-4";
  return (
    <span className={`inline-flex ${box} shrink-0 items-center justify-center rounded-md ${active ? "bg-mint-500 text-navy-950" : "bg-navy-950 text-mint-500"}`}>
      <Icon className={ic} aria-hidden />
    </span>
  );
}

export const agentName = (k: string) => AGENT_META[k]?.name ?? k;
