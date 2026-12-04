"""Hourly forecasts from Open-Meteo, fetched by the browser and parsed here.

Open-Meteo's free tier limits requests per IP address. Free hosting (Render)
shares one outbound IP among many apps, and that IP regularly runs out of
daily quota. So the server never calls Open-Meteo itself. Instead:

  1. The API works out exactly which forecast requests it needs and answers
     `{"weather_requests": [url, ...]}`.
  2. The browser fetches those URLs (from the visitor's own IP) and repeats
     the call with `{"forecasts": {url: response_json}}`.
  3. The API parses the responses here and carries on. All sampling, risk
     and ranking logic stays on the server; the browser only relays data.

Points are snapped to a 0.05° grid (about 3.5 miles, the scale of the
forecast models) and de-duplicated, so overlapping routes share requests.
Up to BATCH_SIZE locations go in one request.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

from django.conf import settings

from ..domain.forecast import CM_PER_INCH, MM_PER_INCH, HourlySeries
from ..domain.geo import LatLon
from .http import UpstreamError

GRID_DEG = 0.05
BATCH_SIZE = 100
MAX_REQUESTS = 12
CHECKPOINT_VARS = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall,temperature_2m,weather_code"
HEATMAP_VARS = "wind_speed_10m,rain,showers,snowfall"


class WeatherNeeded(Exception):
    """The caller must fetch these Open-Meteo URLs and send the responses back."""

    def __init__(self, urls: list[str]):
        super().__init__(f"{len(urls)} forecast request(s) needed")
        self.urls = urls


class BadWeatherData(Exception):
    """A supplied forecast response doesn't have the expected shape."""


def snap(point: LatLon) -> LatLon:
    return (round(round(point[0] / GRID_DEG) * GRID_DEG, 4), round(round(point[1] / GRID_DEG) * GRID_DEG, 4))


def hour_floor(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def _fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M")


def _url(points: list[LatLon], start: datetime, end: datetime, variables: str) -> str:
    params = {
        "latitude": ",".join(f"{p[0]:.2f}" for p in points),
        "longitude": ",".join(f"{p[1]:.2f}" for p in points),
        "hourly": variables,
        "wind_speed_unit": "mph",
        "temperature_unit": "fahrenheit",
        "precipitation_unit": "mm",
        "timeformat": "unixtime",
        "timezone": "GMT",
        "start_hour": _fmt(start),
        "end_hour": _fmt(end),
    }
    return f"{settings.OPEN_METEO_BASE_URL}/v1/forecast?{urlencode(params, safe=',:')}"


def resolve_hourly(
    points: list[LatLon],
    start: datetime,
    end: datetime,
    supplied: dict[str, Any] | None,
    variables: str = CHECKPOINT_VARS,
) -> list[HourlySeries]:
    """Hourly series for each input point, covering [start, end] rounded out to whole hours.

    Raises WeatherNeeded with the URLs still missing from `supplied`.
    """
    start_h = hour_floor(start)
    end_h = hour_floor(end) + (timedelta(hours=1) if end > hour_floor(end) else timedelta())
    snapped = [snap(p) for p in points]
    unique = list(dict.fromkeys(snapped))
    batches = [unique[i : i + BATCH_SIZE] for i in range(0, len(unique), BATCH_SIZE)]
    if len(batches) > MAX_REQUESTS:
        raise BadWeatherData("Trip is too long for the forecast service; try a larger checkpoint interval.")
    urls = [_url(b, start_h, end_h, variables) for b in batches]

    supplied = supplied or {}
    missing = [u for u in urls if u not in supplied]
    if missing:
        raise WeatherNeeded(missing)

    by_point: dict[LatLon, HourlySeries] = {}
    for batch, url in zip(batches, urls):
        for p, series in zip(batch, _parse_batch(supplied[url], len(batch))):
            by_point[p] = series
    return [by_point[p] for p in snapped]


def _parse_batch(data: Any, expected: int) -> list[HourlySeries]:
    if isinstance(data, dict) and data.get("error"):
        raise UpstreamError("Weather", str(data.get("reason") or "forecast request failed")[:200])
    locations = data if isinstance(data, list) else [data]
    if len(locations) != expected:
        raise BadWeatherData("Forecast response has the wrong number of locations.")
    try:
        return [_parse(loc) for loc in locations]
    except (AttributeError, TypeError, ValueError) as exc:
        raise BadWeatherData("Forecast response is malformed.") from exc


def _to_inches(values: list | None, per_inch: float) -> list[float | None]:
    return [None if v is None else float(v) / per_inch for v in (values or [])]


def _parse(location: dict) -> HourlySeries:
    h = location.get("hourly") or {}
    times = [int(t) for t in h.get("time") or []]
    n = len(times)

    def col(name: str, convert=float) -> list:
        values = [None if v is None else convert(v) for v in (h.get(name) or [])]
        return (values + [None] * n)[:n]

    rain = (_to_inches(h.get("rain"), MM_PER_INCH) + [None] * n)[:n]
    showers = (_to_inches(h.get("showers"), MM_PER_INCH) + [None] * n)[:n]
    liquid = [  # rain + convective showers = all liquid precipitation
        None if r is None and s is None else (r or 0.0) + (s or 0.0) for r, s in zip(rain, showers)
    ]
    return HourlySeries(
        times=times,
        wind_mph=col("wind_speed_10m"),
        gust_mph=col("wind_gusts_10m"),
        rain_in_hr=liquid,
        snow_in_hr=(_to_inches(h.get("snowfall"), CM_PER_INCH) + [None] * n)[:n],
        temp_f=col("temperature_2m"),
        weather_code=col("weather_code", int),
    )
