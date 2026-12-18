"""Timestamped snapshot of one backend's ledger files (bonus).

Files are copied into a private staging directory next to the final
location and published with a single directory rename, so a snapshot
directory is either complete or absent. Backups are not a restore
command; restore manually by copying files back.
"""

import contextlib
import datetime
import os
from pathlib import Path
import shutil
import tempfile

from budget_app.errors import StorageError
from budget_app.storage import Ledger

_MAX_NAME_ATTEMPTS = 100


def backup_root(ledger: Ledger) -> Path:
    """Return ``<data-dir>/backups/<format>``."""
    return ledger.directory.parent / "backups" / ledger.storage_format.value


def create_backup(
    ledger: Ledger, now: datetime.datetime | None = None
) -> Path:
    """Copy every existing ledger file into a new snapshot directory.

    The directory name is the local timestamp ``YYYYMMDD-HHMMSS-ffffff``
    with a numeric suffix if needed; existing snapshots are never
    overwritten. Returns the published directory.
    """
    stamp = (now or datetime.datetime.now()).strftime("%Y%m%d-%H%M%S-%f")
    root = backup_root(ledger)
    staging: Path | None = None
    try:
        root.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=".staging-", dir=root))
        for path in ledger.paths:
            if path.exists():
                copy = staging / path.name
                shutil.copy2(path, copy)
                with copy.open("rb") as handle:
                    os.fsync(handle.fileno())
        for attempt in range(_MAX_NAME_ATTEMPTS):
            name = stamp if attempt == 0 else f"{stamp}-{attempt}"
            target = root / name
            if target.exists():
                continue
            try:
                os.rename(staging, target)
            except OSError:
                if target.exists():
                    continue
                raise
            staging = None
            return target
        raise StorageError(
            f"Could not choose a unique backup name in {root}.",
            "Wait a moment and retry the backup.",
        )
    except OSError as error:
        raise StorageError(
            f"Backup failed: {error.strerror or error}.",
            "Check free space and write permission for the data "
            "directory; no partial backup was published.",
        ) from None
    finally:
        if staging is not None:
            with contextlib.suppress(OSError):
                shutil.rmtree(staging)
