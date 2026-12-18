"""JSON Lines serializer: one JSON object per line, UTF-8."""

from collections.abc import Iterable, Iterator
import json
from pathlib import Path
from typing import TextIO

from budget_app.errors import StorageError
from budget_app.storage.base import RawRecord, RecordFormat, RecordSchema

_REPAIR_HINT = (
    "Fix or remove the reported line (one JSON object per line), "
    "or restore the file from a backup."
)


class JsonlFormat(RecordFormat):
    """Reads and writes ``*.jsonl`` files."""

    extension = "jsonl"

    def empty_content(self, schema: RecordSchema) -> str:
        return ""

    def check_existing(self, path: Path, schema: RecordSchema) -> None:
        # JSONL has no header; records are validated as they are read.
        if not path.is_file():
            raise StorageError(
                f"{path} is not a regular file.",
                "Remove or rename it so the ledger can be initialized.",
            )

    def read(
        self, path: Path, schema: RecordSchema
    ) -> Iterator[tuple[int, RawRecord]]:
        try:
            with path.open("r", encoding="utf-8", newline="") as handle:
                for number, line in enumerate(handle, 1):
                    yield number, self._decode(path, number, line, schema)
        except OSError as error:
            raise StorageError(
                f"Cannot read {path}: {error.strerror or error}.",
                "Check that the file exists and is readable.",
            ) from None
        except UnicodeDecodeError:
            raise StorageError(
                f"{path} is not valid UTF-8 text.", _REPAIR_HINT
            ) from None

    def write(
        self,
        handle: TextIO,
        schema: RecordSchema,
        records: Iterable[RawRecord],
    ) -> None:
        names = schema.field_names
        for record in records:
            ordered = {name: record[name] for name in names}
            handle.write(
                json.dumps(
                    ordered, ensure_ascii=False, separators=(",", ":")
                )
            )
            handle.write("\n")

    @staticmethod
    def _decode(
        path: Path, number: int, line: str, schema: RecordSchema
    ) -> RawRecord:
        where = f"{path}:{number}"
        text = line.rstrip("\r\n")
        if not text.strip():
            raise StorageError(f"{where}: blank line.", _REPAIR_HINT)
        try:
            value = json.loads(text)
        except json.JSONDecodeError as error:
            raise StorageError(
                f"{where}: malformed JSON ({error.msg}).", _REPAIR_HINT
            ) from None
        if not isinstance(value, dict):
            raise StorageError(
                f"{where}: expected a JSON object.", _REPAIR_HINT
            )
        expected = set(schema.field_names)
        if set(value) != expected:
            raise StorageError(
                f"{where}: fields must be exactly "
                f"{', '.join(schema.field_names)}.",
                _REPAIR_HINT,
            )
        for name, kind in schema.fields:
            item = value[name]
            if kind == "str":
                valid = isinstance(item, str)
            elif kind == "int":
                valid = isinstance(item, int) and not isinstance(item, bool)
            else:
                valid = isinstance(item, list) and all(
                    isinstance(tag, str) for tag in item
                )
            if not valid:
                raise StorageError(
                    f"{where}: field {name!r} has the wrong JSON type.",
                    _REPAIR_HINT,
                )
        return value
