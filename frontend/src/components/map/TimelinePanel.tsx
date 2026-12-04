import { useEffect, useRef } from "react";
import { formatDateTime } from "../../lib/format";
import { LEVELS, legendRanges, METRICS, type HeatMetric } from "../../lib/risk";

const HOURS = 48;
const PLAY_SPEED_H_PER_S = 4;

interface Props {
  departure: string;
  hour: number;
  onHour: (h: number) => void;
  playing: boolean;
  onPlaying: (p: boolean) => void;
  metric: HeatMetric;
  onMetric: (m: HeatMetric) => void;
  showHeat: boolean;
  onShowHeat: (v: boolean) => void;
  heatStatus: "idle" | "loading" | "ready" | "error";
}

export function TimelinePanel(p: Props) {
  usePlayback(p.playing, p.hour, p.onHour, p.onPlaying);
  const at = new Date(new Date(p.departure).getTime() + p.hour * 3600_000);

  return (
    <div className="timeline" onMouseDown={(e) => e.stopPropagation()}>
      <div className="timeline__top">
        <div className="timeline__metric" role="radiogroup" aria-label="Heatmap layer">
          {(Object.keys(METRICS) as HeatMetric[]).map((m) => (
            <button
              key={m}
              type="button"
              role="radio"
              aria-checked={p.metric === m}
              className={p.metric === m ? "is-on" : ""}
              onClick={() => p.onMetric(m)}
            >
              {METRICS[m].label}
            </button>
          ))}
        </div>
        <label className="toggle">
          <input type="checkbox" checked={p.showHeat} onChange={(e) => p.onShowHeat(e.target.checked)} />
          Heatmap
        </label>
        <span className="timeline__status">
          {p.heatStatus === "loading" && (
            <>
              <span className="spinner spinner--dark" aria-hidden /> Loading corridor forecast…
            </>
          )}
          {p.heatStatus === "error" && <span className="error-text">Heatmap unavailable</span>}
        </span>
      </div>

      <div className="timeline__row">
        <button
          type="button"
          className="play-btn"
          aria-label={p.playing ? "Pause" : "Play forecast"}
          onClick={() => {
            if (!p.playing && p.hour >= HOURS) p.onHour(0);
            p.onPlaying(!p.playing);
          }}
        >
          {p.playing ? "❚❚" : "▶"}
        </button>
        <div className="timeline__slider">
          <input
            type="range"
            min={0}
            max={HOURS}
            step={0.25}
            value={p.hour}
            aria-label="Forecast hour after departure"
            onChange={(e) => {
              p.onPlaying(false);
              p.onHour(Number(e.target.value));
            }}
          />
          <div className="timeline__ticks" aria-hidden>
            {[0, 12, 24, 36, 48].map((h) => (
              <span key={h} style={{ left: `${(h / HOURS) * 100}%` }}>
                +{h}h
              </span>
            ))}
          </div>
        </div>
        <div className="timeline__time">
          <strong>+{p.hour.toFixed(1)} h</strong>
          <span>{formatDateTime(at)}</span>
        </div>
      </div>

      <div className="legend">
        {LEVELS.map((l, i) => (
          <span key={l.level} className="legend__item">
            <i style={{ background: l.color }} />
            {l.label}
            {legendRanges(p.metric)[i] && <em>{legendRanges(p.metric)[i]}</em>}
          </span>
        ))}
      </div>
    </div>
  );
}

/** Advances the hour with requestAnimationFrame while playing. */
function usePlayback(playing: boolean, hour: number, onHour: (h: number) => void, onPlaying: (p: boolean) => void) {
  const hourRef = useRef(hour);
  hourRef.current = hour;
  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const next = hourRef.current + ((now - last) / 1000) * PLAY_SPEED_H_PER_S;
      last = now;
      if (next >= HOURS) {
        onHour(HOURS);
        onPlaying(false);
        return;
      }
      onHour(next);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, onHour, onPlaying]);
}
