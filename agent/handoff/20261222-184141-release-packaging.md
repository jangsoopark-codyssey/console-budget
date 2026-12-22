# Release packaging (console-budget 1.0.0)

- Timestamp: 2026-12-22 18:41:41 KST
- Stage / requirements: post-Stage 7 release work requested by the
  user. Makes the app pip-installable and runnable as
  `python3 -m console-budget`. No requirement status changed.
- Status: COMPLETED
- Baseline: branch `release/1.0.0` created from `main` at `a8ffbeb`.

## Objective

Make the project installable with
`pip install git+https://github.com/jangsoopark-codyssey/console-budget`
or `pip install -e console-budget`, and runnable with
`python3 -m console-budget`. Work on a release branch, then commit and
push it (as the user asked).

## Changes

- pyproject.toml (new):
  - Uses the setuptools>=64 backend. Distribution `console-budget`,
    `requires-python >=3.10`, no runtime dependencies.
  - The version comes from `budget_app.__version__` (1.0.0).
  - Console script `console-budget = budget_app.cli:main`.
  - Explicit packages `budget_app`, `budget_app.storage` and
    `console-budget` under `src/`.
- src/console-budget/ (new): `__init__.py` and a launcher `__main__.py`
  that calls `budget_app.cli.main`. Only `python -m` can use it.
  `import` cannot, because of the hyphen.
- src/budget_app/__init__.py: adds `__version__ = "1.0.0"`.
- src/budget_app/cli.py:
  - Adds a `--version` option.
  - `PROG` is now `python -m console-budget`.
  - The `--data-dir` help text describes both default locations.
- src/budget_app/storage/__init__.py: `default_data_dir(anchor=None)`
  - A checkout or editable install (`<root>/src/budget_app` with a
    `<root>/pyproject.toml`) keeps `<root>/database`.
  - Otherwise it uses `~/.console-budget/database`, so an installed
    package never writes into site-packages.
- tests: 4 new tests, for 245 in total.
  - `HelpTests.test_console_budget_launcher_runs_the_cli` and
    `test_version_option`.
  - `DefaultPathTests.test_installed_package_uses_home_directory` and
    `test_checkout_without_pyproject_is_not_a_repository`.
  - `run_cli` gained a `module` parameter.
- .gitignore: build/, dist/, *.egg-info/.
- README.md: an install section (git URL, editable, console script,
  source run), `python -m console-budget` in every example, a table of
  default data directories, and the structure.
- docs/requirements-matrix.md: a packaging paragraph.
- agent/guides/project-structure.md: adds pyproject.toml and
  src/console-budget.

## Decisions

- The import package stays `budget_app`, so modules, tests, demo and
  docs need no rename. `python -m budget_app` still works.
- The hyphenated launcher package exists because the user asked for
  `python3 -m console-budget` exactly. CPython's `-m` resolves
  hyphenated package directories (checked on 3.10.20 and 3.12.8).
- Stdlib-only still holds at runtime. setuptools is only the build
  backend that pip fetches during installation.
- The home-directory fallback is new behavior for regular installs. The
  mission's `database/` default is kept wherever a repository exists.

## Verification

- `python3 scripts/check.py` (3.12.8) → static checks passed, 245 OK.
  The 3.10.20 run → 245 OK.
- `python3 scripts/demo.py` → exit 0, OVERALL: PASS.
- Throwaway venvs in the scratchpad, with HOME redirected:
  - `pip install <repo>` on 3.12 → `python -m console-budget --version`
    printed `python -m console-budget 1.0.0`. The `console-budget`
    script and `python -m budget_app` worked. The default data dir was
    $HOME/.console-budget/database, and the ledger files were created
    there.
  - `pip install -e <repo>` on 3.12 → `default_data_dir()` is
    `<repo>/database` (computed only, nothing written).
  - `pip install <repo>` on 3.10.20 → `--version` and `summary` work.
- database/ contains only .gitkeep. Build artifacts were removed.

## Remaining work / risks

- `--version` always prints the `python -m console-budget` prog name,
  even when started as `console-budget` or `python -m budget_app`.
- The pyproject.toml license field is empty; the repository has no
  license file.
- No wheel or sdist is published to PyPI, and no tag was created.

## Next action

On user request: merge `release/1.0.0` into `main`, tag `v1.0.0`,
and/or add a license.
