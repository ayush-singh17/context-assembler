import os
import sys
from pathlib import Path

from . import budget
from .context_builder import ContextBuilder, Prompt
from .llm import Provider, ReplyError, create_llm
from .memory import RejectedUpdate, merge_memory
from .notes import NoteIndex
from .prompt_log import log_prompt, write_inspection
from .state import load_state, save_state


def _chat_turn(
    builder: ContextBuilder, ask: Provider, notes: NoteIndex, message: str, state: str
) -> str:
    index, names = budget.trim_index(notes.refresh())
    retrieved = ""
    if names and os.getenv("CA_LLM") == "ollama":
        try:
            selection = ask(builder.build_selector(index, names, message))
        except ReplyError:
            pass
        else:
            retrieved = notes.read_selection(selection, names)
    return ask(builder.build(message, state, index, retrieved))


def _output_preview(output: str) -> str:
    key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if key:
        output = output.replace(key, "*" * len(key))
    return "".join(char if char.isprintable() else " " for char in output[:80])


def _inspect(builder: ContextBuilder, path: Path) -> None:
    if builder.last_chat is None:
        print("Nothing to inspect yet.")
        return
    prompt, counts = builder.last_chat
    try:
        write_inspection(path, prompt)
    except OSError as error:
        print(f"Cannot write inspection file — {error}", file=sys.stderr)
    print("Estimated tokens  " + "  ".join(f"{key}={value}" for key, value in counts.items()))


def chat() -> None:
    builder = ContextBuilder()
    reply = None
    state_path = Path(os.getenv("CA_STATE_PATH", "state.json"))
    inspect_path = Path(os.getenv("CA_INSPECT_PATH", "last_prompt.xml"))
    notes = NoteIndex(Path(os.getenv("CA_NOTES_DIR", "notes")))
    log_path = os.getenv("CA_PROMPT_LOG")
    prompt = "> " if sys.stdin.isatty() else ""

    def ask(context: Prompt) -> str:
        nonlocal reply
        if reply is None:
            reply = create_llm()
        if log_path:
            log_prompt(Path(log_path), context)
        return reply(context)

    while True:
        try:
            message = input(prompt)
        except EOFError:
            return
        if message.strip() == "/exit":
            return
        if message.strip() == "/inspect":
            _inspect(builder, inspect_path)
            continue
        if not message.strip():
            continue
        try:
            budget.message_cost(message)
        except ValueError as error:
            print(error, file=sys.stderr)
            continue

        original = load_state(state_path)
        full_state = original.strip() if original is not None else "{}"
        state = budget.trim_state(full_state)
        try:
            answer = _chat_turn(builder, ask, notes, message, state)
        except ReplyError as error:
            print(error, file=sys.stderr)
            continue
        builder.remember(message, answer)
        print(answer, flush=True)

        try:
            extraction = builder.build_extractor(state, message, answer)
            updated = merge_memory(full_state, ask(extraction))
            if updated is not None:
                save_state(state_path, original, updated)
        except (ReplyError, OSError, ValueError, RecursionError) as error:
            reason = " ".join(str(error).split())
            if isinstance(error, RejectedUpdate):
                reason += f" Rejected output — {_output_preview(error.output)}"
            print(f"Warning — memory unchanged. {reason}", file=sys.stderr)


if __name__ == "__main__":
    try:
        chat()
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(str(error))
