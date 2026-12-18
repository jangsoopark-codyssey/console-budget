# Coding Convention

- Python 3.10 minimum. Use only the Python standard library; no pip installs,
  requirements with third-party dependencies, or external runtime tools.
- Follow PEP 8: four spaces, no tabs, 79-character code lines, 72-character
  comments/docstrings where feasible, lowercase snake_case modules/functions/
  variables, PascalCase classes, UPPER_CASE constants.
- Separate standard-library and local imports; prefer explicit imports.
- Type-hint public functions, methods and record fields, including return
  values, Iterator/Iterable contracts and Optional values. Prefer built-in
  generics and Python 3.10-compatible union syntax. No newer-only APIs.
- Use dataclasses for records; type aliases or Enum where useful. Keep amount
  arithmetic in integers; only budget display uses percentage division.
- Use `with` blocks for I/O, pathlib for filesystem paths, and specific
  exceptions. Avoid broad catches except at the CLI boundary.
- Separate expected domain failures (validation, not found, storage corruption)
  from unforeseen defects. CLI error decorator should use functools.wraps and
  map exceptions to exit codes; do not swallow interrupts or errors silently.
- Keep __main__.py thin; expose testable CLI entry function such as
  main(argv: Sequence[str] | None = None) -> int, and raise SystemExit(main()).
- Avoid globals with mutable state, import-time file writes, hidden prompts in
  domain logic, duplicate business rules across adapters, and hard-coded
  absolute paths.
- Document public contracts and non-obvious invariants, not trivial statements.
- Use standard-library unittest. The harness checks syntax, common style
  issues, and static imports, but is not a full PEP 8 checker or static type
  checker. Review type hints and code style manually.
