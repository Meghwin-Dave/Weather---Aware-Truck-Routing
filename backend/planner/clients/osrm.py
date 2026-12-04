"""Driving routes from an OSRM server (public demo server by default).

OSRM is asked for alternatives first. It often returns fewer than three, so
the remaining options are found by routing through a via point pushed
sideways off the middle of the main route, keeping only results that follow
mostly different roads and are not absurd detours.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from django.conf import settings

from ..domain.geo import LatLon, bearing_deg, destination_point, haversine_mi
from .http import UpstreamError, get_json

logger = logging.getLogger(__name__)

MAX_DETOUR_FACTOR = 1.6  # vs the fastest route's duration
MAX_SHARED_FRACTION = 0.8  # a new option must differ on at least 20% of its length
VIA_OFFSETS = (0.15, -0.15, 0.3, -0.3)  # fractions of the straight-line trip distance


class NoRouteError(Exception):
    pass


@dataclass
class RawRoute:
    coords: list[LatLon]  # (lat, lon)
    segment_seconds: list[float] | None
    distance_m: float
    duration_s: float
    via: LatLon | None = None


def _fetch(points: list[LatLon], alternatives: int) -> list[RawRoute]:
    path = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in points)
    data = get_json(
        "Routing",
        f"{settings.OSRM_BASE_URL}/route/v1/driving/{path}",
        params={
            "alternatives": alternatives if alternatives > 0 else "false",
            "overview": "full",
            "geometries": "geojson",
            "annotations": "duration",
            "steps": "false",
        },
        cache_seconds=3600,
        ok_statuses=(200, 400),
    )
    if data.get("code") != "Ok":
        if data.get("code") in ("NoRoute", "NoSegment"):
            raise NoRouteError("No drivable route found between these places.")
        raise UpstreamError("Routing", data.get("message") or data.get("code") or "unknown error")

    routes = []
    for r in data.get("routes", []):
        coords = [(lat, lon) for lon, lat in r["geometry"]["coordinates"]]
        seg_s: list[float] = []
        for leg in r.get("legs", []):
            seg_s.extend(leg.get("annotation", {}).get("duration", []))
        routes.append(
            RawRoute(
                coords=coords,
                segment_seconds=seg_s or None,
                distance_m=r["distance"],
                duration_s=r["duration"],
            )
        )
    return routes


def _cells(coords: list[LatLon], size_deg: float = 0.02) -> set[tuple[int, int]]:
    return {(round(lat / size_deg), round(lon / size_deg)) for lat, lon in coords}


def _shared_fraction(candidate: RawRoute, existing_cells: set[tuple[int, int]]) -> float:
    step = max(1, len(candidate.coords) // 400)
    sample = candidate.coords[::step]
    shared = sum(1 for c in _cells(sample) if c in existing_cells)
    return shared / max(1, len(_cells(sample)))


def get_route_options(origin: LatLon, destination: LatLon, wanted: int = 3) -> list[RawRoute]:
    routes = _fetch([origin, destination], alternatives=wanted)
    if not routes:
        raise NoRouteError("No drivable route found between these places.")
    routes = routes[:wanted]
    if len(routes) >= wanted:
        return routes

    fastest = min(r.duration_s for r in routes)
    trip_mi = haversine_mi(origin, destination)
    mid = routes[0].coords[len(routes[0].coords) // 2]
    perpendicular = (bearing_deg(origin, destination) + 90) % 360
    for frac in VIA_OFFSETS:
        if len(routes) >= wanted:
            break
        offset_mi = max(abs(frac) * trip_mi, 10.0)
        via = destination_point(mid, perpendicular if frac > 0 else perpendicular + 180, offset_mi)
        try:
            candidates = _fetch([origin, via, destination], alternatives=0)
        except (UpstreamError, NoRouteError) as exc:
            logger.info("via-point candidate skipped: %s", exc)
            continue
        if not candidates:
            continue
        cand = candidates[0]
        if cand.duration_s > fastest * MAX_DETOUR_FACTOR:
            continue
        existing = set().union(*(_cells(r.coords) for r in routes))
        if _shared_fraction(cand, existing) > MAX_SHARED_FRACTION:
            continue
        cand.via = via
        routes.append(cand)
    return routes
