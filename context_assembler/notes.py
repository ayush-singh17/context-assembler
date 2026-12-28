import json
import os
import re
import sys
from pathlib import Path
from typing import TextIO


SUMMARY_LIMIT = 100
NOTE_LIMIT = 4000
TRUNCATED = "\n[truncated]"


def _summary(stream: TextIO) -> str:
    for line in iter(lambda: stream.readline(8192), ""):
        if line.strip():
            title = line.strip().splitlines()[0].lstrip("#").strip()
            while stream.read(65536):
                pass
            return re.sub(r"\s+#+$", "", title)[:SUMMARY_LIMIT]
    return ""


class NoteIndex:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self._root = directory
        self._names: set[str] = set()
        self._warned: set[str] = set()

    def _warn(self, name: str) -> None:
        if name not in self._warned:
            print(f"Warning — skipping unreadable or non-UTF-8 note {name!r}.", file=sys.stderr)
            self._warned.add(name)

    def _read(self, name: str, *, summary: bool) -> str | None:
        try:
            target = (self._root / name).resolve(strict=True)
            if not target.is_relative_to(self._root) or not target.is_file():
                return None
            with target.open(encoding="utf-8-sig") as stream:
                if target.resolve(strict=True) != target or not os.path.samefile(
                    target, stream.fileno()
                ):
                    return None
                return _summary(stream) if summary else stream.read(NOTE_LIMIT + 1)
        except (OSError, UnicodeError, RuntimeError):
            self._warn(name)
            return None

    def refresh(self) -> dict[str, str]:
        self._names.clear()
        try:
            self._root = self.directory.resolve(strict=True)
            entries = sorted(self._root.iterdir())
        except FileNotFoundError:
            return {}
        except (OSError, RuntimeError):
            print("Warning — cannot open the notes directory.", file=sys.stderr)
            return {}

        summaries = {}
        for entry in entries:
            name = entry.name
            if not name.endswith(".md") or not name.isprintable() or "\\" in name:
                continue
            summary = self._read(name, summary=True)
            if summary is None:
                continue
            self._warned.discard(name)
            self._names.add(name)
            summaries[name] = summary
        return summaries

    def read_note(self, filename: str) -> str:
        if not isinstance(filename, str) or filename not in self._names:
            return ""
        content = self._read(filename, summary=False)
        if content is None:
            return ""
        content = f"Reference from {filename}\n{content}"
        if len(content) > NOTE_LIMIT:
            return content[:NOTE_LIMIT - len(TRUNCATED)] + TRUNCATED
        return content

    def read_selection(self, output: str) -> str:
        try:
            fields = json.loads(output, object_pairs_hook=tuple)
        except (ValueError, RecursionError):
            return ""
        if not isinstance(fields, tuple) or len(fields) != 1:
            return ""
        key, filename = fields[0]
        if key != "note" or not isinstance(filename, str):
            return ""
        return self.read_note(filename)
