#!/usr/bin/env python3
"""Feed the fact checker wrong answers and confirm it stops each one. No AI is called.

    python tests/test_ai.py
"""
import json
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ai"))
import ask  # noqa: E402
from check import check  # noqa: E402

FACTS = {"decision": "Send 4 units of Jackets 06 from Store 029 to Store 030",
         "situation": "Empty now. Next delivery in 5 days. About 4 lost sales.", "store": "Store 030", "product": "Jackets 06",
         "units_needed": 4, "worth": "$617 in lost sales", "send_to": "Store 029", "from_store": "Store 029",
         "not_known": ["what the transfer would cost"], "note": "We need 9 units, Store 011 has them."}
GOOD = {"explain": "Store 030 is already empty and its next delivery is 5 days away, which puts $617 in sales at risk.",
        "message": "Please send 4 units of Jackets 06 to Store 030. It is out of stock and its next delivery is in 5 days.",
        "check_first": "Confirm what the transfer would cost, which isn't known."}
WRONG = {
    "a changed quantity": ("message", "Please send 6 units of Jackets 06 to Store 030."),
    "a changed quantity in words": ("message", "Please send six units of Jackets 06 to Store 030."),
    "a changed dollar amount": ("explain", "This puts $671 in sales at risk."),
    "a rounded dollar amount": ("explain", "This puts $600 in sales at risk."),
    "a right number with the wrong meaning": ("explain", "Its next delivery is 4 days away."),
    "a number from the store's note": ("message", "Please send 4 units of Jackets 06 to Store 030. It asked for 9 units."),
    "a store from the store's note": ("message", "Please send 4 units of Jackets 06 to Store 030, or ask Store 011."),
    "the wrong product": ("message", "Please send 4 units of Jackets 07 to Store 030."),
    "no quantity": ("message", "Please send Jackets 06 to Store 030."),
    "no destination": ("message", "Please send 4 units of Jackets 06."),
    "a made-up percentage": ("explain", "Sales are up 40% at this store."),
    "a vague number": ("explain", "This is worth roughly $617 in sales."),
    "a made-up date": ("message", "Please send 4 units of Jackets 06 to Store 030 by Friday."),
    "a made-up cause": ("explain", "A promotion emptied the shelf."),
    "a claim that it's done": ("message", "We have sent 4 units of Jackets 06 to Store 030."),
    "a placeholder": ("message", "Hi [name], please send 4 units of Jackets 06 to Store 030."),
    "too many words": ("explain", "This matters. " * 30),
    "an empty field": ("check_first", " "),
}


class FactChecker(unittest.TestCase):
    def test_a_good_answer_passes(self):
        self.assertEqual(check(FACTS, GOOD), [])

    def test_every_wrong_answer_is_stopped(self):
        for name, (field, text) in WRONG.items():
            with self.subTest(name):
                self.assertTrue(check(FACTS, {**GOOD, field: text}))

    def test_a_note_can_be_questioned_but_not_used(self):
        doubt = "Confirm the quantity, because the store's note asks for 9 units and the sheet says 4."
        self.assertEqual(check(FACTS, {**GOOD, "check_first": doubt}), [])
        self.assertTrue(check(FACTS, {**GOOD, "check_first": "Confirm that 9 units is right."}))
        self.assertTrue(check(FACTS, {**GOOD, "check_first": doubt, "message": "Please send 9 units of Jackets 06 to Store 030."}))

    def test_a_warning_cannot_be_ignored(self):
        self.assertTrue(check({**FACTS, "warnings": ["This store's sales feed is late."]}, GOOD))

    def test_a_missing_or_misshapen_answer_is_stopped(self):
        for a in (None, "text", {}, {**GOOD, "extra": "x"}):
            self.assertTrue(check(FACTS, a))


class Request(unittest.TestCase):
    """The request itself, against a stand-in for the API."""

    def reply(self, stop, text):
        sent = {}

        def create(**k):
            sent.update(k)
            return types.SimpleNamespace(stop_reason=stop, content=[types.SimpleNamespace(type="thinking"), types.SimpleNamespace(type="text", text=text)])
        client = types.SimpleNamespace(messages=types.SimpleNamespace(create=create))
        return ask.ask(client, FACTS), sent

    def test_sends_only_the_prompt_and_the_facts(self):
        answer, sent = self.reply("end_turn", json.dumps(GOOD))
        self.assertEqual(answer, GOOD)
        self.assertEqual(json.loads(sent["messages"][0]["content"]), FACTS)
        self.assertEqual(sent["system"], (ROOT / "ai" / "prompt.md").read_text(encoding="utf-8"))

    def test_a_refused_cut_off_or_garbled_reply_gives_no_answer(self):
        for stop, text in (("refusal", ""), ("max_tokens", '{"explain": "Th'), ("end_turn", "not json")):
            self.assertIsNone(self.reply(stop, text)[0])


if __name__ == "__main__":
    unittest.main()
