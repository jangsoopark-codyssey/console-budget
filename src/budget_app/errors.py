"""Application exception hierarchy.

Every expected failure carries a human-readable reason, an actionable
hint and a process exit code so the CLI boundary can report it without
a traceback. Unforeseen defects are not subclasses of these types.
"""

EXIT_OK = 0
EXIT_OPERATIONAL = 1
EXIT_USAGE = 2
EXIT_INTERRUPTED = 130


class BudgetAppError(Exception):
    """Base class for expected application failures."""

    exit_code: int = EXIT_OPERATIONAL

    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


class ValidationError(BudgetAppError):
    """User or record input violates a domain rule."""

    exit_code = EXIT_USAGE


class NotFoundError(BudgetAppError):
    """A referenced record (transaction, category, ...) does not exist."""

    exit_code = EXIT_USAGE


class ConflictError(BudgetAppError):
    """A mutation would violate uniqueness or referential integrity."""

    exit_code = EXIT_USAGE


class StorageError(BudgetAppError):
    """Persistent data is unreadable, corrupt, or cannot be written."""

    exit_code = EXIT_OPERATIONAL


class IdCollisionError(StorageError):
    """A newly generated identifier already exists in the ledger."""
