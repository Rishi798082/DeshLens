from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel


class DomainSummary(BaseModel):
    name: str
    description: str
    indicator_count: int
    mapped_indicator_count: int


class IndicatorInfo(BaseModel):
    domain_name: str
    name: str
    unit: str
    direction: str
    external_code: str | None
    external_source: str | None
    definition: str


class CountryInfo(BaseModel):
    name: str
    code: str | None


class SeriesPoint(BaseModel):
    country_code: str
    country_name: str
    year: int
    value: Decimal


class IndicatorSeries(BaseModel):
    code: str
    name: str | None
    unit: str | None
    points: list[SeriesPoint]


class DomainScore(BaseModel):
    domain_name: str
    score: Decimal | None
    indicators_used: int
    indicators_with_direction: int


class CountryScores(BaseModel):
    country_code: str
    country_name: str
    year: int
    domain_scores: list[DomainScore]
    overall_score: Decimal | None
    weighted_coverage: Decimal


class ScoresResponse(BaseModel):
    year: int
    weights: dict[str, Decimal]
    methodology: str
    countries: list[CountryScores]
