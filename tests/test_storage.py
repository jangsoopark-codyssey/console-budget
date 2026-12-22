"""Storage contract tests run identically against JSONL and CSV.

``StorageContract`` holds the shared behavior; one concrete subclass per
backend supplies only format-specific fixtures. Every test uses a fresh
TemporaryDirectory and never touches the repository's database/.
"""

import datetime
import itertools
import inspect
import os
from pathlib import Path
import random
import tempfile
from typing import Any
import unittest
from unittest import mock

from budget_app.errors import (
    ConflictError,
    IdCollisionError,
    NotFoundError,
    StorageError,
    ValidationError,
)
from budget_app.models import Transaction
from budget_app.storage import (
    Ledger,
    StorageFormat,
    default_data_dir,
    open_ledger,
)
from budget_app.storage import atomic
from budget_app.storage.atomic import atomic_write
from budget_app.storage.base import RawRecord
from budget_app.storage.repository import RecordFile
from budget_app.validation import (
    build_budget,
    build_category,
    build_transaction,
)

ROOT = Path(__file__).resolve().parents[1]
NO_POSIX_PERMISSIONS = os.name == "nt" or (
    hasattr(os, "geteuid") and os.geteuid() == 0
)


def make_tx(
    tx_id: str, date: str, amount: int = 1000, **extra: Any
) -> Transaction:
    fields: dict[str, Any] = {
        "type": "expense", "category": "food", "memo": "", "tags": "",
    }
    fields.update(extra)
    return build_transaction(id=tx_id, date=date, amount=amount, **fields)


def write_raw(record_file: RecordFile, records: list[RawRecord]) -> None:
    """Write records bypassing model validation and ordering."""
    atomic_write(
        record_file.path,
        lambda handle: record_file.format.write(
            handle, record_file.schema, records
        ),
    )


def raw_tx(**overrides: object) -> RawRecord:
    record: RawRecord = {
        "id": "x1", "date": "2026-12-01", "type": "expense",
        "category": "food", "amount": 1000, "memo": "", "tags": [],
    }
    record.update(overrides)
    return record


class StorageContract:
    """Mixin; concrete subclasses set FORMAT and format fixtures."""

    FORMAT: StorageFormat
    CORRUPT_LINE: str
    EXPECTED_EMPTY: dict[str, str]

    # Provided by unittest.TestCase in subclasses.
    assertEqual: Any
    assertRaises: Any
    assertTrue: Any
    assertFalse: Any
    assertIn: Any
    assertIsNone: Any
    subTest: Any
    addCleanup: Any

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.ledger = self.open()
        self.ledger.initialize()

    def open(self) -> Ledger:
        return open_ledger(self.base, self.FORMAT)

    @property
    def tx_path(self) -> Path:
        return self.ledger.paths[0]

    def snapshot(self) -> dict[str, bytes]:
        directory = self.ledger.directory
        return {p.name: p.read_bytes() for p in directory.iterdir()}

    def assert_unchanged(self, before: dict[str, bytes]) -> None:
        # Same bytes and no leftover temporary files.
        self.assertEqual(self.snapshot(), before)

    def ids(self) -> list[str]:
        return [t.id for t in self.open().transactions.iter_all()]

    # -- initialization -------------------------------------------------

    def test_initialize_creates_ledger_files(self) -> None:
        names = sorted(p.name for p in self.ledger.directory.iterdir())
        ext = self.FORMAT.value
        self.assertEqual(
            names,
            [f"budgets.{ext}", f"categories.{ext}", f"recurring.{ext}",
             f"transactions.{ext}"],
        )
        for path in self.ledger.paths:
            with self.subTest(path=path.name):
                self.assertEqual(
                    path.read_bytes().decode("utf-8"),
                    self.EXPECTED_EMPTY[path.stem],
                )
        self.assertEqual(self.ledger.directory, self.base / ext)

    def test_initialize_is_idempotent_and_preserves_data(self) -> None:
        self.ledger.transactions.add(make_tx("a", "2026-12-01"))
        before = self.snapshot()
        self.open().initialize()
        self.assert_unchanged(before)

    def test_other_backend_untouched(self) -> None:
        other = "csv" if self.FORMAT is StorageFormat.JSONL else "jsonl"
        self.assertFalse((self.base / other).exists())

    def test_open_does_not_touch_disk(self) -> None:
        fresh = self.base / "fresh"
        open_ledger(fresh, self.FORMAT)
        self.assertFalse(fresh.exists())

    def test_initialize_creates_nested_data_dir(self) -> None:
        nested = open_ledger(self.base / "a" / "b", self.FORMAT)
        nested.initialize()
        self.assertTrue(all(path.is_file() for path in nested.paths))

    def test_data_dir_that_is_a_file_fails(self) -> None:
        blocker = self.base / "blocker"
        blocker.write_text("x", encoding="utf-8")
        with self.assertRaises(StorageError):
            open_ledger(blocker, self.FORMAT).initialize()

    # -- transactions ---------------------------------------------------

    def test_add_persists_across_restart_in_latest_first_order(self) -> None:
        dates = ["2026-12-05", "2026-12-20", "2026-11-30", "2027-01-01",
                 "2026-12-05"]
        for index, date in enumerate(dates):
            self.ledger.transactions.add(make_tx(f"id{index}", date))
        reopened = [t.sort_key for t in self.open().transactions.iter_all()]
        self.assertEqual(reopened, sorted(reopened, reverse=True))
        self.assertEqual(
            [key[0] for key in reopened],
            ["2027-01-01", "2026-12-20", "2026-12-05", "2026-12-05",
             "2026-11-30"],
        )
        # Same date: deterministic id tie-break (descending).
        self.assertEqual(reopened[2][1], "id4")

    def test_many_records_sorted(self) -> None:
        generator = random.Random(7)
        start = datetime.date(2026, 1, 1)
        batch = [
            make_tx(f"r{n:04d}",
                    (start + datetime.timedelta(
                        days=generator.randrange(365))).isoformat())
            for n in range(300)
        ]
        self.assertEqual(self.ledger.transactions.add_many(batch[:150]), 150)
        for transaction in batch[150:160]:
            self.ledger.transactions.add(transaction)
        self.ledger.transactions.add_many(batch[160:])
        keys = [t.sort_key for t in self.open().transactions.iter_all()]
        self.assertEqual(
            keys, sorted((t.sort_key for t in batch), reverse=True)
        )

    def test_empty_ledger_iterates_nothing(self) -> None:
        self.assertEqual(list(self.ledger.transactions.iter_all()), [])
        self.assertIsNone(self.ledger.transactions.get("nope"))

    def test_unicode_comma_quote_round_trip(self) -> None:
        original = make_tx(
            "u1", "2026-12-18", 15000, category="식비, 외식",
            memo='점심 "맛집", 강남', tags="밥,  점심 ,밥",
        )
        self.ledger.transactions.add(original)
        loaded = self.open().transactions.get("u1")
        self.assertEqual(loaded, original)
        self.assertEqual(loaded.tags, ("밥", "점심"))

    def test_optional_fields_empty_round_trip(self) -> None:
        original = make_tx("e1", "2026-12-18", type="income")
        self.ledger.transactions.add(original)
        self.assertEqual(self.open().transactions.get("e1"), original)

    def test_id_collision_rejected_without_write(self) -> None:
        self.ledger.transactions.add(make_tx("dup", "2026-12-01"))
        before = self.snapshot()
        with self.assertRaises(IdCollisionError):
            self.ledger.transactions.add(make_tx("dup", "2026-11-01"))
        with self.assertRaises(IdCollisionError):
            self.ledger.transactions.add_many(
                [make_tx("n1", "2026-01-01"), make_tx("n1", "2026-01-02")]
            )
        self.assert_unchanged(before)

    def test_replace_keeps_id_and_reorders(self) -> None:
        for tx_id, date in (("a", "2026-12-01"), ("b", "2026-12-10"),
                            ("c", "2026-12-20")):
            self.ledger.transactions.add(make_tx(tx_id, date))
        updated = make_tx("a", "2026-12-31", 99000, memo="moved")
        self.ledger.transactions.replace(updated)
        self.assertEqual(self.ids(), ["a", "c", "b"])
        self.assertEqual(self.open().transactions.get("a"), updated)

    def test_replace_and_delete_missing_leave_bytes(self) -> None:
        self.ledger.transactions.add(make_tx("a", "2026-12-01"))
        before = self.snapshot()
        with self.assertRaises(NotFoundError):
            self.ledger.transactions.replace(make_tx("zz", "2026-12-02"))
        with self.assertRaises(NotFoundError):
            self.ledger.transactions.delete("zz")
        self.assert_unchanged(before)

    def test_delete_persists(self) -> None:
        for tx_id, date in (("a", "2026-12-01"), ("b", "2026-12-02")):
            self.ledger.transactions.add(make_tx(tx_id, date))
        self.ledger.transactions.delete("b")
        self.assertEqual(self.ids(), ["a"])
        self.ledger.transactions.delete("a")
        self.assertEqual(self.ids(), [])

    def test_failed_replace_preserves_original_and_cleans_temp(self) -> None:
        self.ledger.transactions.add(make_tx("a", "2026-12-01"))
        before = self.snapshot()
        with mock.patch.object(
            atomic.os, "replace", side_effect=OSError(13, "denied")
        ):
            for action in (
                lambda: self.ledger.transactions.add(
                    make_tx("b", "2026-12-02")),
                lambda: self.ledger.transactions.replace(
                    make_tx("a", "2026-12-03")),
                lambda: self.ledger.transactions.delete("a"),
                lambda: self.ledger.categories.add(build_category("x")),
                lambda: self.ledger.budgets.set(
                    build_budget("2026-12", 1)),
            ):
                with self.assertRaises(StorageError):
                    action()
        self.assert_unchanged(before)

    @unittest.skipIf(NO_POSIX_PERMISSIONS, "POSIX bits as non-root")
    def test_read_only_files_refuse_writes_but_allow_reads(self) -> None:
        self.ledger.transactions.add(make_tx("a", "2026-12-01"))
        before = self.snapshot()
        for path in self.ledger.paths:
            os.chmod(path, 0o444)
            self.addCleanup(os.chmod, path, 0o600)
        for action in (
            lambda: self.ledger.transactions.add(make_tx("b", "2026-12-02")),
            lambda: self.ledger.transactions.replace(
                make_tx("a", "2026-12-03")),
            lambda: self.ledger.transactions.delete("a"),
            lambda: self.ledger.categories.add(build_category("x")),
            lambda: self.ledger.budgets.set(build_budget("2026-12", 1)),
        ):
            with self.assertRaises(StorageError) as caught:
                action()
            self.assertIn("write permission is denied",
                          caught.exception.message)
        self.assert_unchanged(before)
        self.assertEqual(self.ids(), ["a"])

    @unittest.skipIf(NO_POSIX_PERMISSIONS, "POSIX bits as non-root")
    def test_read_only_directory_refuses_writes(self) -> None:
        self.ledger.transactions.add(make_tx("a", "2026-12-01"))
        before = self.snapshot()
        os.chmod(self.ledger.directory, 0o555)
        self.addCleanup(os.chmod, self.ledger.directory, 0o755)
        with self.assertRaises(StorageError) as caught:
            self.ledger.transactions.add(make_tx("b", "2026-12-02"))
        self.assertIn("denied for the directory", caught.exception.message)
        self.assert_unchanged(before)
        self.assertEqual(self.ids(), ["a"])

    # -- streaming and corruption ---------------------------------------

    def test_iteration_is_lazy(self) -> None:
        for n in range(3):
            self.ledger.transactions.add(make_tx(f"a{n}", f"2026-12-0{n+1}"))
        with self.tx_path.open("a", encoding="utf-8", newline="") as handle:
            handle.write(self.CORRUPT_LINE)
        stream = self.open().transactions.iter_all()
        self.assertTrue(inspect.isgenerator(stream))
        # The first three valid records are produced without reading
        # (and failing on) the corrupt sentinel line that follows.
        first = list(itertools.islice(stream, 3))
        self.assertEqual([t.id for t in first], ["a2", "a1", "a0"])
        with self.assertRaises(StorageError) as caught:
            next(stream)
        self.assertIn(str(self.tx_path), caught.exception.message)

    def test_get_stops_at_match(self) -> None:
        self.ledger.transactions.add(make_tx("new", "2026-12-31"))
        with self.tx_path.open("a", encoding="utf-8", newline="") as handle:
            handle.write(self.CORRUPT_LINE)
        self.assertEqual(self.open().transactions.get("new").id, "new")

    def test_out_of_order_file_is_error_not_resorted(self) -> None:
        tx_file = self.ledger.files[0]
        tx_file.rewrite([make_tx("old", "2026-01-01"),
                         make_tx("new", "2026-12-01")])
        with self.assertRaises(StorageError) as caught:
            list(self.open().transactions.iter_all())
        self.assertIn("order", caught.exception.message)
        self.assertTrue(caught.exception.hint)

    def test_duplicate_id_in_file_blocks_rewrite(self) -> None:
        tx_file = self.ledger.files[0]
        tx_file.rewrite([make_tx("x", "2026-12-03"),
                         make_tx("y", "2026-12-02"),
                         make_tx("x", "2026-12-01")])
        before = self.snapshot()
        with self.assertRaises(StorageError):
            self.ledger.transactions.add(make_tx("z", "2026-12-04"))
        self.assert_unchanged(before)

    def test_invalid_stored_values_are_storage_errors(self) -> None:
        tx_file = self.ledger.files[0]
        for bad in (
            {"amount": 0}, {"amount": -5}, {"date": "2026-02-30"},
            {"type": "transfer"}, {"category": ""}, {"id": ""},
        ):
            with self.subTest(bad=bad):
                write_raw(tx_file, [raw_tx(**bad)])
                with self.assertRaises(StorageError) as caught:
                    list(self.open().transactions.iter_all())
                self.assertIn(":", caught.exception.message)

    def test_unreadable_missing_file_reports_storage_error(self) -> None:
        self.tx_path.unlink()
        with self.assertRaises(StorageError):
            list(self.ledger.transactions.iter_all())

    def test_invalid_utf8_is_storage_error(self) -> None:
        self.tx_path.write_bytes(b"\xff\xfe\x00garbage")
        with self.assertRaises(StorageError):
            list(self.ledger.transactions.iter_all())

    # -- categories -----------------------------------------------------

    def test_categories_add_list_remove_persist(self) -> None:
        self.assertEqual(self.ledger.categories.list_all(), [])
        for name in ("food", "식비", "Food"):
            self.ledger.categories.add(build_category(name))
        reopened = self.open().categories
        self.assertEqual([c.name for c in reopened.list_all()],
                         ["food", "식비", "Food"])
        self.assertTrue(reopened.exists("식비"))
        self.assertFalse(reopened.exists("FOOD"))
        reopened.remove("food")
        self.assertEqual([c.name for c in self.open().categories.list_all()],
                         ["식비", "Food"])

    def test_category_duplicate_and_missing(self) -> None:
        self.ledger.categories.add(build_category("food"))
        before = self.snapshot()
        with self.assertRaises(ConflictError):
            self.ledger.categories.add(build_category(" food "))
        with self.assertRaises(NotFoundError):
            self.ledger.categories.remove("nope")
        self.assert_unchanged(before)

    def test_corrupt_category_file(self) -> None:
        cat_file = self.ledger.files[1]
        write_raw(cat_file, [{"name": "a"}, {"name": "a"}])
        with self.assertRaises(StorageError):
            self.open().categories.list_all()
        write_raw(cat_file, [{"name": "  "}])
        with self.assertRaises(StorageError):
            self.open().categories.list_all()

    # -- budgets --------------------------------------------------------

    def test_budget_set_get_replace_persist(self) -> None:
        self.assertIsNone(self.ledger.budgets.get("2026-12"))
        self.ledger.budgets.set(build_budget("2026-12", "500000"))
        self.ledger.budgets.set(build_budget("2026-01", "1"))
        self.ledger.budgets.set(build_budget("2026-12", "300000"))
        reopened = self.open().budgets
        self.assertEqual(reopened.get("2026-12").amount, 300000)
        self.assertEqual([b.month for b in reopened.list_all()],
                         ["2026-01", "2026-12"])

    def test_corrupt_budget_file(self) -> None:
        budget_file = self.ledger.files[2]
        for records in (
            [{"month": "2026-12", "amount": 1},
             {"month": "2026-12", "amount": 2}],
            [{"month": "2026-13", "amount": 1}],
            [{"month": "2026-12", "amount": 0}],
        ):
            with self.subTest(records=records):
                write_raw(budget_file, records)
                with self.assertRaises(StorageError):
                    self.open().budgets.list_all()


class JsonlStorageTests(StorageContract, unittest.TestCase):
    FORMAT = StorageFormat.JSONL
    CORRUPT_LINE = "{not json\n"
    EXPECTED_EMPTY = {"transactions": "", "categories": "", "budgets": "",
                      "recurring": ""}

    def write_lines(self, *lines: str) -> None:
        self.tx_path.write_text("".join(lines), encoding="utf-8")

    def test_records_are_one_object_per_line(self) -> None:
        self.ledger.transactions.add(
            make_tx("a", "2026-12-18", 15000, memo="점심", tags="meal")
        )
        self.assertEqual(
            self.tx_path.read_text(encoding="utf-8"),
            '{"id":"a","date":"2026-12-18","type":"expense",'
            '"category":"food","amount":15000,"memo":"점심",'
            '"tags":["meal"]}\n',
        )

    def test_structural_errors(self) -> None:
        good = ('{"id":"a","date":"2026-12-18","type":"expense",'
                '"category":"food","amount":1,"memo":"","tags":[]}')
        cases = {
            "string amount": good.replace('"amount":1', '"amount":"1"'),
            "bool amount": good.replace('"amount":1', '"amount":true'),
            "tags not list": good.replace('"tags":[]', '"tags":"a"'),
            "missing key": good.replace(',"memo":""', ""),
            "extra key": good.replace('{', '{"x":1,', 1),
            "array": "[1,2]",
            "blank": "",
            "syntax": "{",
        }
        for label, line in cases.items():
            with self.subTest(label):
                self.write_lines(line + "\n")
                with self.assertRaises(StorageError) as caught:
                    list(self.open().transactions.iter_all())
                self.assertIn(":1", caught.exception.message)

    def test_tag_with_comma_in_jsonl_rejected(self) -> None:
        write_raw(self.ledger.files[0], [raw_tx(tags=["a,b"])])
        with self.assertRaises(StorageError):
            list(self.open().transactions.iter_all())


class CsvStorageTests(StorageContract, unittest.TestCase):
    FORMAT = StorageFormat.CSV
    CORRUPT_LINE = "only,three,columns\r\n"
    EXPECTED_EMPTY = {
        "transactions": "id,date,type,category,amount,memo,tags\r\n",
        "categories": "name\r\n",
        "budgets": "month,amount\r\n",
        "recurring": "id,type,category,amount,day,memo,tags\r\n",
    }

    def test_csv_quoting_on_disk(self) -> None:
        self.ledger.transactions.add(
            make_tx("a", "2026-12-18", 15000, memo='점심, "맛집"',
                    tags="meal,lunch")
        )
        self.assertEqual(
            self.tx_path.read_text(encoding="utf-8").splitlines()[1],
            'a,2026-12-18,expense,food,15000,"점심, ""맛집""",'
            '"meal,lunch"',
        )

    def test_invalid_header_detected_on_initialize(self) -> None:
        for header in ("date,id,type,category,amount,memo,tags\r\n",
                       "id,date,type,category,amount,memo\r\n", ""):
            with self.subTest(header=header):
                self.tx_path.write_text(header, encoding="utf-8")
                before = self.tx_path.read_bytes()
                with self.assertRaises(StorageError) as caught:
                    self.open().initialize()
                self.assertIn("header", caught.exception.message)
                self.assertEqual(self.tx_path.read_bytes(), before)

    def test_row_structure_errors(self) -> None:
        header = "id,date,type,category,amount,memo,tags\r\n"
        for row in (
            "a,2026-12-18,expense,food,1,,,extra\r\n",
            "a,2026-12-18,expense,food,015,,\r\n",
            "a,2026-12-18,expense,food,1.5,,\r\n",
            'a,2026-12-18,expense,food,1,"unterminated\r\n',
        ):
            with self.subTest(row=row):
                self.tx_path.write_text(header + row, encoding="utf-8")
                with self.assertRaises(StorageError):
                    list(self.open().transactions.iter_all())


class DefaultPathTests(unittest.TestCase):
    def test_default_data_dir_is_repository_database(self) -> None:
        self.assertEqual(default_data_dir(), ROOT / "database")

    def test_installed_package_uses_home_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / "lib" / "python3" / "site-packages"
            anchor = site / "budget_app" / "storage" / "__init__.py"
            self.assertEqual(
                default_data_dir(anchor),
                Path.home() / ".budget_app" / "database",
            )

    def test_checkout_without_pyproject_is_not_a_repository(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            anchor = (
                Path(tmp) / "src" / "budget_app" / "storage" / "__init__.py"
            )
            self.assertEqual(
                default_data_dir(anchor),
                Path.home() / ".budget_app" / "database",
            )
            (Path(tmp) / "pyproject.toml").write_text("", encoding="utf-8")
            self.assertEqual(
                default_data_dir(anchor),
                Path(tmp).resolve() / "database",
            )

    def test_unknown_format_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            open_ledger(Path("unused"), "xml")


if __name__ == "__main__":
    unittest.main()
