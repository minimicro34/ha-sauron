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

Run the same Python suite in `tests/` for normal CI, signed-release quality checks and the compatibility matrix, using matching Home Assistant and `pytest-homeassistant` versions. Install dependencies from `requirements-dev.txt` and run from the repository root without an editable installation.

Keep actual Home Assistant classes and exception types intact. Never replace Home Assistant modules in `sys.modules` or reintroduce global HA stubs. Scope mocks to the individual test or fixture and patch the actual callable used by the integration. Preserve native config-flow and coordinator regression checks; use an active asyncio event loop where required. Do not remove, skip or weaken tests merely to obtain a passing CI.

Distinguish mocked Recorder tests from real database validation. Never claim field validation without evidence.

## Home Assistant compatibility policy

- The maintainer defines the supported minimum, currently Home Assistant 2026.11.0. Keep the fixed Minimum channel, `hacs.json` and user-facing documentation aligned; changing the support policy requires maintainer approval. Older versions outside the policy are not thereby proven incompatible.
- Stable tracks the latest stable release; Previous tracks the latest stable release of the preceding monthly series; Beta tracks the next published prerelease of a later monthly series. Baseline is the newest discovered matching stable pair, added conditionally when it is not already a target.
- Use matching Home Assistant and official `pytest-homeassistant` versions on Python 3.14. Normal CI uses Python 3.14 and Node.js 24.
- Compatibility discovery runs daily according to the schedule defined in `.github/workflows/compatibility.yml`. The workflow also supports manual dispatch and runs on pull requests that change the compatibility workflow. Manual and applicable PR runs execute the available matrix. Scheduled runs may skip tests when all available channel/HA targets have previously passed actual Python compatibility tests on the same commit. This does not verify the identity of every installed dependency.
- Consult the generated report and corresponding Actions jobs before claiming compatibility; verify the tested commit, versions and actual test execution. Distinguish PASSED, FAILED, NOT TESTED and SKIPPED. A skipped run is not a new successful validation.
- Matrix Python line coverage is informative, not a blocking threshold. Compare equivalent test suites and coverage scopes on the same commit; normal CI coverage gates remain authoritative.
- Preserve meaningful tests and keep warnings visible. Known external dependency warnings do not by themselves invalidate passing tests; investigate new or materially worsening warnings. Do not weaken tests or suppress warnings merely to obtain a passing CI.
- Automated compatibility, maintainer support policy and real-hardware validation are distinct. Never infer hardware validation from automated tests.

For SAURon, preserve the normal CI coverage exclusions in the compatibility matrix. Normal CI resolves Home Assistant through the official `pytest-homeassistant[bluetooth]` dependency with the supported minimum; the matrix installs the exact matching HA and plugin versions for each selected channel alongside `requirements-dev.txt`. Verify the resolved versions rather than assuming normal CI matches the rolling Stable channel.

## GitHub and releases

- Use dedicated branches and focused pull requests targeting `main`. Keep unrelated changes separate.
- Make changes and merge only within the explicitly approved scope; obtain maintainer approval before expanding it. Verify the diff and exact latest PR head; wait for every applicable CI, Compatibility, Hassfest and HACS check to complete successfully, including documentation-only PRs. Do not treat unavailable matrix targets as tested.
- Use squash merges and preserve automatic branch deletion. Verify the resulting default-branch CI and branch deletion after merging.
- Preserve the existing Signed release workflow, GPG signing, permitted release branches, version/tag formats and release-note conventions. Follow the repository-specific release procedure; verify manifest, tag, changelog and validation requirements.
- A dry-run is mandatory when changing the signing or publication process. It is not mandatory for each release when the signed workflow is unchanged and already performs all necessary validation.
- Internal CI or documentation changes do not automatically require a new version. Do not publish releases or modify repository settings without maintainer approval.

## Knowledge maintenance

- `AGENTS.md`: persistent agent instructions and project rules.
- `MEMORY.md`: manually maintained technical decisions, verified observations, constraints and open investigations. Update it when significant publishable technical knowledge changes; record evidence and uncertainty. Preserve project-specific knowledge without duplicating the README, changelog, source code or contribution procedures.
- `CONTRIBUTING.md`: operational development, validation and release procedures.
- [`COMPATIBILITY.md`](https://github.com/minimicro34/ha-sauron/blob/compatibility-report/COMPATIBILITY.md): automatically generated compatibility history on the dedicated `compatibility-report` branch, including tested commits, environment versions, statuses, available JUnit counts and measured coverage.

Do not copy changing CI results, test counts or measured coverage into AGENTS.md or MEMORY.md. Preserve historical technical evidence and required thresholds. Do not manually edit the generated compatibility report. Monitoring remains read-only.
