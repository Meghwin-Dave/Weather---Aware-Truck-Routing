from unittest import mock

from django.test import SimpleTestCase

from planner.clients import osrm
from planner.clients.osrm import RawRoute


def route(lat, duration=3600.0):
    return RawRoute([(lat, x / 10) for x in range(31)], None, 300_000, duration)


class RouteOptionsTests(SimpleTestCase):
    def test_router_alternatives_used_when_enough(self):
        with mock.patch.object(osrm, "_fetch", return_value=[route(0), route(1), route(2), route(3)]) as f:
            self.assertEqual(len(osrm.get_route_options((0, 0), (0, 3))), 3)
            f.assert_called_once()

    def test_via_point_fills_missing_options_and_skips_duplicates_and_detours(self):
        responses = [
            [route(0)],  # router: one route only
            [route(0)],  # via 1: same roads -> rejected
            [route(1, duration=9000)],  # via 2: too long a detour -> rejected
            [route(1)],  # via 3: accepted
            [route(-1)],  # via 4: accepted
        ]
        with mock.patch.object(osrm, "_fetch", side_effect=responses):
            options = osrm.get_route_options((0, 0), (0, 3))
        self.assertEqual([o.coords[0][0] for o in options], [0, 1, -1])
        self.assertIsNotNone(options[1].via)
