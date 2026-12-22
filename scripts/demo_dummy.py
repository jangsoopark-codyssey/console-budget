"""Dummy-data demo: budget_app on a realistic, generated ledger.

``scripts/demo.py`` tells a small story with hand-written records. This
demo instead generates several months of plausible spending with a fixed
random seed, so the same data comes out on every run. It loads the data
through the normal CSV import and shows what the app reports on a ledger
of realistic size: monthly summaries against a budget, searches,
export and format conversion. A final scene imports a large ledger
(100,000 rows by default) and times the main commands, showing that
reads stream instead of loading everything.

Everything runs through the real CLI in a new temporary directory, shown
as ``$DEMO``. ``database/`` is never touched.

Usage (from the repository root)::

    python3 scripts/demo_dummy.py                 # 3 months + 100,000 rows
    python3 scripts/demo_dummy.py --months 6      # more months of data
    python3 scripts/demo_dummy.py --seed 7        # different dummy data
    python3 scripts/demo_dummy.py --large 0       # skip the large ledger
    python3 scripts/demo_dummy.py --pause --keep-data

Exit status: 0 if every command ended as expected, 1 otherwise, 2 for
invalid options, 130 if interrupted.
"""

import argparse
import calendar
from collections import Counter
from collections.abc import Iterator, Sequence
import csv
import datetime
from pathlib import Path
import random
import re
import shutil
import sys
import tempfile
import time

from showcase import Show, Style, color_wanted, display_width

LAST_MONTH = (2026, 12)
BUDGET = 1_500_000
IMPORT_LIMIT = 100_000
HEADER = ("date", "type", "category", "amount", "memo", "tags")

# Day-to-day spending: category -> (weight, min, max, memos, tags).
DAILY: dict[str, tuple[int, int, int, tuple[str, ...], tuple[str, ...]]] = {
    "식비": (30, 6_000, 16_000,
           ("점심 김밥", "점심 국밥", "점심 김치찌개", "저녁 배달",
            "편의점", "마트 장보기", "동료와 저녁"), ("점심", "배달", "")),
    "카페": (16, 3_500, 7_500,
           ("스타벅스 아메리카노", "메가커피", "투썸 케이크", "동네 카페"),
           ("coffee",)),
    "교통": (16, 1_400, 1_600, ("지하철", "버스"), ("출퇴근",)),
    "택시": (4, 6_000, 24_000, ("택시", "심야 택시"), ("",)),
    "쇼핑": (7, 12_000, 120_000,
           ("생활용품", "옷", "온라인 쇼핑", "선물"), ("",)),
    "문화": (5, 9_000, 45_000, ("영화", "전시", "도서", "공연"), ("취미",)),
    "의료": (2, 5_000, 40_000, ("병원", "약국"), ("",)),
}
# Fixed monthly items: (day, type, category, amount, memo, tags).
FIXED = (
    (1, "expense", "주거", 650_000, "월세", "고정비"),
    (10, "expense", "구독", 13_900, "OTT 구독", "고정비,구독"),
    (15, "expense", "통신", 55_000, "휴대폰 요금", "고정비"),
    (25, "income", "월급", 3_200_000, "급여", "salary"),
)
CATEGORIES = tuple(DAILY) + ("주거", "구독", "통신", "월급", "부수입")
RECAP = (
    ("더미 데이터", "고정 시드로 생성한 현실적인 지출 CSV"),
    ("가져오기", "category add, import (검증 후 일괄 반영), list"),
    ("월별 분석", "budget set, summary 월별 비교, 예산 초과 경고"),
    ("검색", "카테고리·키워드·태그·기간 조합 검색"),
    ("내보내기·변환", "export, convert, 형식 간 요약 일치"),
    ("대용량", "대량 import, list·summary·search 소요 시간 (스트리밍)"),
)


# -- dummy data --------------------------------------------------------------


def months_back(count: int) -> list[tuple[int, int]]:
    """The last `count` months ending with LAST_MONTH, oldest first."""
    year, month = LAST_MONTH
    result = []
    for _ in range(count):
        result.append((year, month))
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    return result[::-1]


def daily_row(rng: random.Random, day: datetime.date) -> tuple[str, ...]:
    names = list(DAILY)
    category = rng.choices(names, [DAILY[n][0] for n in names])[0]
    _, low, high, memos, tags = DAILY[category]
    amount = rng.randint(low // 100, high // 100) * 100
    tag = rng.choice(tags)
    if day.weekday() >= 5:
        tag = f"{tag},주말" if tag else "주말"
    return (day.isoformat(), "expense", category, str(amount),
            rng.choice(memos), tag)


def month_rows(rng: random.Random, year: int,
               month: int) -> Iterator[tuple[str, ...]]:
    """Fixed items plus 1-4 daily expenses for every day of one month."""
    for day, kind, category, amount, memo, tags in FIXED:
        date = datetime.date(year, month, day)
        yield (date.isoformat(), kind, category, str(amount), memo, tags)
    if rng.random() < 0.5:
        date = datetime.date(year, month, rng.randint(1, 28))
        yield (date.isoformat(), "income", "부수입",
               str(rng.randint(5, 30) * 10_000), "중고 거래", "")
    for number in range(1, calendar.monthrange(year, month)[1] + 1):
        day = datetime.date(year, month, number)
        low, high = (2, 4) if day.weekday() >= 5 else (1, 3)
        for _ in range(rng.randint(low, high)):
            yield daily_row(rng, day)


def large_rows(rng: random.Random, count: int) -> Iterator[tuple[str, ...]]:
    """`count` daily expenses spread over 2017-01-01 .. 2026-12-31."""
    first = datetime.date(2017, 1, 1).toordinal()
    last = datetime.date(2026, 12, 31).toordinal()
    for _ in range(count):
        day = datetime.date.fromordinal(rng.randint(first, last))
        yield daily_row(rng, day)


def write_csv(path: Path, rows: Iterator[tuple[str, ...]]) -> int:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(HEADER)
        count = 0
        for row in rows:
            writer.writerow(row)
            count += 1
    return count


# -- summary parsing ---------------------------------------------------------


def figures(summary: str) -> dict[str, str]:
    """Pick the totals and budget usage out of `summary` output."""
    found = {}
    for key in ("Income", "Expense", "Balance"):
        match = re.search(rf"^{key}\s+(-?[\d,]+)$", summary, re.M)
        found[key] = match.group(1) if match else "?"
    usage = re.search(r"Budget usage: ([\d.]+%)", summary)
    found["usage"] = usage.group(1) if usage else "-"
    found["warning"] = "초과" if "WARNING" in summary else ""
    return found


def table(rows: Sequence[Sequence[str]], right: set[int]) -> list[str]:
    """A small aligned table (wide characters count as 2 columns)."""
    widths = [max(display_width(row[i]) for row in rows)
              for i in range(len(rows[0]))]
    lines = []
    for number, row in enumerate(rows):
        cells = []
        for index, cell in enumerate(row):
            pad = " " * (widths[index] - display_width(cell))
            cells.append(pad + cell if index in right else cell + pad)
        lines.append("  ".join(cells).rstrip())
        if number == 0:
            lines.append("  ".join("-" * w for w in widths))
    return lines


# -- scenes ------------------------------------------------------------------


class DummyDemo:
    def __init__(self, show: Show, base: Path, args: argparse.Namespace):
        self.s = show
        self.base = base
        self.args = args
        self.files = base / "files"
        self.files.mkdir()
        self.months = months_back(args.months)
        self.rng = random.Random(args.seed)
        show.total_scenes = len(RECAP) if args.large else len(RECAP) - 1

    def label(self, year: int, month: int) -> str:
        return f"{year}-{month:02d}"

    def run(self) -> None:
        self.generate()
        self.load()
        self.monthly()
        self.search()
        self.export_convert()
        if self.args.large:
            self.large()

    def generate(self) -> None:
        first, last = self.months[0], self.months[-1]
        self.s.scene(
            "더미 데이터 생성",
            f"{self.label(*first)}부터 {self.label(*last)}까지 "
            f"{len(self.months)}개월의 가계부를 시드 {self.args.seed}로 "
            "생성한다. 같은 시드는 항상 같은 데이터를 만든다.",
            "매달 월세·구독·통신비·급여가 정해진 날에 기록되고, 매일 "
            "1–4건(주말은 2–4건)의 식비·카페·교통 등 일상 지출이 가중치에 "
            "따라 생긴다. 주말 지출에는 '주말' 태그가 붙는다.",
        )
        self.dummy = self.files / "dummy.csv"
        rows = [row for year, month in self.months
                for row in month_rows(self.rng, year, month)]
        count = write_csv(self.dummy, iter(rows))
        self.s.file(self.dummy, 6)
        per_month = Counter(row[0][:7] for row in rows)
        per_category = Counter(row[2] for row in rows)
        print()
        print(f"    총 {count:,}건: " + ", ".join(
            f"{month} {n}건" for month, n in sorted(per_month.items())))
        print("    카테고리별: " + ", ".join(
            f"{name} {n}" for name, n in per_category.most_common()))

    def load(self) -> None:
        self.s.scene(
            "카테고리 등록과 가져오기",
            "더미 데이터가 쓰는 카테고리를 등록한 뒤 CSV를 import로 한 번에 "
            "가져온다. import는 모든 행을 먼저 검증하고, 하나라도 틀리면 "
            "아무것도 저장하지 않는다.",
        )
        for name in CATEGORIES:
            self.s.expect(self.s.run(["category", "add"], [name]), 0)
        print()
        print(self.s.style.command(
            f"  $ budget category add   × {len(CATEGORIES)}회")
            + self.s.style.dim("   입력: " + ", ".join(CATEGORIES)))
        self.s.cmd(["category", "list"])
        self.timed(["import", "--from", str(self.dummy)])
        self.s.cmd(["list", "--limit", "8"])

    def monthly(self) -> None:
        self.s.scene(
            "월별 분석",
            f"매달 예산을 {BUDGET:,}원으로 정하고 summary로 월별 수입·지출·"
            "잔액과 예산 사용률을 비교한다. 아래 비교 표는 각 달의 "
            "summary 출력에서 값을 모은 것이다.",
        )
        for year, month in self.months:
            self.s.expect(self.s.run(
                ["budget", "set", "--month", self.label(year, month),
                 "--amount", str(BUDGET)]), 0)
        print()
        print(self.s.style.command(
            f"  $ budget budget set --month <각 달> --amount {BUDGET}"
            f"   × {len(self.months)}회"))
        rows = [["월", "수입", "지출", "잔액", "예산 사용률", "경고"]]
        outputs = {}
        for year, month in self.months:
            label = self.label(year, month)
            result = self.s.run(["summary", "--month", label])
            self.s.expect(result, 0)
            outputs[label] = result.output
            found = figures(result.output)
            rows.append([label, found["Income"], found["Expense"],
                         found["Balance"], found["usage"], found["warning"]])
        print()
        print(self.s.style.command("  $ budget summary --month <각 달>"
                                   f"   × {len(self.months)}회 → 비교 표"))
        for line in table(rows, right={1, 2, 3, 4}):
            print(f"    {line}")
        over = [label for label, text in outputs.items()
                if "WARNING" in text]
        pick = over[-1] if over else self.label(*self.months[-1])
        self.s.say(f"{pick}의 summary 전체 출력 (지출 상위 5개 카테고리와 "
                   "예산 사용률):")
        self.s.cmd(["summary", "--month", pick])

    def search(self) -> None:
        last = self.label(*self.months[-1])
        year, month = self.months[-1]
        end = calendar.monthrange(year, month)[1]
        self.s.scene(
            "검색",
            "실제 규모의 장부에서 원하는 거래만 골라낸다. 결과가 길면 "
            "앞부분만 보이고 나머지 행 수를 표시한다.",
        )
        self.s.say("카페 지출 중 메모에 '스타벅스'가 있는 거래")
        self.s.cmd(["search", "--category", "카페", "--q", "스타벅스"],
                   max_rows=6)
        self.s.say(f"{last} 한 달의 택시비 (기간 + 카테고리)")
        self.s.cmd(["search", "--from", f"{last}-01", "--to",
                    f"{last}-{end:02d}", "--category", "택시"], max_rows=6)
        self.s.say("크리스마스 주간의 주말 지출")
        self.s.cmd(["search", "--from", f"{year}-12-21", "--to",
                    f"{year}-12-27", "--tag", "주말"], max_rows=8)
        self.s.say("고정비 태그가 붙은 거래 전체 (월세·구독·통신)")
        self.s.cmd(["search", "--tag", "고정비"], max_rows=6)

    def export_convert(self) -> None:
        last = self.label(*self.months[-1])
        self.s.scene(
            "내보내기와 형식 변환",
            f"{last} 거래를 CSV로 내보내고, 장부 전체를 다른 저장 형식으로 "
            "변환한 뒤 두 형식의 요약이 같은지 확인한다.",
        )
        out = self.files / f"{last}.csv"
        self.s.cmd(["export", "--month", last, "--out", str(out)])
        self.s.file(out, 4)
        other = "csv" if self.s.fmt == "jsonl" else "jsonl"
        self.s.cmd(["convert", "--to", other])
        mine = self.s.run(["summary", "--month", last])
        theirs = self.s.cmd(["summary", "--month", last], fmt=other,
                            quiet=True)
        same = mine.output == theirs.output
        print(f"    {self.s.fmt} 요약과 {other} 요약: "
              + ("동일" if same else "다름"))
        if not same:
            self.s.surprises.append("converted summary differs")

    def large(self) -> None:
        count = self.args.large
        self.s.scene(
            f"대용량 장부 ({count:,}건)",
            f"2017–2026년(10년)에 걸친 지출 {count:,}건을 새 장부로 가져오고 "
            "주요 명령의 소요 시간을 잰다. list는 최신 N건만 읽고 멈추며, "
            "summary는 해당 달보다 오래된 거래에 도달하면 읽기를 멈춘다. "
            "파일 전체를 메모리에 올리지 않고 제너레이터로 한 줄씩 읽기 "
            "때문이다.",
        )
        big = self.files / "large.csv"
        written = write_csv(big, large_rows(self.rng, count))
        size = big.stat().st_size / 1_048_576
        print()
        print(f"    생성: $DEMO/files/large.csv ({written:,}행, "
              f"{size:.1f} MiB)")
        large = Show(self.base / "large", self.s.style, fmt=self.s.fmt,
                     full_ids=self.s.full_ids, root=self.base,
                     prefix="budget --data-dir $DEMO/large")
        large.expect(large.run(["category", "add"], ["식비"]), 0)
        for name in DAILY:
            if name != "식비":
                large.expect(large.run(["category", "add"], [name]), 0)
        print(self.s.style.dim(
            "    (새 데이터 디렉토리 $DEMO/large 에 카테고리 등록)"))
        timings = [
            self.timed(["import", "--from", str(big)], show=large),
            self.timed(["list", "--limit", "5"], show=large),
            self.timed(["summary", "--month", "2026-12", "--top", "3"],
                       show=large),
            self.timed(["summary", "--month", "2017-01", "--top", "3"],
                       show=large),
            self.timed(["search", "--q", "심야 택시", "--from", "2026-12-01"],
                       show=large, max_rows=4),
        ]
        self.s.commands += large.commands
        self.s.surprises += large.surprises
        print()
        rows = [["명령", "소요 시간"]] + [[name, f"{sec:.2f}초"]
                                         for name, sec in timings]
        for line in table(rows, right={1}):
            print(f"    {line}")
        self.s.say("2026-12 요약은 파일 앞쪽(최신)만 읽고 끝나지만, 2017-01 "
                   "요약은 그 달까지 파일을 읽어 내려가야 하므로 더 오래 "
                   "걸린다.")

    def timed(self, args: Sequence[str], show: Show | None = None,
              max_rows: int | None = None) -> tuple[str, float]:
        runner = show or self.s
        start = time.perf_counter()
        result = runner.run(args)
        seconds = time.perf_counter() - start
        runner.print_result(args, result, max_rows=max_rows,
                            note=f"{seconds:.2f}초")
        runner.expect(result, 0)
        name = " ".join(Path(a).name if "/" in a else a for a in args)
        return name, seconds


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python3 scripts/demo_dummy.py",
        description="Demonstrate budget_app on generated dummy data "
        "through the real CLI in a temporary directory.",
    )
    parser.add_argument("--months", type=int, default=3,
                        help="months of dummy data ending 2026-12 "
                        "(1-24, default: 3)")
    parser.add_argument("--seed", type=int, default=2026,
                        help="random seed (default: 2026)")
    parser.add_argument("--large", type=int, default=IMPORT_LIMIT,
                        help="rows of the large ledger, 0 to skip "
                        f"(max {IMPORT_LIMIT:,}, default: {IMPORT_LIMIT:,})")
    parser.add_argument("--format", choices=("jsonl", "csv"),
                        default="jsonl",
                        help="ledger format (default: jsonl)")
    parser.add_argument("--pause", action="store_true",
                        help="wait for Enter before each scene")
    parser.add_argument("--keep-data", action="store_true",
                        help="keep the generated data and print its path")
    parser.add_argument("--full-ids", action="store_true",
                        help="show full UUIDs instead of 8 characters")
    parser.add_argument("--no-color", action="store_true",
                        help="plain output without ANSI colors")
    args = parser.parse_args(argv)
    if not 1 <= args.months <= 24:
        parser.error("--months must be between 1 and 24")
    if not 0 <= args.large <= IMPORT_LIMIT:
        parser.error(f"--large must be between 0 and {IMPORT_LIMIT}")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    base = Path(tempfile.mkdtemp(prefix="consol-budget-dummy-"))
    style = Style(color_wanted(args.no_color))
    show = Show(base / "data", style, pause=args.pause,
                full_ids=args.full_ids, fmt=args.format, root=base)
    print(style.title("Consol-Budget 더미 데이터 시연"))
    print(f"  데이터: 새 임시 디렉토리 $DEMO = {base}")
    print("  'budget'은 python -m budget_app --data-dir $DEMO/data 를 "
          "줄인 표기이다.")
    code = 1
    try:
        DummyDemo(show, base, args).run()
        code = show.finish(RECAP)
    except KeyboardInterrupt:
        print("\n중단했다.")
        code = 130
    finally:
        if args.keep_data:
            print(f"  시연 데이터 보존 위치: {base}")
        else:
            shutil.rmtree(base, ignore_errors=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
