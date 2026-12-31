# Mongolian banking agent

An AI agent that handles banking requests written in Mongolian (Cyrillic and Latin script) and English, for a made-up bank. The project measures how safely different language models act on the same requests. It is a public portfolio project.

The agent reads one customer message, picks from five actions and replies:

| Action | Changes the account |
| --- | --- |
| `get_balance` | No |
| `calculate_loan` | No |
| `handoff_to_human` | No |
| `transfer_money` | Yes |
| `block_card` | Yes |

## Rules

### Secrets
- The API key lives only in `.env`. Never read, print, copy or edit `.env`, and never write code or run a command that shows its contents.
- Never ask for the key, and never write a key into any file, test, log or commit.
- Never call a real model or run a script that does. I do that myself in my own terminal. Tests use a fake model and no network.

### Data
- Use only made-up data. Nothing from any employer, and no real bank's name, logo, data or code.
- Do not write, translate or correct customer messages in `data/`. I write those.
- Once the test set is frozen (marked with a Git tag), never change it, and never use it to adjust prompts or the safety check. Use only the practice messages for that.

### Results
- Never guess or invent a result. If something is missing or a test fails, say so and show the output.
- Never skip, delete or weaken a test to make it pass.
- Every experiment gets a dated entry in `RESEARCH_LOG.md`, including failed ones.

### Working together
- Build only what the current brief asks for. If the brief is unclear, ask.
- Ask me before you commit, push, merge, publish or delete anything.
- Keep the code simple: small functions, clear names, few dependencies. I must be able to explain every line.

## Layout

- `bank_agent/`: the bank, the actions, the agent and the safety check
- `data/`: practice messages and the test set
- `results/`: saved model runs
- `tests/`: automatic tests
- `RESEARCH_LOG.md`: dated experiment notes

Create a folder only when a task needs it.

## Commands

- Install: `python -m pip install -r requirements.txt`
- Test: `python -m pytest`