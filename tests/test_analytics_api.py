from __future__ import annotations

import asyncio
from datetime import date
from decimal import Decimal
import json
from typing import Any
from unittest import TestCase
from unittest.mock import Mock
from urllib.parse import urlencode

import psycopg

from app.api.v1.analytics import get_analytics_service
from app.main import app
from app.modules.analytics.schemas import IMRObservation, IMRPeriod, IMRStatistics
from app.modules.analytics.service import (
    MissingGeographiesError,
    MissingIMRValuesError,
    NoIMRObservationsError,
)


class AnalyticsAPITests(TestCase):
    def setUp(self) -> None:
        self.period = IMRPeriod(
            period_start=date(2024, 1, 1),
            period_end=date(2024, 12, 31),
            time_granularity="YEAR",
        )
        self.service = Mock()
        app.dependency_overrides[get_analytics_service] = lambda: self.service

    def tearDown(self) -> None:
        app.dependency_overrides.pop(get_analytics_service, None)

    @staticmethod
    def _observation(geography_name: str = "Maharashtra") -> IMRObservation:
        return IMRObservation(
            geography_name=geography_name,
            geography_type="STATE_UT",
            metric_name="Infant Mortality Rate",
            value=Decimal("18"),
            unit="Deaths per 1,000 live births",
            period_start=date(2024, 1, 1),
            period_end=date(2024, 12, 31),
            time_granularity="YEAR",
            quality_status="PROVISIONAL",
            source_title="SRS Statistical Report 2024",
            source_url="https://censusindia.gov.in/nada/index.php/catalog/47152",
            source_release_version="SRS_STAT_2024",
        )

    def _request(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, str] | None = None,
        body: dict[str, Any] | None = None,
    ) -> tuple[int, Any]:
        query_string = urlencode(query or {}).encode("ascii")
        body_bytes = json.dumps(body).encode("utf-8") if body is not None else b""
        messages: list[dict[str, Any]] = []

        async def receive() -> dict[str, Any]:
            return {"type": "http.request", "body": body_bytes, "more_body": False}

        async def send(message: dict[str, Any]) -> None:
            messages.append(message)

        scope: dict[str, Any] = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": query_string,
            "headers": [(b"content-type", b"application/json")],
            "client": ("testclient", 50000),
            "server": ("testserver", 80),
        }
        asyncio.run(app(scope, receive, send))

        response_start = next(item for item in messages if item["type"] == "http.response.start")
        response_body = b"".join(
            item.get("body", b"")
            for item in messages
            if item["type"] == "http.response.body"
        )
        return response_start["status"], json.loads(response_body)

    def _period_query(self) -> dict[str, str]:
        return {
            "period_start": "2024-01-01",
            "period_end": "2024-12-31",
            "time_granularity": "YEAR",
        }

    def test_successful_single_geography_request(self) -> None:
        self.service.get_imr_for_geography.return_value = [self._observation()]

        status, body = self._request(
            "GET",
            "/api/v1/analytics/imr/Maharashtra",
            query=self._period_query(),
        )

        self.assertEqual(status, 200)
        self.assertEqual(body[0]["geography_name"], "Maharashtra")
        self.assertEqual(body[0]["source_release_version"], "SRS_STAT_2024")
        self.service.get_imr_for_geography.assert_called_once_with(
            "Maharashtra",
            self.period,
        )

    def test_successful_observation_list_request(self) -> None:
        self.service.list_imr_observations.return_value = [self._observation()]

        status, body = self._request(
            "GET",
            "/api/v1/analytics/imr",
            query=self._period_query(),
        )

        self.assertEqual(status, 200)
        self.assertEqual(body[0]["geography_name"], "Maharashtra")
        self.service.list_imr_observations.assert_called_once_with(self.period)

    def test_successful_comparison(self) -> None:
        self.service.compare_imr_geographies.return_value = [
            self._observation("Maharashtra"),
            self._observation("Karnataka"),
            self._observation("Gujarat"),
        ]
        request_body = {
            "geography_names": ["Maharashtra", "Karnataka", "Gujarat"],
            **self._period_query(),
        }

        status, body = self._request(
            "POST",
            "/api/v1/analytics/imr/compare",
            body=request_body,
        )

        self.assertEqual(status, 200)
        self.assertEqual(len(body), 3)
        self.service.compare_imr_geographies.assert_called_once_with(
            request_body["geography_names"],
            self.period,
        )

    def test_successful_statistics(self) -> None:
        expected = IMRStatistics(
            period=self.period,
            count=2,
            minimum=Decimal("18"),
            maximum=Decimal("20"),
            mean=Decimal("19"),
            median=Decimal("19"),
        )
        self.service.calculate_statistics.return_value = expected

        status, body = self._request(
            "GET",
            "/api/v1/analytics/imr/statistics",
            query=self._period_query(),
        )

        self.assertEqual(status, 200)
        self.assertEqual(body["count"], 2)
        self.assertEqual(body["mean"], "19")
        self.service.calculate_statistics.assert_called_once_with(self.period)

    def test_missing_geography_returns_404(self) -> None:
        self.service.compare_imr_geographies.side_effect = MissingGeographiesError(
            ["Unknown"]
        )

        status, body = self._request(
            "POST",
            "/api/v1/analytics/imr/compare",
            body={
                "geography_names": ["Unknown"],
                **self._period_query(),
            },
        )

        self.assertEqual(status, 404)
        self.assertIn("Unknown", body["detail"])

    def test_missing_single_geography_observation_returns_404(self) -> None:
        self.service.get_imr_for_geography.side_effect = NoIMRObservationsError(
            "No records"
        )

        status, body = self._request(
            "GET",
            "/api/v1/analytics/imr/Unknown",
            query=self._period_query(),
        )

        self.assertEqual(status, 404)
        self.assertEqual(body["detail"], "No records")

    def test_missing_imr_values_returns_422(self) -> None:
        self.service.calculate_statistics.side_effect = MissingIMRValuesError(
            "Null value"
        )

        status, body = self._request(
            "GET",
            "/api/v1/analytics/imr/statistics",
            query=self._period_query(),
        )

        self.assertEqual(status, 422)
        self.assertEqual(body["detail"], "Null value")

    def test_invalid_period_returns_422(self) -> None:
        status, body = self._request(
            "GET",
            "/api/v1/analytics/imr",
            query={
                "period_start": "2024-12-31",
                "period_end": "2024-01-01",
                "time_granularity": "YEAR",
            },
        )

        self.assertEqual(status, 422)
        self.service.list_imr_observations.assert_not_called()

    def test_database_error_is_not_returned_to_client(self) -> None:
        self.service.list_imr_observations.side_effect = psycopg.OperationalError(
            "sensitive connection detail"
        )

        status, body = self._request(
            "GET",
            "/api/v1/analytics/imr",
            query=self._period_query(),
        )

        self.assertEqual(status, 503)
        self.assertEqual(body["detail"], "Analytics database is unavailable.")
        self.assertNotIn("sensitive connection detail", json.dumps(body))
