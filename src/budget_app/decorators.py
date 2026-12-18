"""Cross-cutting CLI concerns implemented as decorators."""

from collections.abc import Callable
import functools
import sys
from typing import TypeVar

from budget_app.errors import (
    EXIT_INTERRUPTED,
    EXIT_OPERATIONAL,
    EXIT_USAGE,
    BudgetAppError,
)

F = TypeVar("F", bound=Callable[..., int])


def report_error(message: str, hint: str = "") -> None:
    """Write an error and an optional remedy to stderr."""
    print(f"error: {message}", file=sys.stderr)
    if hint:
        print(f"hint: {hint}", file=sys.stderr)


def cli_errors(func: F) -> F:
    """Map failures of a command handler to messages and exit codes.

    Expected :class:`BudgetAppError` failures print their reason and
    hint. Interrupts and end of input abort without saving. Any other
    exception is reported without a traceback as an operational
    failure. The wrapped handler's return value is the exit code.
    """

    @functools.wraps(func)
    def wrapper(*args: object, **kwargs: object) -> int:
        try:
            return func(*args, **kwargs)
        except BudgetAppError as error:
            report_error(error.message, error.hint)
            return error.exit_code
        except KeyboardInterrupt:
            print(file=sys.stderr)
            report_error("Interrupted; nothing was saved.")
            return EXIT_INTERRUPTED
        except EOFError:
            print(file=sys.stderr)
            report_error(
                "Input ended before all fields were entered; nothing "
                "was saved.",
                "Provide every prompted value (memo and tags may be "
                "empty lines).",
            )
            return EXIT_USAGE
        except Exception as error:  # noqa: BLE001 - CLI boundary
            report_error(
                f"Unexpected {type(error).__name__}: {error}",
                "This is a bug; please report the command you ran.",
            )
            return EXIT_OPERATIONAL

    return wrapper  # type: ignore[return-value]
