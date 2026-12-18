"""Tests for the CLI error decorator and console formatting."""

import contextlib
import datetime
import io
import unittest

from budget_app import cli
from budget_app.decorators import cli_errors
from budget_app.errors import (
    EXIT_INTERRUPTED,
    EXIT_OK,
    EXIT_OPERATIONAL,
    EXIT_USAGE,
    NotFoundError,
    StorageError,
)
from budget_app.formatting import (
    display_width,
    format_amount,
    iter_table_pages,
    render_table,
    render_transactions,
)
from budget_app.formatting import render_summary
from budget_app.models import (
    Budget,
    CategoryTotal,
    MonthlySummary,
    Transaction,
    TransactionType,
)


def call(func: object) -> tuple[int, str]:
    stderr = io.StringIO()
    with contextlib.redirect_stderr(stderr):
        code = func()  # type: ignore[operator]
    return code, stderr.getvalue()


class CliErrorsDecoratorTests(unittest.TestCase):
    def test_wraps_preserves_metadata_and_success(self) -> None:
        @cli_errors
        def handler() -> int:
            """Doc."""
            return EXIT_OK

        self.assertEqual(handler.__name__, "handler")
        self.assertEqual(handler.__doc__, "Doc.")
        self.assertEqual(handler(), EXIT_OK)

    def test_applied_to_cli_dispatch(self) -> None:
        self.assertTrue(hasattr(cli.run, "__wrapped__"))

    def test_maps_exceptions(self) -> None:
        cases = [
            (NotFoundError("gone", "look elsewhere"), EXIT_USAGE,
             "look elsewhere"),
            (StorageError("disk", "fix it"), EXIT_OPERATIONAL, "fix it"),
            (KeyboardInterrupt(), EXIT_INTERRUPTED, "nothing was saved"),
            (EOFError(), EXIT_USAGE, "nothing was saved"),
            (RuntimeError("bug"), EXIT_OPERATIONAL, "RuntimeError"),
        ]
        for error, expected_code, expected_text in cases:
            with self.subTest(error=type(error).__name__):
                @cli_errors
                def handler() -> int:
                    raise error

                code, stderr = call(handler)
                self.assertEqual(code, expected_code)
                self.assertIn(expected_text, stderr)
                self.assertIn("error:", stderr)
                self.assertNotIn("Traceback", stderr)


class FormattingTests(unittest.TestCase):
    def test_display_width(self) -> None:
        self.assertEqual(display_width("abc"), 3)
        self.assertEqual(display_width("식비"), 4)
        self.assertEqual(display_width("ｆｕｌｌ"), 8)
        self.assertEqual(display_width("e\u0301"), 1)

    def test_format_amount(self) -> None:
        self.assertEqual(format_amount(1500000), "1,500,000")
        self.assertEqual(format_amount(7), "7")

    def test_table_columns_align_with_korean(self) -> None:
        lines = render_table(
            ["Name", "Amount"], [["식비", "1,000"], ["food", "25,000"]]
        )
        widths = {display_width(line) for line in lines}
        self.assertEqual(len(widths), 1)
        self.assertTrue(lines[2].endswith(" 1,000"))

    def test_render_transactions(self) -> None:
        transaction = Transaction(
            "id-1", datetime.date(2026, 12, 18), TransactionType.INCOME,
            "월급", 3000000, "12월", ("salary", "fixed"),
        )
        lines = render_transactions([transaction])
        self.assertIn("ID", lines[0])
        self.assertIn("3,000,000", lines[2])
        self.assertIn("salary,fixed", lines[2])

    def test_pages_are_lazy_and_bounded(self) -> None:
        pulled: list[int] = []

        def rows():  # type: ignore[no-untyped-def]
            for number in range(5):
                pulled.append(number)
                yield [str(number)]

        lines = iter_table_pages(["N"], rows(), page_size=2)
        first_page = [next(lines) for _ in range(4)]
        self.assertEqual(first_page, ["N", "-", "0", "1"])
        self.assertEqual(pulled, [0, 1])
        rest = list(lines)
        self.assertEqual(rest, ["", "N", "-", "2", "3", "", "N", "-",
                                "4"])
        self.assertEqual(list(iter_table_pages(["N"], [])), [])

    def test_render_summary_sections(self) -> None:
        summary = MonthlySummary(
            "2026-12", 1000, 1500, 3,
            (CategoryTotal("식비", 1000), CategoryTotal("bus", 500)),
            Budget("2026-12", 1200),
        )
        text = "\n".join(render_summary(summary))
        self.assertIn("Balance", text)
        self.assertIn("-500", text)
        self.assertIn("66.7%", text)
        self.assertIn("125.0%", text)
        self.assertIn("WARNING", text)
        empty = MonthlySummary("2026-01", 0, 0, 0, (), None)
        text = "\n".join(render_summary(empty))
        self.assertIn("No transactions recorded", text)
        self.assertIn("No expenses", text)
        self.assertIn("No budget set", text)


if __name__ == "__main__":
    unittest.main()
