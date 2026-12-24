# India States/UTs data (Phase 2 harvest)

National comparisons in DeshLens are restricted to **Indian States and
Union Territories only** (plus the all-India aggregate where a source
publishes it), at **annual granularity only**, over a maximum **20-year**
window. Missing years are shown explicitly and are never interpolated or
fabricated. Actual values and derived performance scores are always kept
visually and structurally separate.

This document records which catalogue KPIs currently have real State/UT
data, where they came from, what is still pending, and how to extend the
harvest. The KPI catalogue itself is
`data/catalogue/global_kpi_catalogue.csv` (139 KPIs, 14 domains); the
`india_source` column names the intended Indian publisher per KPI.

## What is loaded today

| Domain | KPI | Source | Period / granularity | Notes |
|---|---|---|---|---|
| Healthcare | Infant Mortality Rate | SRS Statistical Report 2020 (ORGI) | 2020, calendar YEAR | 36 States/UTs + India |
| Healthcare | Infant Mortality Rate | NFHS-5 2019–21 (IIPS) | 2019–21, MULTI_YEAR survey span | 32 States/UTs + India; keyed by 2019 |
| Healthcare | Under-5 Mortality Rate | NFHS-5 2019–21 | MULTI_YEAR | 32 States/UTs |
| Healthcare | Institutional Births | NFHS-5 2019–21 | MULTI_YEAR | 36 States/UTs |
| Healthcare | Full Immunization Coverage | NFHS-5 2019–21 | MULTI_YEAR | 34 States/UTs |
| Demographics | Total Fertility Rate | NFHS-5 2019–21 | MULTI_YEAR | 36 States/UTs; NEUTRAL direction |
| Economy | Real GSDP / GDP Growth | ITIHAS (state DES / MoSPI releases) | FY2012–13 … FY2024–25, FISCAL_YEAR | **Derived**: YoY growth of constant-price (2011–12) GSDP, latest vintage |
| Economy | Agriculture / Industry / Services Share of GVA | ITIHAS | FY2011–12 … FY2024–25, FISCAL_YEAR | **Derived**: sector GSVA ÷ total GSVA at constant (2011–12) prices; NEUTRAL direction |

Total loaded in the reference preview database: **1,977 State/UT
observations** across 9 KPIs and 33–36 geographies, plus India rows from
the same sources. The prepared long-form CSVs live in
`data/processed/india_states/` (`srs2020_imr.csv`,
`nfhs5_indicators.csv`, `itihas_economy.csv`).

### Provenance and licensing — read before redistributing

- **ITIHAS** (`github.com/itihas-data/itihas`, MIT code, **CC BY 4.0**
  data): every published State GSDP/GSVA estimate with its release date.
  The harvest uses the latest vintage per fiscal year from the
  base-2011–12 wide files. Derivation formulas are recorded in each
  observation's `notes` and in `pipelines/india_states/prepare_sources.py`.
- **SRS 2020 / NFHS-5**: values were transcribed from a public mirror
  repository (`Suhani-Gupta-27/india-health-analysis`) that carries **no
  licence**. Values were cross-checked for internal consistency (raw vs
  cleaned files agree) but this mirror is a discovery aid, not a canonical
  redistribution source. Before any public release of these datasets,
  re-harvest from the official publications — SRS Statistical Reports
  (ORGI/Census) and NFHS-5 State/UT Factsheets (IIPS/MoHFW) — using the
  same preparers; only the input CSV changes. The canonical annual IMR
  path remains `pipelines/srs_imr/` (official PDF parser, run locally).

## Scores caveat (important)

National performance scores use the same transparent 0–10 min–max method
and domain weights as the global view, normalised **across States/UTs**
using each State/UT's latest published value not after the selected year.
Only Economy (real GSDP growth) and Healthcare (IMR, U5MR, institutional
births, full immunisation) currently have directional State/UT data, so
weighted coverage tops out at **20%** (Economy 8 + Healthcare 12).
Demographics TFR and the GVA sector shares are NEUTRAL and never scored.
Treat low-coverage scores as thin evidence, exactly as the API's
`weighted_coverage` and per-domain `latest_year` fields report.

## Pipeline

```bash
# 1. Prepare standard long-form CSVs from source files
python -m pipelines.india_states.prepare_sources \
  --srs-csv <srs2020.csv> \
  --nfhs-csv <nfhs5_cleaned.csv> \
  --itihas-data-dir <itihas/database/data>

# 2. Ingest (dry-run by default; --persist writes transactionally)
DATABASE_URL=... python -m pipelines.india_states.ingest \
  --dataset-csv data/processed/india_states/itihas_economy.csv --persist

# Generic raw CSV support (future sources: PLFS, UDISE, NCRB, ...):
DATABASE_URL=... python -m pipelines.india_states.ingest --persist \
  --csv plfs_state.csv --state-col state --year-col year --value-col value \
  --domain "Employment & Income" --kpi "Unemployment Rate" \
  --publisher "MoSPI (PLFS)" --title "PLFS annual report" \
  --url https://... --release PLFS_2023_24 --period-type fiscal
```

Period conventions: calendar `YEAR` (Jan–Dec), Indian `FISCAL_YEAR`
(Apr–Mar, keyed by starting year), and labelled `MULTI_YEAR` survey spans
(e.g. NFHS-5 2019–21 keyed by 2019 with its true end year retained).

## API (`/api/v1/national`)

- `GET /domains` — catalogue domains with available-indicator counts.
- `GET /indicators?domain_name=` — KPIs with `has_data` flags (State/UT
  observations only; World Bank India rows do not count).
- `GET /states` — seeded States/UTs.
- `GET /series?domain=&metric=&states=&from_year=&to_year=` — annual
  actual values with granularity, quality, and source provenance.
- `GET /scores?year=&states=` — per-State/UT domain + overall scores,
  coverage, and latest reporting years.
- `GET /scores/history?domain=&states=&from_year=&to_year=` — ≤20-year
  score series with explicit null years.

The dashboard's KPI explorer on `/` consumes these endpoints; the India
map tooltip shows overall score, scored domain scores, rank among
States/UTs, and latest reporting year.

## Pending domains (next harvests, in catalogue order)

| Domain | Intended source (`india_source`) | Status |
|---|---|---|
| Employment & Income | MoSPI PLFS | Pending — annual state tables |
| Education | UDISE / Ministry of Education | Pending |
| Safety & Justice | NCRB Crime in India | Pending |
| Poverty & Inclusion | MoSPI HCES | Pending — HCES 2022–23 state tables |
| Governance & Public Finance | CAG / RBI State Finances | Pending — RBI Handbook of Statistics on Indian States is a strong candidate |
| Environment | CPCB; Forest Survey of India | Pending |
| Urban Development | MoHUA | Pending |
| Agriculture | Ministry of Agriculture / DES | Pending — crop yield/production district→state aggregation needed |
| Infrastructure | CEA / DoT / MOSPI | Pending |
| Business & Investment | DPIIT / RBI | Pending |
| Quality of Life | Composite (NFHS, SRS, ISFR) | Pending — parts already loaded via Healthcare |

Each new source follows the same pattern: add a preparer (or use the
generic CSV mode), keep source-definition differences intact, label
derived values in `notes`, and prefer official publications over mirrors.
