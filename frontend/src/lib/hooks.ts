import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import { useAuth } from "./auth";

/** Load JSON from the API; reloads when the active business changes. Optional polling. */
export function useApi<T>(path: string | null, opts: { pollMs?: number; pollWhile?: (d: T) => boolean } = {}) {
  const { business } = useAuth();
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const pollWhile = useRef(opts.pollWhile);
  pollWhile.current = opts.pollWhile;

  const load = useCallback(async () => {
    if (!path) return;
    try {
      const d = await api<T>(path);
      setData(d);
      setError(null);
      return d;
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, [path]);

  useEffect(() => {
    setLoading(true);
    setData(null);
    let timer: number | undefined;
    let stopped = false;
    const tick = async () => {
      const d = await load();
      if (stopped || !opts.pollMs) return;
      if (!pollWhile.current || (d && pollWhile.current(d))) timer = window.setTimeout(tick, opts.pollMs);
    };
    tick();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [load, opts.pollMs, business?.id]);

  return { data, error, loading, reload: load, setData };
}
