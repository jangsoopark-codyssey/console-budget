"""Storage contracts shared by every backend.

Two layers are defined here:

* Repository interfaces used by services. They speak only in domain
  models and never expose file rows.
* :class:`RecordFormat`, the serializer contract implemented once per
  file format (JSONL, CSV). The generic file repositories in
  :mod:`budget_app.storage.repository` combine a format with a schema,
  so ordering, uniqueness and rewrite rules exist exactly once.
"""

from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TextIO

from budget_app.models import Budget, Category, RecurringRule, Transaction

FieldKind = Literal["str", "int", "tags"]
RawRecord = dict[str, object]
"""Plain mapping using str, int and list[str] values only."""


@dataclass(frozen=True)
class RecordSchema:
    """Ordered field layout of one persistent file."""

    stem: str
    fields: tuple[tuple[str, FieldKind], ...]

    @property
    def field_names(self) -> tuple[str, ...]:
        """Return the field names in storage order."""
        return tuple(name for name, _ in self.fields)


class RecordFormat(ABC):
    """Serializer for one on-disk format."""

    extension: str

    @abstractmethod
    def empty_content(self, schema: RecordSchema) -> str:
        """Return the text of a valid file holding zero records."""

    @abstractmethod
    def check_existing(self, path: Path, schema: RecordSchema) -> None:
        """Raise StorageError if an existing file has a bad header."""

    @abstractmethod
    def read(
        self, path: Path, schema: RecordSchema
    ) -> Iterator[tuple[int, RawRecord]]:
        """Lazily yield ``(line_number, record)`` pairs from ``path``.

        Structural problems (syntax, header, field set, value types)
        raise StorageError naming the file and line.
        """

    @abstractmethod
    def write(
        self,
        handle: TextIO,
        schema: RecordSchema,
        records: Iterable[RawRecord],
    ) -> None:
        """Serialize ``records`` (consumed lazily) to ``handle``."""


class TransactionRepository(ABC):
    """Transactions stored in descending (date, id) order."""

    @abstractmethod
    def iter_all(self) -> Iterator[Transaction]:
        """Lazily yield every transaction, latest first."""

    @abstractmethod
    def get(self, transaction_id: str) -> Transaction | None:
        """Return the transaction with this ID, or None."""

    @abstractmethod
    def add(self, transaction: Transaction) -> None:
        """Insert a new transaction; its ID must be unused."""

    @abstractmethod
    def add_many(self, transactions: Iterable[Transaction]) -> int:
        """Insert a bounded batch all-or-nothing; return the count."""

    @abstractmethod
    def replace(self, transaction: Transaction) -> None:
        """Replace the stored record that has the same ID."""

    @abstractmethod
    def delete(self, transaction_id: str) -> None:
        """Delete an existing transaction by ID."""


class CategoryRepository(ABC):
    """Registered category names in registration order."""

    @abstractmethod
    def list_all(self) -> list[Category]:
        """Return all categories."""

    @abstractmethod
    def exists(self, name: str) -> bool:
        """Return True if ``name`` is registered (exact match)."""

    @abstractmethod
    def add(self, category: Category) -> None:
        """Register a new category; duplicates are rejected."""

    @abstractmethod
    def remove(self, name: str) -> None:
        """Remove an existing category (reference checks are the
        service's responsibility)."""


class BudgetRepository(ABC):
    """Monthly budgets, unique by month."""

    @abstractmethod
    def list_all(self) -> list[Budget]:
        """Return all budgets sorted by month."""

    @abstractmethod
    def get(self, month: str) -> Budget | None:
        """Return the budget for ``month`` or None."""

    @abstractmethod
    def set(self, budget: Budget) -> None:
        """Create or replace the budget for ``budget.month``."""


class RecurringRepository(ABC):
    """Monthly recurring rules (bonus), unique by ID."""

    @abstractmethod
    def list_all(self) -> list[RecurringRule]:
        """Return all rules in registration order."""

    @abstractmethod
    def add(self, rule: RecurringRule) -> None:
        """Register a rule; its ID must be unused."""

    @abstractmethod
    def remove(self, rule_id: str) -> RecurringRule:
        """Remove and return an existing rule."""
