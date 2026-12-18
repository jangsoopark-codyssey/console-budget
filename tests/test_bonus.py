"""Bonus features: recurring rules, backup, aligned tables, atomicity."""

import datetime
import os
from pathlib import Path
import tempfile
from typing import Any
import unittest
from unittest import mock

from budget_app.errors import (
    ConflictError,
    NotFoundError,
    StorageError,
    ValidationError,
)
from budget_app.formatting import display_width
from budget_app.models import TransactionType
from budget_app.services import BudgetService, occurrence_id
from budget_app.storage import StorageFormat, atomic, backup, open_ledger
from budget_app.storage.atomic import atomic_write
from budget_app.validation import occurrence_date, parse_day

from tests.test_cli import run_cli


class DayTests(unittest.TestCase):
    def test_parse_day(self) -> None:
        self.assertEqual(parse_day("1"), 1)
        self.assertEqual(parse_day(31), 31)
        for value in ("0", "32", "01", "1.5", "", True, 0, None):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    parse_day(value)

    def test_occurrence_date_clamps(self) -> None:
        cases = [
            ("2026-02", 31, datetime.date(2026, 2, 28)),
            ("2028-02", 31, datetime.date(2028, 2, 29)),
            ("2028-02", 29, datetime.date(2028, 2, 29)),
            ("2026-04", 31, datetime.date(2026, 4, 30)),
            ("2026-12", 31, datetime.date(2026, 12, 31)),
            ("2026-12", 1, datetime.date(2026, 12, 1)),
        ]
        for month, day, expected in cases:
            with self.subTest(month=month, day=day):
                self.assertEqual(occurrence_date(month, day), expected)


class BonusContract:
    FORMAT: StorageFormat
    assertEqual: Any
    assertNotEqual: Any
    assertRaises: Any
    assertTrue: Any
    assertFalse: Any
    assertIn: Any
    subTest: Any
    addCleanup: Any

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name) / "data"
        self.ledger = open_ledger(self.base, self.FORMAT)
        self.ledger.initialize()
        self.service = BudgetService(self.ledger)
        for name in ("rent", "pay"):
            self.service.add_category(name)

    def snapshot(self) -> list[bytes]:
        return [path.read_bytes() for path in self.ledger.paths]

    def add_rules(self) -> tuple[Any, Any]:
        rent = self.service.add_recurring(
            type="expense", category="rent", amount="500000", day="31",
            memo="월세", tags="fixed, home",
        )
        pay = self.service.add_recurring(
            type="income", category="pay", amount=3000000, day=25,
        )
        return rent, pay

    # -- recurring ------------------------------------------------------

    def test_rules_persist_and_validate(self) -> None:
        rent, pay = self.add_rules()
        reopened = BudgetService(open_ledger(self.base, self.FORMAT))
        self.assertEqual(reopened.list_recurring(), [rent, pay])
        self.assertEqual(rent.tags, ("fixed", "home"))
        before = self.snapshot()
        for bad in ({"category": "nope"}, {"day": "32"}, {"amount": "0"},
                    {"type": "x"}):
            fields: dict[str, Any] = {"type": "expense",
                                      "category": "rent", "amount": 1,
                                      "day": 1}
            fields.update(bad)
            with self.subTest(bad=bad):
                with self.assertRaises(ValidationError):
                    self.service.add_recurring(**fields)
        self.assertEqual(self.snapshot(), before)

    def test_generate_clamps_and_is_idempotent(self) -> None:
        rent, pay = self.add_rules()
        self.assertEqual(self.service.generate_recurring("2026-02"), (2, 0))
        listing = list(self.service.list_transactions())
        self.assertEqual(
            [(t.date, t.category, t.type) for t in listing],
            [(datetime.date(2026, 2, 28), "rent", TransactionType.EXPENSE),
             (datetime.date(2026, 2, 25), "pay", TransactionType.INCOME)],
        )
        self.assertEqual(listing[0].id, occurrence_id(rent.id, "2026-02"))
        self.assertEqual(listing[0].memo, "월세")
        before = self.snapshot()
        self.assertEqual(self.service.generate_recurring("2026-02"), (0, 2))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.service.generate_recurring("2026-03"), (2, 0))
        self.assertNotEqual(occurrence_id(rent.id, "2026-02"),
                            occurrence_id(rent.id, "2026-03"))

    def test_deleted_occurrence_regenerates_moved_one_does_not(self) -> None:
        rent, pay = self.add_rules()
        self.service.generate_recurring("2026-12")
        self.service.delete_transaction(occurrence_id(rent.id, "2026-12"))
        self.service.update_transaction(
            occurrence_id(pay.id, "2026-12"), date="2027-01-03"
        )
        self.assertEqual(self.service.generate_recurring("2026-12"), (1, 1))
        self.assertEqual(len(list(self.service.list_transactions())), 2)

    def test_remove_rule_keeps_transactions(self) -> None:
        rent, _ = self.add_rules()
        self.service.generate_recurring("2026-12")
        self.assertEqual(self.service.remove_recurring(rent.id), rent)
        self.assertEqual(len(self.service.list_recurring()), 1)
        self.assertEqual(len(list(self.service.list_transactions())), 2)
        with self.assertRaises(NotFoundError):
            self.service.remove_recurring(rent.id)

    def test_rule_blocks_category_removal(self) -> None:
        rent, _ = self.add_rules()
        with self.assertRaises(ConflictError) as caught:
            self.service.remove_category("rent")
        self.assertIn("recurring", caught.exception.message)
        self.service.remove_recurring(rent.id)
        self.service.remove_category("rent")

    def test_generate_without_rules_and_failure(self) -> None:
        before = self.snapshot()
        self.assertEqual(self.service.generate_recurring("2026-12"), (0, 0))
        self.assertEqual(self.snapshot(), before)
        self.add_rules()
        before = self.snapshot()
        with mock.patch.object(atomic.os, "replace",
                               side_effect=OSError(28, "No space")):
            with self.assertRaises(StorageError):
                self.service.generate_recurring("2026-12")
        self.assertEqual(self.snapshot(), before)
        with self.assertRaises(ValidationError):
            self.service.generate_recurring("2026-13")

    # -- backup ---------------------------------------------------------

    def test_backup_copies_active_backend(self) -> None:
        self.add_rules()
        self.service.generate_recurring("2026-12")
        self.service.set_budget("2026-12", 1)
        target = self.service.backup()
        self.assertEqual(target.parent,
                         self.base / "backups" / self.FORMAT.value)
        for path in self.ledger.paths:
            with self.subTest(file=path.name):
                self.assertEqual((target / path.name).read_bytes(),
                                 path.read_bytes())
        self.assertEqual(len(list(target.iterdir())), 4)
        other = "csv" if self.FORMAT is StorageFormat.JSONL else "jsonl"
        self.assertFalse((self.base / "backups" / other).exists())

    def test_backups_never_overwrite(self) -> None:
        now = datetime.datetime(2026, 12, 18, 9, 30, 0, 123456)
        first = self.service.backup(now)
        self.service.add_category("later")
        second = self.service.backup(now)
        third = self.service.backup(now)
        self.assertEqual(first.name, "20261218-093000-123456")
        self.assertEqual(len({first, second, third}), 3)
        self.assertEqual(second.name, "20261218-093000-123456-1")
        name = f"categories.{self.FORMAT.value}"
        self.assertNotEqual((first / name).read_bytes(),
                            (second / name).read_bytes())

    def test_failed_backup_publishes_nothing(self) -> None:
        with mock.patch.object(backup.shutil, "copy2",
                               side_effect=OSError(28, "No space")):
            with self.assertRaises(StorageError) as caught:
                self.service.backup()
        self.assertIn("no partial backup", caught.exception.hint)
        root = self.base / "backups" / self.FORMAT.value
        self.assertEqual(list(root.iterdir()), [])


class JsonlBonusTests(BonusContract, unittest.TestCase):
    FORMAT = StorageFormat.JSONL


class CsvBonusTests(BonusContract, unittest.TestCase):
    FORMAT = StorageFormat.CSV


class AtomicHardeningTests(unittest.TestCase):
    def test_temp_in_same_directory_and_fsync_before_replace(self) -> None:
        events: list[str] = []
        real_fsync, real_replace = os.fsync, os.replace

        def fsync(fd: int) -> None:
            events.append("fsync")
            real_fsync(fd)

        def replace(source: Any, target: Any) -> None:
            events.append("replace")
            self.assertEqual(Path(source).parent, Path(target).parent)
            real_replace(source, target)

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "ledger.jsonl"
            target.write_text("old\n", encoding="utf-8")
            with mock.patch.object(atomic.os, "fsync", fsync), \
                    mock.patch.object(atomic.os, "replace", replace):
                atomic_write(target, lambda h: h.write("new\n"))
            self.assertEqual(target.read_text(encoding="utf-8"), "new\n")
            self.assertEqual(events, ["fsync", "replace"])
            self.assertEqual(os.listdir(tmp), ["ledger.jsonl"])


class BonusCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.data = Path(self._tmp.name) / "data"

    def cli(self, fmt: str, *args: str, stdin: str = "") -> Any:
        return run_cli(["--data-dir", str(self.data), "--format", fmt,
                        *args], stdin=stdin)

    def test_recurring_and_backup_flows_on_both_formats(self) -> None:
        for fmt in ("jsonl", "csv"):
            with self.subTest(fmt=fmt):
                self.cli(fmt, "category", "add", stdin="월세\n")
                added = self.cli(fmt, "recurring", "add", stdin=(
                    "expense\n월세\n500000\n0\n31\n월세 자동\nfixed\n"))
                self.assertEqual(added.returncode, 0, added.stderr)
                self.assertIn("Invalid day", added.stderr)
                rule_id = added.stdout.split("Added recurring rule ")[1] \
                    .split()[0]
                listed = self.cli(fmt, "recurring", "list").stdout
                self.assertIn(rule_id, listed)
                generated = self.cli(fmt, "recurring", "generate",
                                     "--month", "2026-02")
                self.assertIn("created=1 already_existing=0",
                              generated.stdout)
                again = self.cli(fmt, "recurring", "generate", "--month",
                                 "2026-02")
                self.assertIn("created=0 already_existing=1", again.stdout)
                self.assertIn("2026-02-28", self.cli(fmt, "list").stdout)
                blocked = self.cli(fmt, "recurring", "remove", "--id",
                                   "missing")
                self.assertEqual(blocked.returncode, 2)
                removed = self.cli(fmt, "recurring", "remove", "--id",
                                   rule_id)
                self.assertEqual(removed.returncode, 0, removed.stderr)
                self.assertIn("No recurring rules",
                              self.cli(fmt, "recurring", "list").stdout)
                made = self.cli(fmt, "backup")
                self.assertEqual(made.returncode, 0, made.stderr)
                self.assertIn(f"backups{os.sep}{fmt}", made.stdout)
                self.assertIn("4 file(s)", made.stdout)

    def test_list_columns_align_with_korean(self) -> None:
        self.cli("jsonl", "category", "add", stdin="식비\n")
        self.cli("jsonl", "category", "add", stdin="transport\n")
        for date, category, amount in (("2026-12-01", "식비", "5"),
                                       ("2026-12-02", "transport",
                                        "1234567")):
            self.cli("jsonl", "add", stdin=(
                f"{date}\nexpense\n{category}\n{amount}\n메모\n\n"))
        lines = self.cli("jsonl", "list").stdout.splitlines()[:4]
        header = lines[0]
        edge = display_width(header[:header.index("Amount") + 6])
        memo = display_width(header[:header.index("Memo")])
        for line, amount in ((lines[2], "1,234,567"), (lines[3], "5")):
            with self.subTest(line=line):
                end = line.index(amount, line.index("expense")) + len(amount)
                self.assertEqual(display_width(line[:end]), edge)
                self.assertEqual(display_width(line[:line.index("메모")]),
                                 memo)


if __name__ == "__main__":
    unittest.main()
