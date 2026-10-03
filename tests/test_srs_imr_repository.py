from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest import TestCase
from unittest.mock import patch

from app.modules.srs_imr.repository import ObservationRepository
from app.modules.srs_imr.schemas import (
    InternalObservation,
    ObservationQualityStatus,
    SourceDocument,
)


class FakeCursor:
    def __init__(self, result_rows: list[list[tuple[object, ...]]]) -> None:
        self.result_rows = iter(result_rows)
        self.executed: list[tuple[str, tuple[object, ...] | None]] = []
        self.inserted_rows: list[tuple[object, ...]] = []

    def __enter__(self) -> FakeCursor:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> bool:
        return False

    def execute(
        self, query: str, parameters: tuple[object, ...] | None = None
    ) -> None:
        self.executed.append((query, parameters))

    def fetchall(self) -> list[tuple[object, ...]]:
        return next(self.result_rows)

    def executemany(self, query: str, rows: list[tuple[object, ...]]) -> None:
        self.executed.append((query, None))
        self.inserted_rows = rows


class FakeConnection:
    def __init__(self, cursor: FakeCursor) -> None:
        self.fake_cursor = cursor
        self.exit_exception: type[BaseException] | None = None

    def __enter__(self) -> FakeConnection:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: object,
        traceback: object,
    ) -> bool:
        self.exit_exception = exc_type
        return False

    def cursor(self) -> FakeCursor:
        return self.fake_cursor


class FailingFakeCursor(FakeCursor):
    def executemany(self, query: str, rows: list[tuple[object, ...]]) -> None:
        raise RuntimeError("simulated insert failure")


class ObservationRepositorySaveManyTests(TestCase):
    def _observations(self) -> list[InternalObservation]:
        common = {
            "period_start": date(2024, 1, 1),
            "period_end": date(2024, 12, 31),
            "time_granularity": "YEAR",
            "value": Decimal("18"),
            "source": "SRS_STAT_2024",
            "quality_status": ObservationQualityStatus.PROVISIONAL,
        }
        return [
            InternalObservation(geography="India", **common),
            InternalObservation(geography="Andhra Pradesh", **common),
        ]

    def _source(self) -> SourceDocument:
        return SourceDocument(
            document_title="SRS 2024",
            source_url="https://censusindia.gov.in/nada/index.php/catalog/47152",
        )

    def test_save_many_resolves_and_inserts_in_one_connection(self) -> None:
        cursor = FakeCursor(
            [
                [(1,)],
                [(14,)],
                [(100,)],
                [("Andhra Pradesh", 101)],
            ]
        )
        connection = FakeConnection(cursor)
        observations = self._observations()

        with patch(
            "app.modules.srs_imr.repository.psycopg.connect",
            return_value=connection,
        ) as connect:
            persisted = ObservationRepository(
                database_url="postgresql://test"
            ).save_many(observations, source=self._source())

        connect.assert_called_once_with("postgresql://test")
        self.assertEqual(connection.exit_exception, None)
        self.assertEqual(len(persisted), 2)
        self.assertEqual([item.source_id for item in persisted], [14, 14])
        self.assertEqual(
            cursor.inserted_rows,
            [
                (
                    1,
                    100,
                    date(2024, 1, 1),
                    date(2024, 12, 31),
                    "YEAR",
                    Decimal("18"),
                    14,
                    "PROVISIONAL",
                    None,
                ),
                (
                    1,
                    101,
                    date(2024, 1, 1),
                    date(2024, 12, 31),
                    "YEAR",
                    Decimal("18"),
                    14,
                    "PROVISIONAL",
                    None,
                ),
            ],
        )

    def test_save_many_resolves_source_by_release_version_not_url(self) -> None:
        cursor = FakeCursor(
            [
                [(1,)],
                [(14,)],
                [(100,)],
                [("Andhra Pradesh", 101)],
            ]
        )
        connection = FakeConnection(cursor)
        source = SourceDocument(
            document_title="SRS 2024",
            source_url="https://example.invalid/unrelated-source-url",
        )

        with patch(
            "app.modules.srs_imr.repository.psycopg.connect",
            return_value=connection,
        ):
            ObservationRepository(database_url="postgresql://test").save_many(
                self._observations(),
                source=source,
            )

        source_lookup, parameters = cursor.executed[1]
        self.assertIn("release_version = %s", source_lookup)
        self.assertNotIn("source_url", source_lookup)
        self.assertEqual(parameters, ("SRS_STAT_2024",))

    def test_insert_error_exits_connection_with_exception_for_rollback(self) -> None:
        cursor = FailingFakeCursor(
            [
                [(1,)],
                [(14,)],
                [(100,)],
                [("Andhra Pradesh", 101)],
            ]
        )
        connection = FakeConnection(cursor)

        with (
            patch(
                "app.modules.srs_imr.repository.psycopg.connect",
                return_value=connection,
            ),
            self.assertRaisesRegex(RuntimeError, "simulated insert failure"),
        ):
            ObservationRepository(database_url="postgresql://test").save_many(
                self._observations(),
                source=self._source(),
            )

        self.assertIs(connection.exit_exception, RuntimeError)

    def test_save_many_requires_database_url(self) -> None:
        with (
            patch.dict("os.environ", {}, clear=True),
            patch("app.modules.srs_imr.repository.psycopg.connect") as connect,
            self.assertRaisesRegex(RuntimeError, "DATABASE_URL"),
        ):
            ObservationRepository().save_many(self._observations())

        connect.assert_not_called()
