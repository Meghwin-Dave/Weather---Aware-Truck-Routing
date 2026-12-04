import L from "leaflet";
import { useEffect } from "react";
import { Popup, useMap } from "react-leaflet";
import type { Checkpoint, RouteOption, TripPlan } from "../../api/types";
import { CheckpointDetails } from "./CheckpointDetails";

/** Fit the map to every route whenever a new plan arrives. */
export function FitToPlan({ plan }: { plan: TripPlan }) {
  const map = useMap();
  useEffect(() => {
    const bounds = L.latLngBounds([]);
    plan.routes.forEach((r) => r.path.forEach(([lat, lon]) => bounds.extend([lat, lon])));
    if (bounds.isValid()) map.flyToBounds(bounds, { padding: [40, 40], duration: 0.8 });
  }, [plan, map]);
  return null;
}

export interface CheckpointFocus {
  route: RouteOption;
  checkpoint: Checkpoint;
  nonce: number;
}

/** Pan to a checkpoint picked in the table and open its details. */
export function FocusController({ focus }: { focus: CheckpointFocus | null }) {
  const map = useMap();
  useEffect(() => {
    if (!focus) return;
    const { lat, lon } = focus.checkpoint;
    map.flyTo([lat, lon], Math.max(map.getZoom(), 8), { duration: 0.6 });
  }, [focus, map]);
  if (!focus) return null;
  return (
    <Popup key={focus.nonce} position={[focus.checkpoint.lat, focus.checkpoint.lon]} offset={[0, -4]}>
      <CheckpointDetails route={focus.route} checkpoint={focus.checkpoint} />
    </Popup>
  );
}
