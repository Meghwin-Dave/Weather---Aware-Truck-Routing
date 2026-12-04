import logging

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .clients.geocoding import search_places
from .clients.http import UpstreamError
from .clients.open_meteo import BadWeatherData, WeatherNeeded
from .clients.osrm import NoRouteError
from .serializers import HeatmapRequestSerializer, PlanRequestSerializer
from .services.heatmap import build_heatmap
from .services.trip_planner import TripRequest, plan_trip

logger = logging.getLogger(__name__)


def _weather_needed(exc: WeatherNeeded) -> Response:
    """Ask the browser to fetch these forecasts and call again (see clients/open_meteo.py)."""
    return Response({"weather_requests": exc.urls})


def _error(message: str, code: int, details=None) -> Response:
    body = {"error": message}
    if details is not None:
        body["details"] = details
    return Response(body, status=code)


@api_view(["GET"])
def health(request):
    return Response({"status": "ok"})


@api_view(["GET"])
def geocode(request):
    query = request.query_params.get("q", "").strip()
    if len(query) < 2:
        return Response({"results": []})
    try:
        places = search_places(query[:200])
    except UpstreamError as exc:
        return _error(str(exc), status.HTTP_502_BAD_GATEWAY)
    return Response({"results": [{"label": p.label, "lat": p.lat, "lon": p.lon} for p in places]})


def _resolve(place: dict, which: str) -> tuple[tuple[float, float], str]:
    """Use the picked coordinates, or geocode the typed text."""
    if "lat" in place and "lon" in place:
        return (place["lat"], place["lon"]), place.get("label") or f"{place['lat']:.4f}, {place['lon']:.4f}"
    matches = search_places(place["label"], limit=1)
    if not matches:
        raise LookupError(f"Couldn't find the {which} “{place['label']}”.")
    return (matches[0].lat, matches[0].lon), matches[0].label


@api_view(["POST"])
def plan(request):
    ser = PlanRequestSerializer(data=request.data)
    if not ser.is_valid():
        return _error("Invalid trip details.", status.HTTP_400_BAD_REQUEST, ser.errors)
    data = ser.validated_data
    try:
        origin, origin_label = _resolve(data["origin"], "origin")
        destination, destination_label = _resolve(data["destination"], "destination")
        result = plan_trip(
            TripRequest(
                origin=origin,
                destination=destination,
                origin_label=origin_label,
                destination_label=destination_label,
                departure=data["departure"],
                load_lbs=data["load_lbs"],
                interval_miles=int(data["interval_miles"]),
                forecasts=data["forecasts"],
            )
        )
    except WeatherNeeded as exc:
        return _weather_needed(exc)
    except BadWeatherData as exc:
        return _error(str(exc), status.HTTP_400_BAD_REQUEST)
    except LookupError as exc:
        return _error(str(exc), status.HTTP_400_BAD_REQUEST)
    except NoRouteError as exc:
        return _error(str(exc), status.HTTP_422_UNPROCESSABLE_ENTITY)
    except UpstreamError as exc:
        return _error(str(exc), status.HTTP_502_BAD_GATEWAY)
    return Response(result)


@api_view(["POST"])
def heatmap(request):
    ser = HeatmapRequestSerializer(data=request.data)
    if not ser.is_valid():
        return _error("Invalid heatmap request.", status.HTTP_400_BAD_REQUEST, ser.errors)
    data = ser.validated_data
    try:
        result = build_heatmap(
            [tuple(p) for p in data["points"]], data["departure"], data["load_lbs"], data["forecasts"]
        )
    except WeatherNeeded as exc:
        return _weather_needed(exc)
    except BadWeatherData as exc:
        return _error(str(exc), status.HTTP_400_BAD_REQUEST)
    except UpstreamError as exc:
        return _error(str(exc), status.HTTP_502_BAD_GATEWAY)
    return Response(result)
