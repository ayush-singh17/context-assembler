import json
from html import escape
from pathlib import Path

from .context_builder import Prompt


def log_prompt(path: Path, prompt: Prompt) -> None:
    entry = prompt.copy()
    entry.pop("schema", None)
    with path.open("a", encoding="utf-8") as log:
        log.write(json.dumps(entry) + "\n")


def write_inspection(path: Path, prompt: Prompt) -> None:
    messages = "\n".join(
        f'<message role="{m["role"]}">{escape(m["content"], quote=False)}</message>'
        for m in prompt["messages"]
    )
    xml = (
        f'<prompt>\n<system>{prompt["system"]}</system>\n'
        f"<messages>\n{messages}\n</messages>\n</prompt>\n"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(xml, encoding="utf-8", newline="")
