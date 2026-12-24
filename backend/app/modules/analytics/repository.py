from __future__ import annotations

import os
from typing import Any

import psycopg

from .schemas import IMRObservation, IMRPeriod

_IMR_OBSERVATION_QUERY = """
SELECT
    geography.name,
    geography.type,
    metric.name,
    observation.value,
    metric.unit,
    observation.period_start,
    observation.period_end,
    observation.time_granularity,
    observation.quality_status,
    source.title,
    source.source_url,
    source.release_version
FROM observations AS observation
JOIN metrics AS metric
    ON metric.id = observation.metric_id
JOIN geographies AS geography
    ON geography.id = observation.geography_id
JOIN sources AS source
    ON source.id = observation.source_id
WHERE metric.name = 'Infant Mortality Rate'
    AND observation.period_start = %s
    AND observation.period_end = %s
    AND observation.time_granularity = %s
"""


class AnalyticsRepository:
    """Read-only PostgreSQL queries for deterministic IMR analytics."""

    def __init__(
        self,
        connection: psycopg.Connection[Any] | None = None,
        *,
        database_url: str | None = None,
    ) -> None:
        self.connection = connection
        self.database_url = database_url

    def list_imr_observations(self, period: IMRPeriod) -> list[IMRObservation]:
        query = _IMR_OBSERVATION_QUERY + """
ORDER BY geography.name, source.release_version NULLS LAST, source.id
"""
        rows = self._fetch_all(query, self._period_parameters(period))
        return [self._map_observation(row) for row in rows]

    def get_imr_for_geography(
        self,
        geography_name: str,
        period: IMRPeriod,
    ) -> list[IMRObservation]:
        query = _IMR_OBSERVATION_QUERY + """
    AND geography.name = %s
ORDER BY source.release_version NULLS LAST, source.id
"""
        parameters = (*self._period_parameters(period), geography_name)
        rows = self._fetch_all(query, parameters)
        return [self._map_observation(row) for row in rows]

    def compare_imr_geographies(
        self,
        geography_names: list[str],
        period: IMRPeriod,
    ) -> list[IMRObservation]:
        if not geography_names:
            raise ValueError("At least one geography is required for comparison.")

        query = _IMR_OBSERVATION_QUERY + """
    AND geography.name = ANY(%s)
ORDER BY geography.name, source.release_version NULLS LAST, source.id
"""
        parameters = (*self._period_parameters(period), geography_names)
        rows = self._fetch_all(query, parameters)
        return [self._map_observation(row) for row in rows]

    def list_imr_years(self) -> list[int]:
        """Distinct calendar years with annual (YEAR granularity) IMR data."""
        rows = self._fetch_all(
            """
            SELECT DISTINCT EXTRACT(YEAR FROM observation.period_start)::int AS year
            FROM observations AS observation
            JOIN metrics AS metric ON metric.id = observation.metric_id
            JOIN geographies AS geography ON geography.id = observation.geography_id
            WHERE metric.name = 'Infant Mortality Rate'
              AND observation.time_granularity = 'YEAR'
              AND geography.type = 'STATE_UT'
            ORDER BY year DESC
            """,
            (),
        )
        return [int(row[0]) for row in rows]

    def list_imr_trend(
        self,
        geography_names: list[str],
        from_year: int,
        to_year: int,
    ) -> list[IMRObservation]:
        """Annual IMR observations for geographies across a year range.

        Only years with reported data return rows; missing years stay missing.
        """
        query = """
SELECT
    geography.name,
    geography.type,
    metric.name,
    observation.value,
    metric.unit,
    observation.period_start,
    observation.period_end,
    observation.time_granularity,
    observation.quality_status,
    source.title,
    source.source_url,
    source.release_version
FROM observations AS observation
JOIN metrics AS metric
    ON metric.id = observation.metric_id
JOIN geographies AS geography
    ON geography.id = observation.geography_id
JOIN sources AS source
    ON source.id = observation.source_id
WHERE metric.name = 'Infant Mortality Rate'
    AND observation.time_granularity = 'YEAR'
    AND EXTRACT(YEAR FROM observation.period_start) BETWEEN %s AND %s
    AND geography.name = ANY(%s)
ORDER BY geography.name, observation.period_start, source.release_version NULLS LAST, source.id
"""
        rows = self._fetch_all(query, (from_year, to_year, geography_names))
        return [self._map_observation(row) for row in rows]

    def _fetch_all(
        self,
        query: str,
        parameters: tuple[object, ...],
    ) -> list[tuple[Any, ...]]:
        if self.connection is not None:
            return self._execute(self.connection, query, parameters)

        database_url = self.database_url or os.environ.get("DATABASE_URL")
        if not database_url:
            raise RuntimeError("DATABASE_URL must be set for analytics queries.")
        with psycopg.connect(database_url) as connection:
            return self._execute(connection, query, parameters)

    @staticmethod
    def _execute(
        connection: psycopg.Connection[Any],
        query: str,
        parameters: tuple[object, ...],
    ) -> list[tuple[Any, ...]]:
        with connection.cursor() as cursor:
            cursor.execute(query, parameters)
            return cursor.fetchall()

    @staticmethod
    def _period_parameters(period: IMRPeriod) -> tuple[object, ...]:
        return (
            period.period_start,
            period.period_end,
            period.time_granularity,
        )

    @staticmethod
    def _map_observation(row: tuple[Any, ...]) -> IMRObservation:
        return IMRObservation(
            geography_name=row[0],
            geography_type=row[1],
            metric_name=row[2],
            value=row[3],
            unit=row[4],
            period_start=row[5],
            period_end=row[6],
            time_granularity=row[7],
            quality_status=row[8],
            source_title=row[9],
            source_url=row[10],
            source_release_version=row[11],
        )
