"""CSV interchange tests: parser, service contract on both backends."""

import datetime
from pathlib import Path
import tempfile
from typing import Any
import unittest
from unittest import mock

from budget_app import interchange
from budget_app.errors import NotFoundError, StorageError, ValidationError
from budget_app.interchange import read_import_rows
from budget_app.services import BudgetService
from budget_app.storage import StorageFormat, atomic, open_ledger
from budget_app.validation import build_export_range

HEADER = "date,type,category,amount,memo,tags\n"


class TempDirMixin:
    addCleanup: Any

    def make_tmp(self) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)


class ReadImportRowsTests(TempDirMixin, unittest.TestCase):
    def setUp(self) -> None:
        self.dir = self.make_tmp()

    def write(self, text: str, name: str = "in.csv",
              encoding: str = "utf-8") -> Path:
        path = self.dir / name
        path.write_text(text, encoding=encoding, newline="")
        return path

    def test_columns_any_order_and_optional_omitted(self) -> None:
        path = self.write("amount,category,type,date\n"
                          "1500,식비,expense,2026-12-18\n")
        (row,) = read_import_rows(path)
        self.assertEqual(row.line, 2)
        self.assertEqual(row.values, {
            "amount": "1500", "category": "식비", "type": "expense",
            "date": "2026-12-18", "memo": "", "tags": "",
        })

    def test_quoting_unicode_and_bom(self) -> None:
        path = self.write(
            HEADER + '2026-12-18,expense,식비,15000,"점심, ""맛집""",'
            '"meal,lunch"\n',
            encoding="utf-8-sig",
        )
        (row,) = read_import_rows(path)
        self.assertEqual(row.values["memo"], '점심, "맛집"')
        self.assertEqual(row.values["tags"], "meal,lunch")
        self.assertEqual(row.values["date"], "2026-12-18")

    def test_header_errors(self) -> None:
        for text in ("", "\n", "date,type,category\n",
                     "id,date,type,category,amount\n",
                     "date,date,type,category,amount\n",
                     ",date,type,category,amount\n"):
            with self.subTest(text=text):
                with self.assertRaises(ValidationError) as caught:
                    read_import_rows(self.write(text))
                self.assertTrue(caught.exception.hint)

    def test_shape_error_reported_per_row(self) -> None:
        rows = read_import_rows(self.write(
            HEADER + "2026-12-18,expense,a,1\n"
        ))
        self.assertIsNotNone(rows[0].error)

    def test_file_level_errors(self) -> None:
        with self.assertRaises(NotFoundError):
            read_import_rows(self.dir / "missing.csv")
        with self.assertRaises(ValidationError):
            read_import_rows(self.dir)
        bad = self.dir / "latin.csv"
        bad.write_bytes(HEADER.encode() + b"2026-12-18,expense,\xff,1,,\n")
        with self.assertRaises(ValidationError):
            read_import_rows(bad)
        with self.assertRaises(ValidationError):
            read_import_rows(self.write(HEADER + '2026,"open\n'))

    def test_row_bound(self) -> None:
        path = self.write(HEADER + "2026-12-18,expense,a,1,,\n" * 3)
        self.assertEqual(len(read_import_rows(path, max_rows=3)), 3)
        with self.assertRaises(ValidationError):
            read_import_rows(path, max_rows=2)


class ExportRangeTests(unittest.TestCase):
    def test_month_and_range(self) -> None:
        self.assertEqual(
            build_export_range(month="2028-02"),
            (datetime.date(2028, 2, 1), datetime.date(2028, 2, 29)),
        )
        self.assertEqual(
            build_export_range(date_from="2026-12-01",
                               date_to="2026-12-01"),
            (datetime.date(2026, 12, 1), datetime.date(2026, 12, 1)),
        )

    def test_invalid_combinations(self) -> None:
        for kwargs in ({}, {"date_from": "2026-12-01"},
                       {"date_to": "2026-12-01"},
                       {"month": "2026-12", "date_from": "2026-12-01"},
                       {"month": "2026-12", "date_to": "2026-12-31"},
                       {"date_from": "2026-12-02", "date_to": "2026-12-01"},
                       {"month": "2026-13"}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValidationError):
                    build_export_range(**kwargs)


class InterchangeContract(TempDirMixin):
    FORMAT: StorageFormat
    assertEqual: Any
    assertRaises: Any
    assertIn: Any
    assertNotIn: Any
    assertTrue: Any
    assertFalse: Any
    subTest: Any

    def setUp(self) -> None:
        self.dir = self.make_tmp()
        self.service = self.open_service(self.FORMAT)
        for name in ("식비", "월급"):
            self.service.add_category(name)

    def open_service(self, storage_format: StorageFormat) -> BudgetService:
        ledger = open_ledger(self.dir / "data", storage_format)
        ledger.initialize()
        return BudgetService(ledger)

    def write(self, text: str, name: str = "in.csv") -> Path:
        path = self.dir / name
        path.write_text(text, encoding="utf-8", newline="")
        return path

    def ledger_bytes(self) -> list[bytes]:
        ledger = open_ledger(self.dir / "data", self.FORMAT)
        return [path.read_bytes() for path in ledger.paths]

    def contents(self, service: BudgetService) -> list[tuple]:
        return [
            (t.date, t.type, t.category, t.amount, t.memo, t.tags)
            for t in service.list_transactions(10_000)
        ]

    def test_import_valid_assigns_fresh_ids_and_merges(self) -> None:
        self.service.add_transaction(date="2026-12-10", type="expense",
                                     category="식비", amount=1)
        source = self.write(
            HEADER
            + '2026-12-18,expense,식비,15000,"점심, 맛집","meal, lunch"\n'
            + "2026-12-01,income,월급,3000000,,\n"
            + "2026-12-31,expense,식비,7,,\n"
        )
        self.assertEqual(self.service.import_csv(source), 3)
        listing = list(self.service.list_transactions())
        self.assertEqual([t.date.day for t in listing], [31, 18, 10, 1])
        self.assertEqual(len({t.id for t in listing}), 4)
        lunch = listing[1]
        self.assertEqual((lunch.memo, lunch.tags),
                         ("점심, 맛집", ("meal", "lunch")))
        # Re-import intentionally duplicates content with new IDs.
        self.assertEqual(self.service.import_csv(source), 3)
        self.assertEqual(len(list(self.service.list_transactions())), 7)

    def test_import_zero_rows(self) -> None:
        before = self.ledger_bytes()
        self.assertEqual(self.service.import_csv(self.write(HEADER)), 0)
        self.assertEqual(self.ledger_bytes(), before)

    def test_invalid_import_is_all_or_nothing(self) -> None:
        before = self.ledger_bytes()
        source = self.write(
            HEADER
            + "2026-12-18,expense,식비,15000,,\n"
            + "2026-02-30,expense,식비,1,,\n"
            + "2026-12-18,expense,미등록,1,,\n"
            + "2026-12-18,expense,식비,1.5,,\n"
            + "2026-12-18,transfer,식비,1,,\n"
            + "2026-12-18,expense,식비\n"
        )
        with self.assertRaises(ValidationError) as caught:
            self.service.import_csv(source)
        message = caught.exception.message
        for line in (3, 4, 5, 6, 7):
            self.assertIn(f"line {line}:", message)
        self.assertNotIn("line 2:", message)
        self.assertIn("nothing was imported", message)
        self.assertEqual(self.ledger_bytes(), before)

    def test_import_commit_failure_preserves_ledger(self) -> None:
        before = self.ledger_bytes()
        source = self.write(HEADER + "2026-12-18,expense,식비,1,,\n")
        with mock.patch.object(atomic.os, "replace",
                               side_effect=OSError(5, "I/O error")):
            with self.assertRaises(StorageError):
                self.service.import_csv(source)
        self.assertEqual(self.ledger_bytes(), before)

    def seed(self) -> None:
        for date in ("2026-11-30", "2026-12-01", "2026-12-15",
                     "2026-12-31", "2027-01-01"):
            self.service.add_transaction(
                date=date, type="expense", category="식비", amount=1000,
                memo='메모, "따옴표"', tags="a,b",
            )

    def exported_dates(self, path: Path) -> list[str]:
        lines = path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], HEADER.strip())
        return [line.split(",")[0] for line in lines[1:]]

    def test_export_month_and_range_inclusive(self) -> None:
        self.seed()
        out = self.dir / "month.csv"
        start, end = build_export_range(month="2026-12")
        self.assertEqual(self.service.export_csv(out, start, end), 3)
        self.assertEqual(self.exported_dates(out),
                         ["2026-12-31", "2026-12-15", "2026-12-01"])
        out2 = self.dir / "range.csv"
        start, end = build_export_range(date_from="2026-11-30",
                                        date_to="2026-12-01")
        self.assertEqual(self.service.export_csv(out2, start, end), 2)
        self.assertIn('"메모, ""따옴표"""',
                      out2.read_text(encoding="utf-8"))

    def test_export_zero_rows_writes_header(self) -> None:
        out = self.dir / "empty.csv"
        start, end = build_export_range(month="2030-01")
        self.assertEqual(self.service.export_csv(out, start, end), 0)
        self.assertEqual(out.read_bytes().decode("utf-8"),
                         HEADER.replace("\n", "\r\n"))

    def test_export_refuses_existing_and_live_files(self) -> None:
        self.seed()
        start, end = build_export_range(month="2026-12")
        existing = self.write("keep me", "existing.csv")
        with self.assertRaises(ValidationError):
            self.service.export_csv(existing, start, end)
        self.assertEqual(existing.read_text(encoding="utf-8"), "keep me")
        before = self.ledger_bytes()
        for storage_format in StorageFormat:
            for live in open_ledger(self.dir / "data",
                                    storage_format).paths:
                with self.subTest(live=live.name):
                    with self.assertRaises(ValidationError):
                        self.service.export_csv(live, start, end)
        self.assertEqual(self.ledger_bytes(), before)
        with self.assertRaises(NotFoundError):
            self.service.export_csv(self.dir / "no" / "x.csv", start, end)

    def test_export_failure_leaves_no_file(self) -> None:
        self.seed()
        out = self.dir / "fail.csv"
        start, end = build_export_range(month="2026-12")
        with mock.patch.object(atomic.os, "replace",
                               side_effect=OSError(28, "No space")):
            with self.assertRaises(StorageError):
                self.service.export_csv(out, start, end)
        self.assertFalse(out.exists())
        self.assertEqual([p.name for p in self.dir.iterdir()
                          if p.name.startswith(".fail")], [])

    def test_round_trip_across_formats(self) -> None:
        self.seed()
        out = self.dir / "all.csv"
        start, end = build_export_range(date_from="2000-01-01",
                                        date_to="2099-12-31")
        self.assertEqual(self.service.export_csv(out, start, end), 5)
        other_format = (StorageFormat.CSV
                        if self.FORMAT is StorageFormat.JSONL
                        else StorageFormat.JSONL)
        other = self.open_service(other_format)
        other.add_category("식비")
        self.assertEqual(other.import_csv(out), 5)
        self.assertEqual(self.contents(other), self.contents(self.service))
        back = self.dir / "back.csv"
        other.export_csv(back, start, end)
        self.assertEqual(back.read_bytes(), out.read_bytes())


class JsonlInterchangeTests(InterchangeContract, unittest.TestCase):
    FORMAT = StorageFormat.JSONL


class CsvInterchangeTests(InterchangeContract, unittest.TestCase):
    FORMAT = StorageFormat.CSV


class ImportBoundTests(TempDirMixin, unittest.TestCase):
    def test_service_respects_module_bound(self) -> None:
        directory = self.make_tmp()
        ledger = open_ledger(directory / "data", "jsonl")
        ledger.initialize()
        service = BudgetService(ledger)
        service.add_category("a")
        source = directory / "in.csv"
        source.write_text(HEADER + "2026-12-18,expense,a,1,,\n" * 3,
                          encoding="utf-8")
        with mock.patch.object(interchange, "MAX_IMPORT_ROWS", 2):
            with self.assertRaises(ValidationError) as caught:
                service.import_csv(source)
        self.assertIn("more than 2", caught.exception.message)
        self.assertEqual(list(service.list_transactions()), [])


if __name__ == "__main__":
    unittest.main()
