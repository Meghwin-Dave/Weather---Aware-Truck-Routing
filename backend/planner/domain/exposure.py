"""Turn checkpoint risk levels into miles of road at each risk level.

Each checkpoint stands for the stretch of road nearer to it than to any other
checkpoint: from the midpoint with the previous checkpoint to the midpoint with
the next one. With a 25-mile interval, an interior checkpoint covers 25 miles,
and the first and last cover 12.5 each. Summing those stretches gives "Severe
miles", "High miles" and so on, and a distance-weighted average risk.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .risk import RiskLevel


@dataclass(frozen=True)
class Exposure:
    miles_by_level: dict[RiskLevel, float]
    unknown_miles: float
    average_risk: float | None  # 0 (Low) .. 4 (No Travel), over miles with data
    max_level: RiskLevel | None
    level_spans: list[tuple[float, float, RiskLevel | None]] = field(default_factory=list)

    def miles(self, level: RiskLevel) -> float:
        return self.miles_by_level.get(level, 0.0)


def coverage_spans(miles: list[float]) -> list[tuple[float, float]]:
    """(start, end) mile range each checkpoint stands for."""
    spans = []
    for i, m in enumerate(miles):
        start = 0.0 if i == 0 else (miles[i - 1] + m) / 2
        end = miles[-1] if i == len(miles) - 1 else (m + miles[i + 1]) / 2
        spans.append((start, end))
    return spans


def compute_exposure(miles: list[float], levels: list[RiskLevel | None]) -> Exposure:
    if len(miles) != len(levels) or not miles:
        raise ValueError("miles and levels must be non-empty and the same length")
    by_level = {lvl: 0.0 for lvl in RiskLevel}
    unknown = 0.0
    weighted = 0.0
    spans = []
    for (start, end), level in zip(coverage_spans(miles), levels):
        length = max(end - start, 0.0)
        spans.append((start, end, level))
        if level is None:
            unknown += length
        else:
            by_level[level] += length
            weighted += int(level) * length
    known = sum(by_level.values())
    known_levels = [lvl for lvl in levels if lvl is not None]
    return Exposure(
        miles_by_level=by_level,
        unknown_miles=unknown,
        average_risk=(weighted / known) if known > 0 else None,
        max_level=max(known_levels) if known_levels else None,
        level_spans=spans,
    )
