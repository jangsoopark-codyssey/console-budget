"""Tests for atomic whole-file replacement."""

import os
from pathlib import Path
import stat
import tempfile
from typing import TextIO
import unittest
from unittest import mock

from budget_app.errors import StorageError
from budget_app.storage import atomic
from budget_app.storage.atomic import atomic_write

NO_POSIX_PERMISSIONS = os.name == "nt" or (
    hasattr(os, "geteuid") and os.geteuid() == 0
)


class AtomicWriteTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.target = self.root / "data.txt"
        self.target.write_bytes(b"original\n")

    def assert_untouched(self) -> None:
        self.assertEqual(self.target.read_bytes(), b"original\n")
        self.assertEqual(sorted(p.name for p in self.root.iterdir()),
                         ["data.txt"])

    def test_replaces_content(self) -> None:
        atomic_write(self.target, lambda handle: handle.write("새 값\n"))
        self.assertEqual(self.target.read_text(encoding="utf-8"), "새 값\n")
        self.assertEqual(len(list(self.root.iterdir())), 1)

    def test_creates_missing_file(self) -> None:
        created = self.root / "new.txt"
        atomic_write(created, lambda handle: handle.write("x"))
        self.assertEqual(created.read_text(encoding="utf-8"), "x")

    def test_writer_exception_preserves_original(self) -> None:
        def failing(handle: TextIO) -> None:
            handle.write("partial")
            raise ValueError("boom")

        with self.assertRaises(ValueError):
            atomic_write(self.target, failing)
        self.assert_untouched()

    def test_replace_failure_preserves_original(self) -> None:
        with mock.patch.object(
            atomic.os, "replace", side_effect=OSError(13, "denied")
        ):
            with self.assertRaises(StorageError) as caught:
                atomic_write(self.target, lambda h: h.write("new"))
        self.assertIn("unchanged", caught.exception.hint)
        self.assert_untouched()

    def test_fsync_failure_preserves_original(self) -> None:
        with mock.patch.object(
            atomic.os, "fsync", side_effect=OSError(28, "No space")
        ):
            with self.assertRaises(StorageError):
                atomic_write(self.target, lambda h: h.write("new"))
        self.assert_untouched()

    def test_missing_directory_reports_storage_error(self) -> None:
        with self.assertRaises(StorageError):
            atomic_write(self.root / "missing" / "f.txt",
                         lambda h: h.write("x"))

    @unittest.skipIf(NO_POSIX_PERMISSIONS, "POSIX bits as non-root")
    def test_read_only_file_is_refused(self) -> None:
        os.chmod(self.target, 0o444)
        self.addCleanup(os.chmod, self.target, 0o644)
        with self.assertRaises(StorageError) as caught:
            atomic_write(self.target, lambda h: h.write("x"))
        self.assertIn("write permission is denied for the file",
                      caught.exception.message)
        self.assertIn("unchanged", caught.exception.hint)
        self.assert_untouched()

    @unittest.skipIf(NO_POSIX_PERMISSIONS, "POSIX bits as non-root")
    def test_read_only_directory_is_refused(self) -> None:
        os.chmod(self.root, 0o555)
        self.addCleanup(os.chmod, self.root, 0o755)
        for target in (self.target, self.root / "new.txt"):
            with self.subTest(target=target.name):
                with self.assertRaises(StorageError) as caught:
                    atomic_write(target, lambda h: h.write("x"))
                self.assertIn("denied for the directory",
                              caught.exception.message)
        self.assert_untouched()

    def test_writer_is_not_called_when_refused(self) -> None:
        calls: list[str] = []
        # Everything exists, nothing is writable.
        with mock.patch.object(atomic.os, "access",
                               side_effect=lambda _p, m: m == os.F_OK):
            with self.assertRaises(StorageError):
                atomic_write(self.target, lambda h: calls.append("x"))
        self.assertEqual(calls, [])
        self.assert_untouched()

    @unittest.skipIf(os.name == "nt", "POSIX permission bits")
    def test_preserves_permission_bits(self) -> None:
        os.chmod(self.target, 0o640)
        atomic_write(self.target, lambda h: h.write("x"))
        self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o640)


if __name__ == "__main__":
    unittest.main()
