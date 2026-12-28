import json
from pathlib import Path

from .context_builder import Prompt


def log_prompt(path: Path, prompt: Prompt) -> None:
    with path.open("a", encoding="utf-8") as log:
        log.write(json.dumps(prompt) + "\n")
