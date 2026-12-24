from __future__ import annotations

from decimal import Decimal
from unittest import TestCase

from app.modules.national_indicators.service import NationalService


class FakeNationalRepository:
    """In-memory stand-in returning repository-shaped rows."""

    def list_year_values(self, year: int):
        D = Decimal
        return [
            # Healthcare IMR (lower is better), mixed reporting years
            ("Healthcare", "Infant Mortality Rate", "LOWER_IS_BETTER", "Kerala", 2020, D("6")),
            ("Healthcare", "Infant Mortality Rate", "LOWER_IS_BETTER", "Maharashtra", 2020, D("16")),
            ("Healthcare", "Infant Mortality Rate", "LOWER_IS_BETTER", "Madhya Pradesh", 2020, D("43")),
            # Economy growth (higher is better), fiscal year keyed 2024
            ("Economy", "Real GSDP / GDP Growth", "HIGHER_IS_BETTER", "Kerala", 2024, D("3")),
            ("Economy", "Real GSDP / GDP Growth", "HIGHER_IS_BETTER", "Maharashtra", 2024, D("7")),
            ("Economy", "Real GSDP / GDP Growth", "HIGHER_IS_BETTER", "Madhya Pradesh", 2024, D("5")),
            # Agriculture share is NEUTRAL and must never affect scores
            ("Economy", "Agriculture Share of GVA", "NEUTRAL", "Kerala", 2024, D("10")),
            ("Economy", "Agriculture Share of GVA", "NEUTRAL", "Maharashtra", 2024, D("12")),
        ]

    def metric_by_name(self, domain_name: str, metric_name: str):
        if (domain_name, metric_name) == ("Healthcare", "Infant Mortality Rate"):
            return ("Infant Mortality Rate", "Deaths per 1,000 live births", "LOWER_IS_BETTER")
        return None

    def list_series(self, domain_name, metric_name, state_names, from_year, to_year):
        return [
            ("Maharashtra", 2020, 2020, "YEAR", Decimal("16"), "VALIDATED", "SRS 2020", "SRS_STAT_2020"),
            ("Kerala", 2019, 2021, "MULTI_YEAR", Decimal("4.42"), "VALIDATED", "NFHS-5", "NFHS5"),
        ]


class NationalScoresTest(TestCase):
    def setUp(self) -> None:
        self.response = NationalService(FakeNationalRepository()).get_scores(2024)
        self.by_state = {s.state_name: s for s in self.response.states}

    def test_states_sorted_by_overall_score(self) -> None:
        self.assertEqual(
            [s.state_name for s in self.response.states],
            ["Maharashtra", "Kerala", "Madhya Pradesh"],
        )

    def test_domain_scores_are_direction_aware(self) -> None:
        def domain(state: str, name: str) -> float:
            scores = {d.domain_name: d for d in self.by_state[state].domain_scores}
            return float(scores[name].score)

        # IMR inverted: best (Kerala 6) -> 10, worst (MP 43) -> 0.
        self.assertAlmostEqual(domain("Kerala", "Healthcare"), 10.0, places=6)
        self.assertAlmostEqual(domain("Madhya Pradesh", "Healthcare"), 0.0, places=6)
        # Growth direct: best (Maharashtra 7) -> 10, Kerala 3 -> 0.
        self.assertAlmostEqual(domain("Maharashtra", "Economy"), 10.0, places=6)
        self.assertAlmostEqual(domain("Kerala", "Economy"), 0.0, places=6)

    def test_coverage_and_latest_years_are_honest(self) -> None:
        # Only Economy (8) + Healthcare (12) directional -> 20% coverage.
        for state in self.response.states:
            self.assertEqual(state.weighted_coverage, Decimal("20"))
        kerala = self.by_state["Kerala"]
        self.assertEqual(kerala.latest_year, 2024)
        healthcare = next(
            d for d in kerala.domain_scores if d.domain_name == "Healthcare"
        )
        self.assertEqual(healthcare.latest_year, 2020)

    def test_neutral_domains_have_no_score(self) -> None:
        demo = next(
            d
            for d in self.by_state["Kerala"].domain_scores
            if d.domain_name == "Demographics"
        )
        self.assertIsNone(demo.score)


class NationalSeriesTest(TestCase):
    def test_series_shape_and_unknown_metric(self) -> None:
        service = NationalService(FakeNationalRepository())
        series = service.get_series(
            "Healthcare", "Infant Mortality Rate", ["Maharashtra"], 2005, 2024
        )
        self.assertEqual(len(series.points), 2)
        self.assertEqual(series.points[1].granularity, "MULTI_YEAR")
        with self.assertRaises(LookupError):
            service.get_series("Healthcare", "Nope", None, 2005, 2024)

    def test_score_history_rejects_unknown_domain(self) -> None:
        service = NationalService(FakeNationalRepository())
        with self.assertRaises(LookupError):
            service.get_score_history("Nope", None, 2005, 2024)
