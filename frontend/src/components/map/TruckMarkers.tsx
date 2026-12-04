import L from "leaflet";
import { useMemo } from "react";
import { Marker, Tooltip } from "react-leaflet";
import type { RouteOption } from "../../api/types";
import { positionAt } from "../../lib/timeline";

const icon = (id: string, selected: boolean, arrived: boolean) =>
  L.divIcon({
    className: "",
    html: `<div class="truck ${selected ? "truck--selected" : ""} ${arrived ? "truck--arrived" : ""}">${id}</div>`,
    iconSize: [26, 26],
    iconAnchor: [13, 13],
  });

/** Where each truck would be at the slider time, so weather and position line up. */
export function TruckMarkers({ routes, hour, selectedId }: { routes: RouteOption[]; hour: number; selectedId: string }) {
  const seconds = hour * 3600;
  return (
    <>
      {routes.map((r) => (
        <Truck key={r.id} route={r} seconds={seconds} selected={r.id === selectedId} />
      ))}
    </>
  );
}

function Truck({ route, seconds, selected }: { route: RouteOption; seconds: number; selected: boolean }) {
  const arrived = seconds >= route.duration_s;
  const markerIcon = useMemo(() => icon(route.id, selected, arrived), [route.id, selected, arrived]);
  const position = positionAt(route.path, seconds);
  return (
    <Marker position={position} icon={markerIcon} zIndexOffset={selected ? 1000 : 0} keyboard={false}>
      <Tooltip direction="top" offset={[0, -12]}>
        {route.label} — {arrived ? "arrived" : `${Math.round(progressMiles(route, seconds))} mi driven`}
      </Tooltip>
    </Marker>
  );
}

function progressMiles(route: RouteOption, seconds: number): number {
  const cps = route.checkpoints;
  const t0 = new Date(cps[0].eta).getTime() / 1000;
  for (let i = 1; i < cps.length; i++) {
    const a = new Date(cps[i - 1].eta).getTime() / 1000 - t0;
    const b = new Date(cps[i].eta).getTime() / 1000 - t0;
    if (seconds <= b) return cps[i - 1].mile + ((cps[i].mile - cps[i - 1].mile) * (seconds - a)) / Math.max(1, b - a);
  }
  return route.distance_mi;
}
