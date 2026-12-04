import type { HeatmapData, Place, PlanRequest, TripPlan } from "./types";

const BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  details?: Record<string, unknown>;
  constructor(message: string, details?: Record<string, unknown>) {
    super(message);
    this.details = details;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError("Can't reach the server. Check your connection and try again.");
  }
  const body = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new ApiError(body.error ?? `Request failed (${resp.status})`, body.details);
  }
  return body as T;
}

/** Fire-and-forget ping so a sleeping free-tier server starts while the user fills the form. */
export function wakeServer(): void {
  fetch(`${BASE}/api/health/`).catch(() => undefined);
}

export function searchPlaces(query: string, signal?: AbortSignal): Promise<{ results: Place[] }> {
  return request(`/api/geocode/?q=${encodeURIComponent(query)}`, { signal });
}

export function planTrip(req: PlanRequest, signal?: AbortSignal): Promise<TripPlan> {
  return request("/api/plan/", { method: "POST", body: JSON.stringify(req), signal });
}

export function fetchHeatmap(plan: TripPlan, signal?: AbortSignal): Promise<HeatmapData> {
  return request("/api/heatmap/", {
    method: "POST",
    body: JSON.stringify({ points: plan.corridor.points, departure: plan.departure, load_lbs: plan.load_lbs }),
    signal,
  });
}

/** Turns DRF's {field: [messages]} into one readable line. */
export function describeError(err: unknown): string {
  if (!(err instanceof ApiError)) return "Something went wrong.";
  if (!err.details) return err.message;
  const parts: string[] = [];
  const walk = (value: unknown, path: string) => {
    if (Array.isArray(value)) value.forEach((v) => (typeof v === "string" ? parts.push(`${path}: ${v}`) : walk(v, path)));
    else if (value && typeof value === "object")
      Object.entries(value).forEach(([k, v]) => walk(v, k === "non_field_errors" ? path : k.replace(/_/g, " ")));
  };
  walk(err.details, "");
  return parts.length ? parts.join(" · ") : err.message;
}
