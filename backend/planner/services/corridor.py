"""Grid of sample points covering the trip corridor, for the weather heatmap.

Walk every route at a fixed spacing, and at each step also step sideways
(perpendicular to the direction of travel) so the heatmap shows weather on
either side of the roads, not just on them. Points falling in the same grid
cell are merged, so overlapping routes don't sample the same place twice.
"""

from __future__ import annotations

from ..domain.geo import LatLon, bearing_deg, destination_point
from ..domain.track import Track

TARGET_STEPS = 40  # samples along the longest route
LATERAL_STEPS = (-1.0, -0.5, 0.0, 0.5, 1.0)  # multiples of the half-width
MAX_POINTS = 450


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def corridor_points(tracks: list[Track]) -> tuple[list[LatLon], float]:
    """Returns (points, spacing in miles)."""
    longest = max(t.total_miles for t in tracks)
    spacing = _clamp(longest / TARGET_STEPS, 4.0, 80.0)
    half_width = _clamp(longest * 0.06, 8.0, 60.0)
    while True:
        points = _sample(tracks, spacing, half_width)
        if len(points) <= MAX_POINTS:
            return points, round(spacing, 2)
        spacing *= 1.25


def _sample(tracks: list[Track], spacing: float, half_width: float) -> list[LatLon]:
    cell_deg = spacing / 69.0  # ~miles per degree of latitude
    seen: dict[tuple[int, int], LatLon] = {}
    for track in tracks:
        steps = max(1, round(track.total_miles / spacing))
        for s in range(steps + 1):
            mile = track.total_miles * s / steps
            here = track.at_mile(mile)
            ahead = track.at_mile(min(mile + 1, track.total_miles))
            behind = track.at_mile(max(mile - 1, 0))
            heading = bearing_deg((behind.lat, behind.lon), (ahead.lat, ahead.lon))
            for k in LATERAL_STEPS:
                if k == 0:
                    p = (here.lat, here.lon)
                else:
                    side = heading + (90 if k > 0 else -90)
                    p = destination_point((here.lat, here.lon), side, abs(k) * half_width)
                key = (round(p[0] / cell_deg), round(p[1] / cell_deg))
                seen.setdefault(key, p)
    return list(seen.values())
