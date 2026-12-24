from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from ..global_indicators.service import DEFAULT_WEIGHTS
from .repository import NationalRepository
from .schemas import (
    NationalDomainScore,
    NationalDomainSummary,
    NationalIndicatorInfo,
    NationalIndicatorSeries,
    NationalScoreHistoryPoint,
    NationalScoreHistoryResponse,
    NationalScoresResponse,
    NationalSeriesPoint,
    StateInfo,
    StateScoreHistory,
    StateScores,
)

METHODOLOGY = (
    "Domain score (0-10), India States/UTs edition: for each directional "
    "indicator, the latest published value for each State/UT not after the "
    "selected year is min-max normalised to 0-10 across States/UTs "
    "(inverted for LOWER_IS_BETTER indicators); a State/UT's domain score "
    "is the mean of its available indicator scores, and each domain score "
    "reports the latest reporting year behind it. Periods are annual only: "
    "calendar YEAR and Indian FISCAL_YEAR (April-March, keyed by its "
    "starting year), plus labelled multi-year survey spans such as NFHS-5 "
    "2019-21 (keyed by 2019). NEUTRAL indicators never contribute. Overall "
    "score is the weighted mean of available domain scores using the same "
    "mockup weights as the global view (returned in this response), "
    "renormalised over available domains; weighted_coverage is the share "
    "of total weight present. Scores describe position relative to other "
    "States/UTs only - they are not absolute measures of development, and "
    "States/UTs with thin data (low coverage) should be read cautiously."
)


class NationalService:
    """Deterministic States/UTs catalogue, series, and scoring operations."""

    def __init__(self, repository: NationalRepository | None = None) -> None:
        self.repository = repository or NationalRepository()

    def list_domains(self) -> list[NationalDomainSummary]:
        return [
            NationalDomainSummary(
                name=row[0],
                description=row[1],
                indicator_count=int(row[2]),
                available_indicator_count=int(row[3]),
            )
            for row in self.repository.list_domains()
        ]

    def list_indicators(
        self, domain_name: str | None = None
    ) -> list[NationalIndicatorInfo]:
        return [
            NationalIndicatorInfo(
                domain_name=row[0],
                name=row[1],
                unit=row[2],
                direction=row[3],
                definition=row[4],
                has_data=bool(row[5]),
            )
            for row in self.repository.list_indicators(domain_name)
        ]

    def list_states(self) -> list[StateInfo]:
        return [
            StateInfo(name=row[0], code=row[1])
            for row in self.repository.list_states()
        ]

    def get_series(
        self,
        domain: str,
        metric_name: str,
        state_names: list[str] | None,
        from_year: int,
        to_year: int,
    ) -> NationalIndicatorSeries:
        metric = self.repository.metric_by_name(domain, metric_name)
        if metric is None:
            raise LookupError(
                f"Unknown indicator {metric_name!r} in domain {domain!r}"
            )
        points = [
            NationalSeriesPoint(
                state_name=row[0],
                year=int(row[1]),
                period_end_year=int(row[2]),
                granularity=row[3],
                value=row[4],
                quality=row[5],
                source_title=row[6] if len(row) > 6 else None,
                source_release=row[7] if len(row) > 7 else None,
            )
            for row in self.repository.list_series(
                domain, metric_name, state_names, from_year, to_year
            )
        ]
        return NationalIndicatorSeries(
            domain=domain,
            name=metric[0],
            unit=metric[1],
            direction=metric[2],
            points=points,
        )

    def _compute_state_scores(
        self, year: int, weights: dict[str, Decimal]
    ) -> list[StateScores]:
        rows = self.repository.list_year_values(year)

        metric_values: dict[tuple[str, str], dict[str, Decimal]] = defaultdict(dict)
        metric_direction: dict[tuple[str, str], str] = {}
        metric_value_year: dict[tuple[str, str], dict[str, int]] = defaultdict(dict)
        state_names: set[str] = set()
        for domain, metric_name, direction, state, value_year, value in rows:
            key = (domain, metric_name)
            metric_values[key][state] = Decimal(value)
            metric_direction[key] = direction
            metric_value_year[key][state] = int(value_year)
            state_names.add(state)

        per_state_domain: dict[str, dict[str, list[Decimal]]] = defaultdict(
            lambda: defaultdict(list)
        )
        domain_latest_year: dict[str, dict[str, int]] = defaultdict(dict)
        directional_per_domain: dict[str, int] = defaultdict(int)
        for (domain, metric_name), values in metric_values.items():
            direction = metric_direction[(domain, metric_name)]
            if direction == "NEUTRAL":
                continue
            directional_per_domain[domain] += 1
            literal_values = list(values.values())
            if len(set(literal_values)) < 2:
                continue
            low, high = min(literal_values), max(literal_values)
            span = high - low
            for state, value in values.items():
                if direction == "LOWER_IS_BETTER":
                    score = (high - value) / span * Decimal(10)
                else:
                    score = (value - low) / span * Decimal(10)
                per_state_domain[state][domain].append(score)
                value_year = metric_value_year[(domain, metric_name)][state]
                known = domain_latest_year[state].get(domain)
                if known is None or value_year > known:
                    domain_latest_year[state][domain] = value_year

        states: list[StateScores] = []
        for state in state_names:
            domain_scores: list[NationalDomainScore] = []
            weighted_sum = Decimal(0)
            weight_present = Decimal(0)
            used_years: list[int] = []
            for domain, weight in weights.items():
                scores = per_state_domain.get(state, {}).get(domain, [])
                score = (
                    sum(scores, Decimal(0)) / Decimal(len(scores)) if scores else None
                )
                latest_in_domain = domain_latest_year.get(state, {}).get(domain)
                domain_scores.append(
                    NationalDomainScore(
                        domain_name=domain,
                        score=score,
                        indicators_used=len(scores),
                        indicators_with_direction=directional_per_domain.get(
                            domain, 0
                        ),
                        latest_year=latest_in_domain,
                    )
                )
                if score is not None:
                    weighted_sum += score * weight
                    weight_present += weight
                    if latest_in_domain is not None:
                        used_years.append(latest_in_domain)
            total_weight = sum(weights.values(), Decimal(0))
            states.append(
                StateScores(
                    state_name=state,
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
                    latest_year=max(used_years) if used_years else None,
                )
            )

        states.sort(
            key=lambda s: (
                s.overall_score is None,
                -(s.overall_score or Decimal(0)),
                s.state_name,
            )
        )
        return states

    def get_scores(
        self,
        year: int,
        state_names: list[str] | None = None,
        weights: dict[str, Decimal] | None = None,
    ) -> NationalScoresResponse:
        weights = weights or DEFAULT_WEIGHTS
        states = self._compute_state_scores(year, weights)
        if state_names:
            wanted = set(state_names)
            states = [s for s in states if s.state_name in wanted]
        return NationalScoresResponse(
            year=year, weights=weights, methodology=METHODOLOGY, states=states
        )

    def get_score_history(
        self,
        domain: str,
        state_names: list[str] | None,
        from_year: int,
        to_year: int,
        weights: dict[str, Decimal] | None = None,
    ) -> NationalScoreHistoryResponse:
        weights = weights or DEFAULT_WEIGHTS
        if domain != "Overall" and domain not in weights:
            raise LookupError(f"Unknown score domain: {domain!r}")

        wanted = set(state_names) if state_names else None
        collected: dict[str, dict[str, object]] = {}
        for year in range(from_year, to_year + 1):
            for state in self._compute_state_scores(year, weights):
                if wanted is not None and state.state_name not in wanted:
                    continue
                if domain == "Overall":
                    score = state.overall_score
                else:
                    entry = next(
                        (d for d in state.domain_scores if d.domain_name == domain),
                        None,
                    )
                    score = entry.score if entry else None
                record = collected.setdefault(
                    state.state_name, {"points": {}}
                )
                record["points"][year] = (score, state.weighted_coverage)  # type: ignore[index]

        if state_names:
            ordered = list(state_names)
        else:
            ordered = sorted(collected)

        states: list[StateScoreHistory] = []
        for name in ordered:
            record = collected.get(name)
            points_by_year = record["points"] if record else {}  # type: ignore[union-attr]
            points = [
                NationalScoreHistoryPoint(
                    year=year,
                    score=points_by_year.get(year, (None, Decimal(0)))[0],
                    coverage=points_by_year.get(year, (None, Decimal(0)))[1],
                )
                for year in range(from_year, to_year + 1)
            ]
            states.append(StateScoreHistory(state_name=name, points=points))
        return NationalScoreHistoryResponse(
            domain=domain,
            from_year=from_year,
            to_year=to_year,
            states=states,
            methodology=METHODOLOGY,
        )
