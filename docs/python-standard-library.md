# Python Standard Library Reference

Development baseline: Python 3.10 and newer. The references below point to the
3.10 documentation so implementation does not accidentally depend on a newer
API. No third-party libraries are needed. The official documentation is the
reference for API semantics; this page is a project-oriented index.

| Module / reference | Expected role in Consol-Budget |
| --- | --- |
| [argparse](https://docs.python.org/3.10/library/argparse.html) | Commands, nested subcommands, long options and help |
| [dataclasses](https://docs.python.org/3.10/library/dataclasses.html) | Typed domain records |
| [typing](https://docs.python.org/3.10/library/typing.html) | Protocol, Iterator, type hints |
| [abc](https://docs.python.org/3.10/library/abc.html) | Optional abstract repository interfaces |
| [pathlib](https://docs.python.org/3.10/library/pathlib.html) | Cross-platform path handling |
| [json](https://docs.python.org/3.10/library/json.html) | Serialize and deserialize JSONL records |
| [csv](https://docs.python.org/3.10/library/csv.html) | CSV persistence and interchange, quoting and headers |
| [datetime](https://docs.python.org/3.10/library/datetime.html) | Date/month validation and timestamps |
| [calendar](https://docs.python.org/3.10/library/calendar.html) | Last day of month for recurring entries |
| [uuid](https://docs.python.org/3.10/library/uuid.html) | Unique transaction and repeatable occurrence IDs |
| [itertools](https://docs.python.org/3.10/library/itertools.html) | Lazy iteration and limit |
| [heapq](https://docs.python.org/3.10/library/heapq.html) | Merge sorted streams |
| [collections](https://docs.python.org/3.10/library/collections.html) | Category-level aggregations |
| [functools](https://docs.python.org/3.10/library/functools.html) | Decorators and wraps |
| [tempfile](https://docs.python.org/3.10/library/tempfile.html) | Temporary writes and isolated test fixtures |
| [os](https://docs.python.org/3.10/library/os.html) | fsync and atomic replacement |
| [shutil](https://docs.python.org/3.10/library/shutil.html) | Backup operations |
| [unicodedata](https://docs.python.org/3.10/library/unicodedata.html) | East Asian character display-width approximation |
| [unittest](https://docs.python.org/3.10/library/unittest.html) | Unit and integration tests |
| [unittest.mock](https://docs.python.org/3.10/library/unittest.mock.html) | Input simulation and I/O failure injection |
| [subprocess](https://docs.python.org/3.10/library/subprocess.html) | CLI process tests and exit codes |
| [ast](https://docs.python.org/3.10/library/ast.html) | Harness syntax/static import inspection |

Not every module is required; choose the smallest appropriate standard-library
solution.

## Language and style references

- [PEP 8 - Style Guide for Python Code](https://peps.python.org/pep-0008/)
- [PEP 484 - Type Hints](https://peps.python.org/pep-0484/)
- [Python tutorial: generators](https://docs.python.org/3.10/tutorial/classes.html#generators)
- [Python glossary: decorator](https://docs.python.org/3.10/glossary.html#term-decorator)
