import os
import sys
from pathlib import Path

from .context_builder import ContextBuilder
from .llm import ReplyError, create_llm
from .prompt_log import log_prompt
from .state import load_state


def chat() -> None:
    builder = ContextBuilder()
    reply = create_llm()
    state_path = Path(os.getenv("CA_STATE_PATH", "state.json"))
    log_path = os.getenv("CA_PROMPT_LOG")
    prompt = "> " if sys.stdin.isatty() else ""

    while True:
        try:
            message = input(prompt)
        except EOFError:
            return
        if message.strip() == "/exit":
            return
        if not message.strip():
            continue

        context = builder.build(message, load_state(state_path))
        if log_path:
            log_prompt(Path(log_path), context)
        try:
            answer = reply(context)
        except ReplyError as error:
            print(error, file=sys.stderr)
            continue
        builder.remember(message, answer)
        print(answer, flush=True)


if __name__ == "__main__":
    try:
        chat()
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(str(error))
