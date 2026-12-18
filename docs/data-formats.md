# Data Formats

This document defines the storage/interchange contract for developers
and operators. Both backends represent the same logical data and support all
commands. Each command selects exactly one independent ledger.

## Directory layout

```text
database/
├── jsonl/
│   ├── transactions.jsonl
│   ├── categories.jsonl
│   ├── budgets.jsonl
│   └── recurring.jsonl       # Bonus
├── csv/
│   ├── transactions.csv
│   ├── categories.csv
│   ├── budgets.csv
│   └── recurring.csv        # Bonus
└── backups/                 # Bonus
```

Files are created on first non-help use of the selected backend. The inactive
backend is untouched. The same layout applies under a custom --data-dir.
Use JSONL by default; use --format csv to select CSV. Switching formats does
not convert or synchronize data. CSV export/import can transfer transactions
after registering corresponding categories in the destination ledger. Budgets
and recurring rules are not transferred by transaction CSV interchange.

## Logical records

| Entity | Fields |
| --- | --- |
| Transaction | id: unique string; date: YYYY-MM-DD; type: income/expense; category: registered string; amount: positive integer KRW; memo: optional string; tags: optional list of strings |
| Category | name: unique, nonempty string |
| Budget | month: unique YYYY-MM; amount: positive integer KRW |
| Recurring rule (bonus) | id: unique string; type; category; amount; day: integer 1–31; memo; tags |

Missing optional memo/tags normalize to empty string and empty list.
Transaction IDs are immutable, opaque, scoped to one ledger.

## JSONL persistence

UTF-8, one complete object per line (not one JSON array); newline-terminated.
Dates and months use canonical strings. Amounts/day are JSON integers, not
strings or booleans. Tags are JSON arrays of strings.

transactions.jsonl:
```json
{"id":"a1b2","date":"2026-12-18","type":"expense","category":"food","amount":15000,"memo":"점심","tags":["meal","lunch"]}
```

categories.jsonl:
```json
{"name":"food"}
```

budgets.jsonl:
```json
{"month":"2026-12","amount":500000}
```

recurring.jsonl (bonus):
```json
{"id":"rule-1","type":"expense","category":"rent","amount":300000,"day":31,"memo":"월세","tags":["fixed"]}
```

Illustrative IDs above are shortened for readability.

## CSV persistence

UTF-8, headers required, standard csv quoting, newline="" for file handles.
Use the following storage headers in this order:

- transactions.csv: `id,date,type,category,amount,memo,tags`
- categories.csv: `name`
- budgets.csv: `month,amount`
- recurring.csv: `id,type,category,amount,day,memo,tags` (bonus)

```csv
id,date,type,category,amount,memo,tags
a1b2,2026-12-18,expense,food,15000,점심,"meal,lunch"
```

Tags are a comma-delimited string inside the CSV field; the CSV writer handles
quoting. The same domain validation applies to both storage formats. An empty
CSV ledger has a header and no rows. An empty JSONL ledger has zero bytes.

Implementation notes (Stage 1): CSV rows use the csv module's default
CRLF line terminator. Stored integers must be canonical (no sign, leading
zero or decimal). New files are created through a private temporary file,
so on POSIX they start with mode 0600; rewrites keep the existing file's
permission bits. Transaction files must stay in descending (date, id)
order with unique IDs; violations are reported with a repair hint, never
silently re-sorted.

## CSV interchange (import/export)

Interchange is independent of the active storage backend. Required headers:
date, type, category, amount. Optional: memo, tags. Export always emits the
canonical six-column header below. Import accepts the required headers in
any order with either optional column omitted; reject ambiguous duplicate
headers or unexpected columns, including id. No leading index column.

| Column | Required | Meaning |
| --- | --- | --- |
| date | Yes | Canonical YYYY-MM-DD |
| type | Yes | income or expense |
| category | Yes | Already registered in the active ledger |
| amount | Yes | Positive integer in KRW |
| memo | No | String |
| tags | No | Comma-separated tags in one CSV cell |

```csv
date,type,category,amount,memo,tags
2026-12-18,expense,food,15000,점심,"meal,lunch"
2026-12-01,income,salary,3000000,월급,
```

The destination must register both categories before importing this example.
Quoted commas, embedded quotes, and Unicode follow standard CSV escaping.
Export omits internal IDs; import generates new IDs. Content-identical
transactions are allowed, so a repeated import creates additional entries.

Implementation notes (Stage 5): import reads the whole source (at most
100,000 data rows; split larger files) and closes it before a single
atomic merge into the sorted ledger. A UTF-8 byte-order mark is
accepted. Every invalid row is reported with its physical line number
(first 20 listed) and nothing is imported. Blank rows are reported as
column-count errors. Export streams matching rows, latest first, into a
new file written through a same-directory temporary file; it refuses an
existing output path and the ledger files of either backend.
