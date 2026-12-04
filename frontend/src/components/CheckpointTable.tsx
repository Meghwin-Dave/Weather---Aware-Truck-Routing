import { memo } from "react";
import type { Checkpoint, RouteOption } from "../api/types";
import { formatNumber, formatTime } from "../lib/format";
import { levelColor, levelLabel } from "../lib/risk";

interface Props {
  route: RouteOption;
  focusedIndex: number | null;
  onFocus: (checkpoint: Checkpoint) => void;
}

export const CheckpointTable = memo(function CheckpointTable({ route, focusedIndex, onFocus }: Props) {
  return (
    <section className="checkpoints">
      <h2>
        {route.label} checkpoints <span className="muted">({route.checkpoints.length})</span>
      </h2>
      <div className="checkpoints__scroll">
        <table>
          <thead>
            <tr>
              <th>Mile</th>
              <th>ETA</th>
              <th>Risk</th>
              <th title="Sustained wind, mph">Wind</th>
              <th title="Rain, in/hr">Rain</th>
              <th title="Snow, in/hr">Snow</th>
            </tr>
          </thead>
          <tbody>
            {route.checkpoints.map((c) => (
              <tr
                key={c.index}
                className={c.index === focusedIndex ? "is-focused" : ""}
                onClick={() => onFocus(c)}
                tabIndex={0}
                onKeyDown={(e) => e.key === "Enter" && onFocus(c)}
              >
                <td>{Math.round(c.mile)}</td>
                <td>{formatTime(c.eta)}</td>
                <td>
                  <span className="level-pill" style={{ background: levelColor(c.level) }}>
                    {levelLabel(c.level)}
                  </span>
                </td>
                <td className={c.drivers.includes("wind") ? "is-driver" : ""}>{formatNumber(c.weather?.wind_mph)}</td>
                <td className={c.drivers.includes("rain") ? "is-driver" : ""}>
                  {formatNumber(c.weather?.rain_in_hr, 2)}
                </td>
                <td className={c.drivers.includes("snow") ? "is-driver" : ""}>
                  {formatNumber(c.weather?.snow_in_hr, 2)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
});
