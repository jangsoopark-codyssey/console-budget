"""File schemas and conversions between raw records and models.

Decoding reuses the domain validators, so stored data obeys exactly
the same rules as user input regardless of format.
"""

from budget_app.models import Budget, Category, RecurringRule, Transaction
from budget_app.storage.base import RawRecord, RecordSchema
from budget_app.validation import (
    build_budget,
    build_category,
    build_recurring_rule,
    build_transaction,
)

TRANSACTIONS = RecordSchema(
    "transactions",
    (
        ("id", "str"),
        ("date", "str"),
        ("type", "str"),
        ("category", "str"),
        ("amount", "int"),
        ("memo", "str"),
        ("tags", "tags"),
    ),
)
CATEGORIES = RecordSchema("categories", (("name", "str"),))
BUDGETS = RecordSchema("budgets", (("month", "str"), ("amount", "int")))
RECURRING = RecordSchema(
    "recurring",
    (
        ("id", "str"),
        ("type", "str"),
        ("category", "str"),
        ("amount", "int"),
        ("day", "int"),
        ("memo", "str"),
        ("tags", "tags"),
    ),
)


def encode_transaction(transaction: Transaction) -> RawRecord:
    """Convert a transaction to a raw record."""
    return {
        "id": transaction.id,
        "date": transaction.date.isoformat(),
        "type": transaction.type.value,
        "category": transaction.category,
        "amount": transaction.amount,
        "memo": transaction.memo,
        "tags": list(transaction.tags),
    }


def decode_transaction(record: RawRecord) -> Transaction:
    """Validate a raw record; raises ValidationError if invalid."""
    return build_transaction(
        id=record["id"],
        date=record["date"],
        type=record["type"],
        category=record["category"],
        amount=record["amount"],
        memo=record["memo"],
        tags=record["tags"],
    )


def encode_category(category: Category) -> RawRecord:
    """Convert a category to a raw record."""
    return {"name": category.name}


def decode_category(record: RawRecord) -> Category:
    """Validate a raw category record."""
    return build_category(record["name"])


def encode_budget(budget: Budget) -> RawRecord:
    """Convert a budget to a raw record."""
    return {"month": budget.month, "amount": budget.amount}


def decode_budget(record: RawRecord) -> Budget:
    """Validate a raw budget record."""
    return build_budget(record["month"], record["amount"])


def encode_rule(rule: RecurringRule) -> RawRecord:
    """Convert a recurring rule to a raw record."""
    return {
        "id": rule.id,
        "type": rule.type.value,
        "category": rule.category,
        "amount": rule.amount,
        "day": rule.day,
        "memo": rule.memo,
        "tags": list(rule.tags),
    }


def decode_rule(record: RawRecord) -> RecurringRule:
    """Validate a raw recurring-rule record."""
    return build_recurring_rule(
        id=record["id"],
        type=record["type"],
        category=record["category"],
        amount=record["amount"],
        day=record["day"],
        memo=record["memo"],
        tags=record["tags"],
    )
