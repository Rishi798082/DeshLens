from __future__ import annotations

from contextlib import redirect_stdout
from datetime import date
from decimal import Decimal
from io import StringIO
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import DEFAULT, patch

from app.modules.srs_imr.normalizer import CANONICAL_STATE_UT_NAMES
from app.modules.srs_imr.schemas import CandidateObservation
from pipelines.srs_imr import run_ingest


class SrsImrRunnerTests(TestCase):
    def _candidates(self, *, invalid_value: bool = False) -> list[CandidateObservation]:
        geographies = ["India", *sorted(CANONICAL_STATE_UT_NAMES)[:36]]
        return [
            CandidateObservation(
                metric="IMR",
                geography=geography,
                period_start=date(2024, 1, 1),
                period_end=date(2024, 12, 31),
                time_granularity="YEAR",
                value=Decimal("-1" if invalid_value and index == 0 else "18"),
                source="SRS_STAT_2024",
            )
            for index, geography in enumerate(geographies)
        ]

    def _ready_database_result(self) -> SimpleNamespace:
        return SimpleNamespace(
            metric_id=1,
            metric_match_count=1,
            source_id=14,
            source_match_count=1,
            resolved_geography_count=37,
            unresolved_geographies=[],
            duplicate_count=0,
        )

    def _run_with_mocks(
        self,
        argv: list[str],
        *,
        invalid_value: bool = False,
        database_result: SimpleNamespace | None = None,
    ):
        candidates = self._candidates(invalid_value=invalid_value)
        mocks = patch.multiple(
            "pipelines.srs_imr.run_ingest",
            PdfExtractor=DEFAULT,
            SrsImrParser=DEFAULT,
            ObservationRepository=DEFAULT,
            SrsImrIngestionService=DEFAULT,
        )
        with mocks as patched, redirect_stdout(StringIO()):
            patched["PdfExtractor"].return_value.extract.return_value = object()
            patched["SrsImrParser"].return_value.parse.return_value = SimpleNamespace(
                observations=candidates,
                parse_errors=[],
            )
            repository = patched["ObservationRepository"].return_value
            repository.inspect_dry_run.return_value = (
                database_result or self._ready_database_result()
            )
            status = run_ingest.main(argv)
        return status, patched, candidates

    def test_default_runner_inspects_read_only_without_service(self) -> None:
        status, patched, _ = self._run_with_mocks([])

        self.assertEqual(status, 0)
        patched["ObservationRepository"].return_value.inspect_dry_run.assert_called_once()
        patched["SrsImrIngestionService"].assert_not_called()

    def test_persist_flag_routes_validated_rows_through_service(self) -> None:
        status, patched, candidates = self._run_with_mocks(["--persist"])

        self.assertEqual(status, 0)
        patched["SrsImrIngestionService"].assert_called_once_with(
            repository=patched["ObservationRepository"].return_value
        )
        service = patched["SrsImrIngestionService"].return_value
        service.persist_validated.assert_called_once()
        normalized, validations, source = service.persist_validated.call_args.args
        self.assertEqual(len(normalized), 37)
        self.assertEqual(len(validations), 37)
        self.assertEqual(len(candidates), 37)
        self.assertEqual(source.source_url, run_ingest.SOURCE_URL)
        self.assertEqual(source.release_version, run_ingest.SOURCE_RELEASE_VERSION)
        self.assertEqual(source.fetch_status, "local")

    def test_failed_validation_precondition_does_not_persist(self) -> None:
        status, patched, _ = self._run_with_mocks(
            ["--persist"],
            invalid_value=True,
        )

        self.assertEqual(status, 1)
        patched["SrsImrIngestionService"].assert_not_called()
        patched["ObservationRepository"].return_value.inspect_dry_run.assert_called_once()

    def test_failed_database_precondition_does_not_persist(self) -> None:
        database_result = self._ready_database_result()
        database_result.duplicate_count = 1

        status, patched, _ = self._run_with_mocks(
            ["--persist"],
            database_result=database_result,
        )

        self.assertEqual(status, 1)
        patched["SrsImrIngestionService"].assert_not_called()
