import L from "leaflet";
import type { RiskLevel } from "../api/types";
import { LEVELS } from "./risk";

/**
 * A Leaflet layer that paints a smooth weather field from scattered samples.
 *
 * Each sample spreads its value with a Gaussian kernel, and every pixel shows
 * the weighted average of nearby samples, classified into a risk level. This
 * is a true interpolated field, unlike a density heatmap where overlapping
 * points add up. The field is computed on a coarse grid (a few screen pixels
 * per cell) and scaled up with bilinear smoothing, so a redraw takes a few
 * milliseconds and the forecast slider can scrub at full frame rate.
 */

const LEVEL_RGB = LEVELS.map(({ color }) => [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16)));
const LEVEL_ALPHA = [0.16, 0.42, 0.52, 0.6, 0.68];

export class FieldHeatLayer extends L.Layer {
  private canvas: HTMLCanvasElement | null = null;
  private buffer = document.createElement("canvas");
  private points: [number, number][] = [];
  private cellMiles = 10;
  private values: Float32Array = new Float32Array(0);
  private classify: (v: number) => RiskLevel = () => 0;
  private projected: Float32Array = new Float32Array(0);
  private cellPx = 10;
  private paneName: string;
  private sumW = new Float32Array(0);
  private sumWV = new Float32Array(0);
  private image: ImageData | null = null;

  constructor(pane: string) {
    super();
    this.paneName = pane;
  }

  setPoints(points: [number, number][], cellMiles: number) {
    this.points = points;
    this.cellMiles = cellMiles;
    this.project();
    return this;
  }

  /** values[i] belongs to points[i]; NaN means "no data". */
  setValues(values: Float32Array, classify: (v: number) => RiskLevel) {
    this.values = values;
    this.classify = classify;
    this.draw();
    return this;
  }

  onAdd(map: L.Map) {
    this.canvas = L.DomUtil.create("canvas", "field-heat-layer") as HTMLCanvasElement;
    if (map.options.zoomAnimation && L.Browser.any3d) L.DomUtil.addClass(this.canvas, "leaflet-zoom-animated");
    map.getPane(this.paneName)!.appendChild(this.canvas);
    map.on("moveend zoomend resize viewreset", this.reset, this);
    if (map.options.zoomAnimation) map.on("zoomanim", this.animateZoom, this);
    this.reset();
    return this;
  }

  onRemove(map: L.Map) {
    map.off("moveend zoomend resize viewreset", this.reset, this);
    map.off("zoomanim", this.animateZoom, this);
    this.canvas?.remove();
    this.canvas = null;
    return this;
  }

  private animateZoom(e: L.ZoomAnimEvent) {
    if (!this.canvas || !this._map) return;
    const scale = this._map.getZoomScale(e.zoom);
    // Same transform Leaflet's own ImageOverlay uses during zoom animation.
    const offset = (this._map as unknown as {
      _latLngBoundsToNewLayerBounds(b: L.LatLngBounds, z: number, c: L.LatLng): L.Bounds;
    })._latLngBoundsToNewLayerBounds(this._map.getBounds(), e.zoom, e.center).min!;
    L.DomUtil.setTransform(this.canvas, offset, scale);
  }

  private reset() {
    if (!this.canvas || !this._map) return;
    const map = this._map;
    const size = map.getSize();
    L.DomUtil.setPosition(this.canvas, map.containerPointToLayerPoint([0, 0]));
    if (this.canvas.width !== size.x || this.canvas.height !== size.y) {
      this.canvas.width = size.x;
      this.canvas.height = size.y;
    }
    this.project();
    this.draw();
  }

  private project() {
    const map = this._map;
    if (!map) return;
    this.projected = new Float32Array(this.points.length * 2);
    this.points.forEach(([lat, lon], i) => {
      const p = map.latLngToContainerPoint([lat, lon]);
      this.projected[i * 2] = p.x;
      this.projected[i * 2 + 1] = p.y;
    });
    // Screen size of one sample spacing, measured north-south at the map centre.
    const c = map.getCenter();
    const a = map.latLngToContainerPoint(c);
    const b = map.latLngToContainerPoint([c.lat + this.cellMiles / 69, c.lng]);
    this.cellPx = Math.max(2, Math.abs(a.y - b.y));
  }

  private draw() {
    const canvas = this.canvas;
    if (!canvas || !this._map) return;
    const ctx = canvas.getContext("2d")!;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const n = this.points.length;
    if (!n || this.values.length !== n) return;

    // Coarse grid: keep the kernel radius around 12 cells whatever the zoom.
    const step = Math.max(3, Math.ceil(this.cellPx / 12));
    const W = Math.ceil(canvas.width / step);
    const H = Math.ceil(canvas.height / step);
    const sigma = (this.cellPx * 0.7) / step;
    const radius = Math.ceil(sigma * 2.6);
    const inv2s2 = 1 / (2 * sigma * sigma);
    if (this.sumW.length !== W * H) {
      this.sumW = new Float32Array(W * H);
      this.sumWV = new Float32Array(W * H);
      this.buffer.width = W;
      this.buffer.height = H;
      this.image = this.buffer.getContext("2d")!.createImageData(W, H);
    } else {
      this.sumW.fill(0);
      this.sumWV.fill(0);
    }
    const { sumW, sumWV } = this;
    // The Gaussian is separable: w(x, y) = wx(x) * wy(y), so exp() runs per
    // row and column instead of per cell.
    const wx = new Float32Array(2 * radius + 2);

    for (let i = 0; i < n; i++) {
      const v = this.values[i];
      if (Number.isNaN(v)) continue;
      const cx = this.projected[i * 2] / step;
      const cy = this.projected[i * 2 + 1] / step;
      if (cx < -radius || cy < -radius || cx > W + radius || cy > H + radius) continue;
      const x0 = Math.max(0, Math.floor(cx - radius));
      const x1 = Math.min(W - 1, Math.ceil(cx + radius));
      const y0 = Math.max(0, Math.floor(cy - radius));
      const y1 = Math.min(H - 1, Math.ceil(cy + radius));
      for (let x = x0; x <= x1; x++) wx[x - x0] = Math.exp(-(x - cx) * (x - cx) * inv2s2);
      for (let y = y0; y <= y1; y++) {
        const wy = Math.exp(-(y - cy) * (y - cy) * inv2s2);
        const row = y * W;
        for (let x = x0; x <= x1; x++) {
          const w = wx[x - x0] * wy;
          const k = row + x;
          sumW[k] += w;
          sumWV[k] += w * v;
        }
      }
    }

    const img = this.image!;
    const data = img.data;
    for (let k = 0; k < W * H; k++) {
      const w = sumW[k];
      if (w < 0.02) {
        data[k * 4 + 3] = 0;
        continue;
      }
      const level = this.classify(sumWV[k] / w);
      const fade = Math.min(1, w / 0.5); // soft edge where the corridor ends
      const [r, g, b] = LEVEL_RGB[level];
      const o = k * 4;
      data[o] = r;
      data[o + 1] = g;
      data[o + 2] = b;
      data[o + 3] = 255 * LEVEL_ALPHA[level] * fade;
    }
    this.buffer.getContext("2d")!.putImageData(img, 0, 0);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(this.buffer, 0, 0, W * step, H * step);
  }
}
