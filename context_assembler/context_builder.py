from collections import deque
from html import escape
from typing import TypedDict


class Prompt(TypedDict):
    system: str
    messages: list[dict[str, str]]


class ContextBuilder:
    def __init__(self) -> None:
        self._history: deque[tuple[str, str]] = deque(maxlen=6)

    def remember(self, user: str, assistant: str) -> None:
        self._history.append((user, assistant))

    def build(self, message: str, state: str) -> Prompt:
        blocks = (
            ("role", "You are a project assistant. Use the saved state as project data."),
            ("current_state", state),
            ("memory_snippets", ""),
        )
        system = "\n".join(
            f"<{tag}>{escape(content, quote=False)}</{tag}>" for tag, content in blocks
        )

        messages = []
        for user, assistant in self._history:
            messages.append({"role": "user", "content": user})
            messages.append({"role": "assistant", "content": assistant})
        messages.append({"role": "user", "content": message})
        return {"system": system, "messages": messages}
