"""Standard-library-only scaffold and implementation verification gate."""

import argparse
import ast
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


def check_sources() -> list[str]:
    """Check Python 3.10 syntax, static imports and basic style."""
    errors: list[str] = []
    local_modules = {
        path.name if path.is_dir() else path.stem
        for path in SRC.iterdir()
        if path.is_dir() or path.suffix == ".py"
    }
    # Scripts may share helpers by importing sibling script modules.
    scripts = {path.stem for path in (ROOT / "scripts").glob("*.py")}
    allowed = sys.stdlib_module_names | local_modules | scripts | {"tests"}
    for folder in (SRC, ROOT / "tests", ROOT / "scripts"):
        for path in sorted(folder.rglob("*.py")):
            relative = path.relative_to(ROOT)
            raw = path.read_text(encoding="utf-8")
            if not raw.endswith("\n"):
                errors.append(f"{relative}: missing final newline")
            for number, line in enumerate(raw.splitlines(), 1):
                if "\t" in line or line.rstrip() != line:
                    errors.append(f"{relative}:{number}: whitespace issue")
                if len(line) > 79:
                    errors.append(f"{relative}:{number}: exceeds 79 chars")
            try:
                tree = ast.parse(
                    raw, filename=str(relative), feature_version=(3, 10)
                )
            except SyntaxError as error:
                errors.append(f"{relative}: {error}")
                continue
            for node in ast.walk(tree):
                names: list[str] = []
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    if node.module:
                        names = [node.module]
                for name in names:
                    if name.split(".")[0] not in allowed:
                        errors.append(
                            f"{relative}:{node.lineno}: disallowed import "
                            f"{name}"
                        )
    return errors


def main() -> int:
    """Verify the scaffold or run the full unittest discovery gate."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bootstrap",
        action="store_true",
        help="Check scaffold only; does not verify application behavior.",
    )
    args = parser.parse_args()
    if sys.version_info < (3, 10):
        print("Python 3.10 or newer is required.", file=sys.stderr)
        return 1

    errors = check_sources()
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    print("Static source checks passed.")

    if args.bootstrap:
        print("Bootstrap only: no functional test was run.")
        return 0

    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(SRC))
    suite = unittest.defaultTestLoader.discover(
        str(ROOT / "tests"), pattern="test_*.py", top_level_dir=str(ROOT)
    )
    if suite.countTestCases() == 0:
        print("No tests discovered; full gate failed.", file=sys.stderr)
        return 1
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or result.testsRun == len(result.skipped):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
