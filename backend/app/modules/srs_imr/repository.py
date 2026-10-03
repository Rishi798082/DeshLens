from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess

import psycopg

from .schemas import InternalObservation, NormalizedObservation, SourceDocument


@dataclass(slots=True)
class PersistedObservation:
    observation: InternalObservation
    source_id: int | None = None


class ObservationRepository:
    """Read-only inspection and transactional persistence for SRS observations."""

    def __init__(
        self,
        db_session: psycopg.Connection | None = None,
        *,
        database_url: str | None = None,
    ) -> None:
        self.db_session = db_session
        self.database_url = database_url

    def inspect_dry_run(
        self,
        observations: list[NormalizedObservation],
        metric_name: str,
        source_release_version: str,
    ) -> "DryRunDatabaseResult":
        if not observations:
            raise ValueError("At least one normalized observation is required.")

        values = ",\n".join(
            "("
            f"{index}, {self._sql_literal(observation.geography)}, "
            f"DATE {self._sql_literal(observation.period_start.isoformat())}, "
            f"DATE {self._sql_literal(observation.period_end.isoformat())}"
            ")"
            for index, observation in enumerate(observations)
        )
        query = f"""
WITH input (ordinal, geography, period_start, period_end) AS (
    VALUES
        {values}
),
metric_resolution AS (
    SELECT COUNT(*)::integer AS match_count, MIN(id) AS id
    FROM metrics
    WHERE name = {self._sql_literal(metric_name)}
),
source_resolution AS (
    SELECT COUNT(*)::integer AS match_count, MIN(id) AS id
    FROM sources
    WHERE release_version = {self._sql_literal(source_release_version)}
),
country_resolution AS (
    SELECT COUNT(*)::integer AS match_count, MIN(id) AS id
    FROM geographies
    WHERE name = 'India'
        AND type = 'COUNTRY'
        AND parent_id IS NULL
),
geography_resolution AS (
    SELECT
        input.ordinal,
        input.geography,
        input.period_start,
        input.period_end,
        COUNT(geography.id)::integer AS match_count,
        MIN(geography.id) AS id
    FROM input
    CROSS JOIN country_resolution AS country
    LEFT JOIN geographies AS geography
        ON geography.name = input.geography
        AND geography.type = CASE
            WHEN input.geography = 'India' THEN 'COUNTRY'
            ELSE 'STATE_UT'
        END
        AND country.match_count = 1
        AND (
            (input.geography = 'India' AND geography.id = country.id)
            OR (input.geography <> 'India' AND geography.parent_id = country.id)
        )
    GROUP BY input.ordinal, input.geography, input.period_start, input.period_end
),
geography_inspection AS (
    SELECT
        geography_resolution.*,
        CASE
            WHEN metric.match_count = 1
                AND source.match_count = 1
                AND geography_resolution.match_count = 1
            THEN (
                SELECT COUNT(*)
                FROM observations AS existing
                WHERE existing.metric_id = metric.id
                    AND existing.geography_id = geography_resolution.id
                    AND existing.period_start = geography_resolution.period_start
                    AND existing.period_end = geography_resolution.period_end
                    AND existing.source_id = source.id
            )
            ELSE 0
        END AS duplicate_count
    FROM geography_resolution
    CROSS JOIN metric_resolution AS metric
    CROSS JOIN source_resolution AS source
)
SELECT json_build_object(
    'metric', (
        SELECT json_build_object('match_count', match_count, 'id', id)
        FROM metric_resolution
    ),
    'source', (
        SELECT json_build_object('match_count', match_count, 'id', id)
        FROM source_resolution
    ),
    'geographies', COALESCE((
        SELECT json_agg(json_build_object(
            'name', geography,
            'match_count', match_count,
            'id', id,
            'duplicate_count', duplicate_count
        ) ORDER BY ordinal)
        FROM geography_inspection
    ), '[]'::json)
);
"""
        project_root = Path(__file__).resolve().parents[4]
        result = subprocess.run(
            [
                "docker",
                "compose",
                "exec",
                "-T",
                "postgres",
                "psql",
                "--no-psqlrc",
                "--quiet",
                "--tuples-only",
                "--no-align",
                "--set=ON_ERROR_STOP=1",
                "--username=deshlens",
                "--dbname=deshlens",
                f"--command=BEGIN TRANSACTION READ ONLY; {query} ROLLBACK;",
            ],
            cwd=project_root,
            check=True,
            capture_output=True,
            text=True,
        )
        payload = json.loads(result.stdout.strip())
        metric = payload["metric"]
        source = payload["source"]
        geography_rows = payload["geographies"]

        geography_ids: dict[str, int] = {}
        unresolved_geographies: list[str] = []
        duplicate_geographies: list[str] = []
        resolved_count = 0
        for row in geography_rows:
            if row["match_count"] == 1:
                resolved_count += 1
                geography_ids[row["name"]] = row["id"]
            else:
                unresolved_geographies.append(
                    f"{row['name']} (matches: {row['match_count']})"
                )
            if row["duplicate_count"]:
                duplicate_geographies.append(row["name"])

        return DryRunDatabaseResult(
            metric_id=metric["id"],
            metric_match_count=metric["match_count"],
            source_id=source["id"],
            source_match_count=source["match_count"],
            geography_ids=geography_ids,
            resolved_geography_count=resolved_count,
            unresolved_geographies=unresolved_geographies,
            duplicate_count=sum(row["duplicate_count"] for row in geography_rows),
            duplicate_geographies=duplicate_geographies,
        )

    def save_many(
        self,
        observations: list[InternalObservation],
        source: SourceDocument | None = None,
    ) -> list[PersistedObservation]:
        if not observations:
            return []

        metric_names = {
            "Infant Mortality Rate"
            if observation.metric in {"IMR", "infant_mortality_rate"}
            else observation.metric
            for observation in observations
        }
        if len(metric_names) != 1:
            raise ValueError("A save_many batch must contain one metric.")
        metric_name = next(iter(metric_names))

        source_versions = {observation.source for observation in observations}
        if len(source_versions) != 1:
            raise ValueError("A save_many batch must contain one source release.")
        source_release_version = next(iter(source_versions))

        if self.db_session is not None:
            with self.db_session.transaction():
                return self._insert_many(
                    self.db_session,
                    observations,
                    metric_name,
                    source_release_version,
                    source,
                )

        database_url = self.database_url or os.environ.get("DATABASE_URL")
        if not database_url:
            raise RuntimeError(
                "DATABASE_URL must be set to persist SRS observations."
            )
        with psycopg.connect(database_url) as connection:
            return self._insert_many(
                connection,
                observations,
                metric_name,
                source_release_version,
                source,
            )

    @staticmethod
    def _insert_many(
        connection: psycopg.Connection,
        observations: list[InternalObservation],
        metric_name: str,
        source_release_version: str,
        source: SourceDocument | None,
    ) -> list[PersistedObservation]:
        geography_names = {observation.geography for observation in observations}
        state_ut_names = sorted(geography_names - {"India"})

        with connection.cursor() as cursor:
            cursor.execute("SELECT id FROM metrics WHERE name = %s", (metric_name,))
            metric_rows = cursor.fetchall()
            if len(metric_rows) != 1:
                raise LookupError(
                    f"Expected one metric named {metric_name!r}; "
                    f"found {len(metric_rows)}."
                )
            metric_id = metric_rows[0][0]

            cursor.execute(
                "SELECT id FROM sources WHERE release_version = %s",
                (source_release_version,),
            )
            source_rows = cursor.fetchall()
            if len(source_rows) != 1:
                raise LookupError(
                    f"Expected one source for release {source_release_version!r}; "
                    f"found {len(source_rows)}."
                )
            source_id = source_rows[0][0]

            geography_ids: dict[str, int] = {}
            cursor.execute(
                """
                SELECT id
                FROM geographies
                WHERE name = 'India'
                    AND type = 'COUNTRY'
                    AND parent_id IS NULL
                """
            )
            country_rows = cursor.fetchall()
            if len(country_rows) != 1:
                raise LookupError(
                    f"Expected one canonical COUNTRY geography named 'India'; "
                    f"found {len(country_rows)}."
                )
            country_id = country_rows[0][0]
            if "India" in geography_names:
                geography_ids["India"] = country_id

            if state_ut_names:
                cursor.execute(
                    """
                    SELECT geography.name, geography.id
                    FROM geographies AS geography
                    WHERE geography.type = 'STATE_UT'
                        AND geography.parent_id = %s
                        AND geography.name = ANY(%s)
                    """,
                    (country_id, state_ut_names),
                )
                state_rows = cursor.fetchall()
                state_ids: dict[str, list[int]] = {}
                for name, geography_id in state_rows:
                    state_ids.setdefault(name, []).append(geography_id)

                unresolved = [
                    name
                    for name in state_ut_names
                    if len(state_ids.get(name, [])) != 1
                ]
                if unresolved:
                    raise LookupError(
                        "Expected one canonical India child geography for each "
                        f"STATE_UT; unresolved: {', '.join(unresolved)}."
                    )
                geography_ids.update(
                    {name: state_ids[name][0] for name in state_ut_names}
                )

            rows = [
                (
                    metric_id,
                    geography_ids[observation.geography],
                    observation.period_start,
                    observation.period_end,
                    observation.time_granularity,
                    observation.value,
                    source_id,
                    observation.quality_status.value,
                    observation.notes,
                )
                for observation in observations
            ]
            cursor.executemany(
                """
                INSERT INTO observations (
                    metric_id,
                    geography_id,
                    period_start,
                    period_end,
                    time_granularity,
                    value,
                    source_id,
                    quality_status,
                    notes
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                rows,
            )

        return [
            PersistedObservation(observation=observation, source_id=source_id)
            for observation in observations
        ]

    @staticmethod
    def _sql_literal(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"

    def save(self, observation: InternalObservation, source: SourceDocument | None = None) -> PersistedObservation:
        return self.save_many([observation], source=source)[0]


@dataclass(frozen=True, slots=True)
class DryRunDatabaseResult:
    metric_id: int | None
    metric_match_count: int
    source_id: int | None
    source_match_count: int
    geography_ids: dict[str, int]
    resolved_geography_count: int
    unresolved_geographies: list[str]
    duplicate_count: int
    duplicate_geographies: list[str]
