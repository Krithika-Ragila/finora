import { Link } from "react-router-dom";
import { AgentAvatar } from "../components/agents";
import { Badge, ErrorBox, PageHeader, Spinner, StatusBadge } from "../components/ui";
import { useApi } from "../lib/hooks";
import { dateTime } from "../lib/format";
import type { AgentInfo } from "../lib/types";

export default function Employees() {
  const { data, error, loading, reload } = useApi<AgentInfo[]>("/agents", {
    pollMs: 4000, pollWhile: (d) => d.some((a) => a.current_status === "working"),
  });
  if (loading) return <Spinner />;
  if (error || !data) return <ErrorBox message={error ?? "Could not load agents"} onRetry={reload} />;

  return (
    <div>
      <PageHeader title="AI Employees"
        description="Each specialist has one responsibility, a typed input and output, and access only to the tools listed. Activity counts are for this business." />
      <div className="grid gap-4 md:grid-cols-2">
        {data.map((a) => (
          <article key={a.key} className={`card flex flex-col ${a.is_active ? "" : "opacity-70"}`}>
            <header className="flex items-start gap-3 border-b border-line p-4">
              <AgentAvatar agentKey={a.key} size="lg" active={a.current_status === "working"} />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-base font-bold">{a.name}</h2>
                  {a.is_active ? <Badge tone="mint">Active</Badge> : <Badge>Inactive</Badge>}
                  {a.current_status === "working" ? <StatusBadge status="running" /> : <Badge>Idle</Badge>}
                </div>
                <p className="text-xs font-medium text-ink-muted">{a.title}</p>
              </div>
              <div className="text-right">
                <div className="font-display text-xl font-bold tabular-nums">{a.tasks_completed}</div>
                <div className="text-[11px] text-ink-muted">tasks completed</div>
                {a.tasks_failed > 0 && <div className="text-[11px] text-red-700">{a.tasks_failed} failed attempts</div>}
              </div>
            </header>
            <div className="flex-1 space-y-3 p-4 text-sm">
              <p className="text-ink-muted">{a.description}</p>
              <div>
                <div className="label">Responsibilities</div>
                <ul className="list-disc space-y-0.5 pl-5">{a.responsibilities.map((r) => <li key={r}>{r}</li>)}</ul>
              </div>
              <div>
                <div className="label">Permitted tools</div>
                <div className="flex flex-wrap gap-1">{a.allowed_tools.map((t) => <code key={t} className="rounded bg-canvas px-1.5 py-0.5 text-[11px] text-ink-muted">{t}</code>)}</div>
              </div>
              <div>
                <div className="label">Recent activity</div>
                {a.recent.length === 0 ? <p className="text-xs text-ink-faint">No executions yet.</p> : (
                  <ul className="space-y-1">{a.recent.map((r) => (
                    <li key={r.id} className="flex items-center gap-2 text-xs">
                      <StatusBadge status={r.status} />
                      <Link to={`/app/command/${r.workflow_id}`} className="underline">{dateTime(r.started_at)}</Link>
                      <span className="text-ink-faint">{r.engine}{r.duration_ms != null && `, ${r.duration_ms} ms`}</span>
                    </li>
                  ))}</ul>
                )}
              </div>
            </div>
          </article>
        ))}
      </div>
      <p className="mt-4 text-xs text-ink-muted">Agents can be deactivated in <Link to="/app/settings" className="underline">Settings</Link>. The Operations Manager is always active.</p>
    </div>
  );
}
