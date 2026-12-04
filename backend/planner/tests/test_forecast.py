from django.test import SimpleTestCase

from planner.domain.forecast import HourlySeries

H = 3600


def series():
    return HourlySeries(
        times=[0, H, 2 * H],
        wind_mph=[10.0, 20.0, 40.0],
        gust_mph=[15.0, 25.0, 50.0],
        rain_in_hr=[0.0, 0.2, 0.6],
        snow_in_hr=[0.0, 0.0, 1.0],
        temp_f=[30.0, 32.0, 34.0],
        weather_code=[0, 61, 65],
    )


class HourlySeriesTests(SimpleTestCase):
    def test_wind_is_interpolated_between_hours(self):
        self.assertAlmostEqual(series().sample(1.5 * H).wind_mph, 30.0)

    def test_precipitation_comes_from_the_hour_containing_the_instant(self):
        # 01:30 lies in the 01:00–02:00 hour, reported at 02:00.
        s = series().sample(1.5 * H)
        self.assertEqual(s.rain_in_hr, 0.6)
        self.assertEqual(s.snow_in_hr, 1.0)
        self.assertEqual(s.weather_code, 65)

    def test_exact_hour_uses_that_hour(self):
        s = series().sample(H)
        self.assertEqual((s.wind_mph, s.rain_in_hr), (20.0, 0.2))

    def test_outside_range_is_none(self):
        self.assertIsNone(series().sample(3 * H))
        self.assertIsNone(series().sample(-1))
