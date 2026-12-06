import type { ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AppLayout } from "./components/AppLayout";
import { Spinner } from "./components/ui";
import { useAuth } from "./lib/auth";
import Activity from "./pages/Activity";
import Analytics from "./pages/Analytics";
import Approvals from "./pages/Approvals";
import CommandCenter from "./pages/CommandCenter";
import Documents from "./pages/Documents";
import Employees from "./pages/Employees";
import Landing from "./pages/Landing";
import { Privacy, Terms } from "./pages/Legal";
import { Login, Register } from "./pages/Auth";
import NotFound from "./pages/NotFound";
import Overview from "./pages/Overview";
import Reports from "./pages/Reports";
import SettingsPage from "./pages/Settings";

function Protected({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) return <div className="p-8"><Spinner /></div>;
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  return <>{children}</>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/privacy" element={<Privacy />} />
      <Route path="/terms" element={<Terms />} />
      <Route path="/app" element={<Protected><AppLayout /></Protected>}>
        <Route index element={<Overview />} />
        <Route path="command" element={<CommandCenter />} />
        <Route path="command/:id" element={<CommandCenter />} />
        <Route path="documents" element={<Documents />} />
        <Route path="employees" element={<Employees />} />
        <Route path="analytics" element={<Analytics />} />
        <Route path="approvals" element={<Approvals />} />
        <Route path="activity" element={<Activity />} />
        <Route path="reports" element={<Reports />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
