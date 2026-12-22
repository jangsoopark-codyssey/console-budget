# Terminal end-to-end acceptance test

- Timestamp: 2026-12-22 17:45:35 KST
- Stage / requirements: post-Stage 7 acceptance; M01–M23, B01–B04
  re-verified (no status change)
- Status: COMPLETED
- Baseline: branch `master`, commit `36e0205` (clean before testing)

## Objective

End-to-end acceptance of all B2-1 requirements and bonuses by running
the real CLI in the terminal on both backends with isolated data, then
running the automated suite. Record the results in
docs/terminal-test-report.md. No commit or push.

## Changes

- docs/terminal-test-report.md (new): environment, method, test data,
  per-area commands / expected / observed / status, structural checks,
  suite results, observations, unverified items, harness corrections,
  requirement coverage map.
- docs/requirements-matrix.md: terminal E2E acceptance paragraph linking
  to the report (statuses unchanged).
- No application source or test changes.

## Decisions

- Drove the CLI with a Bash harness kept in the session scratchpad
  (`.../scratchpad/e2e/`: lib.sh, scenario.sh, interop.sh, bonus.sh,
  atomic.sh, align.py). It is not added to the repository; the report
  lists the commands. It can be added under scripts/ on request.
- Failure injection was done at the terminal: read-only directories,
  a corrupt trailing record, SIGINT to a job-control process at a
  prompt, and SIGKILL during a 100,000-row rewrite.

## Verification

- Python: 3.12.8 and 3.10.20
- CLI: 154 scripted assertions on 3.12.8, 0 failed; 140 assertions on
  3.10.20, 0 failed; 22/22 help routes exit 0 with no data created;
  table alignment 0 misaligned rows (negative control detected); 9
  SIGKILL runs left the ledger valid (old or new) each time.
- Commands: `python3 scripts/check.py` → exit 0, 241 tests OK;
  `~/.pyenv/versions/3.10.20/bin/python scripts/check.py` → exit 0,
  241 OK; `PYTHONPATH=src python3 -m unittest discover -s tests` →
  exit 0, 241 OK.
- database/ contains only .gitkeep; no user data was touched.

## Remaining work / risks

- No application failures were found.
- Observation: SIGKILL during a rewrite leaves a hidden `*.tmp` file
  that nothing cleans up; the ledger stays valid.
- Not verified: power loss / OS crash durability, concurrent writers,
  Windows console, emoji/ambiguous-width alignment, physical-keyboard
  Ctrl-C (simulated with SIGINT).

## Next action

Optional, on user request: commit the report, add the E2E harness to
scripts/, or add cleanup of stale `.<file>.*.tmp` files at startup.
