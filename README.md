# DeshLens

DeshLens is a Governance Intelligence / Decision Intelligence platform for India. It is being designed to help users understand and act on reliable, traceable evidence about Indian states, districts, and cities.

## Goals

- Turn public governance data into transparent, decision-ready analysis.
- Preserve the distinction between source facts, deterministic analysis, model output, and AI interpretation.
- Maintain provenance for every metric: definition, unit, geography, period, source, and methodology.
- Use AI to orchestrate approved tools and explain results, while keeping calculations deterministic and auditable.

## Frozen technology stack

- Frontend: Next.js, React, TypeScript, Tailwind CSS, Apache ECharts, Leaflet
- Backend: Python 3.14, FastAPI, PydanticAI
- Data: PostgreSQL, pgvector, Pandas, Polars, DuckDB
- AI: PydanticAI, Ollama, Qwen3 4B, EmbeddingGemma
- Infrastructure: Docker / Docker Compose, Git / GitHub

## High-level architecture

The Next.js frontend communicates with a FastAPI modular-monolith backend. Backend application services use PostgreSQL / pgvector and receive curated inputs from data pipelines and analytics. PydanticAI and Ollama reside in the application/AI layer, where they use deterministic application tools to retrieve and explain evidence.

See [architecture documentation](docs/architecture.md) and the [development guide](docs/development-guide.md).

## V0.1: healthcare vertical slice

The first product slice will focus on healthcare intelligence. It will establish the project’s patterns for provenance, deterministic metrics and analysis, transparent AI explanations, and geographic comparisons before expanding to other governance domains.

## PostgreSQL persistence

The SRS IMR ingestion service requires `DATABASE_URL` to persist observations. Set it to a PostgreSQL connection URL before calling the service. Observation batches are committed transactionally; a database error or existing unique-key conflict rolls back the entire batch.

## Phase 1: global country intelligence

Phase 1 adds comparative country analytics across the 14 catalogue domains
(Economy through Demographics) for the last 20 years (2005-2024).

- **Catalogue:** `data/catalogue/global_kpi_catalogue.csv` transcribes the
  project spreadsheet (139 KPIs with India source, global source, unit, and
  direction) and maps 90 KPIs to World Bank indicator codes (WDI source 2;
  Worldwide Governance Indicators source 57). Regenerate the SQL seed with
  `python -m pipelines.worldbank.generate_seed` after editing the catalogue.
- **Database:** apply `sql/006_global_country_support.sql` (multiple countries,
  ISO3 `geographies.code`, `metrics.external_code`) and
  `sql/007_seed_global_domains.sql` after the V0.1 seeds.
- **Ingestion:** `python -m pipelines.worldbank.run_ingest` (dry run) or
  `--persist` with `DATABASE_URL` set; `--countries IND,CHN,USA`,
  `--from-year/--to-year`, and `--indicators` limit the run. Values are stored
  exactly as published, with the World Bank source recorded per observation.
- **API:** `GET /api/v1/global/domains`, `/indicators`, `/countries`,
  `/series?code=...&from_year=2005&to_year=2024`, and
  `/scores?year=2024`. Domain/overall scores (0-10) min-max normalise each
  directional indicator across countries within the selected year and combine
  domains with the weights returned in the response; `weighted_coverage`
  reports how much of the total weight could actually be scored. NEUTRAL
  indicators never contribute, and missing survey-year data is shown as
  missing rather than filled.
- **Dashboard:** `/global` (tabs: Global / Domain / Sub-National) shows a
  world choropleth, focus-country domain scores, an overall-score chart, an
  indicator trend vs the median country, and the full weighted score table.
  Clicking a country focuses it (Shift+click compares), and trend cards can
  toggle between actual values and performance scores over a maximum
  20-year annual range. The Indian view at `/` is restricted to States/UTs
  only, annual (YEAR) data only, with an interactive India map, State/UT
  rankings by actual IMR, and annual trends (`GET /api/v1/analytics/imr/years`
  and `/imr/trend`).
