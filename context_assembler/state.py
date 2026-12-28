import json
from pathlib import Path


def _reject_constant(value: str) -> None:
    raise ValueError(f"{value} is not a JSON number")


def load_state(path: Path) -> str:
    try:
        content = path.read_text(encoding="utf-8")
        json.loads(content, parse_constant=_reject_constant)
    except FileNotFoundError:
        return "{}"
    except (OSError, ValueError, RecursionError) as error:
        label = str(path) if path.name == "state.json" else f"state.json ({path})"
        raise ValueError(f"Cannot load {label}: {error}") from error
    return content.strip()
