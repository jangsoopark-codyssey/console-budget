"""CLI tests: subprocesses on both backends plus in-process edge cases.

Every run passes an explicit temporary --data-dir; the repository's
database/ directory is never used.
"""

import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any
import unittest
from unittest import mock

import budget_app
from budget_app import cli
from budget_app.storage import open_ledger

ROOT = Path(__file__).resolve().parents[1]
NO_POSIX_PERMISSIONS = os.name == "nt" or (
    hasattr(os, "geteuid") and os.geteuid() == 0
)
SRC = ROOT / "src"

HELP_ROUTES = [
    [],
    ["add"],
    ["list"],
    ["search"],
    ["update"],
    ["delete"],
    ["budget"],
    ["budget", "set"],
    ["budget", "get"],
    ["summary"],
    ["import"],
    ["export"],
    ["convert"],
    ["backup"],
    ["recurring"],
    ["recurring", "add"],
    ["recurring", "list"],
    ["recurring", "remove"],
    ["recurring", "generate"],
    ["category"],
    ["category", "add"],
    ["category", "list"],
    ["category", "remove"],
]


def run_cli(
    args: list[str], stdin: str = "", cwd: Path | None = None
) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SRC)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, "-m", "budget_app", *args],
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        cwd=cwd or ROOT,
        timeout=60,
    )


class HelpTests(unittest.TestCase):
    def test_usage_names_the_module_invocation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            result = run_cli(["--data-dir", str(data), "--help"])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(
                result.stdout.startswith("usage: python -m budget_app ")
            )
            self.assertFalse(data.exists())

    def test_version_option(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            result = run_cli(["--data-dir", str(data), "--version"])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                result.stdout.strip(),
                f"python -m budget_app {budget_app.__version__}",
            )
            self.assertFalse(data.exists())

    def test_every_route_has_help_and_touches_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            for route in HELP_ROUTES:
                with self.subTest(route=route):
                    result = run_cli(["--data-dir", str(data), *route,
                                      "--help"])
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("usage:", result.stdout)
                    self.assertEqual(result.stderr, "")
            self.assertFalse(data.exists())

    def test_usage_errors_exit_2_with_hint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            for args in ([], ["category"], ["bogus"],
                         ["list", "--limit", "0"], ["list", "--limit", "x"],
                         ["--format", "xml", "list"], ["list", "-n", "3"],
                         ["search", "--from", "2026-13-01"],
                         ["search", "--type", "spend"],
                         ["update", "--amount", "5"],
                         ["update", "--id", "x", "--amount", "1.5"],
                         ["update", "--id", "x", "--date", "2026-02-30"],
                         ["delete"], ["budget"],
                         ["budget", "set", "--month", "2026-12"],
                         ["budget", "set", "--month", "2026-12",
                          "--amount", "0"],
                         ["budget", "get", "--month", "12-2026"],
                         ["summary"], ["summary", "--month", "2026-12",
                                       "--top", "0"],
                         ["import"], ["export", "--month", "2026-12"],
                         ["export", "--out", "x.csv"],
                         ["export", "--out", "x.csv", "--from",
                          "2026-12-01"],
                         ["export", "--out", "x.csv", "--month", "2026-12",
                          "--to", "2026-12-31"],
                         ["export", "--out", "x.csv", "--from",
                          "2026-12-31", "--to", "2026-12-01"],
                         ["recurring"], ["recurring", "remove"],
                         ["recurring", "generate", "--month", "2026-2"],
                         ["backup", "--now"]):
                with self.subTest(args=args):
                    result = run_cli(["--data-dir", str(data), *args])
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("error:", result.stderr)
                    self.assertIn("hint:", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
            self.assertFalse(data.exists())


class CliContract:
    FORMAT: str
    assertEqual: Any
    assertIn: Any
    assertNotIn: Any
    assertTrue: Any
    subTest: Any
    assertFalse: Any
    assertRegex: Any
    addCleanup: Any

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.data = Path(self._tmp.name) / "data"

    def cli(self, *args: str, stdin: str = ""
            ) -> subprocess.CompletedProcess:
        return run_cli(
            ["--data-dir", str(self.data), "--format", self.FORMAT, *args],
            stdin=stdin,
        )

    def ok(self, *args: str, stdin: str = "") -> str:
        result = self.cli(*args, stdin=stdin)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def add_tx(self, date: str, category: str = "식비",
               amount: str = "1000", memo: str = "", tags: str = "",
               kind: str = "expense") -> str:
        out = self.ok("add", stdin="\n".join(
            [date, kind, category, amount, memo, tags]) + "\n")
        self.assertRegex(out, r"Added transaction \S+")
        return out.split("Added transaction ")[1].split()[0]

    def files(self) -> dict[str, bytes]:
        directory = self.data / self.FORMAT
        return {p.name: p.read_bytes() for p in directory.iterdir()}

    def test_category_add_list_remove(self) -> None:
        self.assertIn("No categories registered", self.ok("category",
                                                          "list"))
        self.assertIn("'식비'", self.ok("category", "add",
                                         stdin=" 식비 \n"))
        self.ok("category", "add", stdin="food\n")
        listed = self.ok("category", "list").splitlines()
        self.assertEqual(listed[:2], ["식비", "food"])

        duplicate = self.cli("category", "add", stdin="food\n")
        self.assertEqual(duplicate.returncode, 2)
        self.assertIn("already exists", duplicate.stderr)

        missing = self.cli("category", "remove", stdin="nope\n")
        self.assertEqual(missing.returncode, 2)
        self.assertIn("hint:", missing.stderr)

        self.ok("category", "remove", stdin="food\n")
        self.assertNotIn("food", self.ok("category", "list"))

    def test_empty_name_reprompts(self) -> None:
        out = self.cli("category", "add", stdin="\n  \nrent\n")
        self.assertEqual(out.returncode, 0)
        self.assertEqual(out.stderr.count("Category name is empty"), 2)

    def test_add_requires_category_registry(self) -> None:
        result = self.cli("add", stdin="2026-12-01\nexpense\n")
        self.assertEqual(result.returncode, 2)
        self.assertIn("category add", result.stderr)

    def test_add_list_and_restart(self) -> None:
        self.ok("category", "add", stdin="식비\n")
        first = self.add_tx("2026-12-05", memo='점심, "맛집"',
                            tags="meal, lunch")
        second = self.add_tx("2026-12-20", amount="25000")
        third = self.add_tx("2026-11-30", kind="income", amount="7")
        self.assertEqual(len({first, second, third}), 3)

        listing = self.ok("list").splitlines()
        order = [line.split()[0] for line in listing[2:5]]
        self.assertEqual(order, [second, first, third])
        self.assertIn("25,000", listing[2])
        self.assertIn('점심, "맛집"', listing[3])
        self.assertIn("meal,lunch", listing[3])
        self.assertIn("3 transaction(s)", listing[-1])

        limited = self.ok("list", "--limit", "1").splitlines()
        self.assertEqual(limited[2].split()[0], second)
        self.assertIn("1 transaction(s)", limited[-1])

    def test_add_reprompts_invalid_fields(self) -> None:
        self.ok("category", "add", stdin="식비\n")
        stdin = "\n".join([
            "2026-02-29", "2028-02-29", "spend", "income", "unknown",
            "식비", "-5", "0", "1.5", "3000000", "", "",
        ]) + "\n"
        result = self.cli("add", stdin=stdin)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr.count("error:"), 6)
        self.assertIn("2028-02-29 income 식비 3,000,000 KRW",
                      result.stdout)

    def test_add_default_date_is_today(self) -> None:
        self.ok("category", "add", stdin="식비\n")
        out = self.ok("add", stdin="\nexpense\n식비\n10\n\n\n")
        self.assertRegex(out, r"\d{4}-\d{2}-\d{2} expense")

    def test_eof_mid_add_writes_nothing(self) -> None:
        self.ok("category", "add", stdin="식비\n")
        before = self.files()
        result = self.cli("add", stdin="2026-12-01\nexpense\n식비\n")
        self.assertEqual(result.returncode, 2)
        self.assertIn("nothing was saved", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.files(), before)

    def test_remove_category_in_use_blocked(self) -> None:
        self.ok("category", "add", stdin="식비\n")
        self.add_tx("2026-12-01")
        before = self.files()
        result = self.cli("category", "remove", stdin="식비\n")
        self.assertEqual(result.returncode, 2)
        self.assertIn("used by transactions", result.stderr)
        self.assertEqual(self.files(), before)

    def test_empty_list(self) -> None:
        self.assertIn("No transactions", self.ok("list"))

    def test_corrupt_storage_exit_1(self) -> None:
        self.ok("category", "list")
        name = f"transactions.{self.FORMAT}"
        (self.data / self.FORMAT / name).write_text(
            "garbage,\n", encoding="utf-8"
        )
        result = self.cli("list")
        self.assertEqual(result.returncode, 1)
        self.assertIn(name, result.stderr)
        self.assertIn("hint:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_formats_are_independent_ledgers(self) -> None:
        self.ok("category", "add", stdin="식비\n")
        other = "csv" if self.FORMAT == "jsonl" else "jsonl"
        self.assertFalse((self.data / other).exists())
        result = run_cli(["--data-dir", str(self.data), "--format", other,
                          "category", "list"])
        self.assertIn("No categories registered", result.stdout)

    def seed(self) -> dict[str, str]:
        self.ok("category", "add", stdin="식비\n")
        self.ok("category", "add", stdin="월급\n")
        return {
            "lunch": self.add_tx("2026-12-05", memo="점심 Lunch",
                                 tags="meal,lunch", amount="15000"),
            "salary": self.add_tx("2026-12-01", category="월급",
                                  kind="income", amount="3000000"),
            "late": self.add_tx("2026-12-31", memo="LUNCH box",
                                tags="meal"),
            "nov": self.add_tx("2026-11-30", memo="lunch"),
        }

    def search_ids(self, *args: str) -> list[str]:
        out = self.ok("search", *args)
        ids = set(self.seeded.values())
        return [line.split()[0] for line in out.splitlines()
                if line and line.split()[0] in ids]

    def test_search_combined_filters(self) -> None:
        self.seeded = rows = self.seed()
        self.assertEqual(
            self.search_ids("--from", "2026-12-01", "--to", "2026-12-31"),
            [rows["late"], rows["lunch"], rows["salary"]],
        )
        self.assertEqual(
            self.search_ids("--q", "lunch", "--tag", "meal", "--type",
                            "expense", "--category", "식비", "--to",
                            "2026-12-30"),
            [rows["lunch"]],
        )
        self.assertEqual(self.search_ids("--type", "income"),
                         [rows["salary"]])
        self.assertEqual(len(self.search_ids()), 4)
        empty = self.ok("search", "--tag", "nothing")
        self.assertIn("No matching transactions", empty)
        reversed_range = self.cli("search", "--from", "2026-12-02",
                                  "--to", "2026-12-01")
        self.assertEqual(reversed_range.returncode, 2)
        self.assertIn("hint:", reversed_range.stderr)

    def test_update_and_delete(self) -> None:
        self.seeded = rows = self.seed()
        out = self.ok("update", "--id", rows["nov"], "--date",
                      "2027-01-01", "--amount", "999", "--memo", "",
                      "--tags", "x, y")
        self.assertIn(f"Updated transaction {rows['nov']}", out)
        listing = self.ok("list").splitlines()
        self.assertTrue(listing[2].startswith(rows["nov"]))
        self.assertIn("999", listing[2])
        self.assertIn("x,y", listing[2])

        before = self.files()
        for args, text in (
            (["update", "--id", rows["nov"]], "No changes"),
            (["update", "--id", "missing", "--amount", "5"],
             "does not exist"),
            (["update", "--id", rows["nov"], "--category", "nope"],
             "not registered"),
            (["delete", "--id", "missing"], "does not exist"),
        ):
            with self.subTest(args=args):
                result = self.cli(*args)
                self.assertEqual(result.returncode, 2)
                self.assertIn(text, result.stderr)
                self.assertIn("hint:", result.stderr)
        self.assertEqual(self.files(), before)

        out = self.ok("delete", "--id", rows["lunch"])
        self.assertIn(f"Deleted transaction {rows['lunch']}", out)
        self.assertNotIn(rows["lunch"], self.ok("list"))
        self.assertEqual(self.cli("delete", "--id",
                                  rows["lunch"]).returncode, 2)

    def test_budget_and_summary(self) -> None:
        self.assertIn("No budget set",
                      self.ok("budget", "get", "--month", "2026-12"))
        self.assertIn("500,000", self.ok("budget", "set", "--month",
                                         "2026-12", "--amount", "500000"))
        out = self.ok("budget", "set", "--month", "2026-12", "--amount",
                      "20000")
        self.assertIn("was 500,000", out)
        self.assertIn("20,000", self.ok("budget", "get", "--month",
                                        "2026-12"))

        self.ok("category", "add", stdin="식비\n")
        self.ok("category", "add", stdin="교통\n")
        self.add_tx("2026-12-05", amount="15000")
        self.add_tx("2026-12-06", category="교통", amount="5000")
        self.add_tx("2026-12-07", kind="income", amount="100000")
        out = self.ok("summary", "--month", "2026-12", "--top", "1")
        self.assertIn("100,000", out)
        self.assertIn("80,000", out)
        self.assertIn("식비", out)
        self.assertNotIn("교통", out)
        self.assertIn("100.0%", out)
        self.assertNotIn("WARNING", out)

        self.add_tx("2026-12-08", amount="1")
        out = self.ok("summary", "--month", "2026-12")
        self.assertIn("교통", out)
        self.assertIn("WARNING", out)
        self.assertIn("exceed the budget by 1 KRW", out)

        empty = self.ok("summary", "--month", "2030-01")
        self.assertIn("No transactions recorded in 2030-01", empty)
        self.assertIn("No budget set", empty)

    def test_import_export_round_trip_between_formats(self) -> None:
        self.ok("category", "add", stdin="식비\n")
        self.add_tx("2026-12-05", memo='점심, "맛집"', tags="meal,lunch",
                    amount="15000")
        self.add_tx("2026-12-31", amount="1")
        self.add_tx("2027-01-01", amount="2")
        out_path = Path(self._tmp.name) / "dec.csv"
        out = self.ok("export", "--out", str(out_path), "--month",
                      "2026-12")
        self.assertIn("Exported 2 transaction(s)", out)
        again = self.cli("export", "--out", str(out_path), "--from",
                         "2026-12-01", "--to", "2026-12-31")
        self.assertEqual(again.returncode, 2)
        self.assertIn("already exists", again.stderr)

        other = "csv" if self.FORMAT == "jsonl" else "jsonl"
        base = ["--data-dir", str(self.data), "--format", other]
        missing_category = run_cli([*base, "import", "--from",
                                    str(out_path)])
        self.assertEqual(missing_category.returncode, 2)
        self.assertIn("not registered", missing_category.stderr)
        self.assertIn("line 2", missing_category.stderr)
        run_cli([*base, "category", "add"], stdin="식비\n")
        imported = run_cli([*base, "import", "--from", str(out_path)])
        self.assertEqual(imported.returncode, 0, imported.stderr)
        self.assertIn("imported=2 skipped=0", imported.stdout)
        listing = run_cli([*base, "list"]).stdout
        self.assertIn('점심, "맛집"', listing)
        self.assertIn("meal,lunch", listing)

        live = self.data / self.FORMAT / f"transactions.{self.FORMAT}"
        before = live.read_bytes()
        refused = self.cli("export", "--out", str(live), "--month",
                           "2026-12")
        self.assertEqual(refused.returncode, 2)
        self.assertEqual(live.read_bytes(), before)

    def test_every_data_command_reports_corruption_cleanly(self) -> None:
        self.ok("category", "add", stdin="식비\n")
        self.ok("category", "add", stdin="미사용\n")
        tx_id = self.add_tx("2026-12-01")
        export_path = Path(self._tmp.name) / "c.csv"
        source = Path(self._tmp.name) / "in.csv"
        source.write_text("date,type,category,amount\n"
                          "2026-12-02,expense,식비,1\n", encoding="utf-8")
        live = self.data / self.FORMAT / f"transactions.{self.FORMAT}"
        with live.open("a", encoding="utf-8", newline="") as handle:
            handle.write("corrupt\n")
        before = self.files()
        commands: list[tuple[list[str], str]] = [
            (["list"], ""),
            (["search"], ""),
            (["summary", "--month", "2026-12"], ""),
            (["update", "--id", tx_id, "--amount", "2"], ""),
            (["delete", "--id", tx_id], ""),
            (["import", "--from", str(source)], ""),
            (["export", "--out", str(export_path), "--month", "2026-12"],
             ""),
            # Unused category: the in-use scan must read the whole file.
            (["category", "remove"], "미사용\n"),
            (["add"], "2026-12-03\nexpense\n식비\n5\n\n\n"),
        ]
        for args, stdin in commands:
            with self.subTest(args=args):
                result = self.cli(*args, stdin=stdin)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("error:", result.stderr)
                self.assertIn("hint:", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.files(), before)
        self.assertFalse(export_path.exists())


class JsonlCliTests(CliContract, unittest.TestCase):
    FORMAT = "jsonl"

    def test_jsonl_is_default_format(self) -> None:
        run_cli(["--data-dir", str(self.data), "category", "list"])
        self.assertTrue((self.data / "jsonl" / "categories.jsonl").exists())
        self.assertFalse((self.data / "csv").exists())


class CsvCliTests(CliContract, unittest.TestCase):
    FORMAT = "csv"


class DataDirTests(unittest.TestCase):
    def test_relative_data_dir_resolves_from_cwd(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli(["--data-dir", "rel", "category", "list"],
                             cwd=Path(tmp))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((Path(tmp) / "rel" / "jsonl").is_dir())

    def test_unusable_data_dir_exit_1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / "file"
            blocker.write_text("x", encoding="utf-8")
            result = run_cli(["--data-dir", str(blocker), "list"])
            self.assertEqual(result.returncode, 1)
            self.assertIn("--data-dir", result.stderr)
            self.assertNotIn("Traceback", result.stderr)


class InProcessTests(unittest.TestCase):
    """Edge cases that are awkward to drive through a subprocess."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.data = self._tmp.name

    def main(self, *args: str, answers: list[Any] | None = None
             ) -> tuple[int, str, str]:
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch("builtins.input", side_effect=answers or []), \
                contextlib.redirect_stdout(stdout), \
                contextlib.redirect_stderr(stderr):
            code = cli.main(["--data-dir", self.data, *args])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_keyboard_interrupt_exit_130_no_write(self) -> None:
        self.assertEqual(self.main("category", "add", answers=["식비"])[0],
                         0)
        ledger = open_ledger(Path(self.data), "jsonl")
        before = [p.read_bytes() for p in ledger.paths]
        code, _, stderr = self.main(
            "add", answers=["2026-12-01", "expense", KeyboardInterrupt()]
        )
        self.assertEqual(code, 130)
        self.assertIn("Interrupted", stderr)
        self.assertEqual([p.read_bytes() for p in ledger.paths], before)

    def test_main_returns_codes_instead_of_exiting(self) -> None:
        code, stdout, _ = self.main("--help")
        self.assertEqual(code, 0)
        self.assertIn("usage:", stdout)
        self.assertEqual(self.main("list", "--limit", "-1")[0], 2)

    def test_default_data_dir_not_used_when_given(self) -> None:
        with mock.patch.object(cli, "default_data_dir") as default:
            self.main("list")
        default.assert_not_called()



@unittest.skipIf(NO_POSIX_PERMISSIONS, "POSIX bits as non-root")
class ReadOnlyLedgerCliTests(unittest.TestCase):
    def test_writes_are_refused_and_reads_still_work(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            base = ["--data-dir", str(data)]
            run_cli([*base, "category", "add"], stdin="식비\n")
            run_cli([*base, "add"],
                    stdin="2026-12-05\nexpense\n식비\n15000\n점심\n\n")
            ledger_dir = data / "jsonl"
            tx_path = ledger_dir / "transactions.jsonl"
            before = tx_path.read_bytes()
            os.chmod(tx_path, 0o444)
            try:
                added = run_cli(
                    [*base, "add"],
                    stdin="2026-12-24\nexpense\n식비\n9000\n케이크\n\n")
                self.assertEqual(added.returncode, 1)
                self.assertIn("write permission is denied for the file",
                              added.stderr)
                self.assertIn("hint:", added.stderr)
                self.assertNotIn("Traceback", added.stderr)
                listed = run_cli([*base, "list"])
                self.assertEqual(listed.returncode, 0, listed.stderr)
                self.assertIn("1 transaction(s) shown", listed.stdout)
            finally:
                os.chmod(tx_path, 0o600)
            self.assertEqual(tx_path.read_bytes(), before)
            os.chmod(ledger_dir, 0o555)
            try:
                refused = run_cli([*base, "category", "add"],
                                  stdin="교통\n")
                self.assertEqual(refused.returncode, 1)
                self.assertIn("denied for the directory", refused.stderr)
            finally:
                os.chmod(ledger_dir, 0o755)
            self.assertEqual(
                sorted(p.name for p in ledger_dir.iterdir()),
                ["budgets.jsonl", "categories.jsonl", "recurring.jsonl",
                 "transactions.jsonl"],
            )

if __name__ == "__main__":
    unittest.main()
