# Mission Scope

Source: B2-1, "나만의 용돈 기입장 프로그램 만들기", sections 2–8.
The requirements matrix is the detailed verification checklist. The original
course PDF is not needed at runtime.

## Mandatory

- Interactive transaction add; latest-first list with default and explicit limit.
- Search using inclusive date range, category, type, memo keyword, and tag.
- Monthly summary with income, expense, balance and category expense top N.
- Persist monthly budget; show budget usage and exceeded warning in summary.
- Category add/list/remove; block removal of a referenced category.
- Option-based update and delete by existing transaction ID.
- Import and export the specified UTF-8 CSV interchange schema.
- Persist transactions, categories, budgets as three separate files; initialize
  safely and allow choice of storage directory.
- Support --help for every command; GNU-style long options with two hyphens.
- Use dataclasses (or equivalent), at least two classes, at least three modules,
  type hints, yield-based streaming of transaction list/search, and at least
  one implemented and applied decorator for a common concern.
- Validate dates, types, category existence, positive amounts and other options.
  Report errors with reason and actionable hint, no Python traceback; return
  zero for success and nonzero for failure.

## Required project overrides

The PDF permits one storage format, and recommends ./data. This project
requires BOTH JSONL and CSV backends, selected explicitly, and uses database/
as the default base directory. A command operates on one backend at a time;
both must pass equivalent acceptance tests. CSV import/export remain mandatory
regardless of the active backend. Python 3.10+, only standard library,
PEP 8, and timestamped handoff records are mandatory.

The PDF allows either category seeding or explicit registration, and either
interactive or options-based update. This design chooses explicit category
registration (no implicit defaults) and option-based update.

## Bonuses

Target all four after the mandatory functions are working:
- Timestamped backup of the active ledger.
- Monthly recurring transaction rules and explicit generation for a month.
- Aligned console tables without external libraries.
- Atomic update/delete using a same-directory temporary file and os.replace.
  Atomic rewriting is a baseline safety decision here, tested again in bonus
  hardening.

Do not treat an example ID, message wording, or display alignment in the PDF
as a mandatory literal unless expressly stated; preserve the actual behavior.
