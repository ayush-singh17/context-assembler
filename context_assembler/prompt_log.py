import json
from pathlib import Path

from .context_builder import Prompt


def log_prompt(path: Path, prompt: Prompt) -> None:
    entry = prompt.copy()
    entry.pop("schema", None)
    with path.open("a", encoding="utf-8") as log:
        log.write(json.dumps(entry) + "\n")
