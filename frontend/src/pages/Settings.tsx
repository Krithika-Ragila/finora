import { FlaskConical, Plus, Trash2 } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { AGENT_META } from "../components/agents";
import { Button, Card, ErrorBox, Field, Notice, PageHeader } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { Deadline } from "../lib/types";
import { useDemoWorkspace } from "./Overview";

const SPECIALISTS = Object.keys(AGENT_META).filter((k) => k !== "operations_manager");

export default function SettingsPage() {
  const { business, refresh, system } = useAuth();
  const demo = useDemoWorkspace();
  const [name, setName] = useState("");
  const [industry, setIndustry] = useState("");
  const [gstin, setGstin] = useState("");
  const [threshold, setThreshold] = useState("");
  const [deadlines, setDeadlines] = useState<Deadline[]>([]);
  const [disabled, setDisabled] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const canEdit = business?.role === "owner" || business?.role === "admin";

  useEffect(() => {
    if (!business) return;
    setName(business.name);
    setIndustry(business.industry ?? "");
    setGstin(business.gstin ?? "");
    setThreshold(business.settings.large_transaction_threshold ?? "");
    setDeadlines(business.settings.compliance_deadlines ?? []);
    setDisabled(business.settings.disabled_agents ?? []);
  }, [business]);

  async function save(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSaved(false);
    if (name.trim().length < 2) return setError("Business name is required.");
    if (gstin && !/^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/.test(gstin.toUpperCase())) return setError("GSTIN format is invalid.");
    if (threshold && !/^\d+(\.\d{1,2})?$/.test(threshold)) return setError("Review threshold must be a number.");
    if (deadlines.some((d) => d.name.trim().length < 2 || d.day_of_month < 1 || d.day_of_month > 31)) return setError("Each deadline needs a name and a day between 1 and 31.");
    setBusy(true);
    try {
      await api("/business", {
        method: "PATCH",
        json: { name: name.trim(), industry: industry || null, gstin: gstin ? gstin.toUpperCase() : null,
          large_transaction_threshold: threshold || null, compliance_deadlines: deadlines, disabled_agents: disabled },
      });
      await refresh();
      setSaved(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="max-w-3xl">
      <PageHeader title="Settings" description="Business details, agent availability and compliance reminders for the active business." />
      <form onSubmit={save} className="space-y-5">
        <fieldset disabled={!canEdit} className="space-y-5">
          <Card title="Business">
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Business name" htmlFor="sn"><input id="sn" className="input" value={name} onChange={(e) => setName(e.target.value)} /></Field>
              <Field label="Industry" htmlFor="si"><input id="si" className="input" value={industry} onChange={(e) => setIndustry(e.target.value)} /></Field>
              <Field label="GSTIN" htmlFor="sg"><input id="sg" className="input uppercase" maxLength={15} value={gstin} onChange={(e) => setGstin(e.target.value)} /></Field>
              <Field label="Review threshold for large invoices (INR)" htmlFor="st"><input id="st" className="input" inputMode="decimal" value={threshold} onChange={(e) => setThreshold(e.target.value)} /></Field>
            </div>
            <p className="mt-2 text-xs text-ink-muted">Invoices whose GSTIN matches yours are treated as your sales invoices (income). Invoices at or above the threshold are flagged by Anomaly Detection.</p>
          </Card>

          <Card title="AI employees">
            <ul className="space-y-2">
              {SPECIALISTS.map((k) => (
                <li key={k}>
                  <label className="flex items-center gap-3 text-sm">
                    <input type="checkbox" checked={!disabled.includes(k)}
                      onChange={(e) => setDisabled(e.target.checked ? disabled.filter((d) => d !== k) : [...disabled, k])} />
                    <span className="font-medium">{AGENT_META[k].name}</span>
                    <span className="text-ink-muted">{AGENT_META[k].role}</span>
                  </label>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-xs text-ink-muted">Inactive agents are skipped by the Operations Manager and the workflow reports it.</p>
          </Card>

          <Card title="Compliance deadline reminders" action={<Button type="button" size="sm" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => setDeadlines([...deadlines, { name: "", day_of_month: 1, description: "" }])}>Add</Button>}>
            <Notice>Defaults are common monthly GST and TDS dates. Confirm the dates that apply to your business with your accountant. These are reminders, not tax advice.</Notice>
            <ul className="mt-3 space-y-2">
              {deadlines.map((d, i) => (
                <li key={i} className="grid grid-cols-[1fr_90px_auto] items-end gap-2">
                  <Field label="Name" htmlFor={`dn${i}`}><input id={`dn${i}`} className="input" value={d.name} onChange={(e) => setDeadlines(deadlines.map((x, j) => j === i ? { ...x, name: e.target.value } : x))} /></Field>
                  <Field label="Day of month" htmlFor={`dd${i}`}><input id={`dd${i}`} className="input" type="number" min={1} max={31} value={d.day_of_month} onChange={(e) => setDeadlines(deadlines.map((x, j) => j === i ? { ...x, day_of_month: Number(e.target.value) } : x))} /></Field>
                  <button type="button" aria-label="Remove deadline" className="mb-2 text-ink-muted hover:text-red-700" onClick={() => setDeadlines(deadlines.filter((_, j) => j !== i))}><Trash2 className="h-4 w-4" /></button>
                </li>
              ))}
              {!deadlines.length && <li className="text-sm text-ink-muted">No deadlines configured.</li>}
            </ul>
          </Card>
        </fieldset>
        {!canEdit && <Notice>Only owners and admins can change settings.</Notice>}
        {error && <ErrorBox message={error} />}
        {saved && <Notice tone="success">Settings saved.</Notice>}
        {canEdit && <Button type="submit" variant="dark" loading={busy}>Save settings</Button>}
      </form>

      <div className="mt-8 space-y-5">
        <Card title="AI engine">
          <p className="text-sm">{system?.engine.label ?? "Status unavailable."}</p>
          <p className="mt-1 text-xs text-ink-muted">The engine is configured on the server with environment variables (LLM_PROVIDER and an API key). Keys are never sent to the browser.</p>
        </Card>
        <Card title="Demo workspace">
          <p className="text-sm text-ink-muted">Creates a separate business, TrendWear Clothing (Demo), with five fictional invoice PDFs. Running it again resets that demo workspace. Your own business records are not touched.</p>
          {demo.error && <div className="mt-2"><ErrorBox message={demo.error} /></div>}
          <Button className="mt-3" icon={<FlaskConical className="h-4 w-4" />} loading={demo.busy} onClick={demo.create}>Create or reset demo workspace</Button>
        </Card>
      </div>
    </div>
  );
}
