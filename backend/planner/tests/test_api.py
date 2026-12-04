"""API tests with the routing and weather services stubbed out (no network)."""

from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from planner.clients.osrm import RawRoute
from planner.domain.forecast import HourlySeries

H = 3600


def fake_routes(origin, destination, wanted=3):
    # Three east-west routes along different latitudes, 1 degree long (~69 mi).
    routes = []
    for i, lat in enumerate((0.0, 0.5, -0.5)):
        coords = [(lat, x / 10) for x in range(11)]
        routes.append(RawRoute(coords, [360.0 + i * 60] * 10, 111_000, 3600 + i * 600))
    return routes


def fake_weather(points, start, end, supplied=None, variables=None):
    """Windy (40 mph) on the northern route, calm elsewhere."""
    t0 = int(start.timestamp()) // H * H
    times = [t0 + k * H for k in range(int((end - start).total_seconds() // H) + 3)]
    n = len(times)
    out = []
    for lat, _ in points:
        wind = 40.0 if lat > 0.25 else 5.0
        out.append(HourlySeries(times, [wind] * n, [wind] * n, [0.0] * n, [0.0] * n, [50.0] * n, [0] * n))
    return out


@override_settings(ALLOWED_HOSTS=["testserver"])
class PlanApiTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.departure = (timezone.now() + timedelta(hours=1)).isoformat()

    def body(self, **overrides):
        body = {
            "origin": {"label": "A", "lat": 0, "lon": 0},
            "destination": {"label": "B", "lat": 0, "lon": 1},
            "departure": self.departure,
            "load_lbs": 45_000,
            "interval_miles": 10,
        }
        body.update(overrides)
        return body

    @mock.patch("planner.services.trip_planner.open_meteo.resolve_hourly", side_effect=fake_weather)
    @mock.patch("planner.services.trip_planner.osrm.get_route_options", side_effect=fake_routes)
    def test_plan_returns_three_ranked_routes_with_checkpoints(self, *_):
        resp = self.client.post("/api/plan/", self.body(), content_type="application/json")
        self.assertEqual(resp.status_code, 200, resp.content)
        data = resp.json()
        self.assertEqual(len(data["routes"]), 3)
        self.assertEqual([r["rank"] for r in data["routes"]], [1, 2, 3])

        by_id = {r["id"]: r for r in data["routes"]}
        # Route B (lat 0.5) has 40 mph wind with a 45,000 lb load -> Severe the whole way.
        self.assertEqual(by_id["B"]["summary"]["max_level"], 3)
        self.assertGreater(by_id["B"]["summary"]["miles_by_level"]["severe"], 60)
        # A is fastest and calm -> recommended.
        self.assertEqual(data["recommendation"]["route_id"], "A")
        self.assertTrue(by_id["A"]["recommended"])

        cps = by_id["A"]["checkpoints"]
        self.assertEqual([c["mile"] for c in cps][:3], [0.0, 10.0, 20.0])
        self.assertLess(cps[0]["eta"], cps[-1]["eta"])
        self.assertIsNotNone(data["corridor"]["points"])

    def test_validation_errors(self):
        resp = self.client.post(
            "/api/plan/", self.body(load_lbs=-5, interval_miles=15), content_type="application/json"
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("load_lbs", resp.json()["details"])
        self.assertIn("interval_miles", resp.json()["details"])

    def test_departure_must_be_within_forecast_range(self):
        late = (timezone.now() + timedelta(days=9)).isoformat()
        resp = self.client.post("/api/plan/", self.body(departure=late), content_type="application/json")
        self.assertEqual(resp.status_code, 400)

    @mock.patch("planner.services.heatmap.open_meteo.resolve_hourly", side_effect=fake_weather)
    def test_heatmap_has_49_hours_per_point(self, _):
        resp = self.client.post(
            "/api/heatmap/",
            {"points": [[0, 0], [0.5, 0]], "departure": self.departure, "load_lbs": 45_000},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        data = resp.json()
        self.assertEqual(len(data["risk"]), 2)
        self.assertEqual(len(data["risk"][0]), 49)
        self.assertEqual(data["risk"][1][0], 3)  # 40 mph + 45,000 lb -> Severe
