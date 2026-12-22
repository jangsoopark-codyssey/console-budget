"""Tests for the presentation scripts: helpers and smoke runs."""

from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import showcase  # noqa: E402

ID = "3a656630-9bbd-48b0-b838-a1f83d412efd"
OTHER = "2962e66d-96cd-48e4-a922-2b3c976b57c8"


class ShowcaseHelperTests(unittest.TestCase):
    def test_shorten_ids_keeps_table_alignment(self) -> None:
        table = "\n".join([
            "ID" + " " * 34 + "  Date        Amount",
            "-" * 36 + "  ----------  ------",
            f"{ID}  2026-12-05  15,000",
            f"{OTHER}  2026-12-01   9,000",
            f"Added transaction {ID}",
        ])
        lines = showcase.shorten_ids(table).split("\n")
        self.assertEqual(lines[0], "ID         Date        Amount")
        self.assertEqual(lines[1], "---------  ----------  ------")
        self.assertEqual(lines[2], "3a656630…  2026-12-05  15,000")
        self.assertEqual(lines[3], "2962e66d…  2026-12-01   9,000")
        self.assertEqual(lines[4], "Added transaction 3a656630…")

    def test_trim_rows_notes_omitted_rows_once(self) -> None:
        text = "\n".join(["ID  Date", "--  ----",
                          *(f"{ID}  2026-12-0{n}" for n in range(1, 6)),
                          "5 matching transaction(s), latest first.", ""])
        lines = showcase.trim_rows(text, 2).split("\n")
        self.assertEqual(sum(line.startswith(ID) for line in lines), 2)
        self.assertEqual([line for line in lines if line.startswith("…")],
                         ["… (3행 생략)"])
        self.assertEqual(showcase.trim_rows(text, None), text)

    def test_wrap_counts_hangul_as_two_columns(self) -> None:
        lines = showcase.wrap("가계부 " * 20, 20)
        self.assertTrue(all(showcase.display_width(line) <= 20
                            for line in lines))
        self.assertEqual(" ".join(lines), ("가계부 " * 20).strip())

    def test_prompts_are_recognised_but_errors_are_not(self) -> None:
        self.assertIsNotNone(
            showcase.PROMPT_RE.match("Date (YYYY-MM-DD) [2026-12-23]: "))
        self.assertIsNotNone(
            showcase.PROMPT_RE.match("Category (식비, 교통): "))
        self.assertIsNone(
            showcase.PROMPT_RE.match("error: Invalid date: 'x'."))


def run_script(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args, "--no-color"], capture_output=True,
        text=True, encoding="utf-8", cwd=ROOT, timeout=600,
    )


class DemoScriptTests(unittest.TestCase):
    def assert_clean(self, completed: subprocess.CompletedProcess[str],
                     scenes: int) -> None:
        self.assertEqual(completed.returncode, 0,
                         completed.stdout[-2000:] + completed.stderr)
        self.assertEqual(completed.stderr, "")
        self.assertIn("모든 명령이 예상한 결과로 끝났다.", completed.stdout)
        self.assertIn(f"[{scenes}/{scenes}]", completed.stdout)
        self.assertNotIn("Traceback", completed.stdout)
        self.assertNotIn("!!", completed.stdout)
        self.assertNotIn(str(ROOT / "database"), completed.stdout)

    def test_scenario_demo_runs_cleanly(self) -> None:
        completed = run_script("scripts/demo.py")
        self.assert_clean(completed, 13)
        for text in ("WARNING: expenses exceed the budget",
                     "created=0 already_existing=2",
                     "jsonl 요약과 csv 요약: 동일",
                     "nothing was imported"):
            self.assertIn(text, completed.stdout)

    def test_scenario_demo_starts_on_csv(self) -> None:
        completed = run_script("scripts/demo.py", "--format", "csv")
        self.assert_clean(completed, 13)
        self.assertIn("csv 요약과 jsonl 요약: 동일", completed.stdout)

    def test_dummy_demo_is_reproducible(self) -> None:
        first = run_script("scripts/demo_dummy.py", "--large", "500")
        second = run_script("scripts/demo_dummy.py", "--large", "500")
        self.assert_clean(first, 6)
        self.assertIn("imported=500 skipped=0", first.stdout)

        def table(text: str) -> str:
            start = text.index("× 3회 → 비교 표")
            return text[start:text.index("▸", start)]

        self.assertEqual(table(first.stdout), table(second.stdout))

    def test_dummy_demo_rejects_bad_options(self) -> None:
        completed = run_script("scripts/demo_dummy.py", "--large", "100001")
        self.assertEqual(completed.returncode, 2)
        self.assertIn("--large must be between", completed.stderr)


if __name__ == "__main__":
    unittest.main()
