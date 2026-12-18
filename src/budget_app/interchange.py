"""Backend-neutral CSV interchange (import/export) file handling.

Schema: UTF-8 with header. Required columns date, type, category,
amount; optional memo, tags (comma-separated in one cell). Import
accepts required columns in any order and rejects unknown or
duplicated columns (including ``id``). Export always writes the
canonical six-column header.
"""

from collections.abc import Iterable
import csv
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from budget_app.errors import NotFoundError, StorageError, ValidationError
from budget_app.models import Transaction
from budget_app.storage.atomic import atomic_write

INTERCHANGE_FIELDS = ("date", "type", "category", "amount", "memo", "tags")
REQUIRED_FIELDS = frozenset({"date", "type", "category", "amount"})
MAX_IMPORT_ROWS = 100_000
_SCHEMA_HINT = (
    "Use a UTF-8 CSV with header date,type,category,amount and optional "
    "memo,tags (see README 'Import / export CSV schema')."
)



@dataclass(frozen=True)
class ImportRow:
    """One data row: physical line, column values or a shape error."""

    line: int
    values: dict[str, str]
    error: str | None = None


def read_import_rows(
    path: Path, max_rows: int | None = None
) -> list[ImportRow]:
    """Read and structurally check the whole file, then close it.

    Optional columns are filled with ``""``; rows with the wrong
    number of cells carry an ``error``. Domain validation is the
    caller's job. ``max_rows`` defaults to :data:`MAX_IMPORT_ROWS`.
    """
    limit = MAX_IMPORT_ROWS if max_rows is None else max_rows
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, strict=True)
            header = next(reader, None)
            columns = _check_header(path, header)
            rows: list[ImportRow] = []
            for cells in reader:
                if len(rows) >= limit:
                    raise ValidationError(
                        f"{path} has more than {limit} data rows.",
                        "Split the file and import the parts separately.",
                    )
                rows.append(_row(reader.line_num, columns, cells))
    except FileNotFoundError:
        raise NotFoundError(
            f"Import file not found: {path}.",
            "Check the --from path (relative paths start at the current "
            "directory).",
        ) from None
    except IsADirectoryError:
        raise ValidationError(
            f"{path} is a directory.", "Give --from a CSV file path."
        ) from None
    except UnicodeDecodeError:
        raise ValidationError(
            f"{path} is not valid UTF-8 text.",
            "Save the file as UTF-8 CSV and retry.",
        ) from None
    except csv.Error as error:
        raise ValidationError(
            f"{path}: malformed CSV ({error}).", _SCHEMA_HINT
        ) from None
    except OSError as error:
        raise StorageError(
            f"Cannot read {path}: {error.strerror or error}.",
            "Check that the file is readable.",
        ) from None
    return rows


def _check_header(path: Path, header: list[str] | None) -> list[str]:
    if not header:
        raise ValidationError(f"{path} has no header row.", _SCHEMA_HINT)
    columns = [name.strip() for name in header]
    duplicated = sorted({name for name in columns if columns.count(name) > 1})
    unknown = [name for name in columns if name not in INTERCHANGE_FIELDS]
    missing = sorted(REQUIRED_FIELDS - set(columns))
    problems = []
    if duplicated:
        problems.append(f"duplicated column(s) {', '.join(duplicated)}")
    if unknown:
        problems.append(f"unexpected column(s) {', '.join(unknown)}")
    if missing:
        problems.append(f"missing column(s) {', '.join(missing)}")
    if problems:
        raise ValidationError(
            f"{path}: invalid header: {'; '.join(problems)}.", _SCHEMA_HINT
        )
    return columns


def _row(line: int, columns: list[str], cells: list[str]) -> ImportRow:
    if len(cells) != len(columns):
        return ImportRow(
            line, {},
            f"expected {len(columns)} columns, found {len(cells)}",
        )
    values = dict(zip(columns, cells))
    values.setdefault("memo", "")
    values.setdefault("tags", "")
    return ImportRow(line, values)


def check_export_target(path: Path, protected: Iterable[Path]) -> Path:
    """Refuse to overwrite existing files or live ledger files."""
    resolved = path.expanduser().resolve()
    for live in protected:
        if resolved == live.resolve():
            raise ValidationError(
                f"{path} is a live ledger file.",
                "Choose an output path outside the data directory's "
                "ledger files.",
            )
    if path.exists() or path.is_symlink():
        raise ValidationError(
            f"Output file already exists: {path}.",
            "Choose a new file name or remove the old file first.",
        )
    if not resolved.parent.is_dir():
        raise NotFoundError(
            f"Output directory does not exist: {resolved.parent}.",
            "Create the directory or choose another --out path.",
        )
    return resolved


def write_export(path: Path, transactions: Iterable[Transaction]) -> int:
    """Stage-write the interchange CSV and return the row count."""
    count = 0

    def write(handle: TextIO) -> None:
        nonlocal count
        writer = csv.writer(handle)
        writer.writerow(INTERCHANGE_FIELDS)
        for transaction in transactions:
            writer.writerow([
                transaction.date.isoformat(),
                transaction.type.value,
                transaction.category,
                str(transaction.amount),
                transaction.memo,
                ",".join(transaction.tags),
            ])
            count += 1

    atomic_write(path, write)
    return count
