import os
from collections.abc import Callable
from itertools import count

from .context_builder import Prompt


def create_llm() -> Callable[[Prompt], str]:
    if os.getenv("CA_LLM") == "fake":
        replies = count(1)

        def fake_reply(prompt: Prompt) -> str:
            return f"FAKE_REPLY {next(replies)}"

        return fake_reply

    key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not key:
        raise ValueError("Set ANTHROPIC_API_KEY to use Anthropic.")

    try:
        import anthropic
    except ImportError as error:
        raise RuntimeError(
            "Install the Anthropic SDK with python -m pip install -r requirements.txt"
        ) from error

    client = anthropic.Anthropic(api_key=key)

    def anthropic_reply(prompt: Prompt) -> str:
        try:
            response = client.messages.create(
                model="claude-haiku-5-5", max_tokens=1024, **prompt
            )
        except anthropic.APIError as error:
            raise RuntimeError(
                f"Anthropic request failed ({type(error).__name__})."
            ) from error
        text = "".join(block.text for block in response.content if block.type == "text")
        if not text:
            raise RuntimeError("Anthropic returned no text.")
        return text

    return anthropic_reply
