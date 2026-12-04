"""Weather risk classification: the threshold table and load rules from the brief.

Band edges: each band includes its lower bound and excludes its upper bound,
so a value on an edge goes to the riskier band (wind 25 mph is Moderate,
rain 0.25 in/hr is High). The brief writes the top two rain and snow bands as
"0.50–1.00" and ">1.00", so the Severe band includes its upper edge: 1.00 in/hr
of rain is Severe, anything above it is No Travel. Wind's top band is written
"≥55", so 55 mph is No Travel.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()


# Lower bounds of Moderate, High, Severe for each factor.
WIND_BANDS_MPH = (25.0, 35.0, 45.0)
WIND_NO_TRAVEL_MPH = 55.0  # >= is No Travel
RAIN_BANDS_IN_HR = (0.10, 0.25, 0.50)
RAIN_NO_TRAVEL_IN_HR = 1.00  # > is No Travel
SNOW_BANDS_IN_HR = (0.5, 1.0, 2.0)
SNOW_NO_TRAVEL_IN_HR = 3.0  # > is No Travel

# Load rules.
HEAVY_LOAD_NO_TRAVEL_LBS = 30_000  # 45–54 mph and load above this -> No Travel
HEAVY_LOAD_SEVERE_LBS = 40_000  # 35–44 mph and load above this -> Severe


def _band(value: float, lower_bounds: tuple[float, float, float]) -> RiskLevel:
    level = RiskLevel.LOW
    for i, bound in enumerate(lower_bounds, start=1):
        if value >= bound:
            level = RiskLevel(i)
    return level


def classify_wind(mph: float) -> RiskLevel:
    if mph >= WIND_NO_TRAVEL_MPH:
        return RiskLevel.NO_TRAVEL
    return _band(mph, WIND_BANDS_MPH)


def classify_rain(in_per_hr: float) -> RiskLevel:
    if in_per_hr > RAIN_NO_TRAVEL_IN_HR:
        return RiskLevel.NO_TRAVEL
    return _band(in_per_hr, RAIN_BANDS_IN_HR)


def classify_snow(in_per_hr: float) -> RiskLevel:
    if in_per_hr > SNOW_NO_TRAVEL_IN_HR:
        return RiskLevel.NO_TRAVEL
    return _band(in_per_hr, SNOW_BANDS_IN_HR)


def apply_load_rules(wind_level: RiskLevel, load_lbs: float) -> tuple[RiskLevel, str | None]:
    """Raise the wind level for heavy loads. Returns (level, reason or None)."""
    if wind_level == RiskLevel.SEVERE and load_lbs > HEAVY_LOAD_NO_TRAVEL_LBS:
        return RiskLevel.NO_TRAVEL, "45–54 mph wind with load over 30,000 lb"
    if wind_level == RiskLevel.HIGH and load_lbs > HEAVY_LOAD_SEVERE_LBS:
        return RiskLevel.SEVERE, "35–44 mph wind with load over 40,000 lb"
    return wind_level, None


@dataclass(frozen=True)
class Assessment:
    level: RiskLevel
    wind_level: RiskLevel | None
    rain_level: RiskLevel | None
    snow_level: RiskLevel | None
    drivers: list[str] = field(default_factory=list)  # factors at the overall level
    load_note: str | None = None


def assess(
    wind_mph: float | None,
    rain_in_hr: float | None,
    snow_in_hr: float | None,
    load_lbs: float,
) -> Assessment | None:
    """Overall risk = worst of the (load-adjusted) wind, rain and snow levels.

    Missing inputs are skipped; returns None when no input is available.
    """
    wind_level = rain_level = snow_level = None
    load_note = None
    if wind_mph is not None:
        wind_level, load_note = apply_load_rules(classify_wind(wind_mph), load_lbs)
    if rain_in_hr is not None:
        rain_level = classify_rain(rain_in_hr)
    if snow_in_hr is not None:
        snow_level = classify_snow(snow_in_hr)

    factors = {"wind": wind_level, "rain": rain_level, "snow": snow_level}
    known = {name: lvl for name, lvl in factors.items() if lvl is not None}
    if not known:
        return None
    level = max(known.values())
    drivers = [name for name, lvl in known.items() if lvl == level] if level > RiskLevel.LOW else []
    return Assessment(
        level=level,
        wind_level=wind_level,
        rain_level=rain_level,
        snow_level=snow_level,
        drivers=drivers,
        load_note=load_note,
    )
