#!/usr/bin/env python3
"""Damage a copy of the practice set in fifteen ways and confirm data/check.py notices each one.

    python tests/test_check.py
"""
import csv
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def edit(name, change):
    def go(folder):
        path = folder / name
        with open(path, encoding="utf-8", newline="") as f:
            rows = list(csv.reader(f))
        change(rows)
        with open(path, "w", encoding="utf-8", newline="") as f:
            csv.writer(f, lineterminator="\n").writerows(rows)
    return go


def cell(row, col, value):
    def go(rows):
        rows[row][col] = value(rows[row][col]) if callable(value) else value
    return go


def first(rows, col, value):
    return next(r for r in rows if r[col] == value)


plus = lambda x: str(int(x) + 1)
DAMAGE = {
    "one unit added to today's stock": edit("stock_today.csv", cell(700, 2, plus)),
    "one unit added to opening stock": edit("opening_stock.csv", cell(700, 2, plus)),
    "one sale deleted": edit("sales.csv", lambda r: r.pop(500)),
    "one sale changed": edit("sales.csv", cell(500, 3, plus)),
    "a sale of an unknown product": edit("sales.csv", cell(500, 2, "P999")),
    "a receipt line deleted": edit("receipts.csv", lambda r: r.pop(500)),
    "a receipt line copied": edit("receipts.csv", lambda r: r.insert(500, r[500])),
    "a receipt dated before delivery": edit("receipts.csv", cell(9000, 1, "2027-01-02")),
    "a receipt dated in the future": edit("receipts.csv", cell(-1, 1, "2027-04-02")),
    "a shipped quantity changed": edit("shipment_lines.csv", cell(500, 2, plus)),
    "a delivered shipment marked returned": edit("shipments.csv", cell(20, 5, "returned")),
    "a problem removed from the key": edit("answer_key.csv", lambda r: r.pop(20)),
    "a false problem added to the key": edit("answer_key.csv", lambda r: r.append(
        ["K99", "missing_shipment", "stuck", "S001", "", "SH0001", "", "5", "10.00"])),
    "a problem's units changed": edit("answer_key.csv", lambda r: cell(r.index(first(r, 2, "stuck")), 7, plus)(r)),
    "a look-alike copied into the key": edit("look_alikes.csv", lambda r: r.append(
        ["L99", "just_delivered", *(lambda k: (k[3], k[4], k[5]))(["", "", "", "S007", "", "SH0083"])])),
}


def run(item):
    name, damage = item
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "set"
        shutil.copytree(ROOT / "data" / "practice", folder)
        damage(folder)
        r = subprocess.run([sys.executable, str(ROOT / "data" / "check.py"), str(folder)], capture_output=True, text=True)
    why = [x[6:].split(":")[0] for x in r.stdout.splitlines() if x.startswith("FAIL")]
    return name, bool(why), why[0] if why else (r.stderr.strip().splitlines() or ["not noticed"])[-1]


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(run, DAMAGE.items()))
    for name, caught, why in results:
        print(f"{'CAUGHT' if caught else 'MISSED'}  {name}  ({why})")
    missed = sum(not c for _, c, _ in results)
    print(f"\n{len(results) - missed} of {len(results)} caught")
    sys.exit(1 if missed else 0)
