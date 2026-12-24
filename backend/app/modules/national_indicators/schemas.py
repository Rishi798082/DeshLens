from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel


class NationalDomainSummary(BaseModel):
    name: str
    description: str
    indicator_count: int
    available_indicator_count: int


class NationalIndicatorInfo(BaseModel):
    domain_name: str
    name: str
    unit: str
    direction: str
    definition: str
    has_data: bool


class StateInfo(BaseModel):
    name: str
    code: str | None


class NationalSeriesPoint(BaseModel):
    state_name: str
    year: int
    period_end_year: int
    granularity: str
    value: Decimal
    quality: str
    source_title: str | None = None
    source_release: str | None = None


class NationalIndicatorSeries(BaseModel):
    domain: str
    name: str
    unit: str
    direction: str
    points: list[NationalSeriesPoint]


class NationalDomainScore(BaseModel):
    domain_name: str
    score: Decimal | None
    indicators_used: int
    indicators_with_direction: int
    latest_year: int | None = None


class StateScores(BaseModel):
    state_name: str
    year: int
    domain_scores: list[NationalDomainScore]
    overall_score: Decimal | None
    weighted_coverage: Decimal
    latest_year: int | None = None


class NationalScoresResponse(BaseModel):
    year: int
    weights: dict[str, Decimal]
    methodology: str
    states: list[StateScores]


class NationalScoreHistoryPoint(BaseModel):
    year: int
    score: Decimal | None
    coverage: Decimal


class StateScoreHistory(BaseModel):
    state_name: str
    points: list[NationalScoreHistoryPoint]


class NationalScoreHistoryResponse(BaseModel):
    domain: str
    from_year: int
    to_year: int
    states: list[StateScoreHistory]
    methodology: str
