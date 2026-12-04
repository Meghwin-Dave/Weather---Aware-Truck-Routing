/** Shapes returned by the Django API (see backend/planner/services). */

/** 0 Low, 1 Moderate, 2 High, 3 Severe, 4 No Travel; null = no forecast data. */
export type RiskLevel = 0 | 1 | 2 | 3 | 4;

export interface Place {
  label: string;
  lat: number;
  lon: number;
}

export interface CheckpointWeather {
  wind_mph: number | null;
  gust_mph: number | null;
  rain_in_hr: number | null;
  snow_in_hr: number | null;
  temp_f: number | null;
  description: string | null;
}

export interface Checkpoint {
  index: number;
  mile: number;
  lat: number;
  lon: number;
  eta: string;
  weather: CheckpointWeather | null;
  level: RiskLevel | null;
  factors: { wind: RiskLevel | null; rain: RiskLevel | null; snow: RiskLevel | null } | null;
  drivers: string[];
  load_note: string | null;
}

export interface RouteSummary {
  miles_by_level: { low: number; moderate: number; high: number; severe: number; no_travel: number };
  unknown_miles: number;
  average_risk: number | null;
  max_level: RiskLevel | null;
}

export interface RouteOption {
  id: string;
  label: string;
  source: string;
  rank: number;
  recommended: boolean;
  distance_mi: number;
  duration_s: number;
  arrival: string;
  /** Simplified polyline: [lat, lon, seconds from departure]. */
  path: [number, number, number][];
  risk_segments: { level: RiskLevel | null; path: [number, number][] }[];
  checkpoints: Checkpoint[];
  summary: RouteSummary;
}

export interface Recommendation {
  route_id: string;
  reasons: { route_id: string; criterion: string; text: string }[];
}

export interface TripPlan {
  origin: Place;
  destination: Place;
  departure: string;
  load_lbs: number;
  interval_miles: number;
  truck_max_speed_mph: number;
  routes: RouteOption[];
  recommendation: Recommendation;
  corridor: { points: [number, number][]; cell_mi: number };
}

export interface HeatmapData {
  start: string;
  hours: number;
  points: [number, number][];
  /** [point][hour] */
  risk: (number | null)[][];
  wind_mph: (number | null)[][];
  rain_in_hr: (number | null)[][];
  snow_in_hr: (number | null)[][];
}

export interface PlaceInputValue {
  label: string;
  lat?: number;
  lon?: number;
}

export interface PlanRequest {
  origin: PlaceInputValue;
  destination: PlaceInputValue;
  departure: string;
  load_lbs: number;
  interval_miles: 10 | 25 | 50;
}
