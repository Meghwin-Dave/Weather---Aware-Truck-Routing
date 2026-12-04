"""Place search via Photon (OpenStreetMap data, keyless)."""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings

from .http import get_json


@dataclass(frozen=True)
class Place:
    label: str
    lat: float
    lon: float


def _label(props: dict) -> str:
    parts = [props.get("name"), props.get("city"), props.get("state"), props.get("country")]
    seen: list[str] = []
    for p in parts:
        if p and p not in seen:
            seen.append(p)
    return ", ".join(seen)


def search_places(query: str, limit: int = 6) -> list[Place]:
    data = get_json(
        "Geocoding",
        f"{settings.PHOTON_BASE_URL}/api/",
        params={"q": query, "limit": limit, "lang": "en"},
        cache_seconds=86_400,
    )
    places = []
    for feature in data.get("features", []):
        lon, lat = feature["geometry"]["coordinates"][:2]
        places.append(Place(label=_label(feature.get("properties", {})), lat=lat, lon=lon))
    return places
