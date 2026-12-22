"""End-to-end validation of every B2-1 mandatory and bonus feature.

The validation drives the real CLI (``python -m budget_app``) in
subprocesses with predefined data and interactive answers, inside a new
temporary data directory, and asserts every exit code and output. It
never imports the application, never touches the repository's
``database/`` directory and needs no user input unless ``--pause`` is
given. For a readable presentation use ``scripts/val.py`` instead.

Usage (from the repository root)::

    python3 scripts/validation.py               # both backends (default)
    python3 scripts/validation.py --format csv  # one backend
    python3 scripts/validation.py --pause       # press Enter between steps
    python3 scripts/validation.py --keep-data   # keep the generated ledgers

Exit status: 0 if every assertion passed, 1 if any unexpected result
occurred, 2 for invalid options, 130 if interrupted.
"""

import argparse
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
FORMATS = ("jsonl", "csv")
UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
UUID_ROW = re.compile(rf"^({UUID})\s")
LEDGER_FILES = ("transactions", "categories", "budgets", "recurring")
RULE = "=" * 78
THIN = "-" * 78
MISSING_ID = "00000000-0000-4000-8000-000000000000"

# Predefined transactions: key -> interactive answers for `add`
# (date, type, category, amount, memo, tags).
TRANSACTIONS: dict[str, tuple[str, str, str, str, str, str]] = {
    "T1": ("2026-12-01", "income", "월급", "3000000", "12월 급여", "salary"),
    "T2": ("2026-12-05", "expense", "식비", "15000", "점심 Lunch",
           "meal, lunch,meal"),
    "T3": ("2026-12-05", "expense", "교통", "1250", "버스", "transport"),
    "T4": ("2026-12-20", "expense", "식비", "32000", "저녁 회식",
           "meal,dinner"),
    "T5": ("2026-12-31", "expense", "교통", "45750", '택시, "심야"',
           "transport,night"),
    "T6": ("2026-11-30", "expense", "식비", "9000", "lunch box", "meal"),
    "T7": ("2027-01-02", "expense", "주거", "600000", "1월 관리비", "home"),
    "T8": ("2026-12-10", "expense", "구독", "9900", "OTT", "subscription"),
}
CATEGORIES = ("식비", "교통", "월급", "주거", "구독", "임시")
IMPORT_CSV = (
    "amount,date,type,category,memo\n"
    "8000,2027-01-10,expense,식비,\"점심, 도시락\"\n"
    "3100000,2027-01-25,income,월급,1월 급여\n"
)
BAD_IMPORT_CSV = (
    "date,type,category,amount,memo,tags\n"
    "2027-01-11,expense,식비,5000,valid row,\n"
    "2027-02-30,expense,식비,5000,,\n"
    "2027-01-12,transfer,식비,5000,,\n"
    "2027-01-13,expense,미등록,5000,,\n"
    "2027-01-14,expense,식비,0,,\n"
)

# Internal requirements proven by automated tests (step 22).
INTERNAL_TESTS: dict[str, tuple[str, ...]] = {
    "Lazy generator reads (list/search/summary/paging)": (
        "tests.test_storage.{F}StorageTests.test_iteration_is_lazy",
        "tests.test_services.{F}ServiceTests."
        "test_list_reads_at_most_limit_records",
        "tests.test_services.{F}ServiceTests."
        "test_search_yields_before_end_of_file",
        "tests.test_services.{F}ServiceTests."
        "test_search_stops_after_from_bound",
        "tests.test_services.{F}ServiceTests."
        "test_summary_stops_before_older_months",
        "tests.test_decorators_formatting.FormattingTests."
        "test_pages_are_lazy_and_bounded",
    ),
    "Atomic writes and failure recovery": (
        "tests.test_atomic",
        "tests.test_bonus.AtomicHardeningTests",
        "tests.test_storage.{F}StorageTests."
        "test_failed_replace_preserves_original_and_cleans_temp",
        "tests.test_services.{F}ServiceTests."
        "test_failed_commit_keeps_original",
        "tests.test_interchange.{F}InterchangeTests."
        "test_import_commit_failure_preserves_ledger",
        "tests.test_bonus.{F}BonusTests.test_failed_backup_publishes_nothing",
    ),
    "Shared error decorator (functools.wraps, exit codes)": (
        "tests.test_decorators_formatting.CliErrorsDecoratorTests",
    ),
}

REQUIREMENTS = {
    "1": "M02", "2": "M05 M06", "3": "M15", "4": "M03 M04 M07",
    "5": "M08 B03", "6": "M09", "7": "M13", "8": "M14", "9": "M14",
    "10": "M10 M12", "11": "M11 M12", "12": "M15", "13": "M17 M18",
    "14": "M16 M18", "15": "M04 M20", "16": "B02", "17": "B02",
    "18": "B01", "19": "M05 M06", "20": "M06", "21": "M18",
    "22": "M08 M09 M12 M19 B04",
}


# -- results ---------------------------------------------------------------


@dataclass
class Run:
    """One finished CLI execution."""

    command: list[str]
    stdin: list[str]
    exit_code: int
    stdout: str
    stderr: str

    def ids(self) -> list[str]:
        """Transaction or rule IDs in table rows, in display order."""
        return [m.group(1) for line in self.stdout.splitlines()
                if (m := UUID_ROW.match(line))]

    def rows(self) -> list[list[str]]:
        """Table rows split into cells (two or more spaces)."""
        return [re.split(r"\s{2,}", line.strip())
                for line in self.stdout.splitlines() if UUID_ROW.match(line)]


@dataclass
class StepRecord:
    """Outcome of one numbered step."""

    number: str
    title: str
    status: str = "PASS"
    actions: int = 0
    expected_failures: int = 0
    failures: list[str] = field(default_factory=list)


class Report:
    """Collects step outcomes and prints the final summary."""

    def __init__(self) -> None:
        self.steps: list[StepRecord] = []

    @property
    def current(self) -> StepRecord:
        return self.steps[-1]

    def unexpected(self) -> list[str]:
        return [f"Step {s.number}: {f}" for s in self.steps
                for f in s.failures]


# -- presentation ----------------------------------------------------------


class Presenter:
    """Console output and optional manual pacing."""

    def __init__(self, pause: bool) -> None:
        self.pause = pause

    @staticmethod
    def show(text: str = "") -> None:
        print(text, flush=True)

    def block(self, label: str, text: str) -> None:
        lines = text.rstrip("\n").splitlines() or ["(empty)"]
        self.show(f"  {label}:")
        for line in lines:
            self.show(f"    | {line}")

    def wait(self) -> None:
        if not self.pause:
            return
        try:
            input("\n  [--pause] Press Enter for the next step "
                  "(Ctrl-C to stop) ...")
        except EOFError:
            self.show("\n  (stdin closed: continuing without pausing)")
            self.pause = False


def transcript(stdout: str, answers: Sequence[str]) -> tuple[str, str]:
    """Pair interactive prompts with the answers that were sent.

    Prompts are written without a newline, so they precede the first
    result line. Each prompt consumes one answer, including re-prompts.
    Returns (transcript, remaining stdout).
    """
    rest = stdout
    pairs: list[str] = []
    for answer in answers:
        cut = rest.find(": ")
        newline = rest.find("\n")
        if cut < 0 or (0 <= newline < cut):
            break
        pairs.append(f"{rest[:cut + 1]} {answer}")
        rest = rest[cut + 2:]
    return "\n".join(pairs), rest


# -- validation engine -----------------------------------------------------


Check = Callable[[Run], "str | None"]


class Validator:
    """Runs steps and actions against one temporary data directory."""

    def __init__(self, base: Path, presenter: Presenter,
                 report: Report) -> None:
        self.base = base
        self.data = base / "data"
        self.files = base / "files"
        self.files.mkdir(parents=True, exist_ok=True)
        self.p = presenter
        self.report = report
        self.env = dict(os.environ)
        self.env["PYTHONPATH"] = str(SRC)
        self.env["PYTHONIOENCODING"] = "utf-8"

    # -- low level ------------------------------------------------------

    def cli(self, args: Sequence[str], answers: Sequence[str] = (),
            data_dir: Path | None = None) -> Run:
        """Execute the CLI once in a new process."""
        command = [sys.executable, "-m", "budget_app", "--data-dir",
                   str(data_dir or self.data), *args]
        stdin = "".join(f"{answer}\n" for answer in answers)
        completed = subprocess.run(
            command, input=stdin, capture_output=True, text=True,
            encoding="utf-8", env=self.env, cwd=ROOT, timeout=120,
        )
        return Run(command, list(answers), completed.returncode,
                   completed.stdout, completed.stderr)

    def shown(self, command: Sequence[str]) -> str:
        """Readable command line: `budget` stands for the module call."""
        parts = list(command[3:])
        text = " ".join(
            f'"{part}"' if (" " in part or part == "") else part
            for part in parts
        )
        return "budget " + text.replace(str(self.base), "$WORK")

    def ledger_digest(self, fmt: str, data_dir: Path | None = None) -> str:
        """Hash of every ledger file of a backend (for 'unchanged')."""
        digest = hashlib.sha256()
        folder = (data_dir or self.data) / fmt
        for name in LEDGER_FILES:
            path = folder / f"{name}.{fmt}"
            digest.update(path.read_bytes() if path.exists() else b"-")
        return digest.hexdigest()

    # -- steps and actions ----------------------------------------------

    def step(self, number: str, title: str, purpose: str) -> None:
        if self.report.steps:
            self.p.wait()
        self.report.steps.append(StepRecord(number, title))
        self.p.show()
        self.p.show(RULE)
        self.p.show(f"STEP {number}: {title}")
        self.p.show(f"Purpose: {purpose}")
        reqs = REQUIREMENTS.get(number.split(".")[-1])
        if reqs:
            self.p.show(f"Requirements: {reqs}")
        self.p.show(RULE)

    def action(
        self,
        purpose: str,
        args: Sequence[str],
        *,
        expect: str,
        answers: Sequence[str] = (),
        exit_code: int = 0,
        out: Sequence[str] = (),
        err: Sequence[str] = (),
        check: Check | None = None,
        data_dir: Path | None = None,
    ) -> Run:
        """Run one command, display everything and assert the result."""
        run = self.cli(args, answers, data_dir)
        record = self.report.current
        record.actions += 1
        self.p.show()
        self.p.show(f"- {purpose}")
        self.p.show(f"  Command: {self.shown(run.command)}")
        if answers:
            self.p.block("Interactive input (predefined)",
                         "\n".join(a if a else "(empty line)"
                                   for a in answers))
            talk, rest = transcript(run.stdout, answers)
            if talk:
                self.p.block("Prompt transcript", talk)
            self.p.block("stdout", rest)
        else:
            self.p.block("stdout", run.stdout)
        self.p.block("stderr", run.stderr)
        self.p.show(f"  Expected: {expect}")
        problems = self.evaluate(run, exit_code, out, err, check)
        verdict = "PASS"
        if problems:
            verdict = "FAIL (unexpected)"
            record.status = "FAIL"
            record.failures.append(f"{purpose}: {'; '.join(problems)}")
        elif exit_code != 0:
            verdict = f"PASS (expected failure, exit {exit_code})"
            record.expected_failures += 1
        self.p.show(f"  Observed exit code: {run.exit_code}")
        self.p.show(f"  Result: {verdict}")
        for problem in problems:
            self.p.show(f"    !! {problem}")
        return run

    @staticmethod
    def evaluate(run: Run, exit_code: int, out: Sequence[str],
                 err: Sequence[str], check: Check | None) -> list[str]:
        problems: list[str] = []
        if run.exit_code != exit_code:
            problems.append(f"exit code {run.exit_code} != {exit_code}")
        for text in out:
            if text not in run.stdout:
                problems.append(f"stdout lacks {text!r}")
        for text in err:
            if text not in run.stderr:
                problems.append(f"stderr lacks {text!r}")
        if "Traceback" in run.stderr:
            problems.append("Python traceback on stderr")
        if exit_code != 0 and "hint:" not in run.stderr:
            problems.append("error without a 'hint:' line")
        if check is not None and not problems:
            message = check(run)
            if message:
                problems.append(message)
        return problems

    def inspect(self, purpose: str, expect: str,
                evidence: Callable[[], tuple[str, str | None]]) -> None:
        """Display a filesystem observation (no CLI call)."""
        record = self.report.current
        record.actions += 1
        text, problem = evidence()
        self.p.show()
        self.p.show(f"- {purpose}")
        self.p.block("Observed", text)
        self.p.show(f"  Expected: {expect}")
        if problem:
            record.status = "FAIL"
            record.failures.append(f"{purpose}: {problem}")
            self.p.show("  Result: FAIL (unexpected)")
            self.p.show(f"    !! {problem}")
        else:
            self.p.show("  Result: PASS")

    def skip(self, number: str, title: str, reason: str) -> None:
        self.report.steps.append(StepRecord(number, title, "SKIPPED"))
        self.p.show()
        self.p.show(RULE)
        self.p.show(f"STEP {number}: {title}")
        self.p.show(f"SKIPPED: {reason}")
        self.p.show(RULE)


# -- checks ----------------------------------------------------------------


def ids_equal(expected: Callable[[], list[str]], label: str) -> Check:
    """Table IDs must equal ``expected()`` in this exact order."""

    def check(run: Run) -> str | None:
        want = expected()
        got = run.ids()
        return None if got == want else f"{label}: got {got}, want {want}"

    return check


def dates_descending(run: Run) -> str | None:
    dates = [row[1] for row in run.rows()]
    if dates != sorted(dates, reverse=True):
        return f"dates not latest-first: {dates}"
    return None


def all_of(*checks: Check) -> Check:
    def check(run: Run) -> str | None:
        for item in checks:
            message = item(run)
            if message:
                return message
        return None

    return check


def matches(pattern: str) -> Check:
    regex = re.compile(pattern, re.MULTILINE)

    def check(run: Run) -> str | None:
        found = regex.search(run.stdout)
        return None if found else f"stdout does not match {pattern!r}"

    return check


# -- scenario --------------------------------------------------------------


class Scenario:
    """Steps 2-19 for one backend; IDs are captured as they appear."""

    def __init__(self, val: Validator, fmt: str, prefix: str = "") -> None:
        self.d = val
        self.fmt = fmt
        self.prefix = prefix
        self.ids: dict[str, str] = {}
        self.rules: dict[str, str] = {}

    def n(self, number: int) -> str:
        return f"{self.prefix}{number}"

    def a(self, purpose: str, args: Sequence[str], **kwargs: object
          ) -> Run:
        return self.d.action(purpose, ["--format", self.fmt, *args],
                             **kwargs)  # type: ignore[arg-type]

    def order(self, *keys: str) -> Callable[[], list[str]]:
        return lambda: [self.ids[key] for key in keys]

    def run(self) -> None:
        for number, method in enumerate(
            (self.initialize, self.categories, self.add_transactions,
             self.listing, self.search, self.summary, self.budgets,
             self.budget_usage, self.update, self.delete,
             self.category_removal, self.export, self.import_csv,
             self.invalid_input, self.recurring, self.recurring_duplicates,
             self.backup, self.persistence),
            start=2,
        ):
            method(self.n(number))

    # 2 ----------------------------------------------------------------

    def initialize(self, number: str) -> None:
        other = "csv" if self.fmt == "jsonl" else "jsonl"
        other_existed = (self.d.data / other).exists()
        self.d.step(number, f"Initialize an empty {self.fmt} ledger",
                    "First non-help command creates the backend files; "
                    "existing data and the other backend are untouched.")
        self.a("First command on a new ledger", ["category", "list"],
               expect="exit 0 and an explicit empty-registry message",
               out=["No categories registered"])
        folder = self.d.data / self.fmt

        def files() -> tuple[str, str | None]:
            lines, problem = [], None
            for name in LEDGER_FILES:
                path = folder / f"{name}.{self.fmt}"
                if not path.exists():
                    problem = f"{path.name} missing"
                    continue
                raw = path.read_bytes()
                lines.append(f"{path.name:<20} {len(raw):>3} bytes  "
                             f"{raw.decode('utf-8')!r}")
                if self.fmt == "jsonl" and raw:
                    problem = f"{path.name} not empty"
                if self.fmt == "csv" and not raw.endswith(b"\r\n"):
                    problem = f"{path.name} has no header"
            if not other_existed and (self.d.data / other).exists():
                problem = f"{other} backend was created"
            note = "existed before" if other_existed else "not created"
            lines.append(f"{other}/ backend: {note}")
            return "\n".join(lines), problem

        self.d.inspect(
            f"Inspect $WORK/data/{self.fmt}/",
            "4 files; JSONL files empty, CSV files contain only their "
            "header; the other backend is not touched",
            files,
        )

    # 3 ----------------------------------------------------------------

    def categories(self, number: str) -> None:
        self.d.step(number, "Register and list categories",
                    "Categories are registered interactively before use; "
                    "names are trimmed and duplicates are rejected.")
        for name in CATEGORIES:
            self.a(f"Register category {name}", ["category", "add"],
                   answers=[name], expect=f"Added category '{name}'",
                   out=[f"Added category '{name}'"])
        self.a("Register a duplicate (with surrounding spaces)",
               ["category", "add"], answers=["  식비  "], exit_code=2,
               expect="exit 2: already exists, with a hint",
               err=["already exists"])
        self.a("List categories", ["category", "list"],
               expect="6 names in registration order",
               out=["6 category(ies)."],
               check=matches(r"^식비\n교통\n월급\n주거\n구독\n임시\n"))

    # 4 ----------------------------------------------------------------

    def add_transactions(self, number: str) -> None:
        self.d.step(number, "Add predefined income and expense transactions",
                    "Interactive add prompts for date, type, category, "
                    "amount, memo and tags and prints the generated ID.")
        for key, answers in TRANSACTIONS.items():
            date, kind, category, amount = answers[:4]
            run = self.a(
                f"Add {key}: {date} {kind} {category} {amount}", ["add"],
                answers=answers, expect="exit 0 and 'Added transaction <ID>'",
                check=matches(rf"Added transaction {UUID}"),
            )
            found = re.search(rf"Added transaction ({UUID})", run.stdout)
            if found:
                self.ids[key] = found.group(1)
        self.d.inspect(
            "Captured transaction IDs", "8 distinct IDs",
            lambda: ("\n".join(f"{k} = {v}" for k, v in self.ids.items()),
                     None if len(set(self.ids.values())) == 8
                     else "IDs missing or duplicated"),
        )

    # 5 ----------------------------------------------------------------

    def listing(self, number: str) -> None:
        self.d.step(number, "List transactions latest first",
                    "Records are stored and listed by date descending; "
                    "--limit bounds the output (default 20).")
        self.a("List all (default limit 20)", ["list"],
               expect="8 rows from 2027-01-02 down to 2026-11-30",
               out=["8 transaction(s) shown, latest first."],
               check=dates_descending)
        self.a("List with --limit 3", ["list", "--limit", "3"],
               expect="only the 3 latest: T7, T5, T4",
               check=ids_equal(self.order("T7", "T5", "T4"), "order"))

    # 6 ----------------------------------------------------------------

    def search(self, number: str) -> None:
        self.d.step(number, "Search with every supported filter",
                    "Filters --from/--to (inclusive), --category, --type, "
                    "--q (memo, case-insensitive) and --tag (exact) are "
                    "combined with AND.")
        dec = ["--from", "2026-12-01", "--to", "2026-12-31"]

        def december(run: Run) -> str | None:
            want = {self.ids[k] for k in ("T1", "T2", "T3", "T4", "T5",
                                          "T8")}
            got = run.ids()
            if set(got) != want or len(got) != 6:
                return f"December rows {got}"
            return dates_descending(run)

        self.a("Date range --from/--to", ["search", *dec],
               expect="6 December rows, both boundary days included",
               check=december)
        self.a("Single-day range (inclusive)",
               ["search", "--from", "2026-12-31", "--to", "2026-12-31"],
               expect="only T5",
               check=ids_equal(self.order("T5"), "ids"))
        self.a("--category", ["search", "--category", "식비"],
               expect="T4, T2, T6", check=ids_equal(
                   self.order("T4", "T2", "T6"), "ids"))
        self.a("--type", ["search", "--type", "income"],
               expect="only T1", check=ids_equal(self.order("T1"), "ids"))
        self.a("--q (case-insensitive memo keyword)",
               ["search", "--q", "LUNCH"], expect="T2 and T6",
               check=ids_equal(self.order("T2", "T6"), "ids"))
        self.a("--tag (exact match)", ["search", "--tag", "meal"],
               expect="T4, T2, T6",
               check=ids_equal(self.order("T4", "T2", "T6"), "ids"))
        self.a("--tag does not match partially",
               ["search", "--tag", "mea"],
               expect="no rows, exit 0", out=["No matching transactions."])
        self.a("All six filters combined",
               ["search", *dec, "--category", "식비", "--type", "expense",
                "--q", "점심", "--tag", "lunch"],
               expect="only T2", check=ids_equal(self.order("T2"), "ids"))

    # 7 ----------------------------------------------------------------

    def summary(self, number: str) -> None:
        self.d.step(number, "Monthly summary and category ranking",
                    "Totals for one month and the top-N expense "
                    "categories (ties broken by name).")
        self.a("Summary for 2026-12, top 3",
               ["summary", "--month", "2026-12", "--top", "3"],
               expect="income 3,000,000, expense 103,900, balance "
                      "2,896,100; 교통 47,000 / 식비 47,000 (tie, name "
                      "order) / 구독 9,900",
               check=all_of(
                   matches(r"Income +3,000,000"),
                   matches(r"Expense +103,900"),
                   matches(r"Balance +2,896,100"),
                   matches(r"1 +교통 +47,000.*\n +2 +식비 +47,000.*\n"
                           r" +3 +구독 +9,900"),
               ))
        self.a("Summary with --top 1",
               ["summary", "--month", "2026-12", "--top", "1"],
               expect="only the first-ranked category (교통)",
               out=["Top 1 expense categories"],
               check=matches(r"1 +교통 +47,000"))
        self.a("Summary for a month without data",
               ["summary", "--month", "2030-01"],
               expect="explicit no-data message, zero totals, exit 0",
               out=["No transactions recorded in 2030-01.",
                    "No expenses in this month."])

    # 8 ----------------------------------------------------------------

    def budgets(self, number: str) -> None:
        self.d.step(number, "Set and retrieve monthly budgets",
                    "Budgets are stored per month and can be replaced.")
        self.a("Get an unset budget",
               ["budget", "get", "--month", "2026-12"],
               expect="'No budget set', exit 0", out=["No budget set"])
        self.a("Set the 2026-12 budget",
               ["budget", "set", "--month", "2026-12", "--amount", "120000"],
               expect="set to 120,000 KRW", out=["set to 120,000 KRW"])
        self.a("Retrieve it", ["budget", "get", "--month", "2026-12"],
               expect="120,000 KRW", out=["Budget for 2026-12: 120,000 KRW"])

    # 9 ----------------------------------------------------------------

    def budget_usage(self, number: str) -> None:
        self.d.step(number, "Budget usage and overspending warning",
                    "Summary shows usage; a warning appears only when "
                    "expense exceeds the budget.")
        self.a("Normal usage (103,900 of 120,000)",
               ["summary", "--month", "2026-12"],
               expect="Budget usage: 86.6% and no warning",
               out=["Budget usage: 86.6%"],
               check=lambda r: "unexpected WARNING" if "WARNING" in r.stdout
               else None)
        self.a("Set the budget exactly to the expense",
               ["budget", "set", "--month", "2026-12", "--amount", "103900"],
               expect="replaced, previous amount reported",
               out=["(was 120,000 KRW)"])
        self.a("Usage at 100% (boundary)",
               ["summary", "--month", "2026-12"],
               expect="Budget usage: 100.0% and still no warning",
               out=["Budget usage: 100.0%"],
               check=lambda r: "unexpected WARNING" if "WARNING" in r.stdout
               else None)
        self.a("Lower the budget below the expense",
               ["budget", "set", "--month", "2026-12", "--amount", "100000"],
               expect="set to 100,000 KRW", out=["set to 100,000 KRW"])
        self.a("Overspending", ["summary", "--month", "2026-12"],
               expect="usage 103.9% and a WARNING line",
               out=["Budget usage: 103.9%",
                    "WARNING: expenses exceed the budget by 3,900 KRW."])

    # 10 ---------------------------------------------------------------

    def update(self, number: str) -> None:
        self.d.step(number, "Update an existing transaction",
                    "Option-based update changes only the given fields "
                    "and keeps the ID; a date change re-orders the "
                    "ledger.")
        self.a("Change amount and memo of T2",
               ["update", "--id", self.ids["T2"], "--amount", "16000",
                "--memo", "점심 Lunch (수정)"],
               expect="'Updated transaction <same ID>' with new values",
               out=[f"Updated transaction {self.ids['T2']}",
                    "16,000 KRW memo='점심 Lunch (수정)' tags=meal,lunch"])
        self.a("Move T6 into December and clear its tags",
               ["update", "--id", self.ids["T6"], "--date", "2026-12-15",
                "--tags", ""],
               expect="updated; tags removed",
               out=[f"Updated transaction {self.ids['T6']}"],
               check=lambda r: "tags still shown" if "tags=" in r.stdout
               else None)
        self.a("List again", ["list"],
               expect="T6 now between T4 (12-20) and T8 (12-10)",
               check=all_of(dates_descending, ids_equal(
                   self.order("T7", "T5", "T4", "T6", "T8", "T2", "T3",
                              "T1")
                   if self.ids["T2"] > self.ids["T3"] else
                   self.order("T7", "T5", "T4", "T6", "T8", "T3", "T2",
                              "T1"), "order")))

    # 11 ---------------------------------------------------------------

    def delete(self, number: str) -> None:
        self.d.step(number, "Delete an existing transaction",
                    "Delete by ID; deleting it again is an error.")
        self.a("Delete T7", ["delete", "--id", self.ids["T7"]],
               expect="'Deleted transaction <ID>'",
               out=[f"Deleted transaction {self.ids['T7']}"])
        self.a("Delete T7 again", ["delete", "--id", self.ids["T7"]],
               exit_code=2, expect="exit 2: does not exist",
               err=["does not exist"])
        self.a("Confirm with list", ["list"],
               expect="7 rows and T7 absent",
               out=["7 transaction(s) shown"],
               check=lambda r: "T7 still listed"
               if self.ids["T7"] in r.stdout else None)

    # 12 ---------------------------------------------------------------

    def category_removal(self, number: str) -> None:
        self.d.step(number, "Category removal and protection",
                    "Unused categories can be removed; categories used "
                    "by transactions cannot.")
        self.a("Remove unused category 임시", ["category", "remove"],
               answers=["임시"], expect="Removed category '임시'",
               out=["Removed category '임시'"])
        before = self.d.ledger_digest(self.fmt)
        self.a("Try to remove 식비 (used by transactions)",
               ["category", "remove"], answers=["식비"], exit_code=2,
               expect="exit 2: used by transactions; nothing changed",
               err=["used by transactions"],
               check=lambda r: None
               if self.d.ledger_digest(self.fmt) == before
               else "ledger changed")
        self.a("Try to remove a category that does not exist",
               ["category", "remove"], answers=["없음"], exit_code=2,
               expect="exit 2: does not exist", err=["does not exist"])
        self.a("List categories", ["category", "list"],
               expect="5 categories, 임시 gone", out=["5 category(ies)."],
               check=lambda r: "임시 still listed" if "임시" in r.stdout
               else None)

    # 13 ---------------------------------------------------------------

    def export(self, number: str) -> None:
        self.d.step(number, "Export transactions to CSV",
                    "Export one month or an inclusive date range to a "
                    "new UTF-8 CSV with the interchange header.")
        out = self.d.files / f"{self.fmt}-2026-12.csv"
        self.a("Export December 2026",
               ["export", "--out", str(out), "--month", "2026-12"],
               expect="7 rows exported", out=["Exported 7 transaction(s)"])
        self.d.inspect(
            f"Content of {out.name}",
            "header date,type,category,amount,memo,tags and 7 rows; "
            "commas/quotes escaped",
            lambda: self.csv_evidence(out, 7),
        )
        rng = self.d.files / f"{self.fmt}-range.csv"
        self.a("Export a date range",
               ["export", "--out", str(rng), "--from", "2026-12-01",
                "--to", "2026-12-10"],
               expect="4 rows (12-01, 12-05 x2, 12-10)",
               out=["Exported 4 transaction(s)"])
        empty = self.d.files / f"{self.fmt}-empty.csv"
        self.a("Export a month without data",
               ["export", "--out", str(empty), "--month", "2031-01"],
               expect="0 rows; the file still has a header",
               out=["Exported 0 transaction(s)"],
               check=lambda r: None if empty.read_text(
                   encoding="utf-8").strip() ==
               "date,type,category,amount,memo,tags" else "header missing")
        self.a("Refuse to overwrite an existing file",
               ["export", "--out", str(out), "--month", "2026-11"],
               exit_code=2, expect="exit 2: already exists",
               err=["already exists"])
        self.a("Refuse --month mixed with --from",
               ["export", "--out", str(self.d.files / "x.csv"), "--month",
                "2026-12", "--from", "2026-12-01"],
               exit_code=2, expect="exit 2: cannot be combined",
               err=["cannot be combined"])

    @staticmethod
    def csv_evidence(path: Path, rows: int) -> tuple[str, str | None]:
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        problem = None
        if lines[0] != "date,type,category,amount,memo,tags":
            problem = "wrong header"
        elif len(lines) - 1 != rows:
            problem = f"{len(lines) - 1} rows, expected {rows}"
        return text, problem

    # 14 ---------------------------------------------------------------

    def import_csv(self, number: str) -> None:
        self.d.step(number, "Import transactions from CSV",
                    "Valid files are imported with new IDs; any invalid "
                    "row rejects the whole file with line numbers.")
        good = self.d.files / "import-valid.csv"
        good.write_text(IMPORT_CSV, encoding="utf-8")
        bad = self.d.files / "import-invalid.csv"
        bad.write_text(BAD_IMPORT_CSV, encoding="utf-8")
        self.d.inspect("Predefined import file (columns reordered, tags "
                       "omitted, quoted comma)", "2 data rows",
                       lambda: (IMPORT_CSV, None))
        self.a("Import the valid file", ["import", "--from", str(good)],
               expect="imported=2 skipped=0",
               out=["imported=2 skipped=0"])
        self.a("Show the imported rows",
               ["search", "--from", "2027-01-01", "--to", "2027-01-31"],
               expect="2 rows, memo '점심, 도시락' preserved",
               out=["점심, 도시락", "2 matching transaction(s)"])
        self.d.inspect("Predefined invalid file", "4 bad rows after 1 "
                       "valid row", lambda: (BAD_IMPORT_CSV, None))
        before = self.d.ledger_digest(self.fmt)
        self.a("Import the invalid file", ["import", "--from", str(bad)],
               exit_code=2,
               expect="exit 2; lines 3-6 reported; the valid row is not "
                      "imported either (all-or-nothing)",
               err=["4 invalid row(s)", "line 3:", "line 4:", "line 5:",
                    "line 6:", "nothing was imported"],
               check=lambda r: None
               if self.d.ledger_digest(self.fmt) == before
               else "ledger changed")

    # 15 ---------------------------------------------------------------

    def invalid_input(self, number: str) -> None:
        self.d.step(number, "Invalid input and error handling",
                    "Every error gives a reason and a hint, no traceback, "
                    "and exit 2 (input) or 1 (storage); nothing is "
                    "written.")
        before = self.d.ledger_digest(self.fmt)
        cases: list[tuple[str, list[str], str]] = [
            ("Non-positive --limit", ["list", "--limit", "0"],
             "positive integer"),
            ("Non-existent calendar date",
             ["search", "--from", "2026-02-30"], "does not exist"),
            ("Reversed date range",
             ["search", "--from", "2026-12-31", "--to", "2026-12-01"],
             "reversed"),
            ("Invalid type", ["search", "--type", "spend"],
             "Invalid type"),
            ("Invalid month", ["budget", "set", "--month", "2026-13",
                               "--amount", "1000"], "Invalid month"),
            ("Non-positive amount", ["budget", "set", "--month", "2026-12",
                                     "--amount", "0"], "Invalid amount"),
            ("Update without changes", ["update", "--id", self.ids["T1"]],
             "No changes"),
            ("Update a non-existent ID",
             ["update", "--id", MISSING_ID, "--amount", "1"],
             "does not exist"),
            ("Delete a non-existent ID", ["delete", "--id", MISSING_ID],
             "does not exist"),
            ("Unknown command", ["transfer"], "invalid choice"),
        ]
        for purpose, args, message in cases:
            self.a(purpose, args, exit_code=2,
                   expect=f"exit 2: '{message}' plus a hint",
                   err=[message])
        self.d.action("Unknown storage format", ["--format", "xml", "list"],
                      exit_code=2, expect="exit 2: invalid choice",
                      err=["invalid choice"])
        self.a("Interactive add: invalid answers are re-prompted, then "
               "input ends", ["add"],
               answers=["2026-13-01", "2026-12-24", "spend", "expense",
                        "미등록", "식비", "1,000"],
               exit_code=2,
               expect="4 field errors re-prompted; at end of input exit "
                      "2 and nothing saved",
               err=["does not exist", "Invalid type", "not registered",
                    "Invalid amount", "nothing was saved"])
        self.d.inspect(
            "Ledger after all invalid commands", "byte-identical",
            lambda: ("sha256 unchanged"
                     if self.d.ledger_digest(self.fmt) == before
                     else "sha256 CHANGED",
                     None if self.d.ledger_digest(self.fmt) == before
                     else "ledger changed"),
        )
        broken = self.d.base / f"broken-{self.fmt}"
        self.d.action("Prepare a separate ledger", ["--format", self.fmt,
                      "category", "add"], answers=["식비"],
                      data_dir=broken, expect="category added",
                      out=["Added category"])
        path = broken / self.fmt / f"transactions.{self.fmt}"
        with path.open("a", encoding="utf-8", newline="") as handle:
            handle.write("this line is corrupt\n")
        self.d.action("Corrupted storage file (a line was damaged by hand)",
                      ["--format", self.fmt, "list"], exit_code=1,
                      data_dir=broken,
                      expect="exit 1: file and line named, repair hint",
                      err=[f"transactions.{self.fmt}:"])

    # 16 ---------------------------------------------------------------

    def recurring(self, number: str) -> None:
        self.d.step(number, "Register and generate recurring transactions",
                    "Monthly rules generate one transaction per month; "
                    "day 31 is clamped to the last day of short months.")
        self.a("No rules yet", ["recurring", "list"],
               expect="empty message", out=["No recurring rules"])
        for key, answers in (
            ("rent", ["expense", "주거", "650000", "0", "31", "월세",
                      "fixed"]),
            ("ott", ["expense", "구독", "9900", "15", "OTT 정기결제",
                     "subscription"]),
        ):
            run = self.a(f"Register rule '{key}'", ["recurring", "add"],
                         answers=answers,
                         expect="'Added recurring rule <ID>' (day 0 is "
                                "re-prompted)" if key == "rent"
                         else "'Added recurring rule <ID>'",
                         check=matches(rf"Added recurring rule {UUID}"))
            found = re.search(rf"Added recurring rule ({UUID})", run.stdout)
            if found:
                self.rules[key] = found.group(1)
        self.a("List rules", ["recurring", "list"],
               expect="2 rules (days 31 and 15)", out=["2 rule(s)."])
        self.a("Generate February 2027",
               ["recurring", "generate", "--month", "2027-02"],
               expect="created=2 already_existing=0",
               out=["created=2 already_existing=0"])
        self.a("Show February 2027",
               ["search", "--from", "2027-02-01", "--to", "2027-02-28"],
               expect="rent on 2027-02-28 (clamped from 31), OTT on "
                      "2027-02-15",
               check=matches(r"2027-02-28 +expense +주거 +650,000.*\n"
                             r".*2027-02-15 +expense +구독 +9,900"))

    # 17 ---------------------------------------------------------------

    def recurring_duplicates(self, number: str) -> None:
        self.d.step(number, "Recurring duplicate prevention",
                    "Re-generation skips existing occurrences; a deleted "
                    "occurrence is recreated with the same ID; rules "
                    "protect their categories.")
        self.a("Generate February 2027 again",
               ["recurring", "generate", "--month", "2027-02"],
               expect="created=0 already_existing=2",
               out=["created=0 already_existing=2"])
        run = self.d.cli(["--format", self.fmt, "search", "--from",
                          "2027-02-28", "--to", "2027-02-28"])
        rent_id = run.ids()[0] if run.ids() else MISSING_ID
        self.a("Delete the generated rent occurrence",
               ["delete", "--id", rent_id], expect="deleted",
               out=[f"Deleted transaction {rent_id}"])
        self.a("Generate February 2027 once more",
               ["recurring", "generate", "--month", "2027-02"],
               expect="created=1 already_existing=1",
               out=["created=1 already_existing=1"])
        self.a("The recreated occurrence has the same deterministic ID",
               ["search", "--from", "2027-02-28", "--to", "2027-02-28"],
               expect=f"ID {rent_id}", out=[rent_id])
        self.a("Register category 보험", ["category", "add"],
               answers=["보험"], expect="added", out=["Added category"])
        run = self.a("Register a rule on 보험", ["recurring", "add"],
                     answers=["expense", "보험", "50000", "10", "", ""],
                     expect="rule added",
                     check=matches(rf"Added recurring rule {UUID}"))
        found = re.search(rf"Added recurring rule ({UUID})", run.stdout)
        insurance = found.group(1) if found else MISSING_ID
        self.a("Category used only by a rule is protected",
               ["category", "remove"], answers=["보험"], exit_code=2,
               expect="exit 2: used by recurring rules",
               err=["used by recurring rules"])
        self.a("Remove that rule", ["recurring", "remove", "--id",
                                    insurance],
               expect="removed; generated transactions kept",
               out=["Removed recurring rule"])
        self.a("Now the category can be removed", ["category", "remove"],
               answers=["보험"], expect="removed",
               out=["Removed category '보험'"])
        self.a("Remove the rent rule", ["recurring", "remove", "--id",
                                        self.rules["rent"]],
               expect="removed", out=["Removed recurring rule"])
        self.a("Its generated transaction is kept",
               ["search", "--category", "주거"], expect="1 row on 2027-02-28",
               out=["2027-02-28", "1 matching transaction(s)"])

    # 18 ---------------------------------------------------------------

    def backup(self, number: str) -> None:
        self.d.step(number, "Create and inspect timestamped backups",
                    "A snapshot of all four files is published under "
                    "backups/<format>/; later backups never overwrite "
                    "earlier ones.")
        first = self.a("Create a backup", ["backup"],
                       expect="'Backup created: …/backups/"
                              f"{self.fmt}/<timestamp>' with 4 files",
                       out=[f"backups{os.sep}{self.fmt}", "4 file(s)"])
        path1 = self.backup_path(first)
        self.d.inspect("Compare the snapshot with the live files",
                       "every file byte-identical",
                       lambda: self.compare_backup(path1))
        snapshot = self.digest_dir(path1)
        second = self.a("Create a second backup", ["backup"],
                        expect="a different timestamped directory",
                        out=["Backup created"])
        path2 = self.backup_path(second)
        self.d.inspect(
            "Both snapshots exist; the first is unchanged",
            "two directories, first snapshot hash unchanged",
            lambda: (f"{path1.name}\n{path2.name}",
                     None if path1 != path2
                     and self.digest_dir(path1) == snapshot
                     else "snapshot overwritten"),
        )

    def backup_path(self, run: Run) -> Path:
        found = re.search(r"Backup created: (.+)", run.stdout)
        return Path(found.group(1).strip()) if found else self.d.base

    def compare_backup(self, path: Path) -> tuple[str, str | None]:
        lines, problem = [], None
        for name in LEDGER_FILES:
            live = self.d.data / self.fmt / f"{name}.{self.fmt}"
            copy = path / live.name
            same = copy.exists() and copy.read_bytes() == live.read_bytes()
            lines.append(f"{live.name:<20} {live.stat().st_size:>5} bytes "
                         f" identical={same}")
            if not same:
                problem = f"{live.name} differs"
        return "\n".join(lines), problem

    @staticmethod
    def digest_dir(path: Path) -> str:
        digest = hashlib.sha256()
        for item in sorted(path.iterdir()) if path.is_dir() else []:
            digest.update(item.name.encode() + item.read_bytes())
        return digest.hexdigest()

    # 19 ---------------------------------------------------------------

    def persistence(self, number: str) -> None:
        self.d.step(number, "Persistence across independent executions",
                    "Each command below is a new process that reads only "
                    "what earlier processes stored.")
        self.a("List transactions", ["list"],
               expect="11 transactions: 7 December rows, 2 imported "
                      "January rows and 2 generated February rows (the "
                      "rent occurrence outlived its rule)",
               out=["11 transaction(s) shown"], check=dates_descending)
        self.a("List categories", ["category", "list"],
               expect="식비 교통 월급 주거 구독",
               out=["5 category(ies)."],
               check=matches(r"^식비\n교통\n월급\n주거\n구독\n"))
        self.a("Get the December budget",
               ["budget", "get", "--month", "2026-12"],
               expect="100,000 KRW", out=["100,000 KRW"])
        self.a("List recurring rules", ["recurring", "list"],
               expect="1 rule (OTT)", out=["1 rule(s).", "구독"])


# -- cross-backend steps ---------------------------------------------------


def interoperability(val: Validator) -> None:
    val.step("21", "JSONL-to-CSV and CSV-to-JSONL interoperability",
              "The interchange CSV moves transactions between the two "
              "independent backends; new IDs are assigned on import.")
    interop = val.base / "interop"
    full = ["--from", "2000-01-01", "--to", "2099-12-31"]
    for source, target in (("jsonl", "csv"), ("csv", "jsonl")):
        exported = val.files / f"from-{source}.csv"
        val.action(f"Export the whole {source} ledger",
                    ["--format", source, "export", "--out", str(exported),
                     *full],
                    expect="11 rows exported",
                    out=["Exported 11 transaction(s)"])
        for name in ("식비", "교통", "월급", "주거", "구독"):
            val.action(f"Register {name} in a fresh {target} ledger",
                        ["--format", target, "category", "add"],
                        answers=[name], data_dir=interop,
                        expect="added", out=["Added category"])
        val.action(f"Import into the {target} ledger",
                    ["--format", target, "import", "--from", str(exported)],
                    data_dir=interop, expect="imported=11 skipped=0",
                    out=["imported=11 skipped=0"])
        back = val.files / f"{source}-via-{target}.csv"
        val.action(f"Export again from the {target} ledger",
                    ["--format", target, "export", "--out", str(back),
                     *full],
                    data_dir=interop, expect="11 rows exported",
                    out=["Exported 11 transaction(s)"])

        def same_rows(a: Path = exported, b: Path = back
                      ) -> tuple[str, str | None]:
            rows_a = sorted(a.read_text(encoding="utf-8").splitlines())
            rows_b = sorted(b.read_text(encoding="utf-8").splitlines())
            text = (f"{a.name}: {len(rows_a) - 1} rows\n"
                    f"{b.name}: {len(rows_b) - 1} rows\n"
                    f"identical rows: {rows_a == rows_b}")
            return text, None if rows_a == rows_b else "rows differ"

        val.inspect(f"Compare {source} export with the {target} "
                     "round trip", "same rows (IDs are not exported)",
                     same_rows)

        def fresh_ids(src: str = source, dst: str = target
                      ) -> tuple[str, str | None]:
            original = set(val.cli(["--format", src, "list"]).ids())
            copied = set(val.cli(["--format", dst, "list"],
                                  data_dir=interop).ids())
            shared = original & copied
            return (f"{src} IDs: {len(original)}, {dst} IDs: "
                    f"{len(copied)}, shared: {len(shared)}",
                    None if not shared else "IDs were copied")

        val.inspect("Imported rows received new IDs", "no shared IDs",
                     fresh_ids)


def internal_tests(val: Validator, formats: Sequence[str]) -> None:
    val.step("22", "Internal requirements and final verification",
              "Lazy generator evaluation and atomic-write recovery are "
              "not visible in CLI output, so the automated tests that "
              "prove them are executed here.")
    for title, patterns in INTERNAL_TESTS.items():
        names: list[str] = []
        for pattern in patterns:
            variants = [pattern.replace("{F}", fmt.capitalize())
                        for fmt in formats] if "{F}" in pattern \
                else [pattern]
            names.extend(v for v in variants if v not in names)
        completed = subprocess.run(
            [sys.executable, "-m", "unittest", "-v", *names],
            capture_output=True, text=True, encoding="utf-8",
            env=val.env, cwd=ROOT, timeout=600,
        )
        log = completed.stderr
        record = val.report.current
        record.actions += 1
        lines = [line for line in log.splitlines()
                 if line.endswith(("... ok", "... FAIL", "... ERROR"))
                 or line.startswith(("Ran ", "OK", "FAILED"))]
        val.p.show()
        val.p.show(f"- {title}")
        val.p.show("  Command: python -m unittest -v " +
                    textwrap.shorten(" ".join(names), 60))
        val.p.block("Test results", "\n".join(
            line.replace("tests.", "") for line in lines))
        val.p.show("  Expected: every selected test passes")
        val.p.show(f"  Observed exit code: {completed.returncode}")
        ran = re.search(r"Ran (\d+) test", log)
        if completed.returncode == 0 and ran and int(ran.group(1)) > 0:
            val.p.show("  Result: PASS")
        else:
            record.status = "FAIL"
            record.failures.append(f"{title}: unittest failed")
            val.p.show("  Result: FAIL (unexpected)")


def summary(val: Validator, keep: bool) -> int:
    report = val.report
    p = val.p
    p.show()
    p.show(RULE)
    p.show("FINAL VERIFICATION SUMMARY")
    p.show(RULE)
    p.show(f"{'Step':<6} {'Status':<8} {'Actions':>7} {'Exp.fail':>8}  "
           "Feature")
    p.show(THIN)
    for step in report.steps:
        p.show(f"{step.number:<6} {step.status:<8} {step.actions:>7} "
               f"{step.expected_failures:>8}  "
               f"{textwrap.shorten(step.title, 46)}")
    actions = sum(s.actions for s in report.steps)
    expected = sum(s.expected_failures for s in report.steps)
    unexpected = report.unexpected()
    skipped = [s.number for s in report.steps if s.status == "SKIPPED"]
    p.show(THIN)
    p.show(f"Assertions: {actions}   expected failures demonstrated: "
           f"{expected}   unexpected failures: {len(unexpected)}")
    if skipped:
        p.show(f"Skipped steps: {', '.join(skipped)} (single backend "
               "selected)")
    for failure in unexpected:
        p.show(f"  !! {failure}")
    if not keep:
        p.show("Validation data removed (use --keep-data to inspect it).")
    p.show(f"OVERALL: {'PASS' if not unexpected else 'FAIL'}")
    return 1 if unexpected else 0


# -- entry point -----------------------------------------------------------


def help_step(val: Validator) -> None:
    val.step("1", "Application help",
              "Every command documents itself with --help; help never "
              "creates or reads ledger files.")
    val.action("Root help", ["--help"],
                expect="usage with all commands, exit 0",
                out=["usage:", "recurring", "backup", "import", "export"])
    for route in (["add"], ["search"], ["summary"], ["recurring",
                                                     "generate"]):
        val.action(f"Help for '{' '.join(route)}'", [*route, "--help"],
                    expect="usage text, exit 0", out=["usage:"])
    val.inspect("Data directory after help", "not created",
                 lambda: (f"exists: {val.data.exists()}",
                          "help created data" if val.data.exists()
                          else None))


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python3 scripts/validation.py",
        description="Run the Consol-Budget end-to-end validation "
        "through the real CLI in an isolated temporary directory.",
    )
    parser.add_argument("--format", choices=("jsonl", "csv", "all"),
                        default="all",
                        help="backend(s) to validate (default: all)")
    parser.add_argument("--pause", action="store_true",
                        help="wait for Enter before each step")
    parser.add_argument("--keep-data", action="store_true",
                        help="keep the generated data and print its path")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    formats = list(FORMATS) if args.format == "all" else [args.format]
    base = Path(tempfile.mkdtemp(prefix="consol-budget-validation-"))
    presenter = Presenter(args.pause)
    val = Validator(base, presenter, Report())
    presenter.show(RULE)
    presenter.show("Consol-Budget end-to-end validation")
    presenter.show(f"Python {sys.version.split()[0]}   backends: "
                   f"{', '.join(formats)}   data: $WORK = {base}")
    presenter.show("'budget' below stands for: python -m budget_app "
                   "--data-dir $WORK/data")
    presenter.show(RULE)
    code = 1
    try:
        help_step(val)
        Scenario(val, formats[0]).run()
        if len(formats) > 1:
            Scenario(val, formats[1], prefix="20.").run()
            interoperability(val)
        else:
            val.skip("20", "Repeat with the alternative backend",
                      "only one backend selected (use --format all)")
            val.skip("21", "JSONL/CSV interoperability",
                      "requires both backends (use --format all)")
        internal_tests(val, formats)
        code = summary(val, args.keep_data)
    except KeyboardInterrupt:
        presenter.show("\nInterrupted.")
        code = 130
    finally:
        if args.keep_data:
            presenter.show(f"Validation data kept at: {base}")
        else:
            shutil.rmtree(base, ignore_errors=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
