from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest import TestCase
from unittest.mock import Mock

from app.modules.analytics.repository import AnalyticsRepository
from app.modules.analytics.schemas import IMRObservation, IMRPeriod
from app.modules.analytics.service import (
    AnalyticsService,
    MissingGeographiesError,
    MissingIMRValuesError,
    NoIMRObservationsError,
)


class FakeCursor:
    def __init__(self, rows: list[tuple[object, ...]]) -> None:
        self.rows = rows
        self.query = ""
        self.parameters: tuple[object, ...] | None = None

    def __enter__(self) -> FakeCursor:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> bool:
        return False

    def execute(self, query: str, parameters: tuple[object, ...]) -> None:
        self.query = query
        self.parameters = parameters

    def fetchall(self) -> list[tuple[object, ...]]:
        return self.rows


class FakeConnection:
    def __init__(self, cursor: FakeCursor) -> None:
        self.fake_cursor = cursor

    def cursor(self) -> FakeCursor:
        return self.fake_cursor


class AnalyticsRepositoryTests(TestCase):
    def setUp(self) -> None:
        self.period = IMRPeriod(
            period_start=date(2024, 1, 1),
            period_end=date(2024, 12, 31),
            time_granularity="YEAR",
        )
        self.row = (
            "Andhra Pradesh",
            "STATE_UT",
            "Infant Mortality Rate",
            Decimal("18"),
            "Deaths per 1,000 live births",
            date(2024, 1, 1),
            date(2024, 12, 31),
            "YEAR",
            "PROVISIONAL",
            "SRS Statistical Report 2024",
            "https://censusindia.gov.in/nada/index.php/catalog/47152",
            "SRS_STAT_2024",
        )

    def _repository(self, rows: list[tuple[object, ...]]) -> tuple[AnalyticsRepository, FakeCursor]:
        cursor = FakeCursor(rows)
        return AnalyticsRepository(connection=FakeConnection(cursor)), cursor

    def test_list_maps_observation_and_source_provenance(self) -> None:
        repository, cursor = self._repository([self.row])

        observations = repository.list_imr_observations(self.period)

        self.assertEqual(len(observations), 1)
        observation = observations[0]
        self.assertEqual(observation.geography_name, "Andhra Pradesh")
        self.assertEqual(observation.geography_type, "STATE_UT")
        self.assertEqual(observation.metric_name, "Infant Mortality Rate")
        self.assertEqual(observation.value, Decimal("18"))
        self.assertEqual(observation.unit, "Deaths per 1,000 live births")
        self.assertEqual(observation.period_start, self.period.period_start)
        self.assertEqual(observation.period_end, self.period.period_end)
        self.assertEqual(observation.time_granularity, "YEAR")
        self.assertEqual(observation.quality_status, "PROVISIONAL")
        self.assertEqual(observation.source_title, "SRS Statistical Report 2024")
        self.assertEqual(
            observation.source_url,
            "https://censusindia.gov.in/nada/index.php/catalog/47152",
        )
        self.assertEqual(observation.source_release_version, "SRS_STAT_2024")
        self.assertEqual(
            cursor.parameters,
            (date(2024, 1, 1), date(2024, 12, 31), "YEAR"),
        )

    def test_single_geography_query_uses_name_and_exact_period(self) -> None:
        repository, cursor = self._repository([self.row])

        observations = repository.get_imr_for_geography("Andhra Pradesh", self.period)

        self.assertEqual([item.geography_name for item in observations], ["Andhra Pradesh"])
        self.assertIn("geography.name = %s", cursor.query)
        self.assertEqual(
            cursor.parameters,
            (date(2024, 1, 1), date(2024, 12, 31), "YEAR", "Andhra Pradesh"),
        )

    def test_multi_geography_comparison_uses_one_parameterized_query(self) -> None:
        repository, cursor = self._repository([self.row])

        observations = repository.compare_imr_geographies(
            ["Andhra Pradesh", "Kerala"],
            self.period,
        )

        self.assertEqual(len(observations), 1)
        self.assertIn("geography.name = ANY(%s)", cursor.query)
        self.assertEqual(
            cursor.parameters,
            (date(2024, 1, 1), date(2024, 12, 31), "YEAR", ["Andhra Pradesh", "Kerala"]),
        )

    def test_period_query_keeps_multi_year_granularity_explicit(self) -> None:
        repository, cursor = self._repository([self.row])
        multi_year_period = IMRPeriod(
            period_start=date(2022, 1, 1),
            period_end=date(2024, 12, 31),
            time_granularity="MULTI_YEAR",
        )

        repository.list_imr_observations(multi_year_period)

        self.assertEqual(
            cursor.parameters,
            (date(2022, 1, 1), date(2024, 12, 31), "MULTI_YEAR"),
        )


class AnalyticsServiceTests(TestCase):
    def setUp(self) -> None:
        self.period = IMRPeriod(
            period_start=date(2024, 1, 1),
            period_end=date(2024, 12, 31),
            time_granularity="YEAR",
        )
        self.repository = Mock()
        self.service = AnalyticsService(repository=self.repository)

    def _observation(
        self,
        geography_name: str,
        value: Decimal | None,
    ) -> IMRObservation:
        return IMRObservation(
            geography_name=geography_name,
            geography_type="STATE_UT",
            metric_name="Infant Mortality Rate",
            value=value,
            unit="Deaths per 1,000 live births",
            period_start=self.period.period_start,
            period_end=self.period.period_end,
            time_granularity=self.period.time_granularity,
            quality_status="PROVISIONAL",
            source_title="SRS Statistical Report 2024",
            source_url="https://example.test/srs-2024",
            source_release_version="SRS_STAT_2024",
        )

    def test_calculates_deterministic_descriptive_statistics(self) -> None:
        self.repository.list_imr_observations.return_value = [
            self._observation("A", Decimal("10")),
            self._observation("B", Decimal("20")),
            self._observation("C", Decimal("40")),
            self._observation("D", Decimal("50")),
        ]

        statistics = self.service.calculate_statistics(self.period)

        self.assertEqual(statistics.count, 4)
        self.assertEqual(statistics.minimum, Decimal("10"))
        self.assertEqual(statistics.maximum, Decimal("50"))
        self.assertEqual(statistics.mean, Decimal("30"))
        self.assertEqual(statistics.median, Decimal("30"))
        self.repository.list_imr_observations.assert_called_once_with(self.period)

    def test_statistics_reject_null_values_instead_of_dropping_rows(self) -> None:
        self.repository.list_imr_observations.return_value = [
            self._observation("India", None)
        ]

        with self.assertRaises(MissingIMRValuesError):
            self.service.calculate_statistics(self.period)

    def test_missing_single_geography_raises_explicit_error(self) -> None:
        self.repository.get_imr_for_geography.return_value = []

        with self.assertRaises(NoIMRObservationsError):
            self.service.get_imr_for_geography("Unknown State", self.period)

    def test_comparison_raises_for_any_missing_requested_geography(self) -> None:
        self.repository.compare_imr_geographies.return_value = [
            self._observation("Andhra Pradesh", Decimal("18"))
        ]

        with self.assertRaises(MissingGeographiesError) as context:
            self.service.compare_imr_geographies(
                ["Andhra Pradesh", "Unknown State"],
                self.period,
            )

        self.assertEqual(context.exception.geography_names, ["Unknown State"])
