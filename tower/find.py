#!/usr/bin/env python3
"""Find what needs a decision today and rank it: soonest first, then dollars.

    python tower/find.py                     reads data/practice, prints the top ten
    python tower/find.py --data DIR --out decisions.csv

It reads the company's files only. It never opens answer_key.csv or look_alikes.csv.
"""
import argparse
import csv
import datetime as dt
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = ("stores", "products", "opening_stock", "stock_today", "sales", "orders", "shipments", "shipment_lines", "receipts")
COLUMNS = ["rank", "days_left", "problem", "kind", "store", "sku", "shipment", "from_store", "units", "value", "do", "if_you_wait"]


def load(folder):
    data = {}
    for name in FILES:
        with open(Path(folder) / f"{name}.csv", encoding="utf-8", newline="") as f:
            data[name] = list(csv.DictReader(f))
    return data


def settings(style=None, path=ROOT / "tower" / "settings.json"):
    rules = json.loads(Path(path).read_text(encoding="utf-8"))
    return {**rules, **rules["styles"][style or rules["style"]]}


def find(data, rules):
    today = dt.date.fromisoformat(rules["today"])
    ago = lambda text: (today - dt.date.fromisoformat(text)).days
    products = {r["sku"]: r for r in data["products"]}
    district = {r["store"]: r["district"] for r in data["stores"]}
    stock = {(r["store"], r["sku"]): int(r["units"]) for r in data["stock_today"]}
    cost = lambda sku: float(products[sku]["unit_cost"])
    price = lambda sku: float(products[sku]["price"])
    found = []

    def add(problem, kind, store, days_left, units, value, do, wait, sku="", shipment="", from_store=""):
        found.append(dict(problem=problem, kind=kind, store=store, sku=sku, shipment=shipment, from_store=from_store,
                          days_left=days_left, units=units, value=round(value, 2), do=do, if_you_wait=wait))

    # 1. Can the data be trusted? This comes first because the other rules depend on it.
    sold = defaultdict(lambda: defaultdict(int))
    newest = {}
    for r in data["sales"]:
        n = ago(r["date"])
        newest[r["store"]] = min(n, newest.get(r["store"], n))
        if r["sku"] in products:
            sold[r["store"], r["sku"]][n] += int(r["units"])
        else:
            add("bad_data", "unknown_product", r["store"], 0, int(r["units"]), 0, f"Find out what {r['sku']} is and correct the sale",
                "Its sales stay out of every total", sku=r["sku"])
    behind = {s: newest.get(s, 999) for s in district}
    for s, n in behind.items():
        if n >= 2:
            add("bad_data", "sales_feed_late", s, 0, n, 0, f"Get the missing {n} days of sales for {s}",
                "Its stock and sales figures can't be compared")
    received, copies = {}, Counter()
    for r in data["receipts"]:
        line = (r["shipment"], r["store"], r["sku"])
        copies[line] += 1
        received[line] = int(r["units"])
        if copies[line] == 2:
            add("bad_data", "receipt_entered_twice", r["store"], 0, int(r["units"]), int(r["units"]) * cost(r["sku"]),
                "Remove the second entry", "Receipts stay overstated", sku=r["sku"], shipment=r["shipment"])
    books = {(r["store"], r["sku"]): int(r["units"]) for r in data["opening_stock"]}
    for (_, s, p), units in received.items():
        books[s, p] += units
    for pair, by_day in sold.items():
        books[pair] -= sum(by_day.values())
    for (s, p), units in books.items():
        off = stock[s, p] - units
        if off and behind[s] < 2:                         # a late feed already explains its store's gaps
            add("bad_data", "stock_does_not_add_up", s, 0, abs(off), abs(off) * cost(p), "Count this product in the store",
                f"The system shows {abs(off)} {'more' if off > 0 else 'fewer'} than the records support", sku=p)

    # 2. Shipments that aren't coming, or came short.
    lines = defaultdict(dict)
    for r in data["shipment_lines"]:
        lines[r["shipment"]][r["sku"]] = int(r["units"])
    trouble, arrived = set(), set()
    for r in data["shipments"]:
        ship, s, quiet = r["shipment"], r["store"], ago(r["last_scan_on"])
        gap = {p: u - received.get((ship, s, p), 0) for p, u in lines[ship].items() if u > received.get((ship, s, p), 0)}
        some = len(gap) < len(lines[ship]) or any(gap[p] < lines[ship][p] for p in gap)
        if not gap:
            arrived.add(r["order"])
            continue
        kind = None
        if r["status"] == "returned":
            kind = "returned"
        elif r["status"] == "in_transit" and quiet >= rules["no_movement_days"]:
            kind = "stuck"
        elif r["status"] == "delivered" and some:
            kind = "part_received"
        elif r["status"] == "delivered" and quiet >= rules["delivered_but_not_received_days"]:
            kind = "delivered_not_received"
        if kind:
            trouble.add(r["order"])
            units, value = sum(gap.values()), sum(u * cost(p) for p, u in gap.items())
            left = max(0, rules["days_to_claim"] - quiet)
            add("missing_shipment", kind, s, left, units, value,
                {"returned": "Claim it and reorder", "stuck": "Trace it with the carrier, then claim it",
                 "part_received": "Ask the store to recount, then claim what's missing",
                 "delivered_not_received": "Ask the store if it has the box, then claim it"}[kind],
                f"{left} day{'s' * (left != 1)} left to claim ${value:,.0f}", shipment=ship)

    # 3. Shelves that will be empty before the next delivery.
    due, rhythm = defaultdict(list), defaultdict(Counter)
    waits = []
    for r in data["orders"]:
        rhythm[r["store"]][ago(r["ordered_on"]) % 7] += 1
        waits.append((dt.date.fromisoformat(r["due_on"]) - dt.date.fromisoformat(r["ordered_on"])).days)
        if r["order"] not in trouble and r["order"] not in arrived:
            due[r["store"], r["sku"]].append(max(1, -ago(r["due_on"])))
    usual_wait = sorted(waits)[len(waits) // 2]
    next_order = {s: 7 - c.most_common(1)[0][0] for s, c in rhythm.items()}

    def rate(pair, days):
        skip = behind[pair[0]] if behind[pair[0]] >= 2 else 0       # days with no sales feed aren't days with no sales
        return [u for n, u in sold[pair].items() if skip <= n < skip + days]

    recent, usual = {}, {}
    for k in stock:
        month = rate(k, rules["sales_days_usual"])
        usual[k] = sum(month) / rules["sales_days_usual"]
        # One big sale isn't a trend: no single day counts for more than this.
        most = rules["one_day_limit"]
        recent[k] = sum(min(u, most) for u in rate(k, rules["sales_days_recent"])) / rules["sales_days_recent"]
    active = {k for k in stock if products[k[1]]["status"] == "active"}
    spare = defaultdict(list)
    for s, p in active:
        extra = stock[s, p] - max(recent[s, p], usual[s, p]) * rules["spare_cover_days"]
        if extra >= rules["spare_units"]:
            spare[district[s], p].append((extra, s))
    for s, p in sorted(active):
        wait = min(due[s, p]) if due[s, p] else next_order[s] + usual_wait
        pace = rules["trust_recent"] * recent[s, p] + (1 - rules["trust_recent"]) * usual[s, p]
        short = pace * wait - stock[s, p]
        if pace and short >= rules["short_units"]:
            givers = [x for x in sorted(spare[district[s], p], reverse=True) if x[1] != s]
            left = int(stock[s, p] / pace)
            units = round(short)
            add("will_run_out", "transfer" if givers else "order", s, left, units, units * price(p),
                f"Send {units} from {givers[0][1]}" if givers else f"Order {units} now, faster than usual",
                f"{'Empty now' if not stock[s, p] else 'Empty today' if left == 0 else f'Empty in {left} day' + 's' * (left > 1)}, "
                f"next delivery in {wait}: about {units} lost sales",
                sku=p, from_store=givers[0][1] if givers else "")

    # Soonest first, then dollars. Data problems sit on top: they decide how far to trust the rest.
    found.sort(key=lambda f: (f["problem"] != "bad_data", f["days_left"], -f["value"], f["store"], f["sku"], f["shipment"]))
    for n, f in enumerate(found, 1):
        f["rank"] = n
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, default=ROOT / "data" / "practice")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    found = find(load(a.data), settings())
    if a.out:
        with open(a.out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, COLUMNS, lineterminator="\n")
            w.writeheader()
            w.writerows(found)
    data = [f for f in found if f["problem"] == "bad_data"]
    print(f"Check the data first: {len(data)} problems. " + ", ".join(f"{n} {k.replace('_', ' ')}" for k, n in Counter(f["kind"] for f in data).items()))
    todo = [f for f in found if f["problem"] != "bad_data"]
    print(f"\n{len(todo)} decisions, worth ${sum(f['value'] for f in todo):,.0f}. The first ten:\n")
    for n, f in enumerate(todo[:10], 1):
        print(f"{n:>2}. {f['store']} {f['sku'] or f['shipment']:<7} ${f['value']:>7,.0f}  {f['do']}. {f['if_you_wait']}.")


if __name__ == "__main__":
    main()
