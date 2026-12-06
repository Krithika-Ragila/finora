import { ArrowRight, Ban, Calculator, CheckSquare, FileLock2, ShieldCheck, UserCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { AGENT_META, AgentAvatar } from "../components/agents";
import { Logo } from "../components/Logo";
import { useAuth } from "../lib/auth";

const TEAM = [
  ["operations_manager", "Reads your instruction, builds an execution plan, assigns work to the right specialists, checks their outputs and writes the final summary."],
  ["invoice_intelligence", "Reads PDF invoices and extracts invoice number, vendor, dates, GST and line items. Missing or unreadable fields are flagged, not guessed."],
  ["expense_manager", "Sorts spend into categories such as raw materials, packaging and transport, and explains why each category was chosen."],
  ["anomaly_detection", "Compares invoice numbers, vendors, dates and amounts to find possible duplicates and inconsistent figures."],
  ["financial_analyst", "Prepares summaries and category breakdowns from database calculations, then describes what the numbers show."],
  ["compliance_assistant", "Lists missing invoice details and documents, and tracks the filing reminders you configure."],
  ["payment_tracking", "Tracks what is outstanding and overdue, and drafts reminders for you to approve. It never makes payments."],
] as const;

const STEPS = [
  ["Instruct", "Type a request in plain language, for example: process today's invoices and prepare my financial summary."],
  ["Plan", "The Operations Manager decides which specialists are needed and in what order, and shows you the plan."],
  ["Execute and check", "Specialists run in sequence or in parallel, passing structured results to each other. Outputs are validated."],
  ["Approve and report", "Anything uncertain, such as a suspected duplicate, waits for your decision. Then the final report is produced."],
];

const SAFEGUARDS = [
  [Calculator, "Figures come from calculations", "Totals and breakdowns are computed from your records with exact decimal arithmetic. Language models never produce the numbers."],
  [UserCheck, "You approve uncertain actions", "Suspected duplicates, low-confidence extractions and customer reminders wait for an owner decision, which is logged."],
  [FileLock2, "Documents are treated as data", "Text inside uploaded files cannot instruct the agents. Instruction-like text is flagged for your review."],
  [ShieldCheck, "Your business data stays separate", "Every request is checked against your business membership on the server, and every agent action is audited."],
  [Ban, "No money moves", "Finora records payments you report. It does not connect to bank accounts or initiate transfers."],
] as const;

export default function Landing() {
  const { user } = useAuth();
  return (
    <div className="min-h-screen bg-white">
      <header className="bg-navy-950">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Logo dark />
          <nav className="flex items-center gap-1 sm:gap-3 text-sm">
            <a href="#how" className="hidden px-2 py-1 text-white/70 hover:text-white sm:inline">How it works</a>
            <a href="#team" className="hidden px-2 py-1 text-white/70 hover:text-white sm:inline">AI team</a>
            {user ? (
              <Link to="/app" className="rounded-md bg-mint-500 px-3 py-1.5 font-medium text-navy-950 hover:bg-mint-400">Open workspace</Link>
            ) : (
              <>
                <Link to="/login" className="px-2 py-1 text-white/80 hover:text-white">Sign in</Link>
                <Link to="/register" className="rounded-md bg-mint-500 px-3 py-1.5 font-medium text-navy-950 hover:bg-mint-400">Create account</Link>
              </>
            )}
          </nav>
        </div>

        <div className="mx-auto grid max-w-6xl gap-10 px-4 pb-16 pt-10 sm:px-6 lg:grid-cols-[1.1fr_1fr] lg:pt-16">
          <div>
            <p className="text-sm font-medium text-mint-500">Your business. An intelligent financial team.</p>
            <h1 className="mt-3 text-3xl font-extrabold leading-tight text-white sm:text-[2.6rem]">
              Give one instruction. A team of AI agents completes the invoice work.
            </h1>
            <p className="mt-4 max-w-xl text-base leading-relaxed text-white/70">
              Finora is a financial operations workspace for small and medium-sized businesses. Upload vendor invoices,
              describe what you need, and specialist agents extract the data, categorize expenses, check for duplicates
              and prepare a financial summary. You approve anything uncertain before it affects your totals.
            </p>
            <div className="mt-7 flex flex-wrap gap-3">
              <Link to={user ? "/app" : "/register"} className="inline-flex items-center gap-2 rounded-md bg-mint-500 px-4 py-2.5 text-sm font-semibold text-navy-950 hover:bg-mint-400">
                {user ? "Open workspace" : "Create an account"} <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
              <Link to={user ? "/app/settings" : "/register?demo=1"} className="inline-flex items-center rounded-md border border-navy-700 px-4 py-2.5 text-sm font-medium text-white hover:bg-navy-900">
                Try the demo workspace
              </Link>
            </div>
            <p className="mt-3 text-xs text-white/50">The demo uses a fictional clothing manufacturer and five sample invoices, kept separate from your own records.</p>
          </div>

          <figure className="rounded-lg border border-navy-800 bg-navy-900 p-4 text-sm" aria-label="Illustration of a Finora workflow">
            <figcaption className="mb-3 text-[11px] uppercase tracking-wide text-white/40">Illustration of a workflow</figcaption>
            <div className="rounded-md border border-navy-700 bg-navy-950 px-3 py-2.5 text-white/90">
              Process today's invoices, categorize all expenses, identify possible duplicates and prepare my financial summary.
            </div>
            <ol className="mt-4 space-y-2">
              {[
                ["operations_manager", "Plans 4 tasks across 3 stages"],
                ["invoice_intelligence", "Extracts fields from each uploaded PDF"],
                ["expense_manager", "Categorizes each invoice", "parallel"],
                ["anomaly_detection", "Compares invoice number, vendor, date, amount", "parallel"],
                ["financial_analyst", "Summarizes from recorded figures"],
              ].map(([k, t, p]) => (
                <li key={k} className="flex items-center gap-3 rounded-md border border-navy-800 bg-navy-950/60 px-3 py-2">
                  <AgentAvatar agentKey={k} size="sm" />
                  <div className="min-w-0 flex-1">
                    <div className="text-white">{AGENT_META[k].name}</div>
                    <div className="truncate text-xs text-white/50">{t}</div>
                  </div>
                  {p && <span className="rounded border border-navy-700 px-1.5 py-0.5 text-[11px] text-white/50">{p}</span>}
                </li>
              ))}
              <li className="flex items-center gap-3 rounded-md border border-amber-400/30 bg-amber-400/10 px-3 py-2">
                <CheckSquare className="h-4 w-4 text-amber-300" aria-hidden />
                <span className="text-amber-100">Owner approval: possible duplicate invoice</span>
              </li>
            </ol>
          </figure>
        </div>
      </header>

      <section className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
        <div className="grid gap-8 lg:grid-cols-3">
          <div>
            <h2 className="text-2xl font-bold">Who it is for</h2>
            <p className="mt-3 text-sm leading-relaxed text-ink-muted">
              Owners and finance staff at small manufacturers, traders and service firms who receive vendor invoices as
              PDFs and track them in spreadsheets. Finora reduces the manual reading, re-typing and cross-checking.
            </p>
          </div>
          <div className="lg:col-span-2">
            <h2 className="text-2xl font-bold">What you can ask</h2>
            <ul className="mt-3 grid gap-2 sm:grid-cols-2">
              {["Process all uploaded invoices.", "Generate my November financial report.", "Find possible duplicate invoices.",
                "Show my highest expense categories.", "Find overdue payments.", "Check which documents are missing."].map((q) => (
                <li key={q} className="rounded-md border border-line bg-canvas px-3 py-2 text-sm">{q}</li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      <section id="how" className="border-y border-line bg-canvas">
        <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
          <h2 className="text-2xl font-bold">How a workflow runs</h2>
          <ol className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {STEPS.map(([t, d], i) => (
              <li key={t} className="card p-4">
                <span className="font-display text-sm font-bold text-mint-700">Step {i + 1}</span>
                <h3 className="mt-1 font-semibold">{t}</h3>
                <p className="mt-1.5 text-sm text-ink-muted">{d}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section id="team" className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
        <h2 className="text-2xl font-bold">Your AI finance team</h2>
        <p className="mt-2 max-w-2xl text-sm text-ink-muted">Each agent has one job, a defined input and output, and access only to the tools that job needs.</p>
        <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {TEAM.map(([k, d]) => (
            <div key={k} className="card flex gap-3 p-4">
              <AgentAvatar agentKey={k} />
              <div>
                <h3 className="text-sm font-semibold">{AGENT_META[k].name}</h3>
                <p className="mt-1 text-sm text-ink-muted">{d}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="bg-navy-950">
        <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
          <h2 className="text-2xl font-bold text-white">Built-in safeguards</h2>
          <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {SAFEGUARDS.map(([Icon, t, d]) => (
              <div key={t} className="rounded-lg border border-navy-800 bg-navy-900 p-4">
                <Icon className="h-5 w-5 text-mint-500" aria-hidden />
                <h3 className="mt-2 text-sm font-semibold text-white">{t}</h3>
                <p className="mt-1 text-xs leading-relaxed text-white/60">{d}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-col gap-3 px-4 py-6 text-xs text-ink-muted sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <Logo compact />
          <p>Finora provides decision support. It is not accounting, tax or legal advice.</p>
          <div className="flex gap-4">
            <Link to="/privacy" className="hover:text-ink">Privacy Policy</Link>
            <Link to="/terms" className="hover:text-ink">Terms and Conditions</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
