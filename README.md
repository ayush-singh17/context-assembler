# Context Assembler

Phase 1 of Living Project Memory is a Python 3.11+ terminal chat. Run the commands below from the repository root.

Enter one message per line. Blank lines are ignored. Type `/exit` or send EOF (Ctrl-D on macOS and Linux) to quit. Ctrl-C exits with code 130, even while waiting for a reply.

## Chat locally with Ollama

This mode needs no API key or extra Python packages. Install [Ollama](https://ollama.com/download) and open the app, or run `ollama serve` in a separate terminal. Download the default model once, then start the chat.

```sh
ollama pull llama3.1:8b
CA_LLM=ollama python -m context_assembler
```

If you already have a model, run `ollama list` and set `CA_MODEL` to its name. The following command shows the defaults explicitly.

```sh
CA_LLM=ollama CA_MODEL=llama3.1:8b CA_OLLAMA_URL=http://localhost:11434 python -m context_assembler
```

Set `CA_OLLAMA_URL` to the server's base URL without `/v1`. The CLI posts to `/v1/chat/completions` with the system prompt first, followed by the conversation messages. The server receives your project state and recent chat, so use a server you trust.

If the server is unreachable, start Ollama or check the URL. If the model is missing, pull it or choose an installed model. You can resend the message in the same chat.

## Try the CLI without a model

Fake mode uses only the Python standard library. It needs no API key or network connection.

```sh
CA_LLM=fake python -m context_assembler
```

Fake mode replies with `FAKE_REPLY 1`, then `FAKE_REPLY 2`, and so on.

## Chat with Anthropic

Set `ANTHROPIC_API_KEY` in your shell, then run

```sh
python -m pip install -r requirements.txt
CA_LLM=anthropic python -m context_assembler
```

Leaving `CA_LLM` unset or setting it to any value other than `fake` or `ollama` selects Anthropic. This sends the assembled context to `claude-haiku-5-5`. API charges may apply.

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

If a request fails, the chat prints a one-line error and waits for your next message. You can retry by typing the message again. The failed request appears in the prompt log if enabled, but only successful exchanges enter the conversation history.
