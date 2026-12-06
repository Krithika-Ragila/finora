// Thin fetch wrapper. The token lives in localStorage; the active business id is sent as
// X-Business-Id and is verified by the backend on every request.

const TOKEN_KEY = "finora.token";
const BUSINESS_KEY = "finora.business";

export class ApiError extends Error {
  status: number;
  fieldErrors: { field: string; message: string }[];
  constructor(status: number, message: string, fieldErrors: { field: string; message: string }[] = []) {
    super(message);
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

export const session = {
  get token() {
    return localStorage.getItem(TOKEN_KEY);
  },
  set token(v: string | null) {
    if (v) localStorage.setItem(TOKEN_KEY, v);
    else localStorage.removeItem(TOKEN_KEY);
  },
  get businessId() {
    return localStorage.getItem(BUSINESS_KEY);
  },
  set businessId(v: string | null) {
    if (v) localStorage.setItem(BUSINESS_KEY, v);
    else localStorage.removeItem(BUSINESS_KEY);
  },
};

let onUnauthorized: () => void = () => {};
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

function headers(extra?: HeadersInit): Headers {
  const h = new Headers(extra);
  if (session.token) h.set("Authorization", `Bearer ${session.token}`);
  if (session.businessId) h.set("X-Business-Id", session.businessId);
  return h;
}

async function parseError(res: Response): Promise<ApiError> {
  let message = `Request failed (${res.status})`;
  let fields: { field: string; message: string }[] = [];
  try {
    const body = await res.json();
    if (typeof body.detail === "string") message = body.detail;
    if (Array.isArray(body.errors)) {
      fields = body.errors;
      message = body.errors.map((e: { field: string; message: string }) => `${e.field || "input"}: ${e.message}`).join("; ");
    }
  } catch {
    /* non-JSON error body */
  }
  return new ApiError(res.status, message, fields);
}

export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, ...rest } = init;
  const h = headers(rest.headers);
  if (json !== undefined) h.set("Content-Type", "application/json");
  let res: Response;
  try {
    res = await fetch(`/api${path}`, { ...rest, headers: h, body: json !== undefined ? JSON.stringify(json) : rest.body });
  } catch {
    throw new ApiError(0, "Cannot reach the Finora server. Check that the backend is running.");
  }
  if (res.status === 401 && session.token) onUnauthorized();
  if (!res.ok) throw await parseError(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/** Fetch a protected file and either open it in a new tab or download it. */
export async function fetchFile(path: string, filename: string, mode: "open" | "download" = "download") {
  const res = await fetch(`/api${path}`, { headers: headers() });
  if (!res.ok) throw await parseError(res);
  const url = URL.createObjectURL(await res.blob());
  if (mode === "open") {
    window.open(url, "_blank", "noopener");
  } else {
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
  }
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
