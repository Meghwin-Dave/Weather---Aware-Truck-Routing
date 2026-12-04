import { describe, expect, it } from "vitest";
import { classify } from "./risk";
import { flattenSeries, positionAt, valuesAtHour } from "./timeline";

describe("classify (mirrors backend thresholds)", () => {
  it("bands wind with an inclusive No Travel edge", () => {
    expect([24.9, 25, 35, 45, 54.9, 55].map((v) => classify("wind_mph", v))).toEqual([0, 1, 2, 3, 3, 4]);
  });
  it("keeps 1.00 in/hr rain Severe and only > 1.00 No Travel", () => {
    expect([0.09, 0.1, 0.25, 0.5, 1.0, 1.01].map((v) => classify("rain_in_hr", v))).toEqual([0, 1, 2, 3, 3, 4]);
  });
  it("rounds interpolated risk levels", () => {
    expect([0.4, 0.6, 3.5, 9].map((v) => classify("risk", v))).toEqual([0, 1, 4, 4]);
  });
});

describe("timeline", () => {
  const path: [number, number, number][] = [
    [0, 0, 0],
    [0, 1, 3600],
    [0, 3, 7200],
  ];
  it("interpolates position by time and clamps at the ends", () => {
    expect(positionAt(path, 1800)).toEqual([0, 0.5]);
    expect(positionAt(path, 5400)).toEqual([0, 2]);
    expect(positionAt(path, 99999)).toEqual([0, 3]);
    expect(positionAt(path, -5)).toEqual([0, 0]);
  });

  it("interpolates hourly values and bridges missing ones", () => {
    const series = flattenSeries(
      [
        [0, 10, 20],
        [null, 4, null],
      ],
      2,
    );
    const out = new Float32Array(2);
    valuesAtHour(series, 2, 2, 0.5, out);
    expect(Array.from(out)).toEqual([5, 4]);
    valuesAtHour(series, 2, 2, 2, out);
    expect(Array.from(out)).toEqual([20, NaN]); // nothing to bridge from at the last hour
  });
});
