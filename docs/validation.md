# End-to-end validation

`scripts/validation.py` checks every mandatory and bonus feature of the
B2-1 mission in one scripted run and asserts each result. It was called
`scripts/demo.py` until 2026-12-23. That name now belongs to the readable
presentation for evaluators ([demo.md](demo.md)); this script is the
verification tool.

It walks through the features in one scenario. It runs the real `budget_app` CLI as a
subprocess (`python -m budget_app --data-dir … --format …`) and never calls
the service layer directly. Each output line comes from a real CLI run.

Requirements: Python 3.10+ and the standard library only. Nothing has to
be installed. The script sets `PYTHONPATH=src` for its child processes.

## Running it

```bash
python3 scripts/validation.py            # both backends + interoperability
python3 scripts/validation.py --format jsonl  # JSONL only (steps 20-21 skipped)
python3 scripts/validation.py --format csv    # CSV only (steps 20-21 skipped)
python3 scripts/validation.py --pause    # wait for Enter before each step
python3 scripts/validation.py --keep-data  # keep the data and print its path
python3 scripts/validation.py --help
```

| Option | Default | Effect |
| --- | --- | --- |
| `--format {jsonl,csv,all}` | `all` | The backend(s) to validate. `all` runs the scenario on JSONL, repeats it on CSV (step 20), then cross-imports (step 21). |
| `--pause` | off | Waits for Enter before each step. Without it, the run needs no interaction. If stdin closes, it stops pausing and carries on. |
| `--keep-data` | off | Keeps the temporary directory and prints `Validation data kept at: <path>`. Without it, the directory is deleted at exit. |

Exit codes: `0` means every assertion passed. `1` means at least one
assertion failed unexpectedly. `130` means the run was interrupted
(Ctrl-C). The temporary data is deleted in every case unless you pass
`--keep-data`.

## Data isolation and reproducibility

- All data lives in a new `tempfile.mkdtemp(prefix="consol-budget-validation-")`
  directory. The script always passes `--data-dir`, so it never touches
  the default `database/` directory.
- Under that directory, each backend gets a `data` ledger, a `files` folder
  for CSV exports and imports, and a `broken-<fmt>` ledger that is
  corrupted on purpose. The interoperability step uses a separate
  `interop` directory, which holds one fresh ledger per format.
- All transactions, categories, CSV files and interactive answers are
  hard-coded in the script. Every date is explicit, so the result does not
  depend on today's date.
- Transaction and recurring-rule IDs are random UUIDs. The script reads them
  from the CLI output (`Added transaction <id>`, `Added recurring rule
  <id>`) and passes them to later `update`, `delete` and `recurring remove`
  calls. Two runs give the same output except for those IDs and the
  backup timestamps.
- A check does not depend on the order of two rows that share a date. The
  app sorts those by ID, so the script compares their IDs instead.

## What each step shows

Each action prints the following:

- The step number and feature.
- The purpose.
- The exact CLI command, with the temporary path shown as `$WORK`.
- Any interactive input, as a prompt → answer transcript.
- The real stdout and stderr.
- The expected result.
- The observed exit code.
- A verdict: `PASS`, `PASS (expected failure, exit N)` or
  `FAIL (unexpected)`.

Each check covers the following:

- The exit code.
- Strings that must or must not appear in stdout and stderr.
- That no `Traceback` appears.
- That every nonzero exit prints an `error:` line and a `hint:` line.
- Any step-specific check, such as ordering, IDs or comparing bytes.

An **expected failure** is an action designed to be rejected. It passes
only when the CLI rejects it with the exit code and message given. An
**unexpected failure** is any check that does not hold. Every unexpected
failure is listed again at the end, marked `!!`.

| Step | Feature | Highlights | Matrix |
| --- | --- | --- | --- |
| 1 | Help | Root help and four subcommand helps. Help never creates the data directory. | M02 |
| 2 | Empty ledger | An empty list, and the "no categories" guidance. | M05 M06 |
| 3 | Categories | Add six categories, reject a duplicate, list them. | M15 |
| 4 | Add transactions | Eight fixed transactions, each typed into the interactive `add` prompts. Covers commas and quotes in memos, Korean text, tags, and dates across Nov/Dec/Jan. | M03 M04 M07 |
| 5 | Listing | Shows the latest first, and that `--limit` cuts the list. | M08 B03 |
| 6 | Search | Month, date range, type, category, memo keyword (case-insensitive), tag, combined filters, and a search with no match. | M09 |
| 7 | Summary | December income, expense and balance. A ranking with a tie. An empty month, and a month with no expenses. | M13 |
| 8 | Budgets | Set a budget, replace it, read it back. A month with no budget. | M14 |
| 9 | Budget usage | 86.6% with no warning. Exactly 100.0% with no warning. 103.9% with the overspending warning. | M14 |
| 10 | Update | Amount, memo, date and clearing tags. The list order follows the new date. | M10 M12 |
| 11 | Delete | Delete by the captured ID. Deleting it a second time is rejected. | M11 M12 |
| 12 | Category removal | An unused category is removed. A category in use is protected. | M15 |
| 13 | Export CSV | Month and date-range exports. An empty month gives a header-only file. Refuses to overwrite a file or combine incompatible options. | M17 M18 |
| 14 | Import CSV | Imports a file with reordered columns. A file with bad rows is rejected whole, with line numbers. | M16 M18 |
| 15 | Invalid input | 10 bad commands, a bad `--format` and an interactive session that re-prompts and then hits EOF. A corrupted ledger fails with exit 1 and no traceback. | M04 M20 |
| 16 | Recurring | A rule for day 31, clamped to Feb 28, and a second rule for day 15. Generates one month. | B02 |
| 17 | No duplicates | A second generation creates nothing. A deleted occurrence comes back with the same ID. Rules protect their category, and a rule's transactions outlive it. | B02 |
| 18 | Backups | Two timestamped backups whose bytes match the live files. The first snapshot does not change. | B01 |
| 19 | Persistence | New processes see the same 11 transactions, 5 categories, budget and rule. | M05 M06 |
| 20 | Other backend | Steps 2-19 again on CSV (numbered 20.2-20.19). | M06 |
| 21 | Interoperability | Export each whole ledger and import it into a fresh ledger of the other format. The rows match and every ID is new. | M18 |
| 22 | Internal checks + summary | Runs the unit tests named below, then prints the summary table. | M08 M09 M12 M19 B04 |

## Requirements checked by automated tests

CLI output alone cannot prove some properties. Step 22 runs the matching
tests from the suite with `python -m unittest -v` and shows their output:

- **Lazy evaluation (generators).** Covers storage iteration, `list`
  reading at most `--limit` records, `search` yielding before the end of
  the file and stopping after `--from`, `summary` stopping before older
  months, and table paging.
- **Atomic writes and failure recovery.** Covers `tests.test_atomic`,
  hardened temp-file handling, a failed `os.replace` keeping the original,
  failed commits and imports keeping the ledger, and a failed backup
  publishing nothing.
- **The error-mapping decorator.** Covers `CliErrorsDecoratorTests`.

For a single-backend run, only that backend's tests run. Run
`python3 scripts/check.py` for the full suite (286 tests).

## Example (abridged)

```text
STEP 9: Budget usage and overspending warning
Purpose: Summary shows usage; a warning appears only when expense exceeds the budget.
Requirements: M14
- Overspending
  Command: budget --data-dir $WORK/data --format jsonl summary --month 2026-12
  stdout:
    | ...
    | Remaining   -3,900
    | Budget usage: 103.9%
    | WARNING: expenses exceed the budget by 3,900 KRW.
  Expected: usage 103.9% and a WARNING line
  Observed exit code: 0
  Result: PASS
...
Assertions: 231   expected failures demonstrated: 42   unexpected failures: 0
Validation data removed (use --keep-data to inspect it).
OVERALL: PASS
```
