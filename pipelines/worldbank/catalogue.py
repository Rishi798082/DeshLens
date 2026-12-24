"""Loading and validation of the global KPI catalogue CSV."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

DIRECTIONS = {"HIGHER_IS_BETTER", "LOWER_IS_BETTER", "NEUTRAL"}
DIRECTION_ALIASES = {"HIGHER": "HIGHER_IS_BETTER", "LOWER": "LOWER_IS_BETTER"}


@dataclass(frozen=True, slots=True)
class CatalogueRow:
    domain: str
    kpi: str
    unit: str
    direction: str
    india_source: str
    global_source: str
    wb_code: str
    wb_source: str
    scope: str


def load_catalogue(path: str | Path) -> list[CatalogueRow]:
    rows: list[CatalogueRow] = []
    with open(path, newline="", encoding="utf-8") as handle:
        for line_number, raw in enumerate(csv.DictReader(handle), start=2):
            direction = DIRECTION_ALIASES.get(
                (raw.get("direction") or "").strip(),
                (raw.get("direction") or "").strip(),
            )
            if direction not in DIRECTIONS:
                raise ValueError(
                    f"{path}:{line_number}: invalid direction {direction!r}"
                )
            rows.append(
                CatalogueRow(
                    domain=(raw.get("domain") or "").strip(),
                    kpi=(raw.get("kpi") or "").strip(),
                    unit=(raw.get("unit") or "").strip(),
                    direction=direction,
                    india_source=(raw.get("india_source") or "").strip(),
                    global_source=(raw.get("global_source") or "").strip(),
                    wb_code=(raw.get("wb_code") or "").strip(),
                    wb_source=(raw.get("wb_source") or "").strip() or "2",
                    scope=(raw.get("scope") or "").strip(),
                )
            )
    if not rows:
        raise ValueError(f"{path}: catalogue is empty")
    return rows
