# Handoff Policy

Create one NEW file after each completed or blocked work unit (even when
continuing in the same session). Do not wait for the entire stage or project.

Filename: `YYYYMMDD-HHMMSS-<short-task-title>.md`

Use local time, Asia/Seoul, and a lowercase hyphenated ASCII task slug.
If a filename already exists, use a unique timestamp; never overwrite history.

Example: `20261218-173000-transaction-storage.md`.

At session start, inspect the newest handoff by filename and relevant older
records, then confirm code and Git status; records may be stale.

## Required record

```markdown
# <Work title>

- Timestamp: YYYY-MM-DD HH:MM:SS KST
- Stage / requirements: <IDs>
- Status: COMPLETED | BLOCKED | PARTIAL
- Baseline: <branch/commit if available; otherwise uninitialized>

## Objective
<Requested scope>

## Changes
- <Exact paths and what changed>

## Decisions
- <Rationale and trade-offs; approved scope changes>

## Verification
- Python: <version>
- Command: <exact command>
- Result: <exit code, tests executed/passed, evidence; not run with reason>

## Remaining work / risks
- <Unverified or blocked requirements; no invented success>

## Next action
<Specific next work unit and prerequisites>
```

Do not include secrets, personal data or huge command logs. Summarize evidence
and reference reproducible tests or relevant files. Use a fresh handoff when
correcting earlier decisions.
