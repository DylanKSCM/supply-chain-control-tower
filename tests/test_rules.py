#!/usr/bin/env python3
"""Check the rules and the ranking on the practice company.

    python tests/test_rules.py
"""
import copy
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tower"))
from find import find, load, settings  # noqa: E402

DATA = load(ROOT / "data" / "practice")
FOUND = find(DATA, settings())


class Rules(unittest.TestCase):
    def test_works_without_the_answer_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "set"
            shutil.copytree(ROOT / "data" / "practice", folder)
            (folder / "answer_key.csv").unlink()
            (folder / "look_alikes.csv").unlink()
            self.assertEqual(find(load(folder), settings()), FOUND)

    def test_ranked_soonest_then_dollars_with_data_problems_first(self):
        order = [(f["problem"] != "bad_data", f["days_left"], -f["value"]) for f in FOUND]
        self.assertEqual(order, sorted(order))
        self.assertEqual([f["rank"] for f in FOUND], list(range(1, len(FOUND) + 1)))

    def test_nothing_is_listed_twice(self):
        names = [(f["problem"], f["kind"], f["store"], f["sku"], f["shipment"]) for f in FOUND]
        self.assertEqual(len(names), len(set(names)))

    def test_transfers_stay_in_the_district_and_the_sender_can_spare_them(self):
        district = {r["store"]: r["district"] for r in DATA["stores"]}
        stock = {(r["store"], r["sku"]): int(r["units"]) for r in DATA["stock_today"]}
        moves = [f for f in FOUND if f["from_store"]]
        self.assertTrue(moves)
        for f in moves:
            self.assertEqual(district[f["store"]], district[f["from_store"]])
            self.assertGreater(stock[f["from_store"], f["sku"]], 2 * f["units"])

    def test_discontinued_products_are_left_to_run_down(self):
        ended = {r["sku"] for r in DATA["products"] if r["status"] == "discontinued"}
        self.assertFalse([f for f in FOUND if f["problem"] == "will_run_out" and f["sku"] in ended])

    def test_receiving_a_missing_box_clears_it(self):
        box = next(f for f in FOUND if f["kind"] == "delivered_not_received")
        data = copy.deepcopy(DATA)
        data["receipts"] += [{"receipt": "new", "received_on": "2027-03-31", "shipment": box["shipment"], "store": box["store"],
                              "sku": r["sku"], "units": r["units"]} for r in data["shipment_lines"] if r["shipment"] == box["shipment"]]
        self.assertNotIn(box["shipment"], [f["shipment"] for f in find(data, settings()) if f["problem"] == "missing_shipment"])

    def test_one_big_sale_does_not_count_as_a_trend(self):
        flagged = {(f["store"], f["sku"]) for f in FOUND if f["problem"] == "will_run_out"}
        recent = {(r["store"], r["sku"]) for r in DATA["sales"] if r["date"] >= "2027-03-20"}
        calm = next(k for k in sorted(recent - flagged) if sum(
            int(r["units"]) for r in DATA["sales"] if (r["store"], r["sku"]) == k and r["date"] >= "2027-03-04") <= 4
            and int(next(r["units"] for r in DATA["stock_today"] if (r["store"], r["sku"]) == k)) >= 6)
        data = copy.deepcopy(DATA)
        data["sales"].append({"date": "2027-03-25", "store": calm[0], "sku": calm[1], "units": "40"})
        self.assertNotIn(calm, {(f["store"], f["sku"]) for f in find(data, settings()) if f["problem"] == "will_run_out"})

    def test_a_more_sensitive_setting_flags_more(self):
        n = [sum(f["problem"] == "will_run_out" for f in find(DATA, settings(s))) for s in ("fewer_alarms", "balanced", "catch_more")]
        self.assertEqual(n, sorted(n))


if __name__ == "__main__":
    unittest.main()
