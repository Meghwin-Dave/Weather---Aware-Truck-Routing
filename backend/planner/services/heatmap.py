"""Hour-by-hour weather and risk for the corridor grid, 0–48 h from departure.

Everything for all 49 hours comes back in one response, so the forecast
slider in the UI never has to wait on the network.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from ..clients import open_meteo
from ..domain.geo import LatLon
from ..domain.risk import assess

HOURS = 48


def build_heatmap(
    points: list[LatLon], departure: datetime, load_lbs: float, forecasts: dict | None = None
) -> dict:
    start = departure
    end = departure + timedelta(hours=HOURS)
    series = open_meteo.resolve_hourly(points, start, end, forecasts, open_meteo.HEATMAP_VARS)

    risk, wind, rain, snow = [], [], [], []
    for s in series:
        r_row, w_row, p_row, s_row = [], [], [], []
        for h in range(HOURS + 1):
            sample = s.sample((start + timedelta(hours=h)).timestamp())
            if sample is None:
                r_row.append(None)
                w_row.append(None)
                p_row.append(None)
                s_row.append(None)
                continue
            a = assess(sample.wind_mph, sample.rain_in_hr, sample.snow_in_hr, load_lbs)
            r_row.append(None if a is None else int(a.level))
            w_row.append(None if sample.wind_mph is None else round(sample.wind_mph, 1))
            p_row.append(None if sample.rain_in_hr is None else round(sample.rain_in_hr, 3))
            s_row.append(None if sample.snow_in_hr is None else round(sample.snow_in_hr, 3))
        risk.append(r_row)
        wind.append(w_row)
        rain.append(p_row)
        snow.append(s_row)

    return {
        "start": start.isoformat(),
        "hours": HOURS,
        "points": [[round(p[0], 4), round(p[1], 4)] for p in points],
        "risk": risk,
        "wind_mph": wind,
        "rain_in_hr": rain,
        "snow_in_hr": snow,
    }
