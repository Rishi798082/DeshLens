from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from ...modules.global_indicators.schemas import (
    CountryInfo,
    DomainSummary,
    IndicatorInfo,
    IndicatorSeries,
    ScoreHistoryResponse,
    ScoresResponse,
)
from ...modules.global_indicators.service import GlobalService

router = APIRouter(prefix="/api/v1/global", tags=["global"])


def get_global_service() -> GlobalService:
    return GlobalService()


GlobalServiceDependency = Annotated[GlobalService, Depends(get_global_service)]


def _parse_countries(countries: str | None) -> list[str] | None:
    if not countries:
        return None
    codes = [c.strip().upper() for c in countries.split(",") if c.strip()]
    return codes or None


@router.get("/domains", response_model=list[DomainSummary])
def list_domains(service: GlobalServiceDependency) -> list[DomainSummary]:
    return service.list_domains()


@router.get("/indicators", response_model=list[IndicatorInfo])
def list_indicators(
    service: GlobalServiceDependency,
    domain_name: str | None = Query(default=None),
) -> list[IndicatorInfo]:
    return service.list_indicators(domain_name)


@router.get("/countries", response_model=list[CountryInfo])
def list_countries(service: GlobalServiceDependency) -> list[CountryInfo]:
    return service.list_countries()


@router.get("/series", response_model=IndicatorSeries)
def get_indicator_series(
    service: GlobalServiceDependency,
    code: str = Query(min_length=1),
    from_year: int = Query(default=2005, ge=1960, le=2100),
    to_year: int = Query(default=2024, ge=1960, le=2100),
    countries: str | None = Query(default=None),
) -> IndicatorSeries:
    if from_year > to_year:
        raise HTTPException(
            status_code=422, detail="from_year must be on or before to_year."
        )
    try:
        return service.get_series(
            code, _parse_countries(countries), from_year, to_year
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.get("/scores", response_model=ScoresResponse)
def get_scores(
    service: GlobalServiceDependency,
    year: int = Query(default=2024, ge=1960, le=2100),
    countries: str | None = Query(default=None),
) -> ScoresResponse:
    return service.get_scores(year, _parse_countries(countries))


@router.get("/scores/history", response_model=ScoreHistoryResponse)
def get_score_history(
    service: GlobalServiceDependency,
    domain: str = Query(default="Overall"),
    from_year: int = Query(default=2005, ge=1960, le=2100),
    to_year: int = Query(default=2024, ge=1960, le=2100),
    countries: str | None = Query(default=None),
) -> ScoreHistoryResponse:
    if from_year > to_year:
        raise HTTPException(
            status_code=422, detail="from_year must be on or before to_year."
        )
    if to_year - from_year > 19:
        raise HTTPException(
            status_code=422,
            detail="Historical range is limited to 20 years.",
        )
    try:
        return service.get_score_history(
            domain, _parse_countries(countries), from_year, to_year
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
