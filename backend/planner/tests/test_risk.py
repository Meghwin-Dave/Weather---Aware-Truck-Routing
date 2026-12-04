from django.test import SimpleTestCase

from planner.domain.risk import RiskLevel as R
from planner.domain.risk import assess, classify_rain, classify_snow, classify_wind


class ThresholdTests(SimpleTestCase):
    def test_wind_bands_and_edges(self):
        cases = [(0, R.LOW), (24.9, R.LOW), (25, R.MODERATE), (34.9, R.MODERATE), (35, R.HIGH),
                 (44.9, R.HIGH), (45, R.SEVERE), (54.9, R.SEVERE), (55, R.NO_TRAVEL), (80, R.NO_TRAVEL)]
        for mph, expected in cases:
            with self.subTest(mph=mph):
                self.assertEqual(classify_wind(mph), expected)

    def test_rain_bands_and_edges(self):
        cases = [(0, R.LOW), (0.099, R.LOW), (0.10, R.MODERATE), (0.25, R.HIGH), (0.50, R.SEVERE),
                 (1.00, R.SEVERE), (1.01, R.NO_TRAVEL)]
        for rate, expected in cases:
            with self.subTest(rate=rate):
                self.assertEqual(classify_rain(rate), expected)

    def test_snow_bands_and_edges(self):
        cases = [(0, R.LOW), (0.49, R.LOW), (0.5, R.MODERATE), (1.0, R.HIGH), (2.0, R.SEVERE),
                 (3.0, R.SEVERE), (3.1, R.NO_TRAVEL)]
        for rate, expected in cases:
            with self.subTest(rate=rate):
                self.assertEqual(classify_snow(rate), expected)


class LoadRuleTests(SimpleTestCase):
    def level(self, wind, load):
        return assess(wind, 0, 0, load).level

    def test_55_mph_is_no_travel_for_any_load(self):
        self.assertEqual(self.level(55, 0), R.NO_TRAVEL)

    def test_45_to_54_mph_over_30000_lb_is_no_travel(self):
        self.assertEqual(self.level(50, 30_001), R.NO_TRAVEL)
        self.assertEqual(self.level(50, 30_000), R.SEVERE)  # "over" 30,000 is strict

    def test_35_to_44_mph_over_40000_lb_is_severe(self):
        self.assertEqual(self.level(40, 40_001), R.SEVERE)
        self.assertEqual(self.level(40, 40_000), R.HIGH)

    def test_load_rules_do_not_touch_light_wind(self):
        self.assertEqual(self.level(30, 80_000), R.MODERATE)

    def test_load_note_explains_the_bump(self):
        a = assess(40, 0, 0, 45_000)
        self.assertIn("40,000", a.load_note)


class CombinedAssessmentTests(SimpleTestCase):
    def test_overall_is_worst_factor_and_names_drivers(self):
        a = assess(wind_mph=10, rain_in_hr=0.3, snow_in_hr=1.5, load_lbs=20_000)
        self.assertEqual(a.level, R.HIGH)
        self.assertEqual(a.drivers, ["rain", "snow"])

    def test_low_risk_has_no_drivers(self):
        self.assertEqual(assess(5, 0, 0, 10_000).drivers, [])

    def test_missing_inputs_are_skipped(self):
        self.assertEqual(assess(None, 0.6, None, 0).level, R.SEVERE)
        self.assertIsNone(assess(None, None, None, 0))
