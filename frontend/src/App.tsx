import { useCallback, useEffect, useRef, useState } from "react";
import { describeError, fetchHeatmap, planTrip, wakeServer } from "./api/client";
import type { Checkpoint, HeatmapData, PlanRequest, TripPlan } from "./api/types";
import { CheckpointTable } from "./components/CheckpointTable";
import type { CheckpointFocus } from "./components/map/MapControllers";
import { MapView } from "./components/map/MapView";
import { RouteList } from "./components/RouteList";
import { TripForm } from "./components/TripForm";
import { formatDateTime } from "./lib/format";

type HeatStatus = "idle" | "loading" | "ready" | "error";

export default function App() {
  const [plan, setPlan] = useState<TripPlan | null>(null);
  const [heatmap, setHeatmap] = useState<HeatmapData | null>(null);
  const [heatStatus, setHeatStatus] = useState<HeatStatus>("idle");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState("");
  const [focus, setFocus] = useState<CheckpointFocus | null>(null);
  const inflight = useRef<AbortController | null>(null);

  useEffect(wakeServer, []);

  const submit = useCallback(async (req: PlanRequest) => {
    inflight.current?.abort();
    const ctrl = new AbortController();
    inflight.current = ctrl;
    setLoading(true);
    setError(null);
    setFocus(null);
    try {
      const result = await planTrip(req, ctrl.signal);
      setPlan(result);
      setSelectedId(result.recommendation.route_id);
      setHeatmap(null);
      setHeatStatus("loading");
      setLoading(false);
      // The heatmap loads after the routes are drawn, so the first paint isn't delayed.
      try {
        setHeatmap(await fetchHeatmap(result, ctrl.signal));
        setHeatStatus("ready");
      } catch (err) {
        if ((err as Error).name !== "AbortError") setHeatStatus("error");
      }
    } catch (err) {
      if ((err as Error).name === "AbortError") return;
      setError(describeError(err));
      setLoading(false);
    }
  }, []);

  const selectRoute = useCallback((id: string) => {
    setSelectedId(id);
    setFocus(null);
  }, []);

  const selected = plan?.routes.find((r) => r.id === selectedId) ?? null;
  const focusCheckpoint = useCallback(
    (c: Checkpoint) => selected && setFocus({ route: selected, checkpoint: c, nonce: Date.now() }),
    [selected],
  );

  return (
    <div className="app">
      <aside className="sidebar">
        <header className="brand">
          <img src="/truck.svg" alt="" width={28} height={28} />
          <div>
            <h1>Weather-Aware Truck Routing</h1>
            <p>Three routes, checked against the forecast at the time you'll be there.</p>
          </div>
        </header>

        <TripForm loading={loading} onSubmit={submit} />

        {error && (
          <div className="alert" role="alert">
            {error}
          </div>
        )}

        {plan && (
          <>
            <div className="trip-meta">
              Departing {formatDateTime(plan.departure)} · {plan.load_lbs.toLocaleString()} lb · checkpoints every{" "}
              {plan.interval_miles} mi · trucks capped at {plan.truck_max_speed_mph} mph
            </div>
            <RouteList
              routes={plan.routes}
              recommendation={plan.recommendation}
              selectedId={selectedId}
              onSelect={selectRoute}
            />
            {selected && (
              <CheckpointTable
                route={selected}
                focusedIndex={focus?.route.id === selected.id ? focus.checkpoint.index : null}
                onFocus={focusCheckpoint}
              />
            )}
          </>
        )}
      </aside>

      <main className="main">
        <MapView
          plan={plan}
          heatmap={heatmap}
          heatStatus={heatStatus}
          selectedId={selectedId}
          onSelectRoute={selectRoute}
          focus={focus}
          loading={loading}
        />
      </main>
    </div>
  );
}
