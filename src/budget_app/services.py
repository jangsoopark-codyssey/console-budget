"""Use cases shared by every backend.

Services enforce cross-record rules (registered categories, categories
in use) on top of the repository contracts. They never prompt, print or
parse files.
"""

from collections import Counter
from collections.abc import Iterator
import dataclasses
import datetime
import itertools
from pathlib import Path
import uuid

from budget_app.errors import (
    ConflictError,
    IdCollisionError,
    NotFoundError,
    ValidationError,
)
from budget_app import interchange
from budget_app.models import (
    Budget,
    Category,
    CategoryTotal,
    MonthlySummary,
    RecurringRule,
    SearchCriteria,
    Transaction,
    TransactionType,
)
from budget_app.storage import Ledger, StorageFormat, open_ledger
from budget_app.storage.backup import create_backup
from budget_app.storage.convert import ConversionResult, convert_ledger
from budget_app.validation import (
    build_budget,
    build_category,
    build_criteria,
    build_recurring_rule,
    build_transaction,
    month_bounds,
    new_transaction_id,
    occurrence_date,
    parse_amount,
    parse_category_name,
    parse_date,
    parse_memo,
    parse_month,
    parse_tags,
    parse_transaction_id,
    parse_type,
)

DEFAULT_LIST_LIMIT = 20
DEFAULT_TOP = 5
_ID_ATTEMPTS = 3
_MAX_REPORTED_ERRORS = 20
RECURRING_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "consol-budget:recurring")


def occurrence_id(rule_id: str, month: str) -> str:
    """Deterministic transaction ID of a rule's occurrence in a month."""
    return str(uuid.uuid5(RECURRING_NAMESPACE, f"{rule_id}/{month}"))


class BudgetService:
    """Application operations on one opened ledger."""

    def __init__(self, ledger: Ledger) -> None:
        self._ledger = ledger

    # -- categories -----------------------------------------------------

    def list_categories(self) -> list[Category]:
        """Return registered categories in registration order."""
        return self._ledger.categories.list_all()

    def category_exists(self, name: str) -> bool:
        """Return True if the trimmed ``name`` is registered."""
        return self._ledger.categories.exists(parse_category_name(name))

    def add_category(self, name: object) -> Category:
        """Register a new category; duplicates raise ConflictError."""
        category = build_category(name)
        self._ledger.categories.add(category)
        return category

    def remove_category(self, name: object) -> Category:
        """Remove a category that no transaction refers to."""
        category = build_category(name)
        if not self._ledger.categories.exists(category.name):
            raise NotFoundError(
                f"Category {category.name!r} does not exist.",
                "Run 'category list' to see registered names.",
            )
        if self._category_in_use(category.name):
            raise ConflictError(
                f"Category {category.name!r} is used by transactions.",
                "Update or delete those transactions first "
                "(find them with 'search --category').",
            )
        if any(rule.category == category.name
               for rule in self._ledger.recurring.list_all()):
            raise ConflictError(
                f"Category {category.name!r} is used by recurring rules.",
                "Remove those rules first ('recurring list' / "
                "'recurring remove --id').",
            )
        self._ledger.categories.remove(category.name)
        return category

    def _category_in_use(self, name: str) -> bool:
        return any(
            transaction.category == name
            for transaction in self._ledger.transactions.iter_all()
        )

    def require_category(self, name: str) -> None:
        """Raise ValidationError unless ``name`` is registered."""
        if not self._ledger.categories.exists(name):
            raise ValidationError(
                f"Category {name!r} is not registered.",
                "Register it first with 'category add', or check "
                "'category list' (names are case-sensitive).",
            )

    # -- transactions ---------------------------------------------------

    def add_transaction(
        self,
        *,
        date: object,
        type: object,
        category: object,
        amount: object,
        memo: object = "",
        tags: object = "",
    ) -> Transaction:
        """Validate, assign a fresh ID and persist a transaction."""
        for attempt in range(_ID_ATTEMPTS):
            transaction = build_transaction(
                id=new_transaction_id(),
                date=date,
                type=type,
                category=category,
                amount=amount,
                memo=memo,
                tags=tags,
            )
            if attempt == 0:
                self.require_category(transaction.category)
            try:
                self._ledger.transactions.add(transaction)
            except IdCollisionError:
                if attempt == _ID_ATTEMPTS - 1:
                    raise
                continue
            return transaction
        raise AssertionError("unreachable")  # pragma: no cover

    def list_transactions(
        self, limit: int = DEFAULT_LIST_LIMIT
    ) -> Iterator[Transaction]:
        """Lazily yield at most ``limit`` latest transactions."""
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValidationError(
                f"Invalid limit: {limit!r}.", "Use a positive integer."
            )
        return itertools.islice(self._ledger.transactions.iter_all(), limit)

    def search(self, criteria: SearchCriteria) -> Iterator[Transaction]:
        """Lazily yield matching transactions, latest first.

        The scan stops as soon as records are older than
        ``criteria.date_from`` because the ledger is date-descending.
        """
        for transaction in self._ledger.transactions.iter_all():
            if criteria.is_past_range(transaction):
                return
            if criteria.matches(transaction):
                yield transaction

    def get_transaction(self, transaction_id: object) -> Transaction:
        """Return an existing transaction or raise NotFoundError."""
        identifier = parse_transaction_id(transaction_id)
        transaction = self._ledger.transactions.get(identifier)
        if transaction is None:
            raise NotFoundError(
                f"Transaction {identifier} does not exist.",
                "Check the ID with the list or search command.",
            )
        return transaction

    def update_transaction(
        self,
        transaction_id: object,
        *,
        date: object = None,
        type: object = None,
        category: object = None,
        amount: object = None,
        memo: object = None,
        tags: object = None,
    ) -> Transaction:
        """Change the given fields (None = keep) and keep the ID.

        An empty memo or tags value clears the field.
        """
        changes: dict[str, object] = {}
        if date is not None:
            changes["date"] = parse_date(date)
        if type is not None:
            changes["type"] = parse_type(type)
        if category is not None:
            changes["category"] = parse_category_name(category)
        if amount is not None:
            changes["amount"] = parse_amount(amount)
        if memo is not None:
            changes["memo"] = parse_memo(memo)
        if tags is not None:
            changes["tags"] = parse_tags(tags)
        if not changes:
            raise ValidationError(
                "No changes were given.",
                "Pass at least one of --date, --type, --category, "
                "--amount, --memo or --tags.",
            )
        if "category" in changes:
            self.require_category(str(changes["category"]))
        current = self.get_transaction(transaction_id)
        updated = dataclasses.replace(current, **changes)  # type: ignore
        self._ledger.transactions.replace(updated)
        return updated

    def delete_transaction(self, transaction_id: object) -> Transaction:
        """Delete an existing transaction and return what was removed."""
        current = self.get_transaction(transaction_id)
        self._ledger.transactions.delete(current.id)
        return current

    # -- budgets and summary --------------------------------------------

    def set_budget(self, month: object, amount: object) -> Budget:
        """Create or replace the budget of a month."""
        budget = build_budget(month, amount)
        self._ledger.budgets.set(budget)
        return budget

    def get_budget(self, month: object) -> Budget | None:
        """Return the budget of a month, or None if unset."""
        return self._ledger.budgets.get(parse_month(month))

    def monthly_summary(
        self, month: object, top: int = DEFAULT_TOP
    ) -> MonthlySummary:
        """Stream the ledger once and aggregate one month.

        Only running totals and a category-to-total mapping are kept.
        Newer months are skipped and the scan stops at the first older
        record. Top expenses sort by total descending, then name.
        """
        canonical = parse_month(month)
        if isinstance(top, bool) or not isinstance(top, int) or top < 1:
            raise ValidationError(
                f"Invalid top count: {top!r}.", "Use a positive integer."
            )
        first, last = month_bounds(canonical)
        income = expense = count = 0
        by_category: Counter[str] = Counter()
        for transaction in self._ledger.transactions.iter_all():
            if transaction.date > last:
                continue
            if transaction.date < first:
                break
            count += 1
            if transaction.type is TransactionType.INCOME:
                income += transaction.amount
            else:
                expense += transaction.amount
                by_category[transaction.category] += transaction.amount
        ranked = sorted(
            by_category.items(), key=lambda item: (-item[1], item[0])
        )
        return MonthlySummary(
            month=canonical,
            income=income,
            expense=expense,
            transaction_count=count,
            top_expenses=tuple(
                CategoryTotal(name, total) for name, total in ranked[:top]
            ),
            budget=self._ledger.budgets.get(canonical),
        )

    # -- interchange ----------------------------------------------------

    def import_csv(self, path: Path) -> int:
        """Validate every row, then add all of them in one atomic
        rewrite. Any invalid row aborts the import with a row-numbered
        report and no change. Returns the number imported."""
        rows = interchange.read_import_rows(path)
        registered = {c.name for c in self._ledger.categories.list_all()}
        staged: list[Transaction] = []
        errors: list[str] = []
        for row in rows:
            if row.error is not None:
                errors.append(f"line {row.line}: {row.error}")
                continue
            try:
                transaction = build_transaction(
                    id=new_transaction_id(), **row.values
                )
            except ValidationError as error:
                errors.append(f"line {row.line}: {error.message}")
                continue
            if transaction.category not in registered:
                errors.append(
                    f"line {row.line}: category "
                    f"{transaction.category!r} is not registered"
                )
                continue
            staged.append(transaction)
        if errors:
            shown = errors[:_MAX_REPORTED_ERRORS]
            more = len(errors) - len(shown)
            details = "\n  ".join(shown)
            if more:
                details += f"\n  ... and {more} more"
            raise ValidationError(
                f"Import rejected: {len(errors)} invalid row(s) in "
                f"{path}; nothing was imported.\n  {details}",
                "Fix the listed rows (register missing categories with "
                "'category add') and import the file again.",
            )
        for attempt in range(_ID_ATTEMPTS):
            try:
                return self._ledger.transactions.add_many(staged)
            except IdCollisionError:
                if attempt == _ID_ATTEMPTS - 1:
                    raise
                staged = [
                    dataclasses.replace(t, id=new_transaction_id())
                    for t in staged
                ]
        raise AssertionError("unreachable")  # pragma: no cover

    def protected_paths(self) -> list[Path]:
        """Ledger files of every backend under this data directory."""
        base = self._ledger.directory.parent
        paths: list[Path] = []
        for storage_format in StorageFormat:
            paths.extend(open_ledger(base, storage_format).paths)
        return paths

    def export_csv(
        self, path: Path, date_from: datetime.date, date_to: datetime.date
    ) -> int:
        """Stream transactions within inclusive bounds to a new CSV."""
        target = interchange.check_export_target(
            path, self.protected_paths()
        )
        criteria = build_criteria(date_from=date_from, date_to=date_to)
        return interchange.write_export(target, self.search(criteria))

    # -- format conversion ----------------------------------------------

    def convert(
        self,
        target_format: StorageFormat | str,
        *,
        overwrite: bool = False,
        now: datetime.datetime | None = None,
    ) -> ConversionResult:
        """Copy the whole ledger into the other storage format.

        IDs are preserved. The target ledger must be empty unless
        ``overwrite`` is set; then it is backed up before replacement.
        """
        return convert_ledger(
            self._ledger, target_format, overwrite=overwrite, now=now
        )

    # -- bonus: backup ---------------------------------------------------

    def backup(self, now: datetime.datetime | None = None) -> Path:
        """Snapshot the active backend; return the snapshot directory."""
        return create_backup(self._ledger, now)

    # -- bonus: recurring rules -----------------------------------------

    def add_recurring(
        self,
        *,
        type: object,
        category: object,
        amount: object,
        day: object,
        memo: object = "",
        tags: object = "",
    ) -> RecurringRule:
        """Register a monthly rule for a registered category."""
        for attempt in range(_ID_ATTEMPTS):
            rule = build_recurring_rule(
                id=new_transaction_id(), type=type, category=category,
                amount=amount, day=day, memo=memo, tags=tags,
            )
            if attempt == 0:
                self.require_category(rule.category)
            try:
                self._ledger.recurring.add(rule)
            except IdCollisionError:
                if attempt == _ID_ATTEMPTS - 1:
                    raise
                continue
            return rule
        raise AssertionError("unreachable")  # pragma: no cover

    def list_recurring(self) -> list[RecurringRule]:
        """Return registered rules."""
        return self._ledger.recurring.list_all()

    def remove_recurring(self, rule_id: object) -> RecurringRule:
        """Remove a rule; already generated transactions are kept."""
        return self._ledger.recurring.remove(parse_transaction_id(rule_id))

    def generate_recurring(self, month: object) -> tuple[int, int]:
        """Create each rule's occurrence for ``month`` if missing.

        Occurrence IDs derive from (rule ID, month), so re-running is
        idempotent while a deleted occurrence can be regenerated. All
        new occurrences are committed in one atomic rewrite. Returns
        (created, already existing).
        """
        canonical = parse_month(month)
        candidates: dict[str, Transaction] = {}
        for rule in self._ledger.recurring.list_all():
            self.require_category(rule.category)
            identifier = occurrence_id(rule.id, canonical)
            candidates[identifier] = Transaction(
                id=identifier,
                date=occurrence_date(canonical, rule.day),
                type=rule.type,
                category=rule.category,
                amount=rule.amount,
                memo=rule.memo,
                tags=rule.tags,
            )
        if not candidates:
            return 0, 0
        existing = {
            transaction.id
            for transaction in self._ledger.transactions.iter_all()
            if transaction.id in candidates
        }
        new = [t for key, t in candidates.items() if key not in existing]
        if new:
            self._ledger.transactions.add_many(new)
        return len(new), len(existing)
