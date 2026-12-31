"""Checks that the repository keeps the API key out of Git and away from Claude.

These tests never open .env or .env.local. They pass whether or not .env exists.
"""

import json
import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SECRET_FILES = [".env", ".env.local"]
OPENROUTER_KEY = re.compile(rb"sk-or-v1-[A-Za-z0-9]{20,}")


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


def test_no_tracked_file_contains_an_openrouter_key():
    files_with_key = []
    for name in tracked_files():
        if Path(name).name in SECRET_FILES:
            continue  # Never open a secret file, even if it is tracked by mistake.
        path = REPO_ROOT / name
        if not path.is_file():
            continue  # Tracked but deleted from the working tree.
        if OPENROUTER_KEY.search(path.read_bytes()):
            files_with_key.append(name)
    # The message names the files only. It never shows the matched text.
    assert not files_with_key, f"Possible OpenRouter key in: {files_with_key}"
