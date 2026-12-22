# Documentation writing style: 한다체 / 개조식

- Timestamp: 2026-12-22 19:31:39 KST
- Stage / requirements: documentation style change requested by the
  user before the v1.0.0 tag. No requirement or code change.
- Status: COMPLETED
- Baseline: branch `release/1.0.0` at `9cdf2a7`, with the uncommitted
  README and data-formats rewrite from 20261222-192334.

## Objective

Change the Korean documents from the polite spoken style (합니다체) to
the plain written style (한다체) and bullet style (개조식, noun or
stem endings), as in a paper.

## Changes

- README.md and docs/data-formats.md:
  - Prose sentences now end in 한다체 (`-이다`, `-한다`, `-않는다`).
  - Bullet items and table cells use 개조식 endings (`… 유지`,
    `… 거부`, `… 가능`).
  - Section 7's search notes became a bullet list.
  - Two headings were reworded: "JSONL vs CSV — 선택 기준" and
    "CLI — 사용자와 어떻게 상호작용하는가". No link pointed to either.
- Code blocks, command outputs, tables, structure and facts are
  unchanged.
- The other docs are English and were not touched.

## Verification

- `grep -cE "니다|세요|습니까|해요"` returns 0 for both files.
- The data-formats.md example files, loaded into JSONL and CSV ledgers,
  pass `list`, `category list`, `budget get`, `recurring list` and
  `summary` with exit 0.
- All anchors and relative links in both files resolve (0 problems).
- database/ is untouched. Not committed or pushed.

## Next action

The user reviews the wording. On request: commit, push, and tag v1.0.0.
