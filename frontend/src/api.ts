import type { Customer, EventRecord, HistoryPoint, PlayResult } from "./types";

// All requests go through the same origin (proxy in dev, served by FastAPI
// in production) so no absolute URLs are needed.

async function json(path: string, init?: RequestInit): Promise<Response> {
  return fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
}

export async function getUsers(): Promise<Customer[]> {
  const resp = await json("/v1/users");
  if (!resp.ok) throw new Error(`failed to load users: ${resp.status}`);
  return resp.json();
}

export async function getEvents(limit = 50): Promise<EventRecord[]> {
  const resp = await json(`/v1/events?limit=${limit}`);
  if (!resp.ok) throw new Error(`failed to load events: ${resp.status}`);
  return resp.json();
}

export async function getHistory(userId: string): Promise<HistoryPoint[]> {
  const resp = await json(`/v1/users/${userId}/history`);
  if (!resp.ok) throw new Error(`failed to load history: ${resp.status}`);
  const data: unknown = await resp.json();
  return Array.isArray(data) ? (data as HistoryPoint[]) : [];
}

export async function getMetrics(): Promise<string> {
  const resp = await fetch("/v1/metrics");
  if (!resp.ok) throw new Error(`failed to load metrics: ${resp.status}`);
  return resp.text();
}

export async function play(endpoint: string, payload: Record<string, unknown>): Promise<PlayResult> {
  const start = performance.now();
  const resp = await fetch(`/v1/${endpoint}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const latency_ms = performance.now() - start;
  let body: Record<string, unknown> = {};
  try {
    body = (await resp.json()) as Record<string, unknown>;
  } catch {
    /* non-JSON body */
  }
  const headers: Record<string, string> = {};
  resp.headers.forEach((v, k) => {
    headers[k] = v;
  });
  return {
    status: resp.status,
    decision: (body.decision as string) ?? (resp.status === 200 ? "ALLOW" : resp.status === 429 ? "DENY" : "ERROR"),
    body,
    headers,
    latency_ms,
  };
}

export async function adminCall(
  method: string,
  path: string,
  body?: Record<string, unknown>,
  adminKey?: string,
): Promise<{ status: number; body: unknown }> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (adminKey) headers["X-Admin-Key"] = adminKey;
  const resp = await fetch(path, {
    method: method.toUpperCase(),
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  let jsonBody: unknown = null;
  try {
    jsonBody = await resp.json();
  } catch {
    /* non-JSON */
  }
  return { status: resp.status, body: jsonBody };
}
