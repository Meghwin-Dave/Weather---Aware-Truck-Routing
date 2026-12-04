import type { Checkpoint, RouteOption } from "../../api/types";
import { formatDateTime, formatNumber } from "../../lib/format";
import { levelColor, levelLabel } from "../../lib/risk";

export function CheckpointDetails({ route, checkpoint: c }: { route: RouteOption; checkpoint: Checkpoint }) {
  const w = c.weather;
  return (
    <div className="cp-popup">
      <div className="cp-popup__head">
        <span className="route-badge route-badge--sm">{route.id}</span>
        <strong>Mile {Math.round(c.mile)}</strong>
        <span className="level-pill" style={{ background: levelColor(c.level) }}>
          {levelLabel(c.level)}
        </span>
      </div>
      <div className="cp-popup__eta">ETA {formatDateTime(c.eta)}</div>
      {w ? (
        <table>
          <tbody>
            <Row label="Conditions" value={w.description ?? "—"} />
            <Row label="Wind" value={formatNumber(w.wind_mph, 0, "mph")} level={c.factors?.wind} note={`gusts ${formatNumber(w.gust_mph, 0)}`} />
            <Row label="Rain" value={formatNumber(w.rain_in_hr, 2, "in/hr")} level={c.factors?.rain} />
            <Row label="Snow" value={formatNumber(w.snow_in_hr, 2, "in/hr")} level={c.factors?.snow} />
            <Row label="Temp" value={formatNumber(w.temp_f, 0, "°F")} />
          </tbody>
        </table>
      ) : (
        <p className="muted">No forecast for this time.</p>
      )}
      {c.load_note && <p className="cp-popup__note">Load rule: {c.load_note}</p>}
    </div>
  );
}

function Row({ label, value, level, note }: { label: string; value: string; level?: number | null; note?: string }) {
  return (
    <tr>
      <th>{label}</th>
      <td>
        {value}
        {note && <span className="muted"> ({note})</span>}
      </td>
      <td>
        {level != null && (
          <span className="dot" style={{ background: levelColor(level as 0) }} title={levelLabel(level as 0)} />
        )}
      </td>
    </tr>
  );
}
