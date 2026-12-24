import Link from "next/link";

import SiteHeader from "@/components/layout/SiteHeader";
import WorldMapLazy from "@/components/global/WorldMapLazy";
import type { CountryMapSummary } from "@/components/global/WorldMap";
import ScoreChart from "@/components/global/ScoreChart";
import type { ScoreChartEntry } from "@/components/global/ScoreChart";
import ScoreHistoryChart from "@/components/global/ScoreHistoryChart";
import SeriesChart from "@/components/global/SeriesChart";
import type { SeriesMode } from "@/components/global/SeriesChart";
import GlobalScoreTable from "@/components/global/GlobalScoreTable";
import TopBottomChart from "@/components/global/TopBottomChart";
import type { LeaderEntry } from "@/components/global/TopBottomChart";
import {
  GlobalApiError,
  getGlobalScores,
  getIndicatorSeries,
  getScoreHistory,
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

export const metadata = {
  title: "DeshLens | Global Comparison",
  description:
    "Compare countries across 14 development domains with annual World Bank indicators, 2005-2024.",
};

const YEARS = Array.from({ length: 20 }, (_, index) => 2024 - index);
const YEARS_ASC = [...YEARS].reverse();
const DEFAULT_YEAR = 2024;
const DEFAULT_COUNTRY = "IND";

function allValues(value: string | string[] | undefined): string[] {
  if (!value) return [];
  return (Array.isArray(value) ? value : [value]).flatMap((entry) =>
    entry.split(",").map((part) => part.trim()).filter(Boolean),
  );
}

function readYear(value: string | undefined, fallback: number): number {
  const parsed = value ? Number(value) : NaN;
  return YEARS.includes(parsed) ? parsed : fallback;
}

function readRange(
  fromRaw: string | undefined,
  toRaw: string | undefined,
): { fromYear: number; toYear: number } {
  let fromYear = readYear(fromRaw, 2005);
  let toYear = readYear(toRaw, 2024);
  if (fromYear > toYear) [fromYear, toYear] = [toYear, fromYear];
  return { fromYear, toYear };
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
  const year = readYear(allValues(params.year)[0], DEFAULT_YEAR);
  const { fromYear, toYear } = readRange(
    allValues(params.from_year)[0],
    allValues(params.to_year)[0],
  );
  const requestedCountry = (
    allValues(params.country)[0] ?? DEFAULT_COUNTRY
  ).toUpperCase();
  const requestedCompare = allValues(params.compare).map((c) =>
    c.toUpperCase(),
  );
  const requestedIndicator = allValues(params.indicator)[0];
  const requestedDomain = allValues(params.domain)[0];
  const requestedScoreDomain = allValues(params.score_domain)[0] ?? "Overall";
  const requestedLeaderDomain =
    allValues(params.leader_domain)[0] ?? "Overall";
  const mode: SeriesMode =
    allValues(params.mode)[0] === "scores" ? "scores" : "actual";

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
  ).filter(
    (country): country is CountryInfo & { code: string } =>
      country.code !== null,
  );
  const indicators =
    indicatorsResult.status === "fulfilled" ? indicatorsResult.value : [];
  const scores = scoresResult.status === "fulfilled" ? scoresResult.value : null;

  const validDomain =
    requestedDomain && domains.some((domain) => domain.name === requestedDomain)
      ? requestedDomain
      : null;

  const countryCodes = new Set(countries.map((c) => c.code));
  const focusCode = countryCodes.has(requestedCountry)
    ? requestedCountry
    : countryCodes.has(DEFAULT_COUNTRY)
      ? DEFAULT_COUNTRY
      : (countries[0]?.code ?? DEFAULT_COUNTRY);
  const focusName =
    countries.find((c) => c.code === focusCode)?.name ?? focusCode;
  const validCompare = requestedCompare.filter(
    (code) => countryCodes.has(code) && code !== focusCode,
  );
  // Comparisons (map, trends, history) support up to five countries at once:
  // the focus country plus up to four more, in request order.
  const compareParam = [...new Set(validCompare)].slice(0, 4);
  const compareCodes = [focusCode, ...compareParam];

  const mappedIndicators = indicators.filter((indicator) => indicator.external_code);
  const domainIndicators = validDomain
    ? mappedIndicators.filter((indicator) => indicator.domain_name === validDomain)
    : mappedIndicators;
  const indicatorPool = validDomain ? domainIndicators : mappedIndicators;
  const selectedIndicatorCode =
    requestedIndicator &&
    indicatorPool.some((i) => i.external_code === requestedIndicator)
      ? requestedIndicator
      : (domainIndicators[0]?.external_code ??
        mappedIndicators[0]?.external_code);
  const selectedIndicator =
    mappedIndicators.find((i) => i.external_code === selectedIndicatorCode) ?? null;

  const scoreDomain =
    requestedScoreDomain === "Overall" || !scores
      ? requestedScoreDomain === "Overall"
        ? "Overall"
        : "Overall"
      : Object.keys(scores.weights).includes(requestedScoreDomain)
        ? requestedScoreDomain
        : "Overall";

  const [seriesResult, historyResult] = await Promise.allSettled([
    selectedIndicatorCode
      ? getIndicatorSeries(selectedIndicatorCode, {
          fromYear,
          toYear,
        })
      : Promise.resolve(null),
    getScoreHistory(scoreDomain, {
      fromYear,
      toYear,
      countries: compareCodes,
    }),
  ]);
  const series = seriesResult.status === "fulfilled" ? seriesResult.value : null;
  if (seriesResult.status === "rejected") {
    errors.push(
      `Indicator series could not be loaded: ${errorMessage(seriesResult.reason)}`,
    );
  }
  const scoreHistory =
    historyResult.status === "fulfilled" ? historyResult.value : null;
  if (historyResult.status === "rejected") {
    errors.push(
      `Score history could not be calculated: ${errorMessage(historyResult.reason)}`,
    );
  }

  const weights = scores?.weights ?? {};
  const domainNames = Object.keys(weights).length
    ? Object.keys(weights)
    : domains.map((domain) => domain.name);

  const focusScores =
    scores?.countries.find((c) => c.country_code === focusCode) ?? null;

  // Global ranking by overall score within the selected year (scored countries only).
  const rankByCode = new Map<string, number>();
  (scores?.countries ?? [])
    .filter((c) => c.overall_score !== null)
    .forEach((c, index) => rankByCode.set(c.country_code, index + 1));
  const focusRank = rankByCode.get(focusCode) ?? null;

  const leaderDomain =
    requestedLeaderDomain === "Overall" ||
    domainNames.includes(requestedLeaderDomain)
      ? requestedLeaderDomain
      : "Overall";
  const leaderValue = (country: CountryScores): string | null =>
    leaderDomain === "Overall"
      ? country.overall_score
      : domainScore(country, leaderDomain);
  const leaderWithRank: LeaderEntry[] = (scores?.countries ?? [])
    .filter((country) => leaderValue(country) !== null)
    .map((country) => ({
      name: country.country_name,
      code: country.country_code,
      score: Number(leaderValue(country)),
      coverage: Number(country.weighted_coverage),
    }))
    .sort((a, b) => b.score - a.score || a.name.localeCompare(b.name))
    .map((entry, index) => ({ ...entry, rank: index + 1 }));
  const leaderTotal = leaderWithRank.length;
  const topEntries = leaderWithRank.slice(0, 10);
  const bottomEntries = leaderWithRank
    .slice(10)
    .slice(-10)
    .sort((a, b) => a.score - b.score);

  const historyCoverageNote = (scoreHistory?.countries ?? [])
    .map((country) => {
      const present = country.points
        .filter((point) => point.score !== null)
        .map((point) => point.year);
      return present.length
        ? `${country.country_name}: ${present[0]}–${present[present.length - 1]} (${present.length} of ${toYear - fromYear + 1} years)`
        : `${country.country_name}: no score`;
    })
    .join(" · ");

  const mapValues: Record<string, number> = {};
  const summaries: Record<string, CountryMapSummary> = {};
  for (const country of scores?.countries ?? []) {
    const domainsRecord: Record<string, number | null> = {};
    for (const domain of domainNames) {
      const raw = domainScore(country, domain);
      domainsRecord[domain] = raw === null ? null : Number(raw);
    }
    summaries[country.country_code] = {
      overall:
        country.overall_score === null ? null : Number(country.overall_score),
      rank: rankByCode.get(country.country_code) ?? null,
      latestYear: country.latest_year,
      domains: domainsRecord,
    };
    const raw = validDomain
      ? domainScore(country, validDomain)
      : country.overall_score;
    if (raw !== null) {
      const numeric = Number(raw);
      if (Number.isFinite(numeric)) mapValues[country.country_code] = numeric;
    }
  }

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

  // Years with no reported focus-country value for the selected indicator.
  const focusYearsWithData = new Set(
    (series?.points ?? [])
      .filter((p) => p.country_code === focusCode)
      .map((p) => p.year),
  );
  const focusMissingYears = Array.from(
    { length: toYear - fromYear + 1 },
    (_, i) => fromYear + i,
  ).filter((y) => !focusYearsWithData.has(y));

  function hrefWith(overrides: Record<string, string | null>): string {
    const search = new URLSearchParams();
    const state: Record<string, string | null> = {
      domain: validDomain,
      year: String(year),
      country: focusCode,
      compare: compareParam.length ? compareParam.join(",") : null,
      indicator: selectedIndicatorCode ?? null,
      mode,
      from_year: String(fromYear),
      to_year: String(toYear),
      score_domain: scoreDomain,
      leader_domain: leaderDomain,
    };
    for (const [key, value] of Object.entries({ ...state, ...overrides })) {
      if (value) search.set(key, value);
    }
    const query = search.toString();
    return query ? `/global?${query}` : "/global";
  }

  const totalMapped = domains.reduce(
    (sum, domain) => sum + domain.mapped_indicator_count,
    0,
  );

  return (
    <main className="site-shell">
      <SiteHeader
        active={validDomain ? "domain" : "global"}
        topic="Countries · States · Indicators"
        showTabs
      />

      <section className="page-intro">
        <p className="eyebrow">Global development intelligence</p>
        <h1>Countries compared across 14 domains</h1>
        <p>
          Reported annual development indicators for countries worldwide over
          the last 20 years (2005–2024), organised into 14 domains. Click a
          country on the map to focus it, Shift+click to compare several
          countries side-by-side, and switch between actual values and
          performance scores below. Every value keeps its source and year;
          missing years stay missing. The global performance table, domain
          leader charts, and 20-year historical comparison follow below.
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
              href={hrefWith({ domain: null })}
              className={!validDomain ? "domain-link is-active" : "domain-link"}
              aria-current={!validDomain ? "page" : undefined}
            >
              <span>All Domains</span>
              <small>{totalMapped} mapped KPIs</small>
            </Link>
            {domains.map((domain) => (
              <Link
                key={domain.name}
                href={hrefWith({ domain: domain.name })}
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
                <h2>Choose domain, year, and countries</h2>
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
                <span>Snapshot year (scores &amp; map)</span>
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
                <span>Compare countries (multi-select)</span>
                <select
                  name="compare"
                  multiple
                  size={3}
                  defaultValue={compareParam}
                  aria-label="Countries to compare side-by-side"
                >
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
              <label>
                <span>History from year</span>
                <select name="from_year" defaultValue={String(fromYear)}>
                  {YEARS_ASC.map((optionYear) => (
                    <option key={optionYear} value={optionYear}>
                      {optionYear}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <span>History to year</span>
                <select name="to_year" defaultValue={String(toYear)}>
                  {YEARS_ASC.map((optionYear) => (
                    <option key={optionYear} value={optionYear}>
                      {optionYear}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <span>Score trend for</span>
                <select name="score_domain" defaultValue={scoreDomain}>
                  <option value="Overall">Overall score</option>
                  {domainNames.map((domain) => (
                    <option key={domain} value={domain}>
                      {domain}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <p className="filter-footnote">
              Annual data only. The map and score table use the snapshot year;
              trend charts use the history range (maximum 20 years, as
              available). Survey-based indicators are not published every
              year — gaps are shown, never filled. Comparisons include the
              focus country plus up to four more (five at most).
            </p>
          </form>

          {compareCodes.length > 1 && (
            <div className="compare-tray" aria-label="Countries being compared">
              <span className="eyebrow">Comparing</span>
              {compareCodes.map((code) => {
                const country = scores?.countries.find(
                  (c) => c.country_code === code,
                );
                const remaining = compareParam.filter((c) => c !== code);
                return (
                  <span className="compare-chip" key={code}>
                    <Link href={hrefWith({ compare: remaining.length ? remaining.join(",") : null })}>
                      {country?.country_name ?? code}
                      {country ? ` · ${formatScore(country.overall_score)}` : ""}
                      {code === focusCode ? " (focus)" : ""}
                    </Link>
                    {code !== focusCode && (
                      <Link
                        className="compare-remove"
                        href={hrefWith({
                          compare: remaining.length ? remaining.join(",") : null,
                        })}
                        aria-label={`Remove ${country?.country_name ?? code} from comparison`}
                      >
                        ×
                      </Link>
                    )}
                  </span>
                );
              })}
            </div>
          )}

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
                    Darker is higher within this year’s country set. Hover for
                    a country’s overall score, global rank, latest reporting
                    year, and domain scores. Click to focus; Shift+click to
                    add/remove from comparison. The outlined country is the
                    focus country.
                  </p>
                </div>
              </div>
              {scores && Object.keys(mapValues).length ? (
                <WorldMapLazy
                  values={mapValues}
                  summaries={summaries}
                  selectedCode={focusCode}
                  compareCodes={compareCodes}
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
                      {focusRank !== null
                        ? `Global rank #${focusRank} of ${rankByCode.size} scored countries · `
                        : ""}
                      Weighted coverage:{" "}
                      {formatScore(focusScores.weighted_coverage)}% in {year}
                      {focusScores.latest_year
                        ? ` · Latest reporting year in catalogue data: ${focusScores.latest_year}`
                        : ""}
                      .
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

          <section className="content-card" aria-labelledby="scores-heading">
            <div className="section-heading comparison-heading">
              <div>
                <span className="eyebrow">Global rankings</span>
                <h2 id="scores-heading">Global country performance · {year}</h2>
                <p>
                  Every scored country across all 14 domains. Switch between
                  scores and rankings, click a column header to sort by
                  overall or any domain, and search or filter by weighted
                  coverage. Header shows each domain’s weight. “—” means no
                  directional KPI with data for that country and year.
                </p>
              </div>
              <span className="record-count">
                {scores?.countries.length ?? 0} countries
              </span>
            </div>
            {scores?.countries.length ? (
              <GlobalScoreTable
                countries={scores.countries}
                domainNames={domainNames}
                weights={weights}
                year={year}
                focusCode={focusCode}
                compareCodes={compareCodes}
              />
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

          <section className="content-card" aria-labelledby="leader-heading">
            <div className="section-heading">
              <div>
                <span className="eyebrow">Domain comparisons</span>
                <h2 id="leader-heading">
                  Top 10 &amp; bottom 10 ·{" "}
                  {leaderDomain === "Overall" ? "Overall" : leaderDomain} ·{" "}
                  {year}
                </h2>
                <p>
                  Highest- and lowest-scoring countries on a consistent 0–10
                  scale. Teal bars are top performers, rose bars are bottom
                  performers; hover for score, rank, and weighted coverage.
                  Countries without a{" "}
                  {leaderDomain === "Overall" ? "overall" : leaderDomain} score
                  in {year} are excluded, not estimated.
                </p>
              </div>
            </div>
            <nav className="domain-chips" aria-label="Leader domain">
              <Link
                href={hrefWith({ leader_domain: "Overall" })}
                className={
                  leaderDomain === "Overall"
                    ? "domain-chip is-active"
                    : "domain-chip"
                }
              >
                Overall
              </Link>
              {domainNames.map((domain) => (
                <Link
                  key={domain}
                  href={hrefWith({ leader_domain: domain })}
                  className={
                    leaderDomain === domain
                      ? "domain-chip is-active"
                      : "domain-chip"
                  }
                >
                  {domain}
                </Link>
              ))}
            </nav>
            {leaderTotal > 0 ? (
              <>
                <TopBottomChart
                  topEntries={topEntries}
                  bottomEntries={bottomEntries}
                  domainLabel={
                    leaderDomain === "Overall"
                      ? "Overall score"
                      : `${leaderDomain} score`
                  }
                  year={year}
                  selectedCode={focusCode}
                  totalScored={leaderTotal}
                />
                <p className="missing-note">
                  Based on {leaderTotal} scored countries in {year}; ranks are
                  within this domain and year only. The outlined country is
                  the focus country when it appears.
                </p>
              </>
            ) : (
              <p className="empty-state">
                No {leaderDomain} scores are available for {year}. Try another
                domain or year.
              </p>
            )}
          </section>

          <section className="content-card" aria-labelledby="history-heading">
            <div className="section-heading">
              <div>
                <span className="eyebrow">
                  Performance score trend · {fromYear}–{toYear}
                </span>
                <h2 id="history-heading">
                  {scoreDomain === "Overall"
                    ? "Overall composite score"
                    : `${scoreDomain} score`}{" "}
                  over time
                </h2>
                <p>
                  Each year is scored against that year’s country set using
                  the same published methodology and weights (see below), so
                  trends show relative position over time. Gaps mean no score
                  was calculable that year. Up to five countries can be compared at
                  once — use the focus and compare selectors above.
                </p>
              </div>
            </div>
            <nav className="domain-chips" aria-label="Score trend domain">
              <Link
                href={hrefWith({ score_domain: "Overall" })}
                className={
                  scoreDomain === "Overall"
                    ? "domain-chip is-active"
                    : "domain-chip"
                }
              >
                Overall
              </Link>
              {domainNames.map((domain) => (
                <Link
                  key={domain}
                  href={hrefWith({ score_domain: domain })}
                  className={
                    scoreDomain === domain
                      ? "domain-chip is-active"
                      : "domain-chip"
                  }
                >
                  {domain}
                </Link>
              ))}
            </nav>
            {scoreHistory &&
            scoreHistory.countries.some((c) =>
              c.points.some((p) => p.score !== null),
            ) ? (
              <>
                <ScoreHistoryChart
                  countries={scoreHistory.countries}
                  domainLabel={
                    scoreDomain === "Overall"
                      ? "Overall composite"
                      : scoreDomain
                  }
                />
                <p className="missing-note">{historyCoverageNote}</p>
              </>
            ) : (
              <p className="empty-state">
                No {scoreDomain} scores are calculable for the selected
                countries in {fromYear}–{toYear}. Try another domain or a
                wider range.
              </p>
            )}
          </section>

          <section className="content-card" aria-labelledby="series-heading">
            <div className="section-heading">
              <div>
                <span className="eyebrow">
                  Indicator trend · {fromYear}–{toYear}
                </span>
                <h2 id="series-heading">
                  {selectedIndicator
                    ? `${selectedIndicator.name} (${selectedIndicator.external_code})`
                    : "Selected indicator"}
                </h2>
                <p>
                  {selectedIndicator
                    ? `${selectedIndicator.unit} · ${selectedIndicator.domain_name} · direction: ${selectedIndicator.direction.replace("_IS_BETTER", "").toLowerCase()} is better. `
                    : ""}
                  {mode === "actual"
                    ? "Actual reported values in original units; dashed line is the median country."
                    : "Normalised indicator scores (0–10 within each year, direction-aware); higher is better. The median line is omitted in score view."}
                </p>
              </div>
              <nav className="mode-toggle" aria-label="Trend value mode">
                <Link
                  href={hrefWith({ mode: "actual" })}
                  className={mode === "actual" ? "mode-tab is-active" : "mode-tab"}
                  aria-current={mode === "actual" ? "true" : undefined}
                >
                  Actual Values
                </Link>
                <Link
                  href={hrefWith({ mode: "scores" })}
                  className={mode === "scores" ? "mode-tab is-active" : "mode-tab"}
                  aria-current={mode === "scores" ? "true" : undefined}
                >
                  Performance Scores
                </Link>
              </nav>
            </div>
            {selectedIndicator && (
              <p className="indicator-definition">
                {selectedIndicator.definition}
              </p>
            )}
            {series && series.points.length ? (
              <SeriesChart
                points={series.points}
                compareCodes={compareCodes}
                unit={series.unit}
                indicatorName={selectedIndicator?.name ?? series.code}
                direction={selectedIndicator?.direction ?? "HIGHER_IS_BETTER"}
                mode={mode}
              />
            ) : (
              <p className="empty-state">
                No observations for this indicator in {fromYear}–{toYear} are
                in the database yet. The World Bank pipeline ingests it when
                run with internet access.
              </p>
            )}
            {series && series.points.length > 0 && (
              <p className="missing-note">
                {focusName}:{" "}
                {focusMissingYears.length === 0
                  ? `reported in every year ${fromYear}–${toYear}.`
                  : `no reported value for ${focusMissingYears.join(", ")} (shown as gaps, not interpolated).`}
              </p>
            )}
          </section>

        </div>
      </div>

      <footer className="page-footer">
        <p>
          Catalogue: DeshLens global KPI catalogue (14 domains, 139 KPIs).
          Observations: World Bank World Development Indicators as published,
          2005–2024 (annual only). Indian state/UT analysis remains available
          under Sub-National.
        </p>
      </footer>
    </main>
  );
}
