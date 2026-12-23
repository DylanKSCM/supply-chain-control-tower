#!/usr/bin/env python3
"""Check a generated data set from its files alone. It shares no code with generate.py.

    python data/check.py                 checks data/practice, and that it rebuilds identically
    python data/check.py DIR             checks another folder

Exit code 0 means every check passed.
"""
import csv
import datetime as dt
import filecmp
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
TODAY = dt.date(2027, 3, 31)
FAILED = []


def ok(name, good, detail=""):
    print(("PASS  " if good else "FAIL  ") + name + ("" if good else f": {detail}"))
    if not good:
        FAILED.append(name)


def check(folder):
    def read(name):
        with open(folder / f"{name}.csv", encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    ago = lambda s: (TODAY - dt.date.fromisoformat(s)).days
    stores = {r["store"]: r for r in read("stores")}
    products = {r["sku"]: r for r in read("products")}
    opening = {(r["store"], r["sku"]): int(r["units"]) for r in read("opening_stock")}
    today = {(r["store"], r["sku"]): int(r["units"]) for r in read("stock_today")}
    sales, orders, shipments = read("sales"), read("orders"), {r["shipment"]: r for r in read("shipments")}
    sent, receipts, key, look = read("shipment_lines"), read("receipts"), read("answer_key"), read("look_alikes")

    def keyed(kind):
        return {(k["store"], k["sku"]) for k in key if k["kind"] == kind}

    # Every row points at something real, except the two planted strays.
    ok("same stores and products in opening and closing stock", opening.keys() == today.keys())
    stray = {(r["store"], r["sku"]) for r in sales if r["sku"] not in products}
    ok("the only unknown products are the planted ones", stray == keyed("unknown_product"), stray)
    ok("orders, shipments and receipts point at real stores, products and orders",
       all((r["store"], r["sku"]) in opening for r in orders + receipts)
       and {s["order"] for s in shipments.values()} <= {o["order"] for o in orders}
       and all(r["shipment"] in shipments for r in sent + receipts))
    ordered = {(o["order"], o["sku"]): int(o["units"]) for o in orders}
    ok("each shipment carries exactly what was ordered",
       all(ordered.get((shipments[r["shipment"]]["order"], r["sku"])) == int(r["units"]) for r in sent)
       and Counter(r["shipment"] for r in sent) == Counter({s: sum(1 for o in ordered if o[0] == v["order"]) for s, v in shipments.items()}))
    ok("no unit counts are zero or negative", all(int(r["units"]) > 0 for r in sales + orders + sent + receipts))
    ok("no stock figure is negative", min(opening.values()) >= 0 and min(today.values()) >= 0)

    # Dates run forwards and nothing happens after today.
    when = {o["order"]: o["ordered_on"] for o in orders}
    ok("dates run in order: ordered, shipped, scanned, received, today",
       all(when[s["order"]] <= s["shipped_on"] <= s["last_scan_on"] <= TODAY.isoformat() for s in shipments.values())
       and all(shipments[r["shipment"]]["last_scan_on"] <= r["received_on"] <= TODAY.isoformat() for r in receipts)
       and all(ago(r["date"]) in range(90) for r in sales))
    ok("only delivered shipments were received", all(shipments[r["shipment"]]["status"] == "delivered" for r in receipts))

    # Copies of a receipt line.
    seen = Counter((r["shipment"], r["store"], r["sku"]) for r in receipts)
    ok("the only receipts entered twice are the planted ones",
       {(s, p) for (_, s, p), n in seen.items() if n > 1} == keyed("receipt_entered_twice"))

    # Late sales feeds: a store with no sales at all on the last two days.
    last = defaultdict(lambda: 999)
    for r in sales:
        last[r["store"]] = min(last[r["store"]], ago(r["date"]))
    late = {s for s in stores if last[s] >= 2}
    ok("the only late sales feeds are the planted ones", late == {s for s, _ in keyed("sales_feed_late")}, late)

    # The books: opening stock + receipts - sales = stock today, for every store and product.
    moves = defaultdict(lambda: defaultdict(int))
    counted = set()
    for r in receipts:
        line = (r["shipment"], r["store"], r["sku"])
        if line not in counted:                               # count a copied receipt once
            counted.add(line)
            moves[r["store"], r["sku"]][ago(r["received_on"])] += int(r["units"])
    for r in sales:
        moves[r["store"], r["sku"]][ago(r["date"])] -= int(r["units"])
    off = {k for k in opening if opening[k] + sum(moves[k].values()) != today[k]}
    on_time = {k for k in off if k[0] not in late}
    ok(f"the books balance for all {len(opening):,} store and product pairs, except the planted ones",
       on_time == keyed("stock_does_not_add_up"), sorted(on_time ^ keyed("stock_does_not_add_up"))[:5])
    missing = defaultdict(int)
    for s, p in off - on_time:
        missing[s] += opening[s, p] + sum(moves[s, p].values()) - today[s, p]
    ok("at stores with a late feed, the gap is exactly the missing sales",
       all(missing[k["store"]] == int(k["units"]) for k in key if k["kind"] == "sales_feed_late"))
    below = []
    for k in opening:
        level = opening[k]
        for n in range(89, -1, -1):
            level += moves[k].get(n, 0)
            if level < 0:
                below.append((k, n))
                break
    ok("no shelf ever went below zero", not below, below[:3])

    # Missing shipments, worked out again from the files.
    received = {(r["shipment"], r["sku"]): int(r["units"]) for r in receipts}
    gone = set()
    lines = defaultdict(dict)
    for r in sent:
        lines[r["shipment"]][r["sku"]] = int(r["units"])
    for ship, s in shipments.items():
        gap = sum(u - received.get((ship, p), 0) for p, u in lines[ship].items())
        any_in = any((ship, p) in received for p in lines[ship])
        quiet = ago(s["last_scan_on"])
        if s["status"] == "returned" or (s["status"] == "in_transit" and quiet >= 6) \
                or (s["status"] == "delivered" and gap and (any_in or quiet >= 4)):
            gone.add((ship, gap))
    want = {(k["shipment"], int(k["units"])) for k in key if k["problem"] == "missing_shipment"}
    ok("missing shipments in the key match the files, units included", gone == want, gone ^ want)

    # Stores that will run out. The key gives the true daily demand, so the shortage can be worked out again.
    short = [k for k in key if k["problem"] == "will_run_out"]
    lost, full = {g for g, _ in gone}, set()
    for ship, s in shipments.items():
        if all((ship, p) in received for p in lines[ship]):
            full.add(s["order"])
    lost_orders = {shipments[g]["order"] for g in lost}
    weekday = {o["store"]: ago(o["ordered_on"]) % 7 for o in orders if ago(o["ordered_on"]) > 20}
    due = defaultdict(list)
    for o in orders:
        if o["order"] not in full | lost_orders:
            due[o["store"], o["sku"]].append(max(1, -ago(o["due_on"])))

    def gap(k):
        pair = (k["store"], k["sku"])
        wait = min(due[pair]) if due[pair] else 7 - weekday[k["store"]] + 6
        return float(k["daily_demand"]) * wait - today[pair]

    ok("every store in the key really is at least 3 units short before its next delivery",
       all(gap(k) > 2.99 and abs(gap(k) - int(k["units"])) <= 0.51 for k in short),
       [(k["id"], round(gap(k), 2)) for k in short if gap(k) <= 2.99][:5])
    seen_sales = sum(int(r["units"]) for r in sales for k in short if (r["store"], r["sku"]) == (k["store"], k["sku"]) and ago(r["date"]) < 5)
    true_sales = sum(float(k["daily_demand"]) for k in short) * 5
    ok("the demand stated in the key matches recent sales", abs(seen_sales - true_sales) < 4 * true_sales ** 0.5,
       f"{seen_sales} sold, {true_sales:.0f} expected")
    ok("each suggested transfer is within one district, and the sending store has spare",
       all(stores[k["from_store"]]["district"] == stores[k["store"]]["district"]
           and today[k["from_store"], k["sku"]] > today[k["store"], k["sku"]] + int(k["units"])
           for k in short if k["from_store"]))
    problems = {(k["store"], k["sku"], k["shipment"]) for k in key}
    ok("no look-alike is also in the answer key", not problems & {(l["store"], l["sku"], l["shipment"]) for l in look})
    ok("ids are unique", len({k["id"] for k in key}) == len(key) and len({l["id"] for l in look}) == len(look))

    return Counter(k["problem"] for k in key)


def main():
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "practice"
    counts = check(folder)
    if len(sys.argv) == 1:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, str(HERE / "generate.py"), "--out", tmp], check=True, stdout=subprocess.DEVNULL)
            names = sorted(p.name for p in folder.glob("*.csv"))
            same = names == sorted(p.name for p in Path(tmp).glob("*.csv")) and all(
                filecmp.cmp(folder / n, Path(tmp) / n, shallow=False) for n in names)
        ok("rebuilding gives byte-for-byte the same files", same)
    print(f"\n{'FAILED: ' + str(len(FAILED)) if FAILED else 'All checks passed.'}  Planted: {dict(counts)}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
