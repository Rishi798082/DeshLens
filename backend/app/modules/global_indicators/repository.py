from __future__ import annotations

import os
from typing import Any

import psycopg


class GlobalRepository:
    """Read-only PostgreSQL queries for global indicators and scores."""

    def __init__(
        self,
        connection: psycopg.Connection[Any] | None = None,
        *,
        database_url: str | None = None,
    ) -> None:
        self.connection = connection
        self.database_url = database_url

    def _fetch_all(self, query: str, parameters: tuple[object, ...] = ()) -> list[tuple[Any, ...]]:
        if self.connection is not None:
            return self._execute(self.connection, query, parameters)
        database_url = self.database_url or os.environ.get("DATABASE_URL")
        if not database_url:
            raise RuntimeError("DATABASE_URL must be set for global queries.")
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
                   count(m.id) AS indicator_count,
                   count(m.external_code) AS mapped_count
            FROM domains AS d
            LEFT JOIN metrics AS m ON m.domain_id = d.id
            GROUP BY d.id, d.name, d.description
            ORDER BY d.name
            """
        )

    def list_indicators(self, domain_name: str | None = None) -> list[tuple[Any, ...]]:
        query = """
            SELECT d.name, m.name, m.unit, m.direction,
                   m.external_code, m.external_source, m.definition
            FROM metrics AS m
            JOIN domains AS d ON d.id = m.domain_id
            """
        parameters: tuple[object, ...] = ()
        if domain_name:
            query += "WHERE d.name = %s "
            parameters = (domain_name,)
        query += "ORDER BY d.name, m.name"
        return self._fetch_all(query, parameters)

    def list_countries(self) -> list[tuple[Any, ...]]:
        return self._fetch_all(
            """
            SELECT name, code FROM geographies
            WHERE type = 'COUNTRY'
            ORDER BY name
            """
        )

    def metric_by_code(self, code: str) -> tuple[Any, ...] | None:
        rows = self._fetch_all(
            """
            SELECT name, unit FROM metrics
            WHERE external_code = %s
            ORDER BY id
            LIMIT 1
            """,
            (code,),
        )
        return rows[0] if rows else None

    def list_series(
        self,
        code: str,
        country_codes: list[str] | None,
        from_year: int,
        to_year: int,
    ) -> list[tuple[Any, ...]]:
        query = """
            SELECT g.code, g.name,
                   EXTRACT(YEAR FROM o.period_start)::int AS year,
                   o.value
            FROM observations AS o
            JOIN metrics AS m ON m.id = o.metric_id
            JOIN geographies AS g ON g.id = o.geography_id
            WHERE m.external_code = %s
              AND o.time_granularity = 'YEAR'
              AND EXTRACT(YEAR FROM o.period_start) BETWEEN %s AND %s
              AND o.value IS NOT NULL
              AND g.code IS NOT NULL
            """
        parameters: list[object] = [code, from_year, to_year]
        if country_codes:
            query += "AND g.code = ANY(%s) "
            parameters.append(country_codes)
        query += "ORDER BY g.name, o.period_start"
        return self._fetch_all(query, tuple(parameters))

    def list_latest_years(self) -> list[tuple[Any, ...]]:
        """Latest reporting year per country across catalogue-mapped indicators."""
        return self._fetch_all(
            """
            SELECT g.code, MAX(EXTRACT(YEAR FROM o.period_start))::int AS latest_year
            FROM observations AS o
            JOIN metrics AS m ON m.id = o.metric_id
            JOIN geographies AS g ON g.id = o.geography_id
            WHERE m.external_code IS NOT NULL
              AND o.time_granularity = 'YEAR'
              AND o.value IS NOT NULL
              AND g.type = 'COUNTRY'
              AND g.code IS NOT NULL
            GROUP BY g.code
            """
        )

    def list_year_values(self, year: int) -> list[tuple[Any, ...]]:
        """All directional-catalogue observation values for one year (score input)."""
        return self._fetch_all(
            """
            SELECT d.name, m.name, m.external_code, m.direction,
                   g.code, g.name, o.value
            FROM observations AS o
            JOIN metrics AS m ON m.id = o.metric_id
            JOIN domains AS d ON d.id = m.domain_id
            JOIN geographies AS g ON g.id = o.geography_id
            WHERE m.external_code IS NOT NULL
              AND o.time_granularity = 'YEAR'
              AND EXTRACT(YEAR FROM o.period_start) = %s
              AND o.value IS NOT NULL
              AND g.type = 'COUNTRY'
              AND g.code IS NOT NULL
            ORDER BY d.name, m.name, g.name
            """,
            (year,),
        )
