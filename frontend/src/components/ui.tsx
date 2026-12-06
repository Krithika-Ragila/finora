import { AlertTriangle, CheckCircle2, CircleDashed, Info, Loader2, X, XCircle } from "lucide-react";
import { useEffect, type ButtonHTMLAttributes, type ReactNode } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger" | "dark";

const variants: Record<Variant, string> = {
  primary: "bg-mint-500 text-navy-950 hover:bg-mint-400 border border-mint-500",
  secondary: "bg-white text-ink border border-line hover:border-navy-600/40 hover:bg-canvas",
  ghost: "text-ink-muted hover:text-ink hover:bg-canvas border border-transparent",
  danger: "bg-white text-red-700 border border-red-200 hover:bg-red-50",
  dark: "bg-navy-950 text-white border border-navy-950 hover:bg-navy-800",
};

export function Button({
  variant = "secondary", size = "md", loading, icon, children, className = "", ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: "sm" | "md"; loading?: boolean; icon?: ReactNode }) {
  const sz = size === "sm" ? "px-2.5 py-1.5 text-xs" : "px-3.5 py-2 text-sm";
  return (
    <button
      className={`inline-flex items-center justify-center gap-2 rounded-md font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${variants[variant]} ${sz} ${className}`}
      disabled={loading || rest.disabled}
      {...rest}
    >
      {loading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
}

type Tone = "neutral" | "mint" | "amber" | "red" | "navy" | "blue";
const tones: Record<Tone, string> = {
  neutral: "bg-canvas text-ink-muted border-line",
  mint: "bg-mint-50 text-mint-700 border-mint-100",
  amber: "bg-amber-50 text-amber-800 border-amber-200",
  red: "bg-red-50 text-red-700 border-red-200",
  navy: "bg-navy-950 text-white border-navy-950",
  blue: "bg-blue-50 text-blue-800 border-blue-200",
};

export function Badge({ tone = "neutral", children, icon }: { tone?: Tone; children: ReactNode; icon?: ReactNode }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-xs font-medium whitespace-nowrap ${tones[tone]}`}>
      {icon}
      {children}
    </span>
  );
}

const STATUS: Record<string, { tone: Tone; label: string }> = {
  pending: { tone: "neutral", label: "Pending" },
  queued: { tone: "neutral", label: "Queued" },
  planning: { tone: "blue", label: "Planning" },
  running: { tone: "blue", label: "Running" },
  finalizing: { tone: "blue", label: "Finalizing" },
  awaiting_approval: { tone: "amber", label: "Awaiting approval" },
  completed: { tone: "mint", label: "Completed" },
  failed: { tone: "red", label: "Failed" },
  skipped: { tone: "neutral", label: "Skipped" },
  uploaded: { tone: "neutral", label: "Not processed" },
  processing: { tone: "blue", label: "Processing" },
  processed: { tone: "mint", label: "Processed" },
  needs_review: { tone: "amber", label: "Needs review" },
  approved: { tone: "mint", label: "Approved" },
  rejected: { tone: "red", label: "Rejected" },
  suspected: { tone: "amber", label: "Suspected duplicate" },
  confirmed: { tone: "red", label: "Confirmed duplicate" },
  not_duplicate: { tone: "mint", label: "Not a duplicate" },
  overdue: { tone: "red", label: "Overdue" },
  due_soon: { tone: "amber", label: "Due soon" },
  upcoming: { tone: "neutral", label: "Upcoming" },
  no_due_date: { tone: "amber", label: "No due date" },
  paid: { tone: "mint", label: "Paid" },
  open: { tone: "amber", label: "Open" },
  dismissed: { tone: "neutral", label: "Dismissed" },
};

export function StatusBadge({ status }: { status: string }) {
  const s = STATUS[status] ?? { tone: "neutral" as Tone, label: status.replace(/_/g, " ") };
  const icon =
    s.tone === "mint" ? <CheckCircle2 className="h-3 w-3" aria-hidden /> :
    s.tone === "red" ? <XCircle className="h-3 w-3" aria-hidden /> :
    s.tone === "amber" ? <AlertTriangle className="h-3 w-3" aria-hidden /> :
    s.tone === "blue" ? <Loader2 className="h-3 w-3 animate-spin" aria-hidden /> :
    <CircleDashed className="h-3 w-3" aria-hidden />;
  return <Badge tone={s.tone} icon={icon}>{s.label}</Badge>;
}

export function Card({ title, action, children, className = "", padded = true }: {
  title?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; padded?: boolean;
}) {
  return (
    <section className={`card ${className}`}>
      {(title || action) && (
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <h2 className="text-sm font-semibold text-ink">{title}</h2>
          {action}
        </header>
      )}
      <div className={padded ? "p-4" : ""}>{children}</div>
    </section>
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-xl font-bold text-ink">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-sm text-ink-muted">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-8 text-sm text-ink-muted" role="status">
      <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> {label}
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex items-start gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800" role="alert">
      <XCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
      <div className="flex-1">{message}</div>
      {onRetry && <button className="text-xs font-medium underline" onClick={onRetry}>Retry</button>}
    </div>
  );
}

export function Notice({ tone = "info", children }: { tone?: "info" | "warn" | "success"; children: ReactNode }) {
  const cls = tone === "warn" ? "border-amber-200 bg-amber-50 text-amber-900" :
    tone === "success" ? "border-mint-100 bg-mint-50 text-mint-700" : "border-line bg-canvas text-ink-muted";
  const Icon = tone === "warn" ? AlertTriangle : tone === "success" ? CheckCircle2 : Info;
  return (
    <div className={`flex items-start gap-2 rounded-md border px-3 py-2.5 text-sm ${cls}`}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
      <div className="flex-1">{children}</div>
    </div>
  );
}

export function EmptyState({ icon, title, body, action }: { icon: ReactNode; title: string; body: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-6 py-10 text-center">
      <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-md bg-canvas text-ink-muted">{icon}</div>
      <h3 className="text-sm font-semibold">{title}</h3>
      <p className="mt-1 max-w-sm text-sm text-ink-muted">{body}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Modal({ open, title, onClose, children, wide }: {
  open: boolean; title: string; onClose: () => void; children: ReactNode; wide?: boolean;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-navy-950/40 p-4 sm:p-8" onMouseDown={onClose}>
      <div role="dialog" aria-modal="true" aria-label={title}
        className={`card w-full ${wide ? "max-w-4xl" : "max-w-lg"} shadow-xl`} onMouseDown={(e) => e.stopPropagation()}>
        <header className="flex items-center justify-between border-b border-line px-4 py-3">
          <h2 className="text-sm font-semibold">{title}</h2>
          <button onClick={onClose} className="rounded p-1 text-ink-muted hover:bg-canvas" aria-label="Close"><X className="h-4 w-4" /></button>
        </header>
        <div className="p-4">{children}</div>
      </div>
    </div>
  );
}

export function Stat({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: ReactNode; tone?: "amber" | "red" }) {
  const color = tone === "amber" ? "text-amber-700" : tone === "red" ? "text-red-700" : "text-ink";
  return (
    <div className="card px-4 py-3">
      <div className="text-xs font-medium text-ink-muted">{label}</div>
      <div className={`mt-1 font-display text-xl font-bold tabular-nums ${color}`}>{value}</div>
      {hint && <div className="mt-0.5 text-xs text-ink-faint">{hint}</div>}
    </div>
  );
}

export function Field({ label, error, children, htmlFor }: { label: string; error?: string; children: ReactNode; htmlFor?: string }) {
  return (
    <div>
      <label className="label" htmlFor={htmlFor}>{label}</label>
      {children}
      {error && <p className="mt-1 text-xs text-red-700">{error}</p>}
    </div>
  );
}
