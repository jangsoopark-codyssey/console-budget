# Project Structure

The delivered repository is an initial scaffold, not a completed application.
Inspect the tree before creating modules. The following is the intended map.

```text
Consol-Budget/
├── CLAUDE.md
├── README.md
├── .gitignore
├── agent/
│   ├── guides/
│   └── handoff/
├── docs/
│   ├── requirements-matrix.md
│   ├── data-formats.md
│   └── python-standard-library.md
├── database/                       # Runtime data, ignored by Git
├── scripts/
│   ├── check.py                    # Static checks + unittest gate
│   ├── validation.py               # E2E validation with assertions
│   ├── demo.py                     # Scenario demo for evaluators
│   ├── demo_dummy.py               # Generated-data demo
│   └── showcase.py                 # Shared demo presentation helpers
├── pyproject.toml                  # Packaging (package budget_app)
├── src/
│   └── budget_app/
│       ├── __init__.py             # __version__
│       ├── __main__.py             # Thin entry point
│       ├── cli.py                  # argparse, prompts, dispatch
│       ├── models.py               # Dataclasses and domain types
│       ├── validation.py           # Shared input/domain validation
│       ├── errors.py               # Domain/application exceptions
│       ├── decorators.py           # Shared error boundary
│       ├── services.py             # Use cases; split as necessary
│       ├── formatting.py           # Console table/summary rendering
│       └── storage/
│           ├── __init__.py
│           ├── base.py             # Repository interface (Protocol/ABC)
│           ├── jsonl.py            # JSONL serializer/reader
│           ├── csv.py              # CSV serializer/reader
│           ├── convert.py          # JSONL <-> CSV ledger conversion
│           └── atomic.py           # Safe temporary file replacement
└── tests/
    ├── __init__.py
    ├── test_models.py
    ├── test_storage.py
    ├── test_services.py
    └── test_cli.py
```

Names beyond the scaffold are proposed, not required. Avoid creating empty
modules merely to match a planned tree. Organize tests by actual responsibility.

## Dependency boundaries

CLI -> services -> repository interfaces -> file adapters -> filesystem.

Models, domain validation and exceptions are independent of CLI and concrete
storage. Services use typed repository contracts, never parse file rows or call
input()/print(). CLI owns user interaction, command routing and error rendering.
Formatting has no storage side effects. File adapters implement the same
contract for both formats. The composition root selects the backend once.

- Keep budget-specific code in budget_app. Only genuinely reusable,
  application-independent utilities may move into src/core/; do not create
  core preemptively. Avoid circular dependencies.
- Use dataclasses for domain records and at least two meaningful classes.
- Keep runtime files and any optional backup artifacts under database/ (or the
  user-specified data directory). Never store application source there.
- Keep agent-only rules in agent/guides/ and human/shared reference material in
  docs/. Keep README user-facing.
- No packaging build system or external dependencies are required for
  source-checkout execution. Use the documented PYTHONPATH invocation.
