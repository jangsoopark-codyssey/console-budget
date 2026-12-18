"""Unit tests for domain validation and models."""

import dataclasses
import datetime
import unittest

from budget_app.errors import EXIT_USAGE, ValidationError
from budget_app.models import Transaction, TransactionType
from budget_app.validation import (
    build_budget,
    build_criteria,
    build_transaction,
    new_transaction_id,
    parse_amount,
    parse_category_name,
    parse_date,
    parse_memo,
    parse_month,
    parse_tags,
    parse_transaction_id,
    parse_type,
)


class DateTests(unittest.TestCase):
    def test_valid_dates_including_leap_day(self) -> None:
        self.assertEqual(
            parse_date("2028-02-29"), datetime.date(2028, 2, 29)
        )
        self.assertEqual(
            parse_date("2026-12-31"), datetime.date(2026, 12, 31)
        )

    def test_rejects_invalid_or_noncanonical_dates(self) -> None:
        for value in (
            "2026-02-29",
            "2026-13-01",
            "2026-04-31",
            "2026-1-5",
            "20261218",
            "2026/12/18",
            " 2026-12-18",
            "2026-12-18T00:00",
            "0000-01-01",
            "",
            None,
            20261218,
        ):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError) as caught:
                    parse_date(value)
                self.assertTrue(caught.exception.hint)
                self.assertEqual(caught.exception.exit_code, EXIT_USAGE)


class MonthTests(unittest.TestCase):
    def test_valid_month(self) -> None:
        self.assertEqual(parse_month("2026-12"), "2026-12")
        self.assertEqual(parse_month("2026-01"), "2026-01")

    def test_rejects_invalid_months(self) -> None:
        for value in ("2026-13", "2026-00", "2026-1", "202612", "0000-01",
                      "2026-12-01", "", None):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    parse_month(value)


class TypeTests(unittest.TestCase):
    def test_valid_types(self) -> None:
        self.assertIs(parse_type("income"), TransactionType.INCOME)
        self.assertIs(parse_type("expense"), TransactionType.EXPENSE)

    def test_rejects_other_values(self) -> None:
        for value in ("Income", "EXPENSE", " expense", "transfer", "", 1):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    parse_type(value)


class AmountTests(unittest.TestCase):
    def test_valid_amounts(self) -> None:
        self.assertEqual(parse_amount("15000"), 15000)
        self.assertEqual(parse_amount("1"), 1)
        self.assertEqual(parse_amount(42), 42)

    def test_rejects_non_positive_or_non_integer(self) -> None:
        for value in ("0", "-1", "1.5", "015", "1,000", "+5", "abc", "",
                      " 5", 0, -3, 1.0, True, None):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    parse_amount(value)


class TextFieldTests(unittest.TestCase):
    def test_category_name_trimmed_and_case_sensitive(self) -> None:
        self.assertEqual(parse_category_name("  식비 "), "식비")
        self.assertEqual(parse_category_name("Food"), "Food")
        self.assertNotEqual(parse_category_name("food"), "Food")

    def test_category_name_rejects_empty_and_control(self) -> None:
        for value in ("", "   ", "a\nb", "\t", None):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    parse_category_name(value)

    def test_memo_optional_and_single_line(self) -> None:
        self.assertEqual(parse_memo(None), "")
        self.assertEqual(parse_memo("  점심, \"맛집\" "), "점심, \"맛집\"")
        with self.assertRaises(ValidationError):
            parse_memo("line1\nline2")

    def test_tags_normalized(self) -> None:
        self.assertEqual(parse_tags(" meal, lunch ,,meal, "),
                         ("meal", "lunch"))
        self.assertEqual(parse_tags(""), ())
        self.assertEqual(parse_tags(None), ())
        self.assertEqual(parse_tags(["a", " b", "a"]), ("a", "b"))

    def test_tags_reject_comma_items_and_bad_types(self) -> None:
        for value in (["a,b"], [1], 5):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    parse_tags(value)

    def test_transaction_id(self) -> None:
        generated = new_transaction_id()
        self.assertEqual(parse_transaction_id(generated), generated)
        self.assertNotEqual(generated, new_transaction_id())
        for value in ("", " ", " x", "a,b", "a\nb", None):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    parse_transaction_id(value)


class BuildTests(unittest.TestCase):
    def test_build_transaction(self) -> None:
        transaction = build_transaction(
            id="t1", date="2026-12-18", type="expense", category=" food ",
            amount="15000", memo=" 점심 ", tags="meal,lunch",
        )
        self.assertEqual(
            transaction,
            Transaction("t1", datetime.date(2026, 12, 18),
                        TransactionType.EXPENSE, "food", 15000, "점심",
                        ("meal", "lunch")),
        )
        self.assertEqual(transaction.sort_key, ("2026-12-18", "t1"))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            transaction.amount = 1  # type: ignore[misc]

    def test_build_budget(self) -> None:
        self.assertEqual(build_budget("2026-12", "500000").amount, 500000)
        with self.assertRaises(ValidationError):
            build_budget("2026-12", "0")
        with self.assertRaises(ValidationError):
            build_budget("2026-12-01", "1")


class CriteriaTests(unittest.TestCase):
    def test_build_and_match(self) -> None:
        criteria = build_criteria(
            date_from="2026-12-01", date_to="2026-12-31", category="food",
            type="expense", keyword=" LUNCH ", tag=" meal ",
        )
        self.assertEqual(criteria.keyword, "lunch")
        self.assertEqual(criteria.tag, "meal")
        hit = build_transaction(
            id="a", date="2026-12-31", type="expense", category="food",
            amount=1, memo="Big Lunch", tags="x,meal",
        )
        self.assertTrue(criteria.matches(hit))
        for change in ({"date": "2027-01-01"}, {"type": "income"},
                       {"category": "Food"}, {"memo": "dinner"},
                       {"tags": "meals"}):
            with self.subTest(change=change):
                fields = {"id": "a", "date": "2026-12-31",
                          "type": "expense", "category": "food",
                          "amount": 1, "memo": "Big Lunch",
                          "tags": "x,meal"}
                fields.update(change)
                self.assertFalse(
                    criteria.matches(build_transaction(**fields))
                )

    def test_same_day_range_allowed_reversed_rejected(self) -> None:
        build_criteria(date_from="2026-12-01", date_to="2026-12-01")
        with self.assertRaises(ValidationError):
            build_criteria(date_from="2026-12-02", date_to="2026-12-01")

    def test_invalid_filters(self) -> None:
        for filters in ({"keyword": "  "}, {"tag": ""}, {"tag": "a,b"},
                        {"type": "spend"}, {"date_from": "2026-1-1"},
                        {"category": " "}):
            with self.subTest(filters=filters):
                with self.assertRaises(ValidationError):
                    build_criteria(**filters)


if __name__ == "__main__":
    unittest.main()
