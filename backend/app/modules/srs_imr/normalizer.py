from __future__ import annotations

from datetime import date

from .schemas import CandidateObservation, NormalizedObservation
from .schemas import ObservationQualityStatus


GEOGRAPHY_NORMALIZATIONS = {
    "Delhi": "NCT of Delhi",
    "A & N Islands": "Andaman & Nicobar Islands",
    "Dadra & Nagar Haveli and D&D": "Dadra & Nagar Haveli and Daman & Diu",
    "Puducherry": "Puducherry",
}

CANONICAL_STATE_UT_NAMES = frozenset(
    {
        "Andaman & Nicobar Islands",
        "Andhra Pradesh",
        "Arunachal Pradesh",
        "Assam",
        "Bihar",
        "Chandigarh",
        "Chhattisgarh",
        "Dadra & Nagar Haveli",
        "Dadra & Nagar Haveli and Daman & Diu",
        "Daman & Diu",
        "Goa",
        "Gujarat",
        "Haryana",
        "Himachal Pradesh",
        "Jammu & Kashmir",
        "Jharkhand",
        "Karnataka",
        "Kerala",
        "Ladakh",
        "Lakshadweep",
        "Madhya Pradesh",
        "Maharashtra",
        "Manipur",
        "Meghalaya",
        "Mizoram",
        "NCT of Delhi",
        "Nagaland",
        "Odisha",
        "Puducherry",
        "Punjab",
        "Rajasthan",
        "Sikkim",
        "Tamil Nadu",
        "Telangana",
        "Tripura",
        "Uttar Pradesh",
        "Uttarakhand",
        "West Bengal",
    }
)

_ALLOWED_TIME_GRANULARITIES = frozenset(
    {"YEAR", "QUARTER", "MONTH", "FISCAL_YEAR", "MULTI_YEAR"}
)


def normalize_geography(raw_geography: str) -> str:
    cleaned = raw_geography.strip()
    return GEOGRAPHY_NORMALIZATIONS.get(cleaned, cleaned)


def normalize_time_period(
    raw_period_start: date,
    raw_period_end: date,
    raw_time_granularity: str,
) -> tuple[date, date, str]:
    return raw_period_start, raw_period_end, raw_time_granularity.strip().upper()


def normalize_observation(candidate: CandidateObservation) -> NormalizedObservation:
    period_start, period_end, time_granularity = normalize_time_period(
        candidate.period_start,
        candidate.period_end,
        candidate.time_granularity,
    )
    quality_status = (
        ObservationQualityStatus.MISSING
        if candidate.value is None
        else ObservationQualityStatus.PROVISIONAL
    )
    return NormalizedObservation(
        metric=candidate.metric,
        geography=normalize_geography(candidate.geography),
        period_start=period_start,
        period_end=period_end,
        time_granularity=time_granularity,
        value=candidate.value,
        source=candidate.source,
        quality_status=quality_status,
        notes=candidate.notes,
    )
