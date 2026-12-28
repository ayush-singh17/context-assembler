You are the coder for this repo. Another AI judges your work. You do not grade yourself.

Build Phase 1: a Python 3.11+ CLI chat app with a ContextBuilder class.

Contract:
- `python -m context_assembler` from the repo root. Package folder: `context_assembler/`.
- One line of input is one message. `/exit` or end of input quits with code 0. Blank lines are ignored.
- The system prompt has <role>, <current_state>, <memory_snippets>, once each, in that order. memory_snippets may be empty in this phase.
- <current_state> comes from the JSON file at env CA_STATE_PATH (default ./state.json). A missing file is fine. A broken file exits non-zero with a message naming state.json.
- Escape file content so it cannot open or close XML tags.
- Send history as a messages list: the last 6 user/assistant pairs plus the new message.
- env CA_LLM=fake: no network and no key; the Nth reply is exactly `FAKE_REPLY N`. Any other value uses a real SDK (Anthropic or OpenAI) with the key from the matching *_API_KEY env var. A missing key exits non-zero with a message naming the variable.
- env CA_PROMPT_LOG=path: append one JSON line per LLM call, {"system": str, "messages": [{"role","content"}]}, exactly what was sent.
- Print no tracebacks for the errors above.
- No comments or docstrings in Python. No keys in the repo. Gitignore .env and state.json. README.md shows the run command.

Rules:
- Never edit anything in judge/.
- Do not say "done" until you have run `python judge/check.py` and every line says PASS. Paste the full output. If you cannot run code, say so instead.
- Fake mode must go through the same ContextBuilder and history code as real mode.
- Work on branch phase-1. No force pushes, no merging to main.
