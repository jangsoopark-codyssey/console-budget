# Search, update and delete (Stage 3)

- Timestamp: 2026-12-18 18:26:56 KST
- Stage / requirements: Stage 3; PASS: M09, M10, M11, M12; partial:
  M02, M20
- Status: COMPLETED
- Baseline: Git repository not initialized

## Objective

Implement streamed multi-filter search, option-based update and delete
by ID on the shared service, with the existing CLI error decorator.

## Changes

- src/budget_app/models.py: `SearchCriteria` dataclass (`matches`,
  `is_past_range`).
- src/budget_app/validation.py: `parse_keyword` (casefold),
  `parse_tag`, `build_criteria` (reversed range rejected).
- src/budget_app/services.py: `search` (generator, stops once records
  are older than --from), `get_transaction`, `update_transaction`
  (None = keep, empty memo/tags clear, registered category, ID kept),
  `delete_transaction` (returns the removed record).
- src/budget_app/formatting.py: `iter_table_pages` /
  `iter_transaction_table` — aligned pages of 50 rows, header per page.
- src/budget_app/cli.py: `arg_type` adapter (domain parsers as argparse
  types: DATE, MONTH, TYPE, AMOUNT), `print_transactions` streaming
  helper, `describe`, commands `search`, `update`, `delete`; `list` now
  streams too.
- tests: CriteriaTests; service search/update/delete/atomic-failure
  contract tests; paging laziness test; CLI search/update/delete and
  new help/usage routes on both formats.
- docs/requirements-matrix.md and README.md status updated.

## Decisions

- Option values (dates, type, amount) are validated by argparse before
  storage is opened, so bad options never create or touch data.
- Search category filter validates only the name format; an
  unregistered name simply yields no results.
- Output is paged (50 rows/page, each page aligned, header repeated) to
  keep search output streamed with bounded memory.
- `update` re-reads the ledger once to load the record, then performs
  one streaming rewrite; `delete` does the same to report what it
  removed.
- No delete confirmation prompt (option-based, as specified).

## Verification

- Python: 3.12.8 and 3.10.20
- Command: `python3 scripts/check.py`;
  `~/.pyenv/versions/3.10.20/bin/python scripts/check.py`
- Result: exit 0 on both; 172 tests OK. database/ only .gitkeep.

## Remaining work / risks

- M02/M20 re-verification for budget, summary, import/export, bonus.

## Next action

Stage 4: `budget set/get --month`, `summary --month [--top N]` (streamed
totals, top-N by total desc then name asc, budget usage %, over-budget
warning only when expense > budget, explicit empty month).
