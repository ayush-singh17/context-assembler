import json
import unittest
from html import escape

from context_assembler import budget


class BudgetTests(unittest.TestCase):
    def test_estimate_rounds_up_utf8_bytes_after_escaping(self):
        for text, count in (("", 0), ("abcd", 1), ("abcde", 2), ("桃é", 2), ("&<", 3)):
            with self.subTest(text=text):
                self.assertEqual(budget.escaped_tokens(text), count)

    def test_state_keeps_small_input_and_prioritizes_whole_entries(self):
        state = {
            "extra": "custom",
            "facts": {"first": "old", "last": "new"},
            "preferences": {"style": "short"},
            "tasks": ["test", "release"],
            "decisions": {"language": "Python"},
        }
        text = json.dumps(state, indent=2)
        self.assertEqual(budget.trim_state(text), text)
        order = ["extra", "facts", "preferences", "tasks", "decisions"]
        for position, key in enumerate(order):
            with self.subTest(key=key):
                large = "猫&" * 800
                if key == "extra":
                    value = large
                elif key == "tasks":
                    value = [large, *state[key]]
                else:
                    value = {"oldest": large, **state[key]}
                raw = json.dumps({**state, key: value}, ensure_ascii=False)
                trimmed = budget.trim_state(raw)
                self.assertLessEqual(len(escape(trimmed, quote=False).encode()), 2400)
                result = json.loads(trimmed)
                self.assertNotIn("extra", result)
                for section in order[1:position]:
                    self.assertFalse(result[section])
                for section in order[max(1, position):]:
                    self.assertEqual(result[section], state[section])

    def test_state_counts_xml_entities_and_keeps_the_newest_suffix(self):
        facts = {f"field{i}": "<&>" * 45 for i in range(7)}
        state = json.dumps({"facts": facts})
        self.assertLess(len(state), 2400)
        result = budget.trim_state(state)
        retained = json.loads(result)["facts"]
        self.assertEqual(list(retained.items()), list(facts.items())[-4:])
        self.assertEqual(len(escape(result, quote=False).encode()), 2399)
        self.assertEqual(budget.escaped_tokens(result), 600)

    def test_state_remains_encodable_and_uses_only_json_numbers(self):
        padding = "x" * 2500
        raw = '{"padding":"' + padding + '","number":1e400,"decisions":{"db":"local"}}'
        self.assertEqual(json.loads(budget.trim_state(raw)), {"decisions": {"db": "local"}})
        facts = {"label": "\ud800"}
        text = budget.trim_state(json.dumps({"padding": padding, "facts": facts}))
        self.assertEqual(json.loads(text.encode("utf-8"))["facts"], facts)

    def test_index_makes_room_for_the_accurate_omitted_count(self):
        notes = {f"n{i}.md": "&" * 78 for i in range(14)}
        text, names = budget.trim_index(notes)
        self.assertEqual(names, ("n0.md", "n1.md", "n2.md"))
        self.assertEqual(text.splitlines(), [
            *(f"{name}: {notes[name]}" for name in names), "11 more notes not listed"
        ])
        self.assertLessEqual(budget.escaped_tokens(text), 400)
        self.assertEqual(budget.trim_index({}), ("", ()))
        self.assertEqual(budget.trim_index({"&" * 400: "large"}), ("1 more notes not listed", ()))

    def test_index_uses_the_entire_budget_if_all_lines_fit(self):
        notes = {"a.md": "x" * 1594}
        self.assertEqual(budget.trim_index(notes), ("a.md: " + "x" * 1594, ("a.md",)))

    def test_note_truncation_keeps_complete_characters_and_entities(self):
        for text in ("a" * 4001, "桃" * 2001, "🔖&<" * 600):
            with self.subTest(start=text[0]):
                note = budget.trim_note(text)
                self.assertTrue(note.endswith("[truncated]"))
                self.assertLessEqual(len(note), 4000)
                self.assertLessEqual(budget.escaped_tokens(note), 1500)
                self.assertTrue(text.startswith(note.removesuffix("\n[truncated]")))
        for exact in ("a" * 4000, "桃" * 2000, "&" * 1200):
            self.assertEqual(budget.trim_note(exact), exact)

    def test_history_is_a_contiguous_suffix_of_complete_pairs(self):
        pairs = [(str(i), "ok") for i in range(9)]
        self.assertEqual(budget.trim_history(pairs, "next"), pairs[-6:])
        self.assertEqual(budget.trim_history(pairs, "x" * 3992), pairs[-1:])
        self.assertEqual(budget.trim_history(pairs, "x" * 3993), [])
        self.assertEqual(budget.trim_history(pairs + [("new", "x" * 4000)], "next"), [])
        self.assertEqual(budget.trim_history(pairs, "&" * 800), [])
        with self.assertRaisesRegex(ValueError, "too long"):
            budget.trim_history([], "&" * 801)
