import type { LatLngExpression } from "leaflet";
import { memo, useMemo, useState } from "react";
import { CircleMarker, Polyline, Popup, Tooltip, useMap, useMapEvents } from "react-leaflet";
import type { RouteOption } from "../../api/types";
import { formatDuration, formatMiles } from "../../lib/format";
import { levelColor } from "../../lib/risk";
import { CheckpointDetails } from "./CheckpointDetails";

interface Props {
  routes: RouteOption[];
  selectedId: string;
  onSelect: (id: string) => void;
}

/** All routes: the selected one coloured by risk, the others muted and clickable. */
export const RouteLayers = memo(function RouteLayers({ routes, selectedId, onSelect }: Props) {
  const selected = routes.find((r) => r.id === selectedId);
  return (
    <>
      {routes
        .filter((r) => r.id !== selectedId)
        .map((r) => (
          <MutedRoute key={r.id} route={r} onSelect={onSelect} />
        ))}
      {selected && <SelectedRoute route={selected} />}
    </>
  );
});

function RouteTooltip({ route }: { route: RouteOption }) {
  const m = route.summary.miles_by_level;
  return (
    <Tooltip sticky>
      <strong>{route.label}</strong>
      {route.recommended && " · Recommended"}
      <br />
      {formatMiles(route.distance_mi)} · {formatDuration(route.duration_s)}
      <br />
      Severe {Math.round(m.severe + m.no_travel)} mi · High {Math.round(m.high)} mi
    </Tooltip>
  );
}

function MutedRoute({ route, onSelect }: { route: RouteOption; onSelect: (id: string) => void }) {
  const positions = useMemo(() => route.path.map(([lat, lon]) => [lat, lon] as LatLngExpression), [route]);
  const handlers = useMemo(() => ({ click: () => onSelect(route.id) }), [onSelect, route.id]);
  return (
    <Polyline
      pane="routes"
      positions={positions}
      pathOptions={{ color: "#4b5d6e", weight: 5, opacity: 0.5, lineCap: "round" }}
      eventHandlers={handlers}
    >
      <RouteTooltip route={route} />
    </Polyline>
  );
}

function SelectedRoute({ route }: { route: RouteOption }) {
  const casing = useMemo(() => route.path.map(([lat, lon]) => [lat, lon] as LatLngExpression), [route]);
  return (
    <>
      <Polyline pane="routes" positions={casing} pathOptions={{ color: "#0b2730", weight: 11, opacity: 0.85 }}>
        <RouteTooltip route={route} />
      </Polyline>
      {route.risk_segments.map((seg, i) => (
        <Polyline
          key={i}
          pane="routes"
          positions={seg.path}
          interactive={false}
          pathOptions={{ color: levelColor(seg.level), weight: 6, opacity: 1, lineCap: "butt" }}
        />
      ))}
    </>
  );
}

/**
 * Screen distance between neighbouring checkpoints, so dots can shrink when
 * zoomed out instead of hiding the route line under them.
 */
function useCheckpointSpacingPx(intervalMiles: number): number {
  const map = useMap();
  const measure = () => {
    const c = map.getCenter();
    const a = map.latLngToContainerPoint(c);
    const b = map.latLngToContainerPoint([c.lat + intervalMiles / 69, c.lng]);
    return Math.abs(a.y - b.y);
  };
  const [px, setPx] = useState(measure);
  useMapEvents({ zoomend: () => setPx(measure()) });
  return px;
}

/** Checkpoint dots for every route; the selected route's are larger and on top. */
export const CheckpointLayer = memo(function CheckpointLayer({
  routes,
  selectedId,
  onSelect,
  intervalMiles,
}: Props & { intervalMiles: number }) {
  const spacing = useCheckpointSpacingPx(intervalMiles);
  const selRadius = Math.min(6, Math.max(2.5, spacing * 0.22));
  const otherRadius = Math.max(1.5, selRadius * 0.55);
  const ordered = [...routes].sort((a, b) => Number(a.id === selectedId) - Number(b.id === selectedId));
  return (
    <>
      {ordered.map((route) => {
        const isSel = route.id === selectedId;
        return route.checkpoints.map((c) => (
          <CircleMarker
            key={`${route.id}-${c.index}`}
            pane="checkpoints"
            center={[c.lat, c.lon]}
            radius={isSel ? selRadius : otherRadius}
            pathOptions={{
              color: isSel ? "#ffffff" : "#33424f",
              weight: isSel ? (selRadius > 4 ? 2 : 1) : 0.5,
              fillColor: levelColor(c.level),
              fillOpacity: isSel ? 1 : 0.7,
              opacity: isSel ? 1 : 0.6,
            }}
            eventHandlers={isSel ? undefined : { click: () => onSelect(route.id) }}
          >
            {isSel && (
              <Popup>
                <CheckpointDetails route={route} checkpoint={c} />
              </Popup>
            )}
          </CircleMarker>
        ));
      })}
    </>
  );
});
