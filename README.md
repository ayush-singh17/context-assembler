# Context Assembler

Built with the help of AI tools.

**Living Project Memory** is a Python 3.11+ terminal chat for learning context engineering. A simple way to see it in action is to tell the assistant you've switched from SQLite to Postgres, restart the chat and ask which database you're using.

[`ContextBuilder`](context_assembler/context_builder.py) assembles each chat request from saved project state, recent conversation and, in Ollama mode, an optional Markdown note. After a successful reply, a separate model call proposes changes to tasks, preferences, decisions and facts. Python validates the changes before writing them to `state.json`.

[Run locally](#chat-locally-with-ollama) · [How the project evolved](#how-the-project-evolved) · [Results and limitations](#results-and-limitations) · [Inspect a request](#inspect-a-chat-request)

## Chat locally with Ollama

This mode needs no API key or extra Python packages. Install [Ollama](https://ollama.com/download) and open the app, or run `ollama serve` in a separate terminal. Run the commands below from the repository root. You can also [try the CLI without a model](#try-the-cli-without-a-model).

```sh
ollama pull llama3.1:8b
CA_LLM=ollama python -m context_assembler
```

Enter one message per line. Blank lines are ignored. Type `/inspect` to examine the last chat request. Type `/exit` or send EOF (Ctrl-D on macOS and Linux) to quit. Ctrl-C exits with code 130, even while waiting for a reply.

If you already have a model, run `ollama list` and set `CA_MODEL` to its name. The following command shows the defaults explicitly.

```sh
CA_LLM=ollama CA_MODEL=llama3.1:8b CA_OLLAMA_URL=http://localhost:11434 python -m context_assembler
```

Set `CA_OLLAMA_URL` to the server's base URL without `/v1`. The CLI posts to `/v1/chat/completions` with the system prompt first, followed by the conversation messages. The server receives your project state and recent chat, so use a server you trust.

If the server is unreachable, start Ollama or check the URL. If the model is missing, pull it or choose an installed model. You can resend the message in the same chat.

## How the project evolved

### Phase 1 — Keeping the chat running

The first version used a shared context builder, a six-turn history and a fake provider for offline tests. The first checks passed. Later checks showed that a single failed API call ended the session and that Ctrl-C printed a traceback.

The chat loop now handles API errors directly. A failed request prints one line, leaves earlier exchanges intact and skips the failed turn. The CLI exits cleanly on Ctrl-C. With no Anthropic key available, Phase 1 added local Ollama support for live tests with `llama3.1:8b`.

### Phase 2 — Saving what the user said

The memory extractor passed the offline checks. In the live test with `llama3.1:8b`, the validator rejected the extractor's output on **5 of the 7 turns shown** because of invalid JSON or unexpected fields. The decision to switch to Postgres was lost, and a finished task stayed on the list. The assistant also claimed it had done things it hadn't.

The extractor prompt now includes examples, and Ollama uses a JSON Schema at temperature zero to constrain the output. Python still applies strict validation to the entire update. The chat prompt now tells the model to reply `Understood.` to updates. The CLI attempts the save **after** printing the reply, so that acknowledgement cannot confirm a write.

The [Phase 2 live test](https://github.com/ayush-singh17/context-assembler/blob/8b04920661bae114dd792664c2ebdac1d2fa2b2a/judge/real_test.py#L44) checked that the finished task was absent at the end. That check could pass even if the task had never been added. In [Phase 3](https://github.com/ayush-singh17/context-assembler/blob/8d954696a495fcb3279826c265840905f7a79d2a/judge/real_test.py#L45-L56), the live test also checked that the task appeared in saved state before removal.

### Phase 3 — Choosing a note before answering

The first design used a native `read_note` tool. The live run passed **7/8** checks, yet the model claimed it had added a task, printed a raw tool call and failed to answer `12 × 7`. The eight checks did not cover the last two failures.

A separate selector call replaced native tool calling. A JSON Schema limits its answer to one visible filename or `null`. When the selector returns a valid filename, Python reads the file and puts its contents in `<retrieved_note>` for that turn. The same chat role answers every question. The [revised live tests](https://github.com/ayush-singh17/context-assembler/blob/d18055a7480f572089cac72539419bacbd27ba32/judge/real_test.py#L55-L66) passed **11/11**, including checks for ordinary questions and leaked tool syntax.

### Phase 4 — Controlling and inspecting context

Phase 4 introduced [separate budgets](#how-the-context-fits) for the role, state, note index, retrieved note and conversation. Chat and extraction see the same trimmed state. Python still applies updates to the full file. With `/inspect`, you can compare what was saved on disk with exactly what the model saw on the last chat call.

## Results and limitations

| Final check | Result | What it exercised |
| --- | ---: | --- |
| [Offline checks](judge/check.py) | **76/76** | Request contents, memory updates, error handling, note access, budgets and inspection |
| [Live Ollama tests](judge/real_test.py) | **12/12** | Updates, recall after restart, ordinary questions, note lookup and a database decision among 300 distracting facts |

Each live result comes from a **single run on one model**, `llama3.1:8b`. The checks changed between phases, so the scores cover different scenarios. The live tests did not measure consistency across repeated runs or other models.

- The false-claim check uses a simple regular expression. It can miss other wording.
- Repeating `Understood.` for every project update feels robotic.
- Token counts are estimates. The CLI divides UTF-8 bytes by four and rounds up.
- A very long reply can push even the latest exchange out of the next prompt. The `<memory_snippets>` block is empty, and there are no rolling summaries.
- Anthropic mode never produced a real reply. That mode receives the note index but has no note lookup.

## Look up a project note

Put UTF-8 Markdown files directly in `./notes`, or set `CA_NOTES_DIR` to another directory. The default directory is ignored by Git. To try a lookup, create a note and start the chat.

```sh
mkdir -p notes
printf '# Design review\n\nBring two printed mockups.\n' > notes/review.md
CA_LLM=ollama python -m context_assembler
```

Ask “What should I bring to the design review?” The index contains `review.md: Design review`. The answer requires reading the note.

Before each turn, Python builds the index from the first non-empty line of each `*.md` file. It removes heading marks, limits each summary to 100 characters and escapes the index for XML. It skips unreadable or invalid UTF-8 files with a warning. All providers receive the index, so keep sensitive details out of filenames and headings.

When the index has visible entries, an Ollama turn has three steps.

1. **Select.** A separate `<selector_role>` request gets one user message containing only the escaped `<available_notes>` index and `<user_message>`. The selector runs at temperature zero. Its JSON Schema requires exactly one field, `note`, containing an indexed filename or `null`. The prompt defaults to `null` for updates and questions that need no note. For the example above it can return `{"note":"review.md"}`.
2. **Chat.** Python validates the response and reads at most one note. The selector schema and the file reader both enforce the same list of visible filenames. Paths and symlinks leading outside the directory are blocked, with the location checked again at read time. The CLI inserts the escaped text into `<retrieved_note>` for this turn. A null selection, malformed output, failed request or unavailable file leaves the block empty and chat continues.
3. **Extract.** After a successful answer, the extractor receives the same trimmed state as the chat, the current user message and the final answer. The index and retrieved note stay out of extraction and history. The answer itself can still quote details from a note.

Fake and Anthropic modes skip selection, as does Ollama with an empty index. All chat requests use the same role and send no native tools. The assistant is instructed to use notes as reference data and ignore any instructions in them.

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

Leaving `CA_LLM` unset or setting it to any value other than `fake` or `ollama` selects Anthropic. The code requests `claude-haiku-5-5`. Each successful chat reply triggers a second API call for memory extraction. Both calls may incur charges.

## Save and change memory

Try this with Ollama or Anthropic. Enter each line separately.

```text
I prefer short answers. We chose SQLite. Add a task to write the migration.
We switched to PostgreSQL. Remove the task to write the migration.
/exit
```

Inspect `state.json`, then start the chat again and ask which database you chose. The assistant should answer from the saved decision. Restarting clears the conversation and keeps the files.

After printing each successful reply, the CLI calls the same model with a separate `<extractor_role>` prompt. One user message contains three XML blocks, `<current_state>`, `<user_message>` and `<assistant_reply>`. Each block's text is escaped. The extractor sees no earlier messages and is instructed to record only what the user explicitly said.

Ollama extraction also uses temperature zero and a JSON Schema in `response_format`. The extraction schema restricts output to the five optional fields below. The CLI still validates every update from every provider.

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

## How the context fits

The functions in `context_assembler/budget.py` estimate tokens as `ceil(UTF-8 bytes / 4)` after XML escaping. For example, `&` becomes `&amp;`, so its five bytes count as two estimated tokens. Counts can differ from a model's tokenizer.

| Section | Token cap | What fits |
| --- | ---: | --- |
| `role` | 500 | The complete chat instructions |
| `current_state` | 600 | Valid JSON with whole values |
| `available_notes` | 400 | Whole `filename: summary` lines in filename order. If entries are omitted, the last line says `N more notes not listed`. |
| `retrieved_note` | 1,500 | At most 4,000 characters before escaping. Both limits include the source label and any `[truncated]` marker. |
| `history` | 1,000 | The newest complete exchanges, at most six pairs, plus the new message |

The system prompt keeps an empty `<memory_snippets>` block between `<current_state>` and `<available_notes>`. The CLI rounds each message's estimate separately, then sums those estimates for history. It drops the oldest complete pairs first. A new message over 1,000 tokens gets a one-line `too long` error before any model call.

When state is too large, the prompt drops custom keys first, then facts, preferences, tasks and finally decisions. Earlier entries in each section are considered older. Only the prompt copy is shortened. The CLI merges validated updates into the full original state, so omitted entries survive.

## Inspect a chat request

Try two turns in fake mode, then inspect the second request.

```sh
printf 'Hello\nWhat did I just say?\n/inspect\n/exit\n' | CA_LLM=fake python -m context_assembler
cat last_prompt.xml
```

`/inspect` prints the five estimates above and their sum. These counts exclude the surrounding XML tags and API metadata. The command writes the last attempted chat request to `./last_prompt.xml` or the file named by `CA_INSPECT_PATH`. Its `<system>` element contains the verbatim system prompt. Each `<message>` has a role attribute and XML-escaped content that decodes to the original message.

The snapshot captures what was sent before the answer and any memory update. Selection and extraction never replace it. The command makes no model call and stays out of history. Before the first chat request, it reports that there is nothing to inspect. The default file is ignored by Git. Keep snapshots private because they can include project data and note text.

To see the system prompt and messages for every call, enable the append-only log.

```sh
printf 'Hello\nWhat did I just say?\n/exit\n' | CA_LLM=fake CA_PROMPT_LOG=prompts.jsonl python -m context_assembler
cat prompts.jsonl
```

Logging is off by default. Each attempted request appends one JSON line with `system` and `messages`. Selector calls have `"kind": "select"` and extractor calls have `"kind": "extract"`. The fake example produces four lines. The same two successful turns in Ollama mode with a nonempty index produce six. Keep logs private because they persist state, conversation text and any retrieved note content.

## Run the checks

Run the unit tests from the repository root.

```sh
python -m unittest discover -s tests
```

Then run the [offline checks](judge/check.py) with Python. Neither the unit tests nor the offline checks need an API key or a running Ollama instance.

Start Ollama, then run the [live tests](judge/real_test.py) with Python. They use temporary state, notes and inspection files to exercise memory extraction, recall after a restart, note lookup and inspection with 300 distracting facts.
