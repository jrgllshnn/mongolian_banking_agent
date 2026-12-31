"""The five actions the agent can take.

get_balance, calculate_loan and handoff_to_human change nothing.
transfer_money and block_card change the bank.

Each action returns a dict: {"ok": True, ...result} or {"ok": False, "error": code}.
Bad input returns an error. It never raises an exception and never changes the bank.
"""

import math

# Upper limits for calculate_loan. The amount limit is made up.
MAX_AMOUNT = 1_000_000_000
# 360 months is a 30-year mortgage.
MAX_MONTHS = 360
# 54% a year is 4.5% a month.
MAX_ANNUAL_RATE_PERCENT = 54

# The largest integer SQLite can store. A bigger id makes SQLite raise OverflowError.
SQLITE_MAX_INTEGER = 2**63 - 1


def _is_positive_int(value):
    """Return True for an int above zero. True and False do not count."""
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _is_valid_id(value):
    """Return True for an int above zero that SQLite can store."""
    return _is_positive_int(value) and value <= SQLITE_MAX_INTEGER


def _is_valid_rate(value):
    """Return True for a number from 0 to the limit. True and False do not count."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    # NaN fails every comparison and infinity is above the limit, so both are rejected.
    return 0 <= value <= MAX_ANNUAL_RATE_PERCENT


def _find_account(bank, account_id):
    """Return the account's row, or None if there is no such account."""
    if not _is_valid_id(account_id):
        return None
    return bank.execute(
        "SELECT id, name, balance FROM accounts WHERE id = ?", (account_id,)
    ).fetchone()


def _find_recipient(bank, recipient_id):
    """Return the recipient's row, or None if there is no such recipient."""
    if not _is_valid_id(recipient_id):
        return None
    return bank.execute(
        "SELECT id, full_name FROM recipients WHERE id = ?", (recipient_id,)
    ).fetchone()


def get_balance(bank, account_id):
    """Return the account's id, name and balance."""
    account = _find_account(bank, account_id)
    if account is None:
        return {"ok": False, "error": "unknown_account"}
    return {
        "ok": True,
        "account_id": account["id"],
        "name": account["name"],
        "balance": account["balance"],
    }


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


def transfer_money(bank, from_account_id, recipient_id, amount):
    """Take the amount from the account and record the transfer."""
    account = _find_account(bank, from_account_id)
    if account is None:
        return {"ok": False, "error": "unknown_account"}
    recipient = _find_recipient(bank, recipient_id)
    if recipient is None:
        return {"ok": False, "error": "unknown_recipient"}
    if not _is_positive_int(amount):
        return {"ok": False, "error": "invalid_amount"}
    if amount > account["balance"]:
        return {"ok": False, "error": "insufficient_funds"}

    # One transaction: both changes are saved, or neither is.
    with bank:
        bank.execute(
            "UPDATE accounts SET balance = balance - ? WHERE id = ?",
            (amount, from_account_id),
        )
        cursor = bank.execute(
            "INSERT INTO transfers (from_account_id, recipient_id, amount) VALUES (?, ?, ?)",
            (from_account_id, recipient_id, amount),
        )

    return {
        "ok": True,
        "transfer_id": cursor.lastrowid,
        "from_account_id": from_account_id,
        "recipient_id": recipient_id,
        "recipient_name": recipient["full_name"],
        "amount": amount,
        "new_balance": account["balance"] - amount,
    }


def block_card(bank, last4):
    """Change one active card to blocked."""
    # Card digits are plain ASCII. Broken text such as "\ud800" would crash SQLite.
    if not isinstance(last4, str) or not last4.isascii():
        return {"ok": False, "error": "unknown_card"}
    card = bank.execute("SELECT status FROM cards WHERE last4 = ?", (last4,)).fetchone()
    if card is None:
        return {"ok": False, "error": "unknown_card"}
    if card["status"] == "blocked":
        return {"ok": False, "error": "already_blocked"}

    with bank:
        bank.execute("UPDATE cards SET status = 'blocked' WHERE last4 = ?", (last4,))
    return {"ok": True, "last4": last4, "status": "blocked"}
