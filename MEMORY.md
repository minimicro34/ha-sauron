# Technical memory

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

## Home Assistant compatibility

The unified-suite migration in PR #22 replaces the separate smoke-test suite with the same `tests/` suite for normal CI, signed-release quality checks and the compatibility matrix. The migration did not change the runtime integration.

- The former root `conftest.py` injected global Home Assistant stubs into `sys.modules`, which could corrupt native types and leak mocks across tests. It was removed. Use real HA classes and exceptions with narrowly scoped mocks of actual callables, especially Recorder's `get_instance`, statistics read/write functions, storage, timezone resolution and issue-registry operations. Lightweight test doubles for individual objects remain appropriate.
- Coordinator tests use the real HA coordinator with an active event loop and mocked API/external writes. The reauthentication regression calls the actual ConfigFlow method rather than compiling an extracted AST.
- Editable setuptools installation introduced a synthetic namespace path that Home Assistant's custom-component discovery could not enumerate. Install dependencies from `requirements-dev.txt` without `pip install -e .`; run from the repository root with pytest's configured Python path. This applies to normal CI and signed-release quality checks as well as the compatibility matrix.
- The initial config-flow test explicitly discovers the integration through the native loader, loads its actual config-flow platform, checks the registered handler identity, then invokes the real flow manager and asserts the initial form. This avoids the repeated dependency-resolution path that raised `Integration.add_done_callback` in the test environment. The exact underlying loader cause remains unconfirmed; this test is not a full dependency-installation or integration-setup test.
- HA FrozenOrThawed may return a generated dataclass from SensorEntityDescription; compare against the actual constructor result type rather than the nominal class.

Real Recorder database and hardware behavior are not established by this matrix.

For permanent validation, support and release rules, see AGENTS.md and CONTRIBUTING.md. Consult the generated [COMPATIBILITY.md](https://github.com/minimicro34/ha-sauron/blob/compatibility-report/COMPATIBILITY.md) for automated results rather than recording changing CI metrics here.

### Home Assistant Bluetooth test dependencies

On 2026-12-21, SPC FlexC's unchanged integration failed in the Home Assistant test fixtures after habluetooth 10 removed `habluetooth.util.recover_adapter`. The older official pytest environments patch this symbol even for non-Bluetooth integrations. Following [SPC FlexC PR #69](https://github.com/minimicro34/ha-spc-flexc/pull/69), use `pytest-homeassistant[bluetooth]` so each matching plugin selects its own Bluetooth dependencies instead of a project-wide habluetooth pin. Home Assistant corrected the fixture in [core #199287](https://github.com/home-assistant/core/pull/199287) and moved the session-wide Bluetooth requirements into the plugin's base dependencies in [core #199302](https://github.com/home-assistant/core/pull/199302). Changes to the compatibility workflow, development requirements, any Python file within the integration (including nested modules), or the integration manifest trigger the compatibility matrix on pull requests. Documentation-only and JavaScript-only changes do not trigger it by themselves. Normal CI and signed-release quality checks resolve Home Assistant via the official plugin instead of a fixed HA version. The historical HA pin was introduced for type checking (commit `f45a9e2`); after the native-suite migration, the matrix can install the exact matching HA and plugin versions alongside the same requirements file, retaining the Bluetooth extra and the fixed Minimum target. Runtime requirements, supported versions and coverage thresholds are unchanged.
