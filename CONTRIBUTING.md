# Contributing to SAURon

Thank you for your interest in contributing to **SAURon**.

Contributions are welcome, including bug fixes, new features, documentation improvements, translations, and tests.

---

## Development environment

Clone the repository and install the development dependencies:

```bash
git clone https://github.com/minimicro34/ha-sauron.git
cd ha-sauron

python3 -m venv .venv-sauron
source .venv-sauron/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

The project CI currently runs on Python 3.14 and Node.js 24. Install both before running the full validation. Use an isolated virtual environment with matching Home Assistant and pytest-homeassistant versions. Run the tests from the repository root without an editable install: setuptools' synthetic namespace path can break Home Assistant's custom integration discovery. `requirements-dev.txt` supplies both development and runtime dependencies.

---

## Development workflow

Create a dedicated branch for your changes:

```bash
git switch main
git pull
git switch -c feature/my-change
```

Format the code when needed:

```bash
make fix
```

`make fix` formats the repository and applies Ruff's automatic lint fixes. Use `make format` when only formatting is needed. Review the resulting diff before committing.

Run the complete local validation before committing:

```bash
make check
```

`make check` runs the same Python and JavaScript quality checks used by the GitHub Actions workflow:

- Python bytecode compilation
- Ruff formatting and lint
- Mypy strict type checking
- pytest with coverage (minimum 90%)
- JavaScript card regression tests

Additional Makefile targets are available:

```bash
make compile
make format
make format-check
make fix
make lint
make typecheck
make test
make test-js
make clean
```

The bundled Lovelace card also has JavaScript syntax and regression checks:

```bash
node --check custom_components/sauron/www/sauron-card.js
make test-js
```

Run these checks when changing the card or its visual editor. The JavaScript regression tests are already included in `make check`; the syntax check can also be run separately.

Hassfest and HACS validation remain part of GitHub Actions.

---

## Tests

Please add or update tests whenever a functional change is introduced.

Run the complete test suite with coverage:

```bash
make test
```

The project enforces a **minimum global test coverage of 90%**. `make test`, `make check`, and the Python quality CI job fail if coverage drops below that threshold.

New or changed behavior should be covered by meaningful tests. Do not add tests solely to satisfy the percentage: prefer exercising functional paths, error handling, recovery behavior, and relevant edge cases.

The current coverage may be higher than the enforced minimum; contributors should preserve or improve useful coverage whenever practical.

---

## Recorder historical statistics

SAURon publishes dated daily water statistics automatically through Home Assistant Recorder. Historical backfills and cumulative baseline repairs are separate, guarded maintenance actions; they are not ordinary polling operations.

Before changing the historical importer, cover partial or interrupted Recorder writes, duplicate verification and corrections, missing or malformed daily rows, timezone boundaries, restart persistence, and publication resumption. A queued write is **not** proof of completion: use the read-only verification action and retain the pending marker until Recorder rows are verified. Never repeat a queued import blindly.

The positive first-import path has automated Recorder regression coverage, but still requires validation against a fresh real Recorder database. Keep statistic IDs and existing cumulative offsets compatible across upgrades.

---

## Translations

When adding or changing user-facing strings:

- update `custom_components/sauron/strings.json`;
- update the corresponding files in `custom_components/sauron/translations/`;
- keep translation keys synchronized between languages;
- do not remove existing translation keys without checking their usage.

Run the project validation checks before committing translation changes.

---

## Pull requests

Before opening a Pull Request:

- keep the PR focused on a single logical change;
- update your branch from the latest `main`;
- run `make format` when code formatting changed;
- run `make check`;
- keep global test coverage at or above **90%**;
- update `CHANGELOG.md` for user-visible changes;
- update the README or other documentation when appropriate.

Please describe:

- what changed;
- why the change was needed;
- how it was tested;
- any compatibility considerations.

---

## Commit messages

Use short, descriptive commit messages written in the imperative mood.

Examples:

```text
Handle delayed daily consumption
Add estimated index retry tests
Update water dashboard example
Improve SAUR API error handling
```

---

## Reporting issues

When reporting a bug, please include:

- Home Assistant version;
- SAURon version;
- installation method (HACS or manual);
- relevant logs;
- diagnostics generated by Home Assistant when available;
- steps to reproduce the issue.

Please remove or anonymize sensitive information before publishing logs or diagnostics.

---

## Security and privacy

Never publish:

- SAUR account credentials;
- authentication tokens, cookies, or session identifiers;
- private API data that can identify an account or contract;
- any other private authentication information.

---

## Code style

This project follows Home Assistant development conventions whenever applicable.

Please refer to:

https://developers.home-assistant.io/

Contributions should:

- pass `make check`, including strict Mypy checks;
- use explicit types and narrowly scoped, justified compatibility exceptions rather than blanket suppressions;
- keep global test coverage at or above **90%**;
- include tests when appropriate;
- keep translations synchronized;
- follow the existing project style.

---

Thank you for helping improve SAURon.

## Home Assistant compatibility

Normal CI and the compatibility matrix run the same Python suite in `tests/`
using pytest-homeassistant. The suite includes native HA config-flow and type
regression checks as well as targeted mocks for API and Recorder behavior.

Use matching homeassistant and pytest-homeassistant versions. The matrix runs daily according to the schedule defined in `.github/workflows/compatibility.yml`, manually and on applicable pull requests, testing Stable,
Previous, Beta, fixed Minimum (Home Assistant 2026.11.0) and conditional Baseline when available. NOT TESTED is not a pass.
Coverage is informative in the matrix; normal CI retains its 90% gate.
See the [generated compatibility report](https://github.com/minimicro34/ha-sauron/blob/compatibility-report/COMPATIBILITY.md) for tested commits,
exact versions, statuses, test counts and coverage. SKIPPED is not a new successful validation.
Automated tests do not establish real Recorder or hardware validation.
