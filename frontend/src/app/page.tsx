import Link from "next/link";

import ImrChart from "@/components/analytics/ImrChart";
import {
  AnalyticsApiError,
  compareImrGeographies,
  getImrForGeography,
  getImrStatistics,
  listImrObservations,
} from "@/lib/api/analytics";
import type {
  ImrObservation,
  ImrPeriod,
  ImrStatistics,
  TimeGranularity,
} from "@/lib/api/analytics";

type PageSearchParams = Promise<{
  [key: string]: string | string[] | undefined;
}>;

type PageProps = {
  searchParams: PageSearchParams;
};

const GRANULARITIES: TimeGranularity[] = [
  "YEAR",
  "QUARTER",
  "MONTH",
  "FISCAL_YEAR",
  "MULTI_YEAR",
];

const DEFAULT_PERIOD: ImrPeriod = {
  period_start: "2024-01-01",
  period_end: "2024-12-31",
  time_granularity: "YEAR",
};

type QueryState =
  | { period: ImrPeriod; geography: string }
  | { error: string; period: ImrPeriod; geography: string };

function firstValue(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

function isDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const parsed = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(parsed.valueOf()) && parsed.toISOString().startsWith(value);
}

function readQuery(
  params: Awaited<PageSearchParams>,
): QueryState {
  const geography = firstValue(params.geography) ?? "Maharashtra";
  const period: ImrPeriod = {
    period_start: firstValue(params.period_start) ?? DEFAULT_PERIOD.period_start,
    period_end: firstValue(params.period_end) ?? DEFAULT_PERIOD.period_end,
    time_granularity:
      (firstValue(params.time_granularity) as TimeGranularity | undefined) ??
      DEFAULT_PERIOD.time_granularity,
  };

  if (!isDate(period.period_start) || !isDate(period.period_end)) {
    return {
      error: "Choose valid start and end dates.",
      period,
      geography,
    };
  }
  if (period.period_start > period.period_end) {
    return {
      error: "The period start must be on or before the period end.",
      period,
      geography,
    };
  }
  if (!GRANULARITIES.includes(period.time_granularity)) {
    return {
      error: "Choose a supported time granularity.",
      period,
      geography,
    };
  }

  return { period, geography };
}

function formatValue(value: string | null): string {
  if (value === null) return "Not reported";
  const number = Number(value);
  return Number.isFinite(number)
    ? new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(number)
    : value;
}

function periodLabel(period: ImrPeriod): string {
  return `${period.period_start} to ${period.period_end} · ${period.time_granularity}`;
}

function formatError(error: unknown): string {
  if (error instanceof AnalyticsApiError) {
    return error.status === 422
      ? `Invalid period or query: ${error.message}`
      : error.message;
  }
  return "The analytics request could not be completed. Please try again.";
}

function hasApiStatus(error: unknown, status: number): boolean {
  return error instanceof AnalyticsApiError && error.status === status;
}

function FieldError({ error }: { error: string }) {
  const isValidationError = error.startsWith("Invalid period or query:");

  return (
    <div className="notice notice-error" role="alert">
      <strong>{isValidationError ? "Invalid period or query" : "Analytics unavailable"}</strong>
      <p>
        {isValidationError
          ? error.slice("Invalid period or query: ".length)
          : error}
      </p>
    </div>
  );
}

function PrimaryReading({
  observations,
  period,
  geography,
  error,
}: {
  observations: ImrObservation[] | null;
  period: ImrPeriod;
  geography: string;
  error: string | null;
}) {
  return (
    <section className="reading-card" aria-labelledby="reading-heading">
      <div className="reading-topline">
        <span className="eyebrow">Selected state</span>
        <span className="period-chip">{period.time_granularity}</span>
      </div>
      <h2 id="reading-heading">{geography}</h2>
      <p className="period-copy">{periodLabel(period)}</p>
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
        <p className="empty-state">No observations available for this period.</p>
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
            <p>Period: {periodLabel(periodFromObservation(observation))}</p>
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

function periodFromObservation(observation: ImrObservation): ImrPeriod {
  return {
    period_start: observation.period_start,
    period_end: observation.period_end,
    time_granularity: observation.time_granularity,
  };
}

function StatisticsPanel({
  statistics,
  error,
}: {
  statistics: ImrStatistics | null;
  error: string | null;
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
        Across all observation records returned by the API for{" "}
        {periodLabel(statistics.period)};
        this is not a national-only statistic.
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
  const query = readQuery(await searchParams);

  if ("error" in query) {
    return (
      <main className="site-shell">
        <SiteHeader />
        <section className="page-intro">
          <p className="eyebrow">Healthcare · vital statistics</p>
          <h1>Infant mortality across India</h1>
        </section>
        <div className="notice notice-error" role="alert">
          <strong>Invalid period or query</strong>
          <p>{query.error}</p>
        </div>
      </main>
    );
  }

  const { geography, period } = query;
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

  const stateNames = [
    ...new Set(
      (allObservations ?? [])
        .filter((observation) => observation.geography_type === "STATE_UT")
        .map((observation) => observation.geography_name),
    ),
  ].sort((left, right) => left.localeCompare(right));

  const comparisonResult =
    allObservations && stateNames.length
      ? await Promise.allSettled([compareImrGeographies(stateNames, period)])
      : null;
  const comparisonObservations =
    comparisonResult?.[0].status === "fulfilled"
      ? comparisonResult[0].value.filter(
          (observation) => observation.geography_type === "STATE_UT",
        )
      : allObservations
        ? []
        : null;

  const selectedError =
    selectedResult.status === "rejected" &&
    !hasApiStatus(selectedResult.reason, 404)
      ? formatError(selectedResult.reason)
      : null;
  const listError =
    allResult.status === "rejected" ? formatError(allResult.reason) : null;
  const comparisonError =
    comparisonResult?.[0].status === "rejected"
      ? hasApiStatus(comparisonResult[0].reason, 404)
        ? null
        : formatError(comparisonResult[0].reason)
      : listError;
  const statisticsError =
    statisticsResult.status === "rejected"
      ? formatError(statisticsResult.reason)
      : null;
  const provenance = selectedObservations ?? [];

  return (
    <main className="site-shell">
      <SiteHeader />
      <section className="page-intro">
        <p className="eyebrow">Healthcare · vital statistics</p>
        <h1>Infant mortality across India</h1>
        <p>
          Explore reported infant mortality, compare available state and union
          territory observations, and follow each figure back to its source.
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
            <span>State or union territory</span>
            <select name="geography" defaultValue={geography}>
              {stateNames.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Period start</span>
            <input
              type="date"
              name="period_start"
              defaultValue={period.period_start}
              required
            />
          </label>
          <label>
            <span>Period end</span>
            <input
              type="date"
              name="period_end"
              defaultValue={period.period_end}
              required
            />
          </label>
          <label>
            <span>Time granularity</span>
            <select
              name="time_granularity"
              defaultValue={period.time_granularity}
            >
              {GRANULARITIES.map((granularity) => (
                <option key={granularity} value={granularity}>
                  {granularity === "MULTI_YEAR"
                    ? "Multi-year"
                    : granularity.replace("_", " ")}
                </option>
              ))}
            </select>
          </label>
        </div>
        <p className="filter-footnote">
          Period dates and granularity are matched exactly. YEAR and MULTI_YEAR
          observations are kept separate.
        </p>
      </form>

      <div className="primary-grid">
        <PrimaryReading
          observations={selectedObservations}
          period={period}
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
              this period.
            </p>
          )}
        </section>
      </div>

      <section className="content-card" aria-labelledby="comparison-heading">
        <div className="section-heading comparison-heading">
          <div>
            <span className="eyebrow">State and UT comparison</span>
            <h2 id="comparison-heading">Available observations</h2>
            <p>
              {periodLabel(period)} · lower IMR is better. Values are shown as
              reported; no ranking or score is applied.
            </p>
          </div>
          <span className="record-count">
            {comparisonObservations?.length ?? 0} records
          </span>
        </div>
        {comparisonError ? (
          <FieldError error={comparisonError} />
        ) : comparisonObservations?.length ? (
          <>
            <p className="chart-description" id="chart-context">
              Infant Mortality Rate by state or union territory for the selected
              period. Higher bars indicate higher reported rates; null values
              remain in the table without a bar.
            </p>
            <ImrChart
              observations={comparisonObservations}
              selectedGeography={geography}
            />
            <div
              className="table-scroll"
              role="region"
              aria-label="State and union territory IMR comparison table"
              tabIndex={0}
            >
              <table>
                <caption className="visually-hidden">
                  Available state and union territory Infant Mortality Rate
                  observations for {periodLabel(period)}
                </caption>
                <thead>
                  <tr>
                    <th scope="col">State / UT</th>
                    <th scope="col">IMR</th>
                    <th scope="col">Quality</th>
                    <th scope="col">Source</th>
                  </tr>
                </thead>
                <tbody>
                  {comparisonObservations.map((observation, index) => (
                    <tr
                      key={`${observation.geography_name}-${observation.source_release_version ?? observation.source_title}-${index}`}
                      className={
                        observation.geography_name === geography
                          ? "selected-row"
                          : undefined
                      }
                    >
                      <th scope="row">{observation.geography_name}</th>
                      <td>
                        {formatValue(observation.value)}
                        {observation.value !== null && (
                          <span className="table-unit"> {observation.unit}</span>
                        )}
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
          </>
        ) : (
          <p className="empty-state">
            No observations available for this period.
          </p>
        )}
      </section>

      <section className="content-card stats-card" aria-labelledby="stats-heading">
        <div className="section-heading">
          <span className="eyebrow">Descriptive context</span>
          <h2 id="stats-heading">Across available records</h2>
        </div>
        <StatisticsPanel statistics={statistics} error={statisticsError} />
      </section>

      <footer className="page-footer">
        <p>
          Source observations are presented with their period, granularity,
          quality status, and provenance. Values are not adjusted or scored.
        </p>
      </footer>
    </main>
  );
}

function SiteHeader() {
  return (
    <header className="site-header">
      <Link href="/" className="brand" aria-label="DeshLens home">
        <span className="brand-mark" aria-hidden="true">
          D
        </span>
        <span>
          <strong>DeshLens</strong>
          <small>Governance Intelligence</small>
        </span>
      </Link>
      <span className="header-topic">Population health</span>
    </header>
  );
}
