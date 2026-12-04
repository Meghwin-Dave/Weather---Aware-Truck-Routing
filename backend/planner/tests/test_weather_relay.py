"""The browser-relay protocol for Open-Meteo forecasts (see clients/open_meteo.py)."""

from datetime import datetime, timedelta, timezone
from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from django.utils import timezone as dj_tz

from planner.clients import open_meteo
from planner.clients.http import UpstreamError

from .test_api import fake_routes


def fake_open_meteo(url: str, wind_by_lat=lambda lat: 10.0) -> list[dict]:
    """What Open-Meteo would answer for `url`: metric precipitation, unixtime, GMT."""
    q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
    lats = [float(x) for x in q["latitude"].split(",")]
    start = datetime.strptime(q["start_hour"], "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
    end = datetime.strptime(q["end_hour"], "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
    hours = int((end - start).total_seconds() // 3600) + 1
    times = [int((start + timedelta(hours=h)).timestamp()) for h in range(hours)]
    return [
        {
            "hourly": {
                "time": times,
                "wind_speed_10m": [wind_by_lat(lat)] * hours,
                "wind_gusts_10m": [wind_by_lat(lat) + 5] * hours,
                "rain": [2.54] * hours,  # 0.1 in/hr
                "showers": [0.0] * hours,
                "snowfall": [0.0] * hours,
                "temperature_2m": [40.0] * hours,
                "weather_code": [61] * hours,
            }
        }
        for lat in lats
    ]


class ResolveHourlyTests(SimpleTestCase):
    start = datetime(2026, 12, 4, 10, 20, tzinfo=timezone.utc)
    end = start + timedelta(hours=3)

    def test_missing_forecasts_raise_with_deduplicated_urls(self):
        points = [(40.001, -100.001), (40.002, -100.0), (41.0, -101.0)]  # first two snap together
        with self.assertRaises(open_meteo.WeatherNeeded) as ctx:
            open_meteo.resolve_hourly(points, self.start, self.end, None)
        (url,) = ctx.exception.urls
        q = parse_qs(urlparse(url).query)
        self.assertEqual(q["latitude"], ["40.00,41.00"])
        self.assertEqual(q["start_hour"], ["2026-12-04T10:00"])
        self.assertEqual(q["end_hour"], ["2026-12-04T14:00"])

    def test_supplied_responses_are_parsed_and_mapped_back_to_points(self):
        points = [(40.0, -100.0), (41.0, -101.0), (40.0, -100.0)]
        try:
            open_meteo.resolve_hourly(points, self.start, self.end, None)
        except open_meteo.WeatherNeeded as exc:
            supplied = {u: fake_open_meteo(u, lambda lat: lat) for u in exc.urls}
        series = open_meteo.resolve_hourly(points, self.start, self.end, supplied)
        self.assertEqual([s.wind_mph[0] for s in series], [40.0, 41.0, 40.0])
        self.assertAlmostEqual(series[0].rain_in_hr[0], 0.1)

    def test_upstream_error_body_is_reported(self):
        points = [(40.0, -100.0)]
        try:
            open_meteo.resolve_hourly(points, self.start, self.end, None)
        except open_meteo.WeatherNeeded as exc:
            supplied = {exc.urls[0]: {"error": True, "reason": "Daily API request limit exceeded."}}
        with self.assertRaisesMessage(UpstreamError, "Daily API request limit exceeded"):
            open_meteo.resolve_hourly(points, self.start, self.end, supplied)

    def test_wrong_shape_is_rejected(self):
        points = [(40.0, -100.0), (41.0, -101.0)]
        try:
            open_meteo.resolve_hourly(points, self.start, self.end, None)
        except open_meteo.WeatherNeeded as exc:
            supplied = {exc.urls[0]: [{"hourly": {}}]}  # one location instead of two
        with self.assertRaises(open_meteo.BadWeatherData):
            open_meteo.resolve_hourly(points, self.start, self.end, supplied)


@override_settings(ALLOWED_HOSTS=["testserver"])
class RelayRoundTripTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    @mock.patch("planner.services.trip_planner.osrm.get_route_options", side_effect=fake_routes)
    def test_plan_asks_for_weather_then_uses_the_relayed_responses(self, _):
        body = {
            "origin": {"label": "A", "lat": 0, "lon": 0},
            "destination": {"label": "B", "lat": 0, "lon": 1},
            "departure": (dj_tz.now() + timedelta(hours=1)).isoformat(),
            "load_lbs": 45_000,
            "interval_miles": 10,
        }
        first = self.client.post("/api/plan/", body, content_type="application/json").json()
        self.assertIn("weather_requests", first)
        self.assertTrue(all(u.startswith("https://api.open-meteo.com/v1/forecast?") for u in first["weather_requests"]))

        # 40 mph on the northern route (lat 0.5) -> Severe with 45,000 lb.
        body["forecasts"] = {
            u: fake_open_meteo(u, lambda lat: 40.0 if lat > 0.25 else 5.0) for u in first["weather_requests"]
        }
        second = self.client.post("/api/plan/", body, content_type="application/json")
        self.assertEqual(second.status_code, 200, second.content)
        plan = second.json()
        by_id = {r["id"]: r for r in plan["routes"]}
        self.assertEqual(by_id["B"]["summary"]["max_level"], 3)
        self.assertEqual(plan["recommendation"]["route_id"], "A")
