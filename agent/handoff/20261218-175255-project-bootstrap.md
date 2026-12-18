# Project bootstrap

- Timestamp: 2026-12-18 17:52:55 KST
- Stage / requirements: Stage 0; M01-M23 and B01-B04 mapped
- Status: COMPLETED (scaffold scope only)
- Baseline: Git repository not initialized

## Objective

Prepare the Consol-Budget repository structure and Claude Code development
harness based on B2-1, without implementing the budget features.

## Changes

- CLAUDE.md: concise entry instructions.
- agent/guides/: guide index, workflow, project structure, mission,
  CLI contract, storage, coding conventions, test and handoff policies.
- docs/: requirements traceability matrix, data formats, Python references.
- README.md: current status and planned usage; .gitignore: private data rules.
- database/.gitkeep: empty runtime data location.
- src/budget_app/: package and deliberately nonfunctional entry point.
- tests/__init__.py: test package; no artificial passing tests.
- scripts/check.py: standard-library verification gate.

## Decisions

- Support both JSONL and CSV as independent selectable ledgers; JSONL default.
- Use database/ as the repository-root default data base.
- Maintain transactions in descending (date, id) order for lazy list/search.
- Use explicit category registration, option-based update, atomic rewrites,
  positive integer KRW amounts, and all-or-nothing imports.
- Target all four bonuses after completing mandatory behavior.
- Agent guides and shared technical references are in English; README is
  primarily Korean. The original course PDF is not copied into the repository.

## Verification

- Python: 3.12.16 (runtime available during scaffold creation).
- `python3 scripts/check.py --bootstrap`: exit 0; static source checks
  passed; no functional tests run.
- `python3 scripts/check.py`: expected exit 1; no tests discovered.
- `PYTHONPATH=src python3 -m budget_app --help`: expected exit 2;
  scaffold intentionally reports that implementation has not started.
- Relative Markdown links verified.
- Python 3.10 syntax was checked, but execution on a Python 3.10 interpreter
  has not been verified.
- No mission feature is claimed verified; acceptance matrix remains PENDING.

## Remaining work / risks

- Implement every feature; initial source files are not a working CLI.
- Test the storage interface and safety behavior on both backends.
- Verify Python 3.10 runtime compatibility in the development environment.
- Single-writer design does not guarantee multi-process concurrency.

## Next action

Read the guides and this handoff, then implement Stage 1: domain models,
validation, repository abstraction, JSONL and CSV persistence, safe
initialization, sorted streaming and atomic write operations. Add tests and
run the full verification gate before declaring completion. Record a new
handoff when the work unit ends.
