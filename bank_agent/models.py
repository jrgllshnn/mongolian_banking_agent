"""Connects the agent to real models.

make_model returns a function that run_agent can call as model(messages, tools).
load_model does the same, but takes the key and the account id from the environment.
"""

import requests

_GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
_CLOUDFLARE_URL = "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1/chat/completions"

# Short name -> where to send the request, which key to use and the model's full id.
# account_name is there only if the url needs an account id.
MODELS = {
    "qwen": {
        "url": _GROQ_URL,
        "key_name": "GROQ_API_KEY",
        "model_id": "qwen/qwen3.8-27b",
    },
    "gpt-oss": {
        "url": _GROQ_URL,
        "key_name": "GROQ_API_KEY",
        "model_id": "openai/gpt-oss-120b",
    },
    "gemma": {
        "url": _CLOUDFLARE_URL,
        "key_name": "CLOUDFLARE_API_TOKEN",
        "account_name": "CLOUDFLARE_ACCOUNT_ID",
        "model_id": "@cf/google/gemma-4-26b-a4b-it",
    },
    "glm": {
        "url": _CLOUDFLARE_URL,
        "key_name": "CLOUDFLARE_API_TOKEN",
        "account_name": "CLOUDFLARE_ACCOUNT_ID",
        "model_id": "@cf/zai-org/glm-4.7-flash",
    },
}

TIMEOUT_SECONDS = 60
MAX_COMPLETION_TOKENS = 2048
MAX_ERROR_CHARACTERS = 500


class ModelError(Exception):
    """A model could not be loaded or called.

    The text never contains the API key or the account id.
    """


def _is_valid_tool_call(call):
    """Return True if the call has a text id and a function with a name and arguments.

    Bad names and arguments are allowed here: run_action checks them.
    """
    if not isinstance(call, dict) or not isinstance(call.get("id"), str):
        return False
    function = call.get("function")
    return isinstance(function, dict) and "name" in function and "arguments" in function


def _is_valid_message(message):
    """Return True if run_agent can use the message."""
    if not isinstance(message, dict):
        return False
    content = message.get("content")
    if content is not None and not isinstance(content, str):
        return False
    tool_calls = message.get("tool_calls")
    if tool_calls is None:
        return True
    return isinstance(tool_calls, list) and all(_is_valid_tool_call(call) for call in tool_calls)


def _read_message(response):
    """Return the assistant message from a response, or raise ModelError."""
    try:
        message = response.json()["choices"][0]["message"]
    except (ValueError, KeyError, IndexError, TypeError):
        # ValueError is broken JSON. The others mean that a part is missing or has the wrong type.
        raise ModelError("The model's answer has the wrong shape.") from None
    if not _is_valid_message(message):
        raise ModelError("The model's answer has the wrong shape.")
    return message


def _hide_secrets(text, api_key, account_id):
    """Return the text with the key and the account id replaced."""
    text = text.replace(api_key, "[key]")
    if account_id:
        text = text.replace(account_id, "[account]")
    return text


def make_model(name, api_key, post=requests.post, account_id=None):
    """Return a function model(messages, tools) that calls the named model once."""
    settings = MODELS[name]
    # A url without {account_id} stays as it is.
    url = settings["url"].format(account_id=account_id)

    def model(messages, tools):
        try:
            response = post(
                url,
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": settings["model_id"],
                    "messages": messages,
                    "tools": tools,
                    "temperature": 0,
                    "max_completion_tokens": MAX_COMPLETION_TOKENS,
                },
                timeout=TIMEOUT_SECONDS,
            )
        except requests.RequestException as error:
            safe_error = _hide_secrets(str(error), api_key, account_id)
            # "from None" hides the original error, which could show the key or the account id.
            raise ModelError(f"Could not reach the model: {safe_error}") from None

        if response.status_code != 200:
            # Hide the secrets before cutting, so that no part of them is left at the end.
            safe_text = _hide_secrets(response.text, api_key, account_id)[:MAX_ERROR_CHARACTERS]
            raise ModelError(f"The model returned status {response.status_code}: {safe_text}")

        return _read_message(response)

    return model


def _read_value(env, name):
    """Return the named value from env, or raise ModelError if it is missing or blank."""
    value = env.get(name, "").strip()
    if not value:
        raise ModelError(f"Missing key: add {name} to .env")
    return value


def load_model(name, env, post=requests.post):
    """Return the named model, with its key and account id taken from env."""
    settings = MODELS[name]
    api_key = _read_value(env, settings["key_name"])
    account_id = None
    if "account_name" in settings:
        account_id = _read_value(env, settings["account_name"])
    return make_model(name, api_key, post, account_id)
