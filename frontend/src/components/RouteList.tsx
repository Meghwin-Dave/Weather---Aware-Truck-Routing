import { memo } from "react";
import type { Checkpoint, Recommendation, RouteOption } from "../api/types";
import { formatDuration, formatMiles, formatTime } from "../lib/format";
import { LEVELS, levelColor, levelLabel } from "../lib/risk";

interface Props {
  routes: RouteOption[];
  recommendation: Recommendation;
  selectedId: string;
  onSelect: (id: string) => void;
}

export const RouteList = memo(function RouteList({ routes, recommendation, selectedId, onSelect }: Props) {
  const best = routes.find((r) => r.id === recommendation.route_id)!;
  return (
    <section className="routes" aria-label="Route options">
      <div className="recommendation">
        <div className="recommendation__title">
          Recommended: <strong>{best.label}</strong>
        </div>
        <ul>
          {recommendation.reasons.map((r) => (
            <li key={r.route_id}>{r.text}</li>
          ))}
        </ul>
      </div>
      {routes.map((route) => (
        <RouteCard key={route.id} route={route} selected={route.id === selectedId} onSelect={onSelect} />
      ))}
    </section>
  );
});

function RouteCard({
  route,
  selected,
  onSelect,
}: {
  route: RouteOption;
  selected: boolean;
  onSelect: (id: string) => void;
}) {
  const s = route.summary;
  const m = s.miles_by_level;
  return (
    <button
      type="button"
      className={`route-card ${selected ? "is-selected" : ""}`}
      onClick={() => onSelect(route.id)}
      aria-pressed={selected}
    >
      <div className="route-card__head">
        <span className="route-badge">{route.id}</span>
        <span className="route-card__name">{route.label}</span>
        {route.recommended && <span className="chip chip--good">Recommended</span>}
        <span className="route-card__max" style={{ color: levelColor(s.max_level) }}>
          Max: {levelLabel(s.max_level)}
        </span>
      </div>
      <div className="route-card__stats">
        <Stat label="Distance" value={formatMiles(route.distance_mi)} />
        <Stat label="Drive time" value={formatDuration(route.duration_s)} />
        <Stat label="Arrive" value={formatTime(route.arrival)} />
        <Stat label="Avg risk" value={s.average_risk == null ? "—" : s.average_risk.toFixed(2)} />
      </div>
      <RiskStrip checkpoints={route.checkpoints} total={route.distance_mi} />
      <div className="route-card__miles">
        <MilesChip label="No Travel" miles={m.no_travel} level={4} />
        <MilesChip label="Severe" miles={m.severe} level={3} />
        <MilesChip label="High" miles={m.high} level={2} />
        <MilesChip label="Moderate" miles={m.moderate} level={1} />
        {s.unknown_miles > 0 && <span className="muted">{Math.round(s.unknown_miles)} mi no data</span>}
      </div>
    </button>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="stat">
      <span className="stat__label">{label}</span>
      <span className="stat__value">{value}</span>
    </div>
  );
}

function MilesChip({ label, miles, level }: { label: string; miles: number; level: 1 | 2 | 3 | 4 }) {
  if (miles <= 0) return null;
  return (
    <span className="miles-chip">
      <i style={{ background: LEVELS[level].color }} />
      {Math.round(miles)} mi {label}
    </span>
  );
}

/** The route as a bar: each checkpoint colours the stretch of road nearest to it. */
export function RiskStrip({ checkpoints, total }: { checkpoints: Checkpoint[]; total: number }) {
  if (!checkpoints.length || total <= 0) return null;
  return (
    <div className="risk-strip" role="img" aria-label="Risk along the route">
      {checkpoints.map((c, i) => {
        const start = i === 0 ? 0 : (checkpoints[i - 1].mile + c.mile) / 2;
        const end = i === checkpoints.length - 1 ? total : (c.mile + checkpoints[i + 1].mile) / 2;
        return (
          <span
            key={c.index}
            style={{ width: `${((end - start) / total) * 100}%`, background: levelColor(c.level) }}
            title={`Mile ${Math.round(c.mile)}: ${levelLabel(c.level)}`}
          />
        );
      })}
    </div>
  );
}
