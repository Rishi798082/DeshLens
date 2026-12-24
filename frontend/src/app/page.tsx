import SiteHeader from "@/components/layout/SiteHeader";
import IndiaMapLazy from "@/components/national/IndiaMapLazy";
import NationalTrendChart from "@/components/national/NationalTrendChart";
import ImrChart from "@/components/analytics/ImrChart";
import NationalSeriesChart from "@/components/national/NationalSeriesChart";
import ScoreHistoryChart from "@/components/global/ScoreHistoryChart";
import type { IndiaMapScoreExtra } from "@/components/national/IndiaMap";
import {
  getNationalScoreHistory,
  getNationalScores,
  getNationalSeries,
  listNationalIndicators,
  NationalApiError,
} from "@/lib/api/national";
import type {
  NationalIndicatorInfo,
  NationalSeriesPoint,
} from "@/lib/api/national";
import type { CountryScoreHistory } from "@/lib/api/global";
import {
  AnalyticsApiError,
  compareImrGeographies,
  getImrForGeography,
  getImrStatistics,
  getImrTrend,
  getImrYears,
  listImrObservations,
} from "@/lib/api/analytics";
import type {
  ImrObservation,
  ImrPeriod,
  ImrStatistics,
} from "@/lib/api/analytics";

type PageSearchParams = Promise<{
  [key: string]: string | string[] | undefined;
}>;

type PageProps = {
  searchParams: PageSearchParams;
};

export const metadata = {
  title: "DeshLens | Infant Mortality Rate",
  description:
    "Explore sourced Infant Mortality Rate observations for Indian states and union territories.",
};

const DEFAULT_GEOGRAPHY = "Maharashtra";
const FALLBACK_YEAR = 2024;

function firstValue(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

function allValues(value: string | string[] | undefined): string[] {
  if (!value) return [];
  const entries = Array.isArray(value) ? value : [value];
  return entries.flatMap((entry) =>
    entry
      .split(",")
      .map((part) => {
        const trimmed = part.trim();
        try {
          return decodeURIComponent(trimmed);
        } catch {
          return trimmed;
        }
      })
      .filter(Boolean),
  );
}

function yearPeriod(year: number): ImrPeriod {
  return {
    period_start: `${year}-01-01`,
    period_end: `${year}-12-31`,
    time_granularity: "YEAR",
  };
}

function formatValue(value: string | null): string {
  if (value === null) return "Not reported";
  const number = Number(value);
  return Number.isFinite(number)
    ? new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(number)
    : value;
}

function directionLabel(direction: string): string {
  if (direction === "LOWER_IS_BETTER") return "lower is better";
  if (direction === "HIGHER_IS_BETTER") return "higher is better";
  return "descriptive indicator (no better/worse direction)";
}

function formatError(error: unknown): string {
  if (error instanceof AnalyticsApiError) {
    return error.status === 422
      ? `Invalid year or query: ${error.message}`
      : error.message;
  }
  return "The analytics request could not be completed. Please try again.";
}

function hasApiStatus(error: unknown, status: number): boolean {
  return error instanceof AnalyticsApiError && error.status === status;
}

function FieldError({ error }: { error: string }) {
  const isValidationError = error.startsWith("Invalid year or query:");
  return (
    <div className="notice notice-error" role="alert">
      <strong>{isValidationError ? "Invalid year or query" : "Analytics unavailable"}</strong>
      <p>
        {isValidationError
          ? error.slice("Invalid year or query: ".length)
          : error}
      </p>
    </div>
  );
}

function PrimaryReading({
  observations,
  year,
  geography,
  error,
}: {
  observations: ImrObservation[] | null;
  year: number;
  geography: string;
  error: string | null;
}) {
  return (
    <section className="reading-card" aria-labelledby="reading-heading">
      <div className="reading-topline">
        <span className="eyebrow">Selected State/UT</span>
        <span className="period-chip">YEAR {year}</span>
      </div>
      <h2 id="reading-heading">{geography}</h2>
      <p className="period-copy">Annual observation · {year}</p>
      {error ? (
        <FieldError error={error} />
      ) : observations?.length ? (
        <div className="reading-list">
          {observations.map((observation, index) => (
            <article
              className="reading-value"
              key={`${observation.source_release_version ?? observation.source_title}-${index}`}
            >
              <p className="value-line">
                <strong>{formatValue(observation.value)}</strong>
                <span>{observation.unit}</span>
              </p>
              <p className="quality-line">
                Quality status <strong>{observation.quality_status}</strong>
              </p>
              {observations.length > 1 && (
                <p className="source-line">
                  Estimate from {observation.source_release_version ?? observation.source_title}
                </p>
              )}
            </article>
          ))}
        </div>
      ) : (
        <p className="empty-state">
          No observations available for this State/UT in {year}. Missing years
          are shown as missing — never filled.
        </p>
      )}
      <p className="direction-note">
        Lower IMR indicates fewer infant deaths per 1,000 live births.
      </p>
    </section>
  );
}

function EvidenceList({ observations }: { observations: ImrObservation[] }) {
  return (
    <div className="evidence-list">
      {observations.map((observation, index) => (
        <article
          className="evidence-item"
          key={`${observation.source_release_version ?? observation.source_title}-${index}`}
        >
          <div>
            <span className="eyebrow">Source</span>
            <h3>{observation.source_title}</h3>
            <p>
              Release: {observation.source_release_version ?? "Not specified"}
            </p>
            <p>Period: {observation.period_start} to {observation.period_end} · YEAR</p>
            <p>Quality: {observation.quality_status}</p>
          </div>
          {observation.source_url ? (
            <a
              href={observation.source_url}
              target="_blank"
              rel="noreferrer"
              className="source-link"
            >
              View source <span aria-hidden="true">↗</span>
            </a>
          ) : (
            <span className="muted">Source URL not provided</span>
          )}
        </article>
      ))}
    </div>
  );
}

function StatisticsPanel({
  statistics,
  error,
  year,
}: {
  statistics: ImrStatistics | null;
  error: string | null;
  year: number;
}) {
  if (error) return <FieldError error={error} />;
  if (!statistics) {
    return <p className="empty-state">No statistical context is available.</p>;
  }

  const items = [
    ["Observations", String(statistics.count)],
    ["Minimum", formatValue(statistics.minimum)],
    ["Median", formatValue(statistics.median)],
    ["Mean", formatValue(statistics.mean)],
    ["Maximum", formatValue(statistics.maximum)],
  ];

  return (
    <>
      <p className="section-caption">
        Across all IMR observation records returned by the API for the annual
        period {year}; this is descriptive context only — States/UTs rankings
        below are calculated among States/UTs only.
      </p>
      <dl className="stat-grid">
        {items.map(([label, value]) => (
          <div className="stat-item" key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}

export default async function Home({ searchParams }: PageProps) {
  const params = await searchParams;
  const geography = firstValue(params.geography) ?? DEFAULT_GEOGRAPHY;
  const requestedCompare = allValues(params.compare);
  const mode = firstValue(params.mode) === "scores" ? "scores" : "actual";
  const requestedYearRaw = firstValue(params.year);
  const requestedYear = requestedYearRaw ? Number(requestedYearRaw) : NaN;

  const yearsResult = await Promise.allSettled([getImrYears()]);
  const availableYears =
    yearsResult[0].status === "fulfilled" && yearsResult[0].value.length
      ? yearsResult[0].value.slice(0, 20)
      : [FALLBACK_YEAR];
  const selectedYear = availableYears.includes(requestedYear)
    ? requestedYear
    : availableYears[0];
  const period = yearPeriod(selectedYear);
  const trendFromYear = Math.min(...availableYears);
  const trendToYear = Math.max(...availableYears);

  const [allResult, selectedResult, statisticsResult] = await Promise.allSettled([
    listImrObservations(period),
    getImrForGeography(geography, period),
    getImrStatistics(period),
  ]);

  const allObservations =
    allResult.status === "fulfilled" ? allResult.value : null;
  const selectedObservations =
    selectedResult.status === "fulfilled"
      ? selectedResult.value
      : hasApiStatus(selectedResult.reason, 404)
        ? []
        : null;
  const statistics =
    statisticsResult.status === "fulfilled" ? statisticsResult.value : null;

  // National comparisons are restricted to States/UTs only.
  const stateObservationsAll = (allObservations ?? []).filter(
    (observation) => observation.geography_type === "STATE_UT",
  );
  const stateNames = [
    ...new Set(stateObservationsAll.map((o) => o.geography_name)),
  ].sort((a, b) => a.localeCompare(b));
  const compareParam = requestedCompare.filter(
    (name) => !stateNames.length || stateNames.includes(name),
  );
  const compareNames = [...new Set([geography, ...compareParam])];

  const comparisonResult =
    stateNames.length && compareNames.length
      ? (
          await Promise.allSettled([
            compareImrGeographies(
              compareNames.filter((name) => stateNames.includes(name)),
              period,
            ),
          ])
        )[0]
      : null;
  const comparisonObservations =
    comparisonResult?.status === "fulfilled"
      ? comparisonResult.value
      : null;

  const trendNames = compareNames;
  const trendResult = trendNames.length
    ? (
        await Promise.allSettled([
          getImrTrend(trendNames, trendFromYear, trendToYear),
        ])
      )[0]
    : null;
  const trendObservations =
    trendResult?.status === "fulfilled" ? trendResult.value : [];

  const selectedError =
    selectedResult.status === "rejected" &&
    !hasApiStatus(selectedResult.reason, 404)
      ? formatError(selectedResult.reason)
      : null;
  const listError =
    allResult.status === "rejected" ? formatError(allResult.reason) : null;
  const statisticsError =
    statisticsResult.status === "rejected"
      ? formatError(statisticsResult.reason)
      : null;
  const provenance = selectedObservations ?? [];

  // --- Generic KPI explorer (States/UTs only, annual, max 20-year window) ---
  const requestedDomain = firstValue(params.domain);
  const requestedMetric = firstValue(params.metric);
  const indicatorsResult = (
    await Promise.allSettled([listNationalIndicators()])
  )[0];
  const allIndicators: NationalIndicatorInfo[] =
    indicatorsResult.status === "fulfilled" ? indicatorsResult.value : [];
  const availableByDomain = new Map<string, NationalIndicatorInfo[]>();
  for (const info of allIndicators.filter((entry) => entry.has_data)) {
    const list = availableByDomain.get(info.domain_name) ?? [];
    list.push(info);
    availableByDomain.set(info.domain_name, list);
  }
  const explorerDomain =
    requestedDomain && availableByDomain.has(requestedDomain)
      ? requestedDomain
      : "Healthcare";
  const domainMetrics = availableByDomain.get(explorerDomain) ?? [];
  const explorerMetricInfo =
    domainMetrics.find((entry) => entry.name === requestedMetric) ??
    domainMetrics.find((entry) => entry.name === "Infant Mortality Rate") ??
    domainMetrics[0];
  const explorerFromYear = 2005;
  const explorerToYear = 2024;

  const [kpiSeriesResult, nationalScoresResult] = await Promise.allSettled([
    explorerMetricInfo
      ? getNationalSeries({
          domain: explorerDomain,
          metric: explorerMetricInfo.name,
          fromYear: explorerFromYear,
          toYear: explorerToYear,
        })
      : Promise.reject(new NationalApiError("No KPI is available yet.", 0)),
    getNationalScores({ year: selectedYear }),
  ]);
  const kpiSeries =
    kpiSeriesResult.status === "fulfilled" ? kpiSeriesResult.value : null;
  const kpiError =
    kpiSeriesResult.status === "rejected"
      ? kpiSeriesResult.reason instanceof Error
        ? kpiSeriesResult.reason.message
        : "KPI series could not be loaded."
      : null;
  const nationalScores =
    nationalScoresResult.status === "fulfilled"
      ? nationalScoresResult.value
      : null;

  // Richer map tooltips: overall + domain scores, rank, latest reporting year.
  const tooltipExtras: Record<string, IndiaMapScoreExtra> = {};
  if (nationalScores) {
    nationalScores.states.forEach((state, index) => {
      tooltipExtras[state.state_name] = {
        overall:
          state.overall_score === null ? null : Number(state.overall_score),
        domains: state.domain_scores
          .filter((entry) => entry.score !== null)
          .map((entry) => ({
            name: entry.domain_name,
            score: Number(entry.score),
          })),
        latestYear: state.latest_year,
        rank: state.overall_score === null ? null : index + 1,
        coverage: Number(state.weighted_coverage),
      };
    });
  }

  let explorerScoreHistory: CountryScoreHistory[] = [];
  if (mode === "scores" && explorerMetricInfo) {
    const historyResult = (
      await Promise.allSettled([
        getNationalScoreHistory({
          domain: explorerDomain,
          states: compareNames,
          fromYear: explorerFromYear,
          toYear: explorerToYear,
        }),
      ])
    )[0];
    if (historyResult.status === "fulfilled") {
      explorerScoreHistory = historyResult.value.states.map((state) => ({
        country_code: state.state_name,
        country_name: state.state_name,
        points: state.points.map((point) => ({
          year: point.year,
          score: point.score,
          coverage: point.coverage,
        })),
      }));
    }
  }

  const latestByState = new Map<string, NationalSeriesPoint>();
  for (const point of kpiSeries?.points ?? []) {
    const existing = latestByState.get(point.state_name);
    if (!existing || point.year > existing.year) {
      latestByState.set(point.state_name, point);
    }
  }
  const explorerDirection = explorerMetricInfo?.direction ?? "NEUTRAL";
  const rankedLatest = [...latestByState.values()].sort((a, b) => {
    const cmp =
      explorerDirection === "LOWER_IS_BETTER"
        ? Number(a.value) - Number(b.value)
        : Number(b.value) - Number(a.value);
    return cmp || a.state_name.localeCompare(b.state_name);
  });
  const explorerSources = [
    ...new Map(
      (kpiSeries?.points ?? []).map((point) => [
        point.source_release ?? point.source_title ?? "source",
        point,
      ]),
    ).values(),
  ];

  // One primary record per State/UT (first source), then actual-value ranking
  // and direction-aware scores (lower IMR is better) among States/UTs only.
  const primaryByState = new Map<string, ImrObservation>();
  for (const observation of stateObservationsAll) {
    if (!primaryByState.has(observation.geography_name)) {
      primaryByState.set(observation.geography_name, observation);
    }
  }
  const numericValues = [...primaryByState.values()]
    .map((o) => (o.value === null ? null : Number(o.value)))
    .filter((v): v is number => v !== null && Number.isFinite(v));
  const minValue = numericValues.length ? Math.min(...numericValues) : null;
  const maxValue = numericValues.length ? Math.max(...numericValues) : null;
  const scoreFor = (observation: ImrObservation): number | null => {
    if (observation.value === null || minValue === null || maxValue === null) {
      return null;
    }
    if (maxValue === minValue) return null;
    const value = Number(observation.value);
    return ((maxValue - value) / (maxValue - minValue)) * 10;
  };
  const rankedStates = [...primaryByState.values()]
    .filter((o) => o.value !== null)
    .sort(
      (a, b) =>
        Number(a.value) - Number(b.value) ||
        a.geography_name.localeCompare(b.geography_name),
    );
  const rankByState = new Map<string, number>();
  rankedStates.forEach((observation, index) =>
    rankByState.set(observation.geography_name, index + 1),
  );

  const actualByState: Record<string, number> = {};
  const scoreByState: Record<string, number | null> = {};
  const rankRecord: Record<string, number | null> = {};
  for (const [name, observation] of primaryByState) {
    if (observation.value !== null) actualByState[name] = Number(observation.value);
    scoreByState[name] = scoreFor(observation);
    rankRecord[name] = rankByState.get(name) ?? null;
  }
  const displayValues: Record<string, number> = {};
  for (const name of primaryByState.keys()) {
    const display =
      mode === "scores" ? scoreByState[name] : (actualByState[name] ?? null);
    if (display !== null && display !== undefined) displayValues[name] = display;
  }
  const chartObservations: ImrObservation[] = [...primaryByState.values()].map(
    (observation) =>
      mode === "scores"
        ? {
            ...observation,
            value: scoreByState[observation.geography_name]?.toString() ?? null,
            unit: "Score (0-10)",
          }
        : observation,
  );
  const unit =
    stateObservationsAll[0]?.unit ?? "Deaths per 1,000 live births";
  const stateOptions = stateNames.length
    ? stateNames
    : [...new Set([geography, ...compareParam])];

  function hrefWith(overrides: Record<string, string | null>): string {
    const search = new URLSearchParams();
    const state: Record<string, string | null> = {
      geography,
      year: String(selectedYear),
      compare: compareParam.length ? compareParam.join(",") : null,
      mode,
      domain: explorerDomain,
      metric: explorerMetricInfo?.name ?? null,
    };
    for (const [key, value] of Object.entries({ ...state, ...overrides })) {
      if (value) search.set(key, value);
    }
    const query = search.toString();
    return query ? `/?${query}` : "/";
  }

  return (
    <main className="site-shell">
      <SiteHeader active="subnational" topic="Population health" />
      <section className="page-intro">
        <p className="eyebrow">Healthcare · vital statistics</p>
        <h1>Infant mortality across India</h1>
        <p>
          Explore reported infant mortality, compare available state and union
          territory observations, and follow each figure back to its source.
          National comparisons here cover States and Union Territories only
          at annual granularity — click a State/UT on the map to focus it,
          Shift+click to compare several side-by-side, and switch between
          actual values and performance scores.
        </p>
      </section>

      <form className="filter-panel" method="get" action="/">
        <div className="filter-heading">
          <div>
            <span className="eyebrow">Analysis parameters</span>
            <h2>Choose a state and period</h2>
          </div>
          <button type="submit" className="apply-button">
            Update analysis
          </button>
        </div>
        {listError && (
          <p className="inline-error" role="alert">
            State options could not be loaded: {listError}
          </p>
        )}
        <div className="filter-fields">
          <label>
            <span>Focus State/UT</span>
            <select name="geography" defaultValue={geography}>
              {stateOptions.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Year (annual only)</span>
            <select name="year" defaultValue={String(selectedYear)}>
              {availableYears.map((optionYear) => (
                <option key={optionYear} value={optionYear}>
                  {optionYear}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>KPI explorer domain</span>
            <select name="domain" defaultValue={explorerDomain}>
              {[...availableByDomain.keys()]
                .sort()
                .map((name) => (
                  <option key={name} value={name}>
                    {name} ({availableByDomain.get(name)?.length ?? 0} KPIs with
                    data)
                  </option>
                ))}
            </select>
          </label>
          <label>
            <span>KPI explorer indicator</span>
            <select
              name="metric"
              defaultValue={explorerMetricInfo?.name ?? ""}
            >
              {domainMetrics.map((info) => (
                <option key={info.name} value={info.name}>
                  {info.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Compare States/UTs (multi-select)</span>
            <select
              name="compare"
              multiple
              size={3}
              defaultValue={compareParam}
              aria-label="States and Union Territories to compare"
            >
              {stateOptions.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        </div>
        <p className="filter-footnote">
          Annual observations only — calendar YEAR, Indian FISCAL_YEAR
          (April–March), or a labelled multi-year survey span (e.g. NFHS-5
          2019–21). District and city comparisons are not part of this
          platform. Missing years are shown as gaps, never filled.
        </p>
      </form>

      <div className="primary-grid">
        <PrimaryReading
          observations={selectedObservations}
          year={selectedYear}
          geography={geography}
          error={selectedError}
        />
        <section className="evidence-card" aria-labelledby="evidence-heading">
          <div className="section-heading">
            <span className="eyebrow">Traceable evidence</span>
            <h2 id="evidence-heading">Where this number comes from</h2>
          </div>
          {selectedError ? (
            <FieldError error={selectedError} />
          ) : provenance.length ? (
            <EvidenceList observations={provenance} />
          ) : (
            <p className="empty-state">
              No provenance is available because there are no observations for
              this State/UT in {selectedYear}. Run the SRS ingestion pipeline
              locally to populate State/UT rows.
            </p>
          )}
        </section>
      </div>

      <section className="content-card" aria-labelledby="map-heading">
        <div className="section-heading">
          <div>
            <span className="eyebrow">State/UT distribution</span>
            <h2 id="map-heading">
              {mode === "scores"
                ? `IMR performance score · ${selectedYear}`
                : `Infant Mortality Rate · ${selectedYear}`}
            </h2>
            <p>
              {mode === "scores"
                ? "Scores are normalised 0–10 among States/UTs reporting in this year (higher = lower IMR). "
                : "Actual reported IMR values. "}
              Hover for actual IMR, score, and rank. Click to focus;
              Shift+click to compare.
            </p>
          </div>
          <nav className="mode-toggle" aria-label="National value mode">
            <LinkMode
              href={hrefWith({ mode: "actual" })}
              active={mode === "actual"}
              label="Actual Values"
            />
            <LinkMode
              href={hrefWith({ mode: "scores" })}
              active={mode === "scores"}
              label="Performance Scores"
            />
          </nav>
        </div>
        <IndiaMapLazy
          values={displayValues}
          actualValues={actualByState}
          scores={scoreByState}
          ranks={rankRecord}
          stateNames={stateOptions}
          selectedName={geography}
          compareNames={compareNames}
          unit={unit}
          tooltipExtras={tooltipExtras}
        />
      </section>

      <section className="content-card" aria-labelledby="comparison-heading">
        <div className="section-heading comparison-heading">
          <div>
            <span className="eyebrow">State/UT comparison</span>
            <h2 id="comparison-heading">Available observations · {selectedYear}</h2>
            <p>
              Annual IMR only. {mode === "scores" ? "Bars show normalised scores." : "Bars show actual reported IMR."}{" "}
              No ranking is applied to the chart order; the table below ranks
              States/UTs by actual IMR (lowest first).
            </p>
          </div>
          <span className="record-count">
            {primaryByState.size} States/UTs
          </span>
        </div>
        {listError ? (
          <FieldError error={listError} />
        ) : chartObservations.length ? (
          <>
            <p className="chart-description" id="chart-context">
              Infant Mortality Rate by State/UT for {selectedYear}. Null
              values remain in the table without a bar.
            </p>
            <ImrChart
              observations={chartObservations}
              selectedGeography={geography}
            />
            <div
              className="table-scroll"
              role="region"
              aria-label="State and UT IMR comparison table"
              tabIndex={0}
            >
              <table>
                <caption className="visually-hidden">
                  State and UT Infant Mortality Rate observations for {selectedYear}, ranked by actual IMR
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Rank (States/UTs)</th>
                    <th scope="col">State / UT</th>
                    <th scope="col">IMR (actual)</th>
                    <th scope="col">Performance score</th>
                    <th scope="col">Quality</th>
                    <th scope="col">Source</th>
                  </tr>
                </thead>
                <tbody>
                  {[...primaryByState.values()]
                    .sort((a, b) => {
                      const av = a.value === null ? Number.POSITIVE_INFINITY : Number(a.value);
                      const bv = b.value === null ? Number.POSITIVE_INFINITY : Number(b.value);
                      return av - bv || a.geography_name.localeCompare(b.geography_name);
                    })
                    .map((observation) => (
                      <tr
                        key={observation.geography_name}
                        className={
                          observation.geography_name === geography ||
                          compareParam.includes(observation.geography_name)
                            ? "selected-row"
                            : undefined
                        }
                      >
                        <td>
                          {rankByState.get(observation.geography_name) ?? "—"}
                        </td>
                        <th scope="row">{observation.geography_name}</th>
                        <td>
                          {formatValue(observation.value)}
                          {observation.value !== null && (
                            <span className="table-unit"> {observation.unit}</span>
                          )}
                        </td>
                        <td>
                          {scoreByState[observation.geography_name] !== null &&
                          scoreByState[observation.geography_name] !== undefined
                            ? scoreByState[observation.geography_name]!.toFixed(1)
                            : "—"}
                        </td>
                        <td>{observation.quality_status}</td>
                        <td>
                          {observation.source_release_version ??
                            observation.source_title}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
            {comparisonObservations && comparisonObservations.length > 0 && (
              <p className="missing-note">
                Comparison set loaded:{" "}
                {[...new Set(comparisonObservations.map((o) => o.geography_name))].join(", ")}
                .
              </p>
            )}
          </>
        ) : (
          <p className="empty-state">
            No State/UT observations are available for {selectedYear} in this
            deployment. Ingest the SRS report locally (
            <code>python -m pipelines.srs_imr.run_ingest --persist</code>) to
            populate this view — missing data is shown as missing, never
            fabricated.
          </p>
        )}
      </section>

      <section className="content-card" aria-labelledby="trend-heading">
        <div className="section-heading">
          <div>
            <span className="eyebrow">Annual trend · actual values</span>
            <h2 id="trend-heading">
              IMR trend for selected States/UTs ({trendFromYear}–{trendToYear})
            </h2>
            <p>
              Original reported IMR values (deaths per 1,000 live births) for
              the focus and compared States/UTs. Gaps are years with no
              reported annual observation.
            </p>
          </div>
        </div>
        {trendObservations.length ? (
          <NationalTrendChart
            points={trendObservations}
            names={trendNames}
            unit={unit}
          />
        ) : (
          <p className="empty-state">
            No annual State/UT trend observations are available in this
            deployment for {trendNames.join(", ")}.
          </p>
        )}
      </section>


      <section className="content-card" aria-labelledby="explorer-heading">
        <div className="section-heading comparison-heading">
          <div>
            <span className="eyebrow">KPI explorer · States/UTs only</span>
            <h2 id="explorer-heading">
              {explorerMetricInfo?.name ?? "Indicator"}
              {explorerMetricInfo ? ` (${explorerDomain})` : ""}
            </h2>
            <p>
              {explorerMetricInfo
                ? `${explorerMetricInfo.unit} · ${directionLabel(explorerDirection)}. `
                : ""}
              {mode === "scores"
                ? "Domain performance scores (0–10) normalised among States/UTs each year from the latest published value not after that year. "
                : "Annual actual values as published (calendar year, fiscal year, or labelled survey span). "}
              Gaps are missing years — shown explicitly, never filled.
              {explorerDirection === "NEUTRAL" && mode === "scores"
                ? " This indicator is descriptive (NEUTRAL) and does not contribute to scores, so scores mode shows the domain score."
                : ""}
            </p>
          </div>
          <span className="record-count">
            {latestByState.size} States/UTs with data
          </span>
        </div>
        {kpiError ? (
          <p className="empty-state" role="alert">
            KPI explorer unavailable: {kpiError}
          </p>
        ) : !kpiSeries || !explorerMetricInfo ? (
          <p className="empty-state">
            No State/UT KPI data is available in this deployment yet.
          </p>
        ) : mode === "scores" ? (
          explorerScoreHistory.length ? (
            <ScoreHistoryChart
              countries={explorerScoreHistory}
              domainLabel={`${explorerDomain} (India States/UTs)`}
            />
          ) : (
            <p className="empty-state">
              No {explorerDomain} scores could be calculated for the selected
              States/UTs.
            </p>
          )
        ) : (
          <NationalSeriesChart
            points={kpiSeries.points}
            names={compareNames}
            unit={kpiSeries.unit}
            fromYear={explorerFromYear}
            toYear={explorerToYear}
          />
        )}
        {kpiSeries && (
          <>
            <p className="missing-note">
              Coverage {explorerFromYear}–{explorerToYear}:{" "}
              {compareNames
                .map((name) => {
                  const yearsPresent = [
                    ...new Set(
                      kpiSeries.points
                        .filter((point) => point.state_name === name)
                        .map((point) => point.year),
                    ),
                  ].sort((a, b) => a - b);
                  return yearsPresent.length
                    ? `${name}: ${yearsPresent[0]}–${yearsPresent[yearsPresent.length - 1]} (${yearsPresent.length} of ${explorerToYear - explorerFromYear + 1} years)`
                    : `${name}: no data`;
                })
                .join(" · ")}
            </p>
            {rankedLatest.length > 0 && (
              <div
                className="table-scroll"
                role="region"
                aria-label="Latest KPI values by State or UT"
                tabIndex={0}
              >
                <table>
                  <caption className="visually-hidden">
                    Latest {explorerMetricInfo?.name} value per State/UT
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Rank{explorerDirection === "NEUTRAL" ? " (descriptive)" : ""}</th>
                      <th scope="col">State / UT</th>
                      <th scope="col">Latest value</th>
                      <th scope="col">Period</th>
                      <th scope="col">Source</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rankedLatest.map((point, index) => (
                      <tr
                        key={point.state_name}
                        className={
                          compareNames.includes(point.state_name)
                            ? "selected-row"
                            : undefined
                        }
                      >
                        <td>
                          {explorerDirection === "NEUTRAL" ? "—" : index + 1}
                        </td>
                        <th scope="row">{point.state_name}</th>
                        <td>
                          {formatValue(point.value)}{" "}
                          <span className="table-unit">
                            {explorerMetricInfo?.unit}
                          </span>
                        </td>
                        <td>
                          {point.granularity === "MULTI_YEAR"
                            ? `${point.year}–${point.period_end_year} survey`
                            : point.granularity === "FISCAL_YEAR"
                              ? `FY ${point.year}–${String(point.period_end_year).slice(2)}`
                              : `${point.year}`}
                        </td>
                        <td>
                          {point.source_release ??
                            point.source_title ??
                            "Not specified"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {explorerSources.length > 0 && (
              <p className="missing-note">
                Sources:{" "}
                {explorerSources
                  .map(
                    (point) =>
                      `${point.source_title ?? "Source"} (${point.source_release ?? "release not specified"})`,
                  )
                  .join(" · ")}
              </p>
            )}
          </>
        )}
      </section>

      <section className="content-card stats-card" aria-labelledby="stats-heading">
        <div className="section-heading">
          <span className="eyebrow">Descriptive context</span>
          <h2 id="stats-heading">Across available records · {selectedYear}</h2>
        </div>
        <StatisticsPanel
          statistics={statistics}
          error={statisticsError}
          year={selectedYear}
        />
      </section>

      <footer className="page-footer">
        <p>
          Source observations are presented with their year, quality status,
          and provenance. Values are not adjusted or scored opaquely, and
          national comparisons cover States and Union Territories only.
        </p>
      </footer>
    </main>
  );
}

function LinkMode({
  href,
  active,
  label,
}: {
  href: string;
  active: boolean;
  label: string;
}) {
  return (
    <a
      href={href}
      className={active ? "mode-tab is-active" : "mode-tab"}
      aria-current={active ? "true" : undefined}
    >
      {label}
    </a>
  );
}
