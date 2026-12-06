import { ExternalLink, FileText, Play, Trash2, Upload } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Modal, Notice, PageHeader, Spinner, StatusBadge } from "../components/ui";
import { api, fetchFile } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useApi } from "../lib/hooks";
import { bytes, date, dateTime, humanize, inr } from "../lib/format";
import type { DocumentRow, Invoice } from "../lib/types";

const EDITABLE: [keyof Invoice, string, "text" | "date" | "money"][] = [
  ["invoice_number", "Invoice number", "text"], ["vendor_name", "Vendor", "text"], ["vendor_gstin", "Vendor GSTIN", "text"],
  ["invoice_date", "Invoice date", "date"], ["due_date", "Due date", "date"], ["taxable_amount", "Taxable value", "money"],
  ["cgst_amount", "CGST", "money"], ["sgst_amount", "SGST", "money"], ["igst_amount", "IGST", "money"], ["total_amount", "Total", "money"],
];

function InvoiceEditor({ doc, onChanged, onClose }: { doc: DocumentRow; onChanged: () => void; onClose: () => void }) {
  const { business } = useAuth();
  const inv = useApi<Invoice>(doc.invoice_id ? `/invoices/${doc.invoice_id}` : null);
  const [form, setForm] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const canDelete = business?.role === "owner" || business?.role === "admin";

  const value = (k: string) => form[k] ?? ((inv.data?.[k as keyof Invoice] as string | null) ?? "");

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!inv.data) return;
    const changes: Record<string, string | null> = {};
    for (const [k, , type] of EDITABLE) {
      if (form[k] === undefined) continue;
      const v = form[k].trim();
      if (type === "money" && v && !/^\d+(\.\d{1,2})?$/.test(v)) return setError(`${humanize(k)} must be a number with up to 2 decimals.`);
      changes[k] = v === "" ? null : v;
    }
    if (!Object.keys(changes).length) return setError("No changes to save.");
    setBusy(true);
    setError(null);
    try {
      await api(`/invoices/${inv.data.id}`, { method: "PATCH", json: changes });
      setForm({});
      setSaved(true);
      await inv.reload();
      onChanged();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    try {
      await api(`/documents/${doc.id}`, { method: "DELETE" });
      onChanged();
      onClose();
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge status={doc.status} />
        {doc.extraction_method && <Badge>Read via {doc.extraction_method.toUpperCase()}</Badge>}
        {inv.data && <StatusBadge status={inv.data.duplicate_status === "none" ? inv.data.review_status : inv.data.duplicate_status} />}
        <Button size="sm" icon={<ExternalLink className="h-3.5 w-3.5" />} onClick={() => fetchFile(`/documents/${doc.id}/file`, doc.filename, "open")}>Open original</Button>
      </div>
      {doc.error_message && <ErrorBox message={doc.error_message} />}
      {doc.security_flags.length > 0 && <Notice tone="warn">This document contains instruction-like text. It was ignored and treated only as data. Confirm the document's origin.</Notice>}
      {!doc.invoice_id && !doc.error_message && <Notice>Not processed yet. Run "Process all uploaded invoices" in the Command Center.</Notice>}
      {inv.loading && doc.invoice_id && <Spinner />}
      {inv.data && (
        <form onSubmit={save} className="space-y-3">
          {inv.data.validation_issues.map((v) => <Notice key={v} tone="warn">{v}</Notice>)}
          {inv.data.missing_fields.length > 0 && <Notice>Not found in the document: {inv.data.missing_fields.map(humanize).join(", ")}. Values are never guessed.</Notice>}
          <div className="grid gap-3 sm:grid-cols-2">
            {EDITABLE.map(([k, label, type]) => {
              const conf = inv.data!.field_confidence[k as string];
              return (
                <Field key={k} label={`${label}${conf !== undefined ? ` (confidence ${Math.round(conf * 100)}%)` : ""}`} htmlFor={`f-${k}`}>
                  <input id={`f-${k}`} className={`input ${conf !== undefined && conf < 0.6 ? "border-amber-400" : ""}`}
                    type={type === "date" ? "date" : "text"} inputMode={type === "money" ? "decimal" : undefined}
                    value={value(k)} onChange={(e) => { setSaved(false); setForm({ ...form, [k]: e.target.value }); }} />
                </Field>
              );
            })}
          </div>
          {inv.data.items && inv.data.items.length > 0 && (
            <div className="overflow-x-auto rounded-md border border-line">
              <table className="w-full min-w-[480px]"><thead><tr><th className="th">Line item</th><th className="th">HSN</th><th className="th text-right">Qty</th><th className="th text-right">Rate</th><th className="th text-right">Amount</th></tr></thead>
                <tbody>{inv.data.items.map((it, i) => (
                  <tr key={i}><td className="td">{it.description}</td><td className="td">{it.hsn_code}</td><td className="td num">{it.quantity}</td><td className="td num">{inr(it.unit_price)}</td><td className="td num">{inr(it.amount)}</td></tr>
                ))}</tbody></table>
            </div>
          )}
          {inv.data.expense && <p className="text-xs text-ink-muted">Category: {humanize(inv.data.expense.category)}. {inv.data.expense.rationale}{inv.data.expense.is_excluded && ` Excluded from totals: ${inv.data.expense.exclusion_reason}.`}</p>}
          <p className="text-xs text-ink-faint">Extracted by {inv.data.extraction_engine}. Corrections are logged in the audit trail.</p>
          {error && <ErrorBox message={error} />}
          {saved && <Notice tone="success">Corrections saved. Ledger amounts were updated.</Notice>}
          <div className="flex flex-wrap justify-between gap-2">
            <Button type="submit" variant="dark" loading={busy}>Save corrections</Button>
            {canDelete && <Button type="button" variant="danger" icon={<Trash2 className="h-4 w-4" />} onClick={() => setConfirmDelete(true)}>Delete document</Button>}
          </div>
        </form>
      )}
      {!inv.data && canDelete && !inv.loading && (
        <Button variant="danger" icon={<Trash2 className="h-4 w-4" />} onClick={() => setConfirmDelete(true)}>Delete document</Button>
      )}
      {!inv.data && error && <ErrorBox message={error} />}
      <Modal open={confirmDelete} title="Delete document" onClose={() => setConfirmDelete(false)}>
        <p className="text-sm">Delete {doc.filename} and its extracted invoice, expense and ledger records? This cannot be undone.</p>
        <div className="mt-4 flex justify-end gap-2">
          <Button onClick={() => setConfirmDelete(false)}>Cancel</Button>
          <Button variant="danger" loading={busy} onClick={remove}>Delete</Button>
        </div>
      </Modal>
    </div>
  );
}

export default function Documents() {
  const { system } = useAuth();
  const nav = useNavigate();
  const docs = useApi<DocumentRow[]>("/documents");
  const invoices = useApi<Invoice[]>("/invoices");
  const input = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState<{ accepted: DocumentRow[]; rejected: { filename: string; error: string }[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<DocumentRow | null>(null);
  const [starting, setStarting] = useState(false);
  const byId = Object.fromEntries((invoices.data ?? []).map((i) => [i.id, i]));
  const pending = (docs.data ?? []).filter((d) => d.status === "uploaded" || d.status === "failed").length;
  const maxMb = system?.max_upload_mb ?? 10;

  async function upload(files: FileList | null) {
    if (!files?.length) return;
    const tooBig = [...files].find((f) => f.size > maxMb * 1024 * 1024);
    if (tooBig) return setError(`${tooBig.name} is larger than ${maxMb} MB.`);
    const fd = new FormData();
    [...files].forEach((f) => fd.append("files", f));
    setUploading(true);
    setError(null);
    try {
      setResult(await api("/documents", { method: "POST", body: fd }));
      docs.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setUploading(false);
      if (input.current) input.current.value = "";
    }
  }

  async function processAll() {
    setStarting(true);
    try {
      const w = await api<{ id: string }>("/workflows", { method: "POST", json: { instruction: "Process all uploaded invoices." } });
      nav(`/app/command/${w.id}`);
    } catch (e) {
      setError((e as Error).message);
      setStarting(false);
    }
  }

  return (
    <div>
      <PageHeader title="Documents" description={`Upload PDF invoices (up to ${maxMb} MB each). Originals are stored securely and only visible to your business.`}
        actions={<>
          <input ref={input} type="file" accept="application/pdf,.pdf" multiple className="hidden" onChange={(e) => upload(e.target.files)} />
          <Button icon={<Upload className="h-4 w-4" />} loading={uploading} onClick={() => input.current?.click()}>Upload PDFs</Button>
          <Button variant="dark" icon={<Play className="h-4 w-4" />} disabled={!pending} loading={starting} onClick={processAll}>
            Process {pending || ""} pending
          </Button>
        </>} />

      <div className="space-y-3">
        {error && <ErrorBox message={error} />}
        {result && (
          <Notice tone={result.rejected.length ? "warn" : "success"}>
            {result.accepted.length} file(s) uploaded.
            {result.rejected.map((r) => <div key={r.filename}>{r.filename}: {r.error}</div>)}
            {result.accepted.some((a: any) => a.identical_file_exists) && <div>One or more files are identical to documents already uploaded.</div>}
          </Notice>
        )}
        <Card padded={false}>
          {docs.loading ? <div className="px-4"><Spinner /></div> : docs.error ? <div className="p-4"><ErrorBox message={docs.error} onRetry={docs.reload} /></div> :
            !docs.data?.length ? (
              <EmptyState icon={<FileText className="h-5 w-5" />} title="No documents" body="Upload vendor invoices as PDF files to get started."
                action={<Button variant="dark" icon={<Upload className="h-4 w-4" />} onClick={() => input.current?.click()}>Upload PDFs</Button>} />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px]">
                  <thead><tr><th className="th">File</th><th className="th">Status</th><th className="th">Invoice no.</th><th className="th">Vendor</th><th className="th">Invoice date</th><th className="th text-right">Total</th><th className="th">Uploaded</th></tr></thead>
                  <tbody>{docs.data.map((d) => {
                    const inv = d.invoice_id ? byId[d.invoice_id] : undefined;
                    return (
                      <tr key={d.id} className="cursor-pointer hover:bg-canvas" onClick={() => setSelected(d)}>
                        <td className="td"><button className="text-left font-medium hover:underline">{d.filename}</button><div className="text-[11px] text-ink-faint">{bytes(d.size_bytes)}</div></td>
                        <td className="td"><div className="flex flex-col items-start gap-1"><StatusBadge status={d.status} />{inv && inv.duplicate_status !== "none" && <StatusBadge status={inv.duplicate_status} />}</div></td>
                        <td className="td">{inv?.invoice_number ?? ""}</td>
                        <td className="td">{inv?.vendor_name ?? ""}</td>
                        <td className="td">{inv ? date(inv.invoice_date) : ""}</td>
                        <td className="td num">{inv ? inr(inv.total_amount) : ""}</td>
                        <td className="td text-xs text-ink-muted">{dateTime(d.created_at)}</td>
                      </tr>
                    );
                  })}</tbody>
                </table>
              </div>
            )}
        </Card>
      </div>

      <Modal open={!!selected} wide title={selected?.filename ?? ""} onClose={() => setSelected(null)}>
        {selected && <InvoiceEditor key={selected.id} doc={selected} onClose={() => setSelected(null)} onChanged={() => { docs.reload(); invoices.reload(); }} />}
      </Modal>
    </div>
  );
}
