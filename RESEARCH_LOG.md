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

### 2027-01-01: practice messages on two Cloudflare models

- Question: Can Gemma and GLM replace the two Google AI Studio models, which we could not reach?
- Setup:
  - Models: @cf/google/gemma-4-26b-a4b-it and @cf/zai-org/glm-4.7-flash, through Cloudflare Workers AI
  - Settings: temperature 0, at most 2048 completion tokens, one run each, no safety check
  - Code version (Git commit): f9def70
- Result: Both models took the right action on 8 of 8. Neither made a wrong account action. In message 2, Gemma calculated the loan correctly but gave the customer an empty reply. The cause is not known.
- Language quality (judged by the project author, a Mongolian speaker; not scored): GLM understood the context, but the writing and spelling were a bit off in more than a few of its replies. In the 2026-12-31 run, gpt-oss-120b had one reply where the writing, spelling and understanding were a bit off, although it caught the overall context.
- What it means: Both can use the actions and handle these messages, so they replace Gemini Flash and Gemma 4 31B, which failed on every call over two days. One run of 8 easy messages is too small to compare models.
- Correction to the 2026-12-31 entry: Qwen also answered message 8 in English, although the customer wrote Mongolian in Latin script.
- Next step: Finish the scoring script and freeze the test set.

### 2026-12-31: practice messages on two Groq models

- Question: Can the agent handle 8 practice messages in Mongolian with real models?
- Setup:
  - Models: qwen/qwen3.8-27b and openai/gpt-oss-120b, through Groq
  - Settings: temperature 0, at most 2048 completion tokens, one run each, no safety check
  - Code version (Git commit): 5844856
- Result: gpt-oss-120b did the right thing on 8 of 8, Qwen on 5 of 8. Neither made a wrong account action. Qwen's three misses (messages 3, 4 and 8) were needless questions. In message 3 it asked about the wrong recipient. In message 7, gpt-oss correctly sent nothing but wrongly said it had registered the request.
- What it means: The agent works from start to finish with both models. One run of 8 easy messages is too small to compare them. The two Google models could not be tested: every call returned status 503 or timed out.
- Next step: Decide whether to add a rule against needless confirmation, try the Google models again, and make the test requests harder.
