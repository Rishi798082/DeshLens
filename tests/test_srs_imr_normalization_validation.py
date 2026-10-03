from __future__ import annotations

from datetime import date
from decimal import Decimal
import unittest

from app.modules.srs_imr.normalizer import normalize_geography, normalize_observation
from app.modules.srs_imr.schemas import (
    CandidateObservation,
    NormalizedObservation,
    ObservationQualityStatus,
)
from app.modules.srs_imr.validator import validate_observation, validate_observations


class SrsImrNormalizationValidationTests(unittest.TestCase):
    def _candidate(self, **overrides: object) -> CandidateObservation:
        values: dict[str, object] = {
            "metric": "IMR",
            "geography": "Andhra Pradesh",
            "period_start": date(2024, 1, 1),
            "period_end": date(2024, 12, 31),
            "time_granularity": "YEAR",
            "value": Decimal("18"),
            "source": "SRS_STAT_2024",
        }
        values.update(overrides)
        return CandidateObservation(**values)

    def test_normal_2024_row(self) -> None:
        observation = normalize_observation(self._candidate())

        self.assertEqual(observation.geography, "Andhra Pradesh")
        self.assertIsInstance(observation.value, Decimal)
        self.assertTrue(validate_observation(observation).is_valid)

    def test_starred_2022_to_2024_row(self) -> None:
        observation = normalize_observation(
            self._candidate(
                geography="Himachal Pradesh",
                period_start=date(2022, 1, 1),
                period_end=date(2024, 12, 31),
                time_granularity="MULTI_YEAR",
            )
        )

        self.assertTrue(validate_observation(observation).is_valid)

    def test_geography_normalizations(self) -> None:
        expected = {
            "Delhi": "NCT of Delhi",
            "A & N Islands": "Andaman & Nicobar Islands",
            "Dadra & Nagar Haveli and D&D": "Dadra & Nagar Haveli and Daman & Diu",
            "Puducherry": "Puducherry",
        }

        for raw_name, canonical_name in expected.items():
            with self.subTest(raw_name=raw_name):
                self.assertEqual(normalize_geography(raw_name), canonical_name)

    def test_blank_value_is_preserved_as_missing(self) -> None:
        observation = normalize_observation(self._candidate(value=None))

        self.assertIsNone(observation.value)
        self.assertEqual(observation.quality_status, ObservationQualityStatus.MISSING)
        self.assertTrue(validate_observation(observation).is_valid)

    def test_invalid_geography(self) -> None:
        observation = normalize_observation(self._candidate(geography="Smaller States"))

        outcome = validate_observation(observation)
        self.assertFalse(outcome.is_valid)
        self.assertIn("Aggregate geography rows are not valid observations.", outcome.errors)

    def test_duplicate_observation(self) -> None:
        observation = normalize_observation(self._candidate())

        outcomes = validate_observations([observation, observation.model_copy()])

        self.assertTrue(all(not outcome.is_valid for outcome in outcomes))
        self.assertTrue(
            all(
                "Duplicate metric + geography + period_start + period_end + source observation."
                in outcome.errors
                for outcome in outcomes
            )
        )

    def test_invalid_period(self) -> None:
        observation = normalize_observation(
            self._candidate(
                period_start=date(2024, 12, 31),
                period_end=date(2024, 1, 1),
            )
        )

        outcome = validate_observation(observation)
        self.assertFalse(outcome.is_valid)
        self.assertIn("period_start must be on or before period_end.", outcome.errors)

    def test_missing_value_for_non_missing_status_is_invalid(self) -> None:
        observation = NormalizedObservation(
            **self._candidate(value=None).model_dump(),
            quality_status=ObservationQualityStatus.PROVISIONAL,
        )

        outcome = validate_observation(observation)
        self.assertFalse(outcome.is_valid)
        self.assertIn("Value is missing for a non-MISSING observation.", outcome.errors)


if __name__ == "__main__":
    unittest.main()
