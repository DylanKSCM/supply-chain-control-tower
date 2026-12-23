#!/usr/bin/env python3
"""Score the rules against the answer key: what they caught, missed and wrongly flagged.

    python tower/score.py                    the practice company
    python tower/score.py --companies 20     twenty companies the rules were not tuned on
    python tower/score.py --style catch_more     another setting from settings.json
"""
import argparse
import csv
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from find import ROOT, find, load, settings  # noqa: E402

FIRST_UNSEEN = 1001          # companies from this seed up are for scoring only, never for choosing settings


def name(row):
    """What makes two rows the same problem."""
    if row["problem"] == "missing_shipment":
        return row["problem"], row["shipment"]
    if row["problem"] == "will_run_out":
        return row["problem"], row["store"], row["sku"]
    return row["problem"], row["kind"], row["store"], row["sku"]


def score(folder, rules, data=None):
    def read(file):
        with open(Path(folder) / file, encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    key = {name(k): k for k in read("answer_key.csv")}
    found = {name(f): f for f in find(data or load(folder), rules)}
    tricks = {("missing_shipment", x["shipment"]) if x["shipment"] else ("will_run_out", x["store"], x["sku"])
              for x in read("look_alikes.csv")}
    out = Counter()
    for k in key:
        out[k[0], "caught" if k in found else "missed"] += 1
        if k[0] == "will_run_out":
            out["dollars", "caught" if k in found else "missed"] += float(key[k]["value"])
        if k in found and k[0] == "will_run_out":
            out["fix", "right" if found[k]["from_store"] == key[k]["from_store"] else "wrong"] += 1
    for f in found:
        if f not in key:
            out[f[0], "false"] += 1
            out["tricked", "yes"] += f in tricks
    out["tricked", "of"] = len(tricks)
    return out


def companies(seeds, folder):
    def make(seed):
        out = Path(folder) / str(seed)
        if not (out / "answer_key.csv").exists():
            subprocess.run([sys.executable, str(ROOT / "data" / "generate.py"), "--seed", str(seed), "--out", str(out)],
                           check=True, stdout=subprocess.DEVNULL)
        return out
    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(make, seeds))


def report(total, n):
    print(f"{'':<24}{'Planted':>8}{'Caught':>8}{'Missed':>8}{'False alarms':>14}")
    for p, label in (("missing_shipment", "Missing shipment"), ("will_run_out", "Will run out"), ("bad_data", "Bad data")):
        c, m, f = (total[p, x] for x in ("caught", "missed", "false"))
        print(f"{label:<24}{c + m:>8}{c:>8}{m:>8}{f:>14}")
    print(f"\nLook-alikes wrongly flagged: {total['tricked', 'yes']} of {total['tricked', 'of']}")
    right, wrong = total["fix", "right"], total["fix", "wrong"]
    print(f"Run-outs caught with the right fix (transfer from the right store, or order): {right} of {right + wrong}")
    caught, missed = total["dollars", "caught"], total["dollars", "missed"]
    print(f"Lost sales at stake in the run-outs caught: {caught / (caught + missed):.0%}")
    if n > 1:
        print(f"Average per company: {sum(v for (_, x), v in total.items() if x == 'false') / n:.1f} false alarms")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--companies", type=int, default=0)
    ap.add_argument("--style", choices=settings()["styles"])
    a = ap.parse_args()
    n, rules = a.companies, settings(a.style)
    if n:
        with tempfile.TemporaryDirectory() as tmp:
            total = sum((score(f, rules) for f in companies(range(FIRST_UNSEEN, FIRST_UNSEEN + n), tmp)), Counter())
        print(f"{n} companies the rules were not tuned on\n")
    else:
        total = score(ROOT / "data" / "practice", rules)
        print("The practice company\n")
    report(total, n)
