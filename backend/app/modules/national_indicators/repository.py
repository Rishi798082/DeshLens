from __future__ import annotations

import os
from typing import Any

import psycopg


class NationalRepository:
    """Read-only PostgreSQL queries for India States/UT indicators."""

    def __init__(
        self,
        connection: psycopg.Connection[Any] | None = None,
        *,
        database_url: str | None = None,
    ) -> None:
        self.connection = connection
        self.database_url = database_url

    def _fetch_all(
        self, query: str, parameters: tuple[object, ...] = ()
    ) -> list[tuple[Any, ...]]:
        if self.connection is not None:
            return self._execute(self.connection, query, parameters)
        database_url = self.database_url or os.environ.get("DATABASE_URL")
        if not database_url:
            raise RuntimeError("DATABASE_URL must be set for national queries.")
        with psycopg.connect(database_url) as connection:
            return self._execute(connection, query, parameters)

    @staticmethod
    def _execute(connection, query, parameters):
        with connection.cursor() as cursor:
            cursor.execute(query, parameters)
            return cursor.fetchall()

    def list_domains(self) -> list[tuple[Any, ...]]:
        return self._fetch_all(
            """
            SELECT d.name, d.description,
                   count(DISTINCT m.id) AS indicator_count,
                   count(DISTINCT m.id) FILTER (
                       WHERE EXISTS (
                           SELECT 1 FROM observations AS o
                           JOIN geographies AS g ON g.id = o.geography_id
                           WHERE o.metric_id = m.id
                             AND g.type = 'STATE_UT'
                       )
                   ) AS available_count
            FROM domains AS d
            LEFT JOIN metrics AS m ON m.domain_id = d.id
            GROUP BY d.id, d.name, d.description
            ORDER BY d.name
            """
        )

    def list_indicators(self, domain_name: str | None = None) -> list[tuple[Any, ...]]:
        query = """
            SELECT d.name, m.name, m.unit, m.direction, m.definition,
                   EXISTS (
                       SELECT 1 FROM observations AS o
                       JOIN geographies AS g ON g.id = o.geography_id
                       WHERE o.metric_id = m.id
                         AND g.type = 'STATE_UT'
                   ) AS has_data
            FROM metrics AS m
            JOIN domains AS d ON d.id = m.domain_id
            """
        parameters: tuple[object, ...] = ()
        if domain_name:
            query += "WHERE d.name = %s "
            parameters = (domain_name,)
        query += "ORDER BY d.name, m.name"
        return self._fetch_all(query, parameters)

    def list_states(self) -> list[tuple[Any, ...]]:
        return self._fetch_all(
            """
            SELECT name, code FROM geographies
            WHERE type = 'STATE_UT'
            ORDER BY name
            """
        )

    def metric_by_name(
        self, domain_name: str, metric_name: str
    ) -> tuple[Any, ...] | None:
        rows = self._fetch_all(
            """
            SELECT m.name, m.unit, m.direction
            FROM metrics AS m
            JOIN domains AS d ON d.id = m.domain_id
            WHERE d.name = %s AND m.name = %s
            ORDER BY m.id
            LIMIT 1
            """,
            (domain_name, metric_name),
        )
        return rows[0] if rows else None

    def list_series(
        self,
        domain_name: str,
        metric_name: str,
        state_names: list[str] | None,
        from_year: int,
        to_year: int,
    ) -> list[tuple[Any, ...]]:
        query = """
            SELECT g.name,
                   EXTRACT(YEAR FROM o.period_start)::int AS year,
                   EXTRACT(YEAR FROM o.period_end)::int AS period_end_year,
                   o.time_granularity,
                   o.value,
                   o.quality_status,
                   src.title,
                   src.release_version
            FROM observations AS o
            LEFT JOIN sources AS src ON src.id = o.source_id
            JOIN metrics AS m ON m.id = o.metric_id
            JOIN domains AS d ON d.id = m.domain_id
            JOIN geographies AS g ON g.id = o.geography_id
            WHERE d.name = %s AND m.name = %s
              AND EXTRACT(YEAR FROM o.period_start) BETWEEN %s AND %s
              AND o.value IS NOT NULL
              AND g.type = 'STATE_UT'
            """
        parameters: list[object] = [domain_name, metric_name, from_year, to_year]
        if state_names:
            query += "AND g.name = ANY(%s) "
            parameters.append(state_names)
        query += "ORDER BY g.name, o.period_start"
        return self._fetch_all(query, tuple(parameters))

    def list_year_values(self, year: int) -> list[tuple[Any, ...]]:
        """Latest available value per (state, metric) not after ``year``.

        Returns the actual reporting year of each value so scores can
        state honestly which year the data comes from. Survey spans
        (e.g. NFHS-5 2019-21) are keyed by their starting year.
        """
        return self._fetch_all(
            """
            SELECT DISTINCT ON (m.id, g.id)
                   d.name, m.name, m.direction,
                   g.name,
                   EXTRACT(YEAR FROM o.period_start)::int AS value_year,
                   o.value
            FROM observations AS o
            JOIN metrics AS m ON m.id = o.metric_id
            JOIN domains AS d ON d.id = m.domain_id
            JOIN geographies AS g ON g.id = o.geography_id
            WHERE EXTRACT(YEAR FROM o.period_start) <= %s
              AND o.value IS NOT NULL
              AND g.type = 'STATE_UT'
            ORDER BY m.id, g.id, o.period_start DESC
            """,
            (year,),
        )

    def list_latest_years(self) -> list[tuple[Any, ...]]:
        """Latest reporting (period-start) year per State/UT across all KPIs."""
        return self._fetch_all(
            """
            SELECT g.name, MAX(EXTRACT(YEAR FROM o.period_start))::int AS latest_year
            FROM observations AS o
            JOIN geographies AS g ON g.id = o.geography_id
            WHERE g.type = 'STATE_UT' AND o.value IS NOT NULL
            GROUP BY g.name
            """
        )
