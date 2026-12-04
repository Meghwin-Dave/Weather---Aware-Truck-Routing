from django.test import SimpleTestCase

from planner.domain.recommend import RouteScore, pick_best, rank_routes


def score(rid, nt=0.0, severe=0.0, high=0.0, avg=0.0, hours=10.0):
    return RouteScore(rid, nt, severe, high, avg, hours * 3600)


class RecommendationTests(SimpleTestCase):
    def test_fewest_severe_miles_wins_even_if_slower(self):
        d = pick_best([score("A", severe=25, hours=10), score("B", severe=0, high=50, hours=14)])
        self.assertEqual(d.winner, "B")
        self.assertEqual(d.eliminated, {"A": "severe_miles"})

    def test_no_travel_miles_outrank_severe_miles(self):
        d = pick_best([score("A", nt=10), score("B", severe=200)])
        self.assertEqual(d.winner, "B")

    def test_high_miles_break_severe_ties(self):
        d = pick_best([score("A", severe=25, high=50), score("B", severe=25, high=25, hours=20)])
        self.assertEqual(d.winner, "B")
        self.assertEqual(d.eliminated["A"], "high_miles")

    def test_average_risk_then_time(self):
        d = pick_best([score("A", avg=0.5, hours=9), score("B", avg=0.2, hours=12)])
        self.assertEqual(d.winner, "B")
        self.assertEqual(d.eliminated["A"], "average_risk")

    def test_tiny_risk_differences_defer_to_travel_time(self):
        # 0.04 avg-risk and 0.5 high-mile differences are within tolerance.
        d = pick_best([score("A", high=0.5, avg=0.24, hours=9), score("B", avg=0.2, hours=12)])
        self.assertEqual(d.winner, "A")
        self.assertEqual(d.eliminated["B"], "duration_s")

    def test_full_ranking(self):
        order, first = rank_routes([score("A", severe=50), score("B", high=10), score("C", hours=8)])
        self.assertEqual(order, ["C", "B", "A"])
        self.assertEqual(first.winner, "C")
