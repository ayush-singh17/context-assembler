import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from context_assembler import ContextBuilder
from context_assembler.__main__ import chat
from context_assembler.llm import ReplyError, create_llm


class ExtractionTests(unittest.TestCase):
    def test_ollama_constrains_extraction_and_leaves_chat_unconstrained(self):
        builder = ContextBuilder()
        response = b'{"choices":[{"message":{"content":"{}"}}]}'
        with patch.dict(os.environ, {"CA_LLM": "ollama"}, clear=True):
            with patch("context_assembler.llm.build_opener") as opener:
                send = opener.return_value.open
                send.side_effect = [io.BytesIO(response), io.BytesIO(response)]
                reply = create_llm()
                reply(builder.build("hi", "{}"))
                reply(builder.build_extractor("{}", "hi", "hello"))

        ordinary, extract = [
            json.loads(call.args[0].data) for call in send.call_args_list
        ]
        self.assertNotIn("temperature", ordinary)
        self.assertNotIn("response_format", ordinary)
        self.assertEqual(extract["temperature"], 0)
        self.assertEqual(extract["response_format"]["type"], "json_schema")
        schema = extract["response_format"]["json_schema"]["schema"]
        self.assertFalse(schema.get("required"))
        self.assertIs(schema["additionalProperties"], False)
        fields = schema["properties"]
        self.assertEqual(
            set(fields), {"add_tasks", "remove_tasks", "preferences", "decisions", "facts"}
        )
        for name in ("add_tasks", "remove_tasks"):
            self.assertEqual(fields[name], {"type": "array", "items": {"type": "string"}})
        for name in ("preferences", "decisions", "facts"):
            self.assertEqual(fields[name]["type"], "object")
            allowed = fields[name]["additionalProperties"]["type"]
            self.assertEqual(set(allowed), {"string", "null"})

    def test_rejection_preview_stops_at_80_characters_and_stays_on_one_line(self):
        prefix = "日本語\n" + "x" * 76
        response = Mock(
            side_effect=[
                "reply",
                prefix + "hidden",
                "reply",
                ReplyError("unavailable"),
                "reply",
                '{"add_tasks":["discard"],"extra":true}',
            ]
        )
        errors = io.StringIO()
        with TemporaryDirectory() as folder:
            state = Path(folder) / "state.json"
            with (
                patch.dict(os.environ, {"CA_STATE_PATH": str(state)}, clear=True),
                patch("context_assembler.__main__.create_llm", return_value=response),
                patch("builtins.input", side_effect=["one", "two", "three", "/exit"]),
                redirect_stdout(io.StringIO()),
                redirect_stderr(errors),
            ):
                chat()
            self.assertFalse(state.exists())

        first, failed, invalid = errors.getvalue().splitlines()
        self.assertTrue(first.endswith(prefix.replace("\n", " ")))
        self.assertIn("unavailable", failed)
        self.assertNotIn("日本語", failed)
        self.assertIn('"extra":true', invalid)
