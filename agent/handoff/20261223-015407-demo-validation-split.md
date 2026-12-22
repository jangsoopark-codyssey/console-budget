# Handoff: split validation and demo scripts

- Date: 2026-12-23 (Asia/Seoul)
- Branch: feature/demo-scenarios (from main a3c87d9)
- Status: complete, NOT committed (no commit/push/PR direction given).

## Change

- `scripts/demo.py` → `scripts/validation.py` (git mv). Same 231
  assertions; wording changed to "validation", temp prefix
  `consol-budget-validation-`, placeholder `$WORK`. `docs/demo.md` →
  `docs/validation.md`, updated.
- New `scripts/showcase.py`: shared presentation helpers. It runs the
  CLI with stdout+stderr merged (PYTHONUNBUFFERED), renders prompt
  transcripts (matching exact prompt text), shortens UUIDs to 8 characters
  while keeping table alignment, trims long result tables, wraps text by
  display width, and adds ANSI color (tty only; --no-color, NO_COLOR).
- New `scripts/demo.py`: 13-scene scenario for evaluators (categories →
  safe save). Narration in Korean; exit codes are checked quietly;
  surprises are reported at the end (exit 1).
- New `scripts/demo_dummy.py`: seeded dummy data (default 3 months, seed
  2026, 210 rows), import, a monthly comparison table, searches,
  export/convert, and a 100,000-row large-ledger timing scene
  (`--large 0` skips it).
- `scripts/check.py`: sibling script modules are allowed imports (for
  `showcase`).
- New `tests/test_scripts.py` (8 tests: helpers plus smoke runs of both
  demos).

## Verification

- `python3 scripts/check.py`: 286 tests OK on 3.12.8 and 3.10.20.
- `python3 scripts/validation.py`: 231 assertions, 0 unexpected, PASS.
- `scripts/demo.py` (jsonl, csv) and `scripts/demo_dummy.py`: exit 0.

## Docs

- `docs/demo.md` rewritten (Korean): usage, options, scene tables and real
  output excerpts.
- README §11 renamed to "검증과 시연" (TOC updated), with a script table.
- Also updated: the overview row, the project tree, the matrix note and
  `agent/guides/project-structure.md`.

## Next

- Commit/push/PR when the user asks. No tag.
- Timings in `docs/demo.md` are from this machine and vary by environment.
