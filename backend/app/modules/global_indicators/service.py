from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from .repository import GlobalRepository
from .schemas import (
    CountryInfo,
    CountryScores,
    DomainScore,
    DomainSummary,
    IndicatorInfo,
    IndicatorSeries,
    ScoresResponse,
    SeriesPoint,
)

# Default overall-score weights (percent, sum = 100), following the project
# mockup. Weights are returned in every scores response so the composite is
# never opaque; NEUTRAL indicators never contribute to any score.
DEFAULT_WEIGHTS: dict[str, Decimal] = {
    "Agriculture": Decimal("5"),
    "Business & Investment": Decimal("6"),
    "Demographics": Decimal("7"),
    "Economy": Decimal("8"),
    "Education": Decimal("4"),
    "Employment & Income": Decimal("9"),
    "Environment": Decimal("10"),
    "Governance & Public Finance": Decimal("3"),
    "Healthcare": Decimal("12"),
    "Infrastructure": Decimal("8"),
    "Poverty & Inclusion": Decimal("6"),
    "Quality of Life": Decimal("7"),
    "Safety & Justice": Decimal("5"),
    "Urban Development": Decimal("10"),
}

METHODOLOGY = (
    "Domain score (0-10): for each directional indicator with data in the "
    "selected year, values across countries are min-max normalised to 0-10 "
    "(inverted for LOWER_IS_BETTER indicators); a country's domain score is "
    "the mean of its available indicator scores. NEUTRAL indicators, and "
    "indicators with no cross-country spread in that year, do not contribute. "
    "Overall score is the weighted mean of the available domain scores using "
    "the weights returned in this response, renormalised over available "
    "domains; weighted_coverage is the share of total weight present (100 = "
    "all domains scored). Scores describe position within that year's country "
    "set only - they are not absolute measures of development."
)


class GlobalService:
    """Deterministic global catalogue, series, and scoring operations."""

    def __init__(self, repository: GlobalRepository | None = None) -> None:
        self.repository = repository or GlobalRepository()

    def list_domains(self) -> list[DomainSummary]:
        return [
            DomainSummary(
                name=row[0],
                description=row[1],
                indicator_count=int(row[2]),
                mapped_indicator_count=int(row[3]),
            )
            for row in self.repository.list_domains()
        ]

    def list_indicators(self, domain_name: str | None = None) -> list[IndicatorInfo]:
        return [
            IndicatorInfo(
                domain_name=row[0],
                name=row[1],
                unit=row[2],
                direction=row[3],
                external_code=row[4],
                external_source=row[5],
                definition=row[6],
            )
            for row in self.repository.list_indicators(domain_name)
        ]

    def list_countries(self) -> list[CountryInfo]:
        return [
            CountryInfo(name=row[0], code=row[1])
            for row in self.repository.list_countries()
        ]

    def get_series(
        self,
        code: str,
        country_codes: list[str] | None,
        from_year: int,
        to_year: int,
    ) -> IndicatorSeries:
        metric = self.repository.metric_by_code(code)
        if metric is None:
            raise LookupError(f"Unknown indicator code: {code!r}")
        points = [
            SeriesPoint(
                country_code=row[0],
                country_name=row[1],
                year=int(row[2]),
                value=row[3],
            )
            for row in self.repository.list_series(
                code, country_codes, from_year, to_year
            )
        ]
        return IndicatorSeries(code=code, name=metric[0], unit=metric[1], points=points)

    def get_scores(
        self,
        year: int,
        country_codes: list[str] | None = None,
        weights: dict[str, Decimal] | None = None,
    ) -> ScoresResponse:
        weights = weights or DEFAULT_WEIGHTS
        rows = self.repository.list_year_values(year)

        # metric key -> {country_code: value}; keep display metadata alongside
        metric_values: dict[tuple[str, str], dict[str, Decimal]] = defaultdict(dict)
        metric_direction: dict[tuple[str, str], str] = {}
        country_names: dict[str, str] = {}
        for domain, _metric_name, code, direction, ccode, cname, value in rows:
            key = (domain, code)
            metric_values[key][ccode] = Decimal(value)
            metric_direction[key] = direction
            country_names[ccode] = cname

        # Normalise each directional indicator to 0-10 across countries.
        per_country_domain: dict[str, dict[str, list[Decimal]]] = defaultdict(
            lambda: defaultdict(list)
        )
        directional_per_domain: dict[str, int] = defaultdict(int)
        for (domain, code), values in metric_values.items():
            direction = metric_direction[(domain, code)]
            if direction == "NEUTRAL":
                continue
            directional_per_domain[domain] += 1
            distinct = set(values.values())
            if len(distinct) < 2:
                continue
            low, high = min(values.values()), max(values.values())
            span = high - low
            for ccode, value in values.items():
                if direction == "LOWER_IS_BETTER":
                    score = (high - value) / span * Decimal(10)
                else:
                    score = (value - low) / span * Decimal(10)
                per_country_domain[ccode][domain].append(score)

        countries: list[CountryScores] = []
        for ccode, name in country_names.items():
            if country_codes and ccode not in country_codes:
                continue
            domain_scores: list[DomainScore] = []
            weighted_sum = Decimal(0)
            weight_present = Decimal(0)
            for domain, weight in weights.items():
                scores = per_country_domain.get(ccode, {}).get(domain, [])
                score = (
                    sum(scores, Decimal(0)) / Decimal(len(scores)) if scores else None
                )
                domain_scores.append(
                    DomainScore(
                        domain_name=domain,
                        score=score,
                        indicators_used=len(scores),
                        indicators_with_direction=directional_per_domain.get(domain, 0),
                    )
                )
                if score is not None:
                    weighted_sum += score * weight
                    weight_present += weight
            total_weight = sum(weights.values(), Decimal(0))
            countries.append(
                CountryScores(
                    country_code=ccode,
                    country_name=name,
                    year=year,
                    domain_scores=domain_scores,
                    overall_score=(
                        weighted_sum / weight_present if weight_present else None
                    ),
                    weighted_coverage=(
                        weight_present / total_weight * Decimal(100)
                        if total_weight
                        else Decimal(0)
                    ),
                )
            )

        countries.sort(
            key=lambda c: (
                c.overall_score is None,
                -(c.overall_score or Decimal(0)),
                c.country_name,
            )
        )
        return ScoresResponse(
            year=year, weights=weights, methodology=METHODOLOGY, countries=countries
        )
