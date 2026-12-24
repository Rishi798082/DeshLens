"""Load India States/UT observations into PostgreSQL.

Two input modes:

1. Standard dataset CSVs produced by ``prepare_sources`` with columns
   ``domain,kpi,state,value,period_start,period_end,granularity,quality,
   notes,publisher,title,url,release`` (one file may mix KPIs/domains;
   rows are grouped by their provenance columns and ingested per group).
2. Generic raw CSVs via ``--csv --state-col --year-col --value-col``
   plus explicit ``--domain/--kpi/--publisher/--title/--url/--release``
   metadata arguments, for future sources (PLFS, UDISE, NCRB, ...).

Dry-run is the default: it resolves metrics/geographies read-only and
reports counts without writing. ``--persist`` writes transactionally
with ``DATABASE_URL`` set. Missing values are skipped, never fabricated.

Examples (repository root):

    python -m pipelines.india_states.ingest \\
        --dataset-csv data/processed/india_states/srs2020_imr.csv
    python -m pipelines.india_states.ingest --persist \\
        --dataset-csv data/processed/india_states/srs2020_imr.csv
"""

from __future__ import annotations

import argparse
import csv
import os
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

import psycopg

# Geography names seeded by sql/005_seed_imr_geographies.sql (+ India).
STATE_UT_NAMES = [
    "Andaman & Nicobar Islands",
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chandigarh",
    "Chhattisgarh",
    "Dadra & Nagar Haveli",
    "Dadra & Nagar Haveli and Daman & Diu",
    "Daman & Diu",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jammu & Kashmir",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Ladakh",
    "Lakshadweep",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "NCT of Delhi",
    "Nagaland",
    "Odisha",
    "Puducherry",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
]

# Catalogue KPI name -> seeded metric name where they differ (sql/003 seed).
KPI_NAME_ALIASES = {
    "Infant Mortality Rate (IMR)": "Infant Mortality Rate",
}

_RAW_ALIASES = {
    "delhi": "NCT of Delhi",
    "orissa": "Odisha",
    "uttaranchal": "Uttarakhand",
    "pondicherry": "Puducherry",
    "andaman and nicobar": "Andaman & Nicobar Islands",
    "andaman & nicobar": "Andaman & Nicobar Islands",
    "jammu and kashmir": "Jammu & Kashmir",
    "dadra and nagar haveli and daman and diu": "Dadra & Nagar Haveli and Daman & Diu",
    "dadra & nagar haveli and daman & diu": "Dadra & Nagar Haveli and Daman & Diu",
    "dadra and nagar haveli": "Dadra & Nagar Haveli",
}


def _norm_key(name: str) -> str:
    key = name.strip().lower().replace("&", " and ")
    return " ".join(key.split())


_CANONICAL_BY_KEY = {_norm_key(name): name for name in STATE_UT_NAMES}
_CANONICAL_BY_KEY.update(_RAW_ALIASES)
_CANONICAL_BY_KEY[_norm_key("India")] = "India"


def normalize_geography_name(raw: str) -> str | None:
    """Map a source-file geography label to the seeded geography name."""
    if raw is None:
        return None
    return _CANONICAL_BY_KEY.get(_norm_key(str(raw)))


def period_for(
    period_type: str,
    *,
    year: int | None,
    start_year: int | None = None,
    end_year: int | None = None,
) -> tuple[date, date, str]:
    """Annual period conventions: calendar YEAR, Indian FISCAL_YEAR (Apr-Mar),
    or a multi-year survey span (MULTI_YEAR)."""
    if period_type == "calendar":
        if year is None:
            raise ValueError("calendar period requires a year")
        return date(year, 1, 1), date(year, 12, 31), "YEAR"
    if period_type == "fiscal":
        if year is None:
            raise ValueError("fiscal period requires a starting year")
        return date(year, 4, 1), date(year + 1, 3, 31), "FISCAL_YEAR"
    if period_type == "survey":
        if start_year is None or end_year is None:
            raise ValueError("survey period requires start and end years")
        return date(start_year, 1, 1), date(end_year, 12, 31), "MULTI_YEAR"
    raise ValueError(f"unknown period_type {period_type!r}")


@dataclass(frozen=True, slots=True)
class ObsInput:
    geography_name: str
    value: Decimal
    period_start: date
    period_end: date
    granularity: str
    notes: str = ""


@dataclass(frozen=True, slots=True)
class DatasetSpec:
    domain: str
    kpi: str
    publisher: str
    title: str
    url: str
    release: str
    quality: str = "VALIDATED"


class IndiaStatesIngester:
    def __init__(self, database_url: str) -> None:
        if not database_url:
            raise ValueError("DATABASE_URL must be set for India States ingestion.")
        self.database_url = database_url

    # -- resolution helpers (cursor-based, caller owns the transaction) --
    @staticmethod
    def _resolve_source(cursor, spec: DatasetSpec, *, dry_run: bool) -> int:
        cursor.execute(
            "SELECT id FROM sources WHERE release_version = %s AND source_url = %s",
            (spec.release, spec.url),
        )
        found = cursor.fetchone()
        if found:
            return int(found[0])
        if dry_run:
            return -1
        cursor.execute(
            """
            INSERT INTO sources
                (publisher, title, source_url, release_version, coverage, methodology)
            VALUES (%s, %s, %s, %s, %s, %s) RETURNING id
            """,
            (
                spec.publisher,
                spec.title,
                spec.url,
                spec.release,
                "Indian States/UTs (and India where published), as ingested by pipelines/india_states.",
                "Values stored exactly as published unless notes state a derivation; missing values are skipped, never interpolated.",
            ),
        )
        return int(cursor.fetchone()[0])

    @staticmethod
    def _resolve_metric(cursor, spec: DatasetSpec) -> int:
        metric_name = KPI_NAME_ALIASES.get(spec.kpi, spec.kpi)
        cursor.execute(
            """
            SELECT m.id FROM metrics AS m JOIN domains AS d ON d.id = m.domain_id
            WHERE d.name = %s AND m.name = %s
            """,
            (spec.domain, metric_name),
        )
        found = cursor.fetchone()
        if not found:
            raise LookupError(
                f"No seeded metric for domain={spec.domain!r} kpi={spec.kpi!r}; "
                "apply sql/001-007 first."
            )
        return int(found[0])

    @staticmethod
    def _resolve_geography(cursor, canonical_name: str) -> int:
        if canonical_name == "India":
            cursor.execute("SELECT id FROM geographies WHERE code = 'IND'")
        else:
            cursor.execute(
                "SELECT id FROM geographies WHERE type = 'STATE_UT' AND name = %s",
                (canonical_name,),
            )
        found = cursor.fetchone()
        if not found:
            raise LookupError(f"Geography not seeded: {canonical_name!r}")
        return int(found[0])

    def ingest(
        self,
        spec: DatasetSpec,
        rows: list[ObsInput],
        *,
        dry_run: bool = True,
    ) -> dict[str, int]:
        """Resolve and optionally persist one KPI dataset. Transactional."""
        inserted = 0
        with psycopg.connect(self.database_url) as connection:
            with connection.cursor() as cursor:
                source_id = self._resolve_source(cursor, spec, dry_run=dry_run)
                metric_id = self._resolve_metric(cursor, spec)
                geography_cache: dict[str, int] = {}
                db_rows = []
                for row in rows:
                    if row.geography_name not in geography_cache:
                        geography_cache[row.geography_name] = self._resolve_geography(
                            cursor, row.geography_name
                        )
                    db_rows.append(
                        (
                            metric_id,
                            geography_cache[row.geography_name],
                            row.period_start,
                            row.period_end,
                            row.granularity,
                            row.value,
                            source_id,
                            spec.quality,
                            row.notes,
                        )
                    )
                if not dry_run and db_rows:
                    cursor.executemany(
                        """
                        INSERT INTO observations
                            (metric_id, geography_id, period_start, period_end,
                             time_granularity, value, source_id, quality_status, notes)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (metric_id, geography_id, period_start, period_end, source_id)
                        DO NOTHING
                        """,
                        db_rows,
                    )
                    inserted = cursor.rowcount or 0
            if not dry_run:
                connection.commit()
        return {
            "rows": len(rows),
            "inserted": inserted if not dry_run else 0,
            "dry_run_rows": len(db_rows) if dry_run else 0,
        }


def _parse_decimal(raw: str) -> Decimal | None:
    text = (raw or "").strip().replace(",", "")
    if text in ("", "-", "NA", "N.A.", "n.a.", ".."):
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def load_standard_dataset_csv(path: str | Path):
    """Yield (DatasetSpec, list[ObsInput], skipped) groups from a prepared CSV."""
    groups: dict[tuple, list[ObsInput]] = defaultdict(list)
    skipped = 0
    with open(path, newline="", encoding="utf-8") as handle:
        for raw in csv.DictReader(handle):
            value = _parse_decimal(raw.get("value", ""))
            geography = normalize_geography_name(raw.get("state", ""))
            if value is None or geography is None:
                skipped += 1
                continue
            key = (
                raw["domain"], raw["kpi"], raw["publisher"], raw["title"],
                raw["url"], raw["release"], raw.get("quality") or "VALIDATED",
            )
            groups[key].append(
                ObsInput(
                    geography_name=geography,
                    value=value,
                    period_start=date.fromisoformat(raw["period_start"]),
                    period_end=date.fromisoformat(raw["period_end"]),
                    granularity=raw["granularity"],
                    notes=raw.get("notes", ""),
                )
            )
    for key, rows in groups.items():
        spec = DatasetSpec(
            domain=key[0], kpi=key[1], publisher=key[2], title=key[3],
            url=key[4], release=key[5], quality=key[6],
        )
        yield spec, rows, skipped


def load_raw_csv(
    path: str | Path,
    *,
    spec: DatasetSpec,
    state_col: str,
    year_col: str | None,
    value_col: str,
    period_type: str,
    start_year: int | None = None,
    end_year: int | None = None,
    notes: str = "",
) -> tuple[list[ObsInput], int]:
    rows: list[ObsInput] = []
    skipped = 0
    with open(path, newline="", encoding="utf-8") as handle:
        for raw in csv.DictReader(handle):
            geography = normalize_geography_name(raw.get(state_col, ""))
            value = _parse_decimal(raw.get(value_col, ""))
            if geography is None or value is None:
                skipped += 1
                continue
            year = int(raw[year_col]) if year_col and raw.get(year_col) else None
            start, end, granularity = period_for(
                period_type, year=year, start_year=start_year, end_year=end_year
            )
            rows.append(ObsInput(geography, value, start, end, granularity, notes))
    return rows, skipped


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-csv", default="", help="Prepared standard CSV (see prepare_sources).")
    parser.add_argument("--csv", default="", help="Raw CSV for generic ingestion.")
    parser.add_argument("--state-col", default="state")
    parser.add_argument("--year-col", default="year")
    parser.add_argument("--value-col", default="value")
    parser.add_argument("--domain", default="")
    parser.add_argument("--kpi", default="")
    parser.add_argument("--publisher", default="")
    parser.add_argument("--title", default="")
    parser.add_argument("--url", default="")
    parser.add_argument("--release", default="")
    parser.add_argument("--quality", default="VALIDATED")
    parser.add_argument("--period-type", choices=["calendar", "fiscal", "survey"], default="calendar")
    parser.add_argument("--period-start-year", type=int)
    parser.add_argument("--period-end-year", type=int)
    parser.add_argument("--notes", default="")
    parser.add_argument("--persist", action="store_true")
    args = parser.parse_args(argv)

    database_url = os.environ.get("DATABASE_URL", "")
    if not database_url:
        parser.error("DATABASE_URL must be set.")
    ingester = IndiaStatesIngester(database_url)
    dry_run = not args.persist

    datasets = []
    if args.dataset_csv:
        datasets = list(load_standard_dataset_csv(args.dataset_csv))
    elif args.csv:
        spec = DatasetSpec(
            domain=args.domain, kpi=args.kpi, publisher=args.publisher,
            title=args.title, url=args.url, release=args.release,
            quality=args.quality,
        )
        rows, skipped = load_raw_csv(
            args.csv, spec=spec, state_col=args.state_col,
            year_col=args.year_col or None, value_col=args.value_col,
            period_type=args.period_type, start_year=args.period_start_year,
            end_year=args.period_end_year, notes=args.notes,
        )
        datasets = [(spec, rows, skipped)]
    else:
        parser.error("Provide --dataset-csv or --csv with KPI metadata.")

    total_inserted = 0
    for spec, rows, skipped in datasets:
        result = ingester.ingest(spec, rows, dry_run=dry_run)
        total_inserted += result["inserted"] or result["dry_run_rows"]
        print(
            f"[{spec.domain}] {spec.kpi}: {result['rows']} rows "
            f"({'dry-run would insert' if dry_run else 'inserted'} "
            f"{result['inserted'] or result['dry_run_rows']}), skipped missing/unmatched: {skipped}"
        )
    print(f"done ({'dry run' if dry_run else 'persisted'}): {total_inserted} observations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
