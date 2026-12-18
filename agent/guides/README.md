# Agent Guide Index

Read this index on entry. Inspect the actual tree and the latest dated handoff;
do not assume the planned modules already exist.

| Guide | Use when |
| --- | --- |
| [workflow.md](workflow.md) | Starting, resuming, sequencing, or finishing work |
| [project-structure.md](project-structure.md) | Adding or moving files; defining module boundaries |
| [mission-requirements.md](mission-requirements.md) | Checking scope and resolving mission constraints |
| [cli-contract.md](cli-contract.md) | Designing commands, options, prompts, and output |
| [storage.md](storage.md) | Designing records, backends, ordering, persistence, or imports |
| [coding-convention.md](coding-convention.md) | Writing or reviewing Python code |
| [testing.md](testing.md) | Writing tests, executing checks, and collecting evidence |
| [handoff.md](handoff.md) | Recording each completed or blocked work unit |

Shared references, not agent instructions:
- [Requirements traceability matrix](../../docs/requirements-matrix.md)
- [Python standard-library reference](../../docs/python-standard-library.md)
- [Data formats](../../docs/data-formats.md)

Priority: explicit user instructions override the mission where they intentionally
extend it (both storage backends and `database/`). Mission requirements override
implementation preferences. Resolve remaining conflicts with the user; record
approved changes rather than silently weakening a requirement.
