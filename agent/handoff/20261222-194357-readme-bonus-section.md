# README bonus-feature section

- Timestamp: 2026-12-22 19:43:57 KST
- Stage / requirements: documentation requested by the user (B01–B04
  explanation). No code or requirement status changed.
- Status: COMPLETED
- Baseline: branch `release/1.0.0` at `9cdf2a7`, with the uncommitted
  README and data-formats work from 20261222-192334 and 193139.

## Objective

In README section 7, give each bonus feature (백업, 반복 거래, 정렬 표,
원자적 저장) its own heading, split into a feature description and a
code-block example of commands and results. Also explain what storage
atomicity is.

## Changes

- README.md "### 보너스 기능" now has four `####` subsections:
  - **백업**: snapshot contents and path format, the collision suffix,
    staging then rename, and restore by copying. Example: two backups and
    the backup directory listing.
  - **반복 거래**: add and generate, month-end clamping, deterministic
    uuid5 IDs (idempotent, a deleted occurrence regenerates with the same
    ID), category protection, and transactions outliving their rule.
    Example: a day-31 rule, list, generate twice and the 2027-02-28
    result, with a note on the uuid5 version digit.
  - **정렬 표**: display width with `east_asian_width`, why `ljust`
    misaligns, alignment rules and 50-row paging. Examples:
    `display_width` against `len`, a misaligned `ljust` table and the
    real aligned `list`.
  - **원자적 저장**: a definition of atomicity, the failure mode of
    `open(path, "w")`, the five steps of `atomic_write` with a code
    excerpt, where it applies and its limits (no locking, stale `.tmp`
    after SIGKILL, no directory fsync). Examples: a read-only directory
    rejecting `add` while the data and directory stay unchanged with no
    temp file, and the unit tests for a mid-write `os.replace` failure.

## Verification

- Every output came from a real run in a scratchpad data directory.
  Paths are shortened to `/…/` and `database/`.
- Checked against the code:
  - The backup suffix `-N` and the staging rename (backup.py).
  - Clamping: `occurrence_date('2027-04', 31)` gives 2027-04-30 and
    `('2028-02', 31)` gives 2028-02-29.
  - `atomic_write` has no directory fsync.
- `test_failed_replace_preserves_original_and_cleans_temp` passes for
  the Jsonl and Csv storage test classes (2 OK).
- README: 0 polite endings, all anchors resolve, code fences balanced.
- database/ is untouched. Not committed or pushed.

## Next action

The user reviews. On request: commit, push, and tag v1.0.0.
