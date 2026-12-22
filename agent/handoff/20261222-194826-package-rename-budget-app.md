# Package name: budget_app (console-budget is the repository only)

- Timestamp: 2026-12-22 19:48:26 KST
- Stage / requirements: packaging correction requested by the user.
  Supersedes the `console-budget` naming from 20261222-184141. No
  requirement status changed.
- Status: COMPLETED
- Baseline: branch `release/1.0.0` at `9cdf2a7`, plus the uncommitted
  README and doc work from 192334, 193139 and 194357.

## Objective

`console-budget` is only the GitHub repository name. The package and
invocation name must be `budget_app`. Update README, the project
structure, pyproject.toml and everything that depends on them.

## Changes

- pyproject.toml:
  - `name = "budget_app"`.
  - The console script is now `budget_app = "budget_app.cli:main"`
    (it was `console-budget`).
  - `packages = ["budget_app", "budget_app.storage"]`.
  - The repository URL is unchanged.
- src/console-budget/ deleted: the launcher package went through
  `git rm` (staged deletion only, no commit), and its leftover
  `__pycache__` was removed.
- src/budget_app/cli.py: `PROG = "python -m budget_app"`, with the
  module docstring and `--data-dir` help updated to match.
- src/budget_app/storage/__init__.py: the fallback data dir for a
  regular install is now `~/.budget_app/database` (it was
  `~/.console-budget/database`). Checkouts and editable installs still
  use `<repo>/database`.
- tests:
  - The launcher test became
    `HelpTests.test_usage_names_the_module_invocation`.
  - The `--version` test and the DefaultPathTests now expect the new
    names.
  - `run_cli` no longer takes a `module` parameter.
  - Still 245 tests.
- README.md:
  - The package name sentence now notes that console-budget is the
    repository.
  - The install notes add `pip show` and `pip uninstall budget_app`
    and explain that `console-budget` in `pip install -e` is the clone
    directory.
  - Two run methods remain: `python3 -m budget_app` and `budget_app`.
  - Every example command uses `python -m budget_app`.
  - The help and usage outputs were re-captured, because the wrapping
    changes with the program name.
  - The structure tree and the data-dir table were updated.
- agent/guides/project-structure.md: launcher removed and pyproject
  comment updated. docs/requirements-matrix.md: packaging paragraph
  rewritten.
- Historical records (handoffs, terminal-test-report.md) are unchanged.

## Verification

- `python3 scripts/check.py` → 245 OK; on 3.10.20 → 245 OK.
- `python3 scripts/demo.py` → exit 0, OVERALL: PASS.
- Throwaway venv, with HOME redirected:
  - `pip install <repo>` → `pip show` reports Name budget_app,
    Version 1.0.0, and site-packages holds `budget_app` and
    `budget_app-1.0.0.dist-info`.
  - `python -m budget_app --version` and the `budget_app` script
    print `python -m budget_app 1.0.0`.
  - Data was created under $HOME/.budget_app/database.
  - `python -m console-budget` gives "No module named console-budget".
- `pip install -e <repo>` → `default_data_dir()` is `<repo>/database`.
  Build artifacts were removed.
- After the change, `grep console-budget` finds only the repository
  name, the URL and the clone directory.
- database/ contains only .gitkeep. Not committed or pushed.

## Remaining work / risks

- Anyone who installed the earlier `console-budget` distribution needs
  `pip uninstall console-budget`. Data in `~/.console-budget` is not
  migrated (only test venvs used it here).
- `pip install git+…/console-budget` serves `main`, which still has the
  old packaging until this work is committed and merged.

## Next action

On user request: commit and push the release branch, merge, and tag
v1.0.0.
