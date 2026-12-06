import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, session, setUnauthorizedHandler } from "./api";
import type { Business, SystemStatus, User } from "./types";

interface MeResponse {
  user: User;
  businesses: Business[];
}
interface AuthResponse extends MeResponse {
  access_token: string;
}

interface AuthState {
  user: User | null;
  businesses: Business[];
  business: Business | null;
  system: SystemStatus | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (data: Record<string, string>) => Promise<void>;
  logout: () => Promise<void>;
  switchBusiness: (id: string) => void;
  refresh: () => Promise<void>;
}

const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [businesses, setBusinesses] = useState<Business[]>([]);
  const [businessId, setBusinessId] = useState<string | null>(session.businessId);
  const [system, setSystem] = useState<SystemStatus | null>(null);
  const [loading, setLoading] = useState(true);

  const apply = useCallback((me: MeResponse) => {
    setUser(me.user);
    setBusinesses(me.businesses);
    const keep = me.businesses.find((b) => b.id === session.businessId) ?? me.businesses[0] ?? null;
    session.businessId = keep?.id ?? null;
    setBusinessId(keep?.id ?? null);
  }, []);

  const clear = useCallback(() => {
    session.token = null;
    session.businessId = null;
    setUser(null);
    setBusinesses([]);
    setBusinessId(null);
  }, []);

  const refresh = useCallback(async () => {
    if (!session.token) return;
    apply(await api<MeResponse>("/auth/me"));
  }, [apply]);

  useEffect(() => {
    setUnauthorizedHandler(clear);
    api<SystemStatus>("/system/status").then(setSystem).catch(() => setSystem(null));
    if (!session.token) {
      setLoading(false);
      return;
    }
    refresh().catch(clear).finally(() => setLoading(false));
  }, [refresh, clear]);

  const login = useCallback(async (email: string, password: string) => {
    const r = await api<AuthResponse>("/auth/login", { method: "POST", json: { email, password } });
    session.token = r.access_token;
    apply(r);
  }, [apply]);

  const register = useCallback(async (data: Record<string, string>) => {
    const r = await api<AuthResponse>("/auth/register", { method: "POST", json: data });
    session.token = r.access_token;
    session.businessId = r.businesses[0]?.id ?? null;
    apply(r);
  }, [apply]);

  const logout = useCallback(async () => {
    try {
      await api("/auth/logout", { method: "POST" });
    } finally {
      clear();
    }
  }, [clear]);

  const switchBusiness = useCallback((id: string) => {
    session.businessId = id;
    setBusinessId(id);
  }, []);

  const business = businesses.find((b) => b.id === businessId) ?? null;
  const value = useMemo(
    () => ({ user, businesses, business, system, loading, login, register, logout, switchBusiness, refresh }),
    [user, businesses, business, system, loading, login, register, logout, switchBusiness, refresh],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth outside AuthProvider");
  return v;
}
