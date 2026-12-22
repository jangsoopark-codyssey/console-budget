# CLI Contract

All examples assume the source checkout is on PYTHONPATH. Use argparse;
global options precede command names. Every command and nested subcommand must
support --help and return 0 without touching storage.

```sh
PYTHONPATH=src python3 -m budget_app [--data-dir PATH] [--format jsonl|csv] COMMAND
```

Default backend: jsonl. Default data base: repository-root/database, independent
of current working directory. Explicit relative paths are relative to the
invocation working directory. Always document that each format is an
independent ledger. Do not silently read the other ledger.

## Commands

| Command | Interface and result |
| --- | --- |
| `add` | Prompt for date, type, registered category, amount, optional memo, optional comma-separated tags; print generated ID |
| `list [--limit N]` | Latest-first transactions, default 20; positive integer limit; stop reading when enough rows are emitted |
| `search [--from DATE] [--to DATE] [--category NAME] [--type income\|expense] [--q TEXT] [--tag TAG]` | Combine filters with AND; independently optional bounds; print latest-first matches |
| `summary --month YYYY-MM [--top N]` | Income, expense, balance, top-N expense categories (default 5); budget details if set; explicitly indicate no data |
| `budget set --month YYYY-MM --amount INT` | Create/replace monthly budget; positive integer |
| `budget get --month YYYY-MM` | Show stored budget or clear no-budget message |
| `category add` | Interactive name; reject empty or duplicate names |
| `category list` | List registered categories; explicit empty message |
| `category remove` | Interactive name; block missing or referenced names |
| `update --id ID [--date DATE] [--type TYPE] [--category NAME] [--amount INT] [--memo TEXT] [--tags CSV]` | Require at least one change. Preserve unspecified fields; empty memo/tags clear them. Preserve ID |
| `delete --id ID` | Delete one existing transaction; report missing ID as error |
| `import --from PATH` | Validate CSV and atomically register rows with fresh IDs; print imported/skipped counts |
| `export --out PATH --month YYYY-MM` | Export one month as interchange CSV; print count |
| `export --out PATH --from DATE --to DATE` | Alternative: require both inclusive bounds. Reject mixing month and range |
| `convert --to jsonl\|csv [--overwrite]` | Extension: copy every record of the `--format` ledger into the other format in the same data dir, preserving IDs; refuse a non-empty target unless `--overwrite` (backs it up first); print counts |
| `backup` | Bonus: timestamped snapshot of active backend; print path |
| `recurring add` | Bonus: interactive rule (type, category, amount, day 1–31, memo, tags); print rule ID |
| `recurring list` | Bonus: list registered rules |
| `recurring remove --id ID` | Bonus: remove existing rule, not historical transactions |
| `recurring generate --month YYYY-MM` | Bonus: generate monthly occurrences, report created/already-existing counts |

## Validation and output

- Strict calendar date YYYY-MM-DD and month YYYY-MM (canonical string round
  trip, not loose parsing); reject invalid dates and reversed ranges.
- Only income/expense; amount and budget are positive integers in KRW, no float.
- Trim category names; use exact case-sensitive identity, no empty or duplicate
  name. Category removal is blocked if transactions or recurring rules refer
  to it. The initial empty registry requires category add before add.
- Trim and omit empty tag items, preserve order, remove duplicates. Tags cannot
  contain commas individually. Search tag exact-match; memo substring search
  case-insensitive using casefold(). Category/type equality is exact.
- Missing or nonexistent data for mutation is an error. Empty list/search,
  unset budget get and empty monthly summary are valid results (exit 0).
- If a budget exists for an empty month, still report zero utilization.
- Sort top expenses by descending total, then ascending category name. Warn
  only when expenses exceed budget; at equality show 100% without exceeded warning.
- Success messages and tables go to stdout; errors go to stderr with a reason
  and remedy; no raw traceback. Exit 0 success/help, 2 validation/usage error,
  1 storage/unexpected operational failure, 130 user interrupt.
- Invalid interactive input may fail with a clear hint or re-prompt; use a
  consistent policy. Cancellation and EOF must not commit partial records.
- Plain console output; no network, GUI or interactive main-menu requirement.
- Keep output testable: assert semantic fields, counts, IDs, warnings and
  ordering rather than exact decoration.
