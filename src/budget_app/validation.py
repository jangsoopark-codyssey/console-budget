"""Shared domain validation used by the CLI, services and storage.

Parsers accept raw input and return canonical values or raise
:class:`ValidationError` with a reason and a hint. They never perform
I/O or prompt the user.
"""

from collections.abc import Iterable
import calendar
import datetime
import re
import uuid

from budget_app.errors import ValidationError
from budget_app.models import (
    Budget,
    Category,
    RecurringRule,
    SearchCriteria,
    Transaction,
    TransactionType,
)

_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_MONTH_RE = re.compile(r"\d{4}-(0[1-9]|1[0-2])")
_AMOUNT_RE = re.compile(r"[1-9][0-9]*")
_DATE_HINT = "Use a real calendar date in YYYY-MM-DD form, e.g. 2026-12-18."
_MONTH_HINT = "Use YYYY-MM form with month 01-12, e.g. 2026-12."
_AMOUNT_HINT = (
    "Enter a positive whole number of KRW without signs, separators, "
    "decimals or leading zeros, e.g. 15000."
)


def _has_control(text: str) -> bool:
    return any(ord(char) < 32 or ord(char) == 127 for char in text)


def parse_date(value: object) -> datetime.date:
    """Parse a strict canonical YYYY-MM-DD calendar date."""
    if isinstance(value, datetime.date) and not isinstance(
        value, datetime.datetime
    ):
        return value
    if not isinstance(value, str) or not _DATE_RE.fullmatch(value):
        raise ValidationError(f"Invalid date: {value!r}.", _DATE_HINT)
    try:
        parsed = datetime.date(
            int(value[0:4]), int(value[5:7]), int(value[8:10])
        )
    except ValueError:
        raise ValidationError(
            f"Invalid date: {value!r} does not exist.", _DATE_HINT
        ) from None
    return parsed


def parse_month(value: object) -> str:
    """Parse a strict canonical YYYY-MM month and return it."""
    if not isinstance(value, str) or not _MONTH_RE.fullmatch(value):
        raise ValidationError(f"Invalid month: {value!r}.", _MONTH_HINT)
    if value[0:4] == "0000":
        raise ValidationError(f"Invalid month: {value!r}.", _MONTH_HINT)
    return value


def parse_type(value: object) -> TransactionType:
    """Parse a transaction type: exactly ``income`` or ``expense``."""
    if isinstance(value, TransactionType):
        return value
    if isinstance(value, str):
        for member in TransactionType:
            if value == member.value:
                return member
    raise ValidationError(
        f"Invalid type: {value!r}.", "Use 'income' or 'expense'."
    )


def parse_amount(value: object, label: str = "amount") -> int:
    """Parse a positive integer KRW amount from str or int."""
    if isinstance(value, bool):
        raise ValidationError(f"Invalid {label}: {value!r}.", _AMOUNT_HINT)
    if isinstance(value, int):
        if value > 0:
            return value
        raise ValidationError(
            f"Invalid {label}: {value} is not positive.", _AMOUNT_HINT
        )
    if isinstance(value, str) and _AMOUNT_RE.fullmatch(value):
        return int(value)
    raise ValidationError(f"Invalid {label}: {value!r}.", _AMOUNT_HINT)


def parse_category_name(value: object) -> str:
    """Trim and validate a category name (case-sensitive identity)."""
    if not isinstance(value, str):
        raise ValidationError(
            f"Invalid category name: {value!r}.", "Enter a text name."
        )
    name = value.strip()
    if not name:
        raise ValidationError(
            "Category name is empty.", "Enter a non-empty category name."
        )
    if _has_control(name):
        raise ValidationError(
            f"Category name {name!r} contains control characters.",
            "Use printable characters only.",
        )
    return name


def parse_memo(value: object) -> str:
    """Trim an optional memo; an empty memo is allowed."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValidationError(
            f"Invalid memo: {value!r}.", "Enter the memo as text."
        )
    memo = value.strip()
    if _has_control(memo):
        raise ValidationError(
            "Memo contains line breaks or control characters.",
            "Enter the memo on a single line.",
        )
    return memo


def parse_tags(value: object) -> tuple[str, ...]:
    """Normalize tags from a comma-separated string or a list.

    Items are trimmed, empty items are dropped and duplicates removed
    while preserving first-occurrence order. A list item may not itself
    contain a comma.
    """
    if value is None:
        return ()
    items: Iterable[object]
    if isinstance(value, str):
        items = value.split(",")
    elif isinstance(value, (list, tuple)):
        items = value
        for item in items:
            if isinstance(item, str) and "," in item:
                raise ValidationError(
                    f"Invalid tag {item!r}: tags cannot contain commas.",
                    "Split it into separate tags.",
                )
    else:
        raise ValidationError(
            f"Invalid tags: {value!r}.",
            "Enter tags as comma-separated text, e.g. meal,lunch.",
        )
    result: list[str] = []
    for item in items:
        if not isinstance(item, str):
            raise ValidationError(
                f"Invalid tag: {item!r}.", "Tags must be text."
            )
        tag = item.strip()
        if _has_control(tag):
            raise ValidationError(
                f"Tag {tag!r} contains control characters.",
                "Use printable characters only.",
            )
        if tag and tag not in result:
            result.append(tag)
    return tuple(result)


def parse_transaction_id(value: object) -> str:
    """Validate an opaque transaction identifier."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(
            f"Invalid transaction ID: {value!r}.",
            "Copy the ID shown by add, list or search.",
        )
    if value != value.strip() or _has_control(value) or "," in value:
        raise ValidationError(
            f"Invalid transaction ID: {value!r}.",
            "Copy the ID shown by add, list or search.",
        )
    return value


def new_transaction_id() -> str:
    """Return a fresh opaque identifier (uuid4)."""
    return str(uuid.uuid4())


def build_transaction(
    *,
    id: object,
    date: object,
    type: object,
    category: object,
    amount: object,
    memo: object = "",
    tags: object = (),
) -> Transaction:
    """Validate every field and build a :class:`Transaction`.

    Category *registration* is a cross-record rule enforced by services.
    """
    return Transaction(
        id=parse_transaction_id(id),
        date=parse_date(date),
        type=parse_type(type),
        category=parse_category_name(category),
        amount=parse_amount(amount),
        memo=parse_memo(memo),
        tags=parse_tags(tags),
    )


def build_category(name: object) -> Category:
    """Validate and build a :class:`Category`."""
    return Category(name=parse_category_name(name))


def build_budget(month: object, amount: object) -> Budget:
    """Validate and build a :class:`Budget`."""
    return Budget(
        month=parse_month(month), amount=parse_amount(amount, "budget")
    )


def parse_keyword(value: object) -> str:
    """Validate a memo search keyword; returned casefolded."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(
            "Search keyword is empty.", "Give --q a non-empty text."
        )
    return value.strip().casefold()


def parse_tag(value: object) -> str:
    """Validate a single tag used as a search filter."""
    tags = parse_tags(value) if isinstance(value, str) else ()
    if len(tags) != 1 or "," in str(value):
        raise ValidationError(
            f"Invalid tag filter: {value!r}.",
            "Give --tag exactly one non-empty tag without commas.",
        )
    return tags[0]


def build_criteria(
    *,
    date_from: object = None,
    date_to: object = None,
    category: object = None,
    type: object = None,
    keyword: object = None,
    tag: object = None,
) -> SearchCriteria:
    """Validate optional filters; reject a reversed date range."""
    start = None if date_from is None else parse_date(date_from)
    end = None if date_to is None else parse_date(date_to)
    if start is not None and end is not None and start > end:
        raise ValidationError(
            f"Date range is reversed: {start} is after {end}.",
            "Make --from earlier than or equal to --to.",
        )
    return SearchCriteria(
        date_from=start,
        date_to=end,
        category=None if category is None else parse_category_name(
            category
        ),
        type=None if type is None else parse_type(type),
        keyword=None if keyword is None else parse_keyword(keyword),
        tag=None if tag is None else parse_tag(tag),
    )


def month_bounds(month: object) -> tuple[datetime.date, datetime.date]:
    """Return the first and last calendar day of a YYYY-MM month."""
    canonical = parse_month(month)
    year, number = int(canonical[:4]), int(canonical[5:])
    last_day = calendar.monthrange(year, number)[1]
    return (
        datetime.date(year, number, 1),
        datetime.date(year, number, last_day),
    )


def build_export_range(
    month: object = None, date_from: object = None, date_to: object = None
) -> tuple[datetime.date, datetime.date]:
    """Resolve export filters: a month XOR both inclusive bounds."""
    hint = "Use either --month YYYY-MM or both --from DATE and --to DATE."
    has_bounds = date_from is not None or date_to is not None
    if month is not None and has_bounds:
        raise ValidationError("--month cannot be combined with --from/--to.",
                              hint)
    if month is not None:
        return month_bounds(month)
    if date_from is None or date_to is None:
        raise ValidationError(
            "Export needs a month or both --from and --to.", hint
        )
    criteria = build_criteria(date_from=date_from, date_to=date_to)
    assert criteria.date_from is not None and criteria.date_to is not None
    return criteria.date_from, criteria.date_to


_DAY_RE = re.compile(r"[1-9][0-9]?")


def parse_day(value: object) -> int:
    """Parse a day of month 1-31 (clamped later for short months)."""
    hint = "Enter a day of month from 1 to 31; 29-31 use the last day " \
        "of shorter months."
    if isinstance(value, bool):
        raise ValidationError(f"Invalid day: {value!r}.", hint)
    if isinstance(value, str) and _DAY_RE.fullmatch(value):
        value = int(value)
    if isinstance(value, int) and 1 <= value <= 31:
        return value
    raise ValidationError(f"Invalid day: {value!r}.", hint)


def build_recurring_rule(
    *,
    id: object,
    type: object,
    category: object,
    amount: object,
    day: object,
    memo: object = "",
    tags: object = (),
) -> RecurringRule:
    """Validate every field and build a :class:`RecurringRule`."""
    return RecurringRule(
        id=parse_transaction_id(id),
        type=parse_type(type),
        category=parse_category_name(category),
        amount=parse_amount(amount),
        day=parse_day(day),
        memo=parse_memo(memo),
        tags=parse_tags(tags),
    )


def occurrence_date(month: object, day: int) -> datetime.date:
    """Return ``day`` of ``month``, clamped to the month's last day."""
    first, last = month_bounds(month)
    return first.replace(day=min(day, last.day))
