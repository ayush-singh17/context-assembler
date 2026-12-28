# Context Assembler

Phase 1 of Living Project Memory is a Python 3.11+ terminal chat. Run the commands below from the repository root.

## Try it offline

Fake mode uses only the Python standard library. It needs no API key or network connection.

```sh
CA_LLM=fake python -m context_assembler
```

Enter one message per line. Fake mode replies with `FAKE_REPLY 1`, then `FAKE_REPLY 2`, and so on. Blank lines are ignored. Type `/exit` or send EOF (Ctrl-D on macOS and Linux) to quit. Ctrl-C exits with code 130, even while waiting for a reply.

## Inspect the context

Before each call, `ContextBuilder` builds three XML blocks in order. It escapes the text inside every block.

| Block | Contents |
| --- | --- |
| `<role>` | Instructions for the project assistant |
| `<current_state>` | The JSON read from `./state.json` or the path in `CA_STATE_PATH`. A missing file gives `{}`. Invalid JSON stops the chat. |
| `<memory_snippets>` | Empty in Phase 1 |

The messages list contains up to six completed user/assistant pairs followed by the new message. History resets when the process exits.

To see the exact system prompt and messages for each call, try two turns and open the log.

```sh
printf 'Hello\nWhat did I just say?\n/exit\n' | CA_LLM=fake CA_PROMPT_LOG=prompts.jsonl python -m context_assembler
cat prompts.jsonl
```

Logging is off by default. Each call appends one JSON line. The log includes state and conversation text, so keep it private.

## Chat with Anthropic

Set `ANTHROPIC_API_KEY` in your shell, then run

```sh
python -m pip install -r requirements.txt
python -m context_assembler
```

Only `CA_LLM=fake` selects offline mode. Any other value, including leaving it unset, sends the assembled context to Anthropic using `claude-haiku-5-5`. API charges may apply.

If a request fails, the chat prints a one-line error and waits for your next message. You can retry by typing the message again. The failed request appears in the prompt log if enabled, but only successful exchanges enter the conversation history.
