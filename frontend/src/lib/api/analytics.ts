export type TimeGranularity =
  | "YEAR"
  | "QUARTER"
  | "MONTH"
  | "FISCAL_YEAR"
  | "MULTI_YEAR";

export type ImrPeriod = {
  period_start: string;
  period_end: string;
  time_granularity: TimeGranularity;
};

export type ImrObservation = {
  geography_name: string;
  geography_type: string;
  metric_name: string;
  value: string | null;
  unit: string;
  period_start: string;
  period_end: string;
  time_granularity: TimeGranularity;
  quality_status: string;
  source_title: string;
  source_url: string | null;
  source_release_version: string | null;
};

export type ImrStatistics = {
  period: ImrPeriod;
  count: number;
  minimum: string | null;
  maximum: string | null;
  mean: string | null;
  median: string | null;
};

export class AnalyticsApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "AnalyticsApiError";
  }
}

const API_BASE_URL = (
  process.env.DESHLENS_API_URL ?? "http://127.0.0.1:8000"
).replace(/\/+$/, "");

function periodQuery(period: ImrPeriod): string {
  return new URLSearchParams({
    period_start: period.period_start,
    period_end: period.period_end,
    time_granularity: period.time_granularity,
  }).toString();
}

async function requestJson<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      cache: "no-store",
      headers: {
        Accept: "application/json",
        ...init?.headers,
      },
    });
  } catch {
    throw new AnalyticsApiError(
      "The analytics service could not be reached. Check that the API is running.",
      503,
    );
  }

  if (!response.ok) {
    let detail = `Analytics request failed (${response.status}).`;
    try {
      const body: unknown = await response.json();
      if (
        typeof body === "object" &&
        body !== null &&
        "detail" in body &&
        typeof body.detail === "string"
      ) {
        detail = body.detail;
      }
    } catch {
      // Keep the status-based message if the API response is not JSON.
    }
    throw new AnalyticsApiError(detail, response.status);
  }

  return (await response.json()) as T;
}

export function listImrObservations(
  period: ImrPeriod,
): Promise<ImrObservation[]> {
  return requestJson(`/api/v1/analytics/imr?${periodQuery(period)}`);
}

export function getImrForGeography(
  geographyName: string,
  period: ImrPeriod,
): Promise<ImrObservation[]> {
  return requestJson(
    `/api/v1/analytics/imr/${encodeURIComponent(geographyName)}?${periodQuery(period)}`,
  );
}

export function compareImrGeographies(
  geographyNames: string[],
  period: ImrPeriod,
): Promise<ImrObservation[]> {
  return requestJson("/api/v1/analytics/imr/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      geography_names: geographyNames,
      ...period,
    }),
  });
}

export function getImrStatistics(period: ImrPeriod): Promise<ImrStatistics> {
  return requestJson(`/api/v1/analytics/imr/statistics?${periodQuery(period)}`);
}

export function getImrYears(): Promise<number[]> {
  return requestJson("/api/v1/analytics/imr/years");
}

export function getImrTrend(
  geographies: string[],
  fromYear: number,
  toYear: number,
): Promise<ImrObservation[]> {
  const params = new URLSearchParams({
    geographies: geographies.join(","),
    from_year: String(fromYear),
    to_year: String(toYear),
  });
  return requestJson(`/api/v1/analytics/imr/trend?${params.toString()}`);
}
