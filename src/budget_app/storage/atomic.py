"""Safe whole-file replacement.

The replacement is written to a temporary file in the destination's
directory, flushed and fsynced, then moved over the target with
``os.replace``. Any failure before the replace leaves the original
bytes untouched and removes the temporary file. This protects one file
against partial writes; it is not a lock or a multi-file transaction.
"""

from collections.abc import Callable
import contextlib
import os
from pathlib import Path
import stat
import tempfile
from typing import TextIO

from budget_app.errors import StorageError

Writer = Callable[[TextIO], None]


def atomic_write(path: Path, write: Writer) -> None:
    """Replace ``path`` with the text produced by ``write``.

    ``write`` receives a UTF-8 text handle opened with ``newline=""``.
    Exceptions raised by ``write`` propagate unchanged after cleanup;
    operating-system failures are reported as :class:`StorageError`.
    """
    directory = path.parent
    try:
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{path.name}.", suffix=".tmp", dir=directory
        )
    except OSError as error:
        raise _storage_error(path, error) from None
    temp_path = Path(temp_name)
    committed = False
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            write(handle)
            handle.flush()
            os.fsync(handle.fileno())
        _copy_mode(path, temp_path)
        os.replace(temp_path, path)
        committed = True
    except OSError as error:
        raise _storage_error(path, error) from None
    finally:
        if not committed:
            with contextlib.suppress(OSError):
                temp_path.unlink()


def _copy_mode(source: Path, target: Path) -> None:
    """Keep the original file's permission bits on the replacement."""
    try:
        mode = stat.S_IMODE(source.stat().st_mode)
    except FileNotFoundError:
        return
    os.chmod(target, mode)


def _storage_error(path: Path, error: OSError) -> StorageError:
    reason = error.strerror or error.__class__.__name__
    return StorageError(
        f"Cannot write {path}: {reason}.",
        "Check that the data directory exists, is writable and has "
        "free space; the original file was left unchanged.",
    )
