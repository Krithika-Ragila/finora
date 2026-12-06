import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { Logo } from "../components/Logo";
import { Button, ErrorBox, Field } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";

function Shell({ title, children, footer }: { title: string; children: ReactNode; footer: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-canvas px-4 py-10">
      <Link to="/" className="mb-6"><Logo /></Link>
      <div className="card w-full max-w-sm p-6">
        <h1 className="text-lg font-bold">{title}</h1>
        <div className="mt-4">{children}</div>
      </div>
      <div className="mt-4 text-sm text-ink-muted">{footer}</div>
    </div>
  );
}

export function Login() {
  const { login } = useAuth();
  const nav = useNavigate();
  const loc = useLocation() as { state?: { from?: string } };
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!email.includes("@")) return setError("Enter a valid email address.");
    if (!password) return setError("Enter your password.");
    setBusy(true);
    try {
      await login(email.trim(), password);
      nav(loc.state?.from ?? "/app", { replace: true });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Shell title="Sign in to Finora" footer={<>No account? <Link className="font-medium text-ink underline" to="/register">Create one</Link></>}>
      <form onSubmit={submit} className="space-y-3" noValidate>
        {error && <ErrorBox message={error} />}
        <Field label="Email" htmlFor="email"><input id="email" className="input" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
        <Field label="Password" htmlFor="pw"><input id="pw" className="input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <Button type="submit" variant="dark" className="w-full" loading={busy}>Sign in</Button>
      </form>
    </Shell>
  );
}

export function Register() {
  const { register, refresh, switchBusiness } = useAuth();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const wantsDemo = params.get("demo") === "1";
  const [form, setForm] = useState({ full_name: "", email: "", password: "", business_name: "", industry: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  function validate() {
    const e: Record<string, string> = {};
    if (form.full_name.trim().length < 2) e.full_name = "Enter your name.";
    if (!/^\S+@\S+\.\S+$/.test(form.email)) e.email = "Enter a valid email address.";
    if (form.password.length < 10 || !/[A-Za-z]/.test(form.password) || !/\d/.test(form.password))
      e.password = "Use at least 10 characters including letters and numbers.";
    if (form.business_name.trim().length < 2) e.business_name = "Enter your business name.";
    setErrors(e);
    return Object.keys(e).length === 0;
  }

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    setError(null);
    if (!validate()) return;
    setBusy(true);
    try {
      await register({ ...form, industry: form.industry || "" });
      if (wantsDemo) {
        const demo = await api<{ id: string }>("/demo/workspace", { method: "POST" });
        await refresh();
        switchBusiness(demo.id);
        nav("/app/command");
      } else {
        nav("/app");
      }
    } catch (err) {
      if (err instanceof ApiError && err.fieldErrors.length) {
        setErrors(Object.fromEntries(err.fieldErrors.map((f) => [f.field, f.message])));
      }
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Shell title={wantsDemo ? "Create an account to open the demo" : "Create your Finora account"}
      footer={<>Already registered? <Link className="font-medium text-ink underline" to="/login">Sign in</Link></>}>
      <form onSubmit={submit} className="space-y-3" noValidate>
        {error && <ErrorBox message={error} />}
        <Field label="Your name" htmlFor="n" error={errors.full_name}><input id="n" className="input" autoComplete="name" value={form.full_name} onChange={set("full_name")} /></Field>
        <Field label="Work email" htmlFor="e" error={errors.email}><input id="e" className="input" type="email" autoComplete="email" value={form.email} onChange={set("email")} /></Field>
        <Field label="Password" htmlFor="p" error={errors.password}><input id="p" className="input" type="password" autoComplete="new-password" value={form.password} onChange={set("password")} /></Field>
        <Field label="Business name" htmlFor="b" error={errors.business_name}><input id="b" className="input" value={form.business_name} onChange={set("business_name")} /></Field>
        <Field label="Industry (optional)" htmlFor="i"><input id="i" className="input" value={form.industry} onChange={set("industry")} /></Field>
        {wantsDemo && <p className="text-xs text-ink-muted">A separate demo workspace with fictional data will be created alongside your own business.</p>}
        <p className="text-xs text-ink-muted">By creating an account you agree to the <Link to="/terms" className="underline">Terms</Link> and <Link to="/privacy" className="underline">Privacy Policy</Link>.</p>
        <Button type="submit" variant="dark" className="w-full" loading={busy}>Create account</Button>
      </form>
    </Shell>
  );
}
