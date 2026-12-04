"""A route polyline with cumulative distance and drive time at every vertex.

Lets us answer "where is the truck at mile X / at time T" by interpolation,
which is how checkpoints get their positions and ETAs.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass

from .geo import LatLon, haversine_mi, lerp_point


@dataclass(frozen=True)
class TrackPoint:
    lat: float
    lon: float
    mile: float
    seconds: float  # drive time from the origin


@dataclass
class Track:
    coords: list[LatLon]
    cum_miles: list[float]
    cum_seconds: list[float]

    @property
    def total_miles(self) -> float:
        return self.cum_miles[-1]

    @property
    def total_seconds(self) -> float:
        return self.cum_seconds[-1]

    @classmethod
    def build(
        cls,
        coords: list[LatLon],
        segment_seconds: list[float] | None,
        total_seconds: float,
        max_speed_mph: float | None = None,
    ) -> Track:
        """Build cumulative arrays.

        segment_seconds: per-segment drive times from the routing engine
        (len(coords) - 1 values). When missing or mismatched, total_seconds is
        spread over the segments in proportion to their length.
        max_speed_mph: when set, no segment is driven faster than this (trucks
        are slower than the car profile the router uses).
        """
        if len(coords) < 2:
            raise ValueError("A track needs at least two points")
        seg_miles = [haversine_mi(coords[i], coords[i + 1]) for i in range(len(coords) - 1)]
        if segment_seconds is None or len(segment_seconds) != len(seg_miles):
            total_mi = sum(seg_miles) or 1.0
            segment_seconds = [total_seconds * m / total_mi for m in seg_miles]

        cum_mi, cum_s = [0.0], [0.0]
        for miles, secs in zip(seg_miles, segment_seconds):
            if max_speed_mph and miles > 0:
                secs = max(secs, miles / max_speed_mph * 3600)
            cum_mi.append(cum_mi[-1] + miles)
            cum_s.append(cum_s[-1] + max(secs, 0.0))
        return cls(coords=list(coords), cum_miles=cum_mi, cum_seconds=cum_s)

    def at_mile(self, mile: float) -> TrackPoint:
        mile = min(max(mile, 0.0), self.total_miles)
        i = bisect_left(self.cum_miles, mile)
        if i == 0:
            return self._point(0)
        return self._between(i - 1, i, mile, self.cum_miles)

    def at_seconds(self, seconds: float) -> TrackPoint:
        seconds = min(max(seconds, 0.0), self.total_seconds)
        i = bisect_right(self.cum_seconds, seconds)
        if i >= len(self.coords):
            return self._point(len(self.coords) - 1)
        if i == 0:
            return self._point(0)
        return self._between(i - 1, i, seconds, self.cum_seconds)

    def _point(self, i: int) -> TrackPoint:
        lat, lon = self.coords[i]
        return TrackPoint(lat, lon, self.cum_miles[i], self.cum_seconds[i])

    def _between(self, i: int, j: int, value: float, axis: list[float]) -> TrackPoint:
        span = axis[j] - axis[i]
        t = 0.0 if span <= 0 else (value - axis[i]) / span
        lat, lon = lerp_point(self.coords[i], self.coords[j], t)
        mile = self.cum_miles[i] + (self.cum_miles[j] - self.cum_miles[i]) * t
        secs = self.cum_seconds[i] + (self.cum_seconds[j] - self.cum_seconds[i]) * t
        return TrackPoint(lat, lon, mile, secs)


def checkpoint_miles(total_miles: float, interval_miles: float) -> list[float]:
    """Mile markers 0, interval, 2*interval, ... plus the destination.

    A regular marker closer than a quarter interval to the destination is
    dropped so the last two checkpoints don't sample the same spot.
    """
    if interval_miles <= 0:
        raise ValueError("interval must be positive")
    miles: list[float] = []
    m = 0.0
    while m < total_miles:
        miles.append(m)
        m += interval_miles
    if len(miles) > 1 and total_miles - miles[-1] < interval_miles / 4:
        miles.pop()
    miles.append(total_miles)
    return miles


__all__ = ["Track", "TrackPoint", "checkpoint_miles"]
