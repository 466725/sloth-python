# Sloth Python Testing Guide

Run commands from the repository root unless a step explicitly changes
directories. Start with the smallest suite that covers your change; browser,
database, and network suites may need additional services or configuration.

## Test suites

| Suite | Location | What it covers |
| --- | --- | --- |
| pytest | `tests/` | Python unit, integration, UI, AI, and data-driven tests |
| Robot Framework | `tests/robot_tests/` | Keyword-driven API, UI, and behavior tests |
| Performance assets | `tests/performance/` | JMeter, Locust, Postman, and LoadRunner assets; see the [performance testing guide](performance/load_test-guide.md) |

## Python setup

Python 3.14 is the minimum and current CI-tested version. Install
[uv](https://docs.astral.sh/uv/getting-started/installation/) and sync the
locked dependencies from the repository root:

```powershell
uv sync --locked --python 3.14
```

No activation is needed. Sync removes packages not in the selected dependency
groups. Database-backed tests use a disposable MySQL container, so Docker and
the `mysql:8.0` image must be available. The fixture creates a fresh database
for each test and removes it afterward; it does not use a developer database.

Install Playwright's Python browser when running Python UI tests:

```powershell
uv run --locked python -m playwright install chromium
```

AI and network tests may need provider credentials, network access, or external
services. Keep credentials in the environment and run those tests separately
when their prerequisites are available.

## pytest

Pytest settings and markers are configured in the root `pyproject.toml`.
Results and logs are written under `temps/test-results-pytest/`.

```powershell
# Run all discovered Python tests
python -m pytest

# Run the unit and API smoke selection used by CI
python -m pytest -m "unit or api" --tb=short

# Run the broader CI regression selection (excludes AI-marked tests)
python -m pytest -m "not ai" --tb=short --maxfail=5

# Run one test file or one test case
python -m pytest tests\unit\test_calculator.py -q
python -m pytest tests\pytest_tests\test_csv_reader.py::test_read_csv_to_list_converts_numeric_cells_to_int -q

# Run UI-marked tests or the Tangerine browser suite
python -m pytest -m ui
python -m pytest tests\pytest_tests\ui_suites\tangerine -q
```

Use Playwright Codegen to record browser actions:

```powershell
python -m playwright codegen https://www.tangerine.ca/en/personal
```

Set `PW_HEADLESS=false` to open a visible browser. `PW_SLOW_MO=200` slows
Playwright actions by 200 milliseconds for debugging. These are Python pytest
tests; run them with `python -m pytest`, not `npx playwright test`.

## Robot Framework

Robot suites are under `tests/robot_tests/`. Reports are written to the
directory passed to `--outputdir`.

```powershell
# Run the API and keyword-driven smoke suites used by CI
python -m robot --outputdir temps\test-results-robot `
  tests\robot_tests\api_suites `
  tests\robot_tests\test_basics.robot `
  tests\robot_tests\test_data_driven.robot `
  tests\robot_tests\test_data_driven_with_csv.robot `
  tests\robot_tests\test_keyword_driven.robot

# Run all Robot suites
python -m robot --outputdir temps\test-results-robot tests\robot_tests

# Check suite syntax and keyword wiring without running the tests
python -m robot --dryrun --outputdir temps\test-results-robot tests\robot_tests
```

Robot writes `output.xml`, `log.html`, and `report.html` to the output
directory. Some API suites need service credentials or network access; check
the selected suite before running it.

## Test results and CI

The GitHub Actions smoke job runs pytest with `unit or api` markers and a
selected set of Robot suites. The scheduled/manual regression job runs pytest
with `not ai`, all suites under `tests/robot_tests/`, and installs Playwright
browsers for Python UI tests. Python lint and auto-fix jobs use Ruff. Generated
pytest, Robot, browser, and Allure results live under `temps/` and should not be
committed.

The CI Python correctness check uses `python -m ruff check . --select
E9,F63,F7,F82`. The pull-request auto-fixer runs Ruff's configured safe fixes
and formatter only on changed `.py` and `.pyi` files; it skips deleted files
and refuses incomplete file lists. See
[`scripts/ci/python-auto-fix.sh`](../scripts/ci/python-auto-fix.sh) and
[GitHub CI](../.github/workflows/ci.yml) for details.

## Performance testing

Performance assets are not part of the pytest or Robot commands above. Follow
the setup and environment requirements of JMeter, Locust, Postman, or LoadRunner
before running them. See the
[performance testing guide](performance/load_test-guide.md) for the asset
inventory, setup, and scenario guidance.
