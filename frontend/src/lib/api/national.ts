export type NationalDomainSummary = {
  name: string;
  description: string;
  indicator_count: number;
  available_indicator_count: number;
};

export type NationalIndicatorInfo = {
  domain_name: string;
  name: string;
  unit: string;
  direction: string;
  definition: string;
  has_data: boolean;
};

export type StateInfo = {
  name: string;
  code: string | null;
};

export type NationalSeriesPoint = {
  state_name: string;
  year: number;
  period_end_year: number;
  granularity: string;
  value: string;
  quality: string;
  source_title: string | null;
  source_release: string | null;
};

export type NationalIndicatorSeries = {
  domain: string;
  name: string;
  unit: string;
  direction: string;
  points: NationalSeriesPoint[];
};

export type NationalDomainScore = {
  domain_name: string;
  score: string | null;
  indicators_used: number;
  indicators_with_direction: number;
  latest_year: number | null;
};

export type StateScores = {
  state_name: string;
  year: number;
  domain_scores: NationalDomainScore[];
  overall_score: string | null;
  weighted_coverage: string;
  latest_year: number | null;
};

export type NationalScoresResponse = {
  year: number;
  weights: Record<string, string>;
  methodology: string;
  states: StateScores[];
};

export type NationalScoreHistoryPoint = {
  year: number;
  score: string | null;
  coverage: string;
};

export type StateScoreHistory = {
  state_name: string;
  points: NationalScoreHistoryPoint[];
};

export type NationalScoreHistoryResponse = {
  domain: string;
  from_year: number;
  to_year: number;
  states: StateScoreHistory[];
  methodology: string;
};

export class NationalApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "NationalApiError";
  }
}

const API_BASE_URL = (
  process.env.DESHLENS_API_URL ?? "http://127.0.0.1:8000"
).replace(/\/$/, "");

async function getJson<T>(path: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      cache: "no-store",
      headers: { Accept: "application/json" },
    });
  } catch {
    throw new NationalApiError("National API is unreachable.", 0);
  }
  if (!response.ok) {
    throw new NationalApiError(
      `National API request failed (${response.status}).`,
      response.status,
    );
  }
  return (await response.json()) as T;
}

export function listNationalDomains(): Promise<NationalDomainSummary[]> {
  return getJson<NationalDomainSummary[]>("/api/v1/national/domains");
}

export function listNationalIndicators(
  domainName?: string,
): Promise<NationalIndicatorInfo[]> {
  const query = domainName
    ? `?domain_name=${encodeURIComponent(domainName)}`
    : "";
  return getJson<NationalIndicatorInfo[]>(`/api/v1/national/indicators${query}`);
}

export function listNationalStates(): Promise<StateInfo[]> {
  return getJson<StateInfo[]>("/api/v1/national/states");
}

export function getNationalSeries(params: {
  domain: string;
  metric: string;
  states?: string[];
  fromYear: number;
  toYear: number;
}): Promise<NationalIndicatorSeries> {
  const query = new URLSearchParams({
    domain: params.domain,
    metric: params.metric,
    from_year: String(params.fromYear),
    to_year: String(params.toYear),
  });
  if (params.states?.length) {
    query.set("states", params.states.join(","));
  }
  return getJson<NationalIndicatorSeries>(
    `/api/v1/national/series?${query.toString()}`,
  );
}

export function getNationalScores(params: {
  year: number;
  states?: string[];
}): Promise<NationalScoresResponse> {
  const query = new URLSearchParams({ year: String(params.year) });
  if (params.states?.length) {
    query.set("states", params.states.join(","));
  }
  return getJson<NationalScoresResponse>(
    `/api/v1/national/scores?${query.toString()}`,
  );
}

export function getNationalScoreHistory(params: {
  domain: string;
  states?: string[];
  fromYear: number;
  toYear: number;
}): Promise<NationalScoreHistoryResponse> {
  const query = new URLSearchParams({
    domain: params.domain,
    from_year: String(params.fromYear),
    to_year: String(params.toYear),
  });
  if (params.states?.length) {
    query.set("states", params.states.join(","));
  }
  return getJson<NationalScoreHistoryResponse>(
    `/api/v1/national/scores/history?${query.toString()}`,
  );
}
