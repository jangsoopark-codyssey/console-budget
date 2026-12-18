# Categories, interactive add, list and CLI foundation (Stage 2)

- Timestamp: 2026-12-18 18:21:45 KST
- Stage / requirements: Stage 2; PASS: M03, M04, M05, M06, M07, M08,
  M15, M19; partial evidence: M02, M20, M21
- Status: COMPLETED
- Baseline: Git repository not initialized

## Objective

Implement category management, interactive transaction add and the
latest-first bounded list on a shared service layer, with the argparse
CLI, global `--data-dir`/`--format`, and the shared error decorator.

## Changes

- src/budget_app/services.py: `BudgetService` (list/add/remove category
  with in-use check by streaming transactions; `require_category`;
  `add_transaction` with uuid4 and up to 3 retries on ID collision;
  `list_transactions` = `islice(iter_all(), limit)`, default 20).
- src/budget_app/decorators.py: `cli_errors` (functools.wraps) maps
  BudgetAppError -> its exit code, KeyboardInterrupt -> 130,
  EOFError -> 2, other exceptions -> 1; message + hint on stderr, no
  traceback. `report_error` helper.
- src/budget_app/formatting.py: display-width-aware `render_table`,
  `format_amount`, `render_transactions` (pure functions).
- src/budget_app/cli.py: `BudgetArgumentParser` (usage errors add a
  hint, exit 2), parser tree (add, list --limit, category add/list/
  remove), `prompt` re-prompt helper, handlers, `run` (decorated;
  opens and initializes the ledger only after parsing), `main(argv)`.
- src/budget_app/__main__.py: thin entry point calling `cli.main`.
- tests/test_services.py, tests/test_cli.py (subprocess contract suites
  for jsonl and csv, help routes, usage errors, data-dir, in-process
  interrupt), tests/test_decorators_formatting.py.
- docs/requirements-matrix.md: evidence updated; README.md: status and
  interactive-input policy.

## Decisions

- Interactive policy: field-format errors re-prompt (error + hint on
  stderr); domain conflicts (duplicate/missing/in-use) end with exit 2;
  EOF exits 2 and Ctrl-C exits 130 without writing.
- `add` fails fast when no category is registered (avoids an endless
  re-prompt) and lists registered names in the category prompt.
- An empty date answer uses today's date (shown in the prompt).
- `list` output: aligned table with full IDs (needed for update/delete)
  and a count line; empty ledger prints "No transactions recorded."
- `render_table` materializes rows; fine for bounded `list`, but Stage 3
  search must stream output rather than buffer an unbounded result.
- The category-in-use hint already mentions `search --category`, which
  arrives in Stage 3.

## Verification

- Python: 3.12.8 and 3.10.20
- Command: `python3 scripts/check.py`;
  `~/.pyenv/versions/3.10.20/bin/python scripts/check.py`
- Result: exit 0 on both; static checks passed; 146 tests OK.
- Manual smoke run in the scratchpad (help without data creation,
  re-prompts, EOF, in-use removal, CSV/JSONL isolation) matched tests.
- database/ contains only .gitkeep after all runs.

## Remaining work / risks

- M02/M20 need re-verification as Stage 3–6 commands are added.
- Category removal must also check recurring rules when B02 lands.
- Prompts are written to stdout by `input()`; tests assert semantic
  fields, not exact decoration.

## Next action

Stage 3: `search` (from/to/category/type/q/tag, AND, inclusive, streamed
latest-first output), option-based `update --id` (at least one change,
empty memo/tags clear, registered category, reordering), `delete --id`;
reuse `cli_errors`; tests on both formats incl. lazy search and atomic
mutation failure.
