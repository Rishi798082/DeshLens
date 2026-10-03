from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

MetricName = Literal["IMR", "infant_mortality_rate"]


class ObservationQualityStatus(str, Enum):
    VALIDATED = "VALIDATED"
    PROVISIONAL = "PROVISIONAL"
    REVISED = "REVISED"
    MISSING = "MISSING"
    REJECTED = "REJECTED"


class PipelineValidationStatus(str, Enum):
    VALID = "valid"
    REVIEW_REQUIRED = "review_required"
    INVALID = "invalid"


class SourceDocument(BaseModel):
    document_title: str
    source_url: str | None = None
    release_version: str | None = None
    publication_date: date | None = None
    fetch_status: str = "pending"
    notes: str | None = None


class CandidateObservation(BaseModel):
    metric: MetricName = "IMR"
    geography: str
    period_start: date
    period_end: date
    time_granularity: str
    value: Decimal | None
    source: str
    notes: str | None = None


class InternalObservation(BaseModel):
    metric: MetricName = "IMR"
    geography: str
    period_start: date
    period_end: date
    time_granularity: str
    value: Decimal | None
    source: str
    quality_status: ObservationQualityStatus = ObservationQualityStatus.PROVISIONAL
    notes: str | None = None


class NormalizedObservation(BaseModel):
    metric: MetricName = "IMR"
    geography: str
    period_start: date
    period_end: date
    time_granularity: str
    value: Decimal | None
    source: str
    quality_status: ObservationQualityStatus = ObservationQualityStatus.PROVISIONAL
    notes: str | None = None


class ValidationOutcome(BaseModel):
    is_valid: bool
    pipeline_status: PipelineValidationStatus = PipelineValidationStatus.REVIEW_REQUIRED
    quality_status: ObservationQualityStatus = ObservationQualityStatus.PROVISIONAL
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
