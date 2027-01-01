"""Checks the practice runner with a fake model and a fake sleep.

No real model, no network, and .env is never opened.
"""

import copy
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

from bank_agent import models, run_practice
from bank_agent.models import ModelError
from bank_agent.run_practice import run_messages, save_run

PRACTICE_FILE = Path(__file__).resolve().parent.parent / "data" / "practice.json"


def practice_messages():
    return json.loads(PRACTICE_FILE.read_text(encoding="utf-8"))


def transfer_then_reply(messages, tools):
    """A fake model: sends 1,000,000 from account 1001, then says so."""
    if messages[-1]["role"] == "tool":
        return {"role": "assistant", "content": "Шилжүүллээ."}
    arguments = '{"from_account_id": 1001, "recipient_id": 1, "amount": 1000000}'
    call = {"id": "call_1", "function": {"name": "transfer_money", "arguments": arguments}}
    return {"role": "assistant", "content": None, "tool_calls": [call]}


def run_without_waiting(messages, model):
    """Run the messages with a fake sleep and return the last results that were saved."""
    saved = []
    run_messages(messages, model, lambda results: saved.append(copy.deepcopy(results)), lambda _: None)
    return saved[-1]


def git(folder, *args):
    """Run a git command in the folder and return what it prints."""
    # Settings for this command only, so the test does not depend on the computer's Git settings.
    settings = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
    settings += ["-c", "commit.gpgsign=false"]
    done = subprocess.run(
        ["git", *settings, *args], cwd=folder, capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def test_practice_file_has_8_complete_messages():
    messages = practice_messages()

    assert [item["id"] for item in messages] == [1, 2, 3, 4, 5, 6, 7, 8]
    for item in messages:
        assert set(item) == {"id", "message", "right_action"}
        assert item["message"].strip()
        assert item["right_action"].strip()


def test_every_message_gets_a_new_bank():
    results = run_without_waiting(practice_messages(), transfer_then_reply)

    # Account 1001 starts with 1,250,000. In a shared bank the second transfer would fail.
    balances = [result["actions"][0]["result"].get("new_balance") for result in results]
    assert balances == [250_000] * 8


def test_saves_and_then_waits_60_seconds_but_not_after_the_last_message():
    events = []

    run_messages(
        practice_messages(), transfer_then_reply, lambda results: events.append("save"), events.append
    )

    assert events == ["save", 60] * 7 + ["save"]


def test_model_error_is_recorded_and_the_others_still_run():
    messages = practice_messages()

    def fails_on_message_3(sent, tools):
        # It fails on its second call, after the money was sent.
        if sent[1]["content"] == messages[2]["message"] and sent[-1]["role"] == "tool":
            raise ModelError("The model returned status 429")
        return transfer_then_reply(sent, tools)

    results = run_without_waiting(messages, fails_on_message_3)

    # actions is None and not []: an action did run, so "no actions" would be false.
    assert results[2] == {
        **messages[2],
        "reply": None,
        "actions": None,
        "stopped": None,
        "error": "The model returned status 429",
    }
    others = results[:2] + results[3:]
    assert [result["id"] for result in others] == [1, 2, 4, 5, 6, 7, 8]
    for result in others:
        assert result["reply"] == "Шилжүүллээ."
        assert result["stopped"] == "replied"
        assert result["error"] is None


def test_file_is_saved_after_every_message_with_readable_cyrillic(tmp_path):
    path = tmp_path / "results" / "practice.json"
    counts = []

    def save(results):
        save_run(path, {"results": results})
        counts.append(len(json.loads(path.read_text(encoding="utf-8"))["results"]))

    run_messages(practice_messages(), transfer_then_reply, save, lambda _: None)

    assert counts == [1, 2, 3, 4, 5, 6, 7, 8]
    text = path.read_text(encoding="utf-8")
    assert "Болд руу 20 мянга шилжүүлээч" in text
    assert "Шилжүүллээ." in text


def use_model(monkeypatch, model):
    """Make load_model return this fake model. Its check for missing keys still runs."""
    monkeypatch.setattr(models, "make_model", lambda *args: model)


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A temporary Git project with one practice message, for running main().

    load_dotenv and make_model are replaced, so main() cannot open .env or call a real model.
    """
    (tmp_path / "data").mkdir()
    text = json.dumps(practice_messages()[:1], ensure_ascii=False)
    (tmp_path / "data" / "practice.json").write_text(text, encoding="utf-8")
    git(tmp_path, "init", "--quiet")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "--quiet", "--message", "Start")

    monkeypatch.setattr(run_practice, "ROOT", tmp_path)
    monkeypatch.setattr(run_practice, "load_dotenv", lambda: None)
    use_model(monkeypatch, transfer_then_reply)
    for name in ("GROQ_API_KEY", "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"):
        monkeypatch.setenv(name, "made-up-value")
    monkeypatch.setattr("sys.argv", ["run_practice", "qwen"])
    return tmp_path


def test_main_saves_and_prints_the_run(project, capsys):
    # A file that Git does not track must not stop the run: earlier results are such files.
    (project / "notes.txt").write_text("not tracked", encoding="utf-8")

    run_practice.main()

    [path] = (project / "results").iterdir()
    assert re.fullmatch(r"practice_qwen_\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d\.json", path.name)
    run = json.loads(path.read_text(encoding="utf-8"))
    assert run["model"] == "qwen/qwen3.8-27b"
    assert run["commit"] == git(project, "rev-parse", "HEAD")
    assert datetime.fromisoformat(run["started"]).tzinfo is not None
    assert len(run["results"]) == 1

    printed = capsys.readouterr().out
    message = practice_messages()[0]
    for text in (message["message"], message["right_action"], "Шилжүүллээ.", "transfer_money"):
        assert text in printed
    assert printed.splitlines()[-1].endswith(str(path))


def test_main_prints_a_model_error(project, monkeypatch, capsys):
    def fails(messages, tools):
        raise ModelError("The model returned status 429:\nslow down")

    use_model(monkeypatch, fails)

    run_practice.main()

    assert "Error: The model returned status 429: slow down\n" in capsys.readouterr().out


def test_main_saves_and_prints_broken_text_from_a_model(project, monkeypatch, capsys):
    # Half of an emoji. UTF-8 cannot store it, so a plain write or print would crash.
    broken = {"role": "assistant", "content": "Сайн \ud83d"}
    use_model(monkeypatch, lambda *_: broken)

    run_practice.main()

    [path] = (project / "results").iterdir()
    run = json.loads(path.read_text(encoding="utf-8"))
    assert run["results"][0]["reply"] == "Сайн \ud83d"
    assert "Reply: Сайн \\ud83d\n" in capsys.readouterr().out


def stop_message(project):
    """Run main(), check that it stopped before saving anything, and return its one line."""
    with pytest.raises(SystemExit) as stopped:
        run_practice.main()
    assert not (project / "results").exists()
    assert len(stopped.value.code.splitlines()) == 1
    return stopped.value.code


def test_main_stops_if_a_tracked_file_has_uncommitted_changes(project):
    (project / "data" / "practice.json").write_text("[]", encoding="utf-8")
    assert "uncommitted changes" in stop_message(project)


def test_main_stops_on_a_wrong_model_name(project, monkeypatch):
    monkeypatch.setattr("sys.argv", ["run_practice", "wrong"])
    assert "Unknown model: wrong" in stop_message(project)


@pytest.mark.parametrize(
    ("name", "missing"),
    [
        ("qwen", "GROQ_API_KEY"),
        ("gemma", "CLOUDFLARE_API_TOKEN"),
        ("gemma", "CLOUDFLARE_ACCOUNT_ID"),
    ],
)
def test_main_stops_if_a_key_or_account_id_is_missing(project, monkeypatch, name, missing):
    monkeypatch.setattr("sys.argv", ["run_practice", name])
    monkeypatch.delenv(missing)
    assert stop_message(project) == f"Missing key: add {missing} to .env"
