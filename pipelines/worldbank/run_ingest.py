"""Ingest catalogue-mapped World Bank indicators for all countries, 2005-2024.

Examples (from the repository root, with DATABASE_URL set):

    python -m pipelines.worldbank.run_ingest                      # dry run
    python -m pipelines.worldbank.run_ingest --persist            # write to DB
    python -m pipelines.worldbank.run_ingest --persist \
        --countries IND,CHN,USA --from-year 2005 --to-year 2024
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from .catalogue import load_catalogue
from .client import WorldBankClient
from .repository import WorldBankRepository


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    root = Path(__file__).resolve().parents[2]
    parser.add_argument(
        "--catalogue",
        default=str(root / "data" / "catalogue" / "global_kpi_catalogue.csv"),
    )
    parser.add_argument("--from-year", type=int, default=2005)
    parser.add_argument("--to-year", type=int, default=2024)
    parser.add_argument(
        "--countries",
        default="ALL",
        help="Comma-separated ISO3 codes, or ALL real economies (default).",
    )
    parser.add_argument(
        "--indicators",
        default="",
        help="Optional comma-separated World Bank codes to limit the run to.",
    )
    parser.add_argument(
        "--persist",
        action="store_true",
        help="Persist observations (default is a dry run that only reports counts).",
    )
    args = parser.parse_args(argv)
    if args.from_year > args.to_year:
        parser.error("--from-year must be on or before --to-year")

    client = WorldBankClient()
    if args.countries.strip().upper() == "ALL":
        country_codes = [code for code, _ in client.fetch_countries()]
        print(f"economies: {len(country_codes)} (World Bank country list)")
    else:
        country_codes = [c.strip() for c in args.countries.split(",") if c.strip()]

    only = {c.strip() for c in args.indicators.split(",") if c.strip()}
    catalogue = [
        row
        for row in load_catalogue(args.catalogue)
        if row.wb_code and (not only or row.wb_code in only)
    ]

    repository = None
    if args.persist:
        database_url = os.environ.get("DATABASE_URL", "")
        if not database_url:
            parser.error("DATABASE_URL must be set to persist observations.")
        repository = WorldBankRepository(database_url)

    total = 0
    # Fetch each distinct (code, source) once, then map onto every catalogue
    # row (domain) that references it - the same series can legitimately feed
    # more than one domain metric (e.g. Life Expectancy).
    series_cache: dict[tuple[str, str], list] = {}
    for row in catalogue:
        key = (row.wb_code, row.wb_source)
        if key not in series_cache:
            series_cache[key] = client.fetch_indicator(
                row.wb_code,
                source=row.wb_source,
                countries=country_codes,
                from_year=args.from_year,
                to_year=args.to_year,
            )
        observations = series_cache[key]
        written = 0
        if repository is not None:
            written = repository.save_observations(
                observations,
                domain=row.domain,
                wb_code=row.wb_code,
                wb_source=row.wb_source,
            )
        total += len(observations)
        mode = f"persisted {written}" if repository is not None else "dry-run"
        print(
            f"[{row.domain}] {row.kpi} ({row.wb_code}): "
            f"{len(observations)} observations {mode}"
        )
    print(f"done: {total} catalogue-observations across {len(catalogue)} KPI rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
