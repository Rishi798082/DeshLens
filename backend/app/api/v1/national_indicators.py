from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from ...modules.national_indicators.schemas import (
    NationalDomainSummary,
    NationalIndicatorInfo,
    NationalIndicatorSeries,
    NationalScoreHistoryResponse,
    NationalScoresResponse,
    StateInfo,
)
from ...modules.national_indicators.service import NationalService

router = APIRouter(prefix="/api/v1/national", tags=["national"])


def get_national_service() -> NationalService:
    return NationalService()


NationalServiceDependency = Annotated[NationalService, Depends(get_national_service)]


def _parse_states(states: str | None) -> list[str] | None:
    if not states:
        return None
    names = [s.strip() for s in states.split(",") if s.strip()]
    return names or None


@router.get("/domains", response_model=list[NationalDomainSummary])
def list_domains(
    service: NationalServiceDependency,
) -> list[NationalDomainSummary]:
    return service.list_domains()


@router.get("/indicators", response_model=list[NationalIndicatorInfo])
def list_indicators(
    service: NationalServiceDependency,
    domain_name: str | None = Query(default=None),
) -> list[NationalIndicatorInfo]:
    return service.list_indicators(domain_name)


@router.get("/states", response_model=list[StateInfo])
def list_states(service: NationalServiceDependency) -> list[StateInfo]:
    return service.list_states()


@router.get("/series", response_model=NationalIndicatorSeries)
def get_indicator_series(
    service: NationalServiceDependency,
    domain: str = Query(min_length=1),
    metric: str = Query(min_length=1),
    from_year: int = Query(default=2005, ge=1960, le=2100),
    to_year: int = Query(default=2024, ge=1960, le=2100),
    states: str | None = Query(default=None),
) -> NationalIndicatorSeries:
    if from_year > to_year:
        raise HTTPException(
            status_code=422, detail="from_year must be on or before to_year."
        )
    try:
        return service.get_series(
            domain, metric, _parse_states(states), from_year, to_year
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.get("/scores", response_model=NationalScoresResponse)
def get_scores(
    service: NationalServiceDependency,
    year: int = Query(default=2024, ge=1960, le=2100),
    states: str | None = Query(default=None),
) -> NationalScoresResponse:
    return service.get_scores(year, _parse_states(states))


@router.get("/scores/history", response_model=NationalScoreHistoryResponse)
def get_score_history(
    service: NationalServiceDependency,
    domain: str = Query(default="Overall"),
    from_year: int = Query(default=2005, ge=1960, le=2100),
    to_year: int = Query(default=2024, ge=1960, le=2100),
    states: str | None = Query(default=None),
) -> NationalScoreHistoryResponse:
    if from_year > to_year:
        raise HTTPException(
            status_code=422, detail="from_year must be on or before to_year."
        )
    if to_year - from_year > 19:
        raise HTTPException(
            status_code=422, detail="Historical range is limited to 20 years."
        )
    try:
        return service.get_score_history(
            domain, _parse_states(states), from_year, to_year
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
