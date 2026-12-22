/** Where the API lives. Empty means the same origin, which the dev proxy serves. */
const BASE = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "");
const TOKEN = "cricreel-token";
const TICKET = "cricreel-ticket";

export function apiUrl(path: string): string {
  return `${BASE}/api${path}`;
}

/** The signed-in session. Empty when sign-in is off or nobody is signed in. */
export const session = {
  token: () => localStorage.getItem(TOKEN) ?? "",
  set(token: string, ticket: string) {
    localStorage.setItem(TOKEN, token);
    localStorage.setItem(TICKET, ticket);
  },
  setTicket: (ticket: string) => localStorage.setItem(TICKET, ticket),
  clear() {
    localStorage.removeItem(TOKEN);
    localStorage.removeItem(TICKET);
  },
};

/** Called when the API says the session is no longer good. */
let onSignedOut = () => {};
export function whenSignedOut(fn: () => void) {
  onSignedOut = fn;
}

function headers(json: boolean): HeadersInit {
  const out: Record<string, string> = {};
  if (json) out["Content-Type"] = "application/json";
  const token = session.token();
  if (token) out.Authorization = `Bearer ${token}`;
  return out;
}

async function read<T>(res: Response): Promise<T> {
  if (res.status === 401) {
    session.clear();
    onSignedOut();
  }
  if (!res.ok) {
    let detail = "Something went wrong.";
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      detail = res.statusText || detail;
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export function get<T>(path: string): Promise<T> {
  return fetch(apiUrl(path), { headers: headers(false) }).then((res) => read<T>(res));
}

export function send<T>(method: "POST" | "PUT" | "PATCH" | "DELETE", path: string, body?: unknown): Promise<T> {
  return fetch(apiUrl(path), {
    method,
    headers: headers(body !== undefined),
    body: body === undefined ? undefined : JSON.stringify(body),
  }).then((res) => read<T>(res));
}

export function upload<T>(path: string, file: File): Promise<T> {
  const body = new FormData();
  body.append("file", file);
  return fetch(apiUrl(path), { method: "POST", headers: headers(false), body }).then((res) => read<T>(res));
}

/**
 * The address of a video, image or download. Tags cannot send the session
 * header, so the address carries the short-lived ticket instead.
 */
export function mediaUrl(path: string, params: Record<string, string | number> = {}): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value) query.set(key, String(value));
  const ticket = localStorage.getItem(TICKET);
  if (ticket) query.set("ticket", ticket);
  const text = query.toString();
  return text ? `${apiUrl(path)}?${text}` : apiUrl(path);
}
