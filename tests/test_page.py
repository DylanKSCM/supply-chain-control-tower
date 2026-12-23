#!/usr/bin/env python3
"""Check that docs/index.html is up to date, complete and self-contained.

    python tests/test_page.py
"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "page"), str(ROOT / "tower"), str(ROOT / "ai")]
from build import build  # noqa: E402
from check import check  # noqa: E402
from facts import sheets  # noqa: E402
from find import find, load, settings  # noqa: E402

PAGE = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
FOUND = find(load(ROOT / "data" / "practice"), settings())


def values(section):
    part = PAGE.split(f'id="{section}"')[1].split("</section>")[0]
    return [float(v) for v in re.findall(r'data-value="([\d.]+)"', part)]


class Page(unittest.TestCase):
    def test_page_matches_a_fresh_build(self):
        self.assertEqual(build(), PAGE, "run python page/build.py")

    def test_every_decision_is_there_in_ranked_order(self):
        for section, problem in (("stockouts", "will_run_out"), ("claims", "missing_shipment")):
            self.assertEqual(values(section), [f["value"] for f in FOUND if f["problem"] == problem])

    def test_every_data_problem_is_listed(self):
        self.assertEqual(PAGE.split('<details class="cd"')[1].split("</details>")[0].count("<li>"), sum(f["problem"] == "bad_data" for f in FOUND))

    def test_only_drafts_that_pass_the_fact_check_are_shown(self):
        saved = json.loads((ROOT / "ai" / "answers.json").read_text(encoding="utf-8"))["page"]
        facts = sheets(ROOT / "data" / "practice")
        bad = [k for k, f in facts.items() if check(f, saved[k]["answer"])]
        self.assertEqual(PAGE.count('<details class="ai">'), len(facts) - len(bad))
        self.assertEqual(PAGE.count('class="ai held"'), len(bad))
        for k in bad:
            self.assertNotIn(saved[k]["answer"]["message"], PAGE)

    def test_nothing_is_loaded_from_outside(self):
        self.assertFalse(re.findall(r'(?:src|srcset)\s*=|<link(?! rel="icon" href="data:)|@import|url\(\s*["\']?https?:|fetch\(|XMLHttpRequest', PAGE))

    def test_nothing_was_left_unfilled(self):
        self.assertFalse(re.findall(r"<!--[A-Z_]+-->|/\*KIT|\bNone\b|\bnan\b", PAGE))


if __name__ == "__main__":
    unittest.main()
