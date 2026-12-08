/**
 * Small fetch wrapper for the future Django REST API.
 *
 * With USE_MOCKS (default true) endpoints never hit the network; they call the
 * in-memory mock backend instead. Set NEXT_PUBLIC_USE_MOCKS=false to talk to
 * the real API under API_BASE_URL (Next.js rewrites `/api/*` to Django).
 */

export const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS !== "false";

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api";

export class ApiError extends Error {
  constructor(public status: number, message: string, public body?: unknown) {
    super(message);
    this.name = "ApiError";
  }
}

type Query = Record<string, string | number | boolean | undefined | null>;

export type RequestOptions = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  query?: Query;
  body?: unknown;
};

function buildUrl(path: string, query?: Query): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(query ?? {})) {
    if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  }
  const s = qs.toString();
  return `${API_BASE_URL}${path}${s ? `?${s}` : ""}`;
}

export async function apiFetch<T>(
  path: string,
  { method = "GET", query, body }: RequestOptions = {}
): Promise<T> {
  const res = await fetch(buildUrl(path, query), {
    method,
    credentials: "include", // Django session cookie
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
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
    throw new ApiError(res.status, `API ${method} ${path} failed (${res.status})`, detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
