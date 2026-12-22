"""Ledger conversion between the JSONL and CSV storage formats."""

import datetime
import os
from pathlib import Path
import tempfile
from typing import Any
import unittest
from unittest import mock

from budget_app.errors import ConflictError, StorageError, ValidationError
from budget_app.services import BudgetService
from budget_app.storage import StorageFormat, convert, open_ledger

from tests.test_cli import run_cli

NOW = datetime.datetime(2026, 12, 22, 9, 30, 0, 123456)
NO_POSIX_PERMISSIONS = os.name == "nt" or (
    hasattr(os, "geteuid") and os.geteuid() == 0
)


class ConvertContract:
    SOURCE: StorageFormat
    TARGET: StorageFormat
    assertEqual: Any
    assertTrue: Any
    assertFalse: Any
    assertIn: Any
    assertIsNone: Any
    assertIsNotNone: Any
    assertRaises: Any
    addCleanup: Any

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name) / "data"
        self.source = open_ledger(self.base, self.SOURCE)
        self.source.initialize()
        self.service = BudgetService(self.source)

    def populate(self) -> None:
        for name in ("식비", "주거", "월급"):
            self.service.add_category(name)
        self.service.add_transaction(
            date="2026-12-05", type="expense", category="식비",
            amount="15000", memo='점심, "김밥"', tags="meal, lunch",
        )
        self.service.add_transaction(
            date="2026-12-05", type="expense", category="식비",
            amount=4500, memo="커피",
        )
        self.service.add_transaction(
            date="2026-12-01", type="income", category="월급",
            amount=3000000,
        )
        self.service.set_budget("2026-11", 80000)
        self.service.set_budget("2026-12", 100000)
        self.service.add_recurring(
            type="expense", category="주거", amount=650000, day=31,
            memo="월세", tags="home,fixed",
        )
        self.service.generate_recurring("2027-02")

    def contents(self, ledger: Any) -> tuple[Any, ...]:
        return (
            list(ledger.transactions.iter_all()),
            ledger.categories.list_all(),
            ledger.budgets.list_all(),
            ledger.recurring.list_all(),
        )

    def snapshot(self, ledger: Any) -> list[bytes | None]:
        return [p.read_bytes() if p.exists() else None for p in ledger.paths]

    def no_staging_left(self) -> None:
        self.assertEqual(list(self.base.glob(".convert-*")), [])

    def test_copies_every_record_with_ids(self) -> None:
        self.populate()
        result = self.service.convert(self.TARGET)
        target = open_ledger(self.base, self.TARGET)
        self.assertEqual(self.contents(target), self.contents(self.source))
        self.assertEqual(
            (result.transactions, result.categories, result.budgets,
             result.recurring),
            (4, 3, 2, 1),
        )
        self.assertEqual(result.source_format, self.SOURCE)
        self.assertEqual(result.target_format, self.TARGET)
        self.assertEqual(result.target_directory, target.directory)
        self.assertIsNone(result.backup)
        self.no_staging_left()

    def test_source_is_not_modified(self) -> None:
        self.populate()
        before = self.snapshot(self.source)
        self.service.convert(self.TARGET)
        self.assertEqual(self.snapshot(self.source), before)

    def test_round_trip_is_byte_identical(self) -> None:
        self.populate()
        original = self.snapshot(self.source)
        self.service.convert(self.TARGET)
        back = BudgetService(open_ledger(self.base, self.TARGET)).convert(
            self.SOURCE, overwrite=True, now=NOW
        )
        self.assertEqual(self.snapshot(self.source), original)
        self.assertIsNotNone(back.backup)
        backed_up = [
            (back.backup / p.name).read_bytes() for p in self.source.paths
        ]
        self.assertEqual(backed_up, original)

    def test_recurring_idempotency_survives(self) -> None:
        self.populate()
        self.service.convert(self.TARGET)
        target = BudgetService(open_ledger(self.base, self.TARGET))
        self.assertEqual(target.generate_recurring("2027-02"), (0, 1))

    def test_empty_source_and_empty_target(self) -> None:
        open_ledger(self.base, self.TARGET).initialize()
        result = self.service.convert(self.TARGET)
        self.assertEqual(
            (result.transactions, result.categories, result.budgets,
             result.recurring),
            (0, 0, 0, 0),
        )
        target = open_ledger(self.base, self.TARGET)
        self.assertEqual(self.contents(target), ([], [], [], []))

    def test_refuses_non_empty_target(self) -> None:
        self.populate()
        target = open_ledger(self.base, self.TARGET)
        target.initialize()
        BudgetService(target).add_category("기존")
        before = self.snapshot(target)
        with self.assertRaises(ConflictError) as caught:
            self.service.convert(self.TARGET)
        self.assertIn("--overwrite", caught.exception.hint)
        self.assertEqual(self.snapshot(target), before)
        self.no_staging_left()

    def test_overwrite_backs_up_then_replaces(self) -> None:
        self.populate()
        target = open_ledger(self.base, self.TARGET)
        target.initialize()
        BudgetService(target).add_category("기존")
        before = self.snapshot(target)
        result = self.service.convert(self.TARGET, overwrite=True, now=NOW)
        self.assertIsNotNone(result.backup)
        self.assertEqual(result.backup.parent.name, self.TARGET.value)
        self.assertEqual(
            [(result.backup / p.name).read_bytes() for p in target.paths],
            before,
        )
        self.assertEqual(self.contents(target), self.contents(self.source))

    @unittest.skipIf(NO_POSIX_PERMISSIONS, "POSIX bits as non-root")
    def test_read_only_target_is_refused_before_any_work(self) -> None:
        self.populate()
        target = open_ledger(self.base, self.TARGET)
        target.initialize()
        BudgetService(target).add_category("기존")
        for path in target.paths:
            os.chmod(path, 0o444)
            self.addCleanup(os.chmod, path, 0o600)
        before = self.snapshot(target)
        with self.assertRaises(StorageError) as caught:
            self.service.convert(self.TARGET, overwrite=True, now=NOW)
        self.assertIn("write permission is denied", caught.exception.message)
        self.assertEqual(self.snapshot(target), before)
        self.assertFalse((self.base / "backups").exists())
        self.no_staging_left()

    def test_same_format_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            self.service.convert(self.SOURCE)
        with self.assertRaises(ValidationError):
            self.service.convert("xml")

    def test_corrupt_source_leaves_target_untouched(self) -> None:
        self.populate()
        target = open_ledger(self.base, self.TARGET)
        target.initialize()
        before = self.snapshot(target)
        tx_path = self.source.paths[0]
        with tx_path.open("a", encoding="utf-8", newline="") as handle:
            handle.write("broken\n")
        with self.assertRaises(StorageError):
            self.service.convert(self.TARGET)
        self.assertEqual(self.snapshot(target), before)
        self.no_staging_left()

    def failing_publish(self, fail_on: int) -> tuple[Any, dict[str, int]]:
        """os.replace that fails on the n-th move into the target only;
        staging writes (atomic_write) use the real os.replace."""
        real_replace = convert.os.replace
        target_dir = open_ledger(self.base, self.TARGET).directory
        calls = {"publish": 0}

        def replace(src: Any, dst: Any) -> None:
            if Path(dst).parent == target_dir:
                calls["publish"] += 1
                if calls["publish"] == fail_on:
                    raise OSError(28, "No space left on device")
            real_replace(src, dst)

        return replace, calls

    def test_failed_replace_changes_nothing(self) -> None:
        self.populate()
        target = open_ledger(self.base, self.TARGET)
        replace, calls = self.failing_publish(1)
        with mock.patch.object(convert.os, "replace", side_effect=replace):
            with self.assertRaises(StorageError) as caught:
                self.service.convert(self.TARGET)
        self.assertEqual(calls["publish"], 1)
        self.assertIn("Cannot replace", caught.exception.message)
        self.assertEqual(self.snapshot(target), [None] * 4)
        self.no_staging_left()

    def test_partial_replace_failure_points_to_backup(self) -> None:
        self.populate()
        target = open_ledger(self.base, self.TARGET)
        target.initialize()
        BudgetService(target).add_category("기존")
        replace, calls = self.failing_publish(2)
        with mock.patch.object(convert.os, "replace", side_effect=replace):
            with self.assertRaises(StorageError) as caught:
                self.service.convert(self.TARGET, overwrite=True, now=NOW)
        self.assertEqual(calls["publish"], 2)
        self.assertIn("after replacing 1 of 4", caught.exception.message)
        self.assertIn("backups", caught.exception.hint)
        self.no_staging_left()


class JsonlToCsvTests(ConvertContract, unittest.TestCase):
    SOURCE = StorageFormat.JSONL
    TARGET = StorageFormat.CSV


class CsvToJsonlTests(ConvertContract, unittest.TestCase):
    SOURCE = StorageFormat.CSV
    TARGET = StorageFormat.JSONL


class ConvertCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.data = Path(self._tmp.name) / "data"

    def cli(self, fmt: str, *args: str, stdin: str = "") -> Any:
        return run_cli(["--data-dir", str(self.data), "--format", fmt,
                        *args], stdin=stdin)

    def test_convert_flow_and_errors(self) -> None:
        self.cli("jsonl", "category", "add", stdin="식비\n")
        added = self.cli("jsonl", "add", stdin=(
            "2026-12-05\nexpense\n식비\n15000\n점심\nmeal\n"))
        tx_id = added.stdout.split("Added transaction ")[1].split()[0]

        done = self.cli("jsonl", "convert", "--to", "csv")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Converted jsonl ledger to csv: transactions=1 "
                      "categories=1 budgets=0 recurring=0", done.stdout)
        self.assertNotIn("backed up", done.stdout)
        self.assertIn(tx_id, self.cli("csv", "list").stdout)

        refused = self.cli("jsonl", "convert", "--to", "csv")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("already contains data", refused.stderr)
        self.assertIn("hint:", refused.stderr)

        same = self.cli("csv", "convert", "--to", "csv")
        self.assertEqual(same.returncode, 2)
        self.assertIn("already stored as csv", same.stderr)

        bad = self.cli("jsonl", "convert", "--to", "xml")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("invalid choice", bad.stderr)

        missing = self.cli("jsonl", "convert")
        self.assertEqual(missing.returncode, 2)

        back = self.cli("csv", "convert", "--to", "jsonl", "--overwrite")
        self.assertEqual(back.returncode, 0, back.stderr)
        self.assertIn("Previous jsonl ledger backed up to:", back.stdout)
        self.assertIn(tx_id, self.cli("jsonl", "list").stdout)


if __name__ == "__main__":
    unittest.main()
