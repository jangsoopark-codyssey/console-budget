# Development Workflow

## Entry and exit

1. Read CLAUDE.md, the guide index and the latest dated handoff.
2. Inspect the current tree, git status (if initialized), existing code and tests.
3. Select the requested work unit. Map it to requirement IDs in the traceability
   matrix and state the implementation and test plan briefly.
4. Make the smallest coherent change. Preserve unrelated work.
5. Add or update tests with the feature, then run the verification gates.
6. Update affected shared docs and matrix evidence. Do not mark a requirement
   PASS unless a test or reproducible check demonstrates the stated behavior.
7. Write a new handoff for every completed or blocked work unit and summarize
   results, limitations, and the next action. Do not overwrite previous handoffs.

Do not run destructive tests against database/. Use TemporaryDirectory.
Do not initialize Git, commit, change branches, push, add external packages, or
change requirements unless requested. Do not proceed past an unresolved design
conflict or a failing gate without reporting it.

## Default implementation stages

| Stage | Scope | Exit evidence |
| --- | --- | --- |
| 0 | Audit the scaffold; confirm contract, Python version and scope | Bootstrap guard; handoff |
| 1 | Models, validation, repository interface, JSONL and CSV backends, initialization, atomic writes | Both backends pass contract/restart/error tests |
| 2 | Category management, interactive add, latest-first bounded list | Category/add/list integration tests on both formats |
| 3 | Search, option-based update, delete, shared CLI error decorator | Filter/order/atomic mutation/error tests on both formats |
| 4 | Budget set/get and monthly summary | Totals, top-N, usage, overspend, empty-month tests |
| 5 | CSV import/export | Interchange schema, range filters, count, rollback and round-trip tests |
| 6 | Bonus: backup, recurring transactions, aligned table output, atomic-write hardening | Bonus-specific tests and documentation |
| 7 | Full acceptance review, README and reproducible run instructions | Every mandatory and selected bonus row evidenced; full suite |

Stages may be split into smaller work units. Implement commands on a single
shared service layer, not separately for each backend. Establish the CLI parser
and error boundary as soon as CLI commands are implemented. Do not claim the app
is complete before the acceptance review. The default target includes all four
bonus tasks; complete mandatory requirements first.

## Verification gates

- Scaffold only: `python3 scripts/check.py --bootstrap`.
- After implementation begins: `python3 scripts/check.py`.
- Run focused tests while developing; the full gate must pass before declaring a
  completed implementation unit. The full gate intentionally fails if there
  are no tests.
- Check the matrix for behavior not covered by automation; record concrete
  command/output or inspection evidence.
- Document limitations honestly. A green syntax check is not a functional pass.

## Suggested first Claude Code prompt

```text
Read CLAUDE.md, agent/guides/README.md, the linked guides and the latest
handoff. Audit the scaffold against docs/requirements-matrix.md.
Proceed with Stage 1 only. Implement both storage backends using Python
3.10+ standard library, write tests, run the required gates, update evidence
and create a new timestamped handoff. Stop and report results before Stage 2.
```

For subsequent sessions, request the stage or requirement explicitly, or ask
to resume from the latest handoff. Do not blindly follow stale handoff paths.
