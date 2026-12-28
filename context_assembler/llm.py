import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from http.client import HTTPException
from itertools import count
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from .context_builder import Prompt
from .memory import UPDATE_SCHEMA


class ReplyError(Exception):
    pass


@dataclass
class ToolRequest:
    content: str
    calls: list[dict]


Provider = Callable[[Prompt], str | ToolRequest]


def _ollama_response(body: bytes, allow_tools: bool) -> str | ToolRequest:
    try:
        message = json.loads(body)["choices"][0]["message"]
        if not isinstance(message, dict) or message.get("role", "assistant") != "assistant":
            raise ReplyError("Ollama returned an unexpected message role.")
        text = message.get("content")
        if text is None:
            text = ""
        calls = message.get("tool_calls")
        if calls:
            if not allow_tools:
                raise ReplyError("Ollama requested a tool when none was available.")
            if not isinstance(calls, list) or not isinstance(text, str):
                raise ReplyError("Ollama returned an invalid tool request.")
            for call in calls:
                if not isinstance(call, dict) or not isinstance(call.get("function"), dict):
                    raise ReplyError("Ollama returned an invalid tool call.")
                function = call["function"]
                if not isinstance(function.get("arguments"), str):
                    function["arguments"] = json.dumps(function.get("arguments"))
            return ToolRequest(text, calls)
        if not isinstance(text, str) or not text.strip():
            raise ReplyError("Ollama returned no usable text.")
        text.encode("utf-8")
        return text
    except (ValueError, KeyError, IndexError, TypeError, RecursionError) as error:
        raise ReplyError("Ollama returned an invalid chat response.") from error


def _ollama_llm() -> Provider:
    base_url = os.getenv("CA_OLLAMA_URL", "http://localhost:11434").rstrip("/")
    model = os.getenv("CA_MODEL", "llama3.1:8b")
    opener = build_opener(ProxyHandler({}))

    def ollama_reply(prompt: Prompt) -> str | ToolRequest:
        system = {"role": "system", "content": prompt["system"]}
        payload = {
            "model": model,
            "messages": [system, *prompt["messages"]],
            "stream": False,
        }
        if prompt.get("kind") == "extract":
            payload["temperature"] = 0
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "memory_update", "schema": UPDATE_SCHEMA},
            }
        elif prompt.get("tools"):
            payload["tools"] = prompt["tools"]
        if not base_url.startswith(("http://", "https://")):
            raise ReplyError("Ollama needs an HTTP or HTTPS URL. Check CA_OLLAMA_URL.")
        try:
            request = Request(
                f"{base_url}/v1/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(request, timeout=120) as response:
                return _ollama_response(response.read(), "tools" in payload)
        except HTTPError as error:
            raise ReplyError(
                f"Ollama returned HTTP {error.code}. Check CA_MODEL and CA_OLLAMA_URL."
            ) from error
        except TimeoutError as error:
            raise ReplyError("Ollama timed out. Try again or use a smaller model.") from error
        except (OSError, HTTPException, ValueError) as error:
            raise ReplyError(
                "Cannot reach Ollama. Start it or check CA_OLLAMA_URL."
            ) from error

    return ollama_reply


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


def create_llm() -> Provider:
    mode = os.getenv("CA_LLM")
    if mode == "ollama":
        return _ollama_llm()
    if mode == "fake":
        replies = count(1)

        def fake_reply(prompt: Prompt) -> str:
            if prompt.get("kind") == "extract":
                return "{}"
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
                model="claude-haiku-5-5",
                max_tokens=1024,
                system=prompt["system"],
                messages=prompt["messages"],
            )
        except (anthropic.APIError, OSError) as error:
            reason = _error_reason(error, key)
            raise ReplyError(f"Anthropic request failed — {reason}") from error
        text = "".join(block.text for block in response.content if block.type == "text")
        if not text:
            raise ReplyError("Anthropic returned no text. Try again.")
        return text

    return anthropic_reply
