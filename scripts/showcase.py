"""Shared presentation helpers for the demo scripts.

``scripts/demo.py`` (scenario demo) and ``scripts/demo_dummy.py``
(dummy-data demo) both use this module. The demos drive the real CLI
(``python -m budget_app``) in subprocesses inside a temporary data
directory and print only what a user would see in a terminal: the command,
its answers to interactive prompts, and its output. Unlike
``scripts/validation.py`` they do not print assertions. Each command's
exit code is still checked quietly, and any surprise is reported at the
end.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
UUID_RE = re.compile(UUID)
ID_RULE = "-" * 36 + "  "
WIDTH = 78

# Every interactive prompt of the CLI. Error lines also contain ": ", so
# prompts are recognised by their exact text rather than by the colon.
PROMPT_RE = re.compile(
    r"Date \(YYYY-MM-DD\)(?: \[[0-9-]+\])?: "
    r"|Type \(income/expense\): "
    r"|Category \([^)\n]*\): "
    r"|Amount \(KRW, positive integer\): "
    r"|Day of month \(1-31\): "
    r"|Memo \(optional\): "
    r"|Tags \(optional, comma-separated\): "
    r"|Category name(?: to remove)?: "
)


def short_id(value: str) -> str:
    """First 8 characters of a UUID followed by an ellipsis."""
    return value[:8] + "…"


def shorten_ids(text: str) -> str:
    """Replace UUIDs with 9-character short forms, keeping tables aligned.

    A table whose first column holds IDs has a 36-dash rule under its
    header. That column is cut to 9 characters in the header, the rule and
    every row, so the remaining columns keep their alignment.
    """
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if line.startswith(ID_RULE):
            lines[index] = "-" * 9 + line[36:]
            if index and lines[index - 1].startswith("ID"):
                lines[index - 1] = "ID".ljust(9) + lines[index - 1][36:]
        elif UUID_RE.match(line):
            lines[index] = short_id(line[:36]) + line[36:]
    return UUID_RE.sub(lambda m: short_id(m.group(0)), "\n".join(lines))


@dataclass
class Result:
    """One finished CLI run (stdout and stderr merged in order)."""

    args: list[str]
    answers: list[str]
    exit_code: int
    output: str

    def uuids(self) -> list[str]:
        return UUID_RE.findall(self.output)


@dataclass
class Style:
    """ANSI styling, disabled for pipes, NO_COLOR or --no-color."""

    enabled: bool

    def _wrap(self, code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.enabled else text

    def title(self, text: str) -> str:
        return self._wrap("1;36", text)

    def command(self, text: str) -> str:
        return self._wrap("1;33", text)

    def answer(self, text: str) -> str:
        return self._wrap("1;32", text)

    def dim(self, text: str) -> str:
        return self._wrap("2", text)

    def bad(self, text: str) -> str:
        return self._wrap("1;31", text)

    def good(self, text: str) -> str:
        return self._wrap("1;32", text)


def color_wanted(disabled: bool) -> bool:
    return (not disabled and "NO_COLOR" not in os.environ
            and sys.stdout.isatty())


@dataclass
class Show:
    """Runs CLI commands against one data directory and prints them."""

    data_dir: Path
    style: Style
    pause: bool = False
    full_ids: bool = False
    fmt: str = "jsonl"
    root: Path | None = None
    prefix: str = "budget"
    commands: int = 0
    surprises: list[str] = field(default_factory=list)
    scene_count: int = 0
    total_scenes: int = 0

    # -- plumbing -------------------------------------------------------

    def env(self) -> dict[str, str]:
        env = dict(os.environ)
        env["PYTHONPATH"] = str(SRC)
        env["PYTHONIOENCODING"] = "utf-8"
        # Unbuffered output keeps prompts, results and errors in the
        # order a terminal would show them.
        env["PYTHONUNBUFFERED"] = "1"
        return env

    def run(self, args: Sequence[str], answers: Sequence[str] = (),
            fmt: str | None = None) -> Result:
        """Run the CLI once in a new process without printing anything."""
        command = [sys.executable, "-m", "budget_app", "--data-dir",
                   str(self.data_dir)]
        use = fmt or self.fmt
        if use != "jsonl":
            command += ["--format", use]
        command += list(args)
        completed = subprocess.run(
            command, input="".join(f"{a}\n" for a in answers),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", env=self.env(), cwd=ROOT, timeout=600,
        )
        self.commands += 1
        return Result(list(args), list(answers), completed.returncode,
                      completed.stdout)

    def readable(self, text: str) -> str:
        text = text.replace(str(self.root or self.data_dir), "$DEMO")
        return text if self.full_ids else shorten_ids(text)

    def shown_command(self, args: Sequence[str],
                      fmt: str | None = None) -> str:
        parts = []
        use = fmt or self.fmt
        if use != "jsonl":
            parts += ["--format", use]
        for arg in args:
            if arg == "" or re.search(r"[\s,\"']", arg):
                arg = '"' + arg.replace('"', '\\"') + '"'
            parts.append(arg)
        return self.readable(f"{self.prefix} " + " ".join(parts))

    def expect(self, result: Result, exit_code: int) -> None:
        if result.exit_code != exit_code:
            note = (f"`{self.shown_command(result.args)}` exited "
                    f"{result.exit_code} (expected {exit_code})")
            self.surprises.append(note)
            print(self.style.bad(f"    !! {note}"))

    # -- printing -------------------------------------------------------

    def scene(self, title: str, *story: str) -> None:
        """Start a numbered scene with a short narration."""
        if self.scene_count and self.pause:
            self.wait()
        self.scene_count += 1
        label = f"[{self.scene_count}/{self.total_scenes}] {title}"
        print()
        print(self.style.title("━" * WIDTH))
        print(self.style.title(f" {label}"))
        print(self.style.title("━" * WIDTH))
        for paragraph in story:
            for line in wrap(paragraph, WIDTH - 2):
                print(f"  {line}")

    def say(self, text: str) -> None:
        """A short note between commands."""
        print()
        for number, line in enumerate(wrap(text, WIDTH - 4)):
            mark = "▸" if number == 0 else " "
            print(self.style.dim(f"  {mark} {line}"))

    def output(self, text: str) -> None:
        for line in self.readable(text).rstrip("\n").split("\n"):
            if line.startswith("error:") or line.startswith("WARNING"):
                line = self.style.bad(line)
            elif line.startswith("hint:"):
                line = self.style.dim(line)
            print(f"    {line}")

    def cmd(self, args: Sequence[str], *, exit_code: int = 0,
            fmt: str | None = None, quiet: bool = False,
            max_rows: int | None = None) -> Result:
        """Run a non-interactive command and print it with its output."""
        result = self.run(args, fmt=fmt)
        self.print_result(args, result, fmt=fmt, quiet=quiet,
                          max_rows=max_rows)
        self.expect(result, exit_code)
        return result

    def print_result(self, args: Sequence[str], result: Result, *,
                     fmt: str | None = None, quiet: bool = False,
                     max_rows: int | None = None, note: str = "") -> None:
        print()
        head = self.style.command(f"  $ {self.shown_command(args, fmt)}")
        print(head + (self.style.dim(f"   ({note})") if note else ""))
        if not quiet and result.output.strip():
            self.output(trim_rows(result.output, max_rows))
        self.exit_note(result)

    def ask(self, args: Sequence[str], answers: Sequence[str], *,
            exit_code: int = 0, compact: bool = False) -> Result:
        """Run an interactive command and print its prompt transcript.

        The full form shows each prompt followed by the answer typed. The
        compact form shows the answers on one line followed by the result,
        for repeated commands whose prompts were already shown in full.
        """
        result = self.run(args, answers)
        print()
        head = f"  $ {self.shown_command(args)}"
        if compact:
            typed = " / ".join(a if a else "(빈 줄)" for a in answers)
            print(self.style.command(head) + self.style.dim("   입력: ")
                  + self.style.answer(typed))
            self.output(PROMPT_RE.sub("", result.output))
        else:
            print(self.style.command(head) + self.style.dim("   (대화형)"))
            self.transcript(result.output, answers)
        self.exit_note(result)
        self.expect(result, exit_code)
        return result

    def transcript(self, output: str, answers: Sequence[str]) -> None:
        """Insert each typed answer after the prompt that consumed it."""
        pieces: list[str] = []
        position = 0
        for index, match in enumerate(PROMPT_RE.finditer(output)):
            pieces.append(output[position:match.end()])
            if index < len(answers):
                typed = answers[index] if answers[index] else "(빈 줄)"
                pieces.append("\0" + typed + "\1\n")
            position = match.end()
        pieces.append(output[position:])
        text = self.readable("".join(pieces)).rstrip("\n")
        for line in text.split("\n"):
            prompt, _, typed = line.partition("\0")
            typed = typed.rstrip("\1")
            if prompt.startswith("error:"):
                print("    " + self.style.bad(prompt))
            elif prompt.startswith("hint:"):
                print("    " + self.style.dim(prompt))
            elif typed:
                print(f"    {prompt}" + self.style.answer(typed))
            else:
                print(f"    {prompt}")

    def exit_note(self, result: Result) -> None:
        if result.exit_code:
            print(self.style.dim(f"    (종료 코드 {result.exit_code})"))

    def file(self, path: Path, lines: int | None = None) -> None:
        """Show a file (`cat`) or its first lines (`head -n`)."""
        print()
        shown = self.readable(str(path))
        verb = "cat" if lines is None else f"head -n {lines}"
        print(self.style.command(f"  $ {verb} {shown}"))
        with path.open(encoding="utf-8") as handle:
            for number, line in enumerate(handle):
                if lines is not None and number >= lines:
                    break
                print(f"    {self.readable(line.rstrip(chr(10)))}")

    def shell(self, text: str, *output: str) -> None:
        """Show a shell step the demo performs itself (e.g. chmod)."""
        print()
        print(self.style.command(f"  $ {self.readable(text)}"))
        for line in output:
            print(f"    {self.readable(line)}")

    def wait(self) -> None:
        try:
            input(self.style.dim("\n  [Enter] 다음 장면 … "))
        except EOFError:
            self.pause = False

    def finish(self, recap: Sequence[tuple[str, str]]) -> int:
        """Print the recap table and return the exit status."""
        print()
        print(self.style.title("━" * WIDTH))
        print(self.style.title(" 시연 요약"))
        print(self.style.title("━" * WIDTH))
        width = max(display_width(name) for name, _ in recap)
        for name, what in recap:
            pad = " " * (width - display_width(name))
            print(f"  {name}{pad}  {what}")
        print()
        print(f"  실행한 CLI 명령: {self.commands}회 (모두 별도 프로세스)")
        if self.surprises:
            print(self.style.bad(f"  예상과 다른 결과 {len(self.surprises)}건:"))
            for note in self.surprises:
                print(self.style.bad(f"    - {note}"))
            return 1
        print(self.style.good("  모든 명령이 예상한 결과로 끝났다."))
        return 0


def trim_rows(text: str, max_rows: int | None) -> str:
    """Keep the first `max_rows` table rows and note how many were cut."""
    if max_rows is None:
        return text
    kept: list[str] = []
    rows = omitted = 0
    marked = False
    for line in text.split("\n"):
        if UUID_RE.match(line):
            rows += 1
            if rows > max_rows:
                omitted += 1
                continue
        elif omitted and not marked:
            kept.append(f"… ({omitted}행 생략)")
            marked = True
        kept.append(line)
    return "\n".join(kept)


def wrap(text: str, width: int) -> list[str]:
    """Word-wrap by terminal width (Hangul counts as 2 columns)."""
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}" if current else word
        if current and display_width(candidate) > width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def display_width(text: str) -> int:
    """Terminal width of text: Hangul and other wide characters count 2."""
    return sum(2 if is_wide(char) else 1 for char in text)


def is_wide(char: str) -> bool:
    code = ord(char)
    return (0x1100 <= code <= 0x115F or 0x2E80 <= code <= 0xA4CF
            or 0xAC00 <= code <= 0xD7A3 or 0xF900 <= code <= 0xFAFF
            or 0xFE30 <= code <= 0xFE4F or 0xFF00 <= code <= 0xFF60
            or 0xFFE0 <= code <= 0xFFE6)


def digest(path: Path) -> str:
    """First 16 hex digits of a file's SHA-256 hash."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def posix_permissions() -> bool:
    """True when chmod restrictions apply (not Windows, not root)."""
    return os.name != "nt" and not (
        hasattr(os, "geteuid") and os.geteuid() == 0
    )
