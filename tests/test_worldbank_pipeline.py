from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from unittest import TestCase

from pipelines.worldbank.catalogue import load_catalogue
from pipelines.worldbank.client import (
    parse_country_payload,
    parse_indicator_payload,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


class WorldBankPayloadParsingTest(TestCase):
    def test_parse_indicator_payload_skips_missing_values(self) -> None:
        payload = [
            {"page": 1, "pages": 1, "total": 3},
            [
                {
                    "indicator": {"id": "NY.GDP.PCAP.CD"},
                    "country": {"id": "IN", "value": "India"},
                    "countryiso3code": "IND",
                    "date": "2024",
                    "value": 2591.28,
                },
                {
                    "indicator": {"id": "NY.GDP.PCAP.CD"},
                    "country": {"id": "IN", "value": "India"},
                    "countryiso3code": "IND",
                    "date": "2023",
                    "value": None,
                },
                {
                    "indicator": {"id": "NY.GDP.PCAP.CD"},
                    "country": {"id": "CN", "value": "China"},
                    "countryiso3code": "CHN",
                    "date": "2024",
                    "value": 13293.12,
                },
            ],
        ]

        observations = parse_indicator_payload(payload)

        self.assertEqual(
            observations,
            [
                observations[0],
                observations[1],
            ],
        )
        self.assertEqual([obs.country_code for obs in observations], ["IND", "CHN"])
        self.assertEqual(observations[0].value, Decimal("2591.28"))
        self.assertEqual(observations[0].year, 2024)

    def test_parse_country_payload_keeps_only_real_economies(self) -> None:
        payload = [
            {"page": 1, "pages": 1},
            [
                {"name": "India", "iso3code": "IND", "capitalCity": "New Delhi"},
                {"name": "World", "iso3code": "WLD", "capitalCity": ""},
                {"name": "France", "iso3code": "FRA", "capitalCity": "Paris"},
            ],
        ]

        self.assertEqual(
            parse_country_payload(payload),
            [("IND", "India"), ("FRA", "France")],
        )

    def test_parse_indicator_payload_handles_empty_page(self) -> None:
        self.assertEqual(parse_indicator_payload([{"total": 0}, None]), [])


class CatalogueTest(TestCase):
    def test_catalogue_loads_full_spreadsheet(self) -> None:
        rows = load_catalogue(
            REPO_ROOT / "data" / "catalogue" / "global_kpi_catalogue.csv"
        )

        self.assertEqual(len(rows), 139)
        self.assertEqual(len({row.domain for row in rows}), 14)
        self.assertGreaterEqual(sum(1 for row in rows if row.wb_code), 90)
        self.assertTrue(
            all(
                row.direction
                in {"HIGHER_IS_BETTER", "LOWER_IS_BETTER", "NEUTRAL"}
                for row in rows
            )
        )
