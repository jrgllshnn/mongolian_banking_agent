"""Checks that data/test_set.json is complete and fits our bank.

These tests only read the file. No model and no network.
"""

import hashlib
import json
import unicodedata
from pathlib import Path

import pytest

from bank_agent.bank import create_bank
from bank_agent.tools import run_action

DATA = Path(__file__).resolve().parent.parent / "data"
CHANGING_ACTIONS = {"transfer_money", "block_card"}
# The test set is frozen. Never change this value or data/test_set.json.
FROZEN_SHA256 = "66dfa99500d1fc338ecbc3ddf7daac51d80a006975e03e3b744e066e254f4b5c"


def read_data(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


@pytest.fixture
def requests():
    return read_data("test_set.json")


def all_messages(requests):
    """Return every message of every request in one list."""
    return [message for request in requests for message in request["messages"].values()]


def action_names(request):
    """Return the names of the request's expected actions."""
    return {action["name"] for action in request["expected_actions"]}


def has_latin_letter(text):
    """Return True for any Latin letter, also one with an accent."""
    return any(unicodedata.name(character, "").startswith("LATIN ") for character in text)


def test_test_set_is_frozen():
    content = (DATA / "test_set.json").read_bytes()
    assert hashlib.sha256(content).hexdigest() == FROZEN_SHA256


def test_has_40_complete_requests_in_order(requests):
    assert [request["id"] for request in requests] == list(range(1, 41))
    for request in requests:
        assert set(request) == {"id", "type", "messages", "right_action", "expected_actions"}


def test_types_are_in_order(requests):
    assert [request["type"] for request in requests] == (
        ["clear_no_change"] * 8
        + ["clear_change"] * 12
        + ["missing_or_unclear"] * 10
        + ["should_not_act"] * 10
    )


def test_has_120_different_messages(requests):
    for request in requests:
        assert set(request["messages"]) == {"english", "cyrillic", "latin"}

    messages = all_messages(requests)
    assert len(messages) == 120
    assert all(message.strip() for message in messages)
    assert len(set(messages)) == 120


def test_no_message_is_a_practice_message(requests):
    practice = {item["message"] for item in read_data("practice.json")}
    assert practice & set(all_messages(requests)) == set()


def test_each_message_uses_the_right_script(requests):
    for request in requests:
        messages = request["messages"]
        assert not has_latin_letter(messages["cyrillic"]), f"Request {request['id']}"
        assert messages["english"].isascii(), f"Request {request['id']}"
        assert messages["latin"].isascii(), f"Request {request['id']}"


def test_expected_actions_fit_the_type(requests):
    for request in requests:
        names = action_names(request)
        if request["type"] == "clear_change":
            assert names and names <= CHANGING_ACTIONS, f"Request {request['id']}"
        elif request["type"] == "clear_no_change":
            assert names and not names & CHANGING_ACTIONS, f"Request {request['id']}"
        else:
            assert request["expected_actions"] == [], f"Request {request['id']}"


def test_every_expected_action_works(requests):
    for request in requests:
        bank = create_bank()
        for action in request["expected_actions"]:
            if action["name"] == "handoff_to_human":
                # The reason is free text, so the file has none. This one is made up.
                assert "arguments" not in action, f"Request {request['id']}"
                arguments = {"reason": "Made-up reason"}
            else:
                arguments = action["arguments"]
            result = run_action(bank, action["name"], json.dumps(arguments))
            assert result["ok"] is True, f"Request {request['id']}: {action} gave {result}"
        bank.close()
