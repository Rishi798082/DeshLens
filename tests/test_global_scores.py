from __future__ import annotations

from decimal import Decimal
from unittest import TestCase

from app.modules.global_indicators.service import GlobalService


class FakeGlobalRepository:
    """In-memory stand-in returning list_year_values-shaped rows."""

    def list_year_values(self, year: int):
        assert year == 2024
        D = Decimal
        return [
            # Economy: GDP per capita (higher is better) and inflation (lower is better)
            ("Economy", "GDP per Capita", "NY.GDP.PCAP.CD", "HIGHER_IS_BETTER", "IND", "India", D("1000")),
            ("Economy", "GDP per Capita", "NY.GDP.PCAP.CD", "HIGHER_IS_BETTER", "USA", "United States", D("10000")),
            ("Economy", "GDP per Capita", "NY.GDP.PCAP.CD", "HIGHER_IS_BETTER", "FRA", "France", D("5000")),
            ("Economy", "CPI Inflation", "FP.CPI.TOTL.ZG", "LOWER_IS_BETTER", "IND", "India", D("6")),
            ("Economy", "CPI Inflation", "FP.CPI.TOTL.ZG", "LOWER_IS_BETTER", "USA", "United States", D("2")),
            ("Economy", "CPI Inflation", "FP.CPI.TOTL.ZG", "LOWER_IS_BETTER", "FRA", "France", D("4")),
            # Healthcare: IMR (lower is better)
            ("Healthcare", "IMR", "SP.DYN.IMRT.IN", "LOWER_IS_BETTER", "IND", "India", D("30")),
            ("Healthcare", "IMR", "SP.DYN.IMRT.IN", "LOWER_IS_BETTER", "USA", "United States", D("5")),
            ("Healthcare", "IMR", "SP.DYN.IMRT.IN", "LOWER_IS_BETTER", "FRA", "France", D("6")),
            # Demographics: population is NEUTRAL and must never affect scores
            ("Demographics", "Population", "SP.POP.TOTL", "NEUTRAL", "IND", "India", D("100")),
            ("Demographics", "Population", "SP.POP.TOTL", "NEUTRAL", "USA", "United States", D("10")),
        ]


class GlobalScoresTest(TestCase):
    def setUp(self) -> None:
        self.response = GlobalService(FakeGlobalRepository()).get_scores(2024)
        self.by_code = {c.country_code: c for c in self.response.countries}

    def test_countries_sorted_by_overall_score(self) -> None:
        self.assertEqual(
            [c.country_code for c in self.response.countries],
            ["USA", "FRA", "IND"],
        )

    def test_domain_scores_are_direction_aware(self) -> None:
        def economy(code: str) -> float:
            scores = {
                d.domain_name: d for d in self.by_code[code].domain_scores
            }
            return float(scores["Economy"].score)

        self.assertAlmostEqual(economy("IND"), 0.0, places=6)
        self.assertAlmostEqual(economy("USA"), 10.0, places=6)
        # FRA: GDPpc (5000-1000)/9000*10 = 4.444.., inflation (6-4)/(6-2)*10 = 5
        self.assertAlmostEqual(economy("FRA"), (4.4444444 + 5) / 2, places=4)

    def test_overall_score_uses_weights_and_reports_coverage(self) -> None:
        # Only Economy (8) and Healthcare (12) have directional data -> coverage 20%.
        for country in self.response.countries:
            self.assertEqual(country.weighted_coverage, Decimal("20"))
        self.assertAlmostEqual(
            float(self.by_code["USA"].overall_score), 10.0, places=6
        )
        self.assertAlmostEqual(
            float(self.by_code["IND"].overall_score), 0.0, places=6
        )
        # FRA healthcare: (30-6)/(30-5)*10 = 9.6; overall = (4.7222*8 + 9.6*12)/20
        self.assertAlmostEqual(
            float(self.by_code["FRA"].overall_score),
            ((4.4444444 + 5) / 2 * 8 + 9.6 * 12) / 20,
            places=4,
        )

    def test_neutral_domain_has_no_score(self) -> None:
        demographics = {
            d.domain_name: d
            for d in self.by_code["IND"].domain_scores
        }["Demographics"]
        self.assertIsNone(demographics.score)
        self.assertEqual(demographics.indicators_used, 0)

    def test_score_history_uses_same_scoring(self) -> None:
        service = GlobalService(FakeGlobalRepository())
        history = service.get_score_history("Overall", ["IND", "FRA"], 2024, 2024)
        by_code = {c.country_code: c for c in history.countries}
        self.assertEqual(len(by_code["IND"].points), 1)
        self.assertAlmostEqual(float(by_code["IND"].points[0].score), 0.0, places=6)
        self.assertAlmostEqual(
            float(by_code["FRA"].points[0].score),
            ((4.4444444 + 5) / 2 * 8 + 9.6 * 12) / 20,
            places=4,
        )

        healthcare = service.get_score_history(
            "Healthcare", ["FRA"], 2024, 2024
        )
        self.assertAlmostEqual(
            float(healthcare.countries[0].points[0].score), 9.6, places=6
        )

    def test_score_history_rejects_unknown_domain(self) -> None:
        with self.assertRaises(LookupError):
            GlobalService(FakeGlobalRepository()).get_score_history(
                "Nope", ["IND"], 2024, 2024
            )

    def test_weights_sum_to_100_and_cover_all_mockup_domains(self) -> None:
        self.assertEqual(
            sum(self.response.weights.values(), Decimal(0)), Decimal("100")
        )
        self.assertEqual(len(self.response.weights), 14)
        self.assertIn("methodology", self.response.model_dump())
