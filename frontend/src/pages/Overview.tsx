import { ArrowRight, FileUp, FlaskConical, SquareTerminal } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AgentAvatar, agentName } from "../components/agents";
import { CategoryBars, IncomeExpenseChart } from "../components/charts";
import { Button, Card, EmptyState, ErrorBox, PageHeader, Spinner, Stat, StatusBadge } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useApi } from "../lib/hooks";
import { dateTime, inr } from "../lib/format";
import type { AuditEntry, Summary, Workflow } from "../lib/types";

interface Dashboard {
  documents: { total: number; by_status: Record<string, number> };
  invoices_processed: number;
  pending_approvals: number;
  suspected_duplicates: number;
  confirmed_duplicates: number;
  summary: Summary;
  outstanding: { totals: Record<string, string>; overdue_count: number; open_count: number };
  recent_activity: AuditEntry[];
  recent_workflows: Workflow[];
}

export function useDemoWorkspace() {
  const { refresh, switchBusiness } = useAuth();
  const nav = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const create = async () => {
    setBusy(true);
    setError(null);
    try {
      const b = await api<{ id: string }>("/demo/workspace", { method: "POST" });
      await refresh();
      switchBusiness(b.id);
      nav("/app/command?instruction=" + encodeURIComponent(
        "Process today's invoices, categorize all expenses, identify possible duplicates and prepare my financial summary."));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return { create, busy, error };
}

export default function Overview() {
  const { business } = useAuth();
  const { data, error, loading, reload } = useApi<Dashboard>("/dashboard");
  const demo = useDemoWorkspace();

  if (loading) return <Spinner />;
  if (error || !data) return <ErrorBox message={error ?? "Could not load dashboard"} onRetry={reload} />;
  const s = data.summary;
  const empty = data.documents.total === 0 && s.transaction_count === 0;

  return (
    <div>
      <PageHeader title="Overview" description={`Financial operations for ${business?.name}. All figures are calculated from your recorded data.`}
        actions={<Link to="/app/command"><Button variant="dark" icon={<SquareTerminal className="h-4 w-4" />}>New instruction</Button></Link>} />

      {empty ? (
        <Card>
          <EmptyState icon={<FileUp className="h-5 w-5" />} title="No records yet"
            body="Upload PDF invoices to start, or open the demo workspace to see five sample invoices processed by the AI team."
            action={
              <div className="flex flex-wrap justify-center gap-2">
                <Link to="/app/documents"><Button variant="dark" icon={<FileUp className="h-4 w-4" />}>Upload invoices</Button></Link>
                {!business?.is_demo && <Button icon={<FlaskConical className="h-4 w-4" />} loading={demo.busy} onClick={demo.create}>Open demo workspace</Button>}
              </div>
            } />
          {demo.error && <div className="px-4 pb-4"><ErrorBox message={demo.error} /></div>}
        </Card>
      ) : (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
            <Stat label="Invoices processed" value={data.invoices_processed} hint={`${data.documents.total} document(s) uploaded`} />
            <Stat label="Recorded expenses" value={inr(s.total_expenses)} hint="Excludes confirmed duplicates" />
            <Stat label="Recorded income" value={inr(s.total_income)} />
            <Stat label="Pending approvals" value={data.pending_approvals} tone={data.pending_approvals ? "amber" : undefined}
              hint={<Link to="/app/approvals" className="underline">Review</Link>} />
            <Stat label="Possible duplicates" value={data.suspected_duplicates} tone={data.suspected_duplicates ? "amber" : undefined}
              hint={`${data.confirmed_duplicates} confirmed`} />
            <Stat label="Outstanding payables" value={inr(data.outstanding.totals.payable)}
              tone={data.outstanding.overdue_count ? "red" : undefined} hint={`${data.outstanding.overdue_count} overdue`} />
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <Card>{s.category_breakdown.length ? <CategoryBars rows={s.category_breakdown} /> : <p className="text-sm text-ink-muted">No categorized expenses yet.</p>}</Card>
            <Card>{s.monthly.length ? <IncomeExpenseChart rows={s.monthly} title="Monthly income and expenses" /> : <p className="text-sm text-ink-muted">No transactions yet.</p>}</Card>
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <Card title="Recent agent activity" action={<Link to="/app/activity" className="text-xs underline">All logs</Link>} padded={false}>
              {data.recent_activity.length === 0 ? <p className="p-4 text-sm text-ink-muted">No agent activity yet.</p> : (
                <ul>{data.recent_activity.map((a) => {
                  const key = a.actor.replace("agent:", "");
                  return (
                    <li key={a.id} className="flex items-start gap-3 border-b border-line px-4 py-2.5 last:border-0">
                      <AgentAvatar agentKey={key} size="sm" />
                      <div className="min-w-0 flex-1">
                        <p className="text-sm"><span className="font-medium">{agentName(key)}</span>: {a.message}</p>
                        <p className="text-[11px] text-ink-faint">{dateTime(a.created_at)}</p>
                      </div>
                    </li>
                  );
                })}</ul>
              )}
            </Card>
            <Card title="Recent workflows" action={<Link to="/app/command" className="text-xs underline">Command Center</Link>} padded={false}>
              {data.recent_workflows.length === 0 ? <p className="p-4 text-sm text-ink-muted">No workflows yet.</p> : (
                <ul>{data.recent_workflows.map((w) => (
                  <li key={w.id}>
                    <Link to={`/app/command/${w.id}`} className="flex items-center gap-3 border-b border-line px-4 py-2.5 last:border-0 hover:bg-canvas">
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm">{w.instruction}</p>
                        <p className="text-[11px] text-ink-faint">{dateTime(w.created_at)}</p>
                      </div>
                      <StatusBadge status={w.status} />
                      <ArrowRight className="h-4 w-4 text-ink-faint" />
                    </Link>
                  </li>
                ))}</ul>
              )}
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
