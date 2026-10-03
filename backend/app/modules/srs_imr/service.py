from __future__ import annotations

from .normalizer import normalize_observation
from .parser import SrsImrParser
from .pdf_extractor import PdfExtractor
from .repository import ObservationRepository
from .schemas import (
    InternalObservation,
    NormalizedObservation,
    SourceDocument,
    ValidationOutcome,
)
from .source_client import SourceClient
from .validator import validate_observation


class SrsImrIngestionService:
    """Linear ingest orchestration for the SRS IMR pipeline."""

    def __init__(
        self,
        source_client: SourceClient | None = None,
        pdf_extractor: PdfExtractor | None = None,
        parser: SrsImrParser | None = None,
        repository: ObservationRepository | None = None,
    ) -> None:
        self.source_client = source_client or SourceClient()
        self.pdf_extractor = pdf_extractor or PdfExtractor()
        self.parser = parser or SrsImrParser()
        self.repository = repository or ObservationRepository()

    def ingest(self, source_url: str) -> list[InternalObservation]:
        source_result = self.source_client.fetch_document(source_url)
        source_document = source_result.document

        extracted_document = self.pdf_extractor.extract(source_document, source_result.local_path)
        parsed = self.parser.parse(extracted_document)

        normalized_observations: list[NormalizedObservation] = []
        validations: list[ValidationOutcome] = []
        for candidate in parsed.observations:
            normalized = normalize_observation(candidate)
            validation = validate_observation(normalized)
            normalized_observations.append(normalized)
            validations.append(validation)

        return self.persist_validated(
            normalized_observations,
            validations,
            source=source_document,
        )

    def persist_validated(
        self,
        observations: list[NormalizedObservation],
        validations: list[ValidationOutcome],
        source: SourceDocument,
    ) -> list[InternalObservation]:
        if len(observations) != len(validations):
            raise ValueError("Each normalized observation requires a validation outcome.")

        persisted: list[InternalObservation] = []
        for normalized, validation in zip(observations, validations, strict=True):
            if validation.errors:
                continue

            notes = normalized.notes or ""
            if validation.warnings and notes:
                notes = f"{notes}; {'; '.join(validation.warnings)}"
            elif validation.warnings:
                notes = "; ".join(validation.warnings)

            persisted.append(
                InternalObservation(
                    metric=normalized.metric,
                    geography=normalized.geography,
                    period_start=normalized.period_start,
                    period_end=normalized.period_end,
                    time_granularity=normalized.time_granularity,
                    value=normalized.value,
                    source=source.release_version or normalized.source,
                    quality_status=validation.quality_status,
                    notes=notes or None,
                )
            )

        self.repository.save_many(persisted, source=source)
        return persisted
