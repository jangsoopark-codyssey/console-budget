# Ledger format conversion (JSONL <-> CSV)

- Timestamp: 2026-12-22 20:00:41 KST
- Stage / requirements: user-requested extension beyond the mission
  (new `convert` command). Existing M/B statuses unchanged.
- Status: COMPLETED
- Baseline: branch `feature/ledger-convert` created from `main` at
  `887a7ac`.

## Objective

Add a conversion between the JSONL and CSV storage formats, usable
through a budget_app CLI argument. Document it in the README features
and commit, push, open a PR and merge it.

## Design

- CLI: `budget_app [--format SOURCE] convert --to {jsonl,csv}
  [--overwrite]`. The source is the global `--format`; the target is
  the other format in the same `--data-dir`.
- Scope: all four files (transactions, categories, budgets, recurring
  rules) with **IDs preserved**. That differs from import, which
  assigns new IDs and moves transactions only. Recurring uuid5
  idempotency therefore survives conversion.
- Safety:
  1. A non-empty target is refused (ConflictError, exit 2) unless
     `--overwrite` is given. In that case the target is backed up
     with `create_backup` first.
  2. Converting to the same format is refused (ValidationError, exit 2).
  3. The source is streamed into `<data-dir>/.convert-*/` through
     `RecordFile.rewrite` (atomic per file), with a duplicate-ID guard.
  4. The staged ledger is read back through the validating repositories
     and the counts are compared.
  5. The four files are moved into place with `os.replace`, keeping the
     existing file modes.
  6. The staging directory is always removed.
  - Any failure before step 5 leaves the target untouched. A failure
    in step 5 after some replacements reports "after replacing N of 4"
    and how to recover (the backup path, or remove the files and rerun).
- Memory: transactions are streamed. Categories, budgets and rules use
  `list_all()`; they are small and were already loaded this way.

## Changes

- src/budget_app/storage/convert.py (new): `ConversionResult`,
  `ledger_has_data`, `convert_ledger`, plus `_stage`, `_verify` and
  `_publish`.
- src/budget_app/services.py: `BudgetService.convert(target_format, *,
  overwrite=False, now=None)`.
- src/budget_app/cli.py: `convert` subparser (`--to` required with
  choices, `--overwrite`) and `handle_convert`, which prints the counts,
  the target directory and the backup path when one was made.
- tests/test_convert.py (new, 23 tests):
  - A contract run in both directions covering:
    - Every record copied with its ID.
    - The source left unmodified.
    - A byte-identical round trip, with the backup equal to the
      original.
    - Recurring idempotency.
    - An empty source with an empty target.
    - Refusing a non-empty target.
    - Overwrite making a backup first.
    - Same-format and unknown-format rejection.
    - A corrupt source leaving the target untouched.
    - A failure on the first publish move changing nothing.
    - A failure on the second move pointing to the backup.
  - A CLI flow test (success output, exit 2 cases, a missing `--to`,
    and overwrite).
  - The publish-failure tests patch `os.replace` only for moves into
    the target directory, so the staging writes stay real.
- tests/test_cli.py: `convert` added to HELP_ROUTES.
- README.md:
  - The overview row and test counts (268).
  - The help output, re-captured.
  - The command table, module tree, storage and service tables, and the
    6장 note.
  - A new 7장 section "저장 형식 변환 (JSONL ↔ CSV)" with the
    description, a convert vs export/import table and real examples.
  - The conflict row in 8장.
- docs/data-formats.md: the layout note and a new "저장 형식 변환
  (convert)" section (rules table and procedure).
- agent/guides/cli-contract.md (command row),
  agent/guides/project-structure.md (convert.py),
  docs/requirements-matrix.md (extension paragraph).

## Verification

- `python3 scripts/check.py` → static checks passed, 268 OK. The
  3.10.20 run → 268 OK.
- `python3 scripts/demo.py` → exit 0 (231 assertions, 0 unexpected).
- A manual CLI session in a scratchpad (outputs used in README):
  - JSONL → CSV keeps the IDs, and memos with commas and quotes, empty
    memo/tags and tags arrays survive.
  - CSV `recurring generate` after conversion gives created=0.
  - A non-empty target and the same format exit 2; `--overwrite` prints
    the backup path.
- README and data-formats: all anchors resolve, 0 polite endings,
  code fences balanced.
- database/ contains only .gitkeep.

## Remaining work / risks

- The replace step is not atomic across the four files (documented).
- No file locking: running convert while another process writes either
  ledger is unsupported, as for every command.
- scripts/demo.py does not yet show `convert`. Add it on request.

## Next action

Commit, push, PR and merge (requested). No tag.
