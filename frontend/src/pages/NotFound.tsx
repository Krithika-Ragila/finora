import { Link } from "react-router-dom";
import { Logo } from "../components/Logo";

export default function NotFound() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-canvas p-6 text-center">
      <Logo />
      <h1 className="mt-4 text-xl font-bold">Page not found</h1>
      <p className="text-sm text-ink-muted">The page you requested does not exist.</p>
      <Link to="/" className="rounded-md bg-navy-950 px-3.5 py-2 text-sm font-medium text-white">Go to the home page</Link>
    </div>
  );
}
