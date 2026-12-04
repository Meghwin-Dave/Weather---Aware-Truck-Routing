from django.test import SimpleTestCase

from planner.domain.exposure import compute_exposure, coverage_spans
from planner.domain.geo import haversine_mi, simplify_indices
from planner.domain.risk import RiskLevel as R
from planner.domain.track import Track, checkpoint_miles

# Along the equator one degree of longitude is ~69.09 miles.
DEG_MI = haversine_mi((0, 0), (0, 1))


def straight_track(segment_seconds=None, total_seconds=3600 * 2, max_speed=None):
    coords = [(0.0, 0.0), (0.0, 1.0), (0.0, 2.0)]
    return Track.build(coords, segment_seconds, total_seconds, max_speed)


class CheckpointMilesTests(SimpleTestCase):
    def test_regular_markers_plus_destination(self):
        self.assertEqual(checkpoint_miles(60, 25), [0, 25, 50, 60])

    def test_marker_too_close_to_destination_is_dropped(self):
        self.assertEqual(checkpoint_miles(52, 25), [0, 25, 52])

    def test_short_trip_has_origin_and_destination(self):
        self.assertEqual(checkpoint_miles(3, 10), [0, 3])


class TrackTests(SimpleTestCase):
    def test_eta_follows_per_segment_durations(self):
        # First degree takes 1 h, second takes 3 h.
        t = straight_track(segment_seconds=[3600, 3 * 3600], total_seconds=4 * 3600)
        self.assertAlmostEqual(t.at_mile(DEG_MI).seconds, 3600, places=3)
        self.assertAlmostEqual(t.at_mile(1.5 * DEG_MI).seconds, 2.5 * 3600, places=3)
        self.assertAlmostEqual(t.total_seconds, 4 * 3600)

    def test_missing_durations_are_spread_by_distance(self):
        t = straight_track(segment_seconds=None, total_seconds=7200)
        self.assertAlmostEqual(t.at_mile(DEG_MI).seconds, 3600, places=3)

    def test_truck_speed_cap_slows_fast_segments(self):
        # 69 mi in 30 min is 138 mph: capped at 60 mph -> 69.09 min per segment.
        t = straight_track(segment_seconds=[1800, 1800], total_seconds=3600, max_speed=60)
        self.assertAlmostEqual(t.total_seconds, 2 * DEG_MI / 60 * 3600, places=3)

    def test_position_at_time_is_inverse_of_time_at_position(self):
        t = straight_track(segment_seconds=[3600, 3 * 3600], total_seconds=4 * 3600)
        p = t.at_seconds(2 * 3600)
        self.assertAlmostEqual(p.lon, 1 + 1 / 3, places=6)  # 1 h into the 3 h segment
        self.assertEqual(t.at_seconds(10**9).lon, 2.0)

    def test_simplify_drops_collinear_points(self):
        pts = [(0, i * 0.1) for i in range(11)] + [(1, 1)]
        self.assertEqual(simplify_indices(pts, 0.001), [0, 10, 11])


class ExposureTests(SimpleTestCase):
    def test_each_checkpoint_covers_half_way_to_its_neighbours(self):
        self.assertEqual(coverage_spans([0, 25, 50, 60]), [(0, 12.5), (12.5, 37.5), (37.5, 55), (55, 60)])

    def test_miles_by_level_and_weighted_average(self):
        e = compute_exposure([0, 25, 50, 60], [R.LOW, R.SEVERE, R.HIGH, R.LOW])
        self.assertEqual(e.miles(R.SEVERE), 25)
        self.assertEqual(e.miles(R.HIGH), 17.5)
        self.assertEqual(e.miles(R.LOW), 17.5)
        self.assertAlmostEqual(e.average_risk, (25 * 3 + 17.5 * 2) / 60)
        self.assertEqual(e.max_level, R.SEVERE)

    def test_unknown_checkpoints_are_excluded_from_average(self):
        e = compute_exposure([0, 10, 20], [R.HIGH, None, R.HIGH])
        self.assertEqual(e.unknown_miles, 10)
        self.assertEqual(e.average_risk, 2)
