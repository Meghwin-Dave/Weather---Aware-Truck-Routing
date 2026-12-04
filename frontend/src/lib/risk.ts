import type { RiskLevel } from "../api/types";

export const LEVELS: { level: RiskLevel; label: string; color: string }[] = [
  { level: 0, label: "Low", color: "#2f9e5f" },
  { level: 1, label: "Moderate", color: "#e8b923" },
  { level: 2, label: "High", color: "#f07b1d" },
  { level: 3, label: "Severe", color: "#d62839" },
  { level: 4, label: "No Travel", color: "#6b2d8f" },
];
export const UNKNOWN_COLOR = "#98a2ad";

export const levelColor = (level: RiskLevel | null | undefined) =>
  level == null ? UNKNOWN_COLOR : LEVELS[level].color;
export const levelLabel = (level: RiskLevel | null | undefined) =>
  level == null ? "No data" : LEVELS[level].label;

/** Heatmap layers. Thresholds mirror backend/planner/domain/risk.py (raw weather, before load rules). */
export type HeatMetric = "risk" | "wind_mph" | "rain_in_hr" | "snow_in_hr";

interface MetricSpec {
  label: string;
  unit: string;
  /** Lower bounds of Moderate, High, Severe, and the No Travel boundary. */
  bands?: [number, number, number, number];
  /** true when the No Travel bound is "≥" (wind), false when ">" (rain, snow). */
  noTravelInclusive?: boolean;
}

export const METRICS: Record<HeatMetric, MetricSpec> = {
  risk: { label: "Risk (incl. load)", unit: "" },
  wind_mph: { label: "Wind", unit: "mph", bands: [25, 35, 45, 55], noTravelInclusive: true },
  rain_in_hr: { label: "Rain", unit: "in/hr", bands: [0.1, 0.25, 0.5, 1.0], noTravelInclusive: false },
  snow_in_hr: { label: "Snow", unit: "in/hr", bands: [0.5, 1.0, 2.0, 3.0], noTravelInclusive: false },
};

/** A fast classifier for one metric (called once per heatmap pixel). */
export function classifierFor(metric: HeatMetric): (value: number) => RiskLevel {
  const spec = METRICS[metric];
  if (!spec.bands) return (v) => (v < 0.5 ? 0 : v < 1.5 ? 1 : v < 2.5 ? 2 : v < 3.5 ? 3 : 4);
  const [m, h, s, nt] = spec.bands;
  const inclusive = spec.noTravelInclusive;
  return (v) => ((inclusive ? v >= nt : v > nt) ? 4 : v >= s ? 3 : v >= h ? 2 : v >= m ? 1 : 0);
}

/** Risk level for a (possibly interpolated) heatmap value. */
export const classify = (metric: HeatMetric, value: number): RiskLevel => classifierFor(metric)(value);

export function legendRanges(metric: HeatMetric): string[] {
  const spec = METRICS[metric];
  if (!spec.bands) return LEVELS.map(() => "");
  const [m, h, s, nt] = spec.bands;
  const u = spec.unit;
  return [`< ${m}`, `${m}–${h}`, `${h}–${s}`, `${s}–${nt}`, `${spec.noTravelInclusive ? "≥" : ">"} ${nt} ${u}`];
}
