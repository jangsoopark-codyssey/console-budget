"""File-backed repositories shared by every :class:`RecordFormat`.

Business rules about ordering, uniqueness and safe rewriting live here
once; the format only parses and serializes rows.
"""

from collections.abc import Callable, Iterable, Iterator
import contextlib
import heapq
from pathlib import Path
from typing import Generic, TextIO, TypeVar

from budget_app.errors import (
    ConflictError,
    IdCollisionError,
    NotFoundError,
    StorageError,
    ValidationError,
)
from budget_app.models import Budget, Category, RecurringRule, Transaction
from budget_app.storage import schema as schemas
from budget_app.storage.atomic import atomic_write
from budget_app.storage.base import (
    BudgetRepository,
    CategoryRepository,
    RawRecord,
    RecordFormat,
    RecordSchema,
    RecurringRepository,
    TransactionRepository,
)

T = TypeVar("T")

_ORDER_HINT = (
    "Transactions must be stored latest first by (date, id) with unique "
    "IDs. Repair the file or restore it from a backup."
)


class RecordFile(Generic[T]):
    """One persistent file: path, schema, format and model codec."""

    def __init__(
        self,
        path: Path,
        schema: RecordSchema,
        record_format: RecordFormat,
        encode: Callable[[T], RawRecord],
        decode: Callable[[RawRecord], T],
    ) -> None:
        self.path = path
        self.schema = schema
        self.format = record_format
        self._encode = encode
        self._decode = decode

    def initialize(self) -> None:
        """Create the file if missing; never truncate existing data."""
        if self.path.exists():
            self.format.check_existing(self.path, self.schema)
            return
        content = self.format.empty_content(self.schema)
        atomic_write(self.path, lambda handle: handle.write(content))

    def iter_models(self) -> Iterator[tuple[int, T]]:
        """Lazily yield ``(line, model)``; invalid records fail."""
        for number, record in self.format.read(self.path, self.schema):
            try:
                model = self._decode(record)
            except ValidationError as error:
                raise StorageError(
                    f"{self.path}:{number}: invalid stored record: "
                    f"{error.message}",
                    "Repair the record or restore the file from a backup.",
                ) from None
            yield number, model

    def rewrite(self, models: Iterable[T]) -> None:
        """Atomically replace the file with ``models`` (consumed lazily)."""

        def write(handle: TextIO) -> None:
            records = (self._encode(model) for model in models)
            self.format.write(handle, self.schema, records)

        atomic_write(self.path, write)


class FileTransactionRepository(TransactionRepository):
    """Transactions kept in descending (date, id) order on disk."""

    def __init__(self, records: RecordFile[Transaction]) -> None:
        self._file = records

    def iter_all(self) -> Iterator[Transaction]:
        previous: tuple[str, str] | None = None
        for number, transaction in self._file.iter_models():
            key = transaction.sort_key
            if previous is not None and not key < previous:
                raise StorageError(
                    f"{self._file.path}:{number}: transaction "
                    f"{transaction.id} is out of order or duplicated.",
                    _ORDER_HINT,
                )
            previous = key
            yield transaction

    def get(self, transaction_id: str) -> Transaction | None:
        for transaction in self.iter_all():
            if transaction.id == transaction_id:
                return transaction
        return None

    def add(self, transaction: Transaction) -> None:
        self._merge_rewrite([transaction], frozenset())

    def add_many(self, transactions: Iterable[Transaction]) -> int:
        return self._merge_rewrite(transactions, frozenset())

    def replace(self, transaction: Transaction) -> None:
        self._merge_rewrite([transaction], frozenset({transaction.id}))

    def delete(self, transaction_id: str) -> None:
        self._merge_rewrite([], frozenset({transaction_id}))

    def _merge_rewrite(
        self,
        inserts: Iterable[Transaction],
        removals: frozenset[str],
    ) -> int:
        """Stream existing records, drop ``removals`` and merge
        ``inserts`` in order; commit only if every removal was found.

        ``inserts`` is a bounded batch sorted in memory. The existing
        ledger is streamed; only its IDs are kept to detect duplicates.
        """
        staged = sorted(inserts, key=lambda t: t.sort_key, reverse=True)
        staged_ids = {transaction.id for transaction in staged}
        if len(staged_ids) != len(staged):
            raise IdCollisionError(
                "The new transactions contain a duplicated ID.",
                "Retry the operation; IDs are generated automatically.",
            )
        found: set[str] = set()
        seen: set[str] = set()
        path = self._file.path

        def existing() -> Iterator[Transaction]:
            for transaction in self.iter_all():
                if transaction.id in seen:
                    raise StorageError(
                        f"{path}: duplicated transaction ID "
                        f"{transaction.id}.",
                        _ORDER_HINT,
                    )
                seen.add(transaction.id)
                if transaction.id in removals:
                    found.add(transaction.id)
                    continue
                if transaction.id in staged_ids:
                    raise IdCollisionError(
                        f"Transaction ID {transaction.id} already exists.",
                        "Retry the operation; a fresh ID will be used.",
                    )
                yield transaction

        def merged() -> Iterator[Transaction]:
            with contextlib.closing(existing()) as stream:
                yield from heapq.merge(
                    stream,
                    staged,
                    key=lambda t: t.sort_key,
                    reverse=True,
                )
            missing = removals - found
            if missing:
                raise NotFoundError(
                    f"Transaction not found: {', '.join(sorted(missing))}.",
                    "Check the ID with the list or search command.",
                )

        self._file.rewrite(merged())
        return len(staged)


class FileCategoryRepository(CategoryRepository):
    """Small registry, loaded whole and rewritten atomically."""

    def __init__(self, records: RecordFile[Category]) -> None:
        self._file = records

    def list_all(self) -> list[Category]:
        categories: list[Category] = []
        names: set[str] = set()
        for number, category in self._file.iter_models():
            if category.name in names:
                raise StorageError(
                    f"{self._file.path}:{number}: duplicated category "
                    f"{category.name!r}.",
                    "Remove the duplicate line or restore from a backup.",
                )
            names.add(category.name)
            categories.append(category)
        return categories

    def exists(self, name: str) -> bool:
        return any(category.name == name for category in self.list_all())

    def add(self, category: Category) -> None:
        categories = self.list_all()
        if any(item.name == category.name for item in categories):
            raise ConflictError(
                f"Category {category.name!r} already exists.",
                "Use the existing category or choose another name.",
            )
        categories.append(category)
        self._file.rewrite(categories)

    def remove(self, name: str) -> None:
        categories = self.list_all()
        remaining = [item for item in categories if item.name != name]
        if len(remaining) == len(categories):
            raise NotFoundError(
                f"Category {name!r} does not exist.",
                "Run 'category list' to see registered names.",
            )
        self._file.rewrite(remaining)


class FileBudgetRepository(BudgetRepository):
    """Monthly budgets, unique by month, stored sorted by month."""

    def __init__(self, records: RecordFile[Budget]) -> None:
        self._file = records

    def list_all(self) -> list[Budget]:
        budgets: dict[str, Budget] = {}
        for number, budget in self._file.iter_models():
            if budget.month in budgets:
                raise StorageError(
                    f"{self._file.path}:{number}: duplicated budget month "
                    f"{budget.month}.",
                    "Remove the duplicate line or restore from a backup.",
                )
            budgets[budget.month] = budget
        return [budgets[month] for month in sorted(budgets)]

    def get(self, month: str) -> Budget | None:
        for budget in self.list_all():
            if budget.month == month:
                return budget
        return None

    def set(self, budget: Budget) -> None:
        budgets = {item.month: item for item in self.list_all()}
        budgets[budget.month] = budget
        self._file.rewrite(budgets[month] for month in sorted(budgets))


class FileRecurringRepository(RecurringRepository):
    """Small rule registry, loaded whole and rewritten atomically."""

    def __init__(self, records: RecordFile[RecurringRule]) -> None:
        self._file = records

    def list_all(self) -> list[RecurringRule]:
        rules: list[RecurringRule] = []
        ids: set[str] = set()
        for number, rule in self._file.iter_models():
            if rule.id in ids:
                raise StorageError(
                    f"{self._file.path}:{number}: duplicated rule ID "
                    f"{rule.id}.",
                    "Remove the duplicate line or restore from a backup.",
                )
            ids.add(rule.id)
            rules.append(rule)
        return rules

    def add(self, rule: RecurringRule) -> None:
        rules = self.list_all()
        if any(item.id == rule.id for item in rules):
            raise IdCollisionError(
                f"Recurring rule ID {rule.id} already exists.",
                "Retry; a fresh ID will be generated.",
            )
        rules.append(rule)
        self._file.rewrite(rules)

    def remove(self, rule_id: str) -> RecurringRule:
        rules = self.list_all()
        for rule in rules:
            if rule.id == rule_id:
                self._file.rewrite(item for item in rules if item is not rule)
                return rule
        raise NotFoundError(
            f"Recurring rule {rule_id} does not exist.",
            "Run 'recurring list' to see rule IDs.",
        )


def transaction_file(
    path: Path, record_format: RecordFormat
) -> RecordFile[Transaction]:
    """Build the record file for transactions."""
    return RecordFile(
        path,
        schemas.TRANSACTIONS,
        record_format,
        schemas.encode_transaction,
        schemas.decode_transaction,
    )


def category_file(
    path: Path, record_format: RecordFormat
) -> RecordFile[Category]:
    """Build the record file for categories."""
    return RecordFile(
        path,
        schemas.CATEGORIES,
        record_format,
        schemas.encode_category,
        schemas.decode_category,
    )


def budget_file(path: Path, record_format: RecordFormat) -> RecordFile[Budget]:
    """Build the record file for budgets."""
    return RecordFile(
        path,
        schemas.BUDGETS,
        record_format,
        schemas.encode_budget,
        schemas.decode_budget,
    )


def recurring_file(
    path: Path, record_format: RecordFormat
) -> RecordFile[RecurringRule]:
    """Build the record file for recurring rules."""
    return RecordFile(
        path,
        schemas.RECURRING,
        record_format,
        schemas.encode_rule,
        schemas.decode_rule,
    )
