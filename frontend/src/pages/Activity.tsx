import { Fragment, useState } from "react";
import { Link } from "react-router-dom";
import { agentName } from "../components/agents";
import { Badge, Button, Card, ErrorBox, PageHeader, Spinner } from "../components/ui";
import { useApi } from "../lib/hooks";
import { dateTime, humanize } from "../lib/format";
import type { AuditEntry } from "../lib/types";

const PAGE = 50;

function actorLabel(actor: string) {
  if (actor.startsWith("agent:")) return agentName(actor.slice(6));
  if (actor.startsWith("user:")) return "You / team member";
  return humanize(actor);
}

export default function Activity() {
  const [type, setType] = useState("");
  const [tools, setTools] = useState(false);
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState<string | null>(null);
  const qs = `?limit=${PAGE}&offset=${offset}&include_tool_calls=${tools}${type ? `&event_type=${type}` : ""}`;
  const { data, error, loading, reload } = useApi<{ total: number; items: AuditEntry[]; event_types: string[] }>(`/audit-logs${qs}`);

  return (
    <div>
      <PageHeader title="Activity and Audit Logs"
        description="Every workflow, agent assignment, tool call, permission check, approval and decision is recorded with a timestamp." />
      <div className="card mb-4 flex flex-wrap items-end gap-3 p-3">
        <div>
          <label className="label" htmlFor="et">Event type</label>
          <select id="et" className="input py-1.5" value={type} onChange={(e) => { setType(e.target.value); setOffset(0); }}>
            <option value="">All events</option>
            {data?.event_types.map((t) => <option key={t} value={t}>{humanize(t)}</option>)}
          </select>
        </div>
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input type="checkbox" checked={tools} onChange={(e) => { setTools(e.target.checked); setOffset(0); }} /> Include tool calls
        </label>
        <Button size="sm" className="mb-1" onClick={() => reload()}>Refresh</Button>
      </div>
      {loading ? <Spinner /> : error || !data ? <ErrorBox message={error ?? "Could not load logs"} onRetry={reload} /> : (
        <Card padded={false}>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px]">
              <thead><tr><th className="th">Time</th><th className="th">Event</th><th className="th">Actor</th><th className="th">Message</th><th className="th">References</th></tr></thead>
              <tbody>
                {data.items.map((a) => (
                  <Fragment key={a.id}>
                    <tr className="cursor-pointer hover:bg-canvas" onClick={() => setOpen(open === a.id ? null : a.id)}>
                      <td className="td whitespace-nowrap text-xs text-ink-muted">{dateTime(a.created_at)}</td>
                      <td className="td"><Badge tone={a.event_type.includes("fail") || a.event_type.includes("denied") ? "red" : a.event_type.includes("approval") ? "amber" : "neutral"}>{humanize(a.event_type)}</Badge></td>
                      <td className="td text-sm">{actorLabel(a.actor)}</td>
                      <td className="td">{a.message}</td>
                      <td className="td text-xs">
                        {a.workflow_id && <Link onClick={(e) => e.stopPropagation()} to={`/app/command/${a.workflow_id}`} className="underline">Workflow</Link>}
                        {a.entity_type && <div className="text-ink-faint">{humanize(a.entity_type)} {a.entity_id?.slice(0, 8)}</div>}
                      </td>
                    </tr>
                    {open === a.id && (
                      <tr><td colSpan={5} className="td bg-canvas">
                        <pre className="overflow-auto text-xs">{JSON.stringify({ id: a.id, actor: a.actor, entity_id: a.entity_id, workflow_id: a.workflow_id, details: a.details }, null, 2)}</pre>
                      </td></tr>
                    )}
                  </Fragment>
                ))}
                {!data.items.length && <tr><td className="td text-ink-muted" colSpan={5}>No events.</td></tr>}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between border-t border-line px-4 py-2 text-xs text-ink-muted">
            <span>{data.total === 0 ? "0" : `${offset + 1} to ${Math.min(offset + PAGE, data.total)}`} of {data.total}</span>
            <div className="flex gap-2">
              <Button size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Previous</Button>
              <Button size="sm" disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>Next</Button>
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}
