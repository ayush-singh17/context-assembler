import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def _reject_constant(value: str) -> None:
    raise ValueError(f"{value} is not a JSON number")


def _read(path: Path) -> str | None:
    try:
        return path.read_bytes().decode("utf-8")
    except FileNotFoundError:
        return None


def load_state(path: Path) -> str | None:
    try:
        content = _read(path)
        if content is not None:
            json.loads(content, parse_constant=_reject_constant)
        return content
    except (OSError, ValueError, RecursionError) as error:
        label = str(path) if path.name == "state.json" else f"state.json ({path})"
        raise ValueError(f"Cannot load {label}: {error}") from error


def _atomic_write(path: Path, data: bytes) -> None:
    temp = NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with temp:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def save_state(path: Path, original: str | None, updated: dict) -> None:
    data = json.dumps(updated, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    encoded = data.encode("utf-8")
    if _read(path) != original:
        raise ValueError("The state file changed during this turn. Keeping the newer file.")
    if original is not None:
        _atomic_write(path.with_name(path.name + ".bak"), original.encode("utf-8"))
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write(path, encoded)
