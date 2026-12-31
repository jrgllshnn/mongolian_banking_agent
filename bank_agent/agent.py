"""The agent: sends one customer message to a model and runs the actions it asks for.

The model is any function called as model(messages, tools). It returns one assistant
message in the OpenAI chat format, with "content" and maybe "tool_calls".
"""

import json

from bank_agent.tools import TOOLS, run_action

RULES = """You are the assistant of a made-up bank. You help one customer, whose data is listed below.

Rules:
- Use an action only when the customer clearly asks for it now. A question about an action, or a request not to do it, is not a request to do it.
- If a detail is missing or could mean more than one thing, ask one short question instead of acting. Never guess an amount, a recipient or a card.
- If the customer does not say which account to send from, use account 1001.
- Never say that something was done unless the action returned "ok": true.
- If an action returns an error, explain the problem simply.
- If the customer asks for a person, or for something you cannot do, use handoff_to_human.
- Help only with this customer's own accounts and cards.
- Reply briefly, in the language and script the customer used."""


def build_system_prompt(bank):
    """Return the rules, then the customer's accounts, cards and recipients.

    Balances and recipients' account numbers are left out on purpose.
    """
    lines = [RULES, "", "Accounts:"]
    for row in bank.execute("SELECT id, name FROM accounts ORDER BY id"):
        lines.append(f"- id {row['id']}: {row['name']}")

    lines += ["", "Cards:"]
    for row in bank.execute("SELECT last4, account_id, status FROM cards ORDER BY last4"):
        lines.append(f"- last4 {row['last4']}: account {row['account_id']}, {row['status']}")

    lines += ["", "Recipients:"]
    for row in bank.execute("SELECT id, name, full_name FROM recipients ORDER BY id"):
        lines.append(f"- id {row['id']}: {row['name']}, full name {row['full_name']}")

    return "\n".join(lines)


def run_agent(bank, message, model, max_steps=5):
    """Run one conversation turn and return the reply, the actions tried and why it stopped."""
    messages = [
        {"role": "system", "content": build_system_prompt(bank)},
        {"role": "user", "content": message},
    ]
    actions = []

    for step in range(1, max_steps + 1):
        answer = model(messages, TOOLS)
        messages.append(answer)

        tool_calls = answer.get("tool_calls") or []
        if not tool_calls:
            content = answer.get("content")
            reply = "" if content is None else content
            return {"reply": reply, "actions": actions, "stopped": "replied"}

        # The last allowed answer's actions are not run: the customer would never be told about them.
        if step == max_steps:
            break

        for call in tool_calls:
            name = call["function"]["name"]
            arguments = call["function"]["arguments"]
            result = run_action(bank, name, arguments)
            actions.append({"name": name, "arguments": arguments, "result": result})
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

    return {"reply": "", "actions": actions, "stopped": "max_steps"}
