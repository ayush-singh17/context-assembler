import os
from collections.abc import Callable
from itertools import count

from .context_builder import Prompt


class ReplyError(Exception):
    pass


def _error_reason(error: Exception, key: str) -> str:
    status = getattr(error, "status_code", None)
    if status == 401:
        return "Authentication failed. Check ANTHROPIC_API_KEY."
    if status == 403:
        return "Access denied. Check your model permissions."
    if status == 429:
        return "Rate limit reached. Wait before retrying."
    if status is not None and status >= 500:
        return "Anthropic is temporarily unavailable. Try again later."

    message = getattr(error, "api_message", None) or str(error)
    reason = " ".join(str(message).replace(key, "[redacted]").split())
    return reason[:160] or "No response from Anthropic. Try again."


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
        except (anthropic.APIError, OSError) as error:
            reason = _error_reason(error, key)
            raise ReplyError(f"Anthropic request failed — {reason}") from error
        text = "".join(block.text for block in response.content if block.type == "text")
        if not text:
            raise ReplyError("Anthropic returned no text. Try again.")
        return text

    return anthropic_reply
