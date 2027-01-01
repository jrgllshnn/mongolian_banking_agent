"""Checks that the repository keeps the API key out of Git and away from Claude.

These tests never open .env or .env.local. They pass whether or not .env exists.
"""

import json
import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SECRET_FILES = [".env", ".env.local"]
# Google AI Studio keys (old and new kinds), Groq keys and Cloudflare tokens (user and account).
API_KEY = re.compile(
    rb"AIza[A-Za-z0-9_-]{30,}|AQ\.[A-Za-z0-9_-]{20,}|gsk_[A-Za-z0-9]{20,}"
    rb"|cf[ua]t_[A-Za-z0-9]{40,}"
)


def run_git(*args):
    """Run a git command in the repository root and return the finished process."""
    return subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def is_ignored(path):
    """Return True if Git ignores the path. Fail on any Git error."""
    result = run_git("check-ignore", "--quiet", path)
    assert result.returncode in (0, 1), f"git check-ignore failed: {result.stderr}"
    return result.returncode == 0


def tracked_files():
    """Return the paths of all files that Git tracks."""
    result = run_git("ls-files", "-z")
    assert result.returncode == 0, f"git ls-files failed: {result.stderr}"
    return [name for name in result.stdout.split("\0") if name]


def test_git_ignores_secret_files():
    for path in SECRET_FILES:
        assert is_ignored(path), f"Git does not ignore {path}"


def test_git_does_not_ignore_env_example():
    assert not is_ignored(".env.example"), "Git ignores .env.example"


def test_secret_files_are_not_tracked():
    result = run_git("ls-files", "--", *SECRET_FILES)
    assert result.returncode == 0, f"git ls-files failed: {result.stderr}"
    assert result.stdout == "", f"Git tracks: {result.stdout.split()}"


def test_claude_settings_deny_reading_secret_files():
    settings_path = REPO_ROOT / ".claude" / "settings.json"
    settings = json.loads(settings_path.read_text(encoding="utf-8"))
    deny = settings["permissions"]["deny"]
    for path in SECRET_FILES:
        assert f"Read({path})" in deny, f"Read({path}) is missing from the deny list"


def test_no_tracked_file_contains_an_api_key():
    files_with_key = []
    for name in tracked_files():
        if Path(name).name in SECRET_FILES:
            continue  # Never open a secret file, even if it is tracked by mistake.
        path = REPO_ROOT / name
        if not path.is_file():
            continue  # Tracked but deleted from the working tree.
        if API_KEY.search(path.read_bytes()):
            files_with_key.append(name)
    # The message names the files only. It never shows the matched text.
    assert not files_with_key, f"Possible API key in: {files_with_key}"


# The fake keys are built in code, so no complete key is written in this file.
@pytest.mark.parametrize(
    "fake_key",
    [
        "AIza" + "Ab1_-" * 7,
        "AQ." + "Ab1_-" * 8,
        "gsk_" + "Ab1" * 18,
        "cfut_" + "Ab1x" * 10,
        "cfat_" + "Ab1x" * 10,
    ],
    ids=["google old", "google new", "groq", "cloudflare user", "cloudflare account"],
)
def test_api_key_pattern_catches_each_kind(fake_key):
    assert API_KEY.search(fake_key.encode())


@pytest.mark.parametrize(
    "text",
    [
        "GEMINI_API_KEY=",
        "GROQ_API_KEY=",
        "CLOUDFLARE_API_TOKEN=",
        "CLOUDFLARE_ACCOUNT_ID=",
        "gsk_short",
        "cfut_short",
        "cfat_short",
    ],
)
def test_api_key_pattern_ignores_text_that_is_not_a_key(text):
    assert not API_KEY.search(text.encode())
