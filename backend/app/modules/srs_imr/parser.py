from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
import re

from .pdf_extractor import ExtractedDocument
from .schemas import CandidateObservation


_STATEMENT_46_TITLE = "Infant Mortality Rate by Sex and Residence, India and States/UTs, 2024"
_THREE_YEAR_FOOTNOTE = "*Based on three-year period 2022-24."
_DECIMAL_TOKEN = re.compile(r"^\d+(?:\.\d+)?$")

# These are the only non-aggregate geography rows in Statement 46. The values are
# the canonical names used by the seeded DeshLens geography metadata.
_STATEMENT_46_GEOGRAPHIES: dict[str, str] = {
    "India": "India",
    "Andhra Pradesh": "Andhra Pradesh",
    "Assam": "Assam",
    "Bihar": "Bihar",
    "Chhattisgarh": "Chhattisgarh",
    "Delhi": "NCT of Delhi",
    "Gujarat": "Gujarat",
    "Haryana": "Haryana",
    "Himachal Pradesh": "Himachal Pradesh",
    "Jammu & Kashmir": "Jammu & Kashmir",
    "Jharkhand": "Jharkhand",
    "Karnataka": "Karnataka",
    "Kerala": "Kerala",
    "Madhya Pradesh": "Madhya Pradesh",
    "Maharashtra": "Maharashtra",
    "Odisha": "Odisha",
    "Punjab": "Punjab",
    "Rajasthan": "Rajasthan",
    "Tamil Nadu": "Tamil Nadu",
    "Telangana": "Telangana",
    "Uttar Pradesh": "Uttar Pradesh",
    "Uttarakhand": "Uttarakhand",
    "West Bengal": "West Bengal",
    "Arunachal Pradesh": "Arunachal Pradesh",
    "Goa": "Goa",
    "Manipur": "Manipur",
    "Meghalaya": "Meghalaya",
    "Mizoram": "Mizoram",
    "Nagaland": "Nagaland",
    "Sikkim": "Sikkim",
    "Tripura": "Tripura",
    "A & N Islands": "Andaman & Nicobar Islands",
    "Chandigarh": "Chandigarh",
    "Dadra & Nagar Haveli and D&D": "Dadra & Nagar Haveli and Daman & Diu",
    "Ladakh": "Ladakh",
    "Lakshadweep": "Lakshadweep",
    "Puducherry": "Puducherry",
}

_GROUP_PERIOD_MARKERS = {
    "India and bigger States/UTs": False,
    "Smaller States*": True,
    "Union Territories*": True,
}


@dataclass(frozen=True, slots=True)
class ParseError:
    """A Statement 46 row that could not become a candidate observation."""

    page_number: int | None
    raw_geography: str
    message: str


@dataclass(slots=True)
class ParsedImrResult:
    source: str
    observations: list[CandidateObservation]
    parse_errors: list[ParseError]


class SrsImrParser:
    """Deterministically parses SRS Statistical Report 2024 Statement 46."""

    def parse(self, document: ExtractedDocument) -> ParsedImrResult:
        page = next(
            (
                candidate
                for candidate in document.pages
                if _STATEMENT_46_TITLE in candidate.text
                and "Statement 46" in candidate.text
            ),
            None,
        )
        source = document.source.source_url or document.source.document_title
        if page is None:
            return ParsedImrResult(
                source=source,
                observations=[],
                parse_errors=[
                    ParseError(
                        page_number=None,
                        raw_geography="Statement 46",
                        message="Statement 46 was not found in the extracted document.",
                    )
                ],
            )

        return _parse_statement_46(page.text, page.page_number, source)


def parse_imr_observations(document: ExtractedDocument) -> list[CandidateObservation]:
    return SrsImrParser().parse(document).observations


def _parse_statement_46(text: str, page_number: int, source: str) -> ParsedImrResult:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    title_index = _find_line_index(lines, _STATEMENT_46_TITLE)
    footnote_index = _find_line_index(lines, _THREE_YEAR_FOOTNOTE)
    if title_index is None or footnote_index is None or footnote_index <= title_index:
        return ParsedImrResult(
            source=source,
            observations=[],
            parse_errors=[
                ParseError(
                    page_number=page_number,
                    raw_geography="Statement 46",
                    message="Statement 46 boundaries or its 2022-24 footnote could not be located.",
                )
            ],
        )

    table_lines = lines[title_index:footnote_index]
    row_locations, location_errors = _find_row_locations(table_lines, page_number)
    observations: list[CandidateObservation] = []
    errors = location_errors

    group_is_multi_year = False
    for position, raw_line in enumerate(table_lines):
        if raw_line in _GROUP_PERIOD_MARKERS:
            group_is_multi_year = _GROUP_PERIOD_MARKERS[raw_line]

        raw_geography, has_row_marker = _split_geography_marker(raw_line)
        if raw_geography not in _STATEMENT_46_GEOGRAPHIES:
            continue

        if raw_geography not in row_locations:
            continue

        next_position = _next_row_position(row_locations, position, footnote_index - title_index)
        numeric_tokens = [
            line
            for line in table_lines[position + 1 : next_position]
            if _DECIMAL_TOKEN.fullmatch(line)
        ]
        expected_token_count = 3 if group_is_multi_year else 9
        if len(numeric_tokens) != expected_token_count:
            errors.append(
                ParseError(
                    page_number=page_number,
                    raw_geography=raw_geography,
                    message=(
                        "Expected "
                        f"{expected_token_count} numeric cells in Statement 46 but found "
                        f"{len(numeric_tokens)}."
                    ),
                )
            )
            continue

        try:
            value = Decimal(numeric_tokens[0])
        except InvalidOperation:
            errors.append(
                ParseError(
                    page_number=page_number,
                    raw_geography=raw_geography,
                    message="The Total/Total IMR cell is not a valid decimal value.",
                )
            )
            continue

        is_multi_year = group_is_multi_year or has_row_marker
        period_start, period_end, time_granularity = _period_for_row(is_multi_year)
        notes = (
            f"Statement 46; PDF page {page_number}; Total residence, Total sex."
        )
        if is_multi_year:
            notes += " Based on three-year period 2022-24."

        observations.append(
            CandidateObservation(
                geography=_STATEMENT_46_GEOGRAPHIES[raw_geography],
                period_start=period_start,
                period_end=period_end,
                time_granularity=time_granularity,
                value=value,
                source=source,
                notes=notes,
            )
        )

    return ParsedImrResult(source=source, observations=observations, parse_errors=errors)


def _find_line_index(lines: list[str], expected: str) -> int | None:
    for index, line in enumerate(lines):
        if line == expected:
            return index
    return None


def _split_geography_marker(line: str) -> tuple[str, bool]:
    return (line.rstrip("*"), line.endswith("*"))


def _find_row_locations(
    table_lines: list[str], page_number: int
) -> tuple[dict[str, int], list[ParseError]]:
    locations: dict[str, int] = {}
    errors: list[ParseError] = []
    for position, raw_line in enumerate(table_lines):
        raw_geography, _ = _split_geography_marker(raw_line)
        if raw_geography not in _STATEMENT_46_GEOGRAPHIES:
            continue
        if raw_geography in locations:
            errors.append(
                ParseError(
                    page_number=page_number,
                    raw_geography=raw_geography,
                    message="The geography appears more than once in Statement 46.",
                )
            )
            continue
        locations[raw_geography] = position

    for raw_geography in _STATEMENT_46_GEOGRAPHIES:
        if raw_geography not in locations:
            errors.append(
                ParseError(
                    page_number=page_number,
                    raw_geography=raw_geography,
                    message="Expected Statement 46 geography row is missing.",
                )
            )
    return locations, errors


def _next_row_position(
    row_locations: dict[str, int], current_position: int, table_end: int
) -> int:
    later_positions = [
        position for position in row_locations.values() if position > current_position
    ]
    return min(later_positions, default=table_end)


def _period_for_row(is_multi_year: bool) -> tuple[date, date, str]:
    if is_multi_year:
        return date(2022, 1, 1), date(2024, 12, 31), "MULTI_YEAR"
    return date(2024, 1, 1), date(2024, 12, 31), "YEAR"
