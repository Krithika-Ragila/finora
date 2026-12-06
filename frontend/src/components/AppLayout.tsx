import {
  Activity, BarChart3, CheckSquare, FileText, LayoutDashboard, LogOut, Menu, ScrollText, Settings, SquareTerminal, Users, X,
} from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { useApi } from "../lib/hooks";
import { Logo } from "./Logo";

const NAV = [
  { to: "/app", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/app/command", label: "AI Command Center", icon: SquareTerminal },
  { to: "/app/documents", label: "Documents", icon: FileText },
  { to: "/app/employees", label: "AI Employees", icon: Users },
  { to: "/app/analytics", label: "Financial Analytics", icon: BarChart3 },
  { to: "/app/approvals", label: "Approvals", icon: CheckSquare, badge: true },
  { to: "/app/activity", label: "Activity Logs", icon: Activity },
  { to: "/app/reports", label: "Reports", icon: ScrollText },
  { to: "/app/settings", label: "Settings", icon: Settings },
];

export function AppLayout() {
  const { user, business, businesses, switchBusiness, logout, system } = useAuth();
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  const nav = useNavigate();
  const { data: pending } = useApi<unknown[]>("/approvals?status=pending", { pollMs: 10000 });
  useEffect(() => setOpen(false), [loc.pathname]);

  const sidebar = (
    <nav className="flex h-full flex-col bg-navy-950 text-white" aria-label="Main">
      <div className="flex h-14 items-center justify-between px-4">
        <Logo dark />
        <button className="rounded p-1 text-white/70 lg:hidden" onClick={() => setOpen(false)} aria-label="Close menu"><X className="h-5 w-5" /></button>
      </div>
      <div className="px-3 pb-3">
        <label htmlFor="biz" className="mb-1 block px-1 text-[11px] uppercase tracking-wide text-white/50">Business</label>
        <select id="biz" value={business?.id ?? ""} onChange={(e) => { switchBusiness(e.target.value); nav("/app"); }}
          className="w-full rounded-md border border-navy-700 bg-navy-900 px-2 py-1.5 text-sm text-white focus:border-mint-500 focus:outline-none">
          {businesses.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
        </select>
      </div>
      <ul className="flex-1 space-y-0.5 overflow-y-auto px-2">
        {NAV.map((n) => (
          <li key={n.to}>
            <NavLink to={n.to} end={n.end}
              className={({ isActive }) => `flex items-center gap-2.5 rounded-md px-2.5 py-2 text-sm transition-colors ${
                isActive ? "bg-navy-800 text-white" : "text-white/70 hover:bg-navy-900 hover:text-white"}`}>
              {({ isActive }) => (
                <>
                  <n.icon className={`h-4 w-4 ${isActive ? "text-mint-500" : ""}`} aria-hidden />
                  <span className="flex-1">{n.label}</span>
                  {n.badge && pending && pending.length > 0 && (
                    <span className="rounded bg-amber-400 px-1.5 text-xs font-semibold text-navy-950" aria-label={`${pending.length} pending`}>{pending.length}</span>
                  )}
                </>
              )}
            </NavLink>
          </li>
        ))}
      </ul>
      <div className="border-t border-navy-800 p-3">
        <div className="truncate text-sm">{user?.full_name}</div>
        <div className="truncate text-xs text-white/50">{user?.email}</div>
        <button onClick={async () => { await logout(); nav("/login"); }}
          className="mt-2 flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-sm text-white/70 hover:bg-navy-900 hover:text-white">
          <LogOut className="h-4 w-4" aria-hidden /> Sign out
        </button>
      </div>
    </nav>
  );

  return (
    <div className="flex min-h-screen">
      <aside className="fixed inset-y-0 left-0 hidden w-60 lg:block">{sidebar}</aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-navy-950/50" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64">{sidebar}</aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col lg:pl-60">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-line bg-white px-4">
          <button className="rounded p-1 lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu"><Menu className="h-5 w-5" /></button>
          <div className="lg:hidden"><Logo compact /></div>
          <div className="flex min-w-0 flex-1 items-center gap-2">
            <span className="truncate text-sm font-medium">{business?.name}</span>
            {business?.is_demo && <span className="rounded border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-xs font-medium text-amber-800">Demo data</span>}
          </div>
          {system && (
            <span title={system.engine.label}
              className={`hidden items-center gap-1.5 rounded border px-2 py-1 text-xs font-medium sm:inline-flex ${
                system.engine.mode === "live" ? "border-mint-100 bg-mint-50 text-mint-700" : "border-line bg-canvas text-ink-muted"}`}>
              <span className={`h-1.5 w-1.5 rounded-full ${system.engine.mode === "live" ? "bg-mint-600" : "bg-ink-faint"}`} />
              {system.engine.mode === "live" ? `Live: ${system.engine.provider} ${system.engine.model}` : "Demo mode: rule-based agents"}
            </span>
          )}
        </header>
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6"><Outlet /></main>
      </div>
    </div>
  );
}
