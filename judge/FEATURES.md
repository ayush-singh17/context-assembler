# Feature map (Phase 1)

| Feature | What the user does | What the user sees |
|---|---|---|
| Chat | Runs `python -m context_assembler`, types a message | A reply, then the prompt again |
| Short memory | Keeps chatting | The assistant recalls the last 6 exchanges, not older ones |
| Saved state | Edits `state.json`, restarts | The assistant knows what is in it |
| Quit | Types `/exit` or presses Ctrl-D | The program closes quietly |
| Blank input | Presses Enter on an empty line | Nothing is sent |
| Setup mistakes | Has no API key or a broken `state.json` | A one-line explanation, no crash dump |

## Phase 2

| Feature | What the user does | What the user sees |
|---|---|---|
| Automatic memory | Mentions a task, preference, decision or fact | It is in `state.json` afterwards, with no command |
| Change of mind | States a new choice | Only the new one is kept |
| Forgetting | Says to drop a task or fact | It is removed |
| Restart | Quits and reopens | Saved memory is still known |
| Undo | Copies `state.json.bak` over `state.json` | The previous state is back |

## Phase 3

| Feature | What the user does | What the user sees |
|---|---|---|
| Notes | Puts `.md` files in `notes/` | The assistant knows their names and first lines |
| Look-up | Asks something a note answers | It reads that note and answers |
| Tidy tasks | Adds the same task twice, with or without a period | One entry |

## Phase 4

| Feature | What the user does | What the user sees |
|---|---|---|
| Budgets | Chats with lots of memory, notes or history | Replies keep working; low-priority content is left out |
| Long message | Pastes something huge | A one-line "too long" message |
| Inspect | Types `/inspect` | Token counts, and the exact prompt in `last_prompt.xml` |
