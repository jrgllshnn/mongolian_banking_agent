"""Checks the three actions that change nothing in the bank."""

import math

import pytest

from bank_agent.actions import calculate_loan, get_balance, handoff_to_human
from bank_agent.bank import create_bank


@pytest.fixture
def bank():
    connection = create_bank()
    yield connection
    connection.close()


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
