# Technical memory

Baseline: SAURon 1.0.8, reviewed on 2026-12-05.

## Architecture and provenance

The maintained fork starts at version 0.5.0; earlier releases originate from netnic0/ha-sauron. Preserve attribution.

- coordinator.py: polling, estimated index, monthly cache and Recorder publication.
- statistics.py: daily ledger merging and cumulative statistics.
- historical.py: historical previews, coverage and guarded import/repair planning.
- __init__.py: service registration, Recorder preflight, pending markers and verification.
- sensor.py: Home Assistant entities.
- api/: SAUR API and authentication.
- frontend.py and www/sauron-card.js: bundled dashboard card.

The existing docs/token-persistance.md documents authentication history. Do not duplicate it.

## Water index semantics

The physical index is the latest official SAUR reading. The estimated index adds published daily consumption strictly after the physical reading date. Exclude the reading day to avoid double counting.

A new physical reading replaces the estimate baseline. It must not reset the independent daily consumption ledger or turn a meter-index correction into a daily consumption spike.

Explicit zero-volume days are valid. Missing or malformed required data is not zero. Preserve the last valid estimate during transient historical fetch failures.

## Dated Recorder statistics

The stable statistic ID is `sauron:daily_water_<config_entry_id>` (lowercase entry ID).

Each daily row uses 23:00 in the Home Assistant local timezone, converted to UTC. The state represents daily volume in cubic metres; the sum is cumulative. Preserve timezone and daylight-saving behavior.

The persistent ledger survives restarts and physical meter readings. A rolling 35-day overlap allows late corrections. Rebuild subsequent cumulative sums when a day changes; skip unchanged imports. Reject gaps rather than publishing understated totals.

Use the dated statistic for historical Energy Dashboard consumption. Do not add the estimated index as a second independent source for the same meter.

## Historical maintenance

- sauron.preview_historical: read-only, up to 36 days.
- sauron.preview_historical_coverage: read-only, up to 36 calendar months.
- sauron.import_historical: guarded contiguous backfill with explicit confirmation.
- sauron.repair_historical_baseline: read-only inspection/verification or explicitly confirmed correction.

Version 0.6.3 introduced positive historical sums and rebasing of existing sums in the same queued Recorder task. Earlier beta imports could leave a negative baseline. Repair shifts cumulative sums without changing daily consumption states.

Persist the pending marker before enqueueing. Verify actual Recorder rows before marking the operation verified and resuming automatic publication. Preserve the verified offset in later publications. Reject contradictory or incomplete rows, invalid offsets and repeated unsafe confirmations.

Never interpret queued as completed or blindly repeat a write. Require a backup and explicit authorization for real maintenance writes.

## Caching and recovery

Version 1.0.5 introduced persistent historical monthly caching scoped to configuration entry and subscription. Completed months outside the 35-day correction window can be reused; recent months remain refreshed. Failed requests must not populate the cache.

The primary physical index endpoint, estimated index and Recorder history have independent 2/5/10-minute retry schedules, capped at 10 minutes. Primary backoff takes precedence while the mandatory endpoint is unavailable.

A required monthly HTTP 500 during estimate reconstruction is retried once after two seconds before the longer backoff. Preserve valid snapshots and distinguish stale data from successful updates.

The default stale threshold is 72 hours; preserve existing configured thresholds. SAUR normally publishes daily data with delays, especially around weekends. Preserve the five-minute startup logging grace period and outage/recovery logging behavior.

## Frontend and tests

The bundled card uses dated Recorder statistics for its 7/30/90-day chart. Preserve correct timestamp parsing and entry isolation.

Regression suites include test_historical.py, test_statistics.py, test_recorder_publish.py, test_recorder_import_gate.py, test_estimated_index.py and test_monthly_cache.py. They cover explicit zero days, gaps, conflicting rows, guarded writes, pending verification, corrections, rebasing and cache isolation.

The first positive historical import has automated regression coverage but still requires validation against a fresh real Recorder database, as documented in README.md and CONTRIBUTING.md. Do not infer this validation from mocked tests.

Historical test fixtures include October 2023 dates; these do not establish the earliest date imported on a real installation. Actual available history depends on SAUR data and the subscription.

## Release continuity

Run make check with at least 90% global coverage. Preserve signed releases, GPG signing and release-note conventions. Wait for all applicable pull request checks before merging.

## Home Assistant compatibility

Use the official `pytest-homeassistant` plugin with Python 3.14.
Keep the historical mocked unit suite isolated from compatibility_tests in separate Python processes. The compatibility matrix runs both suites against the exact selected HA version, combines JUnit counts and coverage, and requires both suites to pass. Disable automatic pytest plugin loading for the unit suite, explicitly loading pytest-asyncio and pytest-cov; keep the real HA plugin active for smoke tests.
HA FrozenOrThawed may return a generated dataclass from SensorEntityDescription;
compare against the actual constructor result type rather than the nominal class.
No editable installation is needed for the smoke tests. Real Recorder and
hardware behavior are not established by this matrix.

## Automated compatibility reporting

Daily compatibility discovery runs at 06:30 UTC for Stable, Previous, Beta and Baseline, without special treatment on Thursdays. Scheduled tests are conditional on available matching environments and previous successful tests for the current commit. Manual and applicable PR runs remain supported.

The automated [COMPATIBILITY.md](https://github.com/minimicro34/ha-sauron/blob/compatibility-report/COMPATIBILITY.md) history on the dedicated branch records tested commits, HA/plugin versions, statuses and available JUnit counts. Distinguish PASSED, FAILED, NOT TESTED and SKIPPED. Compatibility reports include non-blocking Python line coverage of the integration from the classical unit suite plus isolated real-HA smoke tests, executed in separate Python processes with combined coverage and the normal CI coverage exclusions. Compare equivalent test suites on the same commit across HA versions. Normal CI coverage thresholds remain authoritative. Consult the corresponding CI runs for current results and coverage; do not duplicate changing figures here.

Maintain this file manually for technical decisions, implementation constraints and hardware validation. Monitoring remains read-only.
