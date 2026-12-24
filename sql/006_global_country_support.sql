-- DeshLens Phase 1 (global): allow many countries and catalogue external indicator codes.
-- The V0.1 schema allowed only a single COUNTRY geography (India). Global country
-- comparison requires many COUNTRY roots, each optionally identified by an ISO3 code
-- in the new `code` column (NULL for Indian states/UTs seeded earlier).

DROP INDEX IF EXISTS uq_geographies_single_country;

ALTER TABLE geographies
    ADD COLUMN IF NOT EXISTS code text;

CREATE UNIQUE INDEX IF NOT EXISTS uq_geographies_code
    ON geographies (code)
    WHERE code IS NOT NULL;

-- External catalogue codes (e.g. World Bank indicator codes such as
-- 'NY.GDP.PCAP.CD', or Worldwide Governance Indicators 'GE.EST') let pipelines
-- resolve catalogue rows to metrics without matching on display names.
-- `external_source` records the source system id (World Bank API source: 2 = WDI,
-- 57 = Worldwide Governance Indicators). The same external code may legitimately
-- appear under several domains (e.g. Life Expectancy in Healthcare and Quality
-- of Life), so uniqueness is per domain.
ALTER TABLE metrics
    ADD COLUMN IF NOT EXISTS external_code text;

ALTER TABLE metrics
    ADD COLUMN IF NOT EXISTS external_source text;

CREATE UNIQUE INDEX IF NOT EXISTS uq_metrics_domain_external_code
    ON metrics (domain_id, external_code)
    WHERE external_code IS NOT NULL;
