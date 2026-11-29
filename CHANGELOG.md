# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Versions up to **0.4.1** originate from the upstream [netnic0/ha-sauron](https://github.com/netnic0/ha-sauron) project. The maintained fork's release history starts at **0.5.0**. Original upstream comparison and commit links are retained for attribution.

Release validation metrics are generated from the actual GitHub Actions run by the signed release workflow; they are intentionally not maintained as a separate changelog section.

## [Unreleased]

## [1.0.8](https://github.com/minimicro34/ha-sauron/compare/v1.0.7...v1.0.8) - 2026-11-29

### Improved

- Add a dedicated retry backoff for the mandatory physical meter index endpoint (`last`): 2, 5 and then 10 minutes, repeating every 10 minutes until recovery.
- Preserve the last valid data snapshot and successful-poll timestamp during transient primary endpoint failures, while retaining Home Assistant's native failed-update and entity availability handling.
- Coordinate primary, estimated-index and Recorder retries without allowing overdue secondary retries to trigger rapid polling while the primary endpoint is unavailable.
- Apply a five-minute startup logging grace period, one warning per primary outage, debug-level subsequent attempts, a single error escalation for outages lasting at least one hour, and Home Assistant's informational recovery message.

### Fixed

- Avoid duplicate API-client warnings and native coordinator errors for already-reported transient primary polling failures, without hiding unrelated failures.
- Treat network errors during authentication or token refresh, and HTTP 5xx responses during initial token acquisition, as transient failures. A data endpoint rejecting a freshly authenticated token with HTTP 401/403 does not require user reauthentication.

### Added

- Regression tests for primary retry progression, snapshot preservation, logging and escalation, authentication failure classification, and interaction with the existing estimated-index and Recorder retry mechanisms.
- Extend the lightweight Home Assistant test stub to model failed refresh and recovery logging with distinct authentication and update-failure exceptions.

## [1.0.7](https://github.com/minimicro34/ha-sauron/compare/v1.0.6...v1.0.7) - 2026-11-28

### Changed

- Include JavaScript card tests in the shared `make check` validation used locally and in GitHub Actions.
- Include verified JavaScript test counts alongside Python tests and coverage in signed release notes.
- Add Ruff formatting and Mypy checks to shared validation.
- Extend regression tests for persistent monthly cache error handling.
- Extend Recorder retry and startup-grace regression coverage.
- Add explicit type annotations and reject invalid Home Assistant time zones during historical service preflight.
- No intended changes to normal polling, consumption calculations or card behavior.

## [1.0.6](https://github.com/minimicro34/ha-sauron/compare/v1.0.5...v1.0.6) - 2026-11-28

### Improved

- Add independent Recorder history retry backoff at 2, 5 and 10 minutes for transient API failures, coordinated with estimated-index polling.
- Apply a five-minute startup logging grace period, one warning per outage, debug retries and an informational recovery message.
- Preserve existing historical statistics and ledger while historical retrieval is postponed.

### Added

- Regression coverage for Recorder retry progression, warning suppression and recovery.

## [1.0.5](https://github.com/minimicro34/ha-sauron/compare/v1.0.4...v1.0.5) - 2026-11-20

### Added

- Persist historical monthly SAUR consumption responses in Home Assistant storage, scoped to each configuration entry and subscription.
- Add regression tests for reuse of previously fetched historical months.

### Improved

- Avoid repeatedly querying historical monthly endpoints for months older than the 35-day correction window, reducing unnecessary API traffic and transient HTTP 500 errors.
- Keep recent months refreshed to preserve late publication and correction handling, without changing the estimated water index or Recorder statistics.
- Preserve the historical monthly cache across Home Assistant restarts.

### Changed

- Introduce manually triggered GPG-signed releases with dry-run verification and release validation generated from actual CI results.
- Harmonize historical changelog categories while preserving attribution to the upstream SAURon project.

## [1.0.4](https://github.com/minimicro34/ha-sauron/compare/v1.0.3...v1.0.4) - 2026-11-15

### Improved

- Introduced a five-minute startup grace period for transient SAUR monthly API failures, reducing unnecessary warnings immediately after Home Assistant starts.
- Log transient monthly failures at `DEBUG` during the grace period and avoid duplicate warnings after startup.
- Keep the existing 2/5/10-minute retry backoff and `INFO` recovery messages without changing water consumption calculations or Recorder statistics.

## [1.0.3](https://github.com/minimicro34/ha-sauron/compare/v1.0.2...v1.0.3) - 2026-11-02

### Changed

- Prioritize installation through the default HACS catalog in the README, retaining custom repository instructions as a fallback.
- Update the HACS badge to reflect default catalog inclusion.

## [1.0.2](https://github.com/minimicro34/ha-sauron/compare/v1.0.1...v1.0.2) - 2026-11-02

### Fixed

- Resolve Home Assistant event-loop blocking during timezone resolution by using the asynchronous timezone helper.
- Synchronize English translations with integration strings and add a translation consistency regression test.
- Align the manifest with HACS category requirements and hassfest key ordering.

## [1.0.1](https://github.com/minimicro34/ha-sauron/compare/v1.0.0...v1.0.1) - 2026-11-02

### Changed

- Prepare the integration for inclusion in the default HACS catalog.

## [1.0.0](https://github.com/minimicro34/ha-sauron/compare/v0.6.4...v1.0.0) - 2026-10-24

### Added

- Built-in `custom:sauron-card` for Home Assistant dashboards, with automatic frontend resource registration in Lovelace storage mode and no Mushroom or ApexCharts dependency.
- Responsive compact and detailed layouts, compatible with Home Assistant Sections dashboards and narrow mobile screens.
- Consumption overview showing the latest published daily value, weekly/monthly/yearly totals, and estimated and physical water indexes.
- Interactive daily water consumption chart with 7-, 30- and 90-day periods, m³ values, readable date labels and grid, and immediate hover/touch tooltips.
- Recorder-backed historical chart using SAURon's existing dated daily water statistics, rather than reconstructing history from the latest sensor state.
- Expandable information and diagnostics section covering data freshness, meter details and remote-reading technology.
- Visual card editor, automatic integration entity discovery and optional configuration-entry selection for multiple SAUR subscriptions.
- Frontend registration regression tests and JavaScript card tests, plus four README screenshots for 7/30/90-day views and diagnostics.

### Changed

- Register the card's JavaScript module automatically and version its resource URL from the integration manifest so updates refresh the frontend asset.
- Improve chart readability, m³ scale, date spacing, diagnostics layout and Sections-card sizing through the beta cycle.
- Document card configuration, screenshots and JavaScript validation in `README.md` and `CONTRIBUTING.md`.
- Document the already-implemented token persistence and expiry-aware authentication lifecycle in `docs/token-persistance.md`, retaining the original design as a historical reference.
- Bump the integration version to `1.0.0`.

### Fixed

- Correctly interpret Recorder timestamps provided as Unix seconds (numbers or strings) or milliseconds, preventing incorrect dates in the consumption chart.
- Preserve real zero-consumption days as zero rather than treating them as missing or interpolating their values.
- Correct Lovelace resource versioning on integration upgrades and improve the card's rendering in Sections dashboards.
- Make chart tooltips appear immediately on interaction instead of requiring a prolonged hover.

### Removed

- Obsolete `lovelace_examples/water_dashboard.yaml` example, superseded by the bundled Lovelace card.
- Outdated beta-1 Lovelace card test guide.

## [0.6.4](https://github.com/minimicro34/ha-sauron/compare/v0.6.3...v0.6.4) - 2026-10-21

### Fixed

- Treat HTTP 401/403 returned by a SAUR data endpoint after successful token renewal as a transient API failure, rather than incorrectly requesting Home Assistant account reauthentication.
- Preserve genuine invalid-credential errors so that Home Assistant still requests reauthentication when the login itself is rejected.
- Schedule config-entry reload explicitly after successful reauthentication to avoid the Home Assistant 2026.12 update-listener compatibility warning.

### Changed

- Distribute the maintained fork under GPL-3.0 while preserving the original MIT license and copyright notices in `LICENSE-MIT`.

### Changed

- No changes to Recorder statistics, historical imports or the 36-month audit limit.
- Home Assistant 2026.12 reauthentication reload compatibility addressed; runtime validation remains recommended.

## [0.6.3](https://github.com/minimicro34/ha-sauron/compare/v0.6.2...v0.6.3) - 2026-10-20

### Added

- Read-only historical daily preview (up to 36 days) and coverage audit (up to 36 months), with missing-day and ledger-conflict reporting.
- Guarded historical Recorder import with contiguous-date, existing-row and explicit-confirmation checks, plus a positive baseline for all imported and existing cumulative statistics.
- Read-only negative-baseline repair preview and an explicitly confirmed, idempotent Recorder cumulative adjustment.
- Persistent repair status and verification of all historical and existing cumulative sums before marking a repair complete.
- Expanded regression coverage for interrupted or partially applied imports, malformed or contradictory Recorder rows, invalid offsets, repeated verification, and safe publication resumption.

### Fixed

- Avoid negative initial Energy Dashboard consumption by importing positive historical sums and rebasing existing cumulative sums in the same Recorder task.
- Preserve a verified positive cumulative baseline across later SAURon Recorder publications.
- Pause Recorder publication while an earlier historical import awaits repair verification.

### Known Limitations

- First-time historical imports use a pending safety marker and require read-only Recorder verification before automatic publishing resumes. Existing negative-baseline beta imports can be repaired through the dedicated action.
- A subsequent automatic SAUR publication after a verified baseline repair still needs field validation.

## [0.6.2](https://github.com/minimicro34/ha-sauron/compare/v0.6.1...v0.6.2) - 2026-10-17

### Added

- Permanent dated Recorder water statistics, published automatically without an experimental option. Historical daily readings remain available in the Home Assistant Energy Dashboard.
- Regression coverage for HTTP 500 recovery and permanent Recorder publishing.

### Changed

- Retained the existing daily consumption ledger, stable statistic ID and historical correction handling across upgrades.
- Documented the dated Recorder source, local 23:00 daily timestamps and Energy Dashboard setup.

### Fixed

- Retry a monthly HTTP 500 once after 2 seconds when rebuilding the estimated index. A recovered request logs at INFO; persistent failures preserve the previous estimate and use the existing 2/5/10-minute backoff.
- Removed temporary monthly availability probing and its verbose diagnostic warnings.

## [0.6.1](https://github.com/minimicro34/ha-sauron/compare/v0.6.0...v0.6.1) - 2026-10-14

### Fixed

- Declared optional Recorder integration ordering in `after_dependencies` to satisfy Hassfest without requiring Recorder to be enabled.
- Aligned integration manifest version with the corrective release.

## [0.6.0](https://github.com/minimicro34/ha-sauron/compare/v0.5.2...v0.6.0) - 2026-10-13

### Added

- Added a previous-week consumption sensor based on the completed ISO week, including consumption published late by SAUR.
- Added experimental date-aligned Recorder statistics reconstruction and regression tests for late publication, corrections, month boundaries and timezone offsets.
- Added a `make fix` target for Ruff formatting and automatic lint fixes.

### Changed

- Added an explicit, disabled-by-default experimental Recorder option for controlled testing, with English, French, German and Spanish translations.
- Recorder writes remain opt-in, pending real-world validation.
- Persisted a daily consumption ledger for historical Recorder statistics across Home Assistant restarts and physical meter readings, rebuilding cumulative sums without resetting at each reading. Legacy preview anchors without a ledger remain blocked for safety.
- Fetches a rolling 35-day correction overlap and missing consumption months, even after a newer physical meter reading. Corrected days rebuild later cumulative sums; unchanged ledgers skip Recorder imports. Failed backfills leave the previous ledger unchanged; regression tests cover cross-month recovery and API failures.
- Prevented partial historical imports when SAUR daily data has missing dates, including gaps between meter readings, rather than writing understated cumulative totals.
- Added regression tests ensuring unchanged daily ledgers skip Recorder imports and corrected historical days reimport updated cumulative sums.
- Documented Recorder's existing-row update behavior and the remaining need for real-database validation.
- Updated development and integration documentation for the experimental Recorder safeguards.

## [0.5.2](https://github.com/minimicro34/ha-sauron/compare/v0.5.1...v0.5.2) - 2026-09-14

### Added

- Added a **Last successful poll** diagnostic timestamp so API health can be distinguished from delayed SAUR publication.
- Added data-freshness tests covering daily-date age calculation and the new default stale threshold.
- Expanded integration lifecycle, API client and coordinator tests to reach **94.36% global coverage**, with `__init__.py` and the API client fully covered.

### Changed

- **Data age** now measures the age of the latest daily consumption actually published by SAUR instead of the time elapsed since the latest API fetch.
- The stale-data Repair Issue now uses that same latest daily consumption date, keeping the diagnostic sensor and alert semantics aligned.
- The default stale-data threshold is now **72 hours** instead of 36 hours to better tolerate delayed publication across weekends; existing user-configured thresholds are preserved.
- The latest known daily consumption and its date are kept when a temporary monthly-data failure prevents fresh enrichment.
- Updated English, French, German and Spanish wording to distinguish data publication age from polling health.
- Bumped the integration manifest version to **0.5.2**.
- Raised the enforced minimum global test coverage from **80% to 90%**; `make check` and CI now fail below that threshold.

## [0.5.1](https://github.com/minimicro34/ha-sauron/compare/v0.5.0...v0.5.1) - 2026-09-14

### Added

- Added a **Latest daily consumption date** diagnostic sensor so delayed SAUR daily values are no longer presented without their actual date.
- Added retry backoff for temporary server-side failures affecting estimated-index reconstruction: 2 minutes, then 5 minutes, then 10 minutes until recovery.
- Added recovery logging when historical monthly data becomes available again.
- Added tests for delayed/unsorted daily values, retry backoff, last-value preservation and recovery.
- Added a `Makefile` for repeatable local compilation, formatting, linting and test commands.
- Added `CONTRIBUTING.md` with the local development, testing, translation and pull-request workflow.

### Changed

- Renamed the daily consumption label from "Yesterday consumption" / "Consommation J-1" to **Latest daily consumption** / **Dernière consommation journalière**.
- HTTP 5xx responses from SAUR data endpoints are now treated as transient server errors; HTTP 4xx handling remains separate.
- The estimated water index now keeps the last valid value during temporary historical-month failures instead of becoming unavailable.
- Estimated-index parsing now ignores malformed values outside the required reconstruction date range while still rejecting malformed in-range data.
- Updated English, French, German and Spanish translations and documentation to reflect delayed SAUR publication.
- Python quality validation now uses the same `make check` entry point locally and in GitHub Actions.

## [0.5.0](https://github.com/netnic0/ha-sauron/compare/ha-sauron-v0.4.1...minimicro34:v0.5.0) - 2026-09-12

### Added

- Added an **Estimated water index** sensor suitable for Home Assistant's Energy Dashboard.
- Reconstruct the cumulative water index from the latest physical SAUR reading plus daily consumption entries published after that reading date.
- Automatically rebase the estimated index whenever SAUR publishes a newer physical meter reading.
- Retrieve the historical monthly consumption payloads required to reconstruct consumption across month boundaries.
- Added tests for cumulative reconstruction, physical-reading rebasing, date boundaries, invalid payloads and rounding.
- Added English, French, German and Spanish translations for the estimated index sensor.
- Added an updated Lovelace water dashboard example with 7-day and 30-day graphs based on the estimated cumulative index.
- Added dashboard sections for optional `utility_meter` counters, diagnostics and physical meter metadata.

### Changed

- The original **Water index** sensor now remains explicitly documented as the latest physical meter reading reported by SAUR.
- Energy Dashboard documentation now recommends the **Estimated water index** instead of the physical reading.
- Refreshed the README and dashboard documentation for the reconstructed cumulative-index workflow.
- Simplified CI validation and aligned it with current project conventions.
- Releases are now managed manually by the maintainers.

### Removed

- Removed Release Please workflow and configuration files.

## [0.4.1](https://github.com/netnic0/ha-sauron/compare/ha-sauron-v0.4.0...ha-sauron-v0.4.1) (2026-06-17)

### Fixed

* **entity,lovelace:** expose meter attrs + fix ApexCharts fill ([#23](https://github.com/netnic0/ha-sauron/issues/23)) ([5e95f51](https://github.com/netnic0/ha-sauron/commit/5e95f51edeb26b70c42a04248688f976525029ff))

## [0.4.0](https://github.com/netnic0/ha-sauron/compare/ha-sauron-v0.3.0...ha-sauron-v0.4.0) (2026-06-17)

### Added

* **device:** enrich device info + water dashboard improvements ([2462bbd](https://github.com/netnic0/ha-sauron/commit/2462bbde21232394ed0cd2393d10e26930fe7fd6))
* **device:** enrich DeviceInfo with meter hardware metadata from delivery_points ([502c5d9](https://github.com/netnic0/ha-sauron/commit/502c5d94c6ac1002a16295bf9d6296ab48e0145a))
* **lovelace:** add meter hardware info section to water dashboard ([46aac6a](https://github.com/netnic0/ha-sauron/commit/46aac6a35d5eba5ee2e8bd87d6bf3d6e69fe7fd6))

## [0.3.0](https://github.com/netnic0/ha-sauron/compare/ha-sauron-v0.2.7...ha-sauron-v0.3.0) (2026-06-17)

### Added

* **coordinator:** use monthly endpoint for daily/weekly/monthly sensors ([a1b1ce2](https://github.com/netnic0/ha-sauron/commit/a1b1ce2922bc7759a0474b95324f834ca93243cc))
* **lovelace:** add water consumption dashboard blueprint ([5048521](https://github.com/netnic0/ha-sauron/commit/5048521bb7660b18c8d04eb7c0bcb2591e9ca0b2))

## [0.2.7](https://github.com/netnic0/ha-sauron/compare/ha-sauron-v0.2.6...ha-sauron-v0.2.7) (2026-06-17)

### Fixed

* **integration:** address P0/P1 code review findings ([3b8b42c](https://github.com/netnic0/ha-sauron/commit/3b8b42cdda6765e7098f7d114d25776e5565c5ec))
* **integration:** address P0/P1 code review findings ([88470d6](https://github.com/netnic0/ha-sauron/commit/88470d677d981a5d4686966b5d98e2b56565edcd))

## [0.2.6](https://github.com/netnic0/ha-sauron/compare/ha-sauron-v0.2.5...ha-sauron-v0.2.6) (2026-06-17)

### Fixed

* **coordinator:** query J-2 for weekly data; take last non-zero day entry ([5debbe1](https://github.com/netnic0/ha-sauron/commit/5debbe1633c61c0306f56b7d60704bb774f20e34))
* **coordinator:** query J-2 for weekly data; take last non-zero day entry ([ce6a5dd](https://github.com/netnic0/ha-sauron/commit/ce6a5dd3219a3402a0aa9ef1c1306e02fa880c45))

## [0.2.5](https://github.com/netnic0/ha-sauron/compare/ha-sauron-v0.2.4...ha-sauron-v0.2.5) (2026-06-17)

### Fixed

* **sensor:** use TOTAL state_class for daily_liters ([fa09344](https://github.com/netnic0/ha-sauron/commit/fa093448cb3528c0ccafbffb6529e9060cd2af01))
* **sensor:** use TOTAL state_class for daily_liters (device_class=WATER requires TOTAL or TOTAL_INCREASING) ([eb69be4](https://github.com/netnic0/ha-sauron/commit/eb69be40acd994ebd19a545bd06d15bc1cc47720))

## [0.2.4](https://github.com/netnic0/ha-sauron/compare/ha-sauron-v0.2.3...ha-sauron-v0.2.4) (2026-06-16)

### Fixed

* **coordinator:** add debug log for weekly API response (diagnostic) ([49f0ddd](https://github.com/netnic0/ha-sauron/commit/49f0ddd7fd7f8b5b06522f22dc70c8f7f974bbdd))

## [0.2.3](https://github.com/netnic0/ha-sauron/compare/ha-sauron-v0.2.2...ha-sauron-v0.2.3) (2026-06-16)

### Fixed

* **brand:** generate proper PNG assets from SAUR SVG + add icon.svg with water drop ([a6e7e19](https://github.com/netnic0/ha-sauron/commit/a6e7e198d9832b92e326336315311a679484d074))
* **coordinator:** query J-1 for daily/weekly data (SAUR always lags by 1 day) ([969d501](https://github.com/netnic0/ha-sauron/commit/969d501203d6f5efc8cd25105645e04eba72592d))
* **i18n+coordinator:** J-1 query, rename weekly/daily sensors, correct sensor date types ([1c989ce](https://github.com/netnic0/ha-sauron/commit/1c989ce67a2651d8884a76c5c999d753c91f80d8))

## [0.2.2](https://github.com/netnic0/ha-sauron/compare/ha-sauron-v0.2.1...ha-sauron-v0.2.2) (2026-06-16)

### Changed

* add MIT license, expand README, fix sensor regression ([6e298ce](https://github.com/netnic0/ha-sauron/commit/6e298ce3eaf90af76f38e2156424e30083727aca))
* MIT license + expanded README + sensor date fix ([907d3e0](https://github.com/netnic0/ha-sauron/commit/907d3e01d3a9a595e67ac6a5a358aee53f3a024a))

## [0.2.1](https://github.com/netnic0/ha-sauron/compare/ha-sauron-v0.2.0...ha-sauron-v0.2.1) (2026-06-16)

### Fixed

* **code-quality:** hotfix from post-v0.2.0 review ([d7756fd](https://github.com/netnic0/ha-sauron/commit/d7756fdeddbfc2ea83ceece8d445f6d8f00e5a07))
* **code-quality:** hotfix from post-v0.2.0 review ([034b6fe](https://github.com/netnic0/ha-sauron/commit/034b6feef15aad068a8e5eae4f3c72408840a741))

## [0.2.0](https://github.com/netnic0/ha-sauron/compare/ha-sauron-v0.1.0...ha-sauron-v0.2.0) (2026-06-16)

### Added

* **coordinator:** compute daily_liters from consecutive index readings ([b2843bd](https://github.com/netnic0/ha-sauron/commit/b2843bdbe13651bf2f792ce9c970336c14420de3))
* **pr1:** align API client with real SAUR field names + complete i18n + tests ([485827e](https://github.com/netnic0/ha-sauron/commit/485827edf061834053363f0430ff7448da0052f3))
* **pr1:** align SAUR API client with real field names, complete i18n, add tests ([168fd36](https://github.com/netnic0/ha-sauron/commit/168fd36e7c461ecbefb24ee4b2c9ea9bdc612502))
* **scaffold:** initial SAURon integration skeleton ([c354e1f](https://github.com/netnic0/ha-sauron/commit/c354e1f1f52218609a63a8cd2e2a6f986f5db143))

### Fixed

* **ci:** sort manifest keys for hassfest + add brand PNG assets for HACS ([1b38c72](https://github.com/netnic0/ha-sauron/commit/1b38c72724d97ac3c2a92061aa9ea7171adc43af))
