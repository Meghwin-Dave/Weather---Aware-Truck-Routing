"""Hourly forecast series for one location, read at an arbitrary instant.

Open-Meteo reports precipitation as the total for the hour that ends at the
timestamp; wind is the value at the timestamp. So for a truck passing at 14:20:
  * rain and snow come from the 15:00 value (the 14:00–15:00 hour),
  * wind is interpolated between the 14:00 and 15:00 values.
"""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass

MM_PER_INCH = 25.4
CM_PER_INCH = 2.54


@dataclass(frozen=True)
class WeatherSample:
    wind_mph: float | None
    gust_mph: float | None
    rain_in_hr: float | None
    snow_in_hr: float | None
    temp_f: float | None
    weather_code: int | None


@dataclass
class HourlySeries:
    times: list[int]  # unix seconds, hourly, ascending
    wind_mph: list[float | None]
    gust_mph: list[float | None]
    rain_in_hr: list[float | None]
    snow_in_hr: list[float | None]
    temp_f: list[float | None]
    weather_code: list[int | None]

    def covers(self, ts: float) -> bool:
        return bool(self.times) and self.times[0] <= ts <= self.times[-1]

    def sample(self, ts: float) -> WeatherSample | None:
        if not self.covers(ts):
            return None
        hour_end = bisect_left(self.times, ts)  # first timestamp >= ts
        if self.times[hour_end] == ts or hour_end == 0:
            lo = hi = hour_end
            t = 0.0
        else:
            lo, hi = hour_end - 1, hour_end
            t = (ts - self.times[lo]) / (self.times[hi] - self.times[lo])
        return WeatherSample(
            wind_mph=_lerp(self.wind_mph[lo], self.wind_mph[hi], t),
            gust_mph=_lerp(self.gust_mph[lo], self.gust_mph[hi], t),
            rain_in_hr=self.rain_in_hr[hour_end],
            snow_in_hr=self.snow_in_hr[hour_end],
            temp_f=_lerp(self.temp_f[lo], self.temp_f[hi], t),
            weather_code=self.weather_code[hour_end],
        )


def _lerp(a: float | None, b: float | None, t: float) -> float | None:
    if a is None or b is None:
        return a if t < 0.5 else b
    return a + (b - a) * t


# WMO weather interpretation codes (subset used by Open-Meteo).
WMO_DESCRIPTIONS = {
    0: "Clear", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Freezing fog",
    51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle",
    56: "Freezing drizzle", 57: "Heavy freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain",
    66: "Freezing rain", 67: "Heavy freezing rain",
    71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Rain showers", 81: "Heavy rain showers", 82: "Violent rain showers",
    85: "Snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Severe thunderstorm with hail",
}


def describe(code: int | None) -> str | None:
    return None if code is None else WMO_DESCRIPTIONS.get(code, "Unknown")
