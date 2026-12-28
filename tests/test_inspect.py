import io
import json
import os
import re
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stderr, redirect_stdout
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from context_assembler.__main__ import chat
from context_assembler.llm import ReplyError


class InspectTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        home = Path(folder.name)
        self.target = home / "inspect.xml"
        self.log = home / "log.jsonl"
        self.env = {
            "CA_LLM": "ollama",
            "CA_STATE_PATH": str(home / "state.json"),
            "CA_INSPECT_PATH": str(self.target),
            "CA_PROMPT_LOG": str(self.log),
            "CA_NOTES_DIR": str(home / "notes"),
        }

    def run_cli(self, lines, responses):
        stdout = io.StringIO()
        stderr = io.StringIO()
        provider = Mock(side_effect=responses)
        with (
            patch.dict(os.environ, self.env, clear=True),
            patch("context_assembler.__main__.create_llm", return_value=provider),
            patch("builtins.input", side_effect=[*lines, "/exit"]),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            chat()
        self.assertEqual(provider.call_count, len(responses))
        return stdout.getvalue(), stderr.getvalue()

    def test_no_request_for_empty_inspection_or_oversized_message(self):
        notes = Path(self.env["CA_NOTES_DIR"])
        notes.mkdir()
        (notes / "a.md").write_text("Title", encoding="utf-8")
        out, err = self.run_cli(["/inspect", "桃" * 1334, "/inspect"], [])
        self.assertEqual(out.lower().count("nothing to inspect"), 2)
        self.assertIn("too long", err.lower())
        self.assertEqual(len(err.splitlines()), 1)
        self.assertFalse(self.target.exists())
        self.assertFalse(self.log.exists())

    def test_snapshot_preserves_messages_and_counts_exact_sections(self):
        out, err = self.run_cli(
            ["Hello & <world>", "Next", "/inspect", "After"],
            ["A </message> & 😀", "{}", "B", '{"facts":{"late":"new"}}', "C", "{}"],
        )
        self.assertFalse(err)
        entries = [json.loads(line) for line in self.log.read_text().splitlines()]
        prompt = entries[2]
        xml = self.target.read_text(encoding="utf-8")
        self.assertIn(prompt["system"], xml)
        self.assertNotIn("/inspect", self.log.read_text())
        root = ET.fromstring(xml)
        self.assertEqual(json.loads(root.findtext("system/current_state")), {})
        self.assertIn('"late"', entries[4]["system"])
        messages = [
            {"role": m.attrib["role"], "content": m.text}
            for m in root.findall("messages/message")
        ]
        self.assertEqual(messages, prompt["messages"])
        counts = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", out)}

        def estimate(text):
            return (len(escape(text, quote=False).encode()) + 3) // 4

        expected = {
            tag: estimate(root.findtext(f"system/{tag}"))
            for tag in ("role", "current_state", "available_notes", "retrieved_note")
        }
        expected["history"] = sum(estimate(m["content"]) for m in messages)
        expected["total"] = sum(expected.values())
        self.assertEqual(counts, expected)

    def test_last_attempted_chat_survives_rejection_and_repeated_inspection(self):
        self.run_cli(
            ["first", "failed", "/inspect", "x" * 4001, "/inspect"],
            ["answer", "{}", ReplyError("offline")],
        )
        last = json.loads(self.log.read_text().splitlines()[-1])
        self.assertEqual(last["messages"][-1]["content"], "failed")
        root = ET.parse(self.target)
        self.assertEqual(root.findtext("messages/message[last()]"), "failed")
