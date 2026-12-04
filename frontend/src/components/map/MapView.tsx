import L from "leaflet";
import { useEffect, useState } from "react";
import { MapContainer, Marker, Pane, TileLayer, Tooltip, ZoomControl } from "react-leaflet";
import type { HeatmapData, TripPlan } from "../../api/types";
import type { HeatMetric } from "../../lib/risk";
import { HeatmapLayer } from "./HeatmapLayer";
import { type CheckpointFocus, FitToPlan, FocusController } from "./MapControllers";
import { CheckpointLayer, RouteLayers } from "./RouteLayers";
import { TimelinePanel } from "./TimelinePanel";
import { TruckMarkers } from "./TruckMarkers";

interface Props {
  plan: TripPlan | null;
  heatmap: HeatmapData | null;
  heatStatus: "idle" | "loading" | "ready" | "error";
  selectedId: string;
  onSelectRoute: (id: string) => void;
  focus: CheckpointFocus | null;
  loading: boolean;
}

const endpointIcon = (kind: "start" | "end") =>
  L.divIcon({ className: "", html: `<div class="endpoint endpoint--${kind}"></div>`, iconSize: [18, 18], iconAnchor: [9, 9] });
const ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas";
const START_ICON = endpointIcon("start");
const END_ICON = endpointIcon("end");

export function MapView({ plan, heatmap, heatStatus, selectedId, onSelectRoute, focus, loading }: Props) {
  const [hour, setHour] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [metric, setMetric] = useState<HeatMetric>("risk");
  const [showHeat, setShowHeat] = useState(true);

  // New plan: rewind the timeline.
  useEffect(() => {
    setHour(0);
    setPlaying(false);
  }, [plan]);

  // Picking a checkpoint moves the slider to when the truck gets there.
  useEffect(() => {
    if (!focus || !plan) return;
    const h = (new Date(focus.checkpoint.eta).getTime() - new Date(plan.departure).getTime()) / 3600_000;
    if (h >= 0 && h <= 48) {
      setPlaying(false);
      setHour(h);
    }
  }, [focus, plan]);

  return (
    <div className="map-wrap">
      {/* fadeAnimation off: Leaflet otherwise keeps old-zoom label tiles until a fade finishes. */}
      <MapContainer
        center={[39.5, -98.35]}
        zoom={4}
        minZoom={3}
        preferCanvas
        zoomControl={false}
        fadeAnimation={false}
        className="map"
      >
        <TileLayer
          attribution='Basemap &copy; Esri · Routing: <a href="https://project-osrm.org/">OSRM</a> / &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> · Weather: <a href="https://open-meteo.com/">Open-Meteo</a>'
          url={`${ESRI}/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}`}
          maxZoom={16}
        />
        <ZoomControl position="topright" />
        <Pane name="heat" style={{ zIndex: 350, pointerEvents: "none" }} />
        {/* Place names sit above the heatmap so they stay readable. */}
        <Pane name="labels" style={{ zIndex: 380, pointerEvents: "none" }}>
          <TileLayer url={`${ESRI}/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}`} maxZoom={16} />
        </Pane>
        <Pane name="routes" style={{ zIndex: 420 }} />
        <Pane name="checkpoints" style={{ zIndex: 440 }} />

        {plan && heatmap && showHeat && (
          <HeatmapLayer data={heatmap} cellMiles={plan.corridor.cell_mi} metric={metric} hour={hour} />
        )}
        {plan && (
          <>
            <FitToPlan plan={plan} />
            <RouteLayers routes={plan.routes} selectedId={selectedId} onSelect={onSelectRoute} />
            <CheckpointLayer
              routes={plan.routes}
              selectedId={selectedId}
              onSelect={onSelectRoute}
              intervalMiles={plan.interval_miles}
            />
            <TruckMarkers routes={plan.routes} hour={hour} selectedId={selectedId} />
            <Marker position={[plan.origin.lat, plan.origin.lon]} icon={START_ICON}>
              <Tooltip direction="left" offset={[-10, 0]}>Origin: {plan.origin.label}</Tooltip>
            </Marker>
            <Marker position={[plan.destination.lat, plan.destination.lon]} icon={END_ICON}>
              <Tooltip direction="right" offset={[10, 0]}>Destination: {plan.destination.label}</Tooltip>
            </Marker>
            <FocusController focus={focus} />
          </>
        )}
      </MapContainer>

      {plan && (
        <TimelinePanel
          departure={plan.departure}
          hour={hour}
          onHour={setHour}
          playing={playing}
          onPlaying={setPlaying}
          metric={metric}
          onMetric={setMetric}
          showHeat={showHeat}
          onShowHeat={setShowHeat}
          heatStatus={heatStatus}
        />
      )}
      {loading && (
        <div className="map-loading">
          <span className="spinner spinner--dark" aria-hidden /> Routing and sampling forecasts at each checkpoint…
        </div>
      )}
      {!plan && !loading && (
        <div className="map-empty">Enter a trip to compare three routes by weather risk and travel time.</div>
      )}
    </div>
  );
}
