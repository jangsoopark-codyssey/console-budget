"""Domain records.

Records are immutable dataclasses. Construct them from untrusted input
through :mod:`budget_app.validation`; the models themselves only define
shape and ordering.
"""

from dataclasses import dataclass, field
import datetime
from enum import Enum


class TransactionType(str, Enum):
    """Direction of money flow."""

    INCOME = "income"
    EXPENSE = "expense"


@dataclass(frozen=True)
class Transaction:
    """One ledger entry; ``amount`` is a positive integer in KRW."""

    id: str
    date: datetime.date
    type: TransactionType
    category: str
    amount: int
    memo: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)

    @property
    def sort_key(self) -> tuple[str, str]:
        """Return the (date, id) key; ledgers store it descending."""
        return (self.date.isoformat(), self.id)


@dataclass(frozen=True)
class Category:
    """A registered category name (exact, case-sensitive identity)."""

    name: str


@dataclass(frozen=True)
class Budget:
    """A monthly spending budget; ``month`` is canonical YYYY-MM."""

    month: str
    amount: int


@dataclass(frozen=True)
class RecurringRule:
    """A monthly transaction template (bonus).

    ``day`` is 1-31 and is clamped to the last day of shorter months.
    """

    id: str
    type: TransactionType
    category: str
    amount: int
    day: int
    memo: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class SearchCriteria:
    """Validated search filters combined with AND; None means any.

    Date bounds are inclusive. ``keyword`` must already be casefolded
    and is matched as a memo substring; ``tag`` must match one tag
    exactly; category and type are exact matches.
    """

    date_from: datetime.date | None = None
    date_to: datetime.date | None = None
    category: str | None = None
    type: TransactionType | None = None
    keyword: str | None = None
    tag: str | None = None

    def matches(self, transaction: Transaction) -> bool:
        """Return True if ``transaction`` satisfies every filter."""
        if self.date_from is not None and transaction.date < self.date_from:
            return False
        if self.date_to is not None and transaction.date > self.date_to:
            return False
        if self.category is not None and (
            transaction.category != self.category
        ):
            return False
        if self.type is not None and transaction.type is not self.type:
            return False
        if self.keyword is not None and (
            self.keyword not in transaction.memo.casefold()
        ):
            return False
        return self.tag is None or self.tag in transaction.tags

    def is_past_range(self, transaction: Transaction) -> bool:
        """True when a latest-first scan can stop: the record (and all
        later ones) is older than ``date_from``."""
        return self.date_from is not None and (
            transaction.date < self.date_from
        )


@dataclass(frozen=True)
class CategoryTotal:
    """Expense total of one category within a summary."""

    category: str
    amount: int


@dataclass(frozen=True)
class MonthlySummary:
    """Aggregates for one month; amounts are integer KRW."""

    month: str
    income: int
    expense: int
    transaction_count: int
    top_expenses: tuple[CategoryTotal, ...]
    budget: Budget | None

    @property
    def balance(self) -> int:
        """Income minus expense (may be negative)."""
        return self.income - self.expense

    @property
    def is_empty(self) -> bool:
        """True when no transaction falls in the month."""
        return self.transaction_count == 0

    @property
    def budget_usage_percent(self) -> float | None:
        """Expense as a percentage of the budget, or None."""
        if self.budget is None:
            return None
        return self.expense * 100 / self.budget.amount

    @property
    def budget_remaining(self) -> int | None:
        """Budget minus expense (negative when exceeded), or None."""
        if self.budget is None:
            return None
        return self.budget.amount - self.expense

    @property
    def over_budget(self) -> bool:
        """True only when expense strictly exceeds the budget."""
        return self.budget is not None and self.expense > self.budget.amount
