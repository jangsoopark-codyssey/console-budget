# CSV import / export (Stage 5)

- Timestamp: 2026-12-18 18:32:24 KST
- Stage / requirements: Stage 5; PASS: M16, M17, M18; partial: M02, M20
- Status: COMPLETED
- Baseline: Git repository not initialized

## Objective

Backend-neutral CSV interchange: all-or-nothing validated import with
fresh IDs, filtered export to a new file, cross-format round trip.

## Changes

- src/budget_app/interchange.py (new): `read_import_rows` (UTF-8-sig,
  header rules, `ImportRow` dataclass with per-row shape errors, bound
  `MAX_IMPORT_ROWS = 100_000`, file-level errors mapped to app errors),
  `check_export_target` (refuse existing/live/missing-dir),
  `write_export` (atomic, canonical header, count).
- src/budget_app/validation.py: `month_bounds`, `build_export_range`.
- src/budget_app/services.py: `import_csv` (validate all rows +
  registered categories, report up to 20 row errors, one `add_many`,
  ID-collision retry), `protected_paths`, `export_csv` (streams
  `search` results); summary now uses `month_bounds`.
- src/budget_app/cli.py: `import --from`, `export --out` with
  `--month` | `--from/--to`; `precheck` hook in `run` validates export
  filters before the ledger is opened.
- tests/test_interchange.py (new) and CLI round-trip/usage tests.
- docs: matrix evidence, data-formats Stage 5 notes, README status.

## Decisions

- Import is bounded (100,000 rows) and sorted in memory before one
  streaming merge; the existing ledger is never loaded.
- Blank import rows are errors (keeps "skipped=0" meaningful); a BOM is
  tolerated for spreadsheet-exported files.
- Import diagnostics use physical line numbers (header = line 1).
- Export output files are created via mkstemp, so on POSIX they start
  with mode 0600.
- Missing import file / missing export directory are exit 2 (user
  input); unreadable source is exit 1.
- No spreadsheet formula escaping on export (out of scope; values are
  written verbatim).

## Verification

- Python: 3.12.8 and 3.10.20
- Command: `python3 scripts/check.py`;
  `~/.pyenv/versions/3.10.20/bin/python scripts/check.py`
- Result: exit 0 on both; 216 tests OK. database/ only .gitkeep.
- Manual smoke (scratchpad): export, refusal cases, import into CSV
  ledger, multi-error import report.

## Remaining work / risks

- All mandatory commands implemented; M01, M02, M20, M21, M22, M23
  still need the Stage 7 acceptance review.

## Next action

Stage 6 bonuses: `backup` (staged dir then rename under
backups/<format>/), recurring rules (`recurring add/list/remove/
generate`, uuid5 occurrence IDs, day clamping, idempotent generation,
category-removal check), aligned-table evidence, atomic hardening.
