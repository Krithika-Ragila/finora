import { useState } from "react";
import { humanize, inr } from "../lib/format";
import { Badge, StatusBadge } from "./ui";

/* Structured renderers for each agent's JSON output, with a raw JSON view. */

function Table({ head, rows }: { head: string[]; rows: React.ReactNode[][] }) {
  if (!rows.length) return <p className="text-sm text-ink-muted">No items.</p>;
  return (
    <div className="overflow-x-auto rounded-md border border-line">
      <table className="w-full min-w-[520px]">
        <thead><tr>{head.map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className="td">{c}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

export function Figures({ s }: { s: any }) {
  const items: [string, string, string?][] = [
    ["Submitted invoice value", s.submitted_invoice_value],
    ["Suspected duplicates", s.suspected_duplicate_value, "Not yet confirmed"],
    ["Confirmed duplicates", s.confirmed_duplicate_value, "Excluded from totals"],
    ["Distinct invoice value", s.distinct_invoice_value],
    ["Recorded expenses", s.total_expenses],
    ["Recorded income", s.total_income],
  ];
  return (
    <dl className="grid grid-cols-2 gap-2 sm:grid-cols-3">
      {items.map(([l, v, h]) => (
        <div key={l} className="rounded-md border border-line px-3 py-2">
          <dt className="text-xs text-ink-muted">{l}</dt>
          <dd className="font-display text-base font-bold tabular-nums">{inr(v)}</dd>
          {h && <dd className="text-[11px] text-ink-faint">{h}</dd>}
        </div>
      ))}
    </dl>
  );
}

function Body({ agent, o }: { agent: string; o: any }) {
  switch (agent) {
    case "operations_manager":
      if (o.checks) return (
        <ul className="space-y-1 text-sm">{o.checks.map((c: any) => (
          <li key={c.name} className="flex gap-2"><StatusBadge status={c.passed ? "completed" : "failed"} /> {c.name}{c.detail && <span className="text-ink-muted">({c.detail})</span>}</li>
        ))}</ul>
      );
      if (o.summary_lines) return <ul className="list-disc space-y-1 pl-5 text-sm">{o.summary_lines.map((l: string) => <li key={l}>{l}</li>)}</ul>;
      return <p className="text-sm">{o.intent_summary}</p>;
    case "invoice_intelligence":
      return (
        <div className="space-y-2">
          <Table head={["File", "Invoice no.", "Vendor", "Total", "Checks"]} rows={o.processed.map((p: any) => [
            p.filename, p.invoice_number ?? "Not found", p.vendor_name ?? "Not found",
            <span className="tabular-nums">{inr(p.total_amount)}</span>,
            <div className="flex flex-wrap gap-1">
              {p.needs_review ? <Badge tone="amber">Needs review</Badge> : <Badge tone="mint">Validated</Badge>}
              {p.missing_fields.map((m: string) => <Badge key={m}>Missing {humanize(m)}</Badge>)}
              {p.security_flags.length > 0 && <Badge tone="red">Instruction-like text</Badge>}
            </div>,
          ])} />
          {o.failed.map((f: any) => <p key={f.document_id} className="text-sm text-red-700">{f.filename}: {f.error}</p>)}
        </div>
      );
    case "expense_manager":
      return <Table head={["Vendor", "Amount", "Category", "Confidence", "Rationale"]} rows={o.categorized.map((c: any) => [
        c.vendor_name, <span className="tabular-nums">{inr(c.amount)}</span>, humanize(c.category),
        c.needs_review ? <Badge tone="amber">{Math.round(c.confidence * 100)}%: review</Badge> : `${Math.round(c.confidence * 100)}%`,
        <span className="text-xs text-ink-muted">{c.rationale}</span>,
      ])} />;
    case "anomaly_detection":
      return (
        <div className="space-y-2">
          <p className="text-xs text-ink-muted">{o.invoices_checked} invoice(s) checked, {o.pairs_compared} comparison(s). {o.note}</p>
          {o.findings.length === 0 ? <p className="text-sm">No new findings.</p> : o.findings.map((f: any) => (
            <div key={f.anomaly_id} className="rounded-md border border-line p-3 text-sm">
              <div className="flex flex-wrap gap-1.5"><Badge tone={f.severity === "high" ? "red" : "amber"}>{humanize(f.anomaly_type)}</Badge><Badge>{f.severity} severity</Badge><StatusBadge status={f.status} /></div>
              <p className="mt-1.5">{f.explanation}</p>
              {f.ai_explanation && <p className="mt-1 text-xs text-ink-muted">AI explanation: {f.ai_explanation}</p>}
            </div>
          ))}
        </div>
      );
    case "financial_analyst":
      return (
        <div className="space-y-3">
          <Figures s={o.summary} />
          <p className="text-xs text-ink-muted">Figures: {o.calculation_method}.</p>
          <ul className="space-y-1 text-sm">{o.insights.map((i: any) => (
            <li key={i.text} className="flex gap-2"><Badge tone={i.source === "ai_observation" ? "blue" : "neutral"}>{i.source === "ai_observation" ? "AI observation" : "Rule observation"}</Badge>{i.text}</li>
          ))}</ul>
          {o.dropped_insights > 0 && <p className="text-xs text-ink-muted">{o.dropped_insights} AI observation(s) were discarded because they quoted numbers not present in the verified figures.</p>}
        </div>
      );
    case "compliance_assistant":
      return (
        <div className="space-y-2 text-sm">
          {o.reminders.length ? <ul className="list-disc space-y-1 pl-5">{o.reminders.map((r: string) => <li key={r}>{r}</li>)}</ul> : <p>No missing information found.</p>}
          <p className="text-xs text-ink-muted">{o.disclaimer}</p>
        </div>
      );
    case "payment_tracking":
      return (
        <div className="space-y-2">
          <Table head={["Party", "Invoice no.", "Outstanding", "Due", "Status"]} rows={o.outstanding.items.filter((i: any) => i.status !== "paid").map((i: any) => [
            i.party, i.invoice_number, <span className="tabular-nums">{inr(i.outstanding)}</span>, i.due_date ?? "Not stated",
            <span className="flex gap-1"><StatusBadge status={i.status} />{i.days_overdue > 0 && <Badge>{i.days_overdue} days</Badge>}</span>,
          ])} />
          {o.drafts.map((d: any) => (
            <div key={d.invoice_id + d.subject} className="rounded-md border border-line bg-canvas p-3 text-sm">
              <div className="flex gap-2"><Badge tone={d.audience === "owner" ? "neutral" : "amber"}>{d.audience === "owner" ? "Owner reminder" : "Draft for approval"}</Badge><span className="font-medium">{d.subject}</span></div>
              <p className="mt-1 whitespace-pre-wrap text-ink-muted">{d.body}</p>
            </div>
          ))}
          <p className="text-xs text-ink-muted">{o.note}</p>
        </div>
      );
    default:
      return null;
  }
}

export function AgentOutput({ agent, output }: { agent: string; output: any }) {
  const [raw, setRaw] = useState(false);
  if (!output) return <p className="text-sm text-ink-muted">No output.</p>;
  return (
    <div>
      {raw ? <pre className="max-h-96 overflow-auto rounded-md bg-navy-950 p-3 text-xs text-mint-100">{JSON.stringify(output, null, 2)}</pre> : <Body agent={agent} o={output} />}
      <button className="mt-2 text-xs font-medium text-ink-muted underline" onClick={() => setRaw(!raw)}>{raw ? "Show formatted view" : "Show structured JSON"}</button>
    </div>
  );
}
