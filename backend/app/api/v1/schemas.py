from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ...modules.analytics.schemas import IMRPeriod

TimeGranularity = Literal["YEAR", "QUARTER", "MONTH", "FISCAL_YEAR", "MULTI_YEAR"]


class IMRComparisonRequest(BaseModel):
    geography_names: list[str] = Field(min_length=1)
    period_start: date
    period_end: date
    time_granularity: TimeGranularity

    @model_validator(mode="after")
    def validate_period_order(self) -> IMRComparisonRequest:
        if self.period_start > self.period_end:
            raise ValueError("period_start must be on or before period_end.")
        return self

    @property
    def period(self) -> IMRPeriod:
        return IMRPeriod(
            period_start=self.period_start,
            period_end=self.period_end,
            time_granularity=self.time_granularity,
        )
