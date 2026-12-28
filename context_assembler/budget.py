import json
from collections import deque
from collections.abc import Iterable, Iterator
from html import escape


ROLE_LIMIT = 500
STATE_LIMIT = 600
INDEX_LIMIT = 400
NOTE_LIMIT = 1500
NOTE_CHARACTERS = 4000
HISTORY_LIMIT = 1000
MAX_PAIRS = 6
TRUNCATED = "\n[truncated]"


def tokens(text: str) -> int:
    return (len(text.encode("utf-8")) + 3) // 4


def escaped_tokens(text: str) -> int:
    return tokens(escape(text, quote=False))


def _state_views(state: dict) -> Iterator[dict]:
    priority = ("decisions", "tasks", "preferences", "facts")
    view = {}
    for key in priority:
        expected = list if key == "tasks" else dict
        if isinstance(state.get(key), expected):
            view[key] = expected()
    yield view

    for key in priority:
        if key not in view:
            continue
        if key == "tasks":
            for task in reversed(state[key]):
                view[key].insert(0, task)
                yield view
        else:
            for name, value in reversed(state[key].items()):
                view[key] = {name: value, **view[key]}
                yield view

    for key in reversed(state):
        if key not in view:
            view[key] = state[key]
            yield view


def trim_state(text: str) -> str:
    if escaped_tokens(text) <= STATE_LIMIT:
        return text
    state = json.loads(text)
    if not isinstance(state, dict):
        return "{}"
    result = "{}"
    for view in _state_views(state):
        try:
            candidate = json.dumps(view, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        except ValueError:
            break
        candidate = candidate.encode("utf-8", "backslashreplace").decode("utf-8")
        if escaped_tokens(candidate) > STATE_LIMIT:
            break
        result = candidate
    return result


def trim_index(notes: dict[str, str]) -> tuple[str, tuple[str, ...]]:
    lines = []
    names = []
    for name, summary in notes.items():
        line = f"{name}: {summary}"
        if escaped_tokens("\n".join([*lines, line])) > INDEX_LIMIT:
            break
        lines.append(line)
        names.append(name)

    while len(names) < len(notes):
        marker = f"{len(notes) - len(names)} more notes not listed"
        if escaped_tokens("\n".join([*lines, marker])) <= INDEX_LIMIT:
            lines.append(marker)
            break
        names.pop()
        lines.pop()
    return "\n".join(lines), tuple(names)


def trim_note(text: str) -> str:
    if len(text) <= NOTE_CHARACTERS and escaped_tokens(text) <= NOTE_LIMIT:
        return text
    end = min(len(text), NOTE_CHARACTERS - len(TRUNCATED))
    start = 0
    while start < end:
        middle = (start + end + 1) // 2
        if escaped_tokens(text[:middle] + TRUNCATED) <= NOTE_LIMIT:
            start = middle
        else:
            end = middle - 1
    return text[:start] + TRUNCATED


def message_cost(message: str) -> int:
    cost = escaped_tokens(message)
    if cost > HISTORY_LIMIT:
        raise ValueError(f"Message too long. Limit is {HISTORY_LIMIT} tokens.")
    return cost


def trim_history(
    pairs: Iterable[tuple[str, str]], message: str
) -> list[tuple[str, str]]:
    remaining = HISTORY_LIMIT - message_cost(message)
    kept = []
    for user, answer in reversed(deque(pairs, maxlen=MAX_PAIRS)):
        cost = escaped_tokens(user) + escaped_tokens(answer)
        if cost > remaining:
            break
        kept.append((user, answer))
        remaining -= cost
    return kept[::-1]
