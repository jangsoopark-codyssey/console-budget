# Test and Verification Guide

Use Python 3.10+ unittest; no pytest, linters, package installation or other
third-party test tools.

```sh
python3 scripts/check.py --bootstrap  # Scaffold only (not a functional test)
python3 scripts/check.py              # Required compile/style/import checks + suite
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Run from the repository root. Use sys.executable for subprocess tests and
explicitly pass a TemporaryDirectory as --data-dir. Do not mutate database/.
Use fixtures generated at runtime, not private financial data.
A failing or zero-test suite is not a passing gate.

## Required test strategy

- Parameterize a shared contract suite over jsonl and csv (e.g. subTest).
  Confirm tests really exercise independent backend paths and restart
  persistence. No duplicate implementations of service business logic.
- Unit: dates including leap day, strict month, types, amounts, optional fields,
  category existence, empty/invalid inputs, tags, and boundaries.
- Storage: missing-file initialization, valid and invalid header/records,
  Unicode/CSV comma and quote round-trips, duplicate IDs, both formats and
  chronological order, failed write/replace preserving bytes and cleaning temp.
- Streaming: verify lazy iteration with a sentinel or counting iterator;
  list --limit reads at most N records (or one lookahead for validation);
  search can yield its first match before end-of-file and does not materialize
  the entire ledger. Add out-of-order dates and edit dates to assert order.
  Test empty and many records; avoid relying solely on timing measurements.
- Service: CRUD, combined/inclusive filters, exact tag matching, case-insensitive
  memo keyword, budget calculations/top-N/ties/empty month, category in use.
- CLI: all --help routes, interactive add and category operations with simulated
  stdin, each command's result, useful errors, stdout/stderr, exit status,
  EOF/interrupt without partial writes; exercise both formats in subprocesses.
- Interchange: import valid and malformed rows, UTF-8 headers, registered
  categories, amounts, quoted fields, all-or-nothing failure, round trip across
  formats, export ranges, zero rows, invalid/mixed/missing predicates and
  attempts to overwrite protected files.
- Bonus: backup snapshot contents and uniqueness, recurring month-end and
  idempotency, aligned output with Unicode, atomic failure injection.
- Use mocks for rare errors at the I/O boundary. Assert the old data survives.
  Check temporary file cleanup and no writes when help is requested.

## Evidence

Update docs/requirements-matrix.md with test identifiers and actual run evidence
or a reproducible manual check. Any unverified row remains PENDING or BLOCKED.
Include the date, Python version, command, result/test counts, and known
limitations in the handoff. Passing all current tests alone is insufficient
when requirements remain untested.
