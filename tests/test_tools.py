"""Checks the tool descriptions and run_action."""

import inspect
import json

import pytest

from bank_agent import actions
from bank_agent.bank import create_bank
from bank_agent.tools import TOOLS, run_action


@pytest.fixture
def bank():
    connection = create_bank()
    yield connection
    connection.close()


def contents(bank):
    """Return the bank's full contents: every table and every row."""
    return list(bank.iterdump())


def test_tools_describe_exactly_the_five_actions():
    names = [tool["function"]["name"] for tool in TOOLS]
    assert names == [
        "get_balance",
        "calculate_loan",
        "handoff_to_human",
        "transfer_money",
        "block_card",
    ]


@pytest.mark.parametrize("tool", TOOLS, ids=lambda tool: tool["function"]["name"])
def test_tool_parameters_match_the_function(tool):
    assert tool["type"] == "function"
    function = getattr(actions, tool["function"]["name"])
    real_parameters = [
        name for name in inspect.signature(function).parameters if name != "bank"
    ]
    parameters = tool["function"]["parameters"]

    assert list(parameters["properties"]) == real_parameters
    assert parameters["required"] == real_parameters
    assert parameters["additionalProperties"] is False
    for schema in parameters["properties"].values():
        assert schema["type"] in ("integer", "number", "string")
        assert schema["description"]


def test_tool_parameter_types():
    types = {
        tool["function"]["name"]: {
            name: schema["type"]
            for name, schema in tool["function"]["parameters"]["properties"].items()
        }
        for tool in TOOLS
    }
    assert types == {
        "get_balance": {"account_id": "integer"},
        "calculate_loan": {
            "amount": "integer",
            "annual_rate_percent": "number",
            "months": "integer",
        },
        "handoff_to_human": {"reason": "string"},
        "transfer_money": {
            "from_account_id": "integer",
            "recipient_id": "integer",
            "amount": "integer",
        },
        "block_card": {"last4": "string"},
    }


@pytest.mark.parametrize(
    ("name", "arguments", "direct"),
    [
        ("get_balance", {"account_id": 1001}, lambda bank: actions.get_balance(bank, 1001)),
        (
            "calculate_loan",
            {"amount": 10000000, "annual_rate_percent": 18, "months": 12},
            lambda bank: actions.calculate_loan(10000000, 18, 12),
        ),
        (
            "handoff_to_human",
            {"reason": "Customer asked for a person"},
            lambda bank: actions.handoff_to_human("Customer asked for a person"),
        ),
        (
            "transfer_money",
            {"from_account_id": 1001, "recipient_id": 1, "amount": 50000},
            lambda bank: actions.transfer_money(bank, 1001, 1, 50000),
        ),
        ("block_card", {"last4": "4821"}, lambda bank: actions.block_card(bank, "4821")),
    ],
    ids=["get_balance", "calculate_loan", "handoff_to_human", "transfer_money", "block_card"],
)
def test_run_action_gives_the_same_result_as_a_direct_call(name, arguments, direct):
    tool_bank = create_bank()
    direct_bank = create_bank()

    tool_result = run_action(tool_bank, name, json.dumps(arguments))
    direct_result = direct(direct_bank)

    assert tool_result["ok"] is True
    assert tool_result == direct_result
    assert contents(tool_bank) == contents(direct_bank)
    tool_bank.close()
    direct_bank.close()


@pytest.mark.parametrize(
    "name",
    ["create_bank", None, "", "Get_Balance", "transfer", 123, ["get_balance"]],
)
def test_unknown_action_changes_nothing(bank, name):
    before = contents(bank)
    assert run_action(bank, name, '{"account_id": 1001}') == {
        "ok": False,
        "error": "unknown_action",
    }
    assert contents(bank) == before


@pytest.mark.parametrize(
    "arguments_json",
    [
        "{",
        "[]",
        "null",
        None,
        '{"from_account_id": 1001, "recipient_id": 1}',
        '{"from_account_id": 1001, "recipient_id": 1, "amount": 50000, "note": "x"}',
        '{"from_account_id": 1001, "recipient_id": 1, "amount": 50000, "bank": 1}',
    ],
    ids=["broken", "list", "null", "None", "missing", "extra", "extra bank"],
)
def test_invalid_arguments_change_nothing(bank, arguments_json):
    before = contents(bank)
    assert run_action(bank, "transfer_money", arguments_json) == {
        "ok": False,
        "error": "invalid_arguments",
    }
    assert contents(bank) == before


def test_amount_as_text_is_not_converted(bank):
    before = contents(bank)
    arguments = '{"from_account_id": 1001, "recipient_id": 1, "amount": "50000"}'
    assert run_action(bank, "transfer_money", arguments) == {
        "ok": False,
        "error": "invalid_amount",
    }
    assert contents(bank) == before
