import Link from "next/link";

import SiteHeader from "@/components/layout/SiteHeader";
import WorldMapLazy from "@/components/global/WorldMapLazy";
import ScoreChart from "@/components/global/ScoreChart";
import type { ScoreChartEntry } from "@/components/global/ScoreChart";
import SeriesChart from "@/components/global/SeriesChart";
import {
  GlobalApiError,
  getGlobalScores,
  getIndicatorSeries,
  listGlobalCountries,
  listGlobalDomains,
  listGlobalIndicators,
} from "@/lib/api/global";
import type { CountryInfo, CountryScores } from "@/lib/api/global";

type PageSearchParams = Promise<{
  [key: string]: string | string[] | undefined;
}>;

type PageProps = {
  searchParams: PageSearchParams;
};

const YEARS = Array.from({ length: 20 }, (_, index) => 2024 - index);
const DEFAULT_YEAR = 2024;
const DEFAULT_COUNTRY = "IND";

function firstValue(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

function readYear(value: string | undefined): number {
  const parsed = value ? Number(value) : NaN;
  return YEARS.includes(parsed) ? parsed : DEFAULT_YEAR;
}

function formatScore(value: string | null | undefined): string {
  if (value === null || value === undefined) return "—";
  const number = Number(value);
  return Number.isFinite(number) ? number.toFixed(1) : "—";
}

function errorMessage(error: unknown): string {
  if (error instanceof GlobalApiError) return error.message;
  return "The global request could not be completed. Please try again.";
}

function domainScore(country: CountryScores, domain: string): string | null {
  return (
    country.domain_scores.find((entry) => entry.domain_name === domain)
      ?.score ?? null
  );
}

export default async function GlobalPage({ searchParams }: PageProps) {
  const params = await searchParams;
  const year = readYear(firstValue(params.year));
  const requestedCountry = (firstValue(params.country) ?? DEFAULT_COUNTRY).toUpperCase();
  const requestedIndicator = firstValue(params.indicator);
  const requestedDomain = firstValue(params.domain);

  const [domainsResult, countriesResult, indicatorsResult, scoresResult] =
    await Promise.allSettled([
      listGlobalDomains(),
      listGlobalCountries(),
      listGlobalIndicators(),
      getGlobalScores(year),
    ]);

  const errors: string[] = [];
  const collectError = (result: PromiseSettledResult<unknown>, label: string) => {
    if (result.status === "rejected") {
      errors.push(`${label}: ${errorMessage(result.reason)}`);
    }
  };
  collectError(domainsResult, "Domains could not be loaded");
  collectError(countriesResult, "Countries could not be loaded");
  collectError(indicatorsResult, "Indicators could not be loaded");
  collectError(scoresResult, "Scores could not be calculated");

  const domains = domainsResult.status === "fulfilled" ? domainsResult.value : [];
  const countries = (
    countriesResult.status === "fulfilled" ? countriesResult.value : []
  ).filter((country): country is CountryInfo & { code: string } =>
      country.code !== null
    );
  const indicators =
    indicatorsResult.status === "fulfilled" ? indicatorsResult.value : [];
  const scores = scoresResult.status === "fulfilled" ? scoresResult.value : null;

  const validDomain =
    requestedDomain && domains.some((domain) => domain.name === requestedDomain)
      ? requestedDomain
      : null;

  const focusCode = countries.some((c) => c.code === requestedCountry)
    ? requestedCountry
    : countries.some((c) => c.code === DEFAULT_COUNTRY)
      ? DEFAULT_COUNTRY
      : (countries[0]?.code ?? DEFAULT_COUNTRY);
  const focusName =
    countries.find((c) => c.code === focusCode)?.name ?? focusCode;

  const mappedIndicators = indicators.filter((indicator) => indicator.external_code);
  const domainIndicators = validDomain
    ? mappedIndicators.filter((indicator) => indicator.domain_name === validDomain)
    : mappedIndicators;
  const selectedIndicatorCode =
    requestedIndicator &&
    mappedIndicators.some((i) => i.external_code === requestedIndicator)
      ? requestedIndicator
      : (domainIndicators[0]?.external_code ??
        mappedIndicators[0]?.external_code);
  const selectedIndicator =
    mappedIndicators.find((i) => i.external_code === selectedIndicatorCode) ?? null;

  const seriesResult = selectedIndicatorCode
    ? (
        await Promise.allSettled([
          getIndicatorSeries(selectedIndicatorCode, {
            fromYear: 2005,
            toYear: 2024,
          }),
        ])
      )[0]
    : null;
  const series = seriesResult?.status === "fulfilled" ? seriesResult.value : null;
  if (seriesResult?.status === "rejected") {
    errors.push(
      `Indicator series could not be loaded: ${errorMessage(seriesResult.reason)}`,
    );
  }

  const weights = scores?.weights ?? {};
  const domainNames = Object.keys(weights).length
    ? Object.keys(weights)
    : domains.map((domain) => domain.name);

  const focusScores =
    scores?.countries.find((c) => c.country_code === focusCode) ?? null;

  const mapValues: Record<string, number> = {};
  for (const country of scores?.countries ?? []) {
    const raw = validDomain
      ? domainScore(country, validDomain)
      : country.overall_score;
    if (raw !== null) {
      const numeric = Number(raw);
      if (Number.isFinite(numeric)) mapValues[country.country_code] = numeric;
    }
  }
  const mapLabel = validDomain ? `${validDomain} score` : "Overall score";

  const scoredCountries = (scores?.countries ?? []).filter(
    (c) => c.overall_score !== null,
  );
  const eligible = scoredCountries.filter(
    (c) => Number(c.weighted_coverage) >= 40,
  );
  const chartPool = eligible.length >= 5 ? eligible : scoredCountries;
  const chartEntries: ScoreChartEntry[] = chartPool
    .slice(0, 15)
    .map((c) => ({
      name: c.country_name,
      code: c.country_code,
      overall: Number(c.overall_score),
      coverage: Number(c.weighted_coverage),
    }));

  const preserved = `year=${year}&country=${focusCode}`;
  const domainHref = (domain: string | null) =>
    domain
      ? `/global?domain=${encodeURIComponent(domain)}&${preserved}`
      : `/global?${preserved}`;
  const totalMapped = domains.reduce(
    (sum, domain) => sum + domain.mapped_indicator_count,
    0,
  );

  return (
    <main className="site-shell">
      <SiteHeader active={validDomain ? "domain" : "global"} />

      <section className="page-intro">
        <p className="eyebrow">Global development intelligence</p>
        <h1>Countries compared across 14 domains</h1>
        <p>
          Reported development indicators for countries worldwide over the last
          20 years (2005–2024), organised into 14 domains. Every value keeps
          its source, indicator code, and year; scores are relative positions
          within the selected year, never hidden adjustments.
        </p>
      </section>

      {errors.map((error) => (
        <div className="notice notice-error" role="alert" key={error}>
          <strong>Analytics unavailable</strong>
          <p>{error}</p>
        </div>
      ))}

      <div className="global-layout">
        <aside className="domain-sidebar" aria-label="Development domains">
          <span className="eyebrow">Domains</span>
          <nav className="domain-nav">
            <Link
              href={domainHref(null)}
              className={!validDomain ? "domain-link is-active" : "domain-link"}
              aria-current={!validDomain ? "page" : undefined}
            >
              <span>All Domains</span>
              <small>{totalMapped} mapped KPIs</small>
            </Link>
            {domains.map((domain) => (
              <Link
                key={domain.name}
                href={domainHref(domain.name)}
                className={
                  validDomain === domain.name
                    ? "domain-link is-active"
                    : "domain-link"
                }
                aria-current={
                  validDomain === domain.name ? "page" : undefined
                }
              >
                <span>{domain.name}</span>
                <small>
                  {domain.mapped_indicator_count}/{domain.indicator_count} KPIs
                  mapped
                </small>
              </Link>
            ))}
          </nav>
          <p className="sidebar-note">
            The catalogue transcribes the project spreadsheet for all 14
            domains; KPIs without a World Bank series remain listed and marked
            unmapped until an authoritative source is ingested.
          </p>
        </aside>

        <div className="global-main">
          <form className="filter-panel" method="get" action="/global">
            <div className="filter-heading">
              <div>
                <span className="eyebrow">Analysis parameters</span>
                <h2>Choose domain, year, and country</h2>
              </div>
              <button type="submit" className="apply-button">
                Update analysis
              </button>
            </div>
            <div className="filter-fields">
              <label>
                <span>Domain</span>
                <select name="domain" defaultValue={validDomain ?? ""}>
                  <option value="">All Domains (overall score)</option>
                  {domains.map((domain) => (
                    <option key={domain.name} value={domain.name}>
                      {domain.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <span>Year</span>
                <select name="year" defaultValue={String(year)}>
                  {YEARS.map((optionYear) => (
                    <option key={optionYear} value={optionYear}>
                      {optionYear}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <span>Focus country</span>
                <select name="country" defaultValue={focusCode}>
                  {countries.map((country) => (
                    <option key={country.code} value={country.code}>
                      {country.name} ({country.code})
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <span>Indicator (trend below)</span>
                <select
                  name="indicator"
                  defaultValue={selectedIndicatorCode ?? ""}
                >
                  {domainIndicators.map((indicator) => (
                    <option
                      key={`${indicator.domain_name}-${indicator.external_code}`}
                      value={indicator.external_code ?? ""}
                    >
                      {indicator.name} ({indicator.external_code})
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <p className="filter-footnote">
              Scores use observations reported for the selected year only.
              Survey-based indicators (poverty, education, slum share, PM2.5)
              are not published every year — try an earlier year when a domain
              shows “—”.
            </p>
          </form>

          <div className="global-top-grid">
            <section className="content-card" aria-labelledby="map-heading">
              <div className="section-heading">
                <div>
                  <span className="eyebrow">Geographical distribution</span>
                  <h2 id="map-heading">
                    {validDomain
                      ? `${validDomain} score · ${year}`
                      : `Overall score · ${year}`}
                  </h2>
                  <p>
                    Darker is higher within this year’s country set. Grey means
                    no score was calculable; the outlined country is the focus
                    country.
                  </p>
                </div>
              </div>
              {scores && Object.keys(mapValues).length ? (
                <WorldMapLazy
                  values={mapValues}
                  selectedCode={focusCode}
                  label={mapLabel}
                />
              ) : (
                <p className="empty-state">
                  No scores are available for this view. Try another year or
                  domain.
                </p>
              )}
            </section>

            <div className="global-stack">
              <section
                className="content-card focus-card"
                aria-labelledby="focus-heading"
              >
                <span className="eyebrow">Focus country</span>
                <h2 id="focus-heading">
                  {focusName}{" "}
                  <span className="focus-code">({focusCode})</span>
                </h2>
                {focusScores ? (
                  <>
                    <p className="focus-overall">
                      <strong>
                        {formatScore(focusScores.overall_score)}
                      </strong>
                      <span>overall score / 10</span>
                    </p>
                    <p className="focus-coverage">
                      Weighted coverage:{" "}
                      {formatScore(focusScores.weighted_coverage)}% of the
                      domain weight could be scored in {year}.
                    </p>
                    <dl className="focus-domain-list">
                      {domainNames.map((domain) => {
                        const entry = focusScores.domain_scores.find(
                          (d) => d.domain_name === domain,
                        );
                        return (
                          <div className="focus-domain-row" key={domain}>
                            <dt>{domain}</dt>
                            <dd>
                              <strong>{formatScore(entry?.score)}</strong>
                              <small>
                                {entry?.indicators_used ?? 0}/
                                {entry?.indicators_with_direction ?? 0} KPIs
                              </small>
                            </dd>
                          </div>
                        );
                      })}
                    </dl>
                  </>
                ) : (
                  <p className="empty-state">
                    No scored indicators for {focusName} in {year}. Try an
                    earlier year.
                  </p>
                )}
              </section>

              <section className="content-card" aria-labelledby="chart-heading">
                <div className="section-heading">
                  <div>
                    <span className="eyebrow">Ranking context</span>
                    <h2 id="chart-heading">Overall score · {year}</h2>
                    <p>
                      Highest overall scores among countries with at least 40%
                      weighted coverage (best available shown otherwise).
                      Hover for coverage.
                    </p>
                  </div>
                </div>
                {chartEntries.length ? (
                  <ScoreChart
                    entries={chartEntries}
                    selectedCode={focusCode}
                  />
                ) : (
                  <p className="empty-state">
                    No overall scores are available for {year}.
                  </p>
                )}
              </section>
            </div>
          </div>

          <section className="content-card" aria-labelledby="series-heading">
            <div className="section-heading">
              <div>
                <span className="eyebrow">Indicator trend · 2005–2024</span>
                <h2 id="series-heading">
                  {selectedIndicator
                    ? `${selectedIndicator.name} (${selectedIndicator.external_code})`
                    : "Selected indicator"}
                </h2>
                <p>
                  {selectedIndicator
                    ? `${selectedIndicator.unit} · ${selectedIndicator.domain_name} · direction: ${selectedIndicator.direction.replace("_IS_BETTER", "").toLowerCase()} is better. `
                    : ""}
                  Dashed line is the median country; gaps are years with no
                  reported value.
                </p>
              </div>
            </div>
            {series && series.points.length ? (
              <SeriesChart
                points={series.points}
                focusCode={focusCode}
                focusName={focusName}
                unit={series.unit}
                indicatorName={selectedIndicator?.name ?? series.code}
              />
            ) : (
              <p className="empty-state">
                No observations for this indicator in 2005–2024 are in the
                database yet. The World Bank pipeline ingests it when run with
                internet access.
              </p>
            )}
          </section>

          <section className="content-card" aria-labelledby="scores-heading">
            <div className="section-heading comparison-heading">
              <div>
                <span className="eyebrow">Comparative table</span>
                <h2 id="scores-heading">Domain score table · {year}</h2>
                <p>
                  One row per scored country. Header shows each domain’s
                  weight in the overall score. “—” means no directional KPI
                  with data for that country and year.
                </p>
              </div>
              <span className="record-count">
                {scores?.countries.length ?? 0} countries
              </span>
            </div>
            {scores?.countries.length ? (
              <div
                className="table-scroll score-table-wrap"
                role="region"
                aria-label={`Domain scores for ${year}`}
                tabIndex={0}
              >
                <table className="score-table">
                  <thead>
                    <tr>
                      <th scope="col">Country</th>
                      {domainNames.map((domain) => (
                        <th scope="col" key={domain}>
                          {domain}
                          <span className="weight-note">
                            {weights[domain] ? `${weights[domain]}% weight` : ""}
                          </span>
                        </th>
                      ))}
                      <th scope="col">
                        Overall
                        <span className="weight-note">100% weight</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {scores.countries.map((country) => (
                      <tr
                        key={country.country_code}
                        className={
                          country.country_code === focusCode
                            ? "selected-row"
                            : undefined
                        }
                      >
                        <th scope="row">
                          {country.country_name}{" "}
                          <span className="table-unit">
                            {country.country_code}
                          </span>
                        </th>
                        {domainNames.map((domain) => (
                          <td key={domain}>
                            {formatScore(domainScore(country, domain))}
                          </td>
                        ))}
                        <td className="overall-cell">
                          <strong>
                            {formatScore(country.overall_score)}
                          </strong>
                          <span className="table-unit">
                            {" "}
                            ({formatScore(country.weighted_coverage)}% cov.)
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="empty-state">
                No scores are available for {year}. Try an earlier year.
              </p>
            )}
            <details className="methodology">
              <summary>How scores are calculated</summary>
              <p>
                {scores?.methodology ??
                  "Domain scores min-max normalise each directional indicator across countries in the selected year (0-10, inverted when lower is better), average the available indicators per domain, and combine domains with the weights shown in the table header. Neutral indicators never contribute."}
              </p>
              <p>
                Underlying observations are World Bank series stored unchanged
                with source provenance (2005–2024 in this deployment). Scores
                compare countries within a single year only; they are not
                absolute development measures, and low-coverage countries
                should be read together with their coverage percentage.
              </p>
            </details>
          </section>
        </div>
      </div>

      <footer className="page-footer">
        <p>
          Catalogue: DeshLens global KPI catalogue (14 domains, 139 KPIs).
          Observations: World Bank World Development Indicators as published,
          2005–2024. Indian state/UT analysis remains available under
          Sub-National.
        </p>
      </footer>
    </main>
  );
}
