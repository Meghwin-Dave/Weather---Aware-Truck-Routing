"""Route ranking: the preference order from the brief, applied as a sieve.

Criteria, in order (lower is better):
  0. No Travel miles (the brief folds No Travel into Severe; a route that
     crosses a No Travel zone must never beat one that only crosses Severe)
  1. Severe miles
  2. High miles
  3. Average risk
  4. Travel time

At each criterion, routes that are worse than the best by more than a small
tolerance are dropped. The tolerance stops a negligible difference (0.3 Severe
miles, or 0.02 on the 0–4 average-risk scale) from outweighing hours of
driving: that is the "balance" between weather risk and travel time.
The first route left after the last criterion is recommended; repeating the
sieve on the remaining routes gives the full ranking.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

MILES_TOLERANCE = 1.0
AVG_RISK_TOLERANCE = 0.1


@dataclass(frozen=True)
class RouteScore:
    route_id: str
    no_travel_miles: float
    severe_miles: float
    high_miles: float
    average_risk: float  # unknown data counts as 0 here; flagged separately in the UI
    duration_s: float


@dataclass(frozen=True)
class Criterion:
    key: str
    label: str
    value: Callable[[RouteScore], float]
    tolerance: float


CRITERIA: tuple[Criterion, ...] = (
    Criterion("no_travel_miles", "fewest No Travel miles", lambda s: s.no_travel_miles, MILES_TOLERANCE),
    Criterion("severe_miles", "fewest Severe miles", lambda s: s.severe_miles, MILES_TOLERANCE),
    Criterion("high_miles", "fewest High miles", lambda s: s.high_miles, MILES_TOLERANCE),
    Criterion("average_risk", "lowest average risk", lambda s: s.average_risk, AVG_RISK_TOLERANCE),
    Criterion("duration_s", "shortest travel time", lambda s: s.duration_s, 0.0),
)


@dataclass(frozen=True)
class Decision:
    """Why `winner` beat the other routes: the criterion each one lost on."""

    winner: str
    eliminated: dict[str, str]  # route_id -> criterion key


def pick_best(scores: list[RouteScore]) -> Decision:
    if not scores:
        raise ValueError("no routes to choose from")
    remaining = list(scores)
    eliminated: dict[str, str] = {}
    for crit in CRITERIA:
        best = min(crit.value(s) for s in remaining)
        kept = [s for s in remaining if crit.value(s) <= best + crit.tolerance]
        for s in remaining:
            if s not in kept:
                eliminated[s.route_id] = crit.key
        remaining = kept
        if len(remaining) == 1:
            break
    # Exact ties on every criterion: keep input order (the router's own preference).
    winner = remaining[0]
    for s in remaining[1:]:
        eliminated[s.route_id] = "duration_s"
    return Decision(winner=winner.route_id, eliminated=eliminated)


def rank_routes(scores: list[RouteScore]) -> tuple[list[str], Decision]:
    """Full ranking (best first) and the decision for the top pick."""
    remaining = list(scores)
    order: list[str] = []
    first: Decision | None = None
    while remaining:
        decision = pick_best(remaining)
        first = first or decision
        order.append(decision.winner)
        remaining = [s for s in remaining if s.route_id != decision.winner]
    assert first is not None
    return order, first


def criterion_label(key: str) -> str:
    return next(c.label for c in CRITERIA if c.key == key)
