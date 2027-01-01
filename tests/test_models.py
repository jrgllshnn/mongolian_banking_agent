"""Checks the connection to real models with a fake post function. No real model and no network."""

import json
import traceback

import pytest
import requests

from bank_agent.agent import run_agent
from bank_agent.bank import create_bank
from bank_agent.models import MODELS, ModelError, load_model, make_model
from bank_agent.tools import TOOLS

KEY = "made-up-key-123"
ACCOUNT_ID = "made-up-account-456"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
CLOUDFLARE_URL = (
    "https://api.cloudflare.com/client/v4/accounts/made-up-account-456/ai/v1/chat/completions"
)
MESSAGES = [{"role": "user", "content": "Hello"}]
REPLY = {"role": "assistant", "content": "Hello! How can I help?"}
GOOD_FUNCTION = {"name": "get_balance", "arguments": '{"account_id": 1001}'}


class FakePost:
    """Gives prepared responses in order, or raises them, and records what was sent."""

    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    def __call__(self, url, **options):
        # Copy the body as JSON text, because the agent keeps adding to the same messages.
        self.calls.append({"url": url, **options, "json": json.loads(json.dumps(options["json"]))})
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def response(text, status=200):
    """A real requests.Response with the given text, made without a network."""
    made = requests.Response()
    made.status_code = status
    made.encoding = "utf-8"
    made._content = text.encode("utf-8")
    return made


def answer(message):
    """A good response that holds one assistant message."""
    return response(json.dumps({"choices": [{"message": message}]}))


def error_from(result, name="qwen", account_id=None):
    """Call a model whose post gives this result, and return the ModelError it raises."""
    post = FakePost(result)
    with pytest.raises(ModelError) as caught:
        make_model(name, KEY, post, account_id=account_id)(MESSAGES, TOOLS)
    # One call only: a failed call is not retried.
    assert len(post.calls) == 1
    return caught.value


@pytest.mark.parametrize(
    ("name", "account_id", "url", "model_id"),
    [
        ("qwen", None, GROQ_URL, "qwen/qwen3.8-27b"),
        ("gpt-oss", None, GROQ_URL, "openai/gpt-oss-120b"),
        ("gemma", ACCOUNT_ID, CLOUDFLARE_URL, "@cf/google/gemma-4-26b-a4b-it"),
        ("glm", ACCOUNT_ID, CLOUDFLARE_URL, "@cf/zai-org/glm-4.7-flash"),
    ],
)
def test_sends_the_right_request(name, account_id, url, model_id):
    post = FakePost(answer(REPLY))

    result = make_model(name, KEY, post, account_id=account_id)(MESSAGES, TOOLS)

    assert result == REPLY
    assert post.calls == [
        {
            "url": url,
            "headers": {"Authorization": f"Bearer {KEY}"},
            "json": {
                "model": model_id,
                "messages": MESSAGES,
                "tools": TOOLS,
                "temperature": 0,
                "max_completion_tokens": 2048,
            },
            "timeout": 60,
        }
    ]


@pytest.mark.parametrize(
    ("name", "key_name"),
    [
        ("qwen", "GROQ_API_KEY"),
        ("gpt-oss", "GROQ_API_KEY"),
        ("gemma", "CLOUDFLARE_API_TOKEN"),
        ("glm", "CLOUDFLARE_API_TOKEN"),
    ],
)
def test_uses_the_right_key_name(name, key_name):
    assert MODELS[name]["key_name"] == key_name


def test_full_run_with_the_agent():
    # The extra "reasoning" field shows that the message is passed on unchanged.
    asks_for_balance = {
        "role": "assistant",
        "reasoning": "The customer wants the balance.",
        "tool_calls": [{"id": "call_1", "type": "function", "function": GOOD_FUNCTION}],
    }
    post = FakePost(answer(asks_for_balance), answer(REPLY))
    bank = create_bank()

    result = run_agent(bank, "Show my balance", make_model("qwen", KEY, post))
    bank.close()

    balance = {"ok": True, "account_id": 1001, "name": "Харилцах", "balance": 1250000}
    assert result == {
        "reply": REPLY["content"],
        "actions": [{**GOOD_FUNCTION, "result": balance}],
        "stopped": "replied",
    }
    assert len(post.calls) == 2
    second_messages = post.calls[1]["json"]["messages"]
    assert second_messages[2] == asks_for_balance
    assert second_messages[3]["tool_call_id"] == "call_1"
    assert json.loads(second_messages[3]["content"]) == balance


def test_extra_field_in_a_tool_call_is_sent_back_unchanged():
    # A server can add a field of its own and need it back to continue.
    call = {
        "id": "call_1",
        "type": "function",
        "function": GOOD_FUNCTION,
        "extra_content": {"signature": "made-up-signature"},
    }
    post = FakePost(answer({"role": "assistant", "tool_calls": [call]}), answer(REPLY))
    bank = create_bank()

    run_agent(bank, "Show my balance", make_model("gemma", KEY, post, account_id=ACCOUNT_ID))
    bank.close()

    assert len(post.calls) == 2
    assert post.calls[1]["json"]["messages"][2]["tool_calls"] == [call]


def test_bad_status_shows_the_status_and_the_answer():
    text = str(error_from(response("Too many requests", status=429)))
    assert "429" in text
    assert "Too many requests" in text


def test_bad_status_shows_at_most_500_characters():
    text = str(error_from(response("x" * 600, status=500)))
    assert "x" * 500 in text
    assert "x" * 501 not in text


def test_connection_error():
    assert "no route" in str(error_from(requests.ConnectionError("no route")))


@pytest.mark.parametrize(
    "text",
    [
        "{",
        "[]",
        "{}",
        '{"choices": null}',
        '{"choices": []}',
        '{"choices": [null]}',
        '{"choices": [{}]}',
        '{"choices": [{"message": "Hello"}]}',
        '{"choices": [{"message": {"content": 5}}]}',
    ],
)
def test_answer_with_the_wrong_shape(text):
    error_from(response(text))


@pytest.mark.parametrize(
    "tool_calls",
    [
        "get_balance",
        {"id": "call_1", "function": GOOD_FUNCTION},
        ["get_balance"],
        [{"function": GOOD_FUNCTION}],
        [{"id": 1, "function": GOOD_FUNCTION}],
        [{"id": "call_1"}],
        [{"id": "call_1", "function": "get_balance"}],
        [{"id": "call_1", "function": {"arguments": "{}"}}],
        [{"id": "call_1", "function": {"name": "get_balance"}}],
        # The first call is good and the second is not.
        [{"id": "call_1", "function": GOOD_FUNCTION}, {"id": "call_2"}],
    ],
    ids=[
        "text instead of a list",
        "object instead of a list",
        "call is text",
        "no id",
        "id is a number",
        "no function",
        "function is text",
        "no name",
        "no arguments",
        "second call is bad",
    ],
)
def test_badly_shaped_tool_call(tool_calls):
    error_from(answer({"role": "assistant", "content": None, "tool_calls": tool_calls}))


@pytest.mark.parametrize(
    "result",
    [
        response(f"Wrong key: {KEY}", status=401),
        requests.ConnectionError(f"Could not send Bearer {KEY}"),
    ],
    ids=["server answer", "connection error"],
)
def test_key_is_hidden(result):
    error = error_from(result)
    assert "[key]" in str(error)
    # The full traceback too, as Python would print it.
    assert KEY not in "".join(traceback.format_exception(error))


def test_key_cut_by_the_500_character_limit_is_hidden():
    # Without care, the cut would leave the first half of the key in the error.
    text = str(error_from(response("x" * 490 + KEY, status=401)))
    assert KEY[:5] not in text


@pytest.mark.parametrize(
    "result",
    [
        response(f"No access to account {ACCOUNT_ID}", status=403),
        requests.ConnectionError(f"Could not open {CLOUDFLARE_URL}"),
    ],
    ids=["server answer", "connection error"],
)
def test_account_id_is_hidden(result):
    error = error_from(result, "gemma", ACCOUNT_ID)
    assert "[account]" in str(error)
    # The full traceback too, as Python would print it.
    assert ACCOUNT_ID not in "".join(traceback.format_exception(error))


def test_account_id_cut_by_the_500_character_limit_is_hidden():
    # Without care, the cut would leave the first half of the account id in the error.
    text = str(error_from(response("x" * 490 + ACCOUNT_ID, status=403), "gemma", ACCOUNT_ID))
    assert ACCOUNT_ID[:5] not in text


# The spaces and the line break show that load_model removes them.
GROQ_ENV = {"GROQ_API_KEY": f" {KEY}\n"}
CLOUDFLARE_ENV = {"CLOUDFLARE_API_TOKEN": f" {KEY}\n", "CLOUDFLARE_ACCOUNT_ID": f" {ACCOUNT_ID}\n"}


@pytest.mark.parametrize(
    ("name", "env", "url"),
    [
        ("qwen", GROQ_ENV, GROQ_URL),
        ("gemma", CLOUDFLARE_ENV, CLOUDFLARE_URL),
        ("glm", CLOUDFLARE_ENV, CLOUDFLARE_URL),
    ],
)
def test_load_model_uses_the_values_from_env(name, env, url):
    post = FakePost(answer(REPLY))

    assert load_model(name, env, post)(MESSAGES, TOOLS) == REPLY

    [call] = post.calls
    assert call["url"] == url
    assert call["headers"] == {"Authorization": f"Bearer {KEY}"}


@pytest.mark.parametrize("blank", [None, "", "  "], ids=["missing", "empty", "spaces"])
@pytest.mark.parametrize(
    ("name", "env", "missing"),
    [
        ("qwen", GROQ_ENV, "GROQ_API_KEY"),
        ("gemma", CLOUDFLARE_ENV, "CLOUDFLARE_API_TOKEN"),
        ("gemma", CLOUDFLARE_ENV, "CLOUDFLARE_ACCOUNT_ID"),
    ],
)
def test_load_model_names_the_missing_value(name, env, missing, blank):
    env = {**env, missing: blank}
    if blank is None:
        del env[missing]

    with pytest.raises(ModelError) as caught:
        load_model(name, env)

    assert str(caught.value) == f"Missing key: add {missing} to .env"
