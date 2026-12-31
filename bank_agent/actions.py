"""The actions that only read from the bank or change nothing.

Each action returns a dict: {"ok": True, ...result} or {"ok": False, "error": code}.
Bad input returns an error. It never raises an exception.
"""

import math

# Upper limits for calculate_loan. The amount limit is made up.
MAX_AMOUNT = 1_000_000_000
# 360 months is a 30-year mortgage.
MAX_MONTHS = 360
# 54% a year is 4.5% a month.
MAX_ANNUAL_RATE_PERCENT = 54


def _is_positive_int(value):
    """Return True for an int above zero. True and False do not count."""
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _is_valid_rate(value):
    """Return True for a number from 0 to the limit. True and False do not count."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    # NaN fails every comparison and infinity is above the limit, so both are rejected.
    return 0 <= value <= MAX_ANNUAL_RATE_PERCENT


def get_balance(bank, account_id):
    """Return the account's id, name and balance."""
    if not _is_positive_int(account_id):
        return {"ok": False, "error": "unknown_account"}
    row = bank.execute(
        "SELECT id, name, balance FROM accounts WHERE id = ?", (account_id,)
    ).fetchone()
    if row is None:
        return {"ok": False, "error": "unknown_account"}
    return {"ok": True, "account_id": row["id"], "name": row["name"], "balance": row["balance"]}


def calculate_loan(amount, annual_rate_percent, months):
    """Return the equal monthly payment, rounded to whole tögrög."""
    if not _is_positive_int(amount) or amount > MAX_AMOUNT:
        return {"ok": False, "error": "invalid_amount"}
    if not _is_valid_rate(annual_rate_percent):
        return {"ok": False, "error": "invalid_rate"}
    if not _is_positive_int(months) or months > MAX_MONTHS:
        return {"ok": False, "error": "invalid_months"}

    monthly_rate = annual_rate_percent / 100 / 12
    if monthly_rate == 0:
        payment = amount / months
    else:
        # Same as 1 - (1 + rate) ** -months, but stays accurate for tiny rates.
        bottom = -math.expm1(-months * math.log1p(monthly_rate))
        payment = amount * monthly_rate / bottom
    return {"ok": True, "monthly_payment": round(payment)}


def handoff_to_human(reason):
    """Hand the conversation to a person, with the reason trimmed."""
    if not isinstance(reason, str) or not reason.strip():
        return {"ok": False, "error": "missing_reason"}
    return {"ok": True, "status": "handed_off", "reason": reason.strip()}
