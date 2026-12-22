"""Convert one backend's ledger into the other storage format.

Every record (transactions, categories, budgets and recurring rules) is
copied with its identity preserved, so IDs, ordering and recurring
idempotency survive the conversion. Unlike CSV import, no new IDs are
generated.

The conversion is staged: the source is streamed and validated into a
private directory under the data directory, the staged ledger is read
back through the same validating repositories, and only then are the
staged files moved over the target files with ``os.replace``. Any
failure before that point leaves the target untouched.
"""

from collections.abc import Iterable, Iterator
import contextlib
from dataclasses import dataclass
import datetime
import os
from pathlib import Path
import shutil
import tempfile
from typing import TypeVar

from budget_app.errors import ConflictError, StorageError, ValidationError
from budget_app.models import Transaction
from budget_app.storage import Ledger, StorageFormat, open_ledger
from budget_app.storage.atomic import check_writable
from budget_app.storage.backup import create_backup

T = TypeVar("T")


@dataclass(frozen=True)
class ConversionResult:
    """Outcome of one conversion: target location and record counts."""

    source_format: StorageFormat
    target_format: StorageFormat
    target_directory: Path
    transactions: int
    categories: int
    budgets: int
    recurring: int
    backup: Path | None


class _Counter:
    """Count items while passing them through lazily."""

    def __init__(self) -> None:
        self.count = 0

    def through(self, items: Iterable[T]) -> Iterator[T]:
        for item in items:
            self.count += 1
            yield item


def ledger_has_data(ledger: Ledger) -> bool:
    """True if any existing file of ``ledger`` holds at least one record.

    Missing files count as empty. A corrupt first record is reported as
    a :class:`StorageError` rather than treated as empty.
    """
    for record_file in ledger.files:
        if not record_file.path.exists():
            continue
        records = record_file.iter_models()
        with contextlib.closing(records):
            if next(records, None) is not None:
                return True
    return False


def _unique_transactions(
    transactions: Iterable[Transaction], path: Path
) -> Iterator[Transaction]:
    seen: set[str] = set()
    for transaction in transactions:
        if transaction.id in seen:
            raise StorageError(
                f"{path}: duplicated transaction ID {transaction.id}.",
                "Repair the source ledger or restore it from a backup.",
            )
        seen.add(transaction.id)
        yield transaction


def _storage_error(action: str, error: OSError) -> StorageError:
    return StorageError(
        f"Cannot {action}: {error.strerror or error}.",
        "Check that the data directory is writable and has free space.",
    )


def convert_ledger(
    source: Ledger,
    target_format: StorageFormat | str,
    *,
    overwrite: bool = False,
    now: datetime.datetime | None = None,
) -> ConversionResult:
    """Copy ``source`` into the ``target_format`` ledger of the same
    data directory and return what was written.

    The target must be empty unless ``overwrite`` is set, in which case
    its current files are backed up first.
    """
    base = source.directory.parent
    target = open_ledger(base, target_format)
    if target.storage_format is source.storage_format:
        raise ValidationError(
            f"The ledger is already stored as {source.storage_format.value}.",
            "Choose the other format with --to, or select the source "
            "with --format.",
        )
    has_data = ledger_has_data(target)
    if has_data and not overwrite:
        raise ConflictError(
            f"The {target.storage_format.value} ledger in "
            f"{target.directory} already contains data.",
            "Pass --overwrite to replace it (a backup is created first), "
            "or use another --data-dir.",
        )
    for path in target.paths:
        check_writable(path)
    try:
        staging_root = Path(
            tempfile.mkdtemp(prefix=".convert-", dir=base)
        )
    except OSError as error:
        raise _storage_error(f"create a staging directory in {base}",
                             error) from None
    try:
        staged = open_ledger(staging_root, target_format)
        counts = _stage(source, staged)
        _verify(staged, counts)
        backup_dir = create_backup(target, now) if has_data else None
        _publish(staged, target, backup_dir)
    finally:
        shutil.rmtree(staging_root, ignore_errors=True)
    transactions, categories, budgets, recurring = counts
    return ConversionResult(
        source_format=source.storage_format,
        target_format=target.storage_format,
        target_directory=target.directory,
        transactions=transactions,
        categories=categories,
        budgets=budgets,
        recurring=recurring,
        backup=backup_dir,
    )


def _stage(source: Ledger, staging: Ledger) -> tuple[int, int, int, int]:
    """Stream every source record into the staging ledger's files."""
    staging.initialize()
    transaction_file, category_file, budget_file, rule_file = staging.files
    counters = [_Counter() for _ in range(4)]
    transaction_file.rewrite(
        counters[0].through(
            _unique_transactions(
                source.transactions.iter_all(), source.paths[0]
            )
        )
    )
    category_file.rewrite(counters[1].through(source.categories.list_all()))
    budget_file.rewrite(counters[2].through(source.budgets.list_all()))
    rule_file.rewrite(counters[3].through(source.recurring.list_all()))
    transactions, categories, budgets, rules = (
        counter.count for counter in counters
    )
    return transactions, categories, budgets, rules


def _verify(staged: Ledger, expected: tuple[int, int, int, int]) -> None:
    """Read the staged ledger back through the validating repositories."""
    found = (
        sum(1 for _ in staged.transactions.iter_all()),
        len(staged.categories.list_all()),
        len(staged.budgets.list_all()),
        len(staged.recurring.list_all()),
    )
    if found != expected:  # pragma: no cover - defensive
        raise StorageError(
            f"Converted ledger check failed: wrote {expected}, read "
            f"{found}.",
            "Nothing was replaced; please report this problem.",
        )


def _publish(staged: Ledger, target: Ledger, backup_dir: Path | None) -> None:
    """Move the staged files over the target files."""
    try:
        target.directory.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise _storage_error(f"create {target.directory}", error) from None
    replaced = 0
    for staged_path, final_path in zip(staged.paths, target.paths):
        try:
            if final_path.exists():
                shutil.copymode(final_path, staged_path)
            os.replace(staged_path, final_path)
        except OSError as error:
            if replaced == 0:
                raise _storage_error(f"replace {final_path}",
                                     error) from None
            restore = (
                f"restore the files from {backup_dir}"
                if backup_dir is not None
                else f"remove the {target.storage_format.value} files "
                "and run convert again"
            )
            raise StorageError(
                f"Conversion stopped after replacing {replaced} of "
                f"{len(target.paths)} files: {error.strerror or error}.",
                f"Fix the cause, then {restore}.",
            ) from None
        replaced += 1
