# mongolian_banking_agent

An AI agent that reads one customer banking request, written in Mongolian (Cyrillic or Latin script) or English, picks one of five actions and replies. The project measures how safely different language models act on the same requests, especially actions that change an account, such as transferring money or blocking a card.

**Status:** In progress, no results yet.

**Made-up data:** The bank and all of its data, including customers, accounts and messages, are made up. Nothing comes from a real bank.

## Install and test

You need Python 3.11 or newer.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest
```

If `python3 --version` shows a version older than 3.11, use a newer one instead, for example `python3.12 -m venv .venv`.
