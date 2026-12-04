/** Position along a route polyline whose vertices carry seconds-from-departure. */
export function positionAt(path: [number, number, number][], seconds: number): [number, number] {
  if (path.length === 0) return [0, 0];
  if (seconds <= path[0][2]) return [path[0][0], path[0][1]];
  const last = path[path.length - 1];
  if (seconds >= last[2]) return [last[0], last[1]];
  let lo = 0;
  let hi = path.length - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (path[mid][2] <= seconds) lo = mid;
    else hi = mid;
  }
  const [aLat, aLon, aS] = path[lo];
  const [bLat, bLon, bS] = path[hi];
  const t = bS === aS ? 0 : (seconds - aS) / (bS - aS);
  return [aLat + (bLat - aLat) * t, aLon + (bLon - aLon) * t];
}

/**
 * Flattens [point][hour] arrays to a Float32Array (NaN = missing) so the
 * slider can read any fractional hour without allocating.
 */
export function flattenSeries(rows: (number | null)[][], hours: number): Float32Array {
  const stride = hours + 1;
  const out = new Float32Array(rows.length * stride);
  rows.forEach((row, p) => {
    for (let h = 0; h < stride; h++) out[p * stride + h] = row[h] ?? NaN;
  });
  return out;
}

/** Linear interpolation between hourly values; one missing side falls back to the other. */
export function valuesAtHour(series: Float32Array, nPoints: number, hours: number, hour: number, out: Float32Array) {
  const stride = hours + 1;
  const clamped = Math.min(Math.max(hour, 0), hours);
  const h0 = Math.floor(clamped);
  const h1 = Math.min(h0 + 1, hours);
  const t = clamped - h0;
  for (let p = 0; p < nPoints; p++) {
    const a = series[p * stride + h0];
    const b = series[p * stride + h1];
    out[p] = Number.isNaN(a) ? b : Number.isNaN(b) ? a : a + (b - a) * t;
  }
  return out;
}
