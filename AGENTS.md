# Agent instructions

## Project context

SAURon monitors SAUR water consumption in Home Assistant and publishes dated Recorder statistics. Read MEMORY.md, README.md, CONTRIBUTING.md and CHANGELOG.md before making changes. Preserve upstream attribution.

## Development rules

- Keep physical meter readings, estimated indexes and dated consumption statistics independent.
- Preserve entity and statistic identities, subscription isolation and storage compatibility.
- Never substitute zero for missing daily readings.
- Preserve calendar boundaries, timezone handling, correction overlap and cumulative offsets.
- Preserve authentication recovery, monthly caching and independent retry schedules.
- Keep translations synchronized and asynchronous operations non-blocking.
- Never publish credentials, tokens, cookies, account identifiers or private consumption records.

## Recorder safety

- Normal automatic publication and exceptional historical maintenance are distinct.
- Never execute a real historical import or baseline repair without explicit maintainer authorization and a full Home Assistant backup.
- Use read-only preview and coverage checks before proposing a write.
- Preserve contiguous-date checks, Recorder preflight, explicit confirmation and persistent pending markers.
- A queued write is not proof of completion. Never repeat a queued import or adjustment blindly.
- Verify actual Recorder rows using the read-only verification action before resuming publication.
- Test partial writes, interruptions, duplicate verification, restart persistence and subsequent publication.
- Never configure both the estimated index and dated statistic as independent water sources for the same meter.

## Frontend

The bundled card lives in custom_components/sauron/www/sauron-card.js. Preserve entry-scoped discovery and Recorder-backed charts. Do not reconstruct historical daily consumption from the latest sensor state.

## Validation

Use an isolated environment with Python 3.14 and Node.js 24, following CONTRIBUTING.md.

Run `make check`, including strict mypy, Python tests with coverage and JavaScript regression tests. The minimum global coverage is 90%.

Distinguish mocked Recorder tests from real database validation. Never claim field validation without evidence.

## GitHub and releases

Use dedicated branches and focused pull requests. Wait for all applicable CI, Hassfest and HACS checks before squash merging. Preserve automatic branch deletion, the existing signed release workflow, GPG signing and release-note conventions. Do not publish releases or change repository settings without maintainer approval.

## Knowledge maintenance

Record verified decisions and open investigations in MEMORY.md. Avoid duplicating existing documentation.

Keep the documentation roles distinct:

- `AGENTS.md`: persistent instructions for agents.
- `MEMORY.md`: manually maintained technical decisions, verified observations, constraints and open investigations.
- [`COMPATIBILITY.md`](https://github.com/minimicro34/ha-sauron/blob/compatibility-report/COMPATIBILITY.md): automatically generated compatibility history on the dedicated `compatibility-report` branch.

Before claiming automated compatibility with a Home Assistant version, consult the report and corresponding GitHub Actions results, including the tested commit and actual test execution. Distinguish PASSED, FAILED, NOT TESTED and SKIPPED. A skipped run is not a new validation; automated tests do not establish hardware validation. Compatibility reports include non-blocking Python line coverage of the integration from the classical unit suite plus isolated real-HA smoke tests, executed in separate Python processes with combined coverage and the normal CI coverage exclusions. Compare equivalent test suites on the same commit across HA versions. Normal CI coverage thresholds remain authoritative.

Do not duplicate changing compatibility results, test counts or measured coverage in `MEMORY.md` or `AGENTS.md`. Preserve lasting technical findings and required coverage thresholds. Do not manually edit the generated compatibility report. Monitoring remains read-only.
