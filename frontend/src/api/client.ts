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
  return postWithWeather("/api/plan/", req, signal);
}

export function fetchHeatmap(plan: TripPlan, signal?: AbortSignal): Promise<HeatmapData> {
  const body = { points: plan.corridor.points, departure: plan.departure, load_lbs: plan.load_lbs };
  return postWithWeather("/api/heatmap/", body, signal);
}

/**
 * Weather relay. Open-Meteo limits free use per IP, and free hosts share one
 * outbound IP, so the API never calls it directly. It answers with the
 * forecast URLs it needs; we fetch them from this browser (the visitor's own
 * IP and quota) and post the raw responses back. All weather logic stays on
 * the server. See backend/planner/clients/open_meteo.py.
 */
const OPEN_METEO_PREFIX = "https://api.open-meteo.com/v1/forecast?";
const MAX_ROUNDS = 3;

async function postWithWeather<T>(path: string, body: object, signal?: AbortSignal): Promise<T> {
  const forecasts: Record<string, unknown> = {};
  for (let round = 0; round < MAX_ROUNDS; round++) {
    const result = await request<T | { weather_requests: string[] }>(path, {
      method: "POST",
      body: JSON.stringify({ ...body, forecasts }),
      signal,
    });
    if (!(result && typeof result === "object" && "weather_requests" in result)) return result as T;
    const urls = result.weather_requests.filter((u) => u.startsWith(OPEN_METEO_PREFIX));
    const responses = await Promise.all(urls.map((u) => fetchForecast(u, signal)));
    urls.forEach((u, i) => (forecasts[u] = responses[i]));
  }
  throw new ApiError("Couldn't load the weather forecast. Please try again.");
}

async function fetchForecast(url: string, signal?: AbortSignal): Promise<unknown> {
  let resp: Response;
  try {
    resp = await fetch(url, { signal });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError("Can't reach the weather service (Open-Meteo). Check your connection.");
  }
  const data = await resp.json().catch(() => null);
  if (!resp.ok) {
    const reason = data && typeof data === "object" && "reason" in data ? String(data.reason) : `HTTP ${resp.status}`;
    throw new ApiError(`Weather service: ${reason}`);
  }
  return data;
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
