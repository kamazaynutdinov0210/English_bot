/* API client. Bearer session token; never sends bot token; no secrets. */

const API_BASE = (import.meta.env.VITE_API_BASE as string) || "/api";
const TOKEN_KEY = "eng_token";

let memoryToken: string | null = null;

export function getToken(): string | null {
  if (memoryToken) return memoryToken;
  try { memoryToken = sessionStorage.getItem(TOKEN_KEY); } catch { /* ignore */ }
  return memoryToken;
}

export function setToken(t: string | null): void {
  memoryToken = t;
  try { if (t) sessionStorage.setItem(TOKEN_KEY, t); else sessionStorage.removeItem(TOKEN_KEY); } catch { /* ignore */ }
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) { super(message); this.status = status; }
}

export async function api<T = unknown>(path: string, opts: { method?: string; body?: unknown; headers?: Record<string, string> } = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = { ...(opts.headers ?? {}) };
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers["Authorization"] = `Bearer ${token}`;
  let resp: Response;
  try {
    resp = await fetch(API_BASE + path, { method: opts.method ?? "GET", headers, body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined });
  } catch (e) {
    throw new ApiError(0, `network error: ${(e as Error).message}`); // offline / network failure
  }
  if (!resp.ok) {
    let detail = resp.statusText;
    try { const j = await resp.json(); detail = (j.detail as string) ?? detail; } catch { /* ignore */ }
    throw new ApiError(resp.status, typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  if (resp.status === 204) return undefined as T;
  return (await resp.json()) as T;
}

export async function authenticate(initData: string): Promise<{ access_token: string; user_id: number; needs_onboarding: boolean; needs_consent: boolean }> {
  const r = await api<{ access_token: string; user_id: number; needs_onboarding: boolean; needs_consent: boolean }>("/auth/telegram", { method: "POST", body: { init_data: initData } });
  setToken(r.access_token);
  return r;
}

/** Multipart upload (voice notes, media). The browser must set the boundary. */
export async function apiUpload<T = unknown>(path: string, form: FormData, method = "POST"): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;
  // deliberately no Content-Type: the browser adds the multipart boundary
  let resp: Response;
  try {
    resp = await fetch(API_BASE + path, { method, headers, body: form });
  } catch (e) {
    throw new ApiError(0, `network error: ${(e as Error).message}`);
  }
  if (!resp.ok) {
    let detail = resp.statusText;
    try { const j = await resp.json(); detail = (j.detail as string) ?? detail; } catch { /* ignore */ }
    throw new ApiError(resp.status, typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  if (resp.status === 204) return undefined as T;
  return (await resp.json()) as T;
}
