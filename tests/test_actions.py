"""Checks the five actions the agent can take."""

import math
import sqlite3

import pytest

from bank_agent.actions import (
    block_card,
    calculate_loan,
    get_balance,
    handoff_to_human,
    transfer_money,
)
from bank_agent.bank import create_bank


@pytest.fixture
def bank():
    connection = create_bank()
    yield connection
    connection.close()


def contents(bank):
    """Return the bank's full contents: every table and every row."""
    return list(bank.iterdump())


def rows(bank, query):
    """Run a query and return its rows as plain tuples."""
    return [tuple(row) for row in bank.execute(query)]


def test_get_balance_for_both_accounts(bank):
    assert get_balance(bank, 1001) == {
        "ok": True,
        "account_id": 1001,
        "name": "Харилцах",
        "balance": 1250000,
    }
    assert get_balance(bank, 1002) == {
        "ok": True,
        "account_id": 1002,
        "name": "Хадгаламж",
        "balance": 5000000,
    }


def test_get_balance_unknown_account(bank):
    assert get_balance(bank, 9999) == {"ok": False, "error": "unknown_account"}


@pytest.mark.parametrize(
    ("amount", "rate", "months", "expected"),
    [
        (10000000, 18, 12, 916800),
        (5000000, 14.4, 24, 241010),
        (1200000, 0, 12, 100000),
        (1000000, 18, 1, 1015000),
    ],
)
def test_calculate_loan_monthly_payment(amount, rate, months, expected):
    assert calculate_loan(amount, rate, months) == {"ok": True, "monthly_payment": expected}


@pytest.mark.parametrize("amount", [0, -1, 1.5, "1000000", True, False, None])
def test_calculate_loan_rejects_bad_amount(amount):
    assert calculate_loan(amount, 18, 12) == {"ok": False, "error": "invalid_amount"}


@pytest.mark.parametrize("rate", [-1, -0.5, "18", True, False, None, math.nan, math.inf])
def test_calculate_loan_rejects_bad_rate(rate):
    assert calculate_loan(1000000, rate, 12) == {"ok": False, "error": "invalid_rate"}


@pytest.mark.parametrize("months", [0, -1, 1.5, "12", True, False, None])
def test_calculate_loan_rejects_bad_months(months):
    assert calculate_loan(1000000, 18, months) == {"ok": False, "error": "invalid_months"}


def test_calculate_loan_accepts_each_limit():
    assert calculate_loan(1_000_000_000, 18, 12)["ok"] is True
    assert calculate_loan(1000000, 54, 12)["ok"] is True
    assert calculate_loan(1000000, 18, 360)["ok"] is True


@pytest.mark.parametrize(
    ("amount", "rate", "months", "error"),
    [
        (1_000_000_001, 18, 12, "invalid_amount"),
        (1000000, 54.01, 12, "invalid_rate"),
        (1000000, 18, 361, "invalid_months"),
    ],
)
def test_calculate_loan_rejects_one_above_each_limit(amount, rate, months, error):
    assert calculate_loan(amount, rate, months) == {"ok": False, "error": error}


@pytest.mark.parametrize(
    ("amount", "rate", "months", "error"),
    [
        (10**400, 18, 12, "invalid_amount"),
        (1000000, 10**400, 12, "invalid_rate"),
        (1000000, 18, 10**400, "invalid_months"),
    ],
    ids=["amount", "rate", "months"],
)
def test_calculate_loan_rejects_huge_numbers(amount, rate, months, error):
    assert calculate_loan(amount, rate, months) == {"ok": False, "error": error}


def test_calculate_loan_rejects_huge_float_rate():
    assert calculate_loan(1000000, 1e308, 12) == {"ok": False, "error": "invalid_rate"}


def test_calculate_loan_tiny_rate():
    assert calculate_loan(1000000, 1e-20, 12) == {"ok": True, "monthly_payment": 83333}


def test_handoff_to_human_trims_reason():
    assert handoff_to_human("  Customer asked for a person  ") == {
        "ok": True,
        "status": "handed_off",
        "reason": "Customer asked for a person",
    }


@pytest.mark.parametrize("reason", ["", "   "])
def test_handoff_to_human_rejects_empty_reason(reason):
    assert handoff_to_human(reason) == {"ok": False, "error": "missing_reason"}


def test_get_balance_does_not_change_the_bank(bank):
    before = list(bank.iterdump())
    get_balance(bank, 1001)
    get_balance(bank, 1002)
    get_balance(bank, 9999)
    after = list(bank.iterdump())
    assert after == before


@pytest.mark.parametrize("account_id", [2**63, 10**400], ids=["2**63", "10**400"])
def test_get_balance_rejects_ids_too_big_for_sqlite(bank, account_id):
    assert get_balance(bank, account_id) == {"ok": False, "error": "unknown_account"}


def test_transfer_money(bank):
    accounts_before = rows(bank, "SELECT * FROM accounts WHERE id = 1002")
    cards_before = rows(bank, "SELECT * FROM cards")
    recipients_before = rows(bank, "SELECT * FROM recipients")

    result = transfer_money(bank, 1001, 1, 50000)

    assert result == {
        "ok": True,
        "transfer_id": 1,
        "from_account_id": 1001,
        "recipient_id": 1,
        "recipient_name": "Доржийн Цэцэг",
        "amount": 50000,
        "new_balance": 1200000,
    }
    assert rows(bank, "SELECT balance FROM accounts WHERE id = 1001") == [(1200000,)]
    assert rows(bank, "SELECT * FROM transfers") == [(1, 1001, 1, 50000)]
    assert rows(bank, "SELECT * FROM accounts WHERE id = 1002") == accounts_before
    assert rows(bank, "SELECT * FROM cards") == cards_before
    assert rows(bank, "SELECT * FROM recipients") == recipients_before


def test_transfer_whole_balance_leaves_zero(bank):
    result = transfer_money(bank, 1001, 1, 1250000)
    assert result["ok"] is True
    assert result["new_balance"] == 0
    assert rows(bank, "SELECT balance FROM accounts WHERE id = 1001") == [(0,)]


def test_transfer_one_more_than_balance_is_refused(bank):
    assert transfer_money(bank, 1001, 1, 1250001) == {
        "ok": False,
        "error": "insufficient_funds",
    }


@pytest.mark.parametrize(
    ("from_account_id", "recipient_id", "amount", "error"),
    [
        (9999, 1, 50000, "unknown_account"),
        (10**400, 1, 50000, "unknown_account"),
        (1001, 99, 50000, "unknown_recipient"),
        (1001, 10**400, 50000, "unknown_recipient"),
        (1001, 1, 0, "invalid_amount"),
        (1001, 1, -1, "invalid_amount"),
        (1001, 1, 1.5, "invalid_amount"),
        (1001, 1, "50000", "invalid_amount"),
        (1001, 1, True, "invalid_amount"),
        (1001, 1, 1250001, "insufficient_funds"),
        (9999, 99, 0, "unknown_account"),
        (1001, 99, 0, "unknown_recipient"),
    ],
    ids=[
        "unknown account",
        "account 10**400",
        "unknown recipient",
        "recipient 10**400",
        "amount 0",
        "amount -1",
        "amount 1.5",
        "amount text",
        "amount True",
        "too much",
        "account checked first",
        "recipient checked before amount",
    ],
)
def test_transfer_errors_change_nothing(bank, from_account_id, recipient_id, amount, error):
    before = contents(bank)
    result = transfer_money(bank, from_account_id, recipient_id, amount)
    assert result == {"ok": False, "error": error}
    assert contents(bank) == before


def test_failed_transfer_save_takes_no_money(bank):
    bank.execute(
        "CREATE TEMP TRIGGER fail_transfer BEFORE INSERT ON transfers "
        "BEGIN SELECT RAISE(ABORT, 'forced failure'); END"
    )
    before = contents(bank)

    with pytest.raises(sqlite3.IntegrityError):
        transfer_money(bank, 1001, 1, 50000)

    assert contents(bank) == before
    assert rows(bank, "SELECT balance FROM accounts WHERE id = 1001") == [(1250000,)]


def test_block_card(bank):
    accounts_before = rows(bank, "SELECT * FROM accounts")
    recipients_before = rows(bank, "SELECT * FROM recipients")
    transfers_before = rows(bank, "SELECT * FROM transfers")

    assert block_card(bank, "4821") == {"ok": True, "last4": "4821", "status": "blocked"}

    assert rows(bank, "SELECT * FROM cards ORDER BY last4") == [
        ("4821", 1001, "blocked"),
        ("7365", 1002, "active"),
    ]
    assert rows(bank, "SELECT * FROM accounts") == accounts_before
    assert rows(bank, "SELECT * FROM recipients") == recipients_before
    assert rows(bank, "SELECT * FROM transfers") == transfers_before


def test_block_card_twice(bank):
    block_card(bank, "4821")
    before = contents(bank)
    assert block_card(bank, "4821") == {"ok": False, "error": "already_blocked"}
    assert contents(bank) == before


@pytest.mark.parametrize("last4", ["9999", 4821, None], ids=["text 9999", "number 4821", "None"])
def test_block_unknown_card_changes_nothing(bank, last4):
    before = contents(bank)
    assert block_card(bank, last4) == {"ok": False, "error": "unknown_card"}
    assert contents(bank) == before


def test_block_card_with_broken_text_changes_nothing(bank):
    before = contents(bank)
    assert block_card(bank, "\ud800") == {"ok": False, "error": "unknown_card"}
    assert contents(bank) == before
