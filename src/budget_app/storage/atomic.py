"""Safe whole-file replacement.

The replacement is written to a temporary file in the destination's
directory, flushed and fsynced, then moved over the target with
``os.replace``. Any failure before the replace leaves the original
bytes untouched and removes the temporary file. This protects one file
against partial writes; it is not a lock or a multi-file transaction.

Because the target is replaced rather than opened for writing, POSIX
would allow modifying a read-only file whenever its directory is
writable. :func:`check_writable` therefore refuses read-only files and
directories before anything is written.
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


def check_writable(path: Path) -> None:
    """Refuse to replace a read-only file or write into a read-only
    directory; raise :class:`StorageError` before any data is written.

    A missing file or directory is not checked here: creating it is
    allowed, and a missing directory is reported by the write itself.
    ``os.access`` uses the real user's permissions (so root bypasses
    mode bits) and, on Windows, the read-only attribute.
    """
    if os.access(path, os.F_OK) and not os.access(path, os.W_OK):
        raise StorageError(
            f"Cannot write {path}: write permission is denied for the "
            "file (read-only or locked).",
            f"Restore write permission (e.g. chmod u+w {path}, and clear "
            "any lock flag) or choose another --data-dir; the original "
            "file was left unchanged.",
        )
    directory = path.parent
    if os.access(directory, os.F_OK) and not os.access(
        directory, os.W_OK | os.X_OK
    ):
        raise StorageError(
            f"Cannot write in {directory}: write permission is denied "
            "for the directory.",
            f"Restore write permission (e.g. chmod u+w {directory}) or "
            "choose another --data-dir; the original file was left "
            "unchanged.",
        )


def atomic_write(path: Path, write: Writer) -> None:
    """Replace ``path`` with the text produced by ``write``.

    ``write`` receives a UTF-8 text handle opened with ``newline=""``.
    Exceptions raised by ``write`` propagate unchanged after cleanup;
    operating-system failures are reported as :class:`StorageError`.
    """
    check_writable(path)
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
