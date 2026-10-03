from __future__ import annotations

from decimal import Decimal

from .normalizer import CANONICAL_STATE_UT_NAMES
from .schemas import (
    NormalizedObservation,
    ObservationQualityStatus,
    PipelineValidationStatus,
    ValidationOutcome,
)


_ALLOWED_TIME_GRANULARITIES = frozenset(
    {"YEAR", "QUARTER", "MONTH", "FISCAL_YEAR", "MULTI_YEAR"}
)
_IMR_METRIC_IDENTIFIERS = frozenset({"IMR", "infant_mortality_rate"})
_AGGREGATE_GEOGRAPHIES = frozenset({"Smaller States", "Union Territories"})


def _map_quality_status(errors: list[str], warnings: list[str]) -> ObservationQualityStatus:
    if errors:
        if any("missing" in error.lower() for error in errors):
            return ObservationQualityStatus.MISSING
        return ObservationQualityStatus.REJECTED
    if warnings:
        return ObservationQualityStatus.PROVISIONAL
    return ObservationQualityStatus.VALIDATED


def validate_observation(observation: NormalizedObservation) -> ValidationOutcome:
    errors: list[str] = []
    warnings: list[str] = []

    if observation.metric not in _IMR_METRIC_IDENTIFIERS:
        errors.append("Metric must be Infant Mortality Rate (IMR).")
    if not observation.geography:
        errors.append("Geography is missing.")
    elif observation.geography in _AGGREGATE_GEOGRAPHIES:
        errors.append("Aggregate geography rows are not valid observations.")
    elif observation.geography != "India" and observation.geography not in CANONICAL_STATE_UT_NAMES:
        errors.append("Geography must be India or a canonical STATE_UT name.")
    if observation.period_start > observation.period_end:
        errors.append("period_start must be on or before period_end.")
    if observation.time_granularity not in _ALLOWED_TIME_GRANULARITIES:
        errors.append("time_granularity must be an approved database value.")
    if observation.time_granularity == "YEAR" and (
        observation.period_start != observation.period_start.replace(year=2024)
        or observation.period_end != observation.period_end.replace(year=2024)
        or observation.period_start.month != 1
        or observation.period_start.day != 1
        or observation.period_end.month != 12
        or observation.period_end.day != 31
    ):
        errors.append("YEAR observations for SRS 2024 must represent 2024-01-01 to 2024-12-31.")
    if observation.time_granularity == "MULTI_YEAR" and (
        observation.period_start.isoformat() != "2022-01-01"
        or observation.period_end.isoformat() != "2024-12-31"
    ):
        errors.append(
            "MULTI_YEAR observations for SRS 2024 must represent 2022-01-01 to 2024-12-31."
        )
    if observation.value is None:
        if observation.quality_status != ObservationQualityStatus.MISSING:
            errors.append("Value is missing for a non-MISSING observation.")
    else:
        if not isinstance(observation.value, Decimal):
            errors.append("Observation value must be a Decimal.")
        elif observation.value <= 0:
            errors.append("Observation value must be greater than zero.")
        if observation.quality_status == ObservationQualityStatus.MISSING:
            errors.append("MISSING observations must not contain a value.")

    if not errors and observation.quality_status == ObservationQualityStatus.PROVISIONAL:
        warnings.append("Observation has not yet been fully reviewed.")

    quality_status = _map_quality_status(errors, warnings)
    pipeline_status = PipelineValidationStatus.VALID
    if errors:
        pipeline_status = PipelineValidationStatus.INVALID
    elif warnings:
        pipeline_status = PipelineValidationStatus.REVIEW_REQUIRED

    return ValidationOutcome(
        is_valid=not errors,
        pipeline_status=pipeline_status,
        quality_status=quality_status,
        errors=errors,
        warnings=warnings,
    )


def validate_observations(observations: list[NormalizedObservation]) -> list[ValidationOutcome]:
    outcomes = [validate_observation(observation) for observation in observations]
    indexes_by_key: dict[tuple[object, ...], list[int]] = {}
    for index, observation in enumerate(observations):
        key = (
            observation.metric,
            observation.geography,
            observation.period_start,
            observation.period_end,
            observation.source,
        )
        indexes_by_key.setdefault(key, []).append(index)

    for duplicate_indexes in indexes_by_key.values():
        if len(duplicate_indexes) < 2:
            continue
        for index in duplicate_indexes:
            outcome = outcomes[index]
            outcome.errors.append(
                "Duplicate metric + geography + period_start + period_end + source observation."
            )
            outcome.is_valid = False
            outcome.pipeline_status = PipelineValidationStatus.INVALID
            outcome.quality_status = ObservationQualityStatus.REJECTED

    return outcomes
