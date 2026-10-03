from __future__ import annotations

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from app.modules.srs_imr.schemas import CandidateObservation, SourceDocument
from app.modules.srs_imr.service import SrsImrIngestionService


class SrsImrIngestionServiceTests(TestCase):
    def _service(
        self,
        source_document: SourceDocument,
        candidates: list[CandidateObservation],
        repository: Mock,
    ) -> SrsImrIngestionService:
        source_client = Mock()
        source_client.fetch_document.return_value = SimpleNamespace(
            document=source_document,
            local_path="srs-2024.pdf",
        )
        pdf_extractor = Mock()
        pdf_extractor.extract.return_value = object()
        parser = Mock()
        parser.parse.return_value = SimpleNamespace(observations=candidates)
        return SrsImrIngestionService(
            source_client=source_client,
            pdf_extractor=pdf_extractor,
            parser=parser,
            repository=repository,
        )

    def test_ingest_saves_all_observations_in_one_batch(self) -> None:
        source_document = SourceDocument(
            document_title="SRS 2024",
            source_url="https://censusindia.gov.in/nada/index.php/catalog/47152",
            release_version="SRS_STAT_2024",
        )
        candidate = CandidateObservation(
            metric="IMR",
            geography="Andhra Pradesh",
            period_start=date(2024, 1, 1),
            period_end=date(2024, 12, 31),
            time_granularity="YEAR",
            value=Decimal("18"),
            source="SRS_STAT_2024",
        )
        repository = Mock()

        service = self._service(source_document, [candidate], repository)
        returned = service.ingest(source_document.source_url or "")

        repository.save_many.assert_called_once()
        saved_batch = repository.save_many.call_args.args[0]
        self.assertEqual(len(saved_batch), 1)
        self.assertEqual(saved_batch, returned)
        self.assertIs(repository.save_many.call_args.kwargs["source"], source_document)
        self.assertIn("not yet been fully reviewed", saved_batch[0].notes or "")
        repository.save.assert_not_called()

    def test_ingest_uses_source_release_version_not_source_url(self) -> None:
        source_url = "https://censusindia.gov.in/nada/index.php/catalog/47152"
        source_document = SourceDocument(
            document_title="SRS 2024",
            source_url=source_url,
            release_version="SRS_STAT_2024",
        )
        candidate = CandidateObservation(
            metric="IMR",
            geography="Andhra Pradesh",
            period_start=date(2024, 1, 1),
            period_end=date(2024, 12, 31),
            time_granularity="YEAR",
            value=Decimal("18"),
            source=source_url,
        )
        repository = Mock()

        service = self._service(source_document, [candidate], repository)
        service.ingest(source_url)

        saved_batch = repository.save_many.call_args.args[0]
        self.assertEqual(len(saved_batch), 1)
        self.assertEqual(saved_batch[0].source, "SRS_STAT_2024")
        self.assertNotEqual(saved_batch[0].source, source_url)

    def test_ingest_does_not_pass_invalid_observation_to_repository(self) -> None:
        source_document = SourceDocument(
            document_title="SRS 2024",
            source_url="https://censusindia.gov.in/nada/index.php/catalog/47152",
            release_version="SRS_STAT_2024",
        )
        valid_candidate = CandidateObservation(
            metric="IMR",
            geography="Andhra Pradesh",
            period_start=date(2024, 1, 1),
            period_end=date(2024, 12, 31),
            time_granularity="YEAR",
            value=Decimal("18"),
            source="SRS_STAT_2024",
        )
        invalid_candidate = valid_candidate.model_copy(
            update={"geography": "Smaller States"}
        )
        repository = Mock()

        service = self._service(
            source_document,
            [valid_candidate, invalid_candidate],
            repository,
        )
        returned = service.ingest(source_document.source_url or "")

        repository.save_many.assert_called_once()
        saved_batch = repository.save_many.call_args.args[0]
        self.assertEqual(len(saved_batch), 1)
        self.assertEqual(saved_batch, returned)
        self.assertEqual(saved_batch[0].geography, "Andhra Pradesh")
