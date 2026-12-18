# Acceptance review and documentation (Stage 7)

- Timestamp: 2026-12-18 18:40:28 KST
- Stage / requirements: Stage 7; PASS: M01, M20, M21, M22, M23 (all
  M01–M23 and B01–B04 now PASS)
- Status: COMPLETED
- Baseline: Git repository not initialized

## Objective

Review every matrix row, close remaining evidence gaps, finalize the
README, and run the final gates on Python 3.10 and 3.12.

## Changes

- src/budget_app/cli.py: `_category_names` helper removes duplicated
  "no categories" check from `add` and `recurring add` (no behavior
  change).
- tests/test_cli.py: `test_every_data_command_reports_corruption_cleanly`
  (list, search, summary, update, delete, import, export, category
  remove, add on a corrupt ledger → exit 1, error + hint, no traceback,
  bytes unchanged, no export file) on both formats.
- README.md: rewritten (Korean) with run instructions, global options,
  command table and examples, input rules, exit codes, file paths,
  interchange schema, bonus behavior, structure, verification.
- docs/requirements-matrix.md: evidence for M01, M20–M23; acceptance
  status line.

## Decisions

- `category remove` stops scanning at the first referencing transaction,
  so corruption after that point is not reported when the category is in
  use (expected short-circuit; the sweep test uses an unused category).
- No behavior changes beyond the refactor; scope unchanged.

## Verification

- Python: 3.12.8 and 3.10.20
- Commands: `python3 scripts/check.py`;
  `~/.pyenv/versions/3.10.20/bin/python scripts/check.py`;
  `PYTHONPATH=src python3 -m unittest discover -s tests`
- Result: exit 0 on all; 241 tests OK; static checks passed.
- AST audit of src/ and tests/: no unused imports; every function in
  src/ fully annotated. Import graph: cli → services → storage → models,
  no cycles.
- Every README example command executed successfully against a scratch
  `--data-dir`; relative Markdown links verified.
- database/ contains only .gitkeep (no test or check touched it).

## Remaining work / risks

- Single-process, single-writer design: no file locking; atomic replace
  is per file, not a multi-file transaction.
- `check.py` is not a full PEP 8 checker or type checker (manual review
  only); no static type checker was run (none in stdlib).
- Git is not initialized; nothing committed (per project rules).
- Display width uses East Asian Width; emoji/ambiguous-width characters
  may misalign in some terminals.

## Next action

Implementation complete. Optional next steps on user request: initialize
Git and commit, manual exploratory testing in a real terminal (Windows
console in particular), or further features (restore command, rule
start/end months).
