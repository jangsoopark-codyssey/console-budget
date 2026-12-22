# B2-1 Requirements Traceability Matrix

Source: B2-1.pdf, sections 2–8. This checklist expresses the mission behavior
and the user's project-specific extensions. It is a living verification
artifact: add evidence (test names, commands and observed results) as each
work unit is completed. PENDING means not verified, not failed.

Acceptance status (Stage 7, 2026-12-18): all mandatory rows M01–M23 and all
bonus rows B01–B04 are PASS.

Terminal end-to-end acceptance (2026-12-22, commit `36e0205`): every row
was re-verified by running the real CLI on both backends in isolated data
directories (154 scripted assertions, 0 failures; also re-run on Python
3.10.20). No status changed. Commands, expected and observed results, the
requirement-to-section mapping, observations and unverified items are in
[terminal-test-report.md](terminal-test-report.md).

Demonstration (2026-12-22): `python3 scripts/demo.py` (now `scripts/validation.py`) replays every
mandatory and bonus feature through the real CLI in a temporary directory
(231 assertions, 42 of them expected failures, 0 unexpected failures, on
Python 3.12.8 and 3.10.20). Step 22 runs the unit tests for laziness and
atomic writes. See [validation.md](validation.md). On 2026-12-23 the
script was renamed `scripts/validation.py` (same 231 assertions, PASS on
Python 3.12.8); `scripts/demo.py` is now a readable scenario
presentation and `scripts/demo_dummy.py` a generated-data presentation
([demo.md](demo.md)), both smoke-tested by `tests/test_scripts.py`
(286 tests OK on Python 3.12.8 and 3.10.20).

Packaging (2026-12-22, branch `release/1.0.0`): the project installs as
the `budget_app` package (version 1.0.0, `pyproject.toml`, no runtime
dependencies). `console-budget` is only the GitHub repository name. Both
`pip install <path or git URL>` and `pip install -e` work, and the app
runs as `python -m budget_app` or with the `budget_app` script. A regular
install defaults to `~/.budget_app/database`; a checkout or editable
install keeps `<repo>/database`. Tests: `test_cli.HelpTests` (usage name,
`--version`) and `test_storage.DefaultPathTests`.

Extension — ledger format conversion (2026-12-22, branch
`feature/ledger-convert`, requested by the user): `convert --to jsonl|csv
[--overwrite]` copies every transaction, category, budget and recurring
rule of the `--format` ledger into the other format in the same data
directory, preserving IDs. It stages and re-validates before replacing,
refuses a non-empty target unless `--overwrite` (which backs the target
up first), and rejects same-format conversion. A JSONL→CSV→JSONL round
trip is byte-identical. Tests: `tests/test_convert.py` (both directions,
including refusal, overwrite with backup, corrupt source, failure before
and during publish, recurring idempotency, CLI flow) and the help route
in `test_cli.HelpTests`.

## Mandatory requirements

| ID | Acceptance criterion | Status / evidence |
| --- | --- | --- |
| M01 | Python 3.10+; no non-standard-library runtime/test dependencies; PEP 8 review | PASS — runs and passes on Python 3.10.20 and 3.12.8; `scripts/check.py` enforces 3.10 syntax, stdlib-only imports, 79-column lines and whitespace; Stage 7 AST audit found no unused imports or unannotated functions; manual review of naming/layout (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 241 tests OK) |
| M02 | Module invocation with command and --help at root and every command/subcommand; long options use -- | PASS — `python -m budget_app` with `--help` for root and every command/subcommand incl. bonus (backup, recurring add/list/remove/generate) exits 0 with no stderr and no data created; long options only (`test_cli.HelpTests`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 239 tests OK) |
| M03 | Dataclass or equivalent Transaction with unique id, type, date, amount, category, optional memo/tags; at least two classes | PASS — `models.Transaction` (frozen dataclass: id, date, type, category, amount, memo, tags) plus `Category`, `Budget`, `TransactionType`; `test_validation.BuildTests` (2026-12-18, `python3 scripts/check.py` on 3.12.8 and 3.10.20: 87 tests OK) |
| M04 | Strict date/month/type/positive integer amount validation, registered category validation; useful input rejection | PASS — strict parsers (`test_validation`); registered-category check in service and add prompt (`test_services.*.test_add_requires_registered_category`, `test_cli.*.test_add_reprompts_invalid_fields`); invalid --limit rejected (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 146 tests OK) |
| M05 | Three or more distinct persistent files per backend (transactions/categories/budgets); automatic initialization; configurable data-dir | PASS — three files per backend created on first non-help use, never truncated; `--data-dir` relative to cwd (`test_storage.*.test_initialize_*`, `test_cli.DataDirTests`, `test_cli.JsonlCliTests.test_jsonl_is_default_format`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 146 tests OK) |
| M06 | Both JSONL and CSV selectable; separate ledgers, identical semantics and restart persistence | PASS — `--format jsonl|csv` (default jsonl); one contract suite per layer for both formats (`test_storage`, `test_services`, `test_cli` Jsonl*/Csv*), restart persistence, isolated ledgers (`test_formats_are_independent_ledgers`). Later commands keep using these contract suites (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 146 tests OK) |
| M07 | Interactive add prompts all fields, persists data and displays generated unique ID; no partial write on cancellation/invalid input | PASS — `add` prompts date (default today)/type/category/amount/memo/tags, re-prompts invalid fields, prints uuid4 ID; EOF exit 2 and Ctrl-C exit 130 leave bytes unchanged (`test_cli.*.test_add_list_and_restart`, `test_add_reprompts_invalid_fields`, `test_eof_mid_add_writes_nothing`, `InProcessTests.test_keyboard_interrupt_exit_130_no_write`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 146 tests OK) |
| M08 | List latest-first, default and explicit positive limit, yield-based lazy transaction reads | PASS — `list [--limit N]`, default 20, latest first via `islice` over generator; at most N records consumed (`test_services.*.test_list_reads_at_most_limit_records`, `test_list_default_limit_is_20`, `test_storage.*.test_iteration_is_lazy`, `test_cli.*.test_add_list_and_restart`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 146 tests OK) |
| M09 | Search supports --from, --to, --category, --type, --q, --tag; AND combination, inclusive bounds, latest-first streaming | PASS — `search` with --from/--to/--category/--type/--q/--tag, AND, inclusive bounds, casefold memo, exact tag; generator yields first match before EOF and stops after --from (`test_services.*.test_search_*`, `test_validation.CriteriaTests`, `test_cli.*.test_search_combined_filters`); paged streamed output (`test_pages_are_lazy_and_bounded`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 172 tests OK) |
| M10 | Update by --id and options; preserve ID/unspecified fields, validate changes and reject missing IDs | PASS — `update --id` with option changes; ID and unspecified fields kept; empty memo/tags clear; date change reorders; no-change/missing ID/unregistered category/invalid values rejected without writes (`test_services.*.test_update_*`, `test_cli.*.test_update_and_delete`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 172 tests OK) |
| M11 | Delete by --id; reject missing IDs; persist across restart | PASS — `delete --id`; missing ID exit 2; persisted across restart (`test_services.*.test_delete`, `test_cli.*.test_update_and_delete`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 172 tests OK) |
| M12 | Update/delete use safe staged rewrite; original bytes remain unchanged on pre-commit failure | PASS — update/delete stream through same-directory atomic rewrite; injected os.replace failure leaves bytes and no temp file (`test_services.*.test_failed_commit_keeps_original`, `test_storage.*.test_failed_replace_preserves_original_and_cleans_temp`, `test_atomic`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 172 tests OK) |
| M13 | Summary --month and --top; total income, expenditure, balance, expense categories top N, explicit no-data month | PASS — `summary --month [--top N]` (default 5): income, expense, balance, count; top-N expense categories by total desc then name asc; explicit no-data message; single streamed pass stopping before older months, Counter of category totals only (`test_services.*.test_summary_*`, `test_cli.*.test_budget_and_summary`, `test_render_summary_sections`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 187 tests OK) |
| M14 | Budget set and get by month; persist positive amount, summary utilization percentage and over-budget warning | PASS — `budget set/get --month`; positive integer persisted per backend and replaced on re-set; summary shows budget, used, remaining, usage %; warning only when expense > budget (100% at equality without warning); empty month with budget shows 0.0% (`test_services.*.test_budget_set_get_replace`, `test_summary_budget_usage_boundaries`, `test_summary_empty_month`, `test_cli.*.test_budget_and_summary`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 187 tests OK) |
| M15 | Category add/list/remove with explicit empty registry policy, duplicate/absent names handled; block deletion when in use | PASS — interactive `category add/list/remove`; empty registry message, trimmed case-sensitive names, duplicate/missing rejected, removal blocked while transactions use it (`test_services.*.test_category_*`, `test_remove_category_in_use_blocked`, `test_cli.*.test_category_add_list_remove`). Recurring-rule references added with B02 (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 146 tests OK) |
| M16 | Import --from UTF-8 CSV with required date/type/category/amount and optional memo/tags; new IDs, counts, atomic validation | PASS — `import --from`: UTF-8 (BOM tolerated) header in any order, optional memo/tags, unknown/duplicate/id columns rejected; same domain validation as add plus registered categories; fresh uuid4 IDs; row-numbered diagnostics; all-or-nothing single atomic merge; prints imported=N skipped=0; bounded to 100,000 rows (`test_interchange.ReadImportRowsTests`, `*InterchangeTests.test_import_*`, `test_invalid_import_is_all_or_nothing`, `ImportBoundTests`, `test_cli.*.test_import_export_round_trip_between_formats`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 216 tests OK) |
| M17 | Export --out UTF-8 CSV with header and count, required month OR both date bounds, reject invalid/mixed/missing filters; no live-file overwrite | PASS — `export --out` with --month XOR both --from/--to (missing/mixed/reversed rejected before storage opens); header always, count printed; refuses existing files, live ledger files of both backends and missing directories; staged atomic write (`ExportRangeTests`, `*InterchangeTests.test_export_*`, `test_cli.HelpTests.test_usage_errors_exit_2_with_hint`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 216 tests OK) |
| M18 | Both persistence formats use the same backend-neutral import/export interchange schema; round trip demonstrated | PASS — one backend-neutral interchange module; JSONL→CSV and CSV→JSONL round trip preserves content and re-exports byte-identical CSV (`*InterchangeTests.test_round_trip_across_formats`, `test_cli.*.test_import_export_round_trip_between_formats`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 216 tests OK) |
| M19 | At least one common-concern decorator implemented and actually applied; use wraps | PASS — `decorators.cli_errors` (functools.wraps) applied to `cli.run`, mapping errors to messages/exit codes (`test_decorators_formatting.CliErrorsDecoratorTests`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 146 tests OK) |
| M20 | Errors shown as reason and solution hint, no traceback, zero success and nonzero failure exit code | PASS — every failure prints `error:` reason and `hint:` remedy to stderr without traceback; exit 0 success/help/empty results, 1 storage/unexpected, 2 validation/usage, 130 interrupt; corruption sweep over all data commands on both formats leaves bytes unchanged (`test_cli.*.test_every_data_command_reports_corruption_cleanly`, `HelpTests.test_usage_errors_exit_2_with_hint`, `test_decorators_formatting.CliErrorsDecoratorTests`, `InProcessTests`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 241 tests OK) |
| M21 | Three or more modules; separable CLI, service, storage, model responsibilities; public type hints | PASS — 15 modules: cli, decorators, services, models, validation, errors, formatting, interchange, storage/{base, repository, schema, jsonl_format, csv_format, atomic, backup}; Stage 7 import-graph check: models import nothing local, storage/services never import cli, no cycles; public APIs type-hinted (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 241 tests OK) |
| M22 | README has run instructions, actual file paths/formats, command examples, import/export CSV schema | PASS — README (Korean) documents run commands for macOS/Linux/Windows, global options, every command with examples, input rules, exit codes, real file paths per format, interchange CSV schema and bonus behavior; all README example commands executed successfully in a scratch data dir on 2026-12-18; relative links verified |
| M23 | Engineering handoff policy: new timestamped record per completed/blocked unit; guides in agent/guides | PASS — agent rules in agent/guides/; new timestamped handoff per work unit in agent/handoff/ (bootstrap, Stages 1–7), none overwritten |

## Bonus requirements (default target)

| ID | Acceptance criterion | Status / evidence |
| --- | --- | --- |
| B01 | Timestamped backup includes the active persistent data, shows destination; repeated backups do not overwrite | PASS — `backup` copies all four active-backend files into a staging dir then renames to `DATA_DIR/backups/<format>/YYYYMMDD-HHMMSS-ffffff[-N]`, prints the path; repeated/same-timestamp backups never overwrite; failure publishes nothing (`test_bonus.*BonusTests.test_backup_*`, `test_backups_never_overwrite`, `test_failed_backup_publishes_nothing`, `BonusCliTests`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 239 tests OK) |
| B02 | Monthly recurring rules persist, generate for a selected month, clamp days and skip already generated occurrences | PASS — `recurring add/list/remove/generate`; rules persisted in recurring.<format>; uuid5(rule, month) occurrence IDs; day clamped (Feb 28/29, Apr 30); re-run idempotent; deleted occurrence regenerated; rule removal keeps transactions; rules block category removal; one atomic commit (`test_bonus.DayTests`, `*BonusTests.test_generate_*`, `test_deleted_occurrence_regenerates_moved_one_does_not`, `test_remove_rule_keeps_transactions`, `test_rule_blocks_category_removal`, `BonusCliTests`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 239 tests OK) |
| B03 | Readable aligned console tables without third-party libraries; test Korean/Unicode alignment | PASS — stdlib-only aligned tables using East Asian width (`formatting.display_width`, `render_table`, paged `iter_table_pages`); Korean/ASCII alignment verified in unit and CLI output (`test_decorators_formatting.FormattingTests`, `test_bonus.BonusCliTests.test_list_columns_align_with_korean`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 239 tests OK) |
| B04 | Atomic update/delete with same-directory temporary file and replacement; failure tests verify original bytes and cleanup | PASS — all ledger mutations use same-directory mkstemp, fsync, os.replace; temp removed on failure; injected failures in writer/fsync/replace keep original bytes for add/update/delete/import/generate/category/budget (`test_atomic`, `test_bonus.AtomicHardeningTests`, `test_storage.*.test_failed_replace_preserves_original_and_cleans_temp`, `test_services.*.test_failed_commit_keeps_original`) (2026-12-18 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 239 tests OK). Not a lock or multi-file transaction. 2026-12-23: a pre-write permission check (`atomic.check_writable`) refuses read-only/locked files and read-only directories with StorageError before any temp file, backup or staging, so `chmod 444` is no longer silently replaced; reads still work (`test_atomic.*read_only*`, `test_storage.*.test_read_only_*`, `test_convert.*.test_read_only_target_is_refused_before_any_work`, `test_cli.ReadOnlyLedgerCliTests`) (2026-12-23 `python3 scripts/check.py`, Python 3.12.8 and 3.10.20: 278 tests OK) |

## Evidence convention

Replace PENDING with PASS plus relevant test names and run reference, or
BLOCKED plus reason. Only mark PASS after verifying the full row, not merely
one subcondition. Use both backends for data-dependent rows. Update this matrix
when the README, CLI, or requirements change. The mission is complete only
when all mandatory rows pass; bonus completion is reported separately.
