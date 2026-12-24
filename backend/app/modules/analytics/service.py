from __future__ import annotations

from decimal import Decimal
from statistics import median

from .repository import AnalyticsRepository
from .schemas import IMRObservation, IMRPeriod, IMRStatistics


class NoIMRObservationsError(LookupError):
    """Raised when a geography has no IMR records for the requested period."""


class MissingGeographiesError(LookupError):
    """Raised when a comparison geography has no IMR record for the period."""

    def __init__(self, geography_names: list[str]) -> None:
        self.geography_names = geography_names
        super().__init__(
            "No IMR observations for requested geographies: "
            + ", ".join(geography_names)
        )


class MissingIMRValuesError(ValueError):
    """Raised when descriptive statistics include null-valued observations."""


class AnalyticsService:
    """Deterministic IMR query and descriptive-statistics operations."""

    def __init__(self, repository: AnalyticsRepository | None = None) -> None:
        self.repository = repository or AnalyticsRepository()

    def list_imr_observations(self, period: IMRPeriod) -> list[IMRObservation]:
        return self.repository.list_imr_observations(period)

    def get_imr_for_geography(
        self,
        geography_name: str,
        period: IMRPeriod,
    ) -> list[IMRObservation]:
        observations = self.repository.get_imr_for_geography(geography_name, period)
        if not observations:
            raise NoIMRObservationsError(
                f"No IMR observations for {geography_name!r} in the requested period."
            )
        return observations

    def compare_imr_geographies(
        self,
        geography_names: list[str],
        period: IMRPeriod,
    ) -> list[IMRObservation]:
        if not geography_names:
            raise ValueError("At least one geography is required for comparison.")

        observations = self.repository.compare_imr_geographies(geography_names, period)
        found_names = {observation.geography_name for observation in observations}
        missing_names = sorted(set(geography_names) - found_names)
        if missing_names:
            raise MissingGeographiesError(missing_names)
        return observations

    def list_imr_years(self) -> list[int]:
        return self.repository.list_imr_years()

    def get_imr_trend(
        self,
        geography_names: list[str],
        from_year: int,
        to_year: int,
    ) -> list[IMRObservation]:
        if not geography_names:
            raise ValueError("At least one geography is required for a trend.")
        if from_year > to_year:
            raise ValueError("from_year must be on or before to_year.")
        return self.repository.list_imr_trend(geography_names, from_year, to_year)

    def calculate_statistics(self, period: IMRPeriod) -> IMRStatistics:
        observations = self.repository.list_imr_observations(period)
        if not observations:
            return IMRStatistics(
                period=period,
                count=0,
                minimum=None,
                maximum=None,
                mean=None,
                median=None,
            )

        numeric_values: list[Decimal] = []
        for observation in observations:
            if observation.value is None:
                raise MissingIMRValuesError(
                    "Statistics require non-null values for every observation in the period."
                )
            numeric_values.append(observation.value)

        count = len(numeric_values)
        return IMRStatistics(
            period=period,
            count=count,
            minimum=min(numeric_values),
            maximum=max(numeric_values),
            mean=sum(numeric_values, Decimal(0)) / Decimal(count),
            median=median(numeric_values),
        )
