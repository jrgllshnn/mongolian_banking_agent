"""Connects the agent to real models.

make_model returns a function that run_agent can call as model(messages, tools).
"""

import requests

_GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
_GOOGLE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"

# Short name -> where to send the request, which key to use and the model's full id.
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
    "gemini": {
        "url": _GOOGLE_URL,
        "key_name": "GEMINI_API_KEY",
        "model_id": "gemini-3.8-flash",
    },
    "gemma": {
        "url": _GOOGLE_URL,
        "key_name": "GEMINI_API_KEY",
        "model_id": "gemma-4-31b-it",
    },
}

TIMEOUT_SECONDS = 60
MAX_COMPLETION_TOKENS = 2048
MAX_ERROR_CHARACTERS = 500


class ModelError(Exception):
    """A model call failed. The text never contains the API key."""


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


def make_model(name, api_key, post=requests.post):
    """Return a function model(messages, tools) that calls the named model once."""
    settings = MODELS[name]

    def model(messages, tools):
        try:
            response = post(
                settings["url"],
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
            safe_error = str(error).replace(api_key, "[key]")
            # "from None" hides the original error, which could show the key.
            raise ModelError(f"Could not reach the model: {safe_error}") from None

        if response.status_code != 200:
            # Hide the key before cutting, so that no part of it is left at the end.
            safe_text = response.text.replace(api_key, "[key]")[:MAX_ERROR_CHARACTERS]
            raise ModelError(f"The model returned status {response.status_code}: {safe_text}")

        return _read_message(response)

    return model
