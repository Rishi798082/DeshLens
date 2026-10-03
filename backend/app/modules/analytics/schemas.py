from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, model_validator

TimeGranularity = Literal["YEAR", "QUARTER", "MONTH", "FISCAL_YEAR", "MULTI_YEAR"]


class IMRPeriod(BaseModel):
    period_start: date
    period_end: date
    time_granularity: TimeGranularity

    @model_validator(mode="after")
    def validate_period_order(self) -> IMRPeriod:
        if self.period_start > self.period_end:
            raise ValueError("period_start must be on or before period_end.")
        return self


class IMRObservation(BaseModel):
    geography_name: str
    geography_type: str
    metric_name: str
    value: Decimal | None
    unit: str
    period_start: date
    period_end: date
    time_granularity: TimeGranularity
    quality_status: str
    source_title: str
    source_url: str | None
    source_release_version: str | None


class IMRStatistics(BaseModel):
    period: IMRPeriod
    count: int
    minimum: Decimal | None
    maximum: Decimal | None
    mean: Decimal | None
    median: Decimal | None
