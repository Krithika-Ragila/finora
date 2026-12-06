import { Download, FileDown, FilePlus2, ScrollText } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Figures } from "../components/AgentOutput";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Modal, PageHeader, Spinner } from "../components/ui";
import { api, fetchFile } from "../lib/api";
import { useApi } from "../lib/hooks";
import { date, dateTime } from "../lib/format";
import type { ReportRow } from "../lib/types";

function ReportPreview({ id }: { id: string }) {
  const { data, error, loading } = useApi<ReportRow & { snapshot: any }>(`/reports/${id}`);
  if (loading) return <Spinner />;
  if (error || !data) return <ErrorBox message={error ?? "Not found"} />;
  const s = data.snapshot;
  const insights = s.agent_outputs?.financial_analyst?.insights ?? [];
  const anomalies = s.agent_outputs?.anomaly_detection?.findings ?? [];
  return (
    <div className="space-y-4 text-sm">
      <div>
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-ink-muted">Verified figures</h3>
        <Figures s={s.verified.summary} />
      </div>
      {anomalies.length > 0 && (
        <div>
          <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-muted">Detected anomalies</h3>
          <ul className="space-y-1">{anomalies.map((a: any, i: number) => <li key={i}><Badge>{a.status}</Badge> {a.explanation}</li>)}</ul>
        </div>
      )}
      <div>
        <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-muted">Observations (not verified figures)</h3>
        <ul className="space-y-1">{insights.map((i: any) => (
          <li key={i.text} className="flex gap-2"><Badge tone={i.source === "ai_observation" ? "blue" : "neutral"}>{i.source === "ai_observation" ? "AI" : "Rule"}</Badge>{i.text}</li>
        ))}</ul>
      </div>
      {s.instruction && <p className="text-xs text-ink-muted">Generated from the instruction: "{s.instruction}"</p>}
    </div>
  );
}

export default function Reports() {
  const { data, error, loading, reload } = useApi<ReportRow[]>("/reports");
  const [creating, setCreating] = useState(false);
  const [range, setRange] = useState({ period_start: "", period_end: "" });
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [preview, setPreview] = useState<ReportRow | null>(null);
  const [dlError, setDlError] = useState<string | null>(null);

  async function create(e: FormEvent) {
    e.preventDefault();
    if (range.period_start && range.period_end && range.period_end < range.period_start) return setFormError("End date must be after start date.");
    setBusy(true);
    setFormError(null);
    try {
      await api("/reports", { method: "POST", json: { period_start: range.period_start || null, period_end: range.period_end || null } });
      setCreating(false);
      reload();
    } catch (err) {
      setFormError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const dl = (r: ReportRow, kind: "pdf" | "csv") =>
    fetchFile(`/reports/${r.id}/${kind}`, `finora-${r.title.replace(/[^a-z0-9]+/gi, "-").toLowerCase()}.${kind}`).catch((e) => setDlError(e.message));

  return (
    <div>
      <PageHeader title="Reports"
        description="Reports separate verified figures from rule-based and AI-generated observations. They are snapshots taken when generated."
        actions={<Button variant="dark" icon={<FilePlus2 className="h-4 w-4" />} onClick={() => setCreating(true)}>Generate report</Button>} />
      {dlError && <div className="mb-3"><ErrorBox message={dlError} /></div>}
      {loading ? <Spinner /> : error ? <ErrorBox message={error} onRetry={reload} /> : !data?.length ? (
        <Card><EmptyState icon={<ScrollText className="h-5 w-5" />} title="No reports yet"
          body="Reports are created when a workflow finishes, or you can generate one from current records."
          action={<Link to="/app/command"><Button>Go to Command Center</Button></Link>} /></Card>
      ) : (
        <Card padded={false}>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px]">
              <thead><tr><th className="th">Report</th><th className="th">Period</th><th className="th">Created</th><th className="th">Source</th><th className="th text-right">Download</th></tr></thead>
              <tbody>{data.map((r) => (
                <tr key={r.id}>
                  <td className="td"><button className="font-medium hover:underline" onClick={() => setPreview(r)}>{r.title}</button></td>
                  <td className="td text-sm">{r.period_start || r.period_end ? `${date(r.period_start)} to ${date(r.period_end)}` : "All records"}</td>
                  <td className="td text-xs text-ink-muted">{dateTime(r.created_at)}</td>
                  <td className="td text-sm">{r.workflow_id ? <Link className="underline" to={`/app/command/${r.workflow_id}`}>Workflow</Link> : "Manual"}</td>
                  <td className="td"><div className="flex justify-end gap-2">
                    <Button size="sm" icon={<FileDown className="h-3.5 w-3.5" />} onClick={() => dl(r, "pdf")}>PDF</Button>
                    <Button size="sm" icon={<Download className="h-3.5 w-3.5" />} onClick={() => dl(r, "csv")}>CSV</Button>
                  </div></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </Card>
      )}

      <Modal open={creating} title="Generate report" onClose={() => setCreating(false)}>
        <form onSubmit={create} className="space-y-3">
          <p className="text-sm text-ink-muted">Leave dates empty to include all records. Figures are calculated directly; no agent workflow runs.</p>
          {formError && <ErrorBox message={formError} />}
          <div className="grid grid-cols-2 gap-3">
            <Field label="From" htmlFor="rs"><input id="rs" type="date" className="input" value={range.period_start} onChange={(e) => setRange({ ...range, period_start: e.target.value })} /></Field>
            <Field label="To" htmlFor="re"><input id="re" type="date" className="input" value={range.period_end} onChange={(e) => setRange({ ...range, period_end: e.target.value })} /></Field>
          </div>
          <div className="flex justify-end"><Button type="submit" variant="dark" loading={busy}>Generate</Button></div>
        </form>
      </Modal>
      <Modal open={!!preview} wide title={preview?.title ?? ""} onClose={() => setPreview(null)}>
        {preview && <ReportPreview id={preview.id} />}
      </Modal>
    </div>
  );
}
