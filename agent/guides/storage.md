# Storage and Data Integrity

Read [data-formats.md](../../docs/data-formats.md) for exact record formats.
The service layer must not depend on a serializer.

## Repository and initialization

- Default `database/` contains isolated `jsonl/` and `csv/` ledgers.
  `--data-dir PATH` replaces the base directory, not the backend subdirectory.
- Initialize missing files without truncating existing files. JSONL files start
  empty; CSV files have exact headers. Report invalid headers, malformed rows,
  unreadable files and invalid stored records; never treat corruption as empty.
- Use UTF-8; open CSV files with newline=""; use csv.DictReader/DictWriter.
  JSONL has one JSON object per line with a final newline; use json, not eval.
- Generate opaque transaction IDs using uuid4. Prevent duplicates in a ledger;
  keep an ID unchanged on update. UUID collisions must fail/retry rather than
  overwrite. Do not derive IDs from row count. Reject duplicate IDs in import
  staging and any rewrite that encounters them.
- Each backend exposes typed repository operations for streaming iteration,
  create, replace, delete and lookup. Shared services enforce cross-record
  invariants (category references, month uniqueness, etc.).

## Latest-first streaming invariant

Maintain transactions on disk in descending (date, id) order. Canonical ISO
dates are lexically orderable. The ID tie-break is deterministic, not a claim
about time of insertion on the same date.

- Transaction iteration must yield records lazily from the file.
- List takes the first N matching records with itertools.islice or equivalent;
  search filters a generator and yields in existing order. Do not use
  read(), readlines(), list(iterator), or sorted(iterator) on the full
  transaction ledger to implement list/search/summary.
- Summary streams and accumulates totals plus a category-to-total mapping;
  do not retain all transactions.
- Add inserts one record in order during a streaming rewrite. Update may move
  the record: obtain and validate the old record, then filter old ID and insert
  the updated record in order. Delete streams all remaining rows in order.
- For imports, validate and stage incoming rows before merging into the
  existing sorted stream. Sort bounded-size chunks and merge with heapq.merge
  (use bounded fan-in for many chunks); never require loading the existing
  ledger. An implementation may start with a documented bounded import file
  size and in-memory sorting of that bounded incoming batch; it must not
  silently read an unbounded transaction ledger. Do not lose invalid-row
  diagnostics: include input row number. A valid import is all-or-nothing.
- Treat unsorted/corrupt encountered data as an error with a repair hint, not
  as an empty/sorted ledger. An early limited list need not detect corruption
  beyond the consumed prefix. Tests must verify actual lazy reads, not only
  output order.

## Atomic writes

Use tempfile.NamedTemporaryFile or mkstemp in the destination's directory.
Write and validate complete replacement, flush, fsync the temporary file,
close handles, then os.replace(temp, target). Clean temporary files in finally.
If validation, serialization or replacement fails before commit, leave
original bytes unchanged. Handle missing paths and permission failures
without a traceback. Use a same-directory temp so replace stays on the
same filesystem; do not remove the original first.

Treat the application as single-process/single-writer. Atomic replacement
protects a file against partial writes but is not a concurrency lock, a
multi-file transaction or a full power-loss durability guarantee. Do not
claim concurrent-writer or crash-transaction support.

## Interchange

CSV import/export are backend-neutral. Validate header, date, type, amount,
category and tags using the same domain policy as add. Import assigns fresh
IDs, never uses any untrusted incoming ID, and does not silently deduplicate
matching transaction content. Re-importing the same CSV intentionally creates
new transactions. Invalid import: no mutations, nonzero exit, diagnostic with
row number. Successful import reports imported=N and skipped=0. Export writes
UTF-8 with a header even for zero matching records; use a safe staged write.
Reject export targets that resolve to active ledger files or their aliases
and refuse overwrite of an existing output unless an explicit documented
overwrite feature is later approved. Do not allow import/export to damage
live storage. Read source CSV completely and close it before commit.

## Bonus behavior

Backup the active format's transactions, categories, budgets, and recurring
rules (if present) to a uniquely timestamped snapshot under the data base's
backups/<format>/ directory. Publish only a complete snapshot; use staging
directory then rename. Single-writer assumption applies. Backup is not a
restore command.

Recurring rules are stored separately as recurring.<format>. Use a stable
rule UUID; generate monthly transaction IDs deterministically from rule ID
and YYYY-MM (uuid5 or equivalent). Clamp a configured day to the month's
last day. Re-running generation skips existing occurrence IDs; a manually
deleted generated transaction can be regenerated. Removal of a rule does not
delete its existing transactions. Validate all occurrences, then commit one
transaction-file rewrite.
