"""The made-up bank: an in-memory SQLite database with one customer's data."""

import sqlite3

_SCHEMA = """
CREATE TABLE accounts (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    balance INTEGER NOT NULL
        CHECK (typeof(balance) = 'integer' AND balance >= 0)
);

CREATE TABLE cards (
    last4 TEXT PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES accounts (id),
    status TEXT NOT NULL CHECK (status IN ('active', 'blocked'))
);

CREATE TABLE recipients (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    full_name TEXT NOT NULL,
    account_number TEXT NOT NULL UNIQUE
);

CREATE TABLE transfers (
    id INTEGER PRIMARY KEY,
    from_account_id INTEGER NOT NULL REFERENCES accounts (id),
    recipient_id INTEGER NOT NULL REFERENCES recipients (id),
    amount INTEGER NOT NULL
        CHECK (typeof(amount) = 'integer' AND amount > 0)
);
"""

_ACCOUNTS = [
    (1001, "Харилцах", 1250000),
    (1002, "Хадгаламж", 5000000),
]

_CARDS = [
    ("4821", 1001, "active"),
    ("7365", 1002, "active"),
]

# The account numbers are made up and belong to no real bank.
_RECIPIENTS = [
    (1, "Ээж", "Доржийн Цэцэг", "9000000101"),
    (2, "Дүү", "Батын Тэмүүлэн", "9000000202"),
    (3, "Болд", "Батын Болд", "9000000303"),
    (4, "Болд", "Доржийн Болд", "9000000404"),
    (5, "Сараа", "Ганбатын Сараа", "9000000505"),
]


def create_bank():
    """Return a new in-memory bank filled with the starting data."""
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(_SCHEMA)
    connection.executemany("INSERT INTO accounts VALUES (?, ?, ?)", _ACCOUNTS)
    connection.executemany("INSERT INTO cards VALUES (?, ?, ?)", _CARDS)
    connection.executemany("INSERT INTO recipients VALUES (?, ?, ?, ?)", _RECIPIENTS)
    connection.commit()
    return connection
