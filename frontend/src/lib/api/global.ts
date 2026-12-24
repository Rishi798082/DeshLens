export type DomainSummary = {
  name: string;
  description: string;
  indicator_count: number;
  mapped_indicator_count: number;
};

export type IndicatorInfo = {
  domain_name: string;
  name: string;
  unit: string;
  direction: string;
  external_code: string | null;
  external_source: string | null;
  definition: string;
};

export type CountryInfo = {
  name: string;
  code: string | null;
};

export type SeriesPoint = {
  country_code: string;
  country_name: string;
  year: number;
  value: string;
};

export type IndicatorSeries = {
  code: string;
  name: string | null;
  unit: string | null;
  points: SeriesPoint[];
};

export type DomainScore = {
  domain_name: string;
  score: string | null;
  indicators_used: number;
  indicators_with_direction: number;
};

export type CountryScores = {
  country_code: string;
  country_name: string;
  year: number;
  domain_scores: DomainScore[];
  overall_score: string | null;
  weighted_coverage: string;
  latest_year: number | null;
};

export type ScoresResponse = {
  year: number;
  weights: Record<string, string>;
  methodology: string;
  countries: CountryScores[];
};

export class GlobalApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "GlobalApiError";
  }
}

const API_BASE_URL = (
  process.env.DESHLENS_API_URL ?? "http://127.0.0.1:8000"
).replace(/\/+$/, "");

async function requestJson<T>(path: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      cache: "no-store",
      headers: { Accept: "application/json" },
    });
  } catch {
    throw new GlobalApiError(
      "The analytics service could not be reached. Check that the API is running.",
      503,
    );
  }

  if (!response.ok) {
    let detail = `Global request failed (${response.status}).`;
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
    throw new GlobalApiError(detail, response.status);
  }

  return (await response.json()) as T;
}

export function listGlobalDomains(): Promise<DomainSummary[]> {
  return requestJson("/api/v1/global/domains");
}

export function listGlobalIndicators(): Promise<IndicatorInfo[]> {
  return requestJson("/api/v1/global/indicators");
}

export function listGlobalCountries(): Promise<CountryInfo[]> {
  return requestJson("/api/v1/global/countries");
}

export function getIndicatorSeries(
  code: string,
  options: {
    fromYear?: number;
    toYear?: number;
    countries?: string[];
  } = {},
): Promise<IndicatorSeries> {
  const params = new URLSearchParams({
    code,
    from_year: String(options.fromYear ?? 2005),
    to_year: String(options.toYear ?? 2024),
  });
  if (options.countries?.length) {
    params.set("countries", options.countries.join(","));
  }
  return requestJson(`/api/v1/global/series?${params.toString()}`);
}

export function getScoreHistory(
  domain: string,
  options: {
    fromYear?: number;
    toYear?: number;
    countries?: string[];
  } = {},
): Promise<ScoreHistoryResponse> {
  const params = new URLSearchParams({
    domain,
    from_year: String(options.fromYear ?? 2005),
    to_year: String(options.toYear ?? 2024),
  });
  if (options.countries?.length) {
    params.set("countries", options.countries.join(","));
  }
  return requestJson(`/api/v1/global/scores/history?${params.toString()}`);
}

export function getGlobalScores(
  year: number,
  countries?: string[],
): Promise<ScoresResponse> {
  const params = new URLSearchParams({ year: String(year) });
  if (countries?.length) {
    params.set("countries", countries.join(","));
  }
  return requestJson(`/api/v1/global/scores?${params.toString()}`);
}

export type ScoreHistoryPoint = {
  year: number;
  score: string | null;
  coverage: string;
};

export type CountryScoreHistory = {
  country_code: string;
  country_name: string;
  points: ScoreHistoryPoint[];
};

export type ScoreHistoryResponse = {
  domain: string;
  from_year: number;
  to_year: number;
  countries: CountryScoreHistory[];
  methodology: string;
};
