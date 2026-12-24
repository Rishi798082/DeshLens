from __future__ import annotations

from unittest import TestCase

from app.modules.analytics.service import AnalyticsService


class FakeAnalyticsRepository:
    def __init__(self) -> None:
        self.trend_args = None

    def list_imr_years(self) -> list[int]:
        return [2024, 2020, 2015]

    def list_imr_trend(self, geography_names, from_year, to_year):
        self.trend_args = (geography_names, from_year, to_year)
        return []


class ImrYearsAndTrendTest(TestCase):
    def setUp(self) -> None:
        self.repository = FakeAnalyticsRepository()
        self.service = AnalyticsService(self.repository)  # type: ignore[arg-type]

    def test_years_are_passed_through_descending(self) -> None:
        self.assertEqual(self.service.list_imr_years(), [2024, 2020, 2015])

    def test_trend_passes_arguments_to_repository(self) -> None:
        self.assertEqual(
            self.service.get_imr_trend(["Maharashtra", "Kerala"], 2005, 2024),
            [],
        )
        self.assertEqual(
            self.repository.trend_args,
            (["Maharashtra", "Kerala"], 2005, 2024),
        )

    def test_trend_requires_at_least_one_geography(self) -> None:
        with self.assertRaises(ValueError):
            self.service.get_imr_trend([], 2005, 2024)

    def test_trend_requires_ordered_years(self) -> None:
        with self.assertRaises(ValueError):
            self.service.get_imr_trend(["Maharashtra"], 2024, 2005)
