"""Read-only preparation of a historical SAUR daily-consumption import.

This module deliberately does NOT modify Recorder or the persisted daily ledger.
Historical sums must be reconciled before any backfill is enabled.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from itertools import pairwise
from math import isclose, isfinite
from typing import TYPE_CHECKING, Any

from .api.exceptions import SauronTransientError
from .statistics import build_ledger_statistics

_LOGGER = logging.getLogger(__name__)

if TYPE_CHECKING:
    from collections.abc import Iterator

    from .api import SauronApiClient


@dataclass(frozen=True)
class HistoricalPreview:
    """Validated daily data and coverage for a requested historical interval."""

    start: date
    end: date
    values: dict[str, float]
    missing_days: tuple[str, ...]
    conflicts_with_ledger: dict[str, tuple[float, float]]

    @property
    def available_ranges(self) -> tuple[tuple[str, str], ...]:
        """Contiguous intervals actually returned by SAUR, without inventing zeros."""
        days = sorted(date.fromisoformat(key) for key in self.values)
        if not days:
            return ()
        ranges: list[tuple[str, str]] = []
        first = previous = days[0]
        for day in days[1:]:
            if day - previous != timedelta(days=1):
                ranges.append((first.isoformat(), previous.isoformat()))
                first = day
            previous = day
        ranges.append((first.isoformat(), previous.isoformat()))
        return tuple(ranges)

    @property
    def complete(self) -> bool:
        """Whether every requested day is explicitly represented."""
        return not self.missing_days and not self.conflicts_with_ledger


def _months(start: date, end: date) -> Iterator[tuple[int, int]]:
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        yield year, month
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def preview_monthly_payloads(
    payloads: list[dict[str, Any]],
    start: date,
    end: date,
    existing: dict[str, float] | None = None,
) -> HistoricalPreview:
    """Validate daily readings without converting missing days to zero.

    Repeated identical dates are fine; contradictory dates, negative/non-finite
    values and malformed API responses fail closed.
    """
    if start > end:
        raise ValueError("Historical start must not exceed end")
    values: dict[str, float] = {}
    for payload in payloads:
        if not isinstance(payload, dict):
            raise ValueError("Invalid historical SAUR response")
        entries = payload.get("consumptions")
        if not isinstance(entries, list):
            raise ValueError("Invalid historical SAUR response")
        for item in entries:
            if not isinstance(item, dict) or item.get("rangeType") != "Day":
                continue
            try:
                day = date.fromisoformat(str(item["startDate"])[:10])
                volume = float(item["value"])
            except (KeyError, TypeError, ValueError) as err:
                raise ValueError("Invalid historical SAUR daily reading") from err
            if not isfinite(volume) or volume < 0:
                raise ValueError("Invalid historical SAUR daily volume")
            if not start <= day <= end:
                continue
            key = day.isoformat()
            if key in values and values[key] != volume:
                raise ValueError(f"Conflicting historical SAUR reading for {key}")
            values[key] = volume

    missing: list[str] = []
    day = start
    while day <= end:
        key = day.isoformat()
        if key not in values:
            missing.append(key)
        day += timedelta(days=1)

    conflicts = {
        key: (float(old), value)
        for key, value in values.items()
        if (old := (existing or {}).get(key)) is not None and float(old) != value
    }
    return HistoricalPreview(start, end, values, tuple(missing), conflicts)


async def fetch_historical_preview(
    client: SauronApiClient,
    subscription_id: str,
    start: date,
    end: date,
    existing: dict[str, float] | None = None,
) -> HistoricalPreview:
    """Fetch historical months sequentially; never write to Home Assistant.

    SAUR's monthly endpoint must be verified to expose Day records for older
    years before any Recorder import can be implemented.
    """
    if start > end:
        raise ValueError("Historical start must not exceed end")
    payloads = []
    for year, month in _months(start, end):
        for attempt in range(3):
            try:
                payload = await client.async_get_monthly(subscription_id, year, month)
                payloads.append(payload)
                break
            except SauronTransientError:
                if attempt == 2:
                    _LOGGER.warning(
                        "SAUR historical fetch failed after 3 attempts for %04d-%02d",
                        year,
                        month,
                    )
                    raise
                await asyncio.sleep(2**attempt)
    return preview_monthly_payloads(payloads, start, end, existing)


def summarize_historical_coverage(
    preview: HistoricalPreview,
    existing: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Summarize a multi-month read-only preview and actual ledger overlap."""
    ledger = existing or {}
    months: list[dict[str, Any]] = []
    for year, month in _months(preview.start, preview.end):
        first = max(preview.start, date(year, month, 1))
        next_month = date(year + (month == 12), month % 12 + 1, 1)
        last = min(preview.end, next_month - timedelta(days=1))
        days = [
            (first + timedelta(days=offset)).isoformat()
            for offset in range((last - first).days + 1)
        ]
        returned = sum(day in preview.values for day in days)
        months.append(
            {
                "month": f"{year:04d}-{month:02d}",
                "expected_days": len(days),
                "returned_days": returned,
                "missing_days": len(days) - returned,
                "ledger_overlap_days": sum(day in ledger and day in preview.values for day in days),
                "ledger_conflicts": sum(day in preview.conflicts_with_ledger for day in days),
            }
        )
    overlaps = sorted(set(preview.values).intersection(ledger))
    return {
        "start": preview.start.isoformat(),
        "end": preview.end.isoformat(),
        "expected_days": (preview.end - preview.start).days + 1,
        "returned_days": len(preview.values),
        "missing_days_count": len(preview.missing_days),
        "missing_days": list(preview.missing_days),
        "available_ranges": [list(item) for item in preview.available_ranges],
        "months": months,
        "ledger_available": bool(ledger),
        "ledger_days": len(ledger),
        "ledger_first_day": min(ledger) if ledger else None,
        "ledger_last_day": max(ledger) if ledger else None,
        "ledger_overlap_days": len(overlaps),
        "ledger_conflicts": {
            key: {"existing": old, "received": new}
            for key, (old, new) in preview.conflicts_with_ledger.items()
        },
        "recorder_verified": False,
        "recorder_note": (
            "Recorder long-term statistics are NOT compared by this action. "
            "Ledger overlap alone cannot establish Recorder consistency."
        ),
        "complete": preview.complete,
        "read_only": True,
    }


def plan_historical_backfill(
    preview: HistoricalPreview,
    ledger: dict[str, float],
    recorder_rows: list[dict[str, Any]],
    timezone: tzinfo,
) -> dict[str, Any]:
    """Build a fail-closed backfill plan without writing to Recorder.

    Existing daily states are preserved while all cumulative sums are rebased
    forwards, including the existing ledger, in one Recorder import task.
    """
    if not preview.complete or not preview.values or not ledger:
        raise ValueError("Incomplete historical data or missing existing ledger")
    history_end = date.fromisoformat(max(preview.values))
    ledger_start = date.fromisoformat(min(ledger))
    if history_end + timedelta(days=1) != ledger_start:
        raise ValueError("History must end exactly one day before the existing ledger")
    if set(preview.values).intersection(ledger):
        raise ValueError("Historical import must not overlap the existing ledger")

    ordered_days = sorted(date.fromisoformat(key) for key in ledger)
    if any(right - left != timedelta(days=1) for left, right in pairwise(ordered_days)):
        raise ValueError("Existing ledger has missing days")
    expected = build_ledger_statistics(ledger, timezone)
    if len(recorder_rows) != len(expected):
        raise ValueError("Recorder row count differs from the existing ledger")
    for actual, wanted in zip(recorder_rows, expected, strict=True):
        if actual.get("start") != wanted["start"]:
            raise ValueError("Recorder timestamps differ from the existing ledger")
        for key in ("state", "sum"):
            value = actual.get(key)
            if not isinstance(value, (float, int)) or not isclose(
                float(value), float(wanted[key]), rel_tol=0, abs_tol=0.000001
            ):
                raise ValueError(f"Recorder {key} differs from the existing ledger")

    total_history = round(sum(preview.values.values()), 6)
    cumulative = 0.0
    historical_rows: list[dict[str, Any]] = []
    for day_text, volume in sorted(preview.values.items()):
        day = date.fromisoformat(day_text)
        cumulative = round(cumulative + volume, 6)
        historical_rows.append(
            {
                "start": datetime.combine(day, time(23), tzinfo=timezone).astimezone(UTC),
                "state": round(volume, 6),
                "sum": cumulative,
            }
        )
    if not isclose(cumulative, total_history, rel_tol=0, abs_tol=0.000001):
        raise ValueError("Historical cumulative sum does not match history total")
    rebased_existing = [
        {**row, "sum": round(float(row["sum"]) + total_history, 6)} for row in expected
    ]
    return {
        "historical_days": len(historical_rows),
        "existing_days": len(expected),
        "historical_total_m3": total_history,
        "historical_rows": historical_rows,
        "rebased_existing_rows": rebased_existing,
        "existing_states_unchanged": True,
        "existing_rows_unchanged": False,
        "recorder_verified": True,
    }


def plan_positive_baseline_repair(
    historical_rows: list[dict[str, Any]],
    existing_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build a read-only rebase proposal; do not mutate or write Recorder.

    Recorder's Energy dashboard interprets the initial negative cumulative sum
    as negative consumption. Shifting *only* historical rows would create a
    discontinuity at the existing-ledger boundary, so both segments must be
    shifted by the same constant. Applying this proposal requires a separately
    reviewed Recorder migration with an atomic backup/rollback strategy.
    """
    if not historical_rows or not existing_rows:
        raise ValueError("Both historical and existing Recorder rows are required")
    combined = [*historical_rows, *existing_rows]
    if any(
        not isinstance(row.get("start"), datetime)
        or not isinstance(row.get("state"), (int, float))
        or not isinstance(row.get("sum"), (int, float))
        or not isfinite(float(row["state"]))
        or not isfinite(float(row["sum"]))
        or float(row["state"]) < 0
        for row in combined
    ):
        raise ValueError("Invalid Recorder rows for baseline repair")
    if any(left["start"] >= right["start"] for left, right in pairwise(combined)):
        raise ValueError("Recorder rows are not strictly chronological")
    if not isclose(float(historical_rows[-1]["sum"]), 0.0, rel_tol=0, abs_tol=0.000001):
        raise ValueError("Historical sum does not join the original zero baseline")

    # The first imported row already includes the first day's consumption.
    offset = round(float(historical_rows[0]["state"]) - float(historical_rows[0]["sum"]), 6)
    if offset <= 0:
        raise ValueError("No negative historical baseline requiring repair")
    rebased = [{**row, "sum": round(float(row["sum"]) + offset, 6)} for row in combined]
    if any(
        not isclose(
            float(right["sum"]) - float(left["sum"]),
            float(right["state"]),
            rel_tol=0,
            abs_tol=0.000002,
        )
        for left, right in pairwise(rebased)
    ):
        raise ValueError("Recorder cumulative deltas do not match daily states")
    if not isclose(
        float(rebased[0]["sum"]),
        float(rebased[0]["state"]),
        rel_tol=0,
        abs_tol=0.000001,
    ):
        raise ValueError("Rebased first sum does not match first-day consumption")
    return {
        "read_only": True,
        "recorder_write_completed": False,
        "offset_m3": offset,
        "historical_rows": rebased[: len(historical_rows)],
        "existing_rows": rebased[len(historical_rows) :],
        "existing_states_unchanged": True,
        "existing_sums_must_change": True,
    }
