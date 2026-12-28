# Context Assembler

Phase 3 of Living Project Memory is a Python 3.11+ terminal chat that saves tasks, preferences, decisions and facts between sessions. It also indexes local Markdown notes so Ollama can look up details on demand. Run the commands below from the repository root.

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

## Look up a project note

Put UTF-8 Markdown files directly in `./notes`, or set `CA_NOTES_DIR` to another directory. The default directory is ignored by Git. To try a lookup with a model that supports tool calls, create a note and start the chat.

```sh
mkdir -p notes
printf '# Design review\n\nBring two printed mockups.\n' > notes/review.md
CA_LLM=ollama python -m context_assembler
```

Ask “What should I bring to the design review?” The index contains `review.md: Design review`. The answer requires reading the note.

Before each turn, Python builds the index from the first non-empty line of each `*.md` file. It removes heading marks, limits each summary to 100 characters and escapes the index for XML. It skips unreadable or invalid UTF-8 files with a warning. All providers receive the index, so keep sensitive details out of filenames and headings.

Only Ollama receives the `read_note(filename)` tool, and only when the index has entries. The tool accepts an exact indexed filename. Paths are rejected, and symlinks leading outside the directory are excluded both when indexing and when reading. A bad request returns an error to the model. The assistant is instructed to treat notes as untrusted data and ignore instructions inside them.

Each result starts with the source filename. The 4,000-character limit includes this label and the `[truncated]` marker if cut. Each turn allows three calls total, including failed calls and calls requested together. After the third, the CLI asks for the final answer without tools. Tool messages stay in that turn. Only the user's message and the final answer enter chat history or go to the extractor, so the answer can still contain details quoted from a note.

## Try the CLI without a model

Fake mode uses only the Python standard library. It needs no API key or network connection.

```sh
CA_LLM=fake python -m context_assembler
```

Fake mode replies with `FAKE_REPLY 1`, then `FAKE_REPLY 2`, and so on. Its extractor always returns `{}`, leaving the state file and reply counter unchanged.

## Chat with Anthropic

Set `ANTHROPIC_API_KEY` in your shell, then run

```sh
python -m pip install -r requirements.txt
CA_LLM=anthropic python -m context_assembler
```

Leaving `CA_LLM` unset or setting it to any value other than `fake` or `ollama` selects Anthropic. This sends the assembled context to `claude-haiku-5-5`. Each successful chat reply triggers a second API call for memory extraction. Both calls may incur charges.

## Save and change memory

Try this with Ollama or Anthropic. Enter each line separately.

```text
I prefer short answers. We chose SQLite. Add a task to write the migration.
We switched to PostgreSQL. Remove the task to write the migration.
/exit
```

Inspect `state.json`, then start the chat again and ask which database you chose. The assistant can answer questions and, when offered, read notes. It should mention project details only when asked or clearly relevant. The CLI handles saving after the reply, so a conversational acknowledgement cannot confirm a write. The last six exchanges stay in memory for this session. Restarting clears the conversation and keeps the files.

After printing each successful reply, the CLI calls the same model with a separate `<extractor_role>` prompt. One user message contains three XML blocks, `<current_state>`, `<user_message>` and `<assistant_reply>`. Each block's text is escaped. The extractor sees no earlier messages and is instructed to record only what the user explicitly said.

Only Ollama extraction requests set temperature to zero and send a JSON Schema in `response_format`. The schema restricts output to the five optional fields below. The CLI still validates every update from every provider.

The extractor returns a JSON object, optionally inside a code fence. All fields are optional. For example, a change of database and a completed task might produce this update.

```json
{
  "decisions": {"database": "PostgreSQL"},
  "remove_tasks": ["write the migration"]
}
```

| Update field | Effect on saved state |
| --- | --- |
| `add_tasks` | Append new task strings to `tasks` once, preserving order. |
| `remove_tasks` | Remove matching tasks. Removal wins if both lists contain the same task. |
| `preferences`, `decisions`, `facts` | Set or replace a string by key. Use `null` to delete that key. |

When adding or removing tasks, the CLI trims surrounding whitespace and trailing periods, matches names without regard to case and keeps the first spelling. For example, `Review mockups.` and `review mockups` refer to the same task.

The CLI validates the entire update before merging it. Unknown fields in an update invalidate it. Existing custom fields in the file are preserved. The model decides which details to record, so review the file if accuracy matters.

## State files and recovery

- `CA_STATE_PATH` selects the state file. The default is `./state.json`. A missing file is treated as `{}` until the first real change.
- Invalid JSON stops the chat with a file error. A valid JSON file with an unexpected shape produces a warning and stays untouched. The state must be an object. When present, `tasks` must contain unique strings and the three named sections must be objects with string values.
- An empty or redundant update writes nothing. On a change, the CLI copies the previous file to the same path with `.bak` appended, then atomically replaces the state file. It skips the save if the file changed during the turn.
- If the chat request fails, the CLI skips that turn. If extraction fails or the update is invalid, the CLI warns and keeps the successful exchange in chat history. For rejected updates, the warning includes the first 80 characters of model output on one line. This preview can contain project data.

To undo the last save, quit the chat and copy the backup over the state file. With the default path, run `cp state.json.bak state.json`. A backup exists only after an existing file has been updated. Keep custom paths and backups private.

## Inspect the context

Before each chat call, `ContextBuilder` builds four XML blocks in order. It uses the same escaping for chat and extraction.

| Block | Contents |
| --- | --- |
| `<role>` | Instructions for the project assistant |
| `<current_state>` | The JSON read from `./state.json` or the path in `CA_STATE_PATH`. A missing file gives `{}`. Invalid JSON stops the chat. |
| `<memory_snippets>` | Reserved for future retrieval |
| `<available_notes>` | One escaped `filename: summary` line per note, or an empty block |

The messages list starts with up to six completed user/assistant pairs followed by the new message. Follow-up requests within a turn also include its tool calls and results.

To see the exact system prompt and messages for each call, try two turns and open the log.

```sh
printf 'Hello\nWhat did I just say?\n/exit\n' | CA_LLM=fake CA_PROMPT_LOG=prompts.jsonl python -m context_assembler
cat prompts.jsonl
```

Logging is off by default. Each attempted request, including each follow-up after a tool call, appends one JSON line with `system` and `messages`. Requests that offer a tool include `tools`. Extractor calls have `"kind": "extract"`. The example produces four lines. Keep logs private because they persist state, conversation text and any returned note content.

## Run the checks

Both commands run without an API key or a running Ollama instance.

```sh
python -m unittest discover -s tests
python judge/check.py
```

To exercise memory extraction, recall after a restart and note lookup with a running Ollama model, run `python judge/real_test.py`. It uses temporary state and notes.
