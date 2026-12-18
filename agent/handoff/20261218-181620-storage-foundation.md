# Storage foundation (Stage 1)

- Timestamp: 2026-12-18 18:16:20 KST
- Stage / requirements: Stage 1; M03 (PASS); partial evidence for M01,
  M04, M05, M06, M08, M12, B04
- Status: COMPLETED
- Baseline: Git repository not initialized

## Objective

Implement domain models, validation, the repository interface, JSONL and
CSV backends, safe initialization, latest-first streaming and atomic
writes, with tests on both backends. No CLI commands (Stage 2+).

## Changes

- src/budget_app/errors.py: `BudgetAppError` (message, hint, exit_code)
  and subclasses ValidationError/NotFoundError/ConflictError (exit 2),
  StorageError/IdCollisionError (exit 1); exit-code constants incl. 130.
- src/budget_app/models.py: frozen dataclasses `Transaction`
  (`sort_key` = (date ISO, id)), `Category`, `Budget`; `TransactionType`.
- src/budget_app/validation.py: strict parsers (date, month, type,
  amount, category name, memo, tags, ID), uuid4 IDs, `build_*` factories.
- src/budget_app/storage/base.py: `RecordSchema`, `RecordFormat` ABC and
  repository ABCs (Transaction/Category/Budget).
- src/budget_app/storage/jsonl_format.py, csv_format.py: serializers
  only (lazy line/row reading, header and JSON type checks, line numbers).
- src/budget_app/storage/schema.py: file schemas; encode/decode through
  domain validators.
- src/budget_app/storage/repository.py: generic `RecordFile` plus file
  repositories shared by both formats. Transactions: order-checked lazy
  `iter_all`; add/add_many/replace/delete via one streaming
  `heapq.merge` rewrite that detects duplicate IDs, ID collisions and
  missing removals before commit.
- src/budget_app/storage/atomic.py: mkstemp in target dir, fsync,
  chmod to original mode, `os.replace`, temp cleanup, OSError ->
  StorageError.
- src/budget_app/storage/__init__.py: `StorageFormat`, `Ledger`
  (`initialize`, `paths`), `open_ledger`, `default_data_dir`.
- tests/test_validation.py, tests/test_atomic.py, tests/test_storage.py
  (shared `StorageContract` mixin run by `JsonlStorageTests` and
  `CsvStorageTests`, plus format-specific corruption tests).
- docs/requirements-matrix.md: Stage 1 evidence; docs/data-formats.md:
  implementation notes; README.md: status line.

## Decisions

- Business rules live once in repository.py; formats only (de)serialize,
  so both backends exercise the same logic but independent file paths.
- Module names `jsonl_format.py` / `csv_format.py` (not `csv.py`) to
  avoid confusion with the stdlib module.
- Missing ID / duplicate category are exit 2 (user-correctable); storage
  corruption and I/O are exit 1.
- Rewrites keep a set of IDs (not records) to detect non-adjacent
  duplicate IDs; the ledger itself is streamed.
- A zero-byte existing CSV file is reported as an invalid header, not
  re-initialized (never overwrite existing files).
- Stored text is trimmed by validators on read (tolerant read, canonical
  write); stored integers must be canonical.
- New files start with mode 0600 (mkstemp); existing modes are kept.
- `__main__.py` left as the scaffold (CLI is Stage 2).

## Verification

- Python: 3.12.8 and 3.10.20 (pyenv, `~/.pyenv/versions/3.10.20`)
- Command: `python3 scripts/check.py` and
  `~/.pyenv/versions/3.10.20/bin/python scripts/check.py`
- Result: exit 0 on both; static checks passed; 87 tests run, all OK.
- Laziness verified behaviorally: the first N records are yielded before
  a corrupt sentinel line is read (`test_iteration_is_lazy`,
  `test_get_stops_at_match`).
- database/ inspected before/after: only .gitkeep (tests use
  TemporaryDirectory).

## Remaining work / risks

- Registered-category validation for transactions, category-in-use
  checks and budget/category CLI are service/CLI concerns (Stage 2+).
- `--data-dir` / `--format` CLI options, the error decorator and help
  routes not implemented; M02, M05, M06 not yet PASS.
- `add_many` sorts its batch in memory; import must enforce a documented
  bounded batch size (Stage 5).
- Single-writer assumption; no locking.

## Next action

Stage 2: services layer (category add/list/remove with in-use check,
transaction add with registered-category validation, latest-first
bounded list via islice), argparse CLI with global `--data-dir` and
`--format`, shared error decorator, interactive prompts (EOF/interrupt
without partial writes), and subprocess tests on both formats.
