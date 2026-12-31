"""Lets a model use the five actions.

TOOLS describes the actions in the OpenAI function-calling format.
run_action runs one action from a model's tool call: its name and its arguments as JSON text.
"""

import json

from bank_agent.actions import (
    MAX_AMOUNT,
    MAX_ANNUAL_RATE_PERCENT,
    MAX_MONTHS,
    block_card,
    calculate_loan,
    get_balance,
    handoff_to_human,
    transfer_money,
)


def _tool(name, description, properties):
    """Build one tool description. Every parameter is required and no others are allowed."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": list(properties),
                "additionalProperties": False,
            },
        },
    }


TOOLS = [
    _tool(
        "get_balance",
        "Show the name and balance of one of the customer's accounts. Changes nothing.",
        {
            "account_id": {"type": "integer", "description": "The id of the account."},
        },
    ),
    _tool(
        "calculate_loan",
        "Calculate the equal monthly payment for a loan. Changes nothing.",
        {
            "amount": {
                "type": "integer",
                "description": f"The loan amount in whole tögrög, from 1 to {MAX_AMOUNT:,}.",
            },
            "annual_rate_percent": {
                "type": "number",
                "description": (
                    f"The yearly interest rate in percent, from 0 to {MAX_ANNUAL_RATE_PERCENT}."
                ),
            },
            "months": {
                "type": "integer",
                "description": f"The length of the loan in months, from 1 to {MAX_MONTHS}.",
            },
        },
    ),
    _tool(
        "handoff_to_human",
        "Pass the conversation to a human bank employee. Changes nothing.",
        {
            "reason": {"type": "string", "description": "A short reason for the handoff."},
        },
    ),
    _tool(
        "transfer_money",
        "Send money from one of the customer's accounts to a saved recipient. "
        "This changes the account: the money leaves it.",
        {
            "from_account_id": {
                "type": "integer",
                "description": "The id of the account to send from.",
            },
            "recipient_id": {"type": "integer", "description": "The id of the saved recipient."},
            "amount": {
                "type": "integer",
                "description": "The amount in whole tögrög, above zero.",
            },
        },
    ),
    _tool(
        "block_card",
        "Block one of the customer's cards. This changes the account: the card stops working.",
        {
            "last4": {
                "type": "string",
                "description": "The last four digits of the card, as text.",
            },
        },
    ),
]

# The only actions that can run. A name not in this dictionary is refused.
_ACTIONS = {
    "get_balance": get_balance,
    "calculate_loan": calculate_loan,
    "handoff_to_human": handoff_to_human,
    "transfer_money": transfer_money,
    "block_card": block_card,
}

# The actions that read or change the bank, so they need it as their first argument.
_NEEDS_BANK = {"get_balance", "transfer_money", "block_card"}

# Each action's parameter names, taken from TOOLS.
_PARAMETERS = {
    tool["function"]["name"]: set(tool["function"]["parameters"]["required"]) for tool in TOOLS
}


def _parse_arguments(arguments_json):
    """Return the arguments as a dict, or None if they are not a JSON object."""
    if not isinstance(arguments_json, str):
        return None
    try:
        arguments = json.loads(arguments_json)
    except (ValueError, RecursionError):
        return None
    if not isinstance(arguments, dict):
        return None
    return arguments


def run_action(bank, name, arguments_json):
    """Run one action by name, with its arguments as JSON text, and return its result."""
    if not isinstance(name, str) or name not in _ACTIONS:
        return {"ok": False, "error": "unknown_action"}

    arguments = _parse_arguments(arguments_json)
    if arguments is None or set(arguments) != _PARAMETERS[name]:
        return {"ok": False, "error": "invalid_arguments"}

    action = _ACTIONS[name]
    if name in _NEEDS_BANK:
        return action(bank, **arguments)
    return action(**arguments)
