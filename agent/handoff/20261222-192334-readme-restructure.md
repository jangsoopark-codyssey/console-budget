# README restructure and data-format reference

- Timestamp: 2026-12-22 19:23:34 KST
- Stage / requirements: documentation before the v1.0.0 tag, requested
  by the user. No requirement status changed and no code changed.
- Status: COMPLETED
- Baseline: branch `release/1.0.0` at `9cdf2a7`. Its content is
  identical to `origin/main` after the user's merge (`b2ad464`).
  The branch was not switched.

## Objective

Restructure README.md to the user's outline so they can present the
project:
- Title, mission overview and table of contents.
- Environment, install and run, quick start, and the command list
  (noting `python -m budget_app --help`).
- Project structure: classes, modules, and the responsibilities of the
  model, storage, service and CLI layers.
- Persistence: what JSONL is and how it differs from JSON, what CSV is,
  and when to pick each.
- Features (CRUD, search, summary, import/export) with command and
  output blocks.
- Error handling: the possible errors and the decorator.
- Type hints as I/O contracts.
- Generator streaming and its trade-offs.
Then rewrite docs/data-formats.md with per-field descriptions and
examples for JSONL and CSV, linked from README.

## Changes

- README.md (rewritten, Korean), sections 1–11:
  - Two mermaid diagrams (layers; the storage strategy classes) and a
    module tree tagged by layer.
  - One class table per layer, and the `add` request flow.
  - JSON vs JSONL, CSV, and JSONL vs CSV comparison tables with
    selection guidance.
  - Real command outputs for categories, CRUD, search, budget and
    summary (warning and normal), export and import (accepted and
    rejected), and the bonus features.
  - The exception hierarchy, a situation-to-exit-code table, a
    `cli_errors` excerpt and the reasons for using it.
  - Type-hint contract examples and six benefits, with a note that no
    static checker runs (stdlib-only).
  - The generator pipeline, early-stop cases, and a trade-off table:
    O(n) scans for old ranges and filters without dates, O(n) rewrites,
    an ID set during writes, single-use iterators, partial output
    before a mid-stream error, the in-memory import cap, and the
    dependence on file order.
- docs/data-formats.md (rewritten, Korean):
  - Layout, common rules, and field tables (type, required, rule,
    example) for all four records.
  - JSONL and CSV rules and examples for each file.
  - The same transaction in both formats.
  - Interchange CSV rules and examples.
  - A corruption-error table.
  - All implementation notes from the old English version are kept.

## Verification

- Outputs in README came from real CLI runs in a scratchpad data
  directory. IDs are from those runs; absolute paths are shortened to
  `/…/`.
- The example files in data-formats.md, loaded into JSONL and CSV
  ledgers, pass `list`, `category list`, `budget get`,
  `recurring list` and `summary` (exit 0 on both).
- Each corruption message in data-formats.md was reproduced against a
  broken copy (7 cases, all exit 1).
- README claims checked against the code: `print`/`sys.exit` appear
  only in cli.py and decorators.py; storage decoding uses validation;
  an AST scan found no unannotated function in src/.
- All in-page anchors and relative links in both files resolve (GitHub
  slug rules).
- `python3 scripts/check.py --bootstrap` passed. No source changed;
  the full suite was 245 OK at 9cdf2a7.
- database/ contains only .gitkeep.

## Remaining work / risks

- The mermaid diagrams render on GitHub; other viewers show the source.
- Example IDs and timestamps are from one run and differ on every run.
- Not committed or pushed (no instruction this time).

## Next action

The user reviews the README. On request: commit, push, and tag v1.0.0.
