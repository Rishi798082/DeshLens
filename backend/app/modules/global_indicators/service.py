from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from .repository import GlobalRepository
from .schemas import (
    CountryInfo,
    CountryScoreHistory,
    CountryScores,
    DomainScore,
    DomainSummary,
    IndicatorInfo,
    IndicatorSeries,
    ScoreHistoryPoint,
    ScoreHistoryResponse,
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

    def _compute_country_scores(
        self, year: int, weights: dict[str, Decimal]
    ) -> list[CountryScores]:
        rows = self.repository.list_year_values(year)

        metric_values: dict[tuple[str, str], dict[str, Decimal]] = defaultdict(dict)
        metric_direction: dict[tuple[str, str], str] = {}
        country_names: dict[str, str] = {}
        for domain, _metric_name, code, direction, ccode, cname, value in rows:
            key = (domain, code)
            metric_values[key][ccode] = Decimal(value)
            metric_direction[key] = direction
            country_names[ccode] = cname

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
        return countries

    def _latest_years(self) -> dict[str, int]:
        list_latest = getattr(self.repository, "list_latest_years", None)
        if not callable(list_latest):
            return {}
        return {row[0]: int(row[1]) for row in list_latest()}

    def get_scores(
        self,
        year: int,
        country_codes: list[str] | None = None,
        weights: dict[str, Decimal] | None = None,
    ) -> ScoresResponse:
        weights = weights or DEFAULT_WEIGHTS
        countries = self._compute_country_scores(year, weights)
        latest = self._latest_years()
        for country in countries:
            country.latest_year = latest.get(country.country_code)
        if country_codes:
            wanted = set(country_codes)
            countries = [c for c in countries if c.country_code in wanted]
        return ScoresResponse(
            year=year, weights=weights, methodology=METHODOLOGY, countries=countries
        )

    def get_score_history(
        self,
        domain: str,
        country_codes: list[str] | None,
        from_year: int,
        to_year: int,
        weights: dict[str, Decimal] | None = None,
    ) -> ScoreHistoryResponse:
        weights = weights or DEFAULT_WEIGHTS
        if domain != "Overall" and domain not in weights:
            raise LookupError(f"Unknown score domain: {domain!r}")

        wanted = set(country_codes) if country_codes else None
        collected: dict[str, dict[str, object]] = {}
        for year in range(from_year, to_year + 1):
            for country in self._compute_country_scores(year, weights):
                if wanted is not None and country.country_code not in wanted:
                    continue
                if domain == "Overall":
                    score = country.overall_score
                else:
                    entry = next(
                        (
                            d
                            for d in country.domain_scores
                            if d.domain_name == domain
                        ),
                        None,
                    )
                    score = entry.score if entry else None
                record = collected.setdefault(
                    country.country_code,
                    {"name": country.country_name, "points": {}},
                )
                record["points"][year] = (score, country.weighted_coverage)  # type: ignore[index]

        if country_codes:
            ordered_codes = list(country_codes)
        else:
            ordered_codes = sorted(
                collected, key=lambda code: str(collected[code]["name"])
            )

        countries: list[CountryScoreHistory] = []
        for code in ordered_codes:
            record = collected.get(code)
            name = str(record["name"]) if record else code
            points_by_year = record["points"] if record else {}  # type: ignore[union-attr]
            points = []
            for year in range(from_year, to_year + 1):
                score, coverage = points_by_year.get(  # type: ignore[union-attr]
                    year, (None, Decimal(0))
                )
                points.append(
                    ScoreHistoryPoint(year=year, score=score, coverage=coverage)
                )
            countries.append(
                CountryScoreHistory(
                    country_code=code, country_name=name, points=points
                )
            )
        return ScoreHistoryResponse(
            domain=domain,
            from_year=from_year,
            to_year=to_year,
            countries=countries,
            methodology=METHODOLOGY,
        )
