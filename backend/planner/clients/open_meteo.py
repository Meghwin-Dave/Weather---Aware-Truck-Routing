"""Hourly forecasts for many points from Open-Meteo (keyless).

Points are snapped to a 0.05° grid (about 3.5 miles, the scale of the forecast
models) and de-duplicated, so overlapping routes share requests. Up to
BATCH_SIZE locations go in one request, and batches run in parallel.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from django.conf import settings

from ..domain.forecast import CM_PER_INCH, MM_PER_INCH, HourlySeries
from ..domain.geo import LatLon
from .http import UpstreamError, get_json

GRID_DEG = 0.05
BATCH_SIZE = 50
MAX_WORKERS = 4
HOURLY_VARS = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall,temperature_2m,weather_code"


def snap(point: LatLon) -> LatLon:
    return (round(round(point[0] / GRID_DEG) * GRID_DEG, 4), round(round(point[1] / GRID_DEG) * GRID_DEG, 4))


def hour_floor(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def _fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M")


def _to_inches(values: list | None, per_inch: float) -> list[float | None]:
    return [None if v is None else v / per_inch for v in (values or [])]


def _parse(location: dict) -> HourlySeries:
    h = location.get("hourly") or {}
    times = h.get("time") or []
    n = len(times)
    rain = _to_inches(h.get("rain"), MM_PER_INCH)
    showers = _to_inches(h.get("showers"), MM_PER_INCH)
    liquid = []
    for i in range(n):  # rain + convective showers = all liquid precipitation
        r = rain[i] if i < len(rain) else None
        s = showers[i] if i < len(showers) else None
        liquid.append(None if r is None and s is None else (r or 0.0) + (s or 0.0))

    def col(name: str) -> list:
        values = h.get(name) or []
        return values + [None] * (n - len(values))

    return HourlySeries(
        times=times,
        wind_mph=col("wind_speed_10m"),
        gust_mph=col("wind_gusts_10m"),
        rain_in_hr=liquid,
        snow_in_hr=(_to_inches(h.get("snowfall"), CM_PER_INCH) + [None] * n)[:n],
        temp_f=col("temperature_2m"),
        weather_code=col("weather_code"),
    )


def _fetch_batch(points: list[LatLon], start: datetime, end: datetime) -> list[HourlySeries]:
    data = get_json(
        "Weather",
        f"{settings.OPEN_METEO_BASE_URL}/v1/forecast",
        params={
            "latitude": ",".join(f"{p[0]:.4f}" for p in points),
            "longitude": ",".join(f"{p[1]:.4f}" for p in points),
            "hourly": HOURLY_VARS,
            "wind_speed_unit": "mph",
            "temperature_unit": "fahrenheit",
            "precipitation_unit": "mm",
            "timeformat": "unixtime",
            "timezone": "GMT",
            "start_hour": _fmt(start),
            "end_hour": _fmt(end),
        },
        cache_seconds=900,
    )
    locations = data if isinstance(data, list) else [data]
    if len(locations) != len(points):
        raise UpstreamError("Weather", "returned an unexpected number of locations")
    return [_parse(loc) for loc in locations]


def fetch_hourly(points: list[LatLon], start: datetime, end: datetime) -> list[HourlySeries]:
    """Hourly series for each input point, covering [start, end] (rounded out to whole hours)."""
    start_h = hour_floor(start)
    end_h = hour_floor(end) + (timedelta(hours=1) if end > hour_floor(end) else timedelta())
    snapped = [snap(p) for p in points]
    unique = list(dict.fromkeys(snapped))
    batches = [unique[i : i + BATCH_SIZE] for i in range(0, len(unique), BATCH_SIZE)]
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        results = list(pool.map(lambda b: _fetch_batch(b, start_h, end_h), batches))
    by_point = {p: s for batch, series in zip(batches, results) for p, s in zip(batch, series)}
    return [by_point[p] for p in snapped]
