# README: atomic-storage test procedures and read-only limitation

- Timestamp: 2026-12-23 01:27:28 KST
- Stage / requirements: documentation (B04) requested by the user. No
  code change.
- Status: COMPLETED
- Baseline: working tree on `feature/ledger-convert` at `b585553`,
  whose content equals `main` (`243a509`, merged PR #3).

## Objective

Give concrete, reproducible test examples for atomic storage in the
README, and add the read-only-file behavior to the limitations.

## Findings (reproduced before writing)

| Case | Result |
| --- | --- |
| Data directory 555 | `Cannot write …: Permission denied`, exit 1, original hash unchanged, no temp file |
| `chflags uchg` on the file | `Operation not permitted` at `os.replace`, exit 1, unchanged, temp cleaned |
| File 000 | `Cannot read …`, exit 1 (fails on the read before any write) |
| File 444, directory writable | **Save succeeds**, exit 0, the content is replaced and mode 444 is kept |
| SIGKILL during a 100k-row import | Original hash unchanged after the process is confirmed dead; a partial `.transactions.jsonl.*.tmp` is left (29k–49k lines); re-import completes |

Why 444 does not protect the file: on POSIX, rename/replace needs write
permission on the directory, not the file. atomic_write never opens
the target for writing, and it copies the old mode onto the new file.

A harness mistake was caught and corrected: `kill -9 $!` on a
backgrounded shell *function* killed the subshell, the python process
kept running and finished the import (200,001 lines). Valid runs start
python directly and check `kill -0` after the kill. The README warns
about this.

## Changes

- README.md, 원자적 저장 section:
  - The application scope now includes convert.
  - "한계" is now a list (concurrency, forced termination with a stale
    `.tmp`, no directory fsync, and the new **read-only file** item
    with the reason and alternatives: directory 555, `chflags uchg` or
    `chattr +i`; Windows unverified).
  - The single example was replaced by "원자적 저장 테스트 방법":
    - Preparation: `mktemp -d`, a `budget()` helper, a seed record and
      a base hash.
    - Tests 1–4: directory 555, lock flag, read-only file, SIGKILL during
      import. Each has commands, real output and hash comparisons.
    - Test 5: the unit tests (10), with a table of what they check.
    - Cleanup.

## Verification

- The README procedure was executed literally in sequence (bash,
  macOS). T1 and T2 exit 1 with the same hash and no temp file. T3
  exits 0 with 2 transactions and mode -r--r--r--. In T4 the python
  process is dead, the hash is the same, a temp file of 29,567 lines is
  left, list shows 2, and re-import gives 100,002 lines. Cleanup works.
- README outputs were adjusted to that sequential flow (2 transactions,
  100,002).
- The 10 unit tests cited pass. README has 0 polite endings, all
  anchors resolve and fences are balanced.
- database/ is untouched. Not committed or pushed (not requested).

## Next action

On request: commit, push, PR and merge. Optionally add a pre-write
`os.access(path, W_OK)` check if read-only files should be refused.
