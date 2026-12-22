"""PostgreSQL persistence for World Bank observations (same fact model as SRS)."""

from __future__ import annotations

from datetime import date

import psycopg

from .client import IndicatorObservation

SOURCE_TITLES = {
    "2": "World Development Indicators (World Bank)",
    "57": "Worldwide Governance Indicators (World Bank)",
}


class WorldBankRepository:
    def __init__(self, database_url: str) -> None:
        if not database_url:
            raise ValueError("DATABASE_URL must be set for the World Bank pipeline.")
        self.database_url = database_url

    def ensure_source(self, cursor, wb_source: str) -> int:
        release_version = f"WORLD_BANK_SOURCE_{wb_source}"
        source_url = f"https://api.worldbank.org/v2/source/{wb_source}"
        cursor.execute(
            "SELECT id FROM sources WHERE release_version = %s AND source_url = %s",
            (release_version, source_url),
        )
        found = cursor.fetchone()
        if found:
            return int(found[0])
        cursor.execute(
            """
            INSERT INTO sources
                (publisher, title, source_url, release_version, coverage, methodology)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                "World Bank",
                SOURCE_TITLES.get(wb_source, f"World Bank source {wb_source}"),
                source_url,
                release_version,
                "Countries and aggregates; years as published by the World Bank API.",
                "Values are stored exactly as published; no interpolation or adjustment.",
            ),
        )
        return int(cursor.fetchone()[0])

    def resolve_metric(self, cursor, domain: str, wb_code: str) -> int:
        cursor.execute(
            """
            SELECT m.id FROM metrics AS m
            JOIN domains AS d ON d.id = m.domain_id
            WHERE d.name = %s AND m.external_code = %s
            """,
            (domain, wb_code),
        )
        found = cursor.fetchone()
        if not found:
            raise LookupError(
                f"No metric seeded for domain={domain!r} code={wb_code!r}; "
                "apply sql/006 and sql/007 first."
            )
        return int(found[0])

    def resolve_geography(self, cursor, code: str, name: str) -> int:
        cursor.execute("SELECT id FROM geographies WHERE code = %s", (code,))
        found = cursor.fetchone()
        if found:
            return int(found[0])
        cursor.execute(
            "INSERT INTO geographies (name, type, parent_id, code)"
            " VALUES (%s, 'COUNTRY', NULL, %s) RETURNING id",
            (name, code),
        )
        return int(cursor.fetchone()[0])

    def save_observations(
        self,
        observations: list[IndicatorObservation],
        *,
        domain: str,
        wb_code: str,
        wb_source: str,
    ) -> int:
        """Insert/upsert one indicator series for one catalogue domain. Transactional."""
        if not observations:
            return 0
        with psycopg.connect(self.database_url) as connection:
            with connection.cursor() as cursor:
                source_id = self.ensure_source(cursor, wb_source)
                metric_id = self.resolve_metric(cursor, domain, wb_code)
                rows = []
                for obs in observations:
                    geography_id = self.resolve_geography(
                        cursor, obs.country_code, obs.country_name
                    )
                    rows.append(
                        (
                            metric_id,
                            geography_id,
                            date(obs.year, 1, 1),
                            date(obs.year, 12, 31),
                            obs.value,
                            source_id,
                        )
                    )
                cursor.executemany(
                    """
                    INSERT INTO observations
                        (metric_id, geography_id, period_start, period_end,
                         time_granularity, value, source_id, quality_status, notes)
                    VALUES (%s, %s, %s, %s, 'YEAR', %s, %s, 'VALIDATED',
                            'World Bank API value as published.')
                    ON CONFLICT (metric_id, geography_id, period_start, period_end, source_id)
                    DO UPDATE SET value = EXCLUDED.value,
                                  quality_status = EXCLUDED.quality_status
                    """,
                    rows,
                )
            connection.commit()
        return len(rows)
