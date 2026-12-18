"""Service-layer tests run against both storage backends."""

from collections.abc import Iterator
from pathlib import Path
import tempfile
from typing import Any
import unittest
from unittest import mock

from budget_app import services
from budget_app.storage import atomic
from budget_app.errors import (
    ConflictError,
    IdCollisionError,
    NotFoundError,
    StorageError,
    ValidationError,
)
from budget_app.models import Transaction, TransactionType
from budget_app.services import BudgetService
from budget_app.storage import StorageFormat, open_ledger
from budget_app.validation import build_criteria


class ServiceContract:
    FORMAT: StorageFormat
    assertEqual: Any
    assertRaises: Any
    assertTrue: Any
    assertFalse: Any
    assertIsNone: Any
    assertAlmostEqual: Any
    assertNotIn: Any
    subTest: Any
    addCleanup: Any

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ledger = open_ledger(Path(self._tmp.name), self.FORMAT)
        self.ledger.initialize()
        self.service = BudgetService(self.ledger)

    def snapshot(self) -> dict[str, bytes]:
        return {p.name: p.read_bytes() for p in self.ledger.paths}

    def add(self, date: str, category: str = "food", **extra: Any
            ) -> Transaction:
        fields: dict[str, Any] = {
            "type": "expense", "amount": "1000", "memo": "", "tags": "",
        }
        fields.update(extra)
        return self.service.add_transaction(
            date=date, category=category, **fields
        )

    # -- categories -----------------------------------------------------

    def test_category_lifecycle(self) -> None:
        self.assertEqual(self.service.list_categories(), [])
        self.assertEqual(self.service.add_category("  식비 ").name, "식비")
        self.service.add_category("food")
        self.assertTrue(self.service.category_exists(" food"))
        with self.assertRaises(ConflictError):
            self.service.add_category("food")
        with self.assertRaises(ValidationError):
            self.service.add_category("   ")
        self.service.remove_category("식비")
        self.assertEqual(
            [c.name for c in self.service.list_categories()], ["food"]
        )
        with self.assertRaises(NotFoundError):
            self.service.remove_category("식비")

    def test_remove_category_in_use_blocked(self) -> None:
        self.service.add_category("food")
        self.add("2026-12-01")
        before = self.snapshot()
        with self.assertRaises(ConflictError) as caught:
            self.service.remove_category("food")
        self.assertTrue(caught.exception.hint)
        self.assertEqual(self.snapshot(), before)

    def test_category_names_are_case_sensitive(self) -> None:
        self.service.add_category("Food")
        self.service.add_category("food")
        self.add("2026-12-01", category="food")
        self.service.remove_category("Food")
        self.assertEqual(
            [c.name for c in self.service.list_categories()], ["food"]
        )

    # -- transactions ---------------------------------------------------

    def test_add_transaction_validates_and_persists(self) -> None:
        self.service.add_category("food")
        added = self.add("2026-12-18", amount="15000", memo=" 점심 ",
                         tags="meal, lunch,meal")
        self.assertEqual(added.type, TransactionType.EXPENSE)
        self.assertEqual(added.tags, ("meal", "lunch"))
        self.assertEqual(added.memo, "점심")
        reopened = open_ledger(self.ledger.directory.parent, self.FORMAT)
        self.assertEqual(reopened.transactions.get(added.id), added)

    def test_add_requires_registered_category(self) -> None:
        self.service.add_category("food")
        before = self.snapshot()
        for category in ("Food", "unknown"):
            with self.assertRaises(ValidationError):
                self.add("2026-12-01", category=category)
        self.assertEqual(self.snapshot(), before)

    def test_add_rejects_invalid_fields_without_write(self) -> None:
        self.service.add_category("food")
        before = self.snapshot()
        for bad in ({"amount": "0"}, {"amount": "1.5"}, {"type": "x"},
                    {"date": "2026-02-29"}):
            with self.assertRaises(ValidationError):
                fields: dict[str, Any] = {"date": "2026-12-01"}
                fields.update(bad)
                self.add(**fields)
        self.assertEqual(self.snapshot(), before)

    def test_ids_are_unique_and_collision_retried(self) -> None:
        self.service.add_category("food")
        first = self.add("2026-12-01")
        with mock.patch.object(
            services, "new_transaction_id",
            side_effect=[first.id, "fresh-id"],
        ):
            second = self.add("2026-12-02")
        self.assertEqual(second.id, "fresh-id")
        with mock.patch.object(
            services, "new_transaction_id", return_value=first.id
        ):
            with self.assertRaises(IdCollisionError):
                self.add("2026-12-03")

    def test_list_latest_first_with_limit(self) -> None:
        self.service.add_category("food")
        for date in ("2026-12-05", "2026-12-20", "2026-11-30",
                     "2027-01-02"):
            self.add(date)
        dates = [t.date.isoformat()
                 for t in self.service.list_transactions(3)]
        self.assertEqual(dates, ["2027-01-02", "2026-12-20", "2026-12-05"])
        self.assertEqual(len(list(self.service.list_transactions())), 4)
        self.assertEqual(len(list(self.service.list_transactions(99))), 4)

    def test_list_reads_at_most_limit_records(self) -> None:
        self.service.add_category("food")
        for day in range(1, 11):
            self.add(f"2026-12-{day:02d}")
        consumed: list[str] = []
        original = self.ledger.transactions.iter_all

        def counting() -> Iterator[Transaction]:
            for transaction in original():
                consumed.append(transaction.id)
                yield transaction

        with mock.patch.object(
            self.ledger.transactions, "iter_all", counting
        ):
            shown = list(self.service.list_transactions(3))
        self.assertEqual(len(shown), 3)
        self.assertEqual(len(consumed), 3)

    def test_list_default_limit_is_20(self) -> None:
        self.service.add_category("food")
        batch = [
            services.build_transaction(
                id=f"t{n:02d}", date=f"2026-12-{n:02d}", type="expense",
                category="food", amount=1,
            )
            for n in range(1, 26)
        ]
        self.ledger.transactions.add_many(batch)
        shown = list(self.service.list_transactions())
        self.assertEqual(services.DEFAULT_LIST_LIMIT, 20)
        self.assertEqual(len(shown), 20)
        self.assertEqual(shown[0].id, "t25")

    def test_list_invalid_limit(self) -> None:
        for limit in (0, -1, True, "3"):
            with self.assertRaises(ValidationError):
                self.service.list_transactions(limit)  # type: ignore

    # -- search ---------------------------------------------------------

    def seed(self) -> dict[str, Transaction]:
        for name in ("food", "pay", "Food"):
            self.service.add_category(name)
        rows = {
            "lunch": self.add("2026-12-05", memo="점심 Lunch",
                              tags="meal,lunch", amount="15000"),
            "salary": self.add("2026-12-01", category="pay",
                               type="income", memo="월급"),
            "dinner": self.add("2026-12-31", memo="LUNCHBOX dinner",
                               tags="meal"),
            "nov": self.add("2026-11-30", memo="lunch", tags="meals"),
            "upper": self.add("2026-12-10", category="Food"),
        }
        return rows

    def found(self, **filters: Any) -> list[str]:
        criteria = build_criteria(**filters)
        return [t.id for t in self.service.search(criteria)]

    def test_search_filters(self) -> None:
        rows = self.seed()
        ids = {key: tx.id for key, tx in rows.items()}
        cases = [
            ({}, ["dinner", "upper", "lunch", "salary", "nov"]),
            ({"date_from": "2026-12-01", "date_to": "2026-12-05"},
             ["lunch", "salary"]),
            ({"date_from": "2026-12-31"}, ["dinner"]),
            ({"date_to": "2026-11-30"}, ["nov"]),
            ({"category": "food"}, ["dinner", "lunch", "nov"]),
            ({"category": "Food"}, ["upper"]),
            ({"type": "income"}, ["salary"]),
            ({"keyword": "LUNCH"}, ["dinner", "lunch", "nov"]),
            ({"keyword": "점심"}, ["lunch"]),
            ({"tag": "meal"}, ["dinner", "lunch"]),
            ({"tag": "mea"}, []),
            ({"keyword": "lunch", "tag": "meal",
              "date_to": "2026-12-30"}, ["lunch"]),
            ({"category": "unregistered"}, []),
        ]
        for filters, expected in cases:
            with self.subTest(filters=filters):
                self.assertEqual(self.found(**filters),
                                 [ids[key] for key in expected])

    def test_search_on_empty_ledger(self) -> None:
        self.assertEqual(self.found(keyword="x"), [])

    def append_corrupt(self) -> None:
        path = self.ledger.paths[0]
        with path.open("a", encoding="utf-8", newline="") as handle:
            handle.write("corrupt,line\n")

    def test_search_yields_before_end_of_file(self) -> None:
        rows = self.seed()
        self.append_corrupt()
        results = self.service.search(build_criteria(tag="meal"))
        self.assertEqual(next(results).id, rows["dinner"].id)
        with self.assertRaises(StorageError):
            list(results)

    def test_search_stops_after_from_bound(self) -> None:
        rows = self.seed()
        self.append_corrupt()  # Older than every bound: never read.
        self.assertEqual(self.found(date_from="2026-12-05"),
                         [rows["dinner"].id, rows["upper"].id,
                          rows["lunch"].id])

    # -- update / delete ------------------------------------------------

    def test_update_preserves_id_and_unspecified_fields(self) -> None:
        rows = self.seed()
        lunch = rows["lunch"]
        updated = self.service.update_transaction(lunch.id, amount="16000")
        self.assertEqual(updated.id, lunch.id)
        self.assertEqual(updated.amount, 16000)
        self.assertEqual((updated.date, updated.memo, updated.tags,
                          updated.category, updated.type),
                         (lunch.date, lunch.memo, lunch.tags,
                          lunch.category, lunch.type))
        reopened = open_ledger(self.ledger.directory.parent, self.FORMAT)
        self.assertEqual(reopened.transactions.get(lunch.id), updated)

    def test_update_all_fields_reorders_and_clears(self) -> None:
        rows = self.seed()
        target = rows["nov"]
        updated = self.service.update_transaction(
            target.id, date="2027-01-01", type="income", category="pay",
            amount="5", memo="", tags="",
        )
        self.assertEqual(updated.memo, "")
        self.assertEqual(updated.tags, ())
        listing = [t.id for t in self.service.list_transactions()]
        self.assertEqual(listing[0], target.id)
        self.assertEqual(len(listing), 5)

    def test_update_errors_leave_bytes(self) -> None:
        rows = self.seed()
        before = self.snapshot()
        target = rows["lunch"].id
        for call, error in (
            (lambda: self.service.update_transaction(target),
             ValidationError),
            (lambda: self.service.update_transaction("nope", amount=1),
             NotFoundError),
            (lambda: self.service.update_transaction(
                target, category="nope"), ValidationError),
            (lambda: self.service.update_transaction(target, amount="0"),
             ValidationError),
            (lambda: self.service.update_transaction(
                target, date="2026-02-30"), ValidationError),
            (lambda: self.service.update_transaction(
                target, memo="a\nb"), ValidationError),
        ):
            with self.assertRaises(error):
                call()
        self.assertEqual(self.snapshot(), before)

    def test_delete(self) -> None:
        rows = self.seed()
        deleted = self.service.delete_transaction(rows["salary"].id)
        self.assertEqual(deleted, rows["salary"])
        reopened = BudgetService(
            open_ledger(self.ledger.directory.parent, self.FORMAT)
        )
        self.assertNotIn(rows["salary"].id,
                         [t.id for t in reopened.list_transactions()])
        before = self.snapshot()
        with self.assertRaises(NotFoundError):
            self.service.delete_transaction(rows["salary"].id)
        self.assertEqual(self.snapshot(), before)

    def test_failed_commit_keeps_original(self) -> None:
        rows = self.seed()
        before = self.snapshot()
        with mock.patch.object(
            atomic.os, "replace", side_effect=OSError(28, "No space")
        ):
            with self.assertRaises(StorageError):
                self.service.update_transaction(rows["lunch"].id,
                                                amount=1)
            with self.assertRaises(StorageError):
                self.service.delete_transaction(rows["lunch"].id)
        self.assertEqual(self.snapshot(), before)
        directory = self.ledger.directory
        self.assertEqual(len(list(directory.iterdir())), 4)

    # -- budget / summary -----------------------------------------------

    def test_budget_set_get_replace(self) -> None:
        self.assertIsNone(self.service.get_budget("2026-12"))
        self.service.set_budget("2026-12", "500000")
        self.service.set_budget("2026-12", "450000")
        reopened = BudgetService(
            open_ledger(self.ledger.directory.parent, self.FORMAT)
        )
        self.assertEqual(reopened.get_budget("2026-12").amount, 450000)
        self.assertIsNone(reopened.get_budget("2026-11"))
        for month, amount in (("2026-13", "1"), ("2026-12", "0"),
                              ("2026-12", "-5"), ("2026-12", "1.5")):
            with self.assertRaises(ValidationError):
                self.service.set_budget(month, amount)

    def summary_seed(self) -> None:
        for name in ("food", "pay", "rent", "cafe", "bus"):
            self.service.add_category(name)
        for date, category, kind, amount in (
            ("2026-12-01", "pay", "income", "3000000"),
            ("2026-12-31", "pay", "income", "100"),
            ("2026-12-01", "food", "expense", "30000"),
            ("2026-12-15", "rent", "expense", "50000"),
            ("2026-12-20", "cafe", "expense", "20000"),
            ("2026-12-31", "food", "expense", "20000"),
            ("2026-12-10", "bus", "expense", "50000"),
            ("2026-11-30", "food", "expense", "999999"),
            ("2027-01-01", "food", "expense", "888888"),
        ):
            self.add(date, category=category, type=kind, amount=amount)

    def test_summary_totals_and_top(self) -> None:
        self.summary_seed()
        summary = self.service.monthly_summary("2026-12", top=3)
        self.assertEqual(summary.income, 3000100)
        self.assertEqual(summary.expense, 170000)
        self.assertEqual(summary.balance, 2830100)
        self.assertEqual(summary.transaction_count, 7)
        # Ties (50000) by name ascending; food 50000 = 30000 + 20000.
        self.assertEqual(
            [(t.category, t.amount) for t in summary.top_expenses],
            [("bus", 50000), ("food", 50000), ("rent", 50000)],
        )
        everything = self.service.monthly_summary("2026-12", top=99)
        self.assertEqual(len(everything.top_expenses), 4)
        self.assertEqual(
            len(self.service.monthly_summary("2026-12").top_expenses), 4
        )
        self.assertIsNone(summary.budget)
        self.assertIsNone(summary.budget_usage_percent)
        self.assertFalse(summary.over_budget)

    def test_summary_budget_usage_boundaries(self) -> None:
        self.summary_seed()
        for amount, usage, over in (("200000", 85.0, False),
                                    ("170000", 100.0, False),
                                    ("169999", 170000 * 100 / 169999,
                                     True)):
            with self.subTest(budget=amount):
                self.service.set_budget("2026-12", amount)
                summary = self.service.monthly_summary("2026-12")
                self.assertAlmostEqual(summary.budget_usage_percent, usage)
                self.assertEqual(summary.over_budget, over)
                self.assertEqual(summary.budget_remaining,
                                 int(amount) - 170000)

    def test_summary_empty_month(self) -> None:
        self.summary_seed()
        self.service.set_budget("2025-06", "1000")
        summary = self.service.monthly_summary("2025-06")
        self.assertTrue(summary.is_empty)
        self.assertEqual((summary.income, summary.expense,
                          summary.balance), (0, 0, 0))
        self.assertEqual(summary.top_expenses, ())
        self.assertEqual(summary.budget_usage_percent, 0.0)
        self.assertFalse(summary.over_budget)

    def test_summary_negative_balance_and_validation(self) -> None:
        self.service.add_category("food")
        self.add("2026-02-28", amount="5000")
        summary = self.service.monthly_summary("2026-02")
        self.assertEqual(summary.balance, -5000)
        for month, top in (("2026-2", 5), ("2026-02", 0),
                           ("2026-02", True)):
            with self.assertRaises(ValidationError):
                self.service.monthly_summary(month, top)  # type: ignore

    def test_summary_stops_before_older_months(self) -> None:
        self.summary_seed()
        path = self.ledger.paths[0]
        with path.open("a", encoding="utf-8", newline="") as handle:
            handle.write("corrupt,line\n")
        self.assertEqual(
            self.service.monthly_summary("2026-12").expense, 170000
        )
        with self.assertRaises(StorageError):
            self.service.monthly_summary("2026-10")


class JsonlServiceTests(ServiceContract, unittest.TestCase):
    FORMAT = StorageFormat.JSONL


class CsvServiceTests(ServiceContract, unittest.TestCase):
    FORMAT = StorageFormat.CSV


if __name__ == "__main__":
    unittest.main()
