# Handoff: read-only write guard

- Date: 2026-12-23 (Asia/Seoul)
- Branch: feature/readonly-guard (from main 243a509)
- Status: complete; committed, pushed, PR opened and merged on user direction. No tag.

## Change

- `storage/atomic.py`: new `check_writable(path)`; `atomic_write` calls it
  first. An existing file without W_OK (chmod 444, chflags uchg / chattr +i)
  or an existing directory without W_OK|X_OK raises StorageError
  ("write permission is denied for the file (read-only or locked)" /
  "... for the directory") before any temp file. Missing paths are not
  checked (first save still works; missing directory reported by the write).
- `storage/convert.py`: checks all 4 target paths before staging or backup.
- Reads (list/search/summary) are unaffected.

## Semantics / limits (documented in README)

- Per-file: a read-only transactions file does not block `budget set`.
- root bypasses mode bits (os.access real uid); TOCTOU between check and
  replace remains, still cleaned up by the atomic path.
- Windows: only the read-only attribute; not verified.

## Tests

- New: test_atomic (file 444, dir 555, writer not called), StorageContract
  (read-only files refuse writes but allow reads; read-only directory),
  ConvertContract (read-only target refused before backup/staging),
  test_cli.ReadOnlyLedgerCliTests. Skipped on Windows or as root.
- `python3 scripts/check.py`: 278 tests OK on 3.12.8 and 3.10.20;
  `scripts/demo.py`: 231 assertions, 0 unexpected, PASS.
- README atomic test procedures 1–4 re-run in a scratch data dir; outputs
  updated (tests 1–3 now exit 1 with original hash; test 4 base = prep).

## Docs

- README: step 0, "왜 사전 검사가 필요한가", 한계 rewritten, tests 1–5,
  error table, counts 268 → 278. data-formats 쓰기 row; matrix B04 note.

## Next

- Optional: v1.0.0 tag only when the user asks.
