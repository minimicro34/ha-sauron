"""DataUpdateCoordinator for the SAURon integration."""

from __future__ import annotations

import asyncio
import logging
import math
from datetime import UTC, date, datetime, time, timedelta
from typing import TYPE_CHECKING, Any, cast

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.issue_registry import (
    IssueSeverity,
    async_create_issue,
    async_delete_issue,
)
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SauronApiClient, SauronAuthError, SauronData
from .api.exceptions import SauronNoDataError, SauronTransientError
from .api.models import MeterInfo, MeterReading
from .const import (
    CONF_SUBSCRIPTION_ID,
    DEFAULT_SCAN_INTERVAL_H,
    DEFAULT_STALE_DATA_THRESHOLD_H,
    DOMAIN,
    ISSUE_STALE_DATA,
    OPT_SCAN_INTERVAL_H,
    OPT_STALE_DATA_THRESHOLD_H,
)

if TYPE_CHECKING:
    from homeassistant.components.recorder.models.statistics import StatisticData
    from homeassistant.helpers.storage import Store

_LOGGER = logging.getLogger(__name__)
_ESTIMATED_INDEX_RETRY_MINUTES = (2, 5, 10)
_STARTUP_GRACE_PERIOD = timedelta(minutes=5)
_PRIMARY_ERROR_AFTER = timedelta(hours=1)


class _TransientPrimaryUpdateFailed(UpdateFailed):
    """Runtime primary failure already reported by SAURon."""


class _PrimaryPollingLogFilter(logging.Filter):
    """Suppress only the native duplicate of a reported primary failure."""

    def filter(self, record: logging.LogRecord) -> bool:
        return not (
            record.levelno == logging.ERROR
            and isinstance(record.args, tuple)
            and any(isinstance(arg, _TransientPrimaryUpdateFailed) for arg in record.args)
        )


# The coordinator passes this integration-specific logger to Home Assistant.
# Keep native failure/availability handling, without emitting its duplicate ERROR.
_LOGGER.addFilter(_PrimaryPollingLogFilter())


class SauronCoordinator(DataUpdateCoordinator[SauronData]):
    """Fetch SAUR water consumption data on a configurable schedule."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, client: SauronApiClient, entry: ConfigEntry) -> None:
        scan_interval_h = entry.options.get(OPT_SCAN_INTERVAL_H, DEFAULT_SCAN_INTERVAL_H)
        normal_interval = timedelta(hours=scan_interval_h)
        super().__init__(
            hass,
            _LOGGER,
            name=f"SAURon ({entry.data[CONF_SUBSCRIPTION_ID]})",
            update_interval=normal_interval,
            config_entry=entry,
            always_update=False,
        )
        self._client = client
        self._normal_update_interval = normal_interval
        self._primary_failures = 0
        self._primary_outage_since: datetime | None = None
        self._primary_warning_emitted = False
        self._primary_error_emitted = False
        self._estimated_index_failures = 0
        self._recorder_failures = 0
        self._recorder_warning_emitted = False
        self._recorder_retry_at: datetime | None = None
        self._startup_grace_until = datetime.now(UTC) + _STARTUP_GRACE_PERIOD
        self._estimated_index_warning_emitted = False
        self._monthly_index_payloads: list[dict[str, Any]] | None = None
        self._monthly_cache: dict[tuple[str, int, int], dict[str, Any]] = {}
        self._monthly_cache_store: Store[dict[str, Any]] | None = None
        self._stale_threshold_h = entry.options.get(
            OPT_STALE_DATA_THRESHOLD_H, DEFAULT_STALE_DATA_THRESHOLD_H
        )
        subscription_id: str = entry.data[CONF_SUBSCRIPTION_ID]
        self._meter_info = MeterInfo(
            subscription_id=subscription_id,
            address="",
            meter_serial="",
            installation_date=None,
        )

    async def async_setup(self) -> None:
        """Fetch static meter metadata once at integration setup."""
        # The cache is independent from the Recorder daily ledger.
        from homeassistant.helpers.storage import Store

        store: Store[dict[str, Any]] = Store(
            self.hass, 1, f"{DOMAIN}_monthly_cache_{self.config_entry.entry_id}"
        )
        self._monthly_cache_store = store
        try:
            saved = await store.async_load()
            if (
                isinstance(saved, dict)
                and saved.get("subscription_id") == self.config_entry.data[CONF_SUBSCRIPTION_ID]
            ):
                months = saved.get("months", {})
                if isinstance(months, dict):
                    for month_key, payload in months.items():
                        try:
                            year_str, month_str = month_key.split("-")
                            year, month = int(year_str), int(month_str)
                            date(year, month, 1)
                            if isinstance(payload, dict) and isinstance(
                                payload.get("consumptions"), list
                            ):
                                key = (saved["subscription_id"], year, month)
                                self._monthly_cache[key] = payload
                        except (ValueError, TypeError, AttributeError):
                            continue
        except (OSError, ValueError, TypeError) as err:
            _LOGGER.warning("SAUR monthly cache could not be loaded: %s", err)
        subscription_id: str = self.config_entry.data[CONF_SUBSCRIPTION_ID]
        try:
            raw_points = await self._client.async_get_delivery_points(subscription_id)
            self._meter_info = _parse_delivery_points(subscription_id, raw_points)
        except Exception as err:
            _LOGGER.warning("Could not fetch delivery points for %s: %s", subscription_id, err)

    async def _async_monthly_cached(
        self, subscription_id: str, year: int, month: int
    ) -> dict[str, Any]:
        """Reuse completed historical months, refreshing a rolling 35-day window."""
        key = (subscription_id, year, month)
        if not hasattr(self, "_monthly_cache"):
            self._monthly_cache = {}
        month_end = date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1)
        if month_end < datetime.now(UTC).date() - timedelta(days=35):
            if key in self._monthly_cache:
                return self._monthly_cache[key]
            payload = await self._client.async_get_monthly(subscription_id, year, month)
            if isinstance(payload, dict) and isinstance(payload.get("consumptions"), list):
                self._monthly_cache[key] = payload
                store = getattr(self, "_monthly_cache_store", None)
                if store is not None:
                    try:
                        await store.async_save(
                            {
                                "subscription_id": subscription_id,
                                "months": {
                                    f"{y:04d}-{m:02d}": value
                                    for (sub, y, m), value in self._monthly_cache.items()
                                    if sub == subscription_id
                                },
                            }
                        )
                    except (OSError, ValueError, TypeError) as err:
                        _LOGGER.warning("SAUR monthly cache could not be saved: %s", err)
            return payload
        return await self._client.async_get_monthly(subscription_id, year, month)

    async def _async_update_data(self) -> SauronData:
        """Fetch latest data from the SAUR API."""
        subscription_id: str = self.config_entry.data[CONF_SUBSCRIPTION_ID]
        now = datetime.now(UTC)
        yesterday = now.date() - timedelta(days=1)

        try:
            raw_index = await self._client.async_get_meter_last_index(subscription_id)
        except SauronAuthError as err:
            self._primary_nontransient_failure(subscription_id, err)
            raise ConfigEntryAuthFailed from err
        except SauronTransientError as err:
            raise self._primary_transient_failure(subscription_id, err) from err
        except SauronNoDataError as err:
            self._primary_nontransient_failure(subscription_id, err)
            _LOGGER.warning("Unexpected SAUR payload for %s: %s", subscription_id, err)
            raise UpdateFailed(f"SAUR payload error: {err}") from err
        except Exception as err:
            self._primary_nontransient_failure(subscription_id, err)
            raise UpdateFailed(f"SAUR API error: {err}") from err

        data = _parse_last_index(subscription_id, raw_index, now, self._meter_info)
        self._primary_recovered(subscription_id)
        estimated_index_m3 = await self._async_estimated_index(
            subscription_id, data.latest_reading, yesterday
        )

        raw_monthly: dict[str, Any] = {}
        try:
            raw_monthly = await self._async_monthly_cached(subscription_id, now.year, now.month)
            if not _has_nonzero_day(raw_monthly):
                prev = now.replace(day=1) - timedelta(days=1)
                raw_monthly = await self._async_monthly_cached(
                    subscription_id, prev.year, prev.month
                )
        except SauronAuthError as err:
            raise ConfigEntryAuthFailed from err
        except SauronTransientError as err:
            _LOGGER.log(
                (
                    logging.DEBUG
                    if datetime.now(UTC) < self._startup_grace_until
                    or self._estimated_index_warning_emitted
                    else logging.WARNING
                ),
                "SAUR monthly transient error for %s: %s — skipping enrichment",
                subscription_id,
                err,
            )
        except Exception as err:
            _LOGGER.warning("Could not fetch monthly data for %s: %s", subscription_id, err)

        daily_liters, daily_date = _extract_latest_daily(raw_monthly)
        if daily_date is None and self.data is not None:
            daily_liters = self.data.daily_liters
            daily_date = self.data.daily_date

        weekly_m3 = _extract_week_total_from_monthly(raw_monthly, yesterday)
        monthly_m3 = _extract_period_m3(raw_monthly)
        previous_week_end = now.date() - timedelta(days=now.date().weekday() + 1)
        previous_week_start = previous_week_end - timedelta(days=6)
        previous_week_payloads: list[dict[str, Any]] = []
        for year, month in _iter_months(previous_week_start, previous_week_end):
            try:
                previous_week_payloads.append(
                    await self._async_monthly_cached(subscription_id, year, month)
                )
            except SauronAuthError as err:
                raise ConfigEntryAuthFailed from err
            except Exception as err:
                _LOGGER.debug(
                    "Previous-week SAUR data unavailable for %04d-%02d: %s",
                    year,
                    month,
                    err,
                )
                previous_week_payloads = []
                break
        previous_week_m3 = None
        if previous_week_payloads:
            previous_week_m3 = _extract_week_total_from_monthly(
                {
                    "consumptions": [
                        item
                        for payload in previous_week_payloads
                        for item in payload.get("consumptions", [])
                    ]
                },
                previous_week_end,
            )

        yearly_m3: float | None = None
        try:
            raw_yearly = await self._client.async_get_yearly(subscription_id, now.year)
            yearly_m3 = _extract_period_m3(raw_yearly)
        except SauronAuthError as err:
            raise ConfigEntryAuthFailed from err
        except SauronTransientError as err:
            _LOGGER.debug(
                "SAUR yearly transient error for %s: %s — skipping yearly enrichment",
                subscription_id,
                err,
            )
        except Exception as err:
            _LOGGER.debug("Could not fetch yearly data for %s: %s", subscription_id, err)

        enriched = SauronData(
            meter_info=data.meter_info,
            latest_reading=data.latest_reading,
            estimated_index_m3=estimated_index_m3,
            daily_liters=daily_liters,
            daily_date=daily_date,
            weekly_m3=weekly_m3,
            previous_week_m3=previous_week_m3,
            monthly_m3=monthly_m3,
            yearly_m3=yearly_m3,
        )

        await self._async_refresh_recorder_history(
            subscription_id, data.latest_reading.reading_date, yesterday
        )
        await self._publish_dated_statistics(data.latest_reading.reading_date, yesterday)

        data_age_h = _data_age_hours(enriched.daily_date, now)
        issue_id = f"{ISSUE_STALE_DATA}_{self.config_entry.entry_id}"
        if data_age_h is not None and data_age_h > self._stale_threshold_h:
            async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=IssueSeverity.WARNING,
                translation_key=ISSUE_STALE_DATA,
                translation_placeholders={
                    "subscription_id": subscription_id,
                    "age_h": f"{data_age_h:.0f}",
                },
            )
        elif data_age_h is not None:
            async_delete_issue(self.hass, DOMAIN, issue_id)
        return enriched

    async def _async_estimated_index(
        self, subscription_id: str, reading: MeterReading, through_date: date
    ) -> float | None:
        """Estimate the cumulative index and back off briefly on transient failures."""
        self._monthly_index_payloads = None
        if through_date <= reading.reading_date:
            self._estimated_index_recovered(subscription_id)
            return round(reading.value_m3, 3)

        monthly_payloads: list[dict[str, Any]] = []
        for year, month in _iter_months(reading.reading_date, through_date):
            try:
                payload = await self._async_monthly_cached(subscription_id, year, month)
            except SauronAuthError as err:
                raise ConfigEntryAuthFailed from err
            except SauronTransientError as err:
                if "HTTP 500:" not in str(err):
                    return self._estimated_index_transient_failure(
                        subscription_id, year, month, err
                    )
                _LOGGER.debug(
                    "SAUR monthly data %04d-%02d returned HTTP 500; retrying once",
                    year,
                    month,
                )
                await asyncio.sleep(2)
                try:
                    payload = await self._async_monthly_cached(subscription_id, year, month)
                except SauronAuthError as retry_err:
                    raise ConfigEntryAuthFailed from retry_err
                except SauronTransientError as retry_err:
                    return self._estimated_index_transient_failure(
                        subscription_id, year, month, retry_err
                    )
                except Exception as retry_err:
                    _LOGGER.warning(
                        "Could not build estimated water index for %s: monthly data "
                        "%04d-%02d retry failed: %s",
                        subscription_id,
                        year,
                        month,
                        retry_err,
                    )
                    return self._previous_estimated_index()
                _LOGGER.info(
                    "SAUR monthly data %04d-%02d recovered after HTTP 500 retry",
                    year,
                    month,
                )
            except Exception as err:
                _LOGGER.warning(
                    "Could not build estimated water index for %s: monthly data "
                    "%04d-%02d failed: %s",
                    subscription_id,
                    year,
                    month,
                    err,
                )
                return self._previous_estimated_index()
            monthly_payloads.append(payload)

        estimated = _estimate_index_from_monthly(
            reading.value_m3, reading.reading_date, through_date, monthly_payloads
        )
        if estimated is None:
            _LOGGER.warning(
                "Could not build estimated water index for %s: incomplete monthly payload",
                subscription_id,
            )
            return self._previous_estimated_index()

        self._estimated_index_recovered(subscription_id)
        self._monthly_index_payloads = monthly_payloads
        return estimated

    async def _async_refresh_recorder_history(
        self, subscription_id: str, reading_date: date, through_date: date
    ) -> None:
        """Fetch all months needed to bridge delayed days across meter readings."""
        self._monthly_index_payloads = None
        if not self.hass.is_running:
            return
        if self._recorder_retry_at is not None and datetime.now(UTC) < self._recorder_retry_at:
            self._sync_retry_interval()
            return
        ledger = self.config_entry.data.get("_dated_statistics_daily_ledger")
        if ledger is None and "_dated_statistics_anchor" in self.config_entry.data:
            return
        try:
            start = (
                max(
                    min(date.fromisoformat(day) for day in ledger),
                    max(date.fromisoformat(day) for day in ledger) - timedelta(days=35),
                )
                - timedelta(days=1)
                if ledger
                else reading_date
            )
            if start >= through_date:
                return
            payloads = []
            for year, month in _iter_months(start, through_date):
                payloads.append(await self._async_monthly_cached(subscription_id, year, month))
        except SauronTransientError as err:
            self._recorder_transient_failure(err)
            return
        except (SauronAuthError, SauronNoDataError, ValueError) as err:
            _LOGGER.warning("SAUR Recorder history fetch postponed: %s", err)
            return
        except Exception as err:
            _LOGGER.warning("SAUR Recorder history unavailable: %s", err)
            return
        self._monthly_index_payloads = payloads
        self._recorder_recovered()

    async def _publish_dated_statistics(self, reading_date: date, through_date: date) -> None:
        """Queue backdated Recorder rows, without touching existing index entities."""
        if not self.hass.is_running or self._monthly_index_payloads is None:
            return
        # A legacy anchor has no persisted day-by-day ledger. Do not silently
        # restart cumulative statistics when upgrading from an earlier preview.
        ledger_key = "_dated_statistics_daily_ledger"
        repair = self.config_entry.data.get("_historical_baseline_repair")
        if self.config_entry.data.get("_historical_import_backup") and (
            not isinstance(repair, dict) or repair.get("status") != "verified"
        ):
            _LOGGER.debug("SAURon Recorder publication paused until historical repair is verified")
            return
        existing = self.config_entry.data.get(ledger_key)
        if existing is None and "_dated_statistics_anchor" in self.config_entry.data:
            _LOGGER.warning(
                "Legacy Recorder baseline without daily ledger; historical imports paused"
            )
            return
        try:
            from homeassistant.components.recorder.models.statistics import StatisticMeanType
            from homeassistant.components.recorder.statistics import async_add_external_statistics

            from .statistics import build_ledger_statistics, merge_daily_history

            ledger = merge_daily_history(
                existing or {},
                self._monthly_index_payloads,
                reading_date,
                through_date,
            )
            if not ledger or ledger == existing:
                return
            from homeassistant.util import dt as dt_util

            zone = await dt_util.async_get_time_zone(self.hass.config.time_zone)
            if zone is None:
                raise ValueError("Invalid Home Assistant time zone")
            rows = build_ledger_statistics(ledger, zone)
            if not rows:
                return
            repair = self.config_entry.data.get("_historical_baseline_repair")
            if repair and repair.get("status") != "verified":
                _LOGGER.warning("SAURon Recorder publication paused pending baseline repair")
                return
            if repair:
                offset = repair["offset_m3"]
                rows = [{**row, "sum": round(row["sum"] + offset, 6)} for row in rows]
            subscription_id = self.config_entry.data[CONF_SUBSCRIPTION_ID]
            statistic_id = f"{DOMAIN}:daily_water_{self.config_entry.entry_id.lower()}"
            async_add_external_statistics(
                self.hass,
                {
                    "statistic_id": statistic_id,
                    "source": DOMAIN,
                    "name": f"SAURon dated water ({subscription_id})",
                    "unit_of_measurement": "m³",
                    "unit_class": "volume",
                    "has_sum": True,
                    "mean_type": StatisticMeanType.NONE,
                },
                cast("list[StatisticData]", rows),
            )
            if ledger != existing:
                self.hass.config_entries.async_update_entry(
                    self.config_entry,
                    data={**self.config_entry.data, ledger_key: ledger},
                )
        except (ImportError, ValueError, RuntimeError) as err:
            _LOGGER.warning("Could not queue SAUR dated statistics: %s", err)

    def _previous_estimated_index(self) -> float | None:
        """Return the last valid estimate, when one is available."""
        if self.data is None:
            return None
        return self.data.estimated_index_m3

    def _estimated_index_transient_failure(
        self,
        subscription_id: str,
        year: int,
        month: int,
        err: SauronTransientError,
    ) -> float | None:
        """Keep the last estimate and shorten the next coordinator interval."""
        self._estimated_index_failures += 1
        retry_index = min(
            self._estimated_index_failures - 1,
            len(_ESTIMATED_INDEX_RETRY_MINUTES) - 1,
        )
        retry_minutes = _ESTIMATED_INDEX_RETRY_MINUTES[retry_index]
        self._sync_retry_interval()
        previous = self._previous_estimated_index()
        if datetime.now(UTC) < self._startup_grace_until:
            _LOGGER.debug(
                "SAUR monthly data %04d-%02d temporarily unavailable for %s "
                "(startup grace period, attempt %d): %s. Retrying in %d minutes",
                year,
                month,
                subscription_id,
                self._estimated_index_failures,
                err,
                retry_minutes,
            )
        elif not self._estimated_index_warning_emitted:
            self._estimated_index_warning_emitted = True
            _LOGGER.warning(
                "SAUR monthly data %04d-%02d temporarily unavailable for %s: %s. "
                "Keeping previous estimated index; retrying in %d minutes",
                year,
                month,
                subscription_id,
                err,
                retry_minutes,
            )
        else:
            _LOGGER.debug(
                "SAUR monthly data %04d-%02d still unavailable for %s (attempt %d): %s. "
                "Retrying in %d minutes",
                year,
                month,
                subscription_id,
                self._estimated_index_failures,
                err,
                retry_minutes,
            )
        return previous

    def _estimated_index_recovered(self, subscription_id: str) -> None:
        """Restore the normal polling interval after a transient failure."""
        if self._estimated_index_failures:
            _LOGGER.info(
                "SAUR monthly data recovered for %s after %d failed attempt%s; "
                "estimated water index is updating normally again",
                subscription_id,
                self._estimated_index_failures,
                "" if self._estimated_index_failures == 1 else "s",
            )
            self._estimated_index_failures = 0
            self._estimated_index_warning_emitted = False
        self._sync_retry_interval()

    def _primary_transient_failure(
        self, subscription_id: str, err: SauronTransientError
    ) -> UpdateFailed:
        """Back off the mandatory endpoint without inventing a successful poll."""
        now = datetime.now(UTC)
        self._primary_failures += 1
        if self._primary_outage_since is None:
            self._primary_outage_since = now
        index = min(self._primary_failures - 1, len(_ESTIMATED_INDEX_RETRY_MINUTES) - 1)
        minutes = _ESTIMATED_INDEX_RETRY_MINUTES[index]
        self._sync_retry_interval()

        if self.data is None:
            # First setup has no usable snapshot. HA owns config-entry retry and logging.
            return UpdateFailed(f"SAUR API transient error: {err}")

        level = logging.DEBUG
        if (
            now - self._primary_outage_since >= _PRIMARY_ERROR_AFTER
            and not self._primary_error_emitted
        ):
            self._primary_error_emitted = True
            level = logging.ERROR
        elif now >= self._startup_grace_until and not self._primary_warning_emitted:
            self._primary_warning_emitted = True
            level = logging.WARNING

        _LOGGER.log(
            level,
            "SAUR endpoint 'last' %s for %s (attempt %d): %s. "
            "Keeping previous data; retrying in %d minutes",
            "temporarily unavailable" if level == logging.WARNING else "still unavailable",
            subscription_id,
            self._primary_failures,
            err,
            minutes,
        )
        return _TransientPrimaryUpdateFailed(
            f"SAUR API transient error: {err}; retrying in {minutes} minutes"
        )

    def _primary_nontransient_failure(self, subscription_id: str, err: Exception) -> None:
        """Report a new fatal failure even if HA already considers the poll failed."""
        if (
            self._primary_failures
            and not self.last_update_success
            and not self._primary_error_emitted
        ):
            self._primary_error_emitted = True
            _LOGGER.error("SAUR endpoint 'last' failed for %s: %s", subscription_id, err)

    def _primary_recovered(self, subscription_id: str) -> None:
        """Clear primary backoff; HA reports full coordinator recovery at INFO."""
        if not self._primary_failures:
            return
        _LOGGER.debug(
            "SAUR endpoint 'last' recovered for %s after %d failed attempt(s)",
            subscription_id,
            self._primary_failures,
        )
        self._primary_failures = 0
        self._primary_outage_since = None
        self._primary_warning_emitted = False
        self._primary_error_emitted = False
        self._sync_retry_interval()

    def _sync_retry_interval(self) -> None:
        """Schedule retries without letting blocked secondary paths cause a busy loop."""
        if self._primary_failures:
            index = min(self._primary_failures - 1, len(_ESTIMATED_INDEX_RETRY_MINUTES) - 1)
            # No enrichment can run until the mandatory endpoint succeeds. In
            # particular, an overdue Recorder deadline must not force 1-second polls.
            self.update_interval = timedelta(minutes=_ESTIMATED_INDEX_RETRY_MINUTES[index])
            return
        intervals = [self._normal_update_interval]
        if self._estimated_index_failures:
            index = min(self._estimated_index_failures - 1, len(_ESTIMATED_INDEX_RETRY_MINUTES) - 1)
            intervals.append(timedelta(minutes=_ESTIMATED_INDEX_RETRY_MINUTES[index]))
        if self._recorder_retry_at is not None:
            remaining = (self._recorder_retry_at - datetime.now(UTC)).total_seconds()
            intervals.append(timedelta(seconds=max(1, math.ceil(remaining))))
        self.update_interval = min(intervals)

    def _recorder_transient_failure(self, err: SauronTransientError) -> None:
        """Retry historical data without repeating warnings during an outage."""
        self._recorder_failures += 1
        index = min(self._recorder_failures - 1, len(_ESTIMATED_INDEX_RETRY_MINUTES) - 1)
        minutes = _ESTIMATED_INDEX_RETRY_MINUTES[index]
        self._recorder_retry_at = datetime.now(UTC) + timedelta(minutes=minutes)
        self._sync_retry_interval()
        level = logging.DEBUG
        if datetime.now(UTC) >= self._startup_grace_until and not self._recorder_warning_emitted:
            self._recorder_warning_emitted = True
            level = logging.WARNING
        _LOGGER.log(
            level,
            "SAUR Recorder history %s: %s. Retrying in %d minutes",
            "temporarily unavailable" if level == logging.WARNING else "still unavailable",
            err,
            minutes,
        )

    def _recorder_recovered(self) -> None:
        """Report successful historical retrieval and clear its retry state."""
        if self._recorder_failures:
            _LOGGER.info(
                "SAUR Recorder history recovered; historical data is updating normally again",
            )
        self._recorder_failures = 0
        self._recorder_warning_emitted = False
        self._recorder_retry_at = None
        self._sync_retry_interval()


def _parse_last_index(
    subscription_id: str,
    raw: dict[str, Any],
    fetched_at: datetime,
    meter_info: MeterInfo | None = None,
) -> SauronData:
    """Parse GET /meter_indexes/last response."""
    if not isinstance(raw, dict):
        raise SauronNoDataError(f"Expected dict from meter_indexes/last, got {type(raw)}")
    index_value = raw.get("indexValue")
    if index_value is None:
        raise SauronNoDataError("indexValue missing from meter_indexes/last response")
    raw_date = raw.get("readingDate", "")
    try:
        reading_date = date.fromisoformat(str(raw_date)[:10])
    except (ValueError, TypeError):
        reading_date = fetched_at.date()
    if meter_info is None:
        meter_info = MeterInfo(subscription_id, "", "", None)
    reading = MeterReading(subscription_id, float(index_value), reading_date, fetched_at)
    return SauronData(meter_info=meter_info, latest_reading=reading)


def _parse_delivery_points(subscription_id: str, raw: dict[str, Any]) -> MeterInfo:
    """Parse delivery-point meter metadata."""
    meter = raw.get("meter") or {}
    addr = raw.get("geographicAddress") or {}
    raw_install = meter.get("installationDate", "")
    try:
        installation_date = date.fromisoformat(str(raw_install)[:10])
    except (ValueError, TypeError):
        installation_date = None
    raw_brand = str(meter.get("meterBrandCode") or "")
    manufacturer = raw_brand.split("(")[0].strip() if raw_brand else ""
    raw_model = str(meter.get("meterModelCode") or "")
    model = raw_model.lstrip("t").strip() if raw_model else ""
    return MeterInfo(
        subscription_id=subscription_id,
        address=str(addr.get("city") or ""),
        meter_serial=str(meter.get("serialNumber") or ""),
        installation_date=installation_date,
        meter_brand=manufacturer,
        meter_model=model,
        meter_diameter=str(meter.get("meterDiameterCode") or ""),
        telereleve_tech=str(meter.get("pairingTechnologyCode") or ""),
    )


def _safe_float(value: Any, default: float = 0.0) -> float:
    """Convert value to float, returning default on failure."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _data_age_hours(data_date: date | None, now: datetime) -> float | None:
    """Return hours elapsed since the start of the latest published data day."""
    if data_date is None:
        return None
    data_start = datetime.combine(data_date, time.min, tzinfo=now.tzinfo or UTC)
    return round(max(0.0, (now - data_start).total_seconds() / 3600), 1)


def _iter_months(start_date: date, end_date: date) -> list[tuple[int, int]]:
    """Return calendar months intersecting the inclusive date range."""
    if end_date < start_date:
        return []
    year, month = start_date.year, start_date.month
    result: list[tuple[int, int]] = []
    while (year, month) <= (end_date.year, end_date.month):
        result.append((year, month))
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1
    return result


def _estimate_index_from_monthly(
    physical_index_m3: float,
    reading_date: date,
    through_date: date,
    monthly_payloads: list[dict[str, Any]],
) -> float | None:
    """Add daily consumption after a physical reading to its absolute index."""
    if through_date <= reading_date:
        return round(physical_index_m3, 3)
    total_m3 = 0.0
    for raw in monthly_payloads:
        consumptions = raw.get("consumptions")
        if not isinstance(consumptions, list):
            return None
        for item in consumptions:
            if not isinstance(item, dict) or item.get("rangeType") != "Day":
                continue
            try:
                entry_date = date.fromisoformat(str(item.get("startDate", ""))[:10])
            except (TypeError, ValueError):
                return None
            if not reading_date < entry_date <= through_date:
                continue
            try:
                value_m3 = float(cast("Any", item.get("value")))
            except (TypeError, ValueError):
                return None
            if value_m3 < 0:
                return None
            total_m3 += value_m3
    return round(physical_index_m3 + total_m3, 3)


def _has_nonzero_day(raw: dict[str, Any]) -> bool:
    """Return True if the response contains at least one Day entry with value > 0."""
    return any(
        isinstance(c, dict) and c.get("rangeType") == "Day" and _safe_float(c.get("value")) > 0
        for c in raw.get("consumptions", [])
    )


def _extract_latest_daily(raw: dict[str, Any]) -> tuple[float | None, date | None]:
    """Return the latest dated non-zero daily consumption and its date."""
    consumptions = raw.get("consumptions", [])
    if not isinstance(consumptions, list):
        return None, None

    latest: tuple[date, float] | None = None
    for item in consumptions:
        if not isinstance(item, dict) or item.get("rangeType") != "Day":
            continue
        value = _safe_float(item.get("value"))
        if value <= 0:
            continue
        try:
            entry_date = date.fromisoformat(str(item.get("startDate", ""))[:10])
        except (TypeError, ValueError):
            continue
        if latest is None or entry_date > latest[0]:
            latest = (entry_date, value)

    if latest is None:
        return None, None
    return round(latest[1] * 1000, 1), latest[0]


def _extract_daily_liters(raw: dict[str, Any]) -> float | None:
    """Extract the latest dated non-zero daily consumption in litres."""
    daily_liters, _ = _extract_latest_daily(raw)
    return daily_liters


def _extract_week_total_from_monthly(raw: dict[str, Any], ref_date: date) -> float | None:
    """Sum Day entries from the ISO week containing ref_date."""
    consumptions = raw.get("consumptions", [])
    if not isinstance(consumptions, list):
        return None
    monday = ref_date - timedelta(days=ref_date.weekday())
    sunday = monday + timedelta(days=6)
    values: list[float] = []
    for item in consumptions:
        if not isinstance(item, dict) or item.get("rangeType") != "Day":
            continue
        value = _safe_float(item.get("value"))
        if value <= 0:
            continue
        try:
            entry_date = date.fromisoformat(str(item.get("startDate", ""))[:10])
        except (ValueError, TypeError):
            continue
        if monday <= entry_date <= sunday:
            values.append(value)
    return round(sum(values), 3) if values else None


def _extract_week_total_m3(raw: dict[str, Any]) -> float | None:
    """Sum all non-zero Day entries in a weekly response."""
    consumptions = raw.get("consumptions", [])
    if not isinstance(consumptions, list):
        return None
    values = [
        _safe_float(c.get("value"))
        for c in consumptions
        if isinstance(c, dict) and c.get("rangeType") == "Day" and _safe_float(c.get("value")) > 0
    ]
    return round(sum(values), 3) if values else None


def _extract_period_m3(raw: dict[str, Any]) -> float | None:
    """Extract total consumption for a period."""
    consumptions = raw.get("consumptions", [])
    if not isinstance(consumptions, list) or not consumptions:
        value = raw.get("value") or raw.get("total") or raw.get("volume")
        if value is not None and float(value) >= 0:
            return round(float(value), 3)
        return None
    total = sum(
        float(c.get("value", 0))
        for c in consumptions
        if isinstance(c, dict) and float(c.get("value", 0)) >= 0
    )
    return round(total, 3)


def _parse_consumption(
    subscription_id: str,
    raw: dict[str, Any] | list[Any],
    fetched_at: datetime,
) -> SauronData:
    """Legacy parser kept for test backward-compatibility."""
    daily_liters: float | None = None
    if isinstance(raw, list) and raw:
        latest = raw[-1]
        if len(raw) >= 2:
            prev = raw[-2]
            prev_val = float(prev.get("index") or prev.get("value") or prev.get("volume") or 0.0)
            curr_val = float(
                latest.get("index") or latest.get("value") or latest.get("volume") or 0.0
            )
            delta_m3 = curr_val - prev_val
            if delta_m3 >= 0:
                daily_liters = round(delta_m3 * 1000, 1)
    elif isinstance(raw, dict):
        latest = raw
        daily_raw = raw.get("dailyConsumption") or raw.get("daily_volume") or raw.get("volumeJour")
        if daily_raw is not None:
            daily_liters = round(float(daily_raw) * 1000, 1)
    else:
        raise SauronNoDataError("Empty consumption payload")
    value_m3 = float(latest.get("index") or latest.get("value") or latest.get("volume") or 0.0)
    raw_date = latest.get("date") or latest.get("readingDate") or latest.get("dateRelevee")
    try:
        reading_date = date.fromisoformat(str(raw_date)[:10]) if raw_date else fetched_at.date()
    except (ValueError, TypeError):
        reading_date = fetched_at.date()
    meter_info = MeterInfo(
        subscription_id=subscription_id,
        address=str(latest.get("address") or latest.get("adresse") or ""),
        meter_serial=str(latest.get("meterSerial") or latest.get("serialNumber") or ""),
        installation_date=None,
    )
    reading = MeterReading(
        subscription_id=subscription_id,
        value_m3=value_m3,
        reading_date=reading_date,
        fetched_at=fetched_at,
    )
    return SauronData(
        meter_info=meter_info,
        latest_reading=reading,
        daily_liters=daily_liters,
    )
