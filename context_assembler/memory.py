import json
import re


SECTIONS = ("preferences", "decisions", "facts")
TASK_FIELDS = ("add_tasks", "remove_tasks")
UPDATE_SCHEMA = {
    "type": "object",
    "properties": {
        **{
            name: {"type": "array", "items": {"type": "string"}}
            for name in TASK_FIELDS
        },
        **{
            name: {"type": "object", "additionalProperties": {"type": ["string", "null"]}}
            for name in SECTIONS
        },
    },
    "additionalProperties": False,
}


class RejectedUpdate(ValueError):
    def __init__(self, reason: str, output: str) -> None:
        super().__init__(reason)
        self.output = output


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key.")
        result[key] = value
    return result


def _task_list(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(task, str) for task in value)


def _validate_state(state: object) -> None:
    if not isinstance(state, dict):
        raise ValueError("state.json must contain an object.")
    tasks = state.get("tasks", [])
    if not _task_list(tasks) or len(set(tasks)) != len(tasks):
        raise ValueError("state.json tasks must be a list of unique strings.")
    for name in SECTIONS:
        section = state.get(name, {})
        if not isinstance(section, dict) or not all(
            isinstance(value, str) for value in section.values()
        ):
            raise ValueError(f"state.json {name} must be an object with string values.")


def parse_update(output: str) -> dict:
    text = output.strip()
    fence = re.fullmatch(r"```(?:json)?(.*)```", text, re.IGNORECASE | re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    try:
        update = json.loads(text, object_pairs_hook=_unique_object)
    except json.JSONDecodeError as error:
        raise ValueError("The extractor returned invalid JSON.") from error
    if not isinstance(update, dict) or not set(update).issubset(SECTIONS + TASK_FIELDS):
        raise ValueError("Expected a JSON object with only supported memory fields.")
    for name in TASK_FIELDS:
        if not _task_list(update.get(name, [])):
            raise ValueError(f"{name} must be a list of strings.")
    for name in SECTIONS:
        section = update.get(name, {})
        if not isinstance(section, dict) or not all(
            value is None or isinstance(value, str) for value in section.values()
        ):
            raise ValueError(f"{name} must be an object with string or null values.")
    return update


def merge_memory(state_text: str, output: str) -> dict | None:
    state = json.loads(state_text, object_pairs_hook=_unique_object)
    _validate_state(state)
    try:
        update = parse_update(output)
    except (ValueError, RecursionError) as error:
        raise RejectedUpdate(str(error), output) from error
    current = {"tasks": [], "preferences": {}, "decisions": {}, "facts": {}, **state}
    tasks = dict.fromkeys(current["tasks"])
    for task in update.get("add_tasks", []):
        tasks[task] = None
    for task in update.get("remove_tasks", []):
        tasks.pop(task, None)

    merged = {**current, "tasks": list(tasks)}
    for name in SECTIONS:
        section = current[name].copy()
        for key, value in update.get(name, {}).items():
            if value is None:
                section.pop(key, None)
            else:
                section[key] = value
        merged[name] = section

    return merged if merged != current else None
