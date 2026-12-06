import { ArrowRight, ChevronDown, ChevronRight, Download, FileDown, History, Play, RotateCw, SquareTerminal } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { AgentOutput, Figures } from "../components/AgentOutput";
import { ApprovalCard } from "../components/ApprovalCard";
import { AgentAvatar, agentName } from "../components/agents";
import { Badge, Button, Card, EmptyState, ErrorBox, Notice, PageHeader, Spinner, StatusBadge } from "../components/ui";
import { api, fetchFile } from "../lib/api";
import { useApi } from "../lib/hooks";
import { dateTime, humanize } from "../lib/format";
import type { Execution, Task, Workflow } from "../lib/types";

const EXAMPLES = [
  "Process today's invoices, categorize all expenses, identify possible duplicates and prepare my financial summary.",
  "Process all uploaded invoices.",
  "Generate my November financial report.",
  "Find possible duplicate invoices.",
  "Show my highest expense categories.",
  "Find overdue payments.",
  "Check which documents are missing.",
];
const ACTIVE = ["queued", "planning", "running", "finalizing"];
const STAGE_NAMES: Record<number, string> = { 1: "Extraction", 2: "Categorization and checks", 3: "Analysis, compliance and payments" };

function AgentTile({ task, execs, expanded, onToggle }: { task: Task; execs: Execution[]; expanded: boolean; onToggle: () => void }) {
  const last = execs[execs.length - 1];
  const done = execs.find((x) => x.status === "completed");
  const running = task.status === "running";
  return (
    <div className={`rounded-md border bg-white ${running ? "border-blue-300 ring-2 ring-blue-100" : task.status === "failed" ? "border-red-200" : "border-line"}`}>
      <button className="flex w-full items-start gap-3 p-3 text-left" onClick={onToggle} aria-expanded={expanded}>
        <AgentAvatar agentKey={task.agent_key} active={running} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-semibold">{task.title}</span>
            <StatusBadge status={task.status} />
          </div>
          <p className="mt-0.5 text-xs text-ink-muted">{task.objective}</p>
          <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-ink-faint">
            {last && <span>Engine: {last.engine}</span>}
            {execs.length > 0 && <span>Attempts: {execs.length}</span>}
            {done?.duration_ms != null && <span>{done.duration_ms} ms</span>}
            {task.depends_on.length > 0 && <span>After: {task.depends_on.map(agentName).join(", ")}</span>}
          </div>
        </div>
        {expanded ? <ChevronDown className="h-4 w-4 text-ink-muted" /> : <ChevronRight className="h-4 w-4 text-ink-muted" />}
      </button>
      {expanded && (
        <div className="border-t border-line p-3">
          {execs.filter((x) => x.status === "failed").map((x) => (
            <p key={x.id} className="mb-2 text-xs text-red-700">Attempt {x.attempt} failed: {x.error}</p>
          ))}
          {done ? (
            <>
              {done.input_summary.tools_used && (
                <p className="mb-2 text-[11px] text-ink-muted">Tools used: {(done.input_summary.tools_used as string[]).join(", ")}</p>
              )}
              <AgentOutput agent={task.agent_key} output={done.output} />
            </>
          ) : task.status === "pending" ? <p className="text-sm text-ink-muted">Waiting for earlier stages.</p>
            : task.status === "running" ? <Spinner label="Working" /> : null}
        </div>
      )}
    </div>
  );
}

function WorkflowView({ wf, reload }: { wf: Workflow; reload: () => void }) {
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const execs = wf.executions ?? [];
  const tasks = wf.tasks ?? [];
  const stages = [...new Set(tasks.map((t) => t.stage))].sort();
  const planExec = execs.find((x) => x.agent_key === "operations_manager" && x.input_summary.step === "plan");
  const consolidation = execs.find((x) => x.input_summary.step === "consolidate");
  const pending = (wf.approvals ?? []).filter((a) => a.status === "pending");
  const decided = (wf.approvals ?? []).filter((a) => a.status !== "pending");
  const toggle = (k: string) => setOpen((o) => ({ ...o, [k]: !o[k] }));
  const final = wf.result;

  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="text-xs font-medium text-ink-muted">Instruction</div>
            <p className="mt-0.5 text-sm font-medium">{wf.instruction}</p>
          </div>
          <StatusBadge status={wf.status} />
        </div>
        <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-muted">
          <span>Started {dateTime(wf.created_at)}</span>
          {wf.completed_at && <span>Completed {dateTime(wf.completed_at)}</span>}
          <span>Engine: {wf.engine_mode}</span>
          {wf.current_stage && ACTIVE.includes(wf.status) && <span>Current stage: {agentName(wf.current_stage) || humanize(wf.current_stage)}</span>}
        </div>
        {wf.engine_mode.startsWith("rule-based") && (
          <p className="mt-2 text-xs text-ink-faint">Demo mode: agents ran deterministic rule-based engines because no LLM API key is configured.</p>
        )}
      </Card>

      {wf.error && <ErrorBox message={wf.status === "failed" ? wf.error : `Completed with agent failures: ${wf.error}`} />}
      {wf.warnings.map((w) => <Notice key={w} tone="warn">{w}</Notice>)}

      <Card title="Execution plan" action={planExec && <Badge>{planExec.engine}</Badge>}>
        {!wf.plan ? <Spinner label="Operations Manager is planning" /> : (
          <div className="space-y-4">
            <div className="flex items-start gap-3">
              <AgentAvatar agentKey="operations_manager" />
              <div className="text-sm">
                <p className="font-medium">{wf.plan.intent_summary}</p>
                <ul className="mt-1 list-disc space-y-0.5 pl-5 text-xs text-ink-muted">
                  {wf.plan.reasoning.map((r) => <li key={r}>{r}</li>)}
                  {wf.plan.tasks.filter((t) => t.added_by_rule).map((t) => <li key={t.agent}>{agentName(t.agent)} added: {t.added_by_rule}</li>)}
                </ul>
              </div>
            </div>
            {!wf.plan.understood && (
              <Notice>The instruction did not map to a financial operation, so no agents were assigned. Try one of the example instructions.</Notice>
            )}
            {stages.map((s) => {
              const st = tasks.filter((t) => t.stage === s);
              return (
                <div key={s}>
                  <div className="mb-2 flex items-center gap-2 text-xs font-medium text-ink-muted">
                    <span className="rounded bg-navy-950 px-1.5 py-0.5 text-white">Stage {s}</span>
                    {STAGE_NAMES[s]}{st.length > 1 && <span className="text-ink-faint">(runs in parallel)</span>}
                  </div>
                  <div className={`grid gap-2 ${st.length > 1 ? "md:grid-cols-2" : ""}`}>
                    {st.map((t) => (
                      <AgentTile key={t.id} task={t} execs={execs.filter((x) => x.agent_key === t.agent_key)}
                        expanded={!!open[t.id]} onToggle={() => toggle(t.id)} />
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </Card>

      {wf.validation && (
        <Card title="Validation by the Operations Manager">
          <AgentOutput agent="operations_manager" output={wf.validation} />
        </Card>
      )}

      {pending.length > 0 && (
        <section aria-label="Approvals required">
          <h2 className="mb-2 text-sm font-semibold">Your approval is required ({pending.length})</h2>
          <p className="mb-3 text-sm text-ink-muted">The workflow is paused. The final report is produced after every request below is decided.</p>
          <div className="space-y-3">{pending.map((a) => <ApprovalCard key={a.id} approval={a} onDecided={reload} />)}</div>
        </section>
      )}

      {final && (
        <Card title="Final result" action={final.report_id && (
          <div className="flex gap-2">
            <Button size="sm" icon={<FileDown className="h-3.5 w-3.5" />} onClick={() => fetchFile(`/reports/${final.report_id}/pdf`, "finora-report.pdf")}>PDF</Button>
            <Button size="sm" icon={<Download className="h-3.5 w-3.5" />} onClick={() => fetchFile(`/reports/${final.report_id}/csv`, "finora-report.csv")}>CSV</Button>
          </div>
        )}>
          <div className="space-y-4">
            <ul className="list-disc space-y-1 pl-5 text-sm">{final.summary_lines.map((l) => <li key={l}>{l}</li>)}</ul>
            {final.financial_summary.invoice_count > 0 && (
              <>
                <div className="text-xs font-medium text-ink-muted">Verified figures after owner decisions</div>
                <Figures s={final.financial_summary} />
              </>
            )}
            {decided.length > 0 && (
              <div className="text-xs text-ink-muted">Decisions: {decided.map((a) => `${a.title} (${a.status})`).join("; ")}</div>
            )}
            {consolidation && <p className="text-[11px] text-ink-faint">Consolidated by Operations Manager in {consolidation.duration_ms} ms.</p>}
          </div>
        </Card>
      )}
    </div>
  );
}

export default function CommandCenter() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const nav = useNavigate();
  const [instruction, setInstruction] = useState(params.get("instruction") ?? "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [wf, setWf] = useState<Workflow | null>(null);
  const [wfError, setWfError] = useState<string | null>(null);
  const history = useApi<Workflow[]>("/workflows?limit=12");

  const loadWf = useCallback(async () => {
    if (!id) return null;
    try {
      const d = await api<Workflow>(`/workflows/${id}`);
      setWf(d);
      setWfError(null);
      return d;
    } catch (e) {
      setWfError((e as Error).message);
      return null;
    }
  }, [id]);

  // Poll the workflow while it is executing so agent status updates appear live.
  const [pollKey, setPollKey] = useState(0);
  useEffect(() => {
    if (!id) { setWf(null); return; }
    let timer: number | undefined;
    let stop = false;
    const tick = async () => {
      const d = await loadWf();
      if (stop) return;
      if (d && ACTIVE.includes(d.status)) timer = window.setTimeout(tick, 1000);
      else history.reload();
    };
    tick();
    return () => { stop = true; window.clearTimeout(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, loadWf, pollKey]);

  async function run(e?: FormEvent) {
    e?.preventDefault();
    const text = instruction.trim();
    if (text.length < 3) return setError("Enter an instruction of at least 3 characters.");
    setBusy(true);
    setError(null);
    try {
      const w = await api<Workflow>("/workflows", { method: "POST", json: { instruction: text } });
      setInstruction("");
      nav(`/app/command/${w.id}`);
      setPollKey((k) => k + 1);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader title="AI Command Center"
        description="Describe the work in plain language. The Operations Manager plans it, delegates to specialist agents and shows each step as it runs." />
      <div className="grid gap-5 lg:grid-cols-[1fr_280px]">
        <div className="min-w-0 space-y-4">
          <form onSubmit={run} className="card p-4">
            <label htmlFor="instr" className="label">Instruction</label>
            <textarea id="instr" rows={3} maxLength={1000} className="input resize-y" value={instruction}
              placeholder="For example: Process today's invoices, categorize all expenses, identify possible duplicates and prepare my financial summary."
              onChange={(e) => setInstruction(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) run(); }} />
            <div className="mt-2 flex flex-wrap gap-1.5">
              {EXAMPLES.map((x) => (
                <button type="button" key={x} onClick={() => setInstruction(x)}
                  className="rounded border border-line bg-canvas px-2 py-1 text-left text-xs text-ink-muted hover:border-navy-600/40 hover:text-ink">
                  {x.length > 60 ? `${x.slice(0, 58)}...` : x}
                </button>
              ))}
            </div>
            {error && <div className="mt-3"><ErrorBox message={error} /></div>}
            <div className="mt-3 flex items-center justify-between gap-3">
              <span className="hidden text-xs text-ink-faint sm:inline">Ctrl + Enter to run</span>
              <Button type="submit" variant="dark" loading={busy} icon={<Play className="h-4 w-4" />}>Run workflow</Button>
            </div>
          </form>

          {wfError && <ErrorBox message={wfError} onRetry={() => setPollKey((k) => k + 1)} />}
          {id && !wf && !wfError && <Spinner label="Loading workflow" />}
          {wf && <WorkflowView wf={wf} reload={() => setPollKey((k) => k + 1)} />}
          {!id && (
            <Card>
              <EmptyState icon={<SquareTerminal className="h-5 w-5" />} title="No workflow selected"
                body="Run an instruction above, or open a previous workflow from the history." />
            </Card>
          )}
        </div>

        <aside>
          <Card title={<span className="inline-flex items-center gap-1.5"><History className="h-4 w-4" /> History</span>}
            action={<button onClick={() => history.reload()} aria-label="Refresh history" className="text-ink-muted hover:text-ink"><RotateCw className="h-3.5 w-3.5" /></button>} padded={false}>
            {history.loading ? <div className="px-4"><Spinner /></div> : history.error ? <div className="p-3"><ErrorBox message={history.error} /></div> :
              !history.data?.length ? <p className="p-4 text-sm text-ink-muted">No workflows yet.</p> : (
                <ul>
                  {history.data.map((w) => (
                    <li key={w.id}>
                      <Link to={`/app/command/${w.id}`}
                        className={`block border-b border-line px-4 py-2.5 last:border-0 hover:bg-canvas ${w.id === id ? "bg-canvas" : ""}`}>
                        <p className="line-clamp-2 text-sm">{w.instruction}</p>
                        <div className="mt-1 flex items-center gap-2"><StatusBadge status={w.status} /><span className="text-[11px] text-ink-faint">{dateTime(w.created_at)}</span></div>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
          </Card>
          <Link to="/app/approvals" className="mt-3 flex items-center justify-between rounded-md border border-line bg-white px-4 py-2.5 text-sm hover:bg-canvas">
            Approval Center <ArrowRight className="h-4 w-4" />
          </Link>
        </aside>
      </div>
    </div>
  );
}
