import { useEffect, useMemo, useRef } from "react";
import { useMap } from "react-leaflet";
import type { HeatmapData } from "../../api/types";
import { FieldHeatLayer } from "../../lib/FieldHeatLayer";
import { classifierFor, type HeatMetric } from "../../lib/risk";
import { flattenSeries, valuesAtHour } from "../../lib/timeline";

interface Props {
  data: HeatmapData;
  cellMiles: number;
  metric: HeatMetric;
  hour: number;
}

/** React wrapper around the canvas heat layer. Slider moves only re-run the cheap draw. */
export function HeatmapLayer({ data, cellMiles, metric, hour }: Props) {
  const map = useMap();
  const layer = useRef<FieldHeatLayer | null>(null);

  useEffect(() => {
    const l = new FieldHeatLayer("heat").addTo(map);
    layer.current = l;
    return () => {
      l.remove();
      layer.current = null;
    };
  }, [map]);

  const series = useMemo(() => {
    const rows = metric === "risk" ? data.risk : data[metric];
    return flattenSeries(rows, data.hours);
  }, [data, metric]);
  const frame = useMemo(() => new Float32Array(data.points.length), [data]);
  const classify = useMemo(() => classifierFor(metric), [metric]);

  useEffect(() => {
    layer.current?.setPoints(data.points, cellMiles);
  }, [data, cellMiles]);

  useEffect(() => {
    valuesAtHour(series, data.points.length, data.hours, hour, frame);
    layer.current?.setValues(frame, classify);
  }, [series, frame, data, hour, classify]);

  return null;
}
