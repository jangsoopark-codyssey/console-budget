# Terminal End-to-End Acceptance Test Report

- Date: 2026-12-22 (KST)
- Build under test: commit `36e0205` (working tree clean before testing)
- Scope: B2-1 mandatory requirements M01–M23 and bonus B01–B04
- Result: **PASS** — 154 scripted terminal assertions (0 failed), 22
  help routes, 20 table-alignment runs and 9 SIGKILL runs, all as
  expected; automated suite 241/241 on Python 3.12.8 and 3.10.20

## 1. Summary

| # | Area | JSONL | CSV | Requirements | Result |
| --- | --- | --- | --- | --- | --- |
| 1 | CLI help and storage initialization | 22 help routes; init inspected | init inspected | M02, M05, M06 | PASS |
| 2 | Category creation, listing, removal | 7 | 7 | M15 | PASS |
| 3 | Interactive transaction creation | 5 | 5 | M03, M04, M07 | PASS |
| 4 | Listing and combined search filters | 10 | 10 | M08, M09 | PASS |
| 5 | Monthly summary and category ranking | 3 | 3 | M13 | PASS |
| 6 | Budget set/get, usage, overspend warning | 6 | 6 | M14 | PASS |
| 7 | Update and delete | 5 | 5 | M10, M11, M12 | PASS |
| 8 | CSV import/export and backend interop | 20 (one data dir, JSONL → CSV → JSONL) | | M16, M17, M18 | PASS |
| 9 | Invalid inputs, missing IDs, errors | 2 (18 cases) | 2 (18 cases) | M04, M20 | PASS |
| 10 | Persistence across executions | 3 | 3 | M05, M06 | PASS |
| 11 | Monthly recurring transactions | 13 | 13 | B02 | PASS |
| 12 | Timestamped backups | 6 | 6 | B01 | PASS |
| 13 | Console table alignment | 10 runs | 10 runs | B03 | PASS |
| 14 | Atomic writes, preservation on failure | 7 | 7 | M12, B04 | PASS |
| S | Structural requirements | — | — | M01, M03, M19, M21 | PASS |
| A | Automated test suite | — | — | all | PASS |

Sections 2–12 (scenario, interop and recurring/backup scripts) were also
re-run unchanged on Python 3.10.20: 140 assertions, 0 failures, 0
tracebacks.

## 2. Environment and method

- macOS (Darwin 27.2.0); Python 3.12.8 (`python3`) and 3.10.20
  (`~/.pyenv/versions/3.10.20/bin/python`).
- Every command ran the real CLI in a new process from the repository
  root:

  ```sh
  PYTHONPATH=src python3 -m budget_app --data-dir "$W/<dir>" --format <fmt> ...
  ```

  In the tables below, `budget` stands for that prefix and `$W` is an
  isolated temporary directory in the session scratchpad. The repository
  `database/` was never used (it contained only `.gitkeep` before and
  after; `git status` clean).
- A small Bash harness piped stdin, captured stdout, stderr and exit
  code separately, and evaluated each expectation as `CHECK PASS/FAIL`.
  Data files were inspected directly (`cat`, `od -c`, `md5` of all
  ledger files before/after). `↵` marks a newline in stdin.
- Functional scenarios 2–7 and 9–12 ran once per backend with the same
  data in separate data directories; section 8 used one data directory
  with both backends.

Test data (December 2026 unless noted):

| Ref | Date | Type | Category | Amount | Memo | Tags |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | 2026-12-01 | income | 월급 | 3,000,000 | 12월 급여 | salary |
| T2 | 2026-12-05 | expense | 식비 | 15,000 | 점심 Lunch | meal, lunch, meal |
| T3 | 2026-12-05 | expense | 교통 | 1,250 | 버스 | transport |
| T4 | 2026-12-20 | expense | 식비 | 32,000 | 저녁 회식 | meal,dinner |
| T5 | 2026-12-31 | expense | 교통 | 45,750 | 택시, "심야" | transport,night |
| T6 | 2026-11-30 | expense | 식비 | 9,000 | lunch box | meal |
| T7 | 2027-01-01 | expense | 식비 | 7,000 | 새해 점심 | meal |

December totals: income 3,000,000; expense 94,000 (식비 47,000 and
교통 47,000, an intentional tie); balance 2,906,000.

## 3. Results by area

Unless marked otherwise, every row was observed identically on JSONL
and CSV.

### 3.1 CLI help and storage initialization

| Command | Expected | Observed | Status |
| --- | --- | --- | --- |
| `budget [ROUTE] --help` for root and all 21 command/subcommand routes | exit 0, usage on stdout, empty stderr, no data created | 22/22 exit 0, stderr 0 bytes; `$W/data` absent afterwards | PASS |
| `budget --format jsonl category list` (first use) | creates 4 JSONL files, empty | `budgets/categories/recurring/transactions.jsonl`, 0 bytes each; `csv/` not created | PASS |
| `budget --format csv category list` | CSV files with exact headers | `od -c` shows `name\r\n`, `month,amount\r\n`, `id,date,type,category,amount,memo,tags\r\n`, recurring header | PASS |
| `category add` (식비) then `category list` again | re-initialization keeps data | md5 of `categories.jsonl` identical before/after | PASS |
| `cd $W/cwd && budget --data-dir rel category list` | relative path from cwd | `$W/cwd/rel/jsonl/` created, exit 0 | PASS |
| `python3 -c "...default_data_dir()"` (no write) | repository `database/` | `<repo>/database` | PASS |

### 3.2 Categories

| Command (stdin) | Expected | Observed | Status |
| --- | --- | --- | --- |
| `category list` (empty) | explicit empty message, exit 0 | "No categories registered. Add one with 'category add'." | PASS |
| `category add` × 5 (식비, 교통, 월급, Food, food) | each added | "Added category '…'", exit 0 | PASS |
| `category add` (` 식비 ↵`) | trimmed duplicate rejected | `error: Category '식비' already exists.` + hint, exit 2 | PASS |
| `category add` (`↵   ↵` then EOF) | empty re-prompted, EOF aborts | "Category name is empty" ×2, then "Input ended … nothing was saved", exit 2 | PASS |
| `category list` | registration order, case-sensitive | `식비 교통 월급 Food food` | PASS |
| `category remove` (`없음↵`) | missing → error | "Category '없음' does not exist." + hint, exit 2 | PASS |
| `category remove` (`Food↵`) then `category list` | `Food` removed, `food` kept | as expected, exit 0 | PASS |
| `category remove` (`교통↵`) after transactions exist | blocked | "Category '교통' is used by transactions." + hint, exit 2 | PASS |

### 3.3 Interactive add

| Command (stdin) | Expected | Observed | Status |
| --- | --- | --- | --- |
| `add` (`2026-12-01↵income↵월급↵3000000↵12월 급여↵salary↵`) | saved, UUID shown | `Added transaction <uuid4>` + summary line, exit 0 | PASS |
| `add` T2 with tags `meal, lunch,meal` | tags normalized | stored `["meal","lunch"]` / `"meal,lunch"` | PASS |
| `add` (`2026-02-30↵2026-12-20↵spend↵expense↵카페↵식비↵32,000↵0↵-5↵32000↵…`) | each invalid value re-prompted | 6 `error:` lines (date, type, unregistered category, 3 amounts), then saved, exit 0 | PASS |
| `add` with empty date answer | today's date | `2026-12-22 expense …`; deleting it restored identical bytes | PASS |
| `add` (`2026-12-10↵expense↵식비↵` then EOF) | nothing saved | exit 2, "nothing was saved", md5 unchanged, no traceback | PASS |
| 7 adds | unique IDs | 7 of 7 distinct | PASS |
| raw files | JSON object per line / quoted CSV | e.g. CSV `…,45750,"택시, ""심야""","transport,night"`; rows stored latest first | PASS |

### 3.4 List and search

| Command | Expected | Observed | Status |
| --- | --- | --- | --- |
| `list` | latest first | 2027-01-01, 12-31, 12-20, 12-05, 12-05, 12-01, 11-30 | PASS |
| `list --limit 3` | 3 rows | "3 transaction(s) shown" | PASS |
| `search --from 2026-12-01 --to 2026-12-31` | 5 December rows, inclusive | T5, T4, T2/T3, T1 | PASS |
| `search --from 2026-12-31 --to 2026-12-31` | single-day bound | T5 | PASS |
| `search --category 식비 --type expense` | 4 rows | 4 | PASS |
| `search --q LUNCH` | case-insensitive memo | T2, T6 | PASS |
| `search --tag meal --from 2026-12-01` | exact tag + bound | T7, T4, T2 | PASS |
| `search --tag mea` | no partial tag match | "No matching transactions.", exit 0 | PASS |
| `search --type income` | T1 | T1 | PASS |
| `search --from 2026-12-01 --to 2026-12-31 --category 식비 --type expense --q 점심 --tag lunch` | AND of six filters | T2 only | PASS |

### 3.5–3.6 Summary and budget

| Command | Expected | Observed | Status |
| --- | --- | --- | --- |
| `budget get --month 2026-12` | no budget message, exit 0 | "No budget set for 2026-12. …" | PASS |
| `summary --month 2026-12 --top 2` | 3,000,000 / 94,000 / 2,906,000; tie by name | totals match; `1 교통 47,000`, `2 식비 47,000` | PASS |
| `summary --month 2026-12 --top 1` | one ranked category | 1 row | PASS |
| `budget set --month 2026-12 --amount 100000`; `summary` | 94.0%, no warning | "Budget usage: 94.0%", no WARNING | PASS |
| `budget set … --amount 94000` | replace reported; 100.0% no warning | "(was 100,000 KRW)"; "100.0%", no WARNING | PASS |
| `budget set … --amount 90000`; `summary` | warning | "WARNING: expenses exceed the budget by 4,000 KRW." (exit 0) | PASS |
| `budget set --month 2030-01 --amount 1000`; `summary --month 2030-01` | explicit empty month, 0.0% | "No transactions recorded in 2030-01.", "Budget usage: 0.0%" | PASS |

### 3.7 Update and delete

| Command | Expected | Observed | Status |
| --- | --- | --- | --- |
| `update --id T2 --amount 16000` | only amount changes, ID kept | `T2 2026-12-05 expense 식비 16,000 점심 Lunch meal,lunch` | PASS |
| `update --id T6 --date 2026-12-15 --memo "" --tags ""` | re-ordered, memo/tags cleared | 4th row of `list`, memo/tags empty | PASS |
| `update --id T2` (no change) / `update --id 0000…0000 --amount 5` / `update --id T2 --category 미등록` / `delete --id 0000…0000` | exit 2 each, no write | exit codes `2222`, md5 unchanged | PASS |
| `delete --id T7`, then repeat | deleted; second exit 2 | "Deleted transaction …"; second "does not exist", exit 2 | PASS |

### 3.8 CSV import / export and interoperability

| Command | Expected | Observed | Status |
| --- | --- | --- | --- |
| `budget --format jsonl export --out $W/x/dec.csv --month 2026-12` | header + 6 rows, no id | "Exported 6 transaction(s)"; header `date,type,category,amount,memo,tags` | PASS |
| `export --out range.csv --from 2026-12-05 --to 2026-12-15` | inclusive, 3 rows | 3 | PASS |
| `export --out empty.csv --month 2031-01` | header only | 1 line | PASS |
| export to existing file / `transactions.jsonl` / `jsonl/../jsonl/budgets.jsonl` / missing dir / `--from` only | refused exit 2, nothing changed | `22222`; existing file and ledgers unchanged (cmp/md5) | PASS |
| `budget --format csv import --from dec.csv` (no categories in CSV ledger) | all rejected with line numbers | exit 2, "line 2: category … not registered" …, file still header only | PASS |
| register categories; `--format csv import --from dec.csv` | `imported=6 skipped=0` | as expected | PASS |
| compare CSV `list` vs JSONL `search` (ignoring IDs) | identical content | identical; no shared IDs (fresh IDs) | PASS |
| re-import same file | duplicates allowed | 12 transactions | PASS |
| `--format csv export --out back.csv --month 2026-12` | each row twice | set equality holds | PASS |
| fresh JSONL ledger: import `dec.csv`, export again | same rows | identical set; byte-identical in this run (see 5.2) | PASS |
| import `amount,category,type,date` (reordered, optional omitted) | accepted | imported=1 | PASS |
| import with UTF-8 BOM, `"쉼표, ""따옴표"""`, `"a, b"` | accepted, preserved | `쉼표, "따옴표"  a,b` in search output | PASS |
| import file with 1 valid + 6 invalid rows | all-or-nothing | exit 2; lines 3–8 listed (bad date, type, unregistered category, 0, 1.5, 3 columns); line 2 not imported; md5 unchanged | PASS |
| import with `id` column / missing column / duplicate header / missing file / non-UTF-8 | exit 2 | `22222`, ledger unchanged | PASS |

### 3.9 Invalid input and error handling

Each of these 18 invocations was expected to exit 2 with `error:` and
`hint:` on stderr and no traceback; the ledger md5 was compared before
and after.

`list --limit 0`, `list --limit -1`, `list --limit abc`,
`search --from 2026-02-30`, `search --from 2026-12-31 --to 2026-12-01`,
`search --type spend`, `search --tag "a,b"`,
`update --id x --amount 1.5`, `update --amount 5`,
`budget set --month 2026-13 --amount 1`,
`budget set --month 2026-12 --amount 0`, `budget get --month 12-2026`,
`summary --month 2026-12 --top 0`, `summary`, `export --out x.csv`,
`export --out x.csv --month 2026-12 --from 2026-12-01`, `bogus`,
`category`.

Observed: 18/18 exit 2 with hint, no traceback, data unchanged (both
backends). **PASS.** Storage failures (exit 1) are covered in 3.14.

### 3.10 Persistence

Final state read by new processes: `list` → 6 transactions (after
updates/deletes), `category list` → 4 categories, `budget get` →
90,000 KRW. **PASS** on both backends.

### 3.11 Recurring transactions (bonus)

| Command | Expected | Observed | Status |
| --- | --- | --- | --- |
| `recurring list` (empty) | message | "No recurring rules. …" | PASS |
| `recurring add` (`expense↵월세↵500000↵0↵32↵31↵월세 자동이체↵fixed,home↵`) | days 0, 32 re-prompted | 2 × "Invalid day", rule ID printed | PASS |
| add day-25 income (월급) and day-29 expense (구독); `recurring list` | 3 rules | "3 rule(s)." | PASS |
| `recurring generate --month 2026-02` | 3 created, clamped | created=3; dates 02-28 (31), 02-28 (29), 02-25 | PASS |
| repeat generate 2026-02 | no duplicates | created=0 already_existing=3 | PASS |
| generate 2028-02 / 2026-04 | leap/30-day clamp | two rows on 2028-02-29; 월세 on 2026-04-30 | PASS |
| delete one generated row; generate 2026-02 | regenerated with same ID | created=1 already_existing=2; same uuid5 ID | PASS |
| `category remove` (구독) | blocked | exit 2 | PASS |
| `recurring remove --id R29`; `search --category 구독` | transactions kept | 3 matching | PASS |
| `recurring remove --id R29` again; `generate --month 2026-2` | exit 2 | `22` | PASS |
| raw `recurring.<fmt>` | 2 remaining rules | valid JSONL/CSV with `day` integer | PASS |

### 3.12 Backups (bonus)

| Command | Expected | Observed | Status |
| --- | --- | --- | --- |
| `backup` | snapshot of 4 files under `backups/<fmt>/` | "Backup created: …/backups/<fmt>/20261222-1744xx-xxxxxx", "4 file(s)" | PASS |
| `cmp` each file with live file | byte-identical | identical | PASS |
| change budget; `backup` again | new directory; old unchanged | distinct dir; first snapshot md5 unchanged; name `YYYYMMDD-HHMMSS-ffffff` | PASS |
| other backend | not backed up | `backups/<other>` absent | PASS |
| `chmod 555 backups/<fmt>`; `backup` | exit 1, nothing published | exit 1 with hint; still 2 snapshots | PASS |

### 3.13 Table alignment (bonus)

A Python checker (`unicodedata.east_asian_width`, Korean = 2 columns)
verified that every row's column gaps line up with the dash rule line
and that right-aligned columns (Amount, KRW, Share, Rank) end on the
same display column. Commands: `list`, `search --q 점심`,
`summary --month 2026-12`, `summary --month 2026-02`, `recurring list`
on four data sets (JSONL/CSV × main/bonus data).

Observed: every table that had rows passed (up to 3 tables per summary),
0 misaligned rows. A negative control with one deliberately shifted row
was detected (checker exit 1). **PASS.**

Sample (`list --limit 4`):

```text
ID                                    Date        Type     Category     Amount  Memo           Tags
------------------------------------  ----------  -------  --------  ---------  -------------  ----------
a22e600e-624b-5834-90e9-d29c260ae11f  2028-02-29  expense  월세        500,000  월세 자동이체  fixed,home
869d5faa-7750-5d20-8959-97e378f62d4d  2028-02-29  expense  구독          9,900  OTT
13845a54-9d58-5db6-bedc-8ae611e3ebc9  2028-02-25  income   월급      3,000,000
```

### 3.14 Atomic writes and preservation on failure (bonus)

| Scenario | Expected | Observed | Status |
| --- | --- | --- | --- |
| `chmod 555` on the ledger directory; run `add`, `update`, `delete`, `budget set`, `category add`, `import` | exit 1 + hint, no change | all exit 1 with hint, no traceback; md5 unchanged; no temp files (`category remove` correctly exits 2 first because the category is in use) | PASS |
| append a corrupt line to transactions; `update`, `add` | abort with file:line, no change | exit 1, `transactions.<fmt>:N: …`; md5 unchanged; no temp files; `list --limit 1` still serves the valid prefix | PASS |
| SIGINT to `add` blocked at a prompt (fifo stdin, job control) | exit 130, nothing saved | "error: Interrupted; nothing was saved.", exit 130, md5 unchanged | PASS |
| import 100,000 rows; SIGKILL `add` at 0.3/0.6/0.9/1.2 s (rewrite takes ≈2.2 s) | file old or new, never partial | line count unchanged each time; `summary` reads the ledger (exit 0) | PASS |
| timed `add` on the 100,000-row JSONL ledger (≈2.2 s), then a second `add` with SIGKILL sent at 6 s, after it had finished | commits | 100,002 → 100,003 lines; both new rows found by `search` | PASS |

## 4. Structural verification

| Requirement | Method | Observed | Status |
| --- | --- | --- | --- |
| Generators (M08/M09) | `inspect.isgeneratorfunction` | `iter_all`, `RecordFile.iter_models`, `JsonlFormat.read`, `CsvFormat._open_rows`, `BudgetService.search`, `iter_table_pages` are generators; `list_transactions` returns `itertools.islice` | PASS |
| Decorator (M19) | inspect `cli.run` | wrapped by `cli_errors` (`__wrapped__` present, name kept, `functools.wraps`) | PASS |
| Dataclasses / ≥2 classes (M03) | inspect `models` | 7 dataclasses: Transaction, Category, Budget, RecurringRule, SearchCriteria, CategoryTotal, MonthlySummary; 32 classes in `src/` | PASS |
| Type hints (M21) | AST scan of all functions in `src/` | 0 functions missing parameter/return annotations | PASS |
| Modularity (M21) | module count, import graph | 18 modules; cli → services → storage → models, no cycles | PASS |
| Standard library only (M01) | AST imports vs `sys.stdlib_module_names` over src/tests/scripts | 0 non-stdlib imports; no requirements/pyproject files | PASS |
| Python 3.10 (M01) | CLI scenarios and suite on 3.10.20 | 140/140 CLI assertions; 241/241 tests | PASS |

## 5. Automated suite

| Command | Result |
| --- | --- |
| `python3 scripts/check.py` (3.12.8) | exit 0; static checks passed; 241 tests OK |
| `~/.pyenv/versions/3.10.20/bin/python scripts/check.py` | exit 0; static checks passed; 241 tests OK |
| `PYTHONPATH=src python3 -m unittest discover -s tests` | exit 0; 241 tests OK |

## 6. Failures, observations and unverified items

### 6.1 Application failures

None. No requirement failed.

### 6.2 Observations (not failures)

1. **Stale temporary files after SIGKILL.** A hard kill during a rewrite
   leaves a hidden `.transactions.<fmt>.<random>.tmp` file in the ledger
   directory (4 after 4 kills). The ledger stays valid and the app
   ignores these files, but nothing removes them. Normal errors and
   Ctrl-C clean up correctly. This is inherent to `finally`-based cleanup.
2. **Same-date order after a round trip.** Imports assign new IDs and
   the ID breaks ties between same-date rows, so a JSONL → CSV → JSONL
   round trip is guaranteed to give the same rows but not the same byte
   order for same-date rows. It happened to be byte-identical here.
3. **Long-option abbreviations.** argparse accepts unambiguous prefixes
   such as `list --lim 1`, and `-h` alongside `--help`. All documented
   options use two hyphens; no requirement is violated.
4. **`category remove` short-circuit.** The in-use scan stops at the
   first referencing transaction, so corruption after that point is not
   reported in that case (by design).
5. **Prompt formatting with piped stdin.** Prompts have no trailing
   newline, so with non-terminal stdin, prompts and messages appear on
   one line in captured output. This is cosmetic.

### 6.3 Not verified

- A real power loss or OS crash (only process kill was tested);
  durability depends on the filesystem honoring `fsync`.
- Concurrent writers (out of scope: single-writer design, no locking).
- Windows console behavior and terminals with ambiguous-width or emoji
  characters.
- Ctrl-C from a physical keyboard. It was simulated with SIGINT to a
  job-control process, which is the same signal path.

### 6.4 Test-harness issues found and corrected during the run

These were mistakes in the test scripts, not application defects. Each
was fixed and the affected sections were re-run from clean data.

- The ID was parsed with `^Added transaction`, but prompts precede it on
  the same line. This broke later checks, and an undeleted "today" row
  (2026-12-22) inflated December expense to 94,001.
- A persistence check read the wrong command's output.
- The interop comparison included footer lines that differ between
  `list` and `search`.
- The UUID regex `[0-9a-f-]{36}` also matched the 36-dash table rule.
- Interop was re-run on a CSV backend left over from the previous run.
- zsh does not word-split unquoted variables; that loop was re-run
  under bash, and the CLI correctly rejected the unsplit arguments with
  exit 2.
- Background jobs in a non-interactive shell start with SIGINT ignored,
  so the first SIGINT attempt hung. It was re-run with job control
  (`set -m`).

## 7. Requirement coverage

| Requirement | Sections |
| --- | --- |
| M01 | S, 5, sections 2–12 on 3.10 |
| M02 | 3.1, 3.9 |
| M03 | 3.3, S |
| M04 | 3.3, 3.9, 3.8 |
| M05 | 3.1, 3.10 |
| M06 | all sections on both backends, 3.1, 3.10 |
| M07 | 3.3 |
| M08 | 3.4, S |
| M09 | 3.4, S |
| M10 | 3.7 |
| M11 | 3.7, 3.10 |
| M12 | 3.7, 3.14 |
| M13 | 3.5 |
| M14 | 3.6 |
| M15 | 3.2 |
| M16 | 3.8 |
| M17 | 3.8 |
| M18 | 3.8 |
| M19 | S |
| M20 | 3.2–3.9, 3.14 |
| M21 | S |
| M22 | README commands exercised throughout |
| M23 | handoff `20261222-174535-terminal-acceptance-test.md` |
| B01 | 3.12 |
| B02 | 3.11 |
| B03 | 3.13 |
| B04 | 3.14 |
