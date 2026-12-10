/**
 * Small fetch wrapper for the Django REST API under `/api`.
 *
 * The same code runs in two places:
 * - In the browser (client components, forms): a relative `/api/...` URL on the
 *   same origin. The browser sends the session cookie; unsafe methods also send
 *   Django's CSRF token from the `csrftoken` cookie.
 * - On the server (server components, pages): there is no browser, so we call the
 *   app's own origin (read from the incoming request) and forward the user's
 *   cookies. That keeps every request authenticated AS THE USER, so the API's
 *   role scoping applies to server-rendered pages too.
 */

export const API_PATH = "/api";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public body?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }

  /** DRF's `{field: ["msg"]}` validation errors, flattened to one message per field. */
  get fieldErrors(): Record<string, string> {
    const out: Record<string, string> = {};
    if (this.body && typeof this.body === "object") {
      for (const [k, v] of Object.entries(this.body as Record<string, unknown>)) {
        out[k] = Array.isArray(v) ? v.join(" ") : String(v);
      }
    }
    return out;
  }
}

type Query = Record<string, string | number | boolean | undefined | null>;

export type RequestOptions = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  query?: Query;
  body?: unknown;
};

const isServer = typeof window === "undefined";

function queryString(query?: Query): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(query ?? {})) {
    if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  }
  const s = qs.toString();
  return s ? `?${s}` : "";
}

/** Server side: the app's own origin and the user's cookies, from the incoming request. */
async function serverContext(): Promise<{ base: string; cookie: string }> {
  // Imported lazily: next/headers only exists on the server.
  const { headers } = await import("next/headers");
  const h = await headers();
  // API_INTERNAL_URL lets local dev point straight at Django (e.g. http://localhost:8000).
  const origin =
    process.env.API_INTERNAL_URL ??
    `${h.get("x-forwarded-proto") ?? "http"}://${h.get("x-forwarded-host") ?? h.get("host")}`;
  return { base: `${origin}${API_PATH}`, cookie: h.get("cookie") ?? "" };
}

function readCookie(name: string): string | undefined {
  return document.cookie
    .split("; ")
    .find((c) => c.startsWith(`${name}=`))
    ?.split("=")[1];
}

/** Browser side: make sure Django's CSRF cookie exists, then return the token. */
async function csrfToken(): Promise<string | undefined> {
  if (!readCookie("csrftoken")) {
    await fetch(`${API_PATH}/auth/csrf/`, { credentials: "include" });
  }
  return readCookie("csrftoken");
}

export async function apiFetch<T>(
  path: string,
  { method = "GET", query, body }: RequestOptions = {},
): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";

  let url: string;
  if (isServer) {
    const ctx = await serverContext();
    url = `${ctx.base}${path}${queryString(query)}`;
    if (ctx.cookie) headers.Cookie = ctx.cookie;
  } else {
    url = `${API_PATH}${path}${queryString(query)}`;
    if (method !== "GET") {
      const token = await csrfToken();
      if (token) headers["X-CSRFToken"] = token;
    }
  }

  const res = await fetch(url, {
    method,
    credentials: "include",
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: "no-store",
  });
  if (!res.ok) {
    let detail: unknown;
    try {
      detail = await res.json();
    } catch {
      detail = undefined;
    }
    const msg =
      detail && typeof detail === "object" && "detail" in detail
        ? String((detail as { detail: unknown }).detail)
        : `API ${method} ${path} failed (${res.status})`;
    throw new ApiError(res.status, msg, detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/** A readable message for a failed form submit: "classId: This class is full." */
export function formatApiError(e: unknown): string {
  if (e instanceof ApiError) {
    const fields = Object.entries(e.fieldErrors).filter(([k]) => k !== "detail");
    if (fields.length) {
      return fields
        .map(([k, v]) => (k === "non_field_errors" ? v : `${k}: ${v}`))
        .join(" ");
    }
    return e.message;
  }
  return e instanceof Error ? e.message : "Something went wrong!";
}
