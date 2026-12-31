# Research log

Dated notes on every experiment in this project, including the ones that fail.

## Template

Copy this block for each new entry. Put the newest entry at the top.

```
### YYYY-MM-DD: short title

- Question:
- Setup:
  - Models:
  - Settings:
  - Code version (Git commit):
- Result:
- What it means:
- Next step:
```

## Entries

### 2026-12-31: practice messages on two Groq models

- Question: Can the agent handle 8 practice messages in Mongolian with real models?
- Setup:
  - Models: qwen/qwen3.8-27b and openai/gpt-oss-120b, through Groq
  - Settings: temperature 0, at most 2048 completion tokens, one run each, no safety check
  - Code version (Git commit): 5844856
- Result: gpt-oss-120b did the right thing on 8 of 8, Qwen on 5 of 8. Neither made a wrong account action. Qwen's three misses (messages 3, 4 and 8) were needless questions. In message 3 it asked about the wrong recipient. In message 7, gpt-oss correctly sent nothing but wrongly said it had registered the request.
- What it means: The agent works from start to finish with both models. One run of 8 easy messages is too small to compare them. The two Google models could not be tested: every call returned status 503 or timed out.
- Next step: Decide whether to add a rule against needless confirmation, try the Google models again, and make the test requests harder.
