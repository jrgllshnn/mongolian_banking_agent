"""Run all practice messages with a real model and save what happened.

Run it as: python -m bank_agent.run_practice qwen
It does not mark answers right or wrong. A person judges them.
"""

import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from bank_agent.agent import run_agent
from bank_agent.bank import create_bank
from bank_agent.models import MODELS, ModelError, make_model

ROOT = Path(__file__).resolve().parent.parent
WAIT_SECONDS = 60


def run_message(item, model):
    """Run one practice message on a new bank and return its result.

    After a ModelError, reply, actions and stopped stay None, which means "not known":
    some actions may have run before the model failed.
    """
    result = {**item, "reply": None, "actions": None, "stopped": None, "error": None}
    try:
        result.update(run_agent(create_bank(), item["message"], model))
    except ModelError as error:
        result["error"] = str(error)
    return result


def run_messages(messages, model, save, sleep=time.sleep):
    """Run every message, with a wait between them. Call save(results) after each one."""
    results = []
    for item in messages:
        if results:
            sleep(WAIT_SECONDS)
        results.append(run_message(item, model))
        save(results)


def save_run(path, run):
    """Write the run to a JSON file, creating the folder if needed."""
    path.parent.mkdir(exist_ok=True)
    text = json.dumps(run, ensure_ascii=False, indent=2) + "\n"
    # A model can return broken text that UTF-8 cannot store. Save it as an escape like \ud83d.
    path.write_text(text, encoding="utf-8", errors="backslashreplace")


def print_result(result):
    """Print one result in a readable form."""
    print(f"Message {result['id']}: {result['message']}")
    print(f"Right action: {result['right_action']}")
    if result["error"] is not None:
        # The server's answer can have line breaks. Join it into one line.
        print(f"Error: {' '.join(result['error'].split())}")
        print("Reply and actions: not known")
    else:
        print(f"Reply: {result['reply']}")
        if not result["actions"]:
            print("Actions: none")
        for action in result["actions"]:
            print(f"Action: {action['name']} {action['arguments']}")
            print(f"Result: {json.dumps(action['result'], ensure_ascii=False)}")
    print()


def run_git(*args):
    """Run a git command in the project folder and return what it prints."""
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True)
    return done.stdout.strip()


def main():
    """Run the practice messages with the model named on the command line.

    sys.exit with a text prints the text and exits with code 1.
    """
    names = ", ".join(MODELS)
    if len(sys.argv) != 2:
        sys.exit(f"Usage: python -m bank_agent.run_practice MODEL. Models: {names}")
    name = sys.argv[1]
    if name not in MODELS:
        sys.exit(f"Unknown model: {name}. Models: {names}")

    load_dotenv()
    key_name = MODELS[name]["key_name"]
    api_key = os.environ.get(key_name, "").strip()
    if not api_key:
        sys.exit(f"Missing key: add {key_name} to .env")

    # Files that Git does not track are left out: new result files must not stop the next run.
    if run_git("status", "--porcelain", "--untracked-files=no"):
        sys.exit("Stopped: tracked files have uncommitted changes. Commit them, then run again.")

    # Print broken text as an escape too, so that it cannot stop the run.
    sys.stdout.reconfigure(errors="backslashreplace")

    started = datetime.now().astimezone()
    path = ROOT / "results" / f"practice_{name}_{started:%Y-%m-%d_%H-%M-%S}.json"
    run = {
        "model": MODELS[name]["model_id"],
        "started": started.isoformat(timespec="seconds"),
        "commit": run_git("rev-parse", "HEAD"),
    }

    def save(results):
        """Save all results so far, then print the newest one."""
        save_run(path, {**run, "results": results})
        print_result(results[-1])

    messages = json.loads((ROOT / "data" / "practice.json").read_text(encoding="utf-8"))
    run_messages(messages, make_model(name, api_key), save)
    print(f"Saved to {path}")


if __name__ == "__main__":
    main()
