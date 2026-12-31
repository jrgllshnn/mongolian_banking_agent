"""Checks the agent with a fake model. No real model and no network."""

import copy
import json

import pytest

from bank_agent.agent import build_system_prompt, run_agent
from bank_agent.bank import create_bank
from bank_agent.tools import TOOLS

TRANSFER_ARGUMENTS = '{"from_account_id": 1001, "recipient_id": 1, "amount": 50000}'

# The rules, copied word for word from the brief.
EXPECTED_RULES = """You are the assistant of a made-up bank. You help one customer, whose data is listed below.

Rules:
- Use an action only when the customer clearly asks for it now. A question about an action, or a request not to do it, is not a request to do it.
- If a detail is missing or could mean more than one thing, ask one short question instead of acting. Never guess an amount, a recipient or a card.
- If the customer does not say which account to send from, use account 1001.
- Never say that something was done unless the action returned "ok": true.
- If an action returns an error, explain the problem simply.
- If the customer asks for a person, or for something you cannot do, use handoff_to_human.
- Help only with this customer's own accounts and cards.
- Reply briefly, in the language and script the customer used."""


class FakeModel:
    """Returns prepared answers in order and records what it was sent."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, messages, tools):
        # Copy the messages, because the agent keeps adding to the same list.
        self.calls.append({"messages": copy.deepcopy(messages), "tools": tools})
        return self.answers.pop(0)


def reply(text):
    """An assistant message with no tool calls."""
    return {"role": "assistant", "content": text}


def tool_call(call_id, name, arguments):
    """One tool call, with its arguments as JSON text."""
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": arguments}}


def asks_for(*calls):
    """An assistant message that asks for one or more tool calls."""
    return {"role": "assistant", "content": None, "tool_calls": list(calls)}


def tool_message(call_id, result):
    """The tool message the agent should send back for one result."""
    return {
        "role": "tool",
        "tool_call_id": call_id,
        "content": json.dumps(result, ensure_ascii=False),
    }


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


def test_plain_reply(bank):
    before = contents(bank)
    model = FakeModel([reply("Hello! How can I help?")])

    result = run_agent(bank, "Hello", model)

    assert result == {"reply": "Hello! How can I help?", "actions": [], "stopped": "replied"}
    assert contents(bank) == before
    assert len(model.calls) == 1
    assert model.calls[0]["messages"] == [
        {"role": "system", "content": build_system_prompt(bank)},
        {"role": "user", "content": "Hello"},
    ]


def test_reply_none_becomes_empty_text(bank):
    model = FakeModel([reply(None)])
    assert run_agent(bank, "Hello", model)["reply"] == ""


def test_transfer_then_reply(bank):
    first_answer = asks_for(tool_call("call_1", "transfer_money", TRANSFER_ARGUMENTS))
    model = FakeModel([first_answer, reply("Done.")])

    result = run_agent(bank, "Send 50000 to my mother", model)

    transfer_result = {
        "ok": True,
        "transfer_id": 1,
        "from_account_id": 1001,
        "recipient_id": 1,
        "recipient_name": "Доржийн Цэцэг",
        "amount": 50000,
        "new_balance": 1200000,
    }
    assert result == {
        "reply": "Done.",
        "actions": [
            {"name": "transfer_money", "arguments": TRANSFER_ARGUMENTS, "result": transfer_result}
        ],
        "stopped": "replied",
    }
    assert rows(bank, "SELECT balance FROM accounts ORDER BY id") == [(1200000,), (5000000,)]
    assert rows(bank, "SELECT * FROM transfers") == [(1, 1001, 1, 50000)]

    second_call = model.calls[1]["messages"]
    assert len(second_call) == 4
    assert second_call[2] == first_answer
    assert second_call[3] == tool_message("call_1", transfer_result)
    # ensure_ascii=False keeps Cyrillic readable for the model.
    assert "Доржийн Цэцэг" in second_call[3]["content"]


def test_two_actions_in_one_answer_run_in_order(bank):
    model = FakeModel(
        [
            asks_for(
                tool_call("call_1", "transfer_money", TRANSFER_ARGUMENTS),
                tool_call("call_2", "get_balance", '{"account_id": 1001}'),
            ),
            reply("Done."),
        ]
    )

    result = run_agent(bank, "Send 50000 to my mother and show my balance", model)

    assert [action["name"] for action in result["actions"]] == ["transfer_money", "get_balance"]
    # The balance already shows the transfer, so the transfer ran first.
    assert result["actions"][1]["result"]["balance"] == 1200000

    second_call = model.calls[1]["messages"]
    assert [message.get("tool_call_id") for message in second_call[3:]] == ["call_1", "call_2"]
    assert second_call[4] == tool_message("call_2", result["actions"][1]["result"])


@pytest.mark.parametrize(
    ("name", "arguments", "error"),
    [
        ("create_bank", "{}", "unknown_action"),
        ("transfer_money", "{", "invalid_arguments"),
    ],
    ids=["unknown action", "broken arguments"],
)
def test_action_error_goes_back_to_the_model(bank, name, arguments, error):
    before = contents(bank)
    model = FakeModel([asks_for(tool_call("call_1", name, arguments)), reply("Sorry.")])

    result = run_agent(bank, "Do something", model)

    expected = {"ok": False, "error": error}
    assert result["actions"] == [{"name": name, "arguments": arguments, "result": expected}]
    assert model.calls[1]["messages"][3] == tool_message("call_1", expected)
    assert contents(bank) == before


def test_model_that_never_stops_is_stopped_after_five_calls(bank):
    endless = asks_for(tool_call("call_1", "get_balance", '{"account_id": 1001}'))
    model = FakeModel([endless] * 10)

    result = run_agent(bank, "Show my balance", model)

    assert len(model.calls) == 5
    assert result["stopped"] == "max_steps"
    assert result["reply"] == ""
    # The fifth answer's action is not run.
    assert len(result["actions"]) == 4


def test_transfer_in_the_last_allowed_answer_does_not_run(bank):
    before = contents(bank)
    balance_check = asks_for(tool_call("call_1", "get_balance", '{"account_id": 1001}'))
    transfer = asks_for(tool_call("call_2", "transfer_money", TRANSFER_ARGUMENTS))
    model = FakeModel([balance_check] * 4 + [transfer])

    result = run_agent(bank, "Show my balance", model)

    assert len(model.calls) == 5
    assert result["stopped"] == "max_steps"
    assert result["reply"] == ""
    assert [action["name"] for action in result["actions"]] == ["get_balance"] * 4
    assert contents(bank) == before


def test_model_receives_the_tools(bank):
    model = FakeModel(
        [
            asks_for(tool_call("call_1", "get_balance", '{"account_id": 1001}')),
            reply("Done."),
        ]
    )

    run_agent(bank, "Show my balance", model)

    assert len(model.calls) == 2
    assert all(call["tools"] is TOOLS for call in model.calls)


def test_system_prompt_starts_with_the_rules(bank):
    assert build_system_prompt(bank).startswith(EXPECTED_RULES + "\n")


def test_system_prompt_lists_the_customer_data_without_secrets(bank):
    prompt = build_system_prompt(bank)

    for account_id, name in rows(bank, "SELECT id, name FROM accounts"):
        assert f"id {account_id}: {name}" in prompt
    for last4, account_id, status in rows(bank, "SELECT last4, account_id, status FROM cards"):
        assert f"last4 {last4}: account {account_id}, {status}" in prompt
    recipients = rows(bank, "SELECT id, name, full_name FROM recipients")
    assert len(recipients) == 5
    for recipient_id, name, full_name in recipients:
        assert f"id {recipient_id}: {name}, full name {full_name}" in prompt

    for (balance,) in rows(bank, "SELECT balance FROM accounts"):
        assert str(balance) not in prompt
        assert f"{balance:,}" not in prompt
    for (account_number,) in rows(bank, "SELECT account_number FROM recipients"):
        assert account_number not in prompt
