"""Storage composition root: select one backend and open its ledger.

Each format is an independent ledger under ``<data-dir>/<format>/``;
selecting one never reads or converts the other.
"""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from budget_app.errors import StorageError, ValidationError
from budget_app.storage.base import (
    BudgetRepository,
    CategoryRepository,
    RecordFormat,
    RecurringRepository,
    TransactionRepository,
)
from budget_app.storage.csv_format import CsvFormat
from budget_app.storage.jsonl_format import JsonlFormat
from budget_app.storage.repository import (
    FileBudgetRepository,
    FileCategoryRepository,
    FileRecurringRepository,
    FileTransactionRepository,
    RecordFile,
    budget_file,
    category_file,
    recurring_file,
    transaction_file,
)

__all__ = [
    "Ledger",
    "StorageFormat",
    "default_data_dir",
    "open_ledger",
]


class StorageFormat(str, Enum):
    """Selectable persistence backends."""

    JSONL = "jsonl"
    CSV = "csv"


DEFAULT_FORMAT = StorageFormat.JSONL


def default_data_dir(anchor: Path | None = None) -> Path:
    """Return the default base data directory regardless of cwd.

    A source checkout or editable install (the package lives under
    ``<root>/src/budget_app`` next to ``<root>/pyproject.toml``) keeps
    ``<root>/database``. An installed package must not write into
    site-packages, so it uses ``~/.console-budget/database`` instead.
    ``anchor`` is this module's path and exists for tests.
    """
    module = (anchor or Path(__file__)).resolve()
    root = module.parents[3]
    if (root / "pyproject.toml").is_file() and module.parents[2] == (
        root / "src"
    ):
        return root / "database"
    return Path.home() / ".console-budget" / "database"


def _format_for(storage_format: StorageFormat) -> RecordFormat:
    if storage_format is StorageFormat.CSV:
        return CsvFormat()
    return JsonlFormat()


@dataclass(frozen=True)
class Ledger:
    """Repositories of one backend inside one data directory."""

    storage_format: StorageFormat
    directory: Path
    transactions: TransactionRepository
    categories: CategoryRepository
    budgets: BudgetRepository
    recurring: RecurringRepository
    files: tuple[RecordFile, ...]

    @property
    def paths(self) -> tuple[Path, ...]:
        """Return the persistent file paths of this ledger."""
        return tuple(record_file.path for record_file in self.files)

    def initialize(self) -> None:
        """Create the backend directory and any missing files.

        Existing files are never truncated; CSV headers are checked.
        """
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise StorageError(
                f"Cannot create data directory {self.directory}: "
                f"{error.strerror or error}.",
                "Choose a writable location with --data-dir.",
            ) from None
        if not self.directory.is_dir():
            raise StorageError(
                f"{self.directory} is not a directory.",
                "Choose another location with --data-dir.",
            )
        for record_file in self.files:
            record_file.initialize()


def open_ledger(
    data_dir: Path, storage_format: StorageFormat | str
) -> Ledger:
    """Build (without touching disk) the ledger for one backend."""
    try:
        selected = StorageFormat(storage_format)
    except ValueError:
        raise ValidationError(
            f"Unknown storage format: {storage_format!r}.",
            "Use --format jsonl or --format csv.",
        ) from None
    record_format = _format_for(selected)
    directory = Path(data_dir) / selected.value
    extension = record_format.extension
    transactions = transaction_file(
        directory / f"transactions.{extension}", record_format
    )
    categories = category_file(
        directory / f"categories.{extension}", record_format
    )
    budgets = budget_file(directory / f"budgets.{extension}", record_format)
    recurring = recurring_file(
        directory / f"recurring.{extension}", record_format
    )
    return Ledger(
        storage_format=selected,
        directory=directory,
        transactions=FileTransactionRepository(transactions),
        categories=FileCategoryRepository(categories),
        budgets=FileBudgetRepository(budgets),
        recurring=FileRecurringRepository(recurring),
        files=(transactions, categories, budgets, recurring),
    )
