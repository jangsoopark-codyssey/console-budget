"""CSV serializer: UTF-8, exact header, standard quoting."""

from collections.abc import Iterable, Iterator
import csv
import io
from pathlib import Path
import re
from typing import TextIO

from budget_app.errors import StorageError
from budget_app.storage.base import RawRecord, RecordFormat, RecordSchema

_CANONICAL_INT = re.compile(r"0|-?[1-9][0-9]*")
_REPAIR_HINT = (
    "Fix the reported row so it matches the documented header, "
    "or restore the file from a backup."
)


def _join_tags(tags: object) -> str:
    if not isinstance(tags, (list, tuple)):
        raise TypeError("tags must be a list")
    return ",".join(str(tag) for tag in tags)


class CsvFormat(RecordFormat):
    """Reads and writes ``*.csv`` files with a mandatory header."""

    extension = "csv"

    def empty_content(self, schema: RecordSchema) -> str:
        buffer = io.StringIO(newline="")
        csv.writer(buffer).writerow(schema.field_names)
        return buffer.getvalue()

    def check_existing(self, path: Path, schema: RecordSchema) -> None:
        for _ in self._open_rows(path, schema, header_only=True):
            pass

    def read(
        self, path: Path, schema: RecordSchema
    ) -> Iterator[tuple[int, RawRecord]]:
        return self._open_rows(path, schema, header_only=False)

    def write(
        self,
        handle: TextIO,
        schema: RecordSchema,
        records: Iterable[RawRecord],
    ) -> None:
        writer = csv.writer(handle)
        writer.writerow(schema.field_names)
        for record in records:
            row: list[str] = []
            for name, kind in schema.fields:
                value = record[name]
                row.append(_join_tags(value) if kind == "tags" else str(value))
            writer.writerow(row)

    def _open_rows(
        self, path: Path, schema: RecordSchema, header_only: bool
    ) -> Iterator[tuple[int, RawRecord]]:
        try:
            with path.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.reader(handle, strict=True)
                self._check_header(path, reader, schema)
                if header_only:
                    return
                width = len(schema.fields)
                for row in reader:
                    number = reader.line_num
                    if len(row) != width:
                        raise StorageError(
                            f"{path}:{number}: expected {width} columns, "
                            f"found {len(row)}.",
                            _REPAIR_HINT,
                        )
                    yield number, self._decode(row, schema)
        except OSError as error:
            raise StorageError(
                f"Cannot read {path}: {error.strerror or error}.",
                "Check that the file exists and is readable.",
            ) from None
        except UnicodeDecodeError:
            raise StorageError(
                f"{path} is not valid UTF-8 text.", _REPAIR_HINT
            ) from None
        except csv.Error as error:
            raise StorageError(
                f"{path}: malformed CSV ({error}).", _REPAIR_HINT
            ) from None

    @staticmethod
    def _check_header(
        path: Path, reader: Iterator[list[str]], schema: RecordSchema
    ) -> None:
        header = next(reader, None)
        expected = list(schema.field_names)
        if header != expected:
            raise StorageError(
                f"{path}: invalid header {header!r}; expected "
                f"{','.join(expected)}.",
                _REPAIR_HINT,
            )

    @staticmethod
    def _decode(row: list[str], schema: RecordSchema) -> RawRecord:
        record: RawRecord = {}
        for (name, kind), text in zip(schema.fields, row):
            if kind == "int" and _CANONICAL_INT.fullmatch(text):
                record[name] = int(text)
            elif kind == "tags":
                record[name] = text.split(",") if text else []
            else:
                # Non-canonical integers stay text and fail validation.
                record[name] = text
        return record
