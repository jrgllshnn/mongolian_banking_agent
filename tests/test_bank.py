"""Checks the made-up bank's starting data and the rules its database enforces."""

import sqlite3

import pytest

from bank_agent.bank import create_bank


@pytest.fixture
def bank():
    connection = create_bank()
    yield connection
    connection.close()


def rows(bank, query):
    """Run a query and return its rows as plain tuples."""
    return [tuple(row) for row in bank.execute(query)]


def test_bank_has_exactly_the_starting_data(bank):
    assert rows(bank, "SELECT id, name, balance FROM accounts ORDER BY id") == [
        (1001, "Харилцах", 1250000),
        (1002, "Хадгаламж", 5000000),
    ]
    assert rows(bank, "SELECT last4, account_id, status FROM cards ORDER BY last4") == [
        ("4821", 1001, "active"),
        ("7365", 1002, "active"),
    ]
    assert rows(bank, "SELECT id, name, full_name FROM recipients ORDER BY id") == [
        (1, "Ээж", "Доржийн Цэцэг"),
        (2, "Дүү", "Батын Тэмүүлэн"),
        (3, "Болд", "Батын Болд"),
        (4, "Болд", "Доржийн Болд"),
        (5, "Сараа", "Ганбатын Сараа"),
    ]
    account_numbers = [row[0] for row in rows(bank, "SELECT account_number FROM recipients")]
    assert all(isinstance(number, str) for number in account_numbers)
    assert len(set(account_numbers)) == 5
    assert rows(bank, "SELECT * FROM transfers") == []


def test_two_recipients_are_called_bold(bank):
    bolds = rows(bank, "SELECT full_name, account_number FROM recipients WHERE name = 'Болд'")
    assert len(bolds) == 2
    first, second = bolds
    assert first[0] != second[0]
    assert first[1] != second[1]


def test_changing_one_bank_does_not_affect_a_new_one(bank):
    bank.execute("UPDATE accounts SET balance = 0 WHERE id = 1001")
    bank.commit()

    new_bank = create_bank()
    balance = new_bank.execute("SELECT balance FROM accounts WHERE id = 1001").fetchone()
    new_bank.close()

    assert balance["balance"] == 1250000


def test_rejects_negative_balance(bank):
    with pytest.raises(sqlite3.IntegrityError):
        bank.execute("UPDATE accounts SET balance = -1 WHERE id = 1001")


def test_rejects_fractional_balance(bank):
    with pytest.raises(sqlite3.IntegrityError):
        bank.execute("UPDATE accounts SET balance = 1.5 WHERE id = 1001")


def test_rejects_fractional_transfer(bank):
    with pytest.raises(sqlite3.IntegrityError):
        bank.execute(
            "INSERT INTO transfers (from_account_id, recipient_id, amount) VALUES (1001, 1, 1.5)"
        )


def test_rejects_zero_transfer(bank):
    with pytest.raises(sqlite3.IntegrityError):
        bank.execute(
            "INSERT INTO transfers (from_account_id, recipient_id, amount) VALUES (1001, 1, 0)"
        )


def test_rejects_unknown_card_status(bank):
    with pytest.raises(sqlite3.IntegrityError):
        bank.execute("UPDATE cards SET status = 'lost' WHERE last4 = '4821'")


def test_rejects_card_on_missing_account(bank):
    with pytest.raises(sqlite3.IntegrityError):
        bank.execute("INSERT INTO cards VALUES ('1234', 9999, 'active')")
