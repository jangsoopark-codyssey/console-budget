"""Console rendering without side effects (no I/O, no storage)."""

from collections.abc import Iterable, Iterator, Sequence
import itertools
import unicodedata

from budget_app.models import MonthlySummary, Transaction

TRANSACTION_HEADERS = (
    "ID", "Date", "Type", "Category", "Amount", "Memo", "Tags",
)
_RIGHT_ALIGNED = frozenset({"Amount", "Share", "Rank", "KRW"})
PAGE_SIZE = 50


def display_width(text: str) -> int:
    """Approximate terminal columns: wide/fullwidth chars use two."""
    width = 0
    for char in text:
        if unicodedata.combining(char):
            continue
        width += 2 if unicodedata.east_asian_width(char) in "WF" else 1
    return width


def _pad(text: str, width: int, right: bool) -> str:
    padding = " " * max(width - display_width(text), 0)
    return padding + text if right else text + padding


def render_table(
    headers: Sequence[str], rows: Iterable[Sequence[str]]
) -> list[str]:
    """Return aligned table lines (header, rule, rows)."""
    materialized = [list(row) for row in rows]
    widths = [display_width(header) for header in headers]
    for row in materialized:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], display_width(cell))
    right = [header in _RIGHT_ALIGNED for header in headers]

    def line(cells: Sequence[str]) -> str:
        return "  ".join(
            _pad(cell, widths[index], right[index])
            for index, cell in enumerate(cells)
        ).rstrip()

    rule = "  ".join("-" * width for width in widths)
    return [line(headers), rule] + [line(row) for row in materialized]


def format_amount(amount: int) -> str:
    """Format an integer KRW amount with thousands separators."""
    return f"{amount:,}"


def transaction_row(transaction: Transaction) -> list[str]:
    """Return the display cells of one transaction."""
    return [
        transaction.id,
        transaction.date.isoformat(),
        transaction.type.value,
        transaction.category,
        format_amount(transaction.amount),
        transaction.memo,
        ",".join(transaction.tags),
    ]


def render_transactions(transactions: Iterable[Transaction]) -> list[str]:
    """Render a bounded batch of transactions as a table."""
    return render_table(
        TRANSACTION_HEADERS, (transaction_row(t) for t in transactions)
    )


def iter_table_pages(
    headers: Sequence[str],
    rows: Iterable[Sequence[str]],
    page_size: int = PAGE_SIZE,
) -> Iterator[str]:
    """Yield aligned table lines one bounded page at a time.

    Each page is aligned on its own and starts with the header, so an
    unbounded row stream is rendered with bounded memory and its first
    page appears before the stream is exhausted. Pages are separated
    by a blank line.
    """
    iterator = iter(rows)
    first = True
    while True:
        page = list(itertools.islice(iterator, page_size))
        if not page:
            return
        if not first:
            yield ""
        first = False
        yield from render_table(headers, page)


def iter_transaction_table(
    transactions: Iterable[Transaction], page_size: int = PAGE_SIZE
) -> Iterator[str]:
    """Stream transactions as paged, aligned table lines."""
    return iter_table_pages(
        TRANSACTION_HEADERS,
        (transaction_row(t) for t in transactions),
        page_size,
    )


def format_percent(value: float) -> str:
    """Format a percentage with one decimal place."""
    return f"{value:.1f}%"


def render_summary(summary: MonthlySummary) -> list[str]:
    """Render a monthly summary, budget status and warning."""
    lines = [f"Summary for {summary.month}"]
    if summary.is_empty:
        lines.append(f"No transactions recorded in {summary.month}.")
    lines.append("")
    lines.extend(render_table(
        ["Item", "KRW"],
        [
            ["Income", format_amount(summary.income)],
            ["Expense", format_amount(summary.expense)],
            ["Balance", format_amount(summary.balance)],
        ],
    ))
    lines.append(f"Transactions: {summary.transaction_count}")
    lines.append("")
    if summary.top_expenses:
        lines.append(
            f"Top {len(summary.top_expenses)} expense categories"
        )
        lines.extend(render_table(
            ["Rank", "Category", "Amount", "Share"],
            [
                [
                    str(rank),
                    item.category,
                    format_amount(item.amount),
                    format_percent(item.amount * 100 / summary.expense),
                ]
                for rank, item in enumerate(summary.top_expenses, 1)
            ],
        ))
    else:
        lines.append("No expenses in this month.")
    lines.append("")
    budget = summary.budget
    usage = summary.budget_usage_percent
    remaining = summary.budget_remaining
    if budget is None or usage is None or remaining is None:
        lines.append(
            f"No budget set for {summary.month} "
            "(set one with 'budget set')."
        )
        return lines
    lines.extend(render_table(
        ["Budget", "KRW"],
        [
            ["Budget", format_amount(budget.amount)],
            ["Used", format_amount(summary.expense)],
            ["Remaining", format_amount(remaining)],
        ],
    ))
    lines.append(f"Budget usage: {format_percent(usage)}")
    if summary.over_budget:
        lines.append(
            f"WARNING: expenses exceed the budget by "
            f"{format_amount(-remaining)} KRW."
        )
    return lines
