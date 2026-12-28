# Feature map (Phase 1)

| Feature | What the user does | What the user sees |
|---|---|---|
| Chat | Runs `python -m context_assembler`, types a message | A reply, then the prompt again |
| Short memory | Keeps chatting | The assistant recalls the last 6 exchanges, not older ones |
| Saved state | Edits `state.json`, restarts | The assistant knows what is in it |
| Quit | Types `/exit` or presses Ctrl-D | The program closes quietly |
| Blank input | Presses Enter on an empty line | Nothing is sent |
| Setup mistakes | Has no API key or a broken `state.json` | A one-line explanation, no crash dump |
