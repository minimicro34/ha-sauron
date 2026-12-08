"""Recorder publication safety tests with targeted Home Assistant Recorder mocks."""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.sauron.api.exceptions import SauronTransientError
from custom_components.sauron.coordinator import SauronCoordinator


def _coordinator(anchor=None, running=True, payload=None, ledger=None):
    entry_data = {"subscription_id": "SUB001"}
    if anchor is not None:
        entry_data["_dated_statistics_anchor"] = anchor
    if ledger is not None:
        entry_data["_dated_statistics_daily_ledger"] = ledger
    entry = SimpleNamespace(
        entry_id="TEST_ENTRY",
        data=entry_data,
        options={},
    )
    hass = SimpleNamespace(
        is_running=running,
        config=SimpleNamespace(time_zone="Europe/Paris"),
        config_entries=SimpleNamespace(async_update_entry=MagicMock()),
    )
    coordinator = object.__new__(SauronCoordinator)
    coordinator.config_entry = entry
    coordinator.hass = hass
    coordinator._recorder_retry_at = None
    coordinator._recorder_failures = 0
    coordinator._recorder_warning_emitted = False
    coordinator._estimated_index_failures = 0
    coordinator._primary_failures = 0
    coordinator._estimated_index_warning_emitted = False
    coordinator._normal_update_interval = timedelta(hours=1)
    coordinator._startup_grace_until = datetime.now(UTC) - timedelta(minutes=1)
    coordinator._monthly_index_payloads = payload
    return coordinator, entry, hass


@pytest.mark.asyncio
async def test_recorder_empty_payload_does_not_write(recorder_writer):
    coordinator, _, hass = _coordinator(payload=[{"consumptions": []}])
    await coordinator._publish_dated_statistics(date(2026, 10, 10), date(2026, 10, 11))
    recorder_writer.assert_not_called()
    hass.config_entries.async_update_entry.assert_not_called()


@pytest.mark.asyncio
async def test_recorder_import_persists_anchor_after_validation(recorder_writer):
    payload = [
        {
            "consumptions": [
                {"rangeType": "Day", "startDate": "2026-10-11", "value": 0.9},
            ]
        }
    ]
    coordinator, entry, hass = _coordinator(payload=payload)
    await coordinator._publish_dated_statistics(date(2026, 10, 10), date(2026, 10, 11))
    recorder_writer.assert_called_once()
    args = recorder_writer.call_args.args
    assert args[1]["statistic_id"] == "sauron:daily_water_test_entry"
    assert args[2][0]["sum"] == 0.9
    hass.config_entries.async_update_entry.assert_called_once()
    assert entry.data.get("_dated_statistics_daily_ledger") is None
    saved_data = hass.config_entries.async_update_entry.call_args.kwargs["data"]
    assert saved_data["_dated_statistics_daily_ledger"] == {"2026-10-11": 0.9}


@pytest.mark.asyncio
async def test_recorder_legacy_anchor_without_ledger_does_not_write(recorder_writer):
    coordinator, _, hass = _coordinator(
        anchor="2026-10-09",
        payload=[{"consumptions": [{"rangeType": "Day", "startDate": "2026-10-11", "value": 0.9}]}],
    )
    await coordinator._publish_dated_statistics(date(2026, 10, 10), date(2026, 10, 11))
    recorder_writer.assert_not_called()
    hass.config_entries.async_update_entry.assert_not_called()


@pytest.mark.asyncio
async def test_recorder_incomplete_history_does_not_write_or_persist(recorder_writer):
    coordinator, _, hass = _coordinator(
        payload=[{"consumptions": [{"rangeType": "Day", "startDate": "2026-10-12", "value": 0.9}]}],
    )
    await coordinator._publish_dated_statistics(date(2026, 10, 10), date(2026, 10, 12))
    recorder_writer.assert_not_called()
    hass.config_entries.async_update_entry.assert_not_called()


@pytest.mark.asyncio
async def test_recorder_continues_after_physical_reading(recorder_writer) -> None:
    coordinator, _, hass = _coordinator(
        ledger={"2026-10-11": 0.9, "2026-10-12": 0.2},
        payload=[
            {
                "consumptions": [
                    {"rangeType": "Day", "startDate": "2026-10-13", "value": 0.3},
                ]
            }
        ],
    )
    await coordinator._publish_dated_statistics(date(2026, 10, 12), date(2026, 10, 13))
    recorder_writer.assert_called_once()
    rows = recorder_writer.call_args.args[2]
    assert [row["sum"] for row in rows] == [0.9, 1.1, 1.4]
    saved_data = hass.config_entries.async_update_entry.call_args.kwargs["data"]
    assert saved_data["_dated_statistics_daily_ledger"]["2026-10-13"] == 0.3


@pytest.mark.asyncio
async def test_recorder_rejects_gap_between_readings(recorder_writer) -> None:
    coordinator, _, hass = _coordinator(
        ledger={"2026-10-11": 0.9},
        payload=[
            {
                "consumptions": [
                    {"rangeType": "Day", "startDate": "2026-10-15", "value": 0.3},
                ]
            }
        ],
    )
    await coordinator._publish_dated_statistics(date(2026, 10, 14), date(2026, 10, 15))
    recorder_writer.assert_not_called()
    hass.config_entries.async_update_entry.assert_not_called()


@pytest.mark.asyncio
async def test_delayed_days_bridge_new_physical_reading(recorder_writer) -> None:
    coordinator, _, hass = _coordinator(
        ledger={"2026-09-29": 0.4, "2026-09-30": 0.5},
    )
    coordinator._client = SimpleNamespace(
        async_get_monthly=AsyncMock(
            return_value={
                "consumptions": [
                    {"rangeType": "Day", "startDate": "2026-10-01", "value": 0.2},
                    {"rangeType": "Day", "startDate": "2026-10-02", "value": 0.3},
                ]
            }
        )
    )
    await coordinator._async_refresh_recorder_history(
        "SUB001", date(2026, 10, 2), date(2026, 10, 3)
    )
    assert coordinator._client.async_get_monthly.await_count == 2
    await coordinator._publish_dated_statistics(date(2026, 10, 2), date(2026, 10, 3))
    rows = recorder_writer.call_args.args[2]
    assert [row["sum"] for row in rows] == [0.4, 0.9, 1.1, 1.4]
    saved_data = hass.config_entries.async_update_entry.call_args.kwargs["data"]
    assert saved_data["_dated_statistics_daily_ledger"]["2026-10-01"] == 0.2


@pytest.mark.asyncio
async def test_failed_backfill_preserves_existing_ledger(recorder_writer) -> None:
    coordinator, entry, hass = _coordinator(
        ledger={"2026-09-30": 0.5},
    )
    coordinator._client = SimpleNamespace(
        async_get_monthly=AsyncMock(side_effect=RuntimeError("SAUR unavailable"))
    )
    await coordinator._async_refresh_recorder_history(
        "SUB001", date(2026, 10, 2), date(2026, 10, 3)
    )
    assert coordinator._monthly_index_payloads is None
    await coordinator._publish_dated_statistics(date(2026, 10, 2), date(2026, 10, 3))
    recorder_writer.assert_not_called()
    hass.config_entries.async_update_entry.assert_not_called()
    assert entry.data["_dated_statistics_daily_ledger"] == {"2026-09-30": 0.5}


@pytest.mark.asyncio
async def test_unchanged_ledger_skips_recorder_import(recorder_writer) -> None:
    coordinator, _, hass = _coordinator(
        ledger={"2026-10-11": 0.9, "2026-10-12": 0.2},
        payload=[
            {
                "consumptions": [
                    {"rangeType": "Day", "startDate": "2026-10-11", "value": 0.9},
                    {"rangeType": "Day", "startDate": "2026-10-12", "value": 0.2},
                ]
            }
        ],
    )
    await coordinator._publish_dated_statistics(date(2026, 10, 10), date(2026, 10, 12))
    recorder_writer.assert_not_called()
    hass.config_entries.async_update_entry.assert_not_called()


@pytest.mark.asyncio
async def test_corrected_day_reimports_complete_cumulative_series(recorder_writer) -> None:
    coordinator, _, hass = _coordinator(
        ledger={"2026-10-11": 0.9, "2026-10-12": 0.2},
        payload=[
            {
                "consumptions": [
                    {"rangeType": "Day", "startDate": "2026-10-11", "value": 1.1},
                    {"rangeType": "Day", "startDate": "2026-10-12", "value": 0.2},
                ]
            }
        ],
    )
    await coordinator._publish_dated_statistics(date(2026, 10, 10), date(2026, 10, 12))
    recorder_writer.assert_called_once()
    rows = recorder_writer.call_args.args[2]
    assert [row["sum"] for row in rows] == [1.1, 1.3]
    saved_data = hass.config_entries.async_update_entry.call_args.kwargs["data"]
    assert saved_data["_dated_statistics_daily_ledger"]["2026-10-11"] == 1.1


@pytest.mark.asyncio
async def test_recorder_backoff_and_recovery(caplog):
    coordinator, _, hass = _coordinator()
    fetch = AsyncMock(side_effect=SauronTransientError("HTTP 500:"))
    coordinator._client = SimpleNamespace(async_get_monthly=fetch)
    args = ("SUB001", date(2026, 10, 2), date(2026, 10, 3))
    with caplog.at_level("DEBUG"):
        await coordinator._async_refresh_recorder_history(*args)
        assert coordinator.update_interval == timedelta(minutes=2)
        await coordinator._async_refresh_recorder_history(*args)
        assert fetch.await_count == 1
        for minutes in (5, 10, 10):
            coordinator._recorder_retry_at = datetime.now(UTC) - timedelta(seconds=1)
            await coordinator._async_refresh_recorder_history(*args)
            assert coordinator.update_interval == timedelta(minutes=minutes)
        assert coordinator._monthly_index_payloads is None
        hass.config_entries.async_update_entry.assert_not_called()
        coordinator._recorder_retry_at = datetime.now(UTC) - timedelta(seconds=1)
        fetch.side_effect = None
        fetch.return_value = {"consumptions": []}
        await coordinator._async_refresh_recorder_history(*args)
    assert coordinator._recorder_failures == 0
    assert coordinator.update_interval == timedelta(hours=1)
    assert (
        sum(
            record.levelname == "WARNING" and "SAUR Recorder history" in record.message
            for record in caplog.records
        )
        == 1
    )
    assert any(
        record.levelname == "INFO" and "SAUR Recorder history recovered" in record.message
        for record in caplog.records
    )
