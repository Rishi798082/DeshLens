from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from ...modules.analytics.schemas import IMRObservation, IMRPeriod, IMRStatistics
from ...modules.analytics.service import (
    AnalyticsService,
    MissingGeographiesError,
    MissingIMRValuesError,
    NoIMRObservationsError,
)
from .schemas import IMRComparisonRequest

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])


def get_analytics_service() -> AnalyticsService:
    return AnalyticsService()


AnalyticsServiceDependency = Annotated[
    AnalyticsService,
    Depends(get_analytics_service),
]
PeriodQuery = Annotated[IMRPeriod, Query()]


@router.get("/imr", response_model=list[IMRObservation])
def list_imr_observations(
    period: PeriodQuery,
    service: AnalyticsServiceDependency,
) -> list[IMRObservation]:
    return service.list_imr_observations(period)


@router.get("/imr/statistics", response_model=IMRStatistics)
def get_imr_statistics(
    period: PeriodQuery,
    service: AnalyticsServiceDependency,
) -> IMRStatistics:
    try:
        return service.calculate_statistics(period)
    except MissingIMRValuesError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/imr/years", response_model=list[int])
def list_imr_years(service: AnalyticsServiceDependency) -> list[int]:
    return service.list_imr_years()


@router.get("/imr/trend", response_model=list[IMRObservation])
def get_imr_trend(
    service: AnalyticsServiceDependency,
    geographies: str = Query(min_length=1),
    from_year: int = Query(default=2005, ge=1960, le=2100),
    to_year: int = Query(default=2024, ge=1960, le=2100),
) -> list[IMRObservation]:
    names = [name.strip() for name in geographies.split(",") if name.strip()]
    try:
        return service.get_imr_trend(names, from_year, to_year)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get(
    "/imr/{geography_name}",
    response_model=list[IMRObservation],
)
def get_imr_for_geography(
    geography_name: str,
    period: PeriodQuery,
    service: AnalyticsServiceDependency,
) -> list[IMRObservation]:
    try:
        return service.get_imr_for_geography(geography_name, period)
    except NoIMRObservationsError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.post("/imr/compare", response_model=list[IMRObservation])
def compare_imr_geographies(
    request: IMRComparisonRequest,
    service: AnalyticsServiceDependency,
) -> list[IMRObservation]:
    try:
        return service.compare_imr_geographies(
            request.geography_names,
            request.period,
        )
    except MissingGeographiesError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
