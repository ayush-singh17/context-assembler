import os
import sys
from pathlib import Path

from .context_builder import ContextBuilder, Message, Prompt
from .llm import Provider, ReplyError, ToolRequest, create_llm
from .memory import RejectedUpdate, merge_memory
from .notes import NoteIndex
from .prompt_log import log_prompt
from .state import load_state, save_state


MAX_TOOL_CALLS = 3


def _chat_turn(
    builder: ContextBuilder, ask: Provider, notes: NoteIndex, message: str, state: str
) -> str:
    index = notes.refresh()
    exchange: list[Message] = []
    ollama = os.getenv("CA_LLM") == "ollama"
    remaining = MAX_TOOL_CALLS
    while True:
        context = builder.build(
            message, state, index, allow_lookup=ollama and remaining > 0
        )
        context["messages"].extend(exchange)
        response = ask(context)
        if isinstance(response, str):
            return response
        if not context.get("tools") or not response.calls:
            raise ReplyError("Expected a final answer from Ollama.")

        calls = response.calls[:remaining]
        exchange.append({"role": "assistant", "content": response.content, "tool_calls": calls})
        for call in calls:
            remaining -= 1
            if not isinstance(call.get("id"), str) or not call["id"].strip():
                call["id"] = f"call_{MAX_TOOL_CALLS - remaining}"
            exchange.append(
                {
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": notes.call(call["function"]),
                }
            )


def _output_preview(output: str) -> str:
    key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if key:
        output = output.replace(key, "*" * len(key))
    return "".join(char if char.isprintable() else " " for char in output[:80])


def chat() -> None:
    builder = ContextBuilder()
    reply = create_llm()
    state_path = Path(os.getenv("CA_STATE_PATH", "state.json"))
    notes = NoteIndex(Path(os.getenv("CA_NOTES_DIR", "notes")))
    log_path = os.getenv("CA_PROMPT_LOG")
    prompt = "> " if sys.stdin.isatty() else ""

    def ask(context: Prompt) -> str | ToolRequest:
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
        if not message.strip():
            continue

        original = load_state(state_path)
        state = original.strip() if original is not None else "{}"
        try:
            answer = _chat_turn(builder, ask, notes, message, state)
        except ReplyError as error:
            print(error, file=sys.stderr)
            continue
        builder.remember(message, answer)
        print(answer, flush=True)

        try:
            extraction = builder.build_extractor(state, message, answer)
            output = ask(extraction)
            if not isinstance(output, str):
                raise ReplyError("Expected an extractor response without tools.")
            updated = merge_memory(state, output)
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
