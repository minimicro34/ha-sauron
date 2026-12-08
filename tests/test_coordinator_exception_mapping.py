"""Coordinator exception-mapping tests (Plan A v2 §4.3 — RC-4).

Verifies that SauronAuthError → ConfigEntryAuthFailed and
SauronTransientError → UpdateFailed at the coordinator layer, across
all three endpoint try/except blocks (primary, monthly, yearly).
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.sauron.api.exceptions import (
    SauronAuthError,
    SauronTransientError,
)
from custom_components.sauron.api.models import MeterInfo, MeterReading, SauronData
from custom_components.sauron.coordinator import SauronCoordinator


@pytest.fixture(autouse=True)
def mock_ha_side_effects(monkeypatch, recorder_writer):
    """Keep actual coordinator behavior, mocking only external HA writes."""
    monkeypatch.setattr("custom_components.sauron.coordinator.async_create_issue", MagicMock())
    monkeypatch.setattr("custom_components.sauron.coordinator.async_delete_issue", MagicMock())


def _make_coordinator(client: Any) -> SauronCoordinator:
    """Build the real HA coordinator with a mock entry and API client."""
    entry = MagicMock()
    entry.entry_id = "entry_1"
    entry.data = {"subscription_id": "SUB001"}
    entry.options = {}
    hass = MagicMock()
    hass.loop = asyncio.get_running_loop()
    hass.is_running = True
    hass.is_stopping = False
    hass.config.time_zone = "Europe/Paris"
    return SauronCoordinator(hass, client, entry)


def _ok_index_payload() -> dict[str, Any]:
    return {"indexValue": 100.0, "readingDate": "2026-06-15T00:00:00"}


class TestExceptionMappingPrimary:
    """Block 1 — last meter index (the mandatory data path)."""

    async def test_auth_error_raises_config_entry_auth_failed(self) -> None:
        client = AsyncMock()
        client.async_get_meter_last_index = AsyncMock(side_effect=SauronAuthError("bad creds"))

        coordinator = _make_coordinator(client)
        with pytest.raises(ConfigEntryAuthFailed):
            await coordinator._async_update_data()

    async def test_transient_error_raises_update_failed_not_auth(self) -> None:
        client = AsyncMock()
        client.async_get_meter_last_index = AsyncMock(
            side_effect=SauronTransientError("/auth flaky")
        )

        coordinator = _make_coordinator(client)
        with pytest.raises(UpdateFailed):
            await coordinator._async_update_data()
        assert coordinator.data is None
        assert coordinator.update_interval == timedelta(minutes=2)


class TestExceptionMappingMonthlyEnrichment:
    """Block 2 — monthly endpoint (enrichment, non-fatal except for auth)."""

    async def test_auth_error_on_monthly_raises_config_entry_auth_failed(self) -> None:
        client = AsyncMock()
        client.async_get_meter_last_index = AsyncMock(return_value=_ok_index_payload())
        client.async_get_monthly = AsyncMock(side_effect=SauronAuthError("bad creds"))
        client.async_get_yearly = AsyncMock(return_value={"consumptions": []})

        coordinator = _make_coordinator(client)
        with pytest.raises(ConfigEntryAuthFailed):
            await coordinator._async_update_data()

    async def test_transient_error_on_monthly_keeps_primary_data(self) -> None:
        client = AsyncMock()
        client.async_get_meter_last_index = AsyncMock(return_value=_ok_index_payload())
        client.async_get_monthly = AsyncMock(
            side_effect=SauronTransientError("SAUR backend hiccup")
        )
        client.async_get_yearly = AsyncMock(return_value={"consumptions": []})

        coordinator = _make_coordinator(client)
        data = await coordinator._async_update_data()

        # Primary data is preserved; enrichment fields stay None.
        assert data.latest_reading.value_m3 == 100.0
        assert data.estimated_index_m3 is None
        assert data.daily_liters is None
        assert data.weekly_m3 is None
        assert data.monthly_m3 is None
        assert coordinator.update_interval == timedelta(minutes=2)


class TestExceptionMappingYearlyEnrichment:
    """Block 3 — yearly endpoint (enrichment, non-fatal except for auth)."""

    async def test_transient_error_on_yearly_keeps_primary_data(self) -> None:
        client = AsyncMock()
        client.async_get_meter_last_index = AsyncMock(return_value=_ok_index_payload())
        client.async_get_monthly = AsyncMock(return_value={"consumptions": []})
        client.async_get_yearly = AsyncMock(side_effect=SauronTransientError("transient yearly"))

        coordinator = _make_coordinator(client)
        data = await coordinator._async_update_data()

        assert data.latest_reading.value_m3 == 100.0
        assert data.yearly_m3 is None


class TestEstimatedIndexBackoff:
    """Transient monthly failures shorten polling without losing the last estimate."""

    async def test_backoff_progression_and_previous_value(self) -> None:
        coordinator = _make_coordinator(AsyncMock())
        reading = MeterReading(
            subscription_id="SUB001",
            value_m3=100.0,
            reading_date=MagicMock(),
            fetched_at=MagicMock(),
        )
        coordinator.data = SauronData(
            meter_info=MeterInfo("SUB001", "", "", None),
            latest_reading=reading,
            estimated_index_m3=123.456,
        )
        err = SauronTransientError("HTTP 503: unavailable")

        assert coordinator._estimated_index_transient_failure("SUB001", 2026, 6, err) == 123.456
        assert coordinator.update_interval == timedelta(minutes=2)

        assert coordinator._estimated_index_transient_failure("SUB001", 2026, 6, err) == 123.456
        assert coordinator.update_interval == timedelta(minutes=5)

        assert coordinator._estimated_index_transient_failure("SUB001", 2026, 6, err) == 123.456
        assert coordinator.update_interval == timedelta(minutes=10)

        assert coordinator._estimated_index_transient_failure("SUB001", 2026, 6, err) == 123.456
        assert coordinator.update_interval == timedelta(minutes=10)

    async def test_recovery_restores_normal_interval(self) -> None:
        coordinator = _make_coordinator(AsyncMock())
        coordinator._estimated_index_failures = 3
        coordinator.update_interval = timedelta(minutes=10)

        coordinator._estimated_index_recovered("SUB001")

        assert coordinator._estimated_index_failures == 0
        assert coordinator.update_interval == coordinator._normal_update_interval


class TestMonthlyHttp500Retry:
    """HTTP 500 is retried once; other transient failures retain backoff."""

    async def test_http_500_then_success_recovers_without_backoff(self, caplog) -> None:
        caplog.set_level(logging.DEBUG, logger="custom_components.sauron.coordinator")
        client = AsyncMock()
        client.async_get_monthly = AsyncMock(
            side_effect=[
                SauronTransientError("HTTP 500: "),
                {"consumptions": [{"rangeType": "Day", "startDate": "2026-06-16", "value": 0.25}]},
            ]
        )
        coordinator = _make_coordinator(client)
        reading = MeterReading("SUB001", 100.0, datetime(2026, 6, 15).date(), MagicMock())
        with patch(
            "custom_components.sauron.coordinator.asyncio.sleep",
            new_callable=AsyncMock,
        ) as sleep:
            result = await coordinator._async_estimated_index(
                "SUB001", reading, datetime(2026, 6, 16).date()
            )
        assert result == 100.25
        assert "returned HTTP 500; retrying once" in caplog.text
        assert client.async_get_monthly.await_count == 2
        sleep.assert_awaited_once_with(2)
        assert coordinator._estimated_index_failures == 0
        assert coordinator.update_interval == coordinator._normal_update_interval

    async def test_second_http_500_preserves_previous_estimate(self) -> None:
        client = AsyncMock()
        client.async_get_monthly = AsyncMock(side_effect=SauronTransientError("HTTP 500: "))
        coordinator = _make_coordinator(client)
        reading = MeterReading("SUB001", 100.0, datetime(2026, 6, 15).date(), MagicMock())
        coordinator.data = SauronData(
            meter_info=MeterInfo("SUB001", "", "", None),
            latest_reading=reading,
            estimated_index_m3=101.5,
        )
        with patch("custom_components.sauron.coordinator.asyncio.sleep", new_callable=AsyncMock):
            result = await coordinator._async_estimated_index(
                "SUB001", reading, datetime(2026, 6, 16).date()
            )
        assert result == 101.5
        assert client.async_get_monthly.await_count == 2
        assert coordinator.update_interval == timedelta(minutes=2)

    async def test_non_500_transient_not_retried(self) -> None:
        client = AsyncMock()
        client.async_get_monthly = AsyncMock(
            side_effect=SauronTransientError("HTTP 503: unavailable")
        )
        coordinator = _make_coordinator(client)
        reading = MeterReading("SUB001", 100.0, datetime(2026, 6, 15).date(), MagicMock())
        with patch(
            "custom_components.sauron.coordinator.asyncio.sleep",
            new_callable=AsyncMock,
        ) as sleep:
            result = await coordinator._async_estimated_index(
                "SUB001", reading, datetime(2026, 6, 16).date()
            )
        assert result is None
        assert client.async_get_monthly.await_count == 1
        sleep.assert_not_awaited()

    async def test_auth_failure_on_retry_propagates(self) -> None:
        client = AsyncMock()
        client.async_get_monthly = AsyncMock(
            side_effect=[
                SauronTransientError("HTTP 500: "),
                SauronAuthError("expired"),
            ]
        )
        coordinator = _make_coordinator(client)
        reading = MeterReading("SUB001", 100.0, datetime(2026, 6, 15).date(), MagicMock())
        with patch("custom_components.sauron.coordinator.asyncio.sleep", new_callable=AsyncMock):
            with pytest.raises(ConfigEntryAuthFailed):
                await coordinator._async_estimated_index(
                    "SUB001", reading, datetime(2026, 6, 16).date()
                )
        assert client.async_get_monthly.await_count == 2


async def test_independent_backoff_recovery():
    coordinator = _make_coordinator(AsyncMock())
    error = SauronTransientError("HTTP 503: unavailable")
    coordinator._estimated_index_transient_failure("SUB001", 2026, 6, error)
    coordinator._recorder_transient_failure(error)
    deadline = coordinator._recorder_retry_at
    coordinator._estimated_index_recovered("SUB001")
    assert coordinator._recorder_retry_at == deadline
    assert coordinator._recorder_failures == 1
    assert coordinator.update_interval <= timedelta(minutes=2)
    coordinator._estimated_index_transient_failure("SUB001", 2026, 6, error)
    coordinator._recorder_recovered()
    assert coordinator._estimated_index_failures == 1
    assert coordinator._recorder_retry_at is None
    assert coordinator.update_interval == timedelta(minutes=2)
    coordinator._estimated_index_recovered("SUB001")
    assert coordinator.update_interval == coordinator._normal_update_interval


async def test_recorder_startup_grace(caplog):
    coordinator = _make_coordinator(AsyncMock())
    caplog.set_level(logging.DEBUG, logger="custom_components.sauron.coordinator")
    error = SauronTransientError("HTTP 503: unavailable")
    coordinator._recorder_transient_failure(error)
    assert not coordinator._recorder_warning_emitted
    assert not any(record.levelno >= logging.WARNING for record in caplog.records)
    coordinator._startup_grace_until = datetime.now(UTC) - timedelta(seconds=1)
    coordinator._recorder_transient_failure(error)
    assert coordinator._recorder_warning_emitted
    assert sum(record.levelno == logging.WARNING for record in caplog.records) == 1


class TestPrimaryBackoff:
    """The mandatory endpoint retries independently without fake successful data."""

    @pytest.mark.parametrize(
        "message",
        [
            "SAUR endpoint last rejected fresh token (HTTP 401)",
            "SAUR endpoint last rejected fresh token (HTTP 403)",
            "HTTP 503: unavailable",
            "Network error: timeout",
        ],
    )
    async def test_backoff_preserves_snapshot_and_warns_once(
        self, mock_saur_data, caplog, message
    ) -> None:
        caplog.set_level(logging.DEBUG, logger="custom_components.sauron.coordinator")
        client = AsyncMock()
        client.async_get_meter_last_index.side_effect = SauronTransientError(message)
        coordinator = _make_coordinator(client)
        coordinator.data = mock_saur_data
        coordinator._startup_grace_until = datetime.now(UTC) - timedelta(seconds=1)

        for minutes in (2, 5, 10, 10):
            with pytest.raises(UpdateFailed, match=f"retrying in {minutes} minutes"):
                await coordinator._async_update_data()
            assert coordinator.update_interval == timedelta(minutes=minutes)
            assert coordinator.data is mock_saur_data
            assert (
                coordinator.data.latest_reading.fetched_at
                == mock_saur_data.latest_reading.fetched_at
            )

        client.async_get_monthly.assert_not_awaited()
        client.async_get_yearly.assert_not_awaited()
        warnings = [record for record in caplog.records if record.levelno == logging.WARNING]
        assert len(warnings) == 1
        assert "retrying in 2 minutes" in warnings[0].getMessage()
        assert not any(record.levelno >= logging.ERROR for record in caplog.records)

    async def test_native_failure_and_recovery_without_duplicate_error(
        self, mock_saur_data, caplog
    ) -> None:
        caplog.set_level(logging.DEBUG, logger="custom_components.sauron.coordinator")
        client = AsyncMock()
        client.async_get_meter_last_index.side_effect = [
            SauronTransientError("HTTP 401: fresh token rejected"),
            _ok_index_payload(),
        ]
        client.async_get_monthly.return_value = {"consumptions": []}
        client.async_get_yearly.return_value = {"consumptions": []}
        coordinator = _make_coordinator(client)
        coordinator.data = mock_saur_data
        coordinator._startup_grace_until = datetime.now(UTC) - timedelta(seconds=1)
        coordinator._async_estimated_index = AsyncMock(return_value=100.0)
        coordinator._async_refresh_recorder_history = AsyncMock()
        coordinator._publish_dated_statistics = AsyncMock()

        await coordinator.async_refresh()
        assert not coordinator.last_update_success
        assert isinstance(coordinator.last_exception, UpdateFailed)
        assert not isinstance(coordinator.last_exception, ConfigEntryAuthFailed)
        assert coordinator.data is mock_saur_data
        assert coordinator.update_interval == timedelta(minutes=2)
        coordinator._async_refresh_recorder_history.assert_not_awaited()
        coordinator._publish_dated_statistics.assert_not_awaited()
        assert sum(record.levelno == logging.WARNING for record in caplog.records) == 1
        assert not any(record.levelno >= logging.ERROR for record in caplog.records)

        await coordinator.async_refresh()
        assert coordinator.last_update_success
        assert coordinator.data.latest_reading.value_m3 == 100.0
        assert coordinator.data.latest_reading.fetched_at > mock_saur_data.latest_reading.fetched_at
        assert coordinator._primary_failures == 0
        assert coordinator.update_interval == coordinator._normal_update_interval
        assert (
            sum(
                record.levelno == logging.INFO and "data recovered" in record.getMessage()
                for record in caplog.records
            )
            == 1
        )

    async def test_primary_backoff_takes_precedence_over_overdue_secondary_paths(
        self, mock_saur_data
    ) -> None:
        coordinator = _make_coordinator(AsyncMock())
        coordinator.data = mock_saur_data
        error = SauronTransientError("HTTP 503: unavailable")
        coordinator._estimated_index_transient_failure("SUB001", 2026, 6, error)
        coordinator._recorder_transient_failure(error)
        coordinator._recorder_retry_at = datetime.now(UTC) - timedelta(seconds=10)
        recorder_deadline = coordinator._recorder_retry_at

        for minutes in (2, 5, 10, 10):
            coordinator._primary_transient_failure("SUB001", error)
            assert coordinator.update_interval == timedelta(minutes=minutes)
            assert coordinator._estimated_index_failures == 1
            assert coordinator._recorder_failures == 1
            assert coordinator._recorder_retry_at == recorder_deadline

        coordinator._primary_recovered("SUB001")
        assert coordinator._primary_failures == 0
        assert coordinator._recorder_retry_at == recorder_deadline
        assert coordinator.update_interval == timedelta(seconds=1)

        coordinator._recorder_recovered()
        assert coordinator.update_interval == timedelta(minutes=2)
        coordinator._estimated_index_recovered("SUB001")
        assert coordinator.update_interval == coordinator._normal_update_interval

    async def test_startup_grace_escalation_and_new_incident(self, mock_saur_data, caplog) -> None:
        coordinator = _make_coordinator(AsyncMock())
        coordinator.data = mock_saur_data
        caplog.set_level(logging.DEBUG, logger="custom_components.sauron.coordinator")
        error = SauronTransientError("HTTP 503: unavailable")

        coordinator._primary_transient_failure("SUB001", error)
        assert not any(record.levelno >= logging.WARNING for record in caplog.records)
        coordinator._startup_grace_until = datetime.now(UTC) - timedelta(seconds=1)
        coordinator._primary_transient_failure("SUB001", error)
        coordinator._primary_outage_since = datetime.now(UTC) - timedelta(hours=1)
        coordinator._primary_transient_failure("SUB001", error)
        coordinator._primary_transient_failure("SUB001", error)
        assert sum(record.levelno == logging.WARNING for record in caplog.records) == 1
        assert sum(record.levelno == logging.ERROR for record in caplog.records) == 1

        coordinator._primary_recovered("SUB001")
        assert coordinator._primary_outage_since is None
        coordinator._primary_transient_failure("SUB001", error)
        assert sum(record.levelno == logging.WARNING for record in caplog.records) == 2

    async def test_real_auth_failure_after_transient_still_requests_reauth(
        self, mock_saur_data, caplog
    ) -> None:
        caplog.set_level(logging.WARNING, logger="custom_components.sauron.coordinator")
        client = AsyncMock()
        client.async_get_meter_last_index.side_effect = [
            SauronTransientError("HTTP 503: unavailable"),
            SauronAuthError("Invalid SAUR credentials"),
        ]
        coordinator = _make_coordinator(client)
        coordinator.data = mock_saur_data
        coordinator._startup_grace_until = datetime.now(UTC) - timedelta(seconds=1)

        await coordinator.async_refresh()
        assert not coordinator.last_update_success
        with pytest.raises(ConfigEntryAuthFailed):
            await coordinator._async_update_data()
        assert sum(record.levelno == logging.ERROR for record in caplog.records) == 1
        assert "Invalid SAUR credentials" in caplog.text

    def test_log_filter_does_not_hide_unrelated_native_errors(self, caplog) -> None:
        logger = logging.getLogger("custom_components.sauron.coordinator")
        caplog.set_level(logging.ERROR, logger=logger.name)
        logger.error("Error fetching %s data: %s", "SAURon", UpdateFailed("invalid payload"))
        assert "invalid payload" in caplog.text
