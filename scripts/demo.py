"""Scenario demo of budget_app for presenting it to evaluators.

One story -- a user keeping a December budget -- walks through every
feature in order: categories, recording, listing, search, update and
delete, budgets and the monthly summary, recurring transactions, CSV
export and import, backups, format conversion, error handling and safe
saving. Each scene prints a short narration, the command and its real
output. Nothing else is printed: assertions live in
``scripts/validation.py``.

The demo runs the real CLI in subprocesses inside a new temporary data
directory, shown as ``$DEMO``. It never touches ``database/``.

Usage (from the repository root)::

    python3 scripts/demo.py               # whole scenario, no pauses
    python3 scripts/demo.py --pause       # press Enter between scenes
    python3 scripts/demo.py --format csv  # start on the CSV ledger
    python3 scripts/demo.py --keep-data   # keep $DEMO and print its path
    python3 scripts/demo.py --full-ids    # show full UUIDs

Exit status: 0 if every command ended as expected, 1 otherwise, 130 if
interrupted.
"""

import argparse
from collections.abc import Sequence
import os
from pathlib import Path
import shutil
import sys
import tempfile

from showcase import (
    Show, Style, color_wanted, digest, posix_permissions, short_id,
)

MISSING_ID = "00000000-0000-4000-8000-000000000000"
CATEGORIES = ("식비", "카페", "교통", "쇼핑", "주거", "문화", "월급", "부수입")

# Interactive answers for `add`: date, type, category, amount, memo, tags.
FIRST = ("2026-12-05", "expense", "식비", "12000", "점심 김치찌개",
         "점심,회사")
MORE = (
    ("2026-12-01", "income", "월급", "3200000", "12월 급여", "salary"),
    ("2026-12-03", "expense", "교통", "62000", "교통카드 충전", ""),
    ("2026-12-08", "expense", "카페", "5800", "Starbucks 라떼", "coffee"),
    ("2026-12-12", "expense", "식비", "48000", "팀 송년회 저녁", "회식"),
    ("2026-12-14", "expense", "문화", "28000", "영화 관람", "주말"),
    ("2026-12-19", "expense", "카페", "6300", "starbucks 케이크",
     "coffee,주말"),
    ("2026-12-21", "expense", "쇼핑", "89000", "겨울 장갑", ""),
    ("2026-11-28", "expense", "식비", "9000", "점심 도시락", "점심"),
)
LAPTOP_BAG = ("2026-12-22", "expense", "쇼핑", "120000", "노트북 가방", "")
BANK_CSV = (
    "date,type,category,amount,memo,tags\n"
    "2026-12-24,expense,식비,35000,크리스마스 케이크,\"주말,파티\"\n"
    "2026-12-26,expense,교통,4500,택시,\n"
    "2026-12-27,income,부수입,150000,중고 거래,\n"
)
BAD_CSV = (
    "date,type,category,amount,memo,tags\n"
    "2026-12-28,expense,식비,8000,정상 행,\n"
    "2026-02-30,expense,식비,8000,없는 날짜,\n"
    "2026-12-29,expense,술집,30000,미등록 카테고리,\n"
)
RECAP = (
    ("시작하기", "--version, --help, 명령 목록"),
    ("카테고리", "category add / list (등록된 카테고리만 거래에 사용)"),
    ("거래 기록", "add 대화형 입력, 쉼표 태그, 한글 메모"),
    ("목록", "list (최신순 정렬 표), --limit"),
    ("검색", "search 기간·유형·카테고리·키워드·태그, 조건 조합"),
    ("수정·삭제", "update (지정 필드만 변경, ID 유지), delete"),
    ("예산·요약", "budget set/get, summary 수입·지출·잔액·순위·예산 초과 경고"),
    ("반복 거래", "recurring add/list/generate, 말일 보정, 중복 생성 방지"),
    ("CSV 입출력", "export (월·기간), import (검증 후 일괄 반영)"),
    ("백업", "backup 타임스탬프 스냅샷"),
    ("형식 변환", "convert JSONL ↔ CSV, 저장 파일 확인"),
    ("오류 처리", "재입력 안내, error/hint 메시지, 종료 코드 2"),
    ("안전한 저장", "읽기 전용 파일 거부, 원본 유지 (원자적 저장)"),
)


class Scenario:
    """The scenes of the demo, in presentation order."""

    def __init__(self, show: Show, base: Path) -> None:
        self.s = show
        self.base = base
        self.files = base / "files"
        self.files.mkdir()
        self.ids: dict[str, str] = {}
        show.total_scenes = len(RECAP)

    @property
    def other(self) -> str:
        return "csv" if self.s.fmt == "jsonl" else "jsonl"

    def add(self, answers: Sequence[str], key: str = "", *,
            compact: bool = True, exit_code: int = 0) -> None:
        result = self.s.ask(["add"], answers, compact=compact,
                            exit_code=exit_code)
        if key and result.uuids():
            self.ids[key] = result.uuids()[0]

    def run(self) -> None:
        for scene in (self.start, self.categories, self.record,
                      self.listing, self.search, self.edit,
                      self.budget, self.recurring, self.csv, self.backup,
                      self.convert, self.errors, self.safe_save):
            scene()

    # -- scenes ---------------------------------------------------------

    def start(self) -> None:
        self.s.scene(
            "시작하기 — 프로그램 확인",
            "budget_app은 콘솔에서 쓰는 개인 가계부이다. 하위 명령으로 "
            "모든 기능을 실행하며, 아래 시연의 모든 명령은 실제 CLI를 "
            "새 프로세스로 실행한 결과이다.",
        )
        self.s.cmd(["--version"])
        self.s.cmd(["--help"])

    def categories(self) -> None:
        self.s.scene(
            "카테고리 등록",
            "거래는 등록된 카테고리만 사용할 수 있다. 먼저 이번 달에 쓸 "
            "카테고리를 등록한다. 첫 명령은 프롬프트와 입력을 그대로 "
            "보이고, 같은 명령의 반복은 입력값만 한 줄로 줄여 보인다.",
        )
        self.s.ask(["category", "add"], [CATEGORIES[0]])
        for name in CATEGORIES[1:]:
            self.s.ask(["category", "add"], [name], compact=True)
        self.s.cmd(["category", "list"])

    def record(self) -> None:
        self.s.scene(
            "거래 기록",
            "add는 날짜·유형·카테고리·금액·메모·태그를 차례로 묻는다. "
            "날짜의 [ ] 안은 Enter만 눌렀을 때 쓰이는 오늘 날짜이다. "
            "저장 후 새 거래의 ID와 내용을 보여 준다.",
        )
        self.add(FIRST, "lunch", compact=False)
        self.s.say("12월 급여와 지출 몇 건, 그리고 지난달(11월) 거래 하나를 "
                   "더 기록한다.")
        for answers in MORE:
            key = {"겨울 장갑": "gloves", "starbucks 케이크": "cake"}.get(
                answers[4], "")
            self.add(answers, key)

    def listing(self) -> None:
        self.s.scene(
            "목록 조회 (정렬 표)",
            "list는 최신 거래부터 보여 준다. 열 너비는 한글을 2칸으로 "
            "계산해 맞추고, 금액은 오른쪽 정렬한다. --limit로 보여 줄 "
            "개수를 정한다.",
        )
        self.s.say("표의 ID는 읽기 쉽도록 앞 8자리만 표시한다 "
                   "(--full-ids로 전체 표시).")
        self.s.cmd(["list"])
        self.s.cmd(["list", "--limit", "3"])

    def search(self) -> None:
        self.s.scene(
            "검색",
            "search는 주어진 조건을 모두 만족하는 거래만 보여 준다. "
            "기간은 양 끝 날짜를 포함하고, --q는 메모를 대소문자 구분 "
            "없이 찾으며, --tag는 태그 하나와 정확히 일치해야 한다.",
        )
        self.s.say("카테고리로 찾기")
        self.s.cmd(["search", "--category", "카페"])
        self.s.say("메모 키워드: 대문자로 찾아도 'Starbucks'와 "
                   "'starbucks'가 모두 나온다.")
        self.s.cmd(["search", "--q", "STARBUCKS"])
        self.s.say("태그로 찾기")
        self.s.cmd(["search", "--tag", "주말"])
        self.s.say("조건 조합: 12월 첫 10일의 지출")
        self.s.cmd(["search", "--from", "2026-12-01", "--to", "2026-12-10",
                    "--type", "expense"])
        self.s.say("일치하는 거래가 없을 때")
        self.s.cmd(["search", "--q", "여행"])

    def edit(self) -> None:
        self.s.scene(
            "수정과 삭제",
            "update는 지정한 필드만 바꾸고 나머지 필드와 ID는 그대로 "
            "둔다. delete는 ID로 거래 하나를 지운다. ID는 list나 "
            "search 결과에서 확인한다.",
        )
        gloves, cake = self.ids["gloves"], self.ids["cake"]
        self.s.say(f"장갑({short_id(gloves)})을 할인가로 고친다.")
        self.s.cmd(["update", "--id", gloves, "--amount", "79000",
                    "--memo", "겨울 장갑 (할인)"])
        self.s.say(f"케이크({short_id(cake)}) 거래를 지운다.")
        self.s.cmd(["delete", "--id", cake])
        self.s.cmd(["search", "--category", "카페"])

    def budget(self) -> None:
        self.s.scene(
            "예산과 월 요약",
            "월 예산을 정하면 summary가 수입·지출·잔액, 지출이 큰 "
            "카테고리 순위와 함께 예산 사용률을 보여 준다. 지출이 예산을 "
            "넘으면 경고한다.",
        )
        self.s.cmd(["budget", "set", "--month", "2026-12",
                    "--amount", "300000"])
        self.s.cmd(["budget", "get", "--month", "2026-12"])
        self.s.cmd(["summary", "--month", "2026-12"])
        self.s.say("노트북 가방(120,000원)을 사면 예산을 넘는다.")
        self.add(LAPTOP_BAG)
        self.s.cmd(["summary", "--month", "2026-12", "--top", "3"])

    def recurring(self) -> None:
        self.s.scene(
            "반복 거래 (보너스)",
            "매달 같은 날 생기는 거래를 규칙으로 등록하고, 원하는 달에 "
            "한 번에 만든다. 31일 규칙은 짧은 달에 말일로 보정되고, 같은 "
            "달을 다시 생성해도 중복이 생기지 않는다.",
        )
        self.s.ask(["recurring", "add"],
                   ["expense", "주거", "650000", "31", "월세", "고정비"])
        self.s.ask(["recurring", "add"],
                   ["expense", "문화", "13900", "15", "OTT 구독", "구독"],
                   compact=True)
        self.s.cmd(["recurring", "list"])
        self.s.cmd(["recurring", "generate", "--month", "2027-02"])
        self.s.say("2월은 28일까지이므로 월세가 2월 28일에 생성된다.")
        self.s.cmd(["search", "--from", "2027-02-01", "--to", "2027-02-28"])
        self.s.say("같은 달을 다시 생성하면 새로 만들지 않는다.")
        self.s.cmd(["recurring", "generate", "--month", "2027-02"])

    def csv(self) -> None:
        self.s.scene(
            "CSV 내보내기와 가져오기",
            "export는 한 달(--month) 또는 기간(--from/--to)의 거래를 "
            "UTF-8 CSV로 새로 만든다. import는 CSV 전체를 먼저 검증한 뒤 "
            "모든 행을 새 ID로 한 번에 추가한다.",
        )
        out = self.files / "2026-12.csv"
        self.s.cmd(["export", "--month", "2026-12", "--out", str(out)])
        self.s.file(out, 4)
        bank = self.files / "bank.csv"
        bank.write_text(BANK_CSV, encoding="utf-8")
        self.s.say("은행 앱에서 받은 CSV를 가져온다.")
        self.s.file(bank)
        self.s.cmd(["import", "--from", str(bank)])
        self.s.cmd(["list", "--limit", "4"])

    def backup(self) -> None:
        self.s.scene(
            "백업 (보너스)",
            "backup은 현재 장부의 파일 4개를 시각이 이름인 새 디렉토리에 "
            "복사한다. 실행할 때마다 새 스냅샷이 생기고, 이전 스냅샷은 "
            "바뀌지 않는다.",
        )
        self.s.cmd(["backup"])
        folder = self.base / "backups" / self.s.fmt
        self.s.shell(f"ls {folder}",
                     *(p.name for p in sorted(folder.iterdir())))

    def convert(self) -> None:
        self.s.scene(
            "저장 형식 변환과 저장 파일",
            f"장부는 형식마다 독립적이다 ($DEMO/{self.s.fmt}/, "
            f"$DEMO/{self.other}/). convert는 현재 장부의 거래·카테고리·"
            "예산·반복 규칙을 ID 그대로 다른 형식으로 복사한다.",
        )
        folder = self.base / self.s.fmt
        self.s.file(folder / f"transactions.{self.s.fmt}", 2)
        self.s.cmd(["convert", "--to", self.other])
        self.s.file(self.base / self.other / f"transactions.{self.other}",
                    3)
        self.s.say(f"--format {self.other}로 변환된 장부를 읽으면 요약이 "
                   "같다.")
        mine = self.s.run(["summary", "--month", "2026-12"])
        theirs = self.s.cmd(["summary", "--month", "2026-12"],
                            fmt=self.other, quiet=True)
        same = mine.output == theirs.output
        print(f"    {self.s.fmt} 요약과 {self.other} 요약: "
              + ("동일" if same else "다름"))
        if not same:
            self.s.surprises.append("converted summary differs")

    def errors(self) -> None:
        self.s.scene(
            "오류 처리",
            "잘못된 입력은 프로그램을 멈추지 않는다. 대화형 입력은 이유를 "
            "알려 주고 같은 항목을 다시 묻는다. 명령 인자의 오류는 "
            "'error:'(원인)와 'hint:'(해결 방법)를 출력하고 종료 코드 2로 "
            "끝난다. 어느 경우든 데이터는 바뀌지 않는다.",
        )
        self.s.say("없는 날짜, 잘못된 유형, 미등록 카테고리, 쉼표가 든 "
                   "금액을 차례로 입력한다.")
        self.add(["2026-13-01", "2026-12-28", "spend", "expense", "술집",
                  "식비", "12,000", "12000", "야식", ""], compact=False)
        self.s.say("명령 인자 오류")
        self.s.cmd(["summary", "--month", "2026-13"], exit_code=2)
        self.s.cmd(["delete", "--id", MISSING_ID], exit_code=2)
        self.s.ask(["category", "remove"], ["식비"], exit_code=2)
        self.s.say("CSV에 잘못된 행이 하나라도 있으면 아무것도 가져오지 "
                   "않는다.")
        bad = self.files / "bad.csv"
        bad.write_text(BAD_CSV, encoding="utf-8")
        self.s.cmd(["import", "--from", str(bad)], exit_code=2)
        self.s.say("이미 있는 파일은 덮어쓰지 않는다.")
        self.s.cmd(["export", "--month", "2026-12",
                    "--out", str(self.files / "2026-12.csv")], exit_code=2)

    def safe_save(self) -> None:
        self.s.scene(
            "안전한 저장 (보너스: 원자적 저장)",
            "모든 저장은 같은 디렉토리의 임시 파일에 먼저 쓰고 한 번에 "
            "교체하므로, 실패해도 파일이 반쯤 쓰인 채 남지 않는다. 저장 "
            "전에 쓰기 권한도 검사해 읽기 전용 장부는 수정을 거부한다.",
        )
        tx = self.base / self.s.fmt / f"transactions.{self.s.fmt}"
        if not posix_permissions():
            self.s.say("이 환경(Windows 또는 root)에서는 권한 비트 시연을 "
                       "건너뛴다.")
            return
        before = digest(tx)
        self.s.shell(f"chmod 444 {tx}")
        os.chmod(tx, 0o444)
        try:
            self.add(["2026-12-30", "expense", "식비", "7000", "간식", ""],
                     exit_code=1)
            self.s.say("읽기는 그대로 가능하다.")
            self.s.cmd(["list", "--limit", "2"])
        finally:
            os.chmod(tx, 0o600)
        self.s.shell(f"chmod 600 {tx}")
        after = digest(tx)
        print(f"    파일 해시 전 {before} / 후 {after} → "
              + ("변경 없음" if before == after else "변경됨"))
        if before != after:
            self.s.surprises.append("read-only ledger changed")
        temps = [p.name for p in tx.parent.iterdir()
                 if p.name.endswith(".tmp")]
        print("    남은 임시 파일: " + (", ".join(temps) or "없음"))


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python3 scripts/demo.py",
        description="Present every budget_app feature as one scenario "
        "through the real CLI in a temporary directory.",
    )
    parser.add_argument("--format", choices=("jsonl", "csv"),
                        default="jsonl",
                        help="ledger to start with (default: jsonl)")
    parser.add_argument("--pause", action="store_true",
                        help="wait for Enter before each scene")
    parser.add_argument("--keep-data", action="store_true",
                        help="keep the generated data and print its path")
    parser.add_argument("--full-ids", action="store_true",
                        help="show full UUIDs instead of 8 characters")
    parser.add_argument("--no-color", action="store_true",
                        help="plain output without ANSI colors")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    base = Path(tempfile.mkdtemp(prefix="consol-budget-demo-"))
    style = Style(color_wanted(args.no_color))
    show = Show(base, style, pause=args.pause, full_ids=args.full_ids,
                fmt=args.format)
    print(style.title("Consol-Budget 시연 — 코디의 12월 가계부"))
    print(f"  데이터: 새 임시 디렉토리 $DEMO = {base}")
    print("  'budget'은 python -m budget_app --data-dir $DEMO 를 줄인 "
          "표기이다.")
    code = 1
    try:
        Scenario(show, base).run()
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
