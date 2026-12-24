"""Prepare credible India States/UT sources into standard long-form CSVs.

Sources harvested here (see docs/india-states-data.md for status):

1. SRS Statistical Report 2020 — IMR by State/UT (annual, calendar 2020).
   Transcription mirror: github.com/Suhani-Gupta-27/india-health-analysis
   (``data/raw/Sample reg 2020.csv``). The canonical ingestion path remains
   the SRS PDF parser in ``pipelines/srs_imr``; this mirror is used only
   because the 2020 PDF is not present in this environment.
2. NFHS-5 (2019-21) State/UT Factsheets — Total (urban+rural) values for
   IMR, under-5 mortality, institutional births, full immunisation, TFR.
   Transcription mirror: same repository (``NFHS_5_cleaned.csv``).
3. ITIHAS Indian State GDP database (CC-BY-4.0,
   github.com/itihas-data/itihas) — latest-vintage base-2011-12 series.
   Derived Economy indicators (labelled as such in every row):
   real GSDP growth (YoY from constant-price GSDP) and agriculture /
   industry / services shares of GVA (sector ÷ total GSVA, constant prices).

Outputs are the standard dataset CSV consumed by
``python -m pipelines.india_states.ingest --dataset-csv ...``.
Missing values are omitted, never fabricated.
"""

from __future__ import annotations

import argparse
import csv
import io
from decimal import Decimal
from pathlib import Path

from .ingest import normalize_geography_name, period_for

STANDARD_FIELDS = [
    "domain", "kpi", "state", "value", "period_start", "period_end",
    "granularity", "quality", "notes", "publisher", "title", "url", "release",
]

SRS2020_SOURCE = {
    "publisher": "Office of the Registrar General & Census Commissioner, India (ORGI)",
    "title": "Sample Registration System (SRS) Statistical Report 2020 — IMR by State/UT",
    "url": "https://github.com/Suhani-Gupta-27/india-health-analysis/blob/master/data/raw/Sample%20reg%202020.csv",
    "release": "SRS_STAT_2020_MIRROR",
}

NFHS5_SOURCE = {
    "publisher": "International Institute for Population Sciences (IIPS), Mumbai — NFHS-5",
    "title": "National Family Health Survey (NFHS-5) 2019-21 — State/UT Factsheets",
    "url": "https://github.com/Suhani-Gupta-27/india-health-analysis/blob/master/data/cleaned/NFHS_5_cleaned.csv",
    "release": "NFHS5_2019_21_MIRROR",
}

ITIHAS_SOURCE = {
    "publisher": "State Directorates of Economics and Statistics / MoSPI, via ITIHAS",
    "title": "ITIHAS Indian State GDP database — latest vintage per fiscal year (base 2011-12)",
    "url": "https://github.com/itihas-data/itihas",
    "release": "ITIHAS_LATEST_BASE2011-12",
}

NFHS5_MAPPING = {
    "IMR": ("Healthcare", "Infant Mortality Rate (IMR)"),
    "u5_mortality": ("Healthcare", "Under-5 Mortality Rate"),
    "Institutional_births_pct": ("Healthcare", "Institutional Births"),
    "full_vaccination_pct": ("Healthcare", "Full Immunization Coverage"),
    "TFR": ("Demographics", "Total Fertility Rate"),
}


def _row(domain, kpi, state, value, start, end, granularity, quality, notes, source):
    return {
        "domain": domain,
        "kpi": kpi,
        "state": state,
        "value": str(value),
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "granularity": granularity,
        "quality": quality,
        "notes": notes,
        **source,
    }


def parse_srs2020_csv(text: str) -> list[dict]:
    """SRS 2020 two-column transcription (State/UT, IMR) -> standard rows."""
    rows: list[dict] = []
    start, end, granularity = period_for("calendar", year=2020)
    for raw in csv.DictReader(io.StringIO(text)):
        values = [v for v in raw.values() if v is not None]
        if len(values) < 2:
            continue
        state = normalize_geography_name(values[0])
        value = values[1].strip().replace(",", "")
        if state is None or not value:
            continue
        rows.append(
            _row(
                "Healthcare", "Infant Mortality Rate (IMR)", state, value,
                start, end, granularity, "VALIDATED",
                "SRS 2020 annual IMR as published (mirror transcription).",
                SRS2020_SOURCE,
            )
        )
    return rows


def parse_nfhs5_csv(text: str) -> list[dict]:
    """NFHS-5 cleaned factsheets CSV -> mapped KPI rows (Total area only)."""
    rows: list[dict] = []
    start, end, granularity = period_for("survey", year=None, start_year=2019, end_year=2021)
    for raw in csv.DictReader(io.StringIO(text)):
        if (raw.get("area") or "").strip().lower() != "total":
            continue
        state = normalize_geography_name(raw.get("state", ""))
        if state is None:
            continue
        for column, (domain, kpi) in NFHS5_MAPPING.items():
            value = (raw.get(column) or "").strip().replace(",", "")
            if not value:
                continue
            rows.append(
                _row(
                    domain, kpi, state, value, start, end, granularity,
                    "VALIDATED",
                    "NFHS-5 2019-21 survey estimate (Total), State/UT factsheet value.",
                    NFHS5_SOURCE,
                )
            )
    return rows


def parse_itihas_states(text: str) -> dict[str, str]:
    return {
        row["state_code"].strip(): row["state_name"].strip()
        for row in csv.DictReader(io.StringIO(text))
        if row.get("state_code") and row.get("state_name")
    }


def latest_vintage_series(text: str) -> dict[tuple[str, int], Decimal]:
    """Wide vintage matrix -> {(state_code, fiscal_start_year): latest value}."""
    reader = csv.DictReader(io.StringIO(text))
    date_columns = [c for c in (reader.fieldnames or [])][2:]
    series: dict[tuple[str, int], Decimal] = {}
    for raw in reader:
        code = (raw.get("state_code") or "").strip()
        fiscal = (raw.get("fiscal_year") or "").strip()
        if not code or not fiscal:
            continue
        start_year = int(fiscal.split("-")[0])
        for column in reversed(date_columns):
            value = (raw.get(column) or "").strip().replace(",", "")
            if value:
                series[(code, start_year)] = Decimal(value)
                break
    return series


def _quantized(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.0001")))


def itihas_economy_rows(
    *,
    gsdp_constant: dict[tuple[str, int], Decimal],
    gsva_total: dict[tuple[str, int], Decimal],
    gsva_sectors: dict[str, dict[tuple[str, int], Decimal]],
    code_to_name: dict[str, str],
) -> list[dict]:
    """Derived Economy indicators from ITIHAS constant-price series."""
    rows: list[dict] = []

    def state_name(code: str) -> str | None:
        name = code_to_name.get(code)
        return normalize_geography_name(name) if name else None

    # Real GSDP growth: YoY from constant-price GSDP (latest vintage).
    by_code: dict[str, list[tuple[int, Decimal]]] = {}
    for (code, year), value in gsdp_constant.items():
        by_code.setdefault(code, []).append((year, value))
    for code, points in by_code.items():
        state = state_name(code)
        if state is None:
            continue
        points.sort()
        for (prev_year, prev_value), (year, value) in zip(points, points[1:]):
            if year != prev_year + 1 or prev_value == 0:
                continue
            growth = (value / prev_value - Decimal(1)) * Decimal(100)
            start, end, granularity = period_for("fiscal", year=year)
            rows.append(
                _row(
                    "Economy", "Real GSDP / GDP Growth", state,
                    _quantized(growth), start, end, granularity, "PROVISIONAL",
                    "Derived: YoY growth of constant-price (2011-12) GSDP, latest ITIHAS vintage.",
                    ITIHAS_SOURCE,
                )
            )

    # Sector shares of GVA: sector GSVA / total GSVA at constant prices.
    share_kpis = {
        "agri": "Agriculture Share of GVA",
        "industry": "Industry Share of GVA",
        "services": "Services Share of GVA",
    }
    for sector_key, kpi in share_kpis.items():
        sector_series = gsva_sectors.get(sector_key, {})
        for (code, year), sector_value in sorted(sector_series.items()):
            total = gsva_total.get((code, year))
            state = state_name(code)
            if state is None or not total:
                continue
            share = sector_value / total * Decimal(100)
            start, end, granularity = period_for("fiscal", year=year)
            rows.append(
                _row(
                    "Economy", kpi, state, _quantized(share),
                    start, end, granularity, "PROVISIONAL",
                    "Derived: sector GSVA share of total GSVA at constant (2011-12) prices, latest ITIHAS vintage.",
                    ITIHAS_SOURCE,
                )
            )
    rows.sort(key=lambda r: (r["kpi"], r["state"], r["period_start"]))
    return rows


def _write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=STANDARD_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {path}: {len(rows)} rows")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    root = Path(__file__).resolve().parents[2]
    parser.add_argument("--srs-csv", help="Path to the SRS 2020 transcription CSV.")
    parser.add_argument("--nfhs-csv", help="Path to the NFHS-5 cleaned CSV.")
    parser.add_argument(
        "--itihas-data-dir",
        help="Directory containing ITIHAS base-2011-12 CSVs and states.csv.",
    )
    parser.add_argument(
        "--out-dir",
        default=str(root / "data" / "processed" / "india_states"),
    )
    args = parser.parse_args(argv)
    out_dir = Path(args.out_dir)

    if args.srs_csv:
        rows = parse_srs2020_csv(Path(args.srs_csv).read_text(encoding="utf-8"))
        _write_csv(out_dir / "srs2020_imr.csv", rows)
    if args.nfhs_csv:
        rows = parse_nfhs5_csv(Path(args.nfhs_csv).read_text(encoding="utf-8"))
        _write_csv(out_dir / "nfhs5_indicators.csv", rows)
    if args.itihas_data_dir:
        data_dir = Path(args.itihas_data_dir)
        code_to_name = parse_itihas_states(
            (data_dir / "states.csv").read_text(encoding="utf-8")
        )

        def load_series(filename: str):
            for candidate in (
                data_dir / filename,
                data_dir / "triangles" / filename,
                data_dir.parent / "rbi_handbook" / "triangles" / filename,
            ):
                if candidate.exists():
                    return latest_vintage_series(candidate.read_text(encoding="utf-8"))
            raise FileNotFoundError(f"ITIHAS file not found: {filename} under {data_dir}")

        rows = itihas_economy_rows(
            gsdp_constant=load_series("gsdp_constant_base2011-12.csv"),
            gsva_total=load_series("gsva_total_constant_base2011-12.csv"),
            gsva_sectors={
                "agri": load_series("gsva_agri_constant_base2011-12.csv"),
                "industry": load_series("gsva_industry_constant_base2011-12.csv"),
                "services": load_series("gsva_services_constant_base2011-12.csv"),
            },
            code_to_name=code_to_name,
        )
        _write_csv(out_dir / "itihas_economy.csv", rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
