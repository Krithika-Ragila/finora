import { Check, ExternalLink, X } from "lucide-react";
import { useState } from "react";
import { api, fetchFile } from "../lib/api";
import { date, dateTime, humanize, inr } from "../lib/format";
import type { Approval, Invoice } from "../lib/types";
import { AgentAvatar, agentName } from "./agents";
import { Badge, Button, ErrorBox, StatusBadge } from "./ui";

const CATEGORY_LABELS: Record<string, string> = {
  raw_materials: "Raw materials", packaging: "Packaging", transportation: "Transportation and logistics",
  salaries: "Salaries and wages", utilities: "Utilities", rent: "Rent", maintenance: "Repairs and maintenance",
  professional_services: "Professional services", office_supplies: "Office supplies", other: "Other",
};

const ACTION_LABEL: Record<string, string> = {
  confirm_duplicate: "Duplicate check", verify_extraction: "Extraction review",
  confirm_category: "Category review", approve_reminder: "Customer reminder",
};

function InvoiceMini({ inv, label }: { inv: Invoice; label: string }) {
  return (
    <div className="rounded-md border border-line bg-canvas p-3 text-xs">
      <div className="mb-1 font-medium text-ink-muted">{label}</div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5">
        <dt className="text-ink-muted">Vendor</dt><dd>{inv.vendor_name ?? "Not found"}</dd>
        <dt className="text-ink-muted">Invoice no.</dt><dd>{inv.invoice_number ?? "Not found"}</dd>
        <dt className="text-ink-muted">Date</dt><dd>{date(inv.invoice_date)}</dd>
        <dt className="text-ink-muted">Total</dt><dd className="tabular-nums">{inr(inv.total_amount)}</dd>
      </dl>
      {inv.document_id && (
        <button className="mt-2 inline-flex items-center gap-1 font-medium text-navy-700 underline"
          onClick={() => fetchFile(`/documents/${inv.document_id}/file`, "invoice.pdf", "open")}>
          Open document <ExternalLink className="h-3 w-3" aria-hidden />
        </button>
      )}
    </div>
  );
}

export function ApprovalCard({ approval, onDecided }: { approval: Approval; onDecided?: () => void }) {
  const [comment, setComment] = useState("");
  const [category, setCategory] = useState<string>(approval.payload?.suggested_category ?? "other");
  const [busy, setBusy] = useState<"approved" | "rejected" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const a = approval;
  const evidence = a.payload?.evidence as Record<string, unknown> | undefined;

  async function decide(decision: "approved" | "rejected") {
    setBusy(decision);
    setError(null);
    try {
      await api(`/approvals/${a.id}/decision`, {
        method: "POST",
        json: { decision, comment: comment || null, category: a.action_type === "confirm_category" ? category : null },
      });
      onDecided?.();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  return (
    <article className="card p-4">
      <div className="flex flex-wrap items-start gap-3">
        <AgentAvatar agentKey={a.requesting_agent} size="sm" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="navy">{ACTION_LABEL[a.action_type] ?? humanize(a.action_type)}</Badge>
            {a.payload?.severity && <Badge tone={a.payload.severity === "high" ? "red" : "amber"}>{humanize(a.payload.severity)} confidence</Badge>}
            <StatusBadge status={a.status} />
          </div>
          <h3 className="mt-1.5 text-sm font-semibold">{a.title}</h3>
          <p className="text-xs text-ink-muted">Requested by {agentName(a.requesting_agent)} on {dateTime(a.created_at)}
            {a.document_filename && <> for {a.document_filename}</>}</p>
        </div>
      </div>

      <div className="mt-3 grid gap-3 text-sm sm:grid-cols-2">
        <div><div className="label">Reason</div><p>{a.reason}</p></div>
        <div><div className="label">Risk if wrong</div><p className="text-ink-muted">{a.risk_explanation}</p></div>
      </div>

      {a.action_type === "confirm_duplicate" && (a.invoice || a.related_invoice) && (
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          {a.related_invoice && <InvoiceMini inv={a.related_invoice} label="Earlier invoice (kept)" />}
          {a.invoice && <InvoiceMini inv={a.invoice} label="Suspected duplicate (excluded if approved)" />}
        </div>
      )}
      {evidence && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {(["vendor_match", "invoice_number_match", "amount_match", "date_match", "identical_file"] as const).map((k) => (
            <Badge key={k} tone={evidence[k] ? "amber" : "neutral"}>{humanize(k.replace("_match", ""))}: {evidence[k] ? "match" : "differs"}</Badge>
          ))}
        </div>
      )}
      {a.action_type === "approve_reminder" && (
        <div className="mt-3 rounded-md border border-line bg-canvas p-3 text-sm">
          <div className="font-medium">{a.payload?.subject}</div>
          <pre className="mt-1 whitespace-pre-wrap font-sans text-ink-muted">{a.payload?.body}</pre>
        </div>
      )}
      {a.action_type === "verify_extraction" && a.document_id && (
        <button className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-navy-700 underline"
          onClick={() => fetchFile(`/documents/${a.document_id}/file`, "invoice.pdf", "open")}>
          Compare with the original document <ExternalLink className="h-3.5 w-3.5" aria-hidden />
        </button>
      )}

      {a.status === "pending" ? (
        <div className="mt-4 space-y-2 border-t border-line pt-3">
          {error && <ErrorBox message={error} />}
          {a.action_type === "confirm_category" && (
            <div>
              <label className="label" htmlFor={`cat-${a.id}`}>Category to apply on approval</label>
              <select id={`cat-${a.id}`} className="input" value={category} onChange={(e) => setCategory(e.target.value)}>
                {Object.entries(CATEGORY_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </div>
          )}
          <label className="label" htmlFor={`c-${a.id}`}>Comment (optional, stored with the decision)</label>
          <input id={`c-${a.id}`} className="input" maxLength={1000} value={comment} onChange={(e) => setComment(e.target.value)} />
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" icon={<Check className="h-4 w-4" />} loading={busy === "approved"} disabled={!!busy} onClick={() => decide("approved")}>Approve</Button>
            <Button variant="danger" icon={<X className="h-4 w-4" />} loading={busy === "rejected"} disabled={!!busy} onClick={() => decide("rejected")}>Reject</Button>
          </div>
        </div>
      ) : (
        a.decision && (
          <p className="mt-3 border-t border-line pt-3 text-xs text-ink-muted">
            {humanize(a.decision.decision)} on {dateTime(a.decision.created_at)}{a.decision.comment && <>: "{a.decision.comment}"</>}
          </p>
        )
      )}
    </article>
  );
}
