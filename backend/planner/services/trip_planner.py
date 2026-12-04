"""Plan a trip: routes -> checkpoints with ETAs -> weather at ETA -> risk -> ranking."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings

from ..clients import open_meteo, osrm
from ..domain.exposure import Exposure, compute_exposure
from ..domain.forecast import HourlySeries, describe
from ..domain.geo import LatLon, simplify_indices
from ..domain.recommend import RouteScore, criterion_label, rank_routes
from ..domain.risk import Assessment, RiskLevel, assess
from ..domain.track import Track, TrackPoint, checkpoint_miles
from .corridor import corridor_points

ROUTE_LETTERS = "ABC"


@dataclass
class TripRequest:
    origin: LatLon
    destination: LatLon
    origin_label: str
    destination_label: str
    departure: datetime  # timezone-aware
    load_lbs: float
    interval_miles: int
    forecasts: dict | None = None  # Open-Meteo responses relayed by the browser, keyed by URL


@dataclass
class Checkpoint:
    point: TrackPoint
    eta: datetime
    weather: dict | None
    assessment: Assessment | None


def plan_trip(req: TripRequest) -> dict:
    raw_routes = osrm.get_route_options(req.origin, req.destination)
    tracks = [
        Track.build(r.coords, r.segment_seconds, r.duration_s, settings.TRUCK_MAX_SPEED_MPH) for r in raw_routes
    ]

    # Checkpoint positions and ETAs for every route.
    positions: list[list[TrackPoint]] = [
        [t.at_mile(m) for m in checkpoint_miles(t.total_miles, req.interval_miles)] for t in tracks
    ]

    # One weather fetch for every checkpoint of every route.
    flat = [(p.lat, p.lon) for route in positions for p in route]
    end = req.departure + timedelta(seconds=max(t.total_seconds for t in tracks))
    series = open_meteo.resolve_hourly(flat, req.departure, end, req.forecasts)

    routes_out: list[dict] = []
    scores: list[RouteScore] = []
    cursor = 0
    for idx, (track, route_points) in enumerate(zip(tracks, positions)):
        route_id = ROUTE_LETTERS[idx]
        checkpoints = [
            _checkpoint(p, series[cursor + i], req.departure, req.load_lbs) for i, p in enumerate(route_points)
        ]
        cursor += len(route_points)
        levels = [c.assessment.level if c.assessment else None for c in checkpoints]
        exposure = compute_exposure([p.mile for p in route_points], levels)
        scores.append(
            RouteScore(
                route_id=route_id,
                no_travel_miles=exposure.miles(RiskLevel.NO_TRAVEL),
                severe_miles=exposure.miles(RiskLevel.SEVERE),
                high_miles=exposure.miles(RiskLevel.HIGH),
                average_risk=exposure.average_risk or 0.0,
                duration_s=track.total_seconds,
            )
        )
        routes_out.append(_route_json(route_id, track, checkpoints, exposure, req, raw_routes[idx].via))

    order, decision = rank_routes(scores)
    for route in routes_out:
        route["rank"] = order.index(route["id"]) + 1
        route["recommended"] = route["id"] == decision.winner
    routes_out.sort(key=lambda r: r["rank"])

    corridor, cell_mi = corridor_points(tracks)
    return {
        "origin": {"label": req.origin_label, "lat": req.origin[0], "lon": req.origin[1]},
        "destination": {"label": req.destination_label, "lat": req.destination[0], "lon": req.destination[1]},
        "departure": req.departure.isoformat(),
        "load_lbs": req.load_lbs,
        "interval_miles": req.interval_miles,
        "truck_max_speed_mph": settings.TRUCK_MAX_SPEED_MPH,
        "routes": routes_out,
        "recommendation": _explain(decision, scores),
        "corridor": {"points": [[round(a, 4), round(b, 4)] for a, b in corridor], "cell_mi": cell_mi},
    }


def _checkpoint(p: TrackPoint, series: HourlySeries, departure: datetime, load_lbs: float) -> Checkpoint:
    eta = (departure + timedelta(seconds=p.seconds)).replace(microsecond=0)
    sample = series.sample(eta.timestamp())
    if sample is None:
        return Checkpoint(p, eta, None, None)
    weather = {
        "wind_mph": _r(sample.wind_mph, 1),
        "gust_mph": _r(sample.gust_mph, 1),
        "rain_in_hr": _r(sample.rain_in_hr, 3),
        "snow_in_hr": _r(sample.snow_in_hr, 3),
        "temp_f": _r(sample.temp_f, 0),
        "description": describe(sample.weather_code),
    }
    return Checkpoint(p, eta, weather, assess(sample.wind_mph, sample.rain_in_hr, sample.snow_in_hr, load_lbs))


def _r(v: float | None, nd: int) -> float | None:
    return None if v is None else round(v, nd)


def _level_json(level: RiskLevel | None) -> int | None:
    return None if level is None else int(level)


def _route_json(
    route_id: str,
    track: Track,
    checkpoints: list[Checkpoint],
    exposure: Exposure,
    req: TripRequest,
    via: LatLon | None,
) -> dict:
    keep = simplify_indices(track.coords, _simplify_tolerance(track.total_miles))
    path = [[round(track.coords[i][0], 5), round(track.coords[i][1], 5), round(track.cum_seconds[i])] for i in keep]

    return {
        "id": route_id,
        "label": f"Route {route_id}",
        "source": "via-point alternative" if via else "router alternative",
        "distance_mi": round(track.total_miles, 1),
        "duration_s": round(track.total_seconds),
        "arrival": (req.departure + timedelta(seconds=track.total_seconds)).replace(microsecond=0).isoformat(),
        "path": path,
        "risk_segments": _risk_segments(track, keep, exposure),
        "checkpoints": [
            {
                "index": i,
                "mile": round(c.point.mile, 1),
                "lat": round(c.point.lat, 5),
                "lon": round(c.point.lon, 5),
                "eta": c.eta.isoformat(),
                "weather": c.weather,
                "level": _level_json(c.assessment.level) if c.assessment else None,
                "factors": (
                    {
                        "wind": _level_json(c.assessment.wind_level),
                        "rain": _level_json(c.assessment.rain_level),
                        "snow": _level_json(c.assessment.snow_level),
                    }
                    if c.assessment
                    else None
                ),
                "drivers": c.assessment.drivers if c.assessment else [],
                "load_note": c.assessment.load_note if c.assessment else None,
            }
            for i, c in enumerate(checkpoints)
        ],
        "summary": {
            "miles_by_level": {lvl.name.lower(): round(m, 1) for lvl, m in exposure.miles_by_level.items()},
            "unknown_miles": round(exposure.unknown_miles, 1),
            "average_risk": None if exposure.average_risk is None else round(exposure.average_risk, 2),
            "max_level": _level_json(exposure.max_level),
        },
    }


def _simplify_tolerance(total_miles: float) -> float:
    # ~10 m for a city hop, up to ~250 m for a cross-country trip.
    return min(max(total_miles / 2000 * 0.0015, 0.0001), 0.0025)


def _risk_segments(track: Track, keep: list[int], exposure: Exposure) -> list[dict]:
    """Route polyline split where the risk level changes (each checkpoint's stretch)."""
    runs: list[list] = []  # [start_mile, end_mile, level]
    for start, end, level in exposure.level_spans:
        if runs and runs[-1][2] == level:
            runs[-1][1] = end
        else:
            runs.append([start, end, level])

    segments = []
    k = 0
    for start, end, level in runs:
        pts = [track.at_mile(start)]
        while k < len(keep) and track.cum_miles[keep[k]] <= start:
            k += 1
        while k < len(keep) and track.cum_miles[keep[k]] < end:
            lat, lon = track.coords[keep[k]]
            pts.append(TrackPoint(lat, lon, 0, 0))
            k += 1
        pts.append(track.at_mile(end))
        segments.append(
            {"level": _level_json(level), "path": [[round(p.lat, 5), round(p.lon, 5)] for p in pts]}
        )
    return segments


def _explain(decision, scores: list[RouteScore]) -> dict:
    by_id = {s.route_id: s for s in scores}
    win = by_id[decision.winner]
    reasons = []
    for route_id, key in sorted(decision.eliminated.items()):
        other = by_id[route_id]
        reasons.append(
            {
                "route_id": route_id,
                "criterion": key,
                "text": f"Beats Route {route_id} on {criterion_label(key)} "
                f"({_fmt_metric(key, win)} vs {_fmt_metric(key, other)}).",
            }
        )
    return {"route_id": decision.winner, "reasons": reasons}


def _fmt_metric(key: str, s: RouteScore) -> str:
    if key == "duration_s":
        h, m = divmod(round(s.duration_s / 60), 60)
        return f"{h}h {m:02d}m"
    if key == "average_risk":
        return f"{s.average_risk:.2f}"
    return f"{getattr(s, key):.0f} mi"


__all__ = ["TripRequest", "plan_trip"]
