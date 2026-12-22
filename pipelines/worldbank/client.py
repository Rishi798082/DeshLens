"""World Bank API v2 client (WDI source 2, WGI source 57) with pure parsers."""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

DEFAULT_API_BASE = "https://api.worldbank.org/v2"
USER_AGENT = "DeshLens/0.1 (worldbank-pipeline)"


@dataclass(frozen=True, slots=True)
class IndicatorObservation:
    country_code: str
    country_name: str
    year: int
    value: Decimal


def _get_json(url: str, timeout: float = 120.0) -> Any:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def parse_country_payload(payload: Any) -> list[tuple[str, str]]:
    """Extract real economies (ISO3, name) from a /country payload page.

    Aggregates/regions (WLD, EUU, ...) have no capital city in the World Bank
    country metadata, which is how they are filtered out here.
    """
    rows = payload[1] if isinstance(payload, list) and len(payload) > 1 else None
    countries: list[tuple[str, str]] = []
    for row in rows or []:
        iso3 = (row.get("iso3code") or "").strip()
        name = (row.get("name") or "").strip()
        if len(iso3) == 3 and iso3.isalpha() and name and row.get("capitalCity"):
            countries.append((iso3, name))
    return countries


def parse_indicator_payload(payload: Any) -> list[IndicatorObservation]:
    """Normalise one /indicator payload page into observations (pure, testable)."""
    rows = payload[1] if isinstance(payload, list) and len(payload) > 1 else None
    observations: list[IndicatorObservation] = []
    for row in rows or []:
        value = row.get("value")
        iso3 = (row.get("countryiso3code") or "").strip()
        if value is None or len(iso3) != 3:
            continue
        observations.append(
            IndicatorObservation(
                country_code=iso3,
                country_name=(row.get("country") or {}).get("value", iso3),
                year=int(row["date"]),
                value=Decimal(str(value)),
            )
        )
    return observations


class WorldBankClient:
    def __init__(self, api_base: str | None = None) -> None:
        self.api_base = (
            api_base or os.environ.get("WORLD_BANK_API_BASE") or DEFAULT_API_BASE
        ).rstrip("/")

    def fetch_countries(self) -> list[tuple[str, str]]:
        countries: list[tuple[str, str]] = []
        page = 1
        while True:
            url = f"{self.api_base}/country/all?format=json&per_page=300&page={page}"
            payload = _get_json(url)
            countries.extend(parse_country_payload(payload))
            meta = payload[0] if isinstance(payload, list) and payload else {}
            if page >= int(meta.get("pages", 1)):
                return sorted(set(countries))

    def fetch_indicator(
        self,
        code: str,
        *,
        source: str = "2",
        countries: list[str] | None = None,
        from_year: int,
        to_year: int,
    ) -> list[IndicatorObservation]:
        country_path = ";".join(countries) if countries else "all"
        observations: list[IndicatorObservation] = []
        page = 1
        while True:
            query = urllib.parse.urlencode(
                {
                    "format": "json",
                    "date": f"{from_year}:{to_year}",
                    "per_page": 20000,
                    "page": page,
                    "source": source,
                }
            )
            url = (
                f"{self.api_base}/country/{country_path}"
                f"/indicator/{urllib.parse.quote(code)}?{query}"
            )
            payload = _get_json(url)
            observations.extend(parse_indicator_payload(payload))
            meta = payload[0] if isinstance(payload, list) and payload else {}
            if page >= int(meta.get("pages", 1)):
                return observations
            page += 1
