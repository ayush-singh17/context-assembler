import io
import json
import os
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from context_assembler import ContextBuilder
from context_assembler.__main__ import _chat_turn
from context_assembler.llm import ReplyError, ToolRequest, _ollama_response
from context_assembler.notes import NoteIndex


class NoteTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "notes"
        self.root.mkdir()
        self.index = NoteIndex(self.root)

    def test_symlink_is_checked_at_index_and_read_time(self):
        outside = self.root.parent / "private.md"
        outside.write_text("Private title\nSecret", encoding="utf-8")
        note = self.root / "public.md"
        note.write_text("# Public", encoding="utf-8")
        (self.root / "link.md").symlink_to(outside)
        self.assertEqual(self.index.refresh(), "public.md: Public")
        note.unlink()
        note.symlink_to(outside)
        self.assertTrue(self.index.read_note("public.md").startswith("Error"))

    def test_summary_and_result_limits_count_characters(self):
        path = self.root / "long.md"
        header = "Reference from long.md\n"
        text = "桃" * (4000 - len(header))
        path.write_text(text, encoding="utf-8")
        self.assertEqual(self.index.refresh(), "long.md: " + text[:100])
        self.assertEqual(self.index.read_note("long.md"), header + text)
        path.write_text(text + "x", encoding="utf-8")
        result = self.index.read_note("long.md")
        self.assertEqual(len(result), 4000)
        self.assertTrue(result.endswith("[truncated]"))

    def test_bad_files_are_skipped_with_one_line_per_file(self):
        (self.root / "bad.md").write_bytes(b"Valid title\n" + b"x" * 100000 + b"\xff")
        (self.root / "good.md").write_text("Good", encoding="utf-8")
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(self.index.refresh(), "good.md: Good")
            with patch.object(Path, "open", side_effect=PermissionError):
                self.assertEqual(self.index.refresh(), "")
        warnings = errors.getvalue().splitlines()
        self.assertEqual(len(warnings), 2)
        self.assertIn("bad.md", warnings[0])
        self.assertIn("good.md", warnings[1])

    def test_index_without_tool_preserves_role_and_escapes_heading(self):
        (self.root / "a&b.md").write_text("\n  ## A < B ##\nBody", encoding="utf-8")
        for mode in ("fake", "anthropic"):
            ask = Mock(return_value="answer")
            with self.subTest(mode=mode), patch.dict(os.environ, {"CA_LLM": mode}):
                _chat_turn(ContextBuilder(), ask, self.index, "question", "{}")
                prompt = ask.call_args.args[0]
                self.assertNotIn("tools", prompt)
                self.assertIn("You can only talk. You have no tools.", prompt["system"])
                self.assertIn("a&amp;b.md: A &lt; B", prompt["system"].splitlines())
                self.assertNotIn("Body", prompt["system"])

    def test_batch_uses_one_budget_including_invalid_calls(self):
        (self.root / "a.md").write_text("A", encoding="utf-8")
        calls = [
            {"id": None, "function": {"name": "read_note", "arguments": {"filename": name}}}
            for name in ["a.md", "../a.md", "a.md", "a.md"]
        ]
        ask = Mock(side_effect=[ToolRequest("", calls), "answer"])
        with patch.dict(os.environ, {"CA_LLM": "ollama"}):
            answer = _chat_turn(ContextBuilder(), ask, self.index, "question", "{}")
        self.assertEqual(answer, "answer")
        first, final = [request.args[0] for request in ask.call_args_list]
        self.assertIn("read_note", first["system"])
        self.assertNotIn("You have no tools.", first["system"])
        self.assertNotIn("tools", final)
        self.assertIn("You have no tools.", final["system"])
        _, assistant, *results = final["messages"]
        self.assertEqual(len(assistant["tool_calls"]), 3)
        self.assertEqual(len(results), 3)
        self.assertTrue(results[1]["content"].startswith("Error"))
        for call, result in zip(assistant["tool_calls"], results, strict=True):
            self.assertIsInstance(call["id"], str)
            self.assertEqual(result["tool_call_id"], call["id"])

    def test_invalid_tool_message_content_is_rejected(self):
        message = {"content": False, "tool_calls": [{"function": {"name": "read_note"}}]}
        body = json.dumps({"choices": [{"message": message}]}).encode()
        with self.assertRaises(ReplyError):
            _ollama_response(body, allow_tools=True)
