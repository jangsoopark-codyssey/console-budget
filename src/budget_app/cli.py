"""Command-line interface: argument parsing, prompts and output.

Global options precede the command::

    python -m budget_app [--data-dir PATH] [--format jsonl|csv] COMMAND

Storage is opened only after parsing succeeds, so ``--help`` and usage
errors never touch the data directory.

Interactive policy: a value that fails field validation is reported on
stderr and prompted again; end of input or Ctrl-C aborts without
saving. Domain conflicts (duplicate, missing or in-use names) end the
command with an error.
"""

import argparse
from collections.abc import Callable, Iterable, Iterator, Sequence
import datetime
from pathlib import Path
import re
import sys
from typing import NoReturn, TypeVar

from budget_app import __version__
from budget_app.decorators import cli_errors, report_error
from budget_app.errors import EXIT_OK, EXIT_USAGE, ValidationError
from budget_app.formatting import (
    format_amount,
    iter_transaction_table,
    render_summary,
    render_table,
)
from budget_app.models import RecurringRule, Transaction
from budget_app.services import (
    DEFAULT_LIST_LIMIT,
    DEFAULT_TOP,
    BudgetService,
)
from budget_app.storage import (
    DEFAULT_FORMAT,
    StorageFormat,
    default_data_dir,
    open_ledger,
)
from budget_app.validation import (
    build_criteria,
    build_export_range,
    parse_amount,
    parse_category_name,
    parse_date,
    parse_day,
    parse_memo,
    parse_month,
    parse_tags,
    parse_type,
)

PROG = "python -m budget_app"
Handler = Callable[[BudgetService, argparse.Namespace], int]
T = TypeVar("T")
_POSITIVE_INT = re.compile(r"[1-9][0-9]*")


class BudgetArgumentParser(argparse.ArgumentParser):
    """ArgumentParser whose usage errors include a remedy hint."""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        report_error(message, f"Run '{self.prog} --help' for usage.")
        raise SystemExit(EXIT_USAGE)


def positive_int(text: str) -> int:
    """argparse type: a positive integer without sign or leading zero."""
    if not _POSITIVE_INT.fullmatch(text):
        raise argparse.ArgumentTypeError(
            f"must be a positive integer, got {text!r}"
        )
    return int(text)


def arg_type(parse: Callable[[str], T]) -> Callable[[str], T]:
    """Adapt a domain parser to argparse so bad option values are
    usage errors reported before any storage is opened."""

    def convert(text: str) -> T:
        try:
            return parse(text)
        except ValidationError as error:
            raise argparse.ArgumentTypeError(
                f"{error.message} {error.hint}"
            ) from None

    convert.__name__ = getattr(parse, "__name__", "value")
    return convert


DATE = arg_type(parse_date)
MONTH = arg_type(parse_month)
TYPE = arg_type(parse_type)
AMOUNT = arg_type(parse_amount)


# -- output --------------------------------------------------------------


def print_transactions(
    transactions: Iterable[Transaction], empty: str, noun: str
) -> int:
    """Stream a transaction table; return the number printed."""
    count = 0

    def counted() -> Iterator[Transaction]:
        nonlocal count
        for transaction in transactions:
            count += 1
            yield transaction

    for line in iter_transaction_table(counted()):
        print(line)
    if count == 0:
        print(empty)
    else:
        print(f"{count} {noun}, latest first.")
    return count


def describe(transaction: Transaction) -> str:
    """One-line human summary of a transaction."""
    text = (
        f"{transaction.date.isoformat()} {transaction.type.value} "
        f"{transaction.category} {format_amount(transaction.amount)} KRW"
    )
    if transaction.memo:
        text += f" memo={transaction.memo!r}"
    if transaction.tags:
        text += f" tags={','.join(transaction.tags)}"
    return text


# -- prompts -------------------------------------------------------------


def prompt(
    label: str, parse: Callable[[str], T], default: str | None = None
) -> T:
    """Ask until ``parse`` accepts the answer; EOF propagates."""
    while True:
        raw = input(f"{label}: ")
        if default is not None and not raw.strip():
            raw = default
        try:
            return parse(raw)
        except ValidationError as error:
            report_error(error.message, error.hint)


def _registered_category(service: BudgetService) -> Callable[[str], str]:
    def parse(raw: str) -> str:
        name = parse_category_name(raw)
        service.require_category(name)
        return name

    return parse


def _category_names(service: BudgetService) -> str:
    """Registered names for prompts; fail fast if there are none."""
    categories = service.list_categories()
    if not categories:
        raise ValidationError(
            "No categories are registered.",
            "Register one first with 'category add'.",
        )
    return ", ".join(category.name for category in categories)


# -- handlers ------------------------------------------------------------


def handle_add(service: BudgetService, args: argparse.Namespace) -> int:
    """Prompt for every field and persist one transaction."""
    names = _category_names(service)
    today = datetime.date.today().isoformat()
    date = prompt(f"Date (YYYY-MM-DD) [{today}]", parse_date, today)
    kind = prompt("Type (income/expense)", parse_type)
    category = prompt(
        f"Category ({names})", _registered_category(service)
    )
    amount = prompt("Amount (KRW, positive integer)", parse_amount)
    memo = prompt("Memo (optional)", parse_memo)
    tags = prompt("Tags (optional, comma-separated)", parse_tags)
    transaction = service.add_transaction(
        date=date, type=kind, category=category, amount=amount,
        memo=memo, tags=list(tags),
    )
    print(f"Added transaction {transaction.id}")
    print(f"  {describe(transaction)}")
    return EXIT_OK


def handle_list(service: BudgetService, args: argparse.Namespace) -> int:
    """Print at most --limit transactions, latest first."""
    print_transactions(
        service.list_transactions(args.limit),
        "No transactions recorded.",
        "transaction(s) shown",
    )
    return EXIT_OK


def handle_search(service: BudgetService, args: argparse.Namespace) -> int:
    """Stream transactions matching every given filter."""
    criteria = build_criteria(
        date_from=args.date_from,
        date_to=args.date_to,
        category=args.category,
        type=args.type,
        keyword=args.q,
        tag=args.tag,
    )
    print_transactions(
        service.search(criteria),
        "No matching transactions.",
        "matching transaction(s)",
    )
    return EXIT_OK


def handle_update(service: BudgetService, args: argparse.Namespace) -> int:
    """Apply option-based changes to one transaction."""
    updated = service.update_transaction(
        args.id,
        date=args.date,
        type=args.type,
        category=args.category,
        amount=args.amount,
        memo=args.memo,
        tags=args.tags,
    )
    print(f"Updated transaction {updated.id}")
    print(f"  {describe(updated)}")
    return EXIT_OK


def handle_delete(service: BudgetService, args: argparse.Namespace) -> int:
    """Delete one transaction by ID."""
    deleted = service.delete_transaction(args.id)
    print(f"Deleted transaction {deleted.id}")
    print(f"  {describe(deleted)}")
    return EXIT_OK


def handle_category_add(
    service: BudgetService, args: argparse.Namespace
) -> int:
    """Prompt for a name and register it."""
    name = prompt("Category name", parse_category_name)
    category = service.add_category(name)
    print(f"Added category {category.name!r}.")
    return EXIT_OK


def handle_category_list(
    service: BudgetService, args: argparse.Namespace
) -> int:
    """Print registered categories."""
    categories = service.list_categories()
    if not categories:
        print("No categories registered. Add one with 'category add'.")
        return EXIT_OK
    for category in categories:
        print(category.name)
    print(f"{len(categories)} category(ies).")
    return EXIT_OK


def handle_category_remove(
    service: BudgetService, args: argparse.Namespace
) -> int:
    """Prompt for a name and remove it if unused."""
    name = prompt("Category name to remove", parse_category_name)
    category = service.remove_category(name)
    print(f"Removed category {category.name!r}.")
    return EXIT_OK


def handle_budget_set(
    service: BudgetService, args: argparse.Namespace
) -> int:
    """Create or replace a monthly budget."""
    previous = service.get_budget(args.month)
    budget = service.set_budget(args.month, args.amount)
    message = (
        f"Budget for {budget.month} set to "
        f"{format_amount(budget.amount)} KRW"
    )
    if previous is not None:
        message += f" (was {format_amount(previous.amount)} KRW)"
    print(message + ".")
    return EXIT_OK


def handle_budget_get(
    service: BudgetService, args: argparse.Namespace
) -> int:
    """Show a monthly budget or report that none is set."""
    budget = service.get_budget(args.month)
    if budget is None:
        print(
            f"No budget set for {args.month}. "
            "Use 'budget set' to create one."
        )
    else:
        print(
            f"Budget for {budget.month}: "
            f"{format_amount(budget.amount)} KRW"
        )
    return EXIT_OK


def handle_summary(service: BudgetService, args: argparse.Namespace) -> int:
    """Print the monthly summary with budget status."""
    for line in render_summary(service.monthly_summary(args.month,
                                                       args.top)):
        print(line)
    return EXIT_OK


def handle_import(service: BudgetService, args: argparse.Namespace) -> int:
    """Import an interchange CSV all-or-nothing."""
    imported = service.import_csv(args.source)
    print(f"Imported from {args.source}: imported={imported} skipped=0")
    return EXIT_OK


def check_export(args: argparse.Namespace) -> None:
    """Validate export filters before storage is opened."""
    args.range = build_export_range(
        month=args.month, date_from=args.date_from, date_to=args.date_to
    )


def handle_export(service: BudgetService, args: argparse.Namespace) -> int:
    """Export transactions of a month or date range to a new CSV."""
    start, end = args.range
    count = service.export_csv(args.out, start, end)
    print(
        f"Exported {count} transaction(s) from {start} to {end} "
        f"to {args.out}"
    )
    return EXIT_OK


def handle_convert(service: BudgetService, args: argparse.Namespace) -> int:
    """Copy the active ledger into the other storage format."""
    result = service.convert(args.target, overwrite=args.overwrite)
    print(
        f"Converted {result.source_format.value} ledger to "
        f"{result.target_format.value}: "
        f"transactions={result.transactions} "
        f"categories={result.categories} budgets={result.budgets} "
        f"recurring={result.recurring}"
    )
    print(f"  Target: {result.target_directory}")
    if result.backup is not None:
        print(f"  Previous {result.target_format.value} ledger backed up "
              f"to: {result.backup}")
    return EXIT_OK


def handle_backup(service: BudgetService, args: argparse.Namespace) -> int:
    """Create a timestamped snapshot of the active backend."""
    target = service.backup()
    files = sorted(path.name for path in target.iterdir())
    print(f"Backup created: {target}")
    print(f"  {len(files)} file(s): {', '.join(files)}")
    return EXIT_OK


def handle_recurring_add(
    service: BudgetService, args: argparse.Namespace
) -> int:
    """Prompt for a monthly rule and register it."""
    names = _category_names(service)
    kind = prompt("Type (income/expense)", parse_type)
    category = prompt(
        f"Category ({names})", _registered_category(service)
    )
    amount = prompt("Amount (KRW, positive integer)", parse_amount)
    day = prompt("Day of month (1-31)", parse_day)
    memo = prompt("Memo (optional)", parse_memo)
    tags = prompt("Tags (optional, comma-separated)", parse_tags)
    rule = service.add_recurring(
        type=kind, category=category, amount=amount, day=day, memo=memo,
        tags=list(tags),
    )
    print(f"Added recurring rule {rule.id}")
    print(f"  {describe_rule(rule)}")
    return EXIT_OK


def describe_rule(rule: RecurringRule) -> str:
    """One-line human summary of a recurring rule."""
    return (
        f"day {rule.day} {rule.type.value} {rule.category} "
        f"{format_amount(rule.amount)} KRW"
    )


def handle_recurring_list(
    service: BudgetService, args: argparse.Namespace
) -> int:
    """Print registered recurring rules."""
    rules = service.list_recurring()
    if not rules:
        print("No recurring rules. Add one with 'recurring add'.")
        return EXIT_OK
    for line in render_table(
        ["ID", "Day", "Type", "Category", "Amount", "Memo", "Tags"],
        [
            [rule.id, str(rule.day), rule.type.value, rule.category,
             format_amount(rule.amount), rule.memo, ",".join(rule.tags)]
            for rule in rules
        ],
    ):
        print(line)
    print(f"{len(rules)} rule(s).")
    return EXIT_OK


def handle_recurring_remove(
    service: BudgetService, args: argparse.Namespace
) -> int:
    """Remove one rule; generated transactions are kept."""
    rule = service.remove_recurring(args.id)
    print(f"Removed recurring rule {rule.id} ({describe_rule(rule)}).")
    print("Previously generated transactions were kept.")
    return EXIT_OK


def handle_recurring_generate(
    service: BudgetService, args: argparse.Namespace
) -> int:
    """Generate the month's occurrences of every rule."""
    created, existing = service.generate_recurring(args.month)
    print(
        f"Recurring transactions for {args.month}: created={created} "
        f"already_existing={existing}"
    )
    return EXIT_OK


# -- parser --------------------------------------------------------------


def build_parser() -> BudgetArgumentParser:
    """Build the full argparse tree."""
    parser = BudgetArgumentParser(
        prog=PROG,
        description="Console personal budget (가계부).",
        epilog="Each --format is an independent ledger stored under "
        "DATA_DIR/<format>/.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        metavar="PATH",
        help="base data directory (default: <repository>/database in a "
        "source checkout, else ~/.budget_app/database)",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--format",
        choices=[item.value for item in StorageFormat],
        default=DEFAULT_FORMAT.value,
        help="storage backend (default: %(default)s)",
    )
    commands = parser.add_subparsers(
        dest="command", metavar="COMMAND", required=True
    )

    add = commands.add_parser(
        "add",
        help="add a transaction interactively",
        description="Prompt for date, type, registered category, "
        "amount, optional memo and tags; print the new ID.",
    )
    add.set_defaults(handler=handle_add)

    listing = commands.add_parser(
        "list",
        help="list transactions, latest first",
        description="Show the latest transactions first.",
    )
    listing.add_argument(
        "--limit",
        type=positive_int,
        default=DEFAULT_LIST_LIMIT,
        metavar="N",
        help="maximum rows to show (default: %(default)s)",
    )
    listing.set_defaults(handler=handle_list)

    search = commands.add_parser(
        "search",
        help="search transactions by filters",
        description="Show transactions matching ALL given filters, "
        "latest first. Date bounds are inclusive; --q matches memo "
        "text case-insensitively; --tag matches one tag exactly.",
    )
    search.add_argument("--from", dest="date_from", type=DATE,
                        metavar="DATE", help="earliest date YYYY-MM-DD")
    search.add_argument("--to", dest="date_to", type=DATE,
                        metavar="DATE", help="latest date YYYY-MM-DD")
    search.add_argument("--category", metavar="NAME",
                        help="exact category name")
    search.add_argument("--type", type=TYPE, metavar="TYPE",
                        help="income or expense")
    search.add_argument("--q", metavar="TEXT",
                        help="memo keyword (case-insensitive)")
    search.add_argument("--tag", metavar="TAG", help="exact tag")
    search.set_defaults(handler=handle_search)

    update = commands.add_parser(
        "update",
        help="change fields of a transaction",
        description="Change the given fields of one transaction; "
        "other fields and the ID are kept. Pass an empty string to "
        "--memo or --tags to clear it.",
    )
    update.add_argument("--id", required=True, metavar="ID",
                        help="transaction ID (see list/search)")
    update.add_argument("--date", type=DATE, metavar="DATE",
                        help="new date YYYY-MM-DD")
    update.add_argument("--type", type=TYPE, metavar="TYPE",
                        help="income or expense")
    update.add_argument("--category", metavar="NAME",
                        help="registered category")
    update.add_argument("--amount", type=AMOUNT, metavar="INT",
                        help="positive integer KRW")
    update.add_argument("--memo", metavar="TEXT", help="memo text")
    update.add_argument("--tags", metavar="CSV",
                        help="comma-separated tags")
    update.set_defaults(handler=handle_update)

    delete = commands.add_parser(
        "delete",
        help="delete a transaction",
        description="Delete one transaction by ID.",
    )
    delete.add_argument("--id", required=True, metavar="ID",
                        help="transaction ID (see list/search)")
    delete.set_defaults(handler=handle_delete)

    budget = commands.add_parser(
        "budget",
        help="set or show a monthly budget",
        description="Set or show the spending budget of a month.",
    )
    budget_commands = budget.add_subparsers(
        dest="budget_command", metavar="SUBCOMMAND", required=True
    )
    budget_set = budget_commands.add_parser(
        "set",
        help="create or replace a monthly budget",
        description="Create or replace the budget of one month.",
    )
    budget_set.add_argument("--month", required=True, type=MONTH,
                            metavar="YYYY-MM", help="budget month")
    budget_set.add_argument("--amount", required=True, type=AMOUNT,
                            metavar="INT", help="positive integer KRW")
    budget_set.set_defaults(handler=handle_budget_set)
    budget_get = budget_commands.add_parser(
        "get",
        help="show a monthly budget",
        description="Show the budget of one month.",
    )
    budget_get.add_argument("--month", required=True, type=MONTH,
                            metavar="YYYY-MM", help="budget month")
    budget_get.set_defaults(handler=handle_budget_get)

    summary = commands.add_parser(
        "summary",
        help="monthly income, expense, balance and budget",
        description="Show income, expense, balance, the top expense "
        "categories and budget usage of one month.",
    )
    summary.add_argument("--month", required=True, type=MONTH,
                         metavar="YYYY-MM", help="month to summarize")
    summary.add_argument("--top", type=positive_int, default=DEFAULT_TOP,
                         metavar="N",
                         help="expense categories to rank "
                         "(default: %(default)s)")
    summary.set_defaults(handler=handle_summary)

    importing = commands.add_parser(
        "import",
        help="import transactions from an interchange CSV",
        description="Validate a UTF-8 CSV (date,type,category,amount"
        "[,memo][,tags]) and add every row with new IDs, or nothing if "
        "any row is invalid. Categories must already be registered.",
    )
    importing.add_argument("--from", dest="source", required=True,
                           type=Path, metavar="PATH", help="CSV file")
    importing.set_defaults(handler=handle_import)

    export = commands.add_parser(
        "export",
        help="export transactions to an interchange CSV",
        description="Write transactions of one month (--month) or an "
        "inclusive date range (--from and --to) to a NEW UTF-8 CSV. "
        "Existing files are never overwritten.",
    )
    export.add_argument("--out", required=True, type=Path,
                        metavar="PATH", help="new CSV file to create")
    export.add_argument("--month", type=MONTH, metavar="YYYY-MM",
                        help="month to export")
    export.add_argument("--from", dest="date_from", type=DATE,
                        metavar="DATE", help="first date (inclusive)")
    export.add_argument("--to", dest="date_to", type=DATE,
                        metavar="DATE", help="last date (inclusive)")
    export.set_defaults(handler=handle_export, precheck=check_export)

    convert = commands.add_parser(
        "convert",
        help="copy the active ledger into the other storage format",
        description="Copy every transaction, category, budget and "
        "recurring rule of the --format ledger into the --to ledger in "
        "the same DATA_DIR, keeping IDs. The target must be empty unless "
        "--overwrite is given, which backs it up first.",
    )
    convert.add_argument(
        "--to",
        dest="target",
        required=True,
        choices=[item.value for item in StorageFormat],
        help="target storage format",
    )
    convert.add_argument(
        "--overwrite",
        action="store_true",
        help="replace a non-empty target ledger after backing it up",
    )
    convert.set_defaults(handler=handle_convert)

    commands.add_parser(
        "backup",
        help="snapshot the active ledger (bonus)",
        description="Copy the active backend's files into a new "
        "timestamped directory under DATA_DIR/backups/<format>/.",
    ).set_defaults(handler=handle_backup)

    recurring = commands.add_parser(
        "recurring",
        help="monthly recurring transactions (bonus)",
        description="Manage monthly rules and generate their "
        "transactions for a month.",
    )
    recurring_commands = recurring.add_subparsers(
        dest="recurring_command", metavar="SUBCOMMAND", required=True
    )
    recurring_commands.add_parser(
        "add",
        help="register a rule interactively",
        description="Prompt for type, registered category, amount, day "
        "1-31 (clamped to short months), memo and tags.",
    ).set_defaults(handler=handle_recurring_add)
    recurring_commands.add_parser(
        "list",
        help="list rules",
        description="Show registered recurring rules.",
    ).set_defaults(handler=handle_recurring_list)
    recurring_remove = recurring_commands.add_parser(
        "remove",
        help="remove a rule",
        description="Remove one rule; transactions it already generated "
        "are kept.",
    )
    recurring_remove.add_argument("--id", required=True, metavar="ID",
                                  help="rule ID (see recurring list)")
    recurring_remove.set_defaults(handler=handle_recurring_remove)
    recurring_generate = recurring_commands.add_parser(
        "generate",
        help="create a month's occurrences",
        description="Create each rule's transaction for the month unless "
        "it already exists; safe to re-run.",
    )
    recurring_generate.add_argument("--month", required=True, type=MONTH,
                                    metavar="YYYY-MM",
                                    help="month to generate")
    recurring_generate.set_defaults(handler=handle_recurring_generate)

    category = commands.add_parser(
        "category",
        help="manage categories",
        description="Register, list or remove categories.",
    )
    category_commands = category.add_subparsers(
        dest="category_command", metavar="SUBCOMMAND", required=True
    )
    category_commands.add_parser(
        "add",
        help="register a category interactively",
        description="Prompt for a new, unique category name.",
    ).set_defaults(handler=handle_category_add)
    category_commands.add_parser(
        "list",
        help="list registered categories",
        description="Show registered categories.",
    ).set_defaults(handler=handle_category_list)
    category_commands.add_parser(
        "remove",
        help="remove an unused category interactively",
        description="Prompt for a category name; categories used by "
        "transactions cannot be removed.",
    ).set_defaults(handler=handle_category_remove)
    return parser


@cli_errors
def run(args: argparse.Namespace) -> int:
    """Open the selected ledger and dispatch to the command handler."""
    precheck = getattr(args, "precheck", None)
    if precheck is not None:
        precheck(args)
    data_dir = args.data_dir
    if data_dir is None:
        data_dir = default_data_dir()
    ledger = open_ledger(Path(data_dir).expanduser(), args.format)
    ledger.initialize()
    handler: Handler = args.handler
    return handler(BudgetService(ledger), args)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point; returns the process exit code."""
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exit_request:
        code = exit_request.code
        if code is None:
            return EXIT_OK
        return code if isinstance(code, int) else EXIT_USAGE
    return run(args)
