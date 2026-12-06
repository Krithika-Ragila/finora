import { Plus, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { CategoryBars, IncomeExpenseChart } from "../components/charts";
import { Button, Card, ErrorBox, Field, Modal, Notice, PageHeader, Spinner, Stat, StatusBadge } from "../components/ui";
import { api } from "../lib/api";
import { useApi } from "../lib/hooks";
import { date, inr } from "../lib/format";
import type { Outstanding, Summary } from "../lib/types";

type Analytics = Summary & { invoice_review_status: Record<string, number>; document_status: Record<string, number>; outstanding: Outstanding };
interface Txn { id: string; txn_type: string; amount: string; txn_date: string; description: string; category: string | null; source: string; is_excluded: boolean }

const iso = (d: Date) => d.toISOString().slice(0, 10);
function preset(p: string): [string, string] {
  const t = new Date();
  if (p === "month") return [iso(new Date(t.getFullYear(), t.getMonth(), 1)), iso(new Date(t.getFullYear(), t.getMonth() + 1, 0))];
  if (p === "last") return [iso(new Date(t.getFullYear(), t.getMonth() - 1, 1)), iso(new Date(t.getFullYear(), t.getMonth(), 0))];
  if (p === "year") return [`${t.getFullYear()}-01-01`, `${t.getFullYear()}-12-31`];
  return ["", ""];
}

function TransactionForm({ onDone }: { onDone: () => void }) {
  const [f, setF] = useState({ txn_type: "income", amount: "", txn_date: iso(new Date()), description: "", category: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!/^\d+(\.\d{1,2})?$/.test(f.amount) || Number(f.amount) <= 0) return setError("Enter a positive amount with up to 2 decimals.");
    if (f.description.trim().length < 2) return setError("Enter a description.");
    setBusy(true);
    setError(null);
    try {
      await api("/transactions", { method: "POST", json: { ...f, category: f.category || null } });
      onDone();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit} className="space-y-3">
      {error && <ErrorBox message={error} />}
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Type" htmlFor="tt"><select id="tt" className="input" value={f.txn_type} onChange={(e) => setF({ ...f, txn_type: e.target.value, category: "" })}><option value="income">Income</option><option value="expense">Expense</option></select></Field>
        <Field label="Amount (INR)" htmlFor="ta"><input id="ta" className="input" inputMode="decimal" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /></Field>
        <Field label="Date" htmlFor="td"><input id="td" type="date" className="input" value={f.txn_date} onChange={(e) => setF({ ...f, txn_date: e.target.value })} /></Field>
        {f.txn_type === "expense" && (
          <Field label="Category" htmlFor="tc"><select id="tc" className="input" value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>
            <option value="">Other</option>
            {["raw_materials", "packaging", "transportation", "salaries", "utilities", "rent", "maintenance", "professional_services", "office_supplies"].map((c) => <option key={c} value={c}>{c.replace(/_/g, " ")}</option>)}
          </select></Field>
        )}
      </div>
      <Field label="Description" htmlFor="tdesc"><input id="tdesc" className="input" maxLength={300} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
      <div className="flex justify-end"><Button type="submit" variant="dark" loading={busy}>Save transaction</Button></div>
    </form>
  );
}

export default function Analytics() {
  const [range, setRange] = useState<[string, string]>(["", ""]);
  const [adding, setAdding] = useState(false);
  const qs = range[0] && range[1] ? `?start=${range[0]}&end=${range[1]}` : "";
  const { data, error, loading, reload } = useApi<Analytics>(`/analytics/summary${qs}`);
  const txns = useApi<Txn[]>("/transactions?limit=50");
  const [txError, setTxError] = useState<string | null>(null);

  async function removeTxn(id: string) {
    try {
      await api(`/transactions/${id}`, { method: "DELETE" });
      txns.reload();
      reload();
    } catch (e) {
      setTxError((e as Error).message);
    }
  }

  return (
    <div>
      <PageHeader title="Financial Analytics" description="Calculated from recorded transactions and invoices. Confirmed duplicates are excluded."
        actions={<Button variant="dark" icon={<Plus className="h-4 w-4" />} onClick={() => setAdding(true)}>Record transaction</Button>} />

      <div className="card mb-5 flex flex-wrap items-end gap-3 p-3">
        <div className="flex flex-wrap gap-1" role="group" aria-label="Period presets">
          {[["all", "All records"], ["month", "This month"], ["last", "Last month"], ["year", "This year"]].map(([k, l]) => (
            <Button key={k} size="sm" variant={(k === "all" && !range[0]) || (k !== "all" && preset(k)[0] === range[0] && preset(k)[1] === range[1]) ? "dark" : "secondary"}
              onClick={() => setRange(preset(k))}>{l}</Button>
          ))}
        </div>
        <div className="flex items-end gap-2">
          <Field label="From" htmlFor="from"><input id="from" type="date" className="input py-1.5" value={range[0]} onChange={(e) => setRange([e.target.value, range[1]])} /></Field>
          <Field label="To" htmlFor="to"><input id="to" type="date" className="input py-1.5" value={range[1]} onChange={(e) => setRange([range[0], e.target.value])} /></Field>
        </div>
      </div>

      {loading ? <Spinner /> : error || !data ? <ErrorBox message={error ?? "Could not load analytics"} onRetry={reload} /> : (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Income" value={inr(data.total_income)} />
            <Stat label="Expenses" value={inr(data.total_expenses)} />
            <Stat label="Net" value={inr(data.net)} tone={data.net.startsWith("-") ? "red" : undefined} />
            <Stat label="Distinct invoice value" value={inr(data.distinct_invoice_value)} hint={`${data.invoice_count} invoices, ${inr(data.confirmed_duplicate_value)} excluded`} />
          </div>
          {data.previous_period && (
            <Notice>
              {data.previous_period.has_data
                ? <>Previous period ({date(data.previous_period.start)} to {date(data.previous_period.end)}): income {inr(data.previous_period.total_income)}, expenses {inr(data.previous_period.total_expenses)}.</>
                : <>No records in the previous period ({date(data.previous_period.start)} to {date(data.previous_period.end)}), so no comparison is available.</>}
            </Notice>
          )}
          <div className="grid gap-5 lg:grid-cols-2">
            <Card>{data.monthly.length ? <IncomeExpenseChart rows={data.monthly} title="Monthly comparison" /> : <p className="text-sm text-ink-muted">No transactions in this period.</p>}</Card>
            <Card>{data.weekly.length ? <IncomeExpenseChart rows={data.weekly} title="Weekly trend" /> : <p className="text-sm text-ink-muted">No transactions in this period.</p>}</Card>
            <Card>{data.category_breakdown.length ? <CategoryBars rows={data.category_breakdown} /> : <p className="text-sm text-ink-muted">No categorized expenses in this period.</p>}</Card>
            <Card title="Invoice processing">
              <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                {Object.entries(data.document_status).map(([k, v]) => <div key={`d${k}`} className="flex justify-between"><dt><StatusBadge status={k} /></dt><dd className="tabular-nums">{v} document(s)</dd></div>)}
                {Object.entries(data.invoice_review_status).map(([k, v]) => <div key={`r${k}`} className="flex justify-between"><dt className="capitalize text-ink-muted">{k.replace(/_/g, " ")}</dt><dd className="tabular-nums">{v} invoice(s)</dd></div>)}
              </dl>
              {data.top_vendors.length > 0 && (
                <>
                  <h3 className="mb-1 mt-4 text-xs font-medium text-ink-muted">Top vendors by spend</h3>
                  <ul className="text-sm">{data.top_vendors.map((v) => <li key={v.vendor} className="flex justify-between border-b border-line py-1 last:border-0"><span>{v.vendor}</span><span className="tabular-nums">{inr(v.amount)}</span></li>)}</ul>
                </>
              )}
            </Card>
          </div>

          <Card title={`Outstanding payments as of ${date(data.outstanding.as_of)}`} padded={false}>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px]">
                <thead><tr><th className="th">Party</th><th className="th">Invoice no.</th><th className="th">Type</th><th className="th text-right">Outstanding</th><th className="th">Due</th><th className="th">Status</th></tr></thead>
                <tbody>
                  {data.outstanding.items.filter((i) => i.status !== "paid").map((i) => (
                    <tr key={i.invoice_id}><td className="td">{i.party}</td><td className="td">{i.invoice_number}</td><td className="td capitalize">{i.direction}</td><td className="td num">{inr(i.outstanding)}</td><td className="td">{date(i.due_date)}</td><td className="td"><StatusBadge status={i.status} /></td></tr>
                  ))}
                  {!data.outstanding.items.some((i) => i.status !== "paid") && <tr><td className="td text-ink-muted" colSpan={6}>Nothing outstanding.</td></tr>}
                </tbody>
              </table>
            </div>
          </Card>

          <Card title="Recent transactions" padded={false}>
            {txError && <div className="p-3"><ErrorBox message={txError} /></div>}
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px]">
                <thead><tr><th className="th">Date</th><th className="th">Description</th><th className="th">Type</th><th className="th">Source</th><th className="th text-right">Amount</th><th className="th"><span className="sr-only">Actions</span></th></tr></thead>
                <tbody>
                  {(txns.data ?? []).map((t) => (
                    <tr key={t.id} className={t.is_excluded ? "text-ink-faint line-through" : ""}>
                      <td className="td">{date(t.txn_date)}</td><td className="td">{t.description}</td><td className="td capitalize">{t.txn_type}</td><td className="td">{t.source}</td><td className="td num">{inr(t.amount)}</td>
                      <td className="td text-right">{t.source === "manual" && <button onClick={() => removeTxn(t.id)} aria-label="Delete transaction" className="text-ink-muted hover:text-red-700"><Trash2 className="h-4 w-4" /></button>}</td>
                    </tr>
                  ))}
                  {!txns.data?.length && <tr><td className="td text-ink-muted" colSpan={6}>No transactions recorded.</td></tr>}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}

      <Modal open={adding} title="Record transaction" onClose={() => setAdding(false)}>
        <TransactionForm onDone={() => { setAdding(false); reload(); txns.reload(); }} />
      </Modal>
    </div>
  );
}
