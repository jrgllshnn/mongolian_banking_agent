"""Try the agent on one message with a real model.

Run it as: python -m bank_agent.try_agent qwen "message"
"""

import json
import os
import sys

from dotenv import load_dotenv

from bank_agent.agent import run_agent
from bank_agent.bank import create_bank
from bank_agent.models import MODELS, ModelError, make_model


def main():
    """Run the agent once and print what happened.

    sys.exit with a text prints the text and exits with code 1.
    """
    names = ", ".join(MODELS)
    if len(sys.argv) != 3:
        sys.exit(f'Usage: python -m bank_agent.try_agent MODEL "message". Models: {names}')
    name, message = sys.argv[1:]
    if name not in MODELS:
        sys.exit(f"Unknown model: {name}. Models: {names}")

    load_dotenv()
    key_name = MODELS[name]["key_name"]
    api_key = os.environ.get(key_name, "").strip()
    if not api_key:
        sys.exit(f"Missing key: add {key_name} to .env")

    try:
        result = run_agent(create_bank(), message, make_model(name, api_key))
    except ModelError as error:
        # The server's answer can have line breaks. Join it into one line.
        sys.exit(" ".join(str(error).split()))

    print(f"Reply: {result['reply']}")
    for action in result["actions"]:
        print(f"Action: {action['name']} {action['arguments']}")
        print(f"Result: {json.dumps(action['result'], ensure_ascii=False)}")
    print(f"Stopped: {result['stopped']}")


if __name__ == "__main__":
    main()
