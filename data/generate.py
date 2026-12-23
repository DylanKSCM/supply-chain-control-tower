#!/usr/bin/env python3
"""Build the made-up retailer: 90 days of orders, shipments, receipts, sales and stock.

    python data/generate.py                          the practice set, in data/practice
    python data/generate.py --seed 2 --out DIR       another company with different problems

How it works
1. Every store sells, reorders each week and receives deliveries. The books always balance:
   opening stock + receipts - sales = stock today.
2. Problems are planted in chosen places, along with look-alikes that are NOT problems.
3. Every other store and product is given enough stock to be healthy, but not too much.
4. audit() recomputes what is truly wrong from the full simulation. If that differs from the
   answer key in any way, nothing is written. So the key is complete, not just a list of plants.

Only the standard library is used, and only Random.random(), so results don't depend on the
Python version. Everything here is invented.
"""
import argparse
import csv
import datetime as dt
import math
import random
from pathlib import Path

TODAY = dt.date(2027, 3, 31)
DAYS = 90
START = TODAY - dt.timedelta(days=DAYS - 1)
STORES, PRODUCTS, CARRIED = 40, 120, 72
STORES_PER_DISTRICT, DISTRICTS_PER_REGION = 5, 2
CATEGORIES = [("Footwear", 38), ("Jackets", 55), ("Packs", 34), ("Drinkware", 9), ("Lighting", 14), ("Socks", 5)]
DISCONTINUED = 4            # products no longer reordered after day STOP_ORDERING
STOP_ORDERING = 60

# What counts as a problem. data/README.md explains these in words.
SHORT_UNITS = 3             # will run out: expected shortage before the next delivery, in units
EXCESS_COVER_DAYS = 45      # spare stock: more than this many days of sales...
EXCESS_UNITS = 10           # ...by at least this many units
UNRECEIVED_DAYS = 4         # delivered this many days ago and still not received
STUCK_DAYS = 6              # no carrier movement for this many days
USUAL_WAIT = 6              # days from order to delivery when nothing is on the way


class Dice:
    """Random choices built only on Random.random(), which is stable across Python versions."""

    def __init__(self, seed):
        self.r = random.Random(seed).random

    def whole(self, low, high):
        return low + int(self.r() * (high - low + 1))

    def pick(self, items):
        return items[int(self.r() * len(items))]

    def sample(self, items, n):
        pool, out = list(items), []
        if n > len(pool):
            raise ValueError(f"asked for {n} of {len(pool)}")
        for _ in range(n):
            out.append(pool.pop(int(self.r() * len(pool))))
        return out

    def poisson(self, mean):
        limit, k, p = math.exp(-mean), 0, 1.0
        while True:
            p *= self.r()
            if p <= limit:
                return k
            k += 1


def day(n):
    return (START + dt.timedelta(days=n)).isoformat()


LAST = DAYS - 1             # today, as a day number


class Company:
    def __init__(self, seed):
        self.d = Dice(seed)
        self.key = []                    # planted problems
        self.lookalikes = []             # planted things that are not problems
        self.make_catalog()
        self.simulate()
        self.plant()
        self.settle_stock()
        self.break_data()

    # --- the ordinary business ---------------------------------------------
    def make_catalog(self):
        d = self.d
        self.stores = []
        for i in range(STORES):
            district = i // STORES_PER_DISTRICT
            self.stores.append({"store": f"S{i + 1:03d}", "name": f"Store {i + 1:03d}",
                                "region": f"Region {district // DISTRICTS_PER_REGION + 1}",
                                "district": f"District {district + 1}"})
        self.products, self.popularity = [], []
        for i in range(PRODUCTS):
            category, base = CATEGORIES[i % len(CATEGORIES)]
            cost = round(base * (0.6 + 0.8 * d.r()), 2)
            self.products.append({"sku": f"P{i + 1:03d}", "name": f"{category} {i // len(CATEGORIES) + 1:02d}",
                                  "category": category, "unit_cost": cost, "price": round(cost * (1.7 + 0.6 * d.r()), 2),
                                  "status": "active"})
            self.popularity.append(0.08 + 0.75 * d.r() ** 2.2)
        self.ended = set(d.sample(range(PRODUCTS), DISCONTINUED))
        for p in self.ended:
            self.products[p]["status"] = "discontinued"
        self.pairs = []
        self.rate = {}
        for s in range(STORES):
            size = 0.6 + 0.9 * d.r()
            for p in sorted(d.sample(range(PRODUCTS), CARRIED)):
                self.pairs.append((s, p))
                self.rate[s, p] = self.popularity[p] * size
        self.carried = set(self.pairs)

    def simulate(self):
        d = self.d
        self.sold = {pair: [d.poisson(self.rate[pair]) for _ in range(DAYS)] for pair in self.pairs}
        self.shipments = []
        for s in range(STORES):
            mine = [p for p in range(PRODUCTS) if (s, p) in self.carried]
            for ordered in range(7 + s % 5, DAYS, 7):
                lines = {}
                for p in mine:
                    if p in self.ended and ordered >= STOP_ORDERING:
                        continue
                    units = sum(self.sold[s, p][ordered - 7:ordered])
                    if units:
                        lines[p] = units
                if not lines:
                    continue
                shipped = ordered + d.whole(1, 2)
                delivered = shipped + d.whole(2, 4)
                self.shipments.append({
                    "store": s, "ordered": ordered, "shipped": shipped, "due": ordered + USUAL_WAIT,
                    "delivered": delivered, "received": delivered + (1 if d.r() < 0.25 else 0),
                    "lines": lines, "short": {}, "trouble": None})
        for n, sh in enumerate(self.shipments):
            sh["id"] = f"SH{n + 1:04d}"
            sh["order"] = f"PO{n + 1:04d}"

    # --- problems and look-alikes ------------------------------------------
    def plant(self):
        d = self.d
        everyone = list(range(STORES))
        self.late_feed = d.sample(everyone, 3)
        rest = [s for s in everyone if s not in self.late_feed]
        ship_stores = d.sample(rest, 20)
        kinds = (["delivered_not_received"] * 6 + ["stuck"] * 4 + ["returned"] * 2 + ["part_received"] * 2
                 + ["just_delivered"] * 3 + ["late_but_moving"] * 3)
        for s, kind in zip(ship_stores, kinds):
            self.plant_shipment(s, kind)
        self.plant_stock([s for s in rest if s not in ship_stores])

    def plant_shipment(self, s, kind):
        d = self.d
        mine = [sh for sh in self.shipments if sh["store"] == s and sh["shipped"] <= LAST]
        if kind in ("delivered_not_received", "part_received", "returned"):
            sh = [x for x in mine if x["delivered"] <= LAST - UNRECEIVED_DAYS][-1]
        elif kind == "stuck":
            sh = [x for x in mine if x["shipped"] <= LAST - STUCK_DAYS - 1][-1]
        else:
            sh = mine[-1]
        sh["trouble"] = kind
        lost = dict(sh["lines"])
        if kind == "delivered_not_received":
            sh["received"] = None
        elif kind == "part_received":
            p = max(sh["lines"], key=lambda x: (sh["lines"][x], x))
            sh["lines"][p] += 6                          # a line big enough to matter
            sh["short"] = {p: 6}
            lost = {p: 6}
        elif kind == "returned":
            sh["received"] = None
            sh["scan"] = min(LAST, sh["delivered"] + d.whole(0, 2))
        elif kind == "stuck":
            sh["delivered"] = sh["received"] = None
            sh["scan"] = min(sh["shipped"] + 1, LAST - STUCK_DAYS)
        elif kind == "just_delivered":
            sh["shipped"] = min(sh["shipped"], LAST - 1)
            sh["delivered"], sh["received"] = LAST - d.whole(0, 1), None
            sh["delivered"] = max(sh["delivered"], sh["shipped"])
        else:                                            # late_but_moving
            sh["due"] = LAST - 1
            sh["ordered"] = min(sh["ordered"], sh["due"] - USUAL_WAIT)
            sh["shipped"] = min(sh["shipped"], LAST - 3)
            sh["delivered"] = sh["received"] = None
            sh["scan"] = LAST - d.whole(0, 1)
        entry = {"kind": kind, "store": s, "sku": None, "shipment": sh["id"], "units": sum(lost.values()),
                 "value": sum(self.products[p]["unit_cost"] * u for p, u in lost.items())}
        if kind in ("just_delivered", "late_but_moving"):
            self.lookalikes.append(entry)
        else:
            self.key.append({"problem": "missing_shipment", **entry})

    def plant_stock(self, stores):
        d = self.d
        self.by_store = {s: [sh for sh in self.shipments if sh["store"] == s] for s in range(STORES)}
        self.target = {}                                 # (store, product) -> stock today
        used = set()
        ships = {e["store"] for e in self.key + self.lookalikes}

        def candidates(low, high):
            return [(s, p) for s, p in self.pairs if s in stores and p not in self.ended
                    and low <= self.rate[s, p] <= high and self.wait(s, p) >= 5]

        short, tries = [], candidates(0.3, 1.2)
        for with_donor in [True] * 10 + [False] * 10:
            while True:
                s, p = tries.pop(int(d.r() * len(tries)))
                nearby = [x for x in range(STORES) if x != s and x not in ships and x not in self.late_feed
                          and self.stores[x]["district"] == self.stores[s]["district"]
                          and (x, p) in self.carried and (x, p) not in used and self.rate[x, p] < 0.6]
                if (s, p) in used or (with_donor and not nearby) or any(q == p for _, q in used):
                    continue
                if self.run_short(s, p):
                    break
            used.add((s, p))
            donor = d.pick(nearby) if with_donor else None
            if donor is not None:
                used.add((donor, p))
                self.target[donor, p] = math.ceil(self.rate[donor, p] * EXCESS_COVER_DAYS) + d.whole(22, 40)
            short.append((s, p, donor))
        self.short = short

        # Look-alike: one unusually big sale. It lifts the recent average, but demand hasn't changed.
        for s, p in d.sample([x for x in candidates(0.12, 0.6) if x not in used
                              and not any(q == x[1] for _, q in used)], 6):
            self.sold[s, p][LAST - d.whole(2, 9)] += d.whole(5, 10)
            used.add((s, p))
            self.lookalikes.append({"kind": "one_big_sale", "store": s, "sku": p, "shipment": None})

        # Look-alike: nearly empty, but the next delivery lands tomorrow and stock covers the wait.
        n = 0
        for s, p in d.sample([x for x in self.pairs if x[0] not in self.late_feed], len(self.pairs) - 3 * CARRIED):
            if n == 4:
                break
            if (s, p) in used or p in self.ended or not 0.3 <= self.rate[s, p] <= 1 or self.wait(s, p) > 1:
                continue
            left = self.least_left(s, p)
            if not self.rate[s, p] <= left <= 3:
                continue
            self.target[s, p] = left
            used.add((s, p))
            self.lookalikes.append({"kind": "low_but_delivery_due", "store": s, "sku": p, "shipment": None})
            n += 1
        # Look-alike: a lot of stock, but no store nearby is short of it.
        for s, p in d.sample([x for x in candidates(0.05, 0.6) if x not in used
                              and not any(q == x[1] for _, q in used)], 4):
            self.target[s, p] = math.ceil(self.rate[s, p] * EXCESS_COVER_DAYS) + d.whole(22, 40)
            used.add((s, p))
            self.lookalikes.append({"kind": "spare_but_nobody_short", "store": s, "sku": p, "shipment": None})
        # Look-alike: a discontinued product running down, as intended.
        ending = [x for x in self.pairs if x[1] in self.ended and x[0] in stores and self.least_left(*x) <= 2]
        for s, p in d.sample(ending, 3):
            self.target[s, p] = self.least_left(s, p)
            used.add((s, p))
            self.lookalikes.append({"kind": "discontinued_running_down", "store": s, "sku": p, "shipment": None})
        self.used = used

    def run_short(self, s, p):
        """Demand rises some days ago and the weekly order hasn't caught up. False if this store can't end up short."""
        d = self.d
        since, before = DAYS - d.whole(5, 16), self.sold[s, p][:]
        rate = self.rate[s, p] * (1.4 + 1.6 * d.r()) + 0.2
        for n in range(since, DAYS):
            self.sold[s, p][n] = d.poisson(rate)
        need, least = rate * self.wait(s, p), self.least_left(s, p)
        room = need - SHORT_UNITS - least                # how much more it could hold and still be short
        if room < 0.5:
            self.sold[s, p] = before
            return False
        self.rate[s, p] = rate
        self.target[s, p] = least + d.whole(0, int(room))
        return True

    # --- stock -------------------------------------------------------------
    def arrivals(self, s, p):
        """Units received, by day."""
        got = [0] * DAYS
        for sh in self.by_store[s]:
            if sh["received"] is not None and sh["received"] <= LAST and p in sh["lines"]:
                got[sh["received"]] += sh["lines"][p] - sh["short"].get(p, 0)
        return got

    def wait(self, s, p):
        """Days until this product can next arrive. Shipments in trouble don't count."""
        coming = [max(1, sh["due"] - LAST) for sh in self.shipments
                  if sh["store"] == s and p in sh["lines"] and sh["trouble"] in (None, "late_but_moving", "just_delivered")
                  and (sh["received"] is None or sh["received"] > LAST)]
        if coming:
            return min(coming)
        next_order = next(n for n in range(LAST + 1, LAST + 9) if (n - 7 - s % 5) % 7 == 0)
        return next_order - LAST + USUAL_WAIT

    def low_point(self, s, p, got):
        level = low = 0
        for n in range(DAYS):
            level += got[n] - self.sold[s, p][n]
            low = min(low, level)
        return low, level

    def least_left(self, s, p):
        """The least stock this store could hold today without having gone below zero."""
        low, change = self.low_point(s, p, self.arrivals(s, p))
        return change - low

    def settle_stock(self):
        """Choose each opening stock so today's stock is what it should be, and never negative."""
        d = self.d
        self.waits = {pair: self.wait(*pair) for pair in self.pairs}
        self.opening, self.today = {}, {}
        for s, p in self.pairs:
            rate = self.rate[s, p]
            got = self.arrivals(s, p)
            low, change = self.low_point(s, p, got)
            if (s, p) in self.target:
                want = self.target[s, p]
            elif p in self.ended:
                want = 0
            else:                                        # enough until the delivery, then up to two weeks more
                want = max(1, math.ceil(rate * self.waits[s, p] + d.r() * 14 * rate))
            self.opening[s, p] = max(want - change, -low)
            self.today[s, p] = self.opening[s, p] + change
        for s, p, donor in self.short:
            units = round(self.rate[s, p] * self.waits[s, p] - self.today[s, p])
            self.key.append({"problem": "will_run_out", "kind": "transfer" if donor is not None else "order",
                             "store": s, "sku": p, "shipment": None, "from_store": donor, "units": units,
                             "value": units * self.products[p]["price"], "rate": self.rate[s, p]})

    # --- the truth, worked out separately from the planting -------------------
    def audit(self):
        found = set()
        for sh in self.shipments:
            if sh["shipped"] > LAST:
                continue
            if sh["trouble"] == "returned":
                found.add(("missing_shipment", sh["id"]))
            elif sh["delivered"] is None:
                if LAST - sh["scan"] >= STUCK_DAYS:
                    found.add(("missing_shipment", sh["id"]))
            elif sh["received"] is None and LAST - sh["delivered"] >= UNRECEIVED_DAYS:
                found.add(("missing_shipment", sh["id"]))
            elif sh["short"]:
                found.add(("missing_shipment", sh["id"]))
        spare = {(s, p) for s, p in self.pairs if p not in self.ended
                 and self.today[s, p] - self.rate[s, p] * EXCESS_COVER_DAYS >= EXCESS_UNITS}
        for s, p in self.pairs:
            if p in self.ended:
                continue
            gap = self.rate[s, p] * self.waits[s, p] - self.today[s, p]
            if gap >= SHORT_UNITS:
                donors = {x for x, q in spare if q == p and x != s
                          and self.stores[x]["district"] == self.stores[s]["district"]}
                found.add(("will_run_out", s, p, min(donors) if len(donors) == 1 else (None if not donors else -1)))
            elif gap > 0:
                raise ValueError(f"store {s} product {p} is a borderline case the key doesn't mention")
        planted = {("missing_shipment", k["shipment"]) if k["problem"] == "missing_shipment"
                   else ("will_run_out", k["store"], k["sku"], k["from_store"])
                   for k in self.key if k["problem"] in ("missing_shipment", "will_run_out")}
        if found != planted:
            raise ValueError(f"answer key is wrong. Not in key: {sorted(map(str, found - planted))[:5]}. "
                             f"Not true: {sorted(map(str, planted - found))[:5]}")
        # The opposite check: things planted as look-alikes really are fine.
        listed = {(e["store"], e["sku"]) for e in self.lookalikes if e["kind"] == "spare_but_nobody_short"}
        donors = {(k["from_store"], k["sku"]) for k in self.key if k["problem"] == "will_run_out" and k["from_store"] is not None}
        if spare != listed | donors:
            raise ValueError(f"unexplained spare stock: {sorted(spare ^ (listed | donors))[:5]}")

    # --- data faults ---------------------------------------------------------
    def break_data(self):
        self.audit()                                     # the business is right before the data is broken
        d = self.d
        self.reported = dict(self.today)
        self.copied, self.stray = [], []
        clear = [x for x in self.pairs if x not in self.used and x[0] not in self.late_feed and x[1] not in self.ended]
        for n, (s, p) in enumerate(d.sample(clear, 5)):
            off = d.whole(5, 9)
            self.reported[s, p] += off if n % 2 or self.today[s, p] < off + 25 else -off
            self.key.append({"problem": "bad_data", "kind": "stock_does_not_add_up", "store": s, "sku": p, "shipment": None,
                             "units": abs(self.reported[s, p] - self.today[s, p]),
                             "value": abs(self.reported[s, p] - self.today[s, p]) * self.products[p]["unit_cost"]})
        touched = {(k["store"], k["sku"]) for k in self.key if k["problem"] == "bad_data"}
        good = [(sh, p) for sh in self.shipments if sh["received"] is not None and 30 <= sh["received"] <= LAST
                and not sh["trouble"] and sh["store"] not in self.late_feed
                for p, u in sh["lines"].items() if u >= 5 and (sh["store"], p) not in touched and (sh["store"], p) not in self.used]
        for sh, p in d.sample(good, 3):
            self.copied.append((sh["id"], p))
            self.key.append({"problem": "bad_data", "kind": "receipt_entered_twice", "store": sh["store"], "sku": p,
                             "shipment": sh["id"], "units": sh["lines"][p],
                             "value": sh["lines"][p] * self.products[p]["unit_cost"]})
        for n, s in enumerate(d.sample([x for x in range(STORES) if x not in self.late_feed], 2)):
            row = (d.whole(60, LAST), s, f"P{900 + n}", d.whole(1, 3))
            self.stray.append(row)
            self.key.append({"problem": "bad_data", "kind": "unknown_product", "store": s, "sku": row[2], "shipment": None,
                             "units": row[3], "value": 0})
        for s in self.late_feed:
            gone = [(p, sum(self.sold[s, p][-2:])) for q, p in self.pairs if q == s]
            self.key.append({"problem": "bad_data", "kind": "sales_feed_late", "store": s, "sku": None, "shipment": None,
                             "units": sum(u for _, u in gone),
                             "value": sum(u * self.products[p]["price"] for p, u in gone)})

    # --- files -----------------------------------------------------------------
    def status(self, sh):
        if sh["trouble"] == "returned":
            return "returned", sh["scan"]
        if sh["delivered"] is not None and sh["delivered"] <= LAST:
            return "delivered", sh["delivered"]
        return "in_transit", sh.get("scan", min(LAST, max(sh["shipped"], LAST - 1)))

    def write(self, out):
        out.mkdir(parents=True, exist_ok=True)
        S, P = (lambda s: self.stores[s]["store"]), (lambda p: self.products[p]["sku"] if isinstance(p, int) else p)

        def save(name, head, rows):
            with open(out / name, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f, lineterminator="\n")
                w.writerow(head)
                w.writerows(rows)

        save("stores.csv", ["store", "name", "region", "district"], [list(x.values()) for x in self.stores])
        save("products.csv", ["sku", "name", "category", "unit_cost", "price", "status"],
             [[x["sku"], x["name"], x["category"], f"{x['unit_cost']:.2f}", f"{x['price']:.2f}", x["status"]] for x in self.products])
        save("opening_stock.csv", ["store", "sku", "units"], [[S(s), P(p), self.opening[s, p]] for s, p in self.pairs])
        save("stock_today.csv", ["store", "sku", "units"], [[S(s), P(p), self.reported[s, p]] for s, p in self.pairs])
        sales = [(n, S(s), P(p), self.sold[s, p][n]) for s, p in self.pairs for n in range(DAYS)
                 if self.sold[s, p][n] and not (s in self.late_feed and n > LAST - 2)]
        sales += [(n, S(s), sku, u) for n, s, sku, u in self.stray]
        save("sales.csv", ["date", "store", "sku", "units"], [[day(n), s, p, u] for n, s, p, u in sorted(sales)])
        save("orders.csv", ["order", "store", "sku", "units", "ordered_on", "due_on"],
             [[sh["order"], S(sh["store"]), P(p), u, day(sh["ordered"]), day(sh["due"])]
              for sh in self.shipments for p, u in sorted(sh["lines"].items())])
        gone = [sh for sh in self.shipments if sh["shipped"] <= LAST]
        save("shipments.csv", ["shipment", "order", "store", "shipped_on", "due_on", "status", "last_scan_on"],
             [[sh["id"], sh["order"], S(sh["store"]), day(sh["shipped"]), day(sh["due"]), self.status(sh)[0],
               day(self.status(sh)[1])] for sh in gone])
        save("shipment_lines.csv", ["shipment", "sku", "units"],
             [[sh["id"], P(p), u] for sh in gone for p, u in sorted(sh["lines"].items())])
        rows = []
        for sh in gone:
            if sh["received"] is None or sh["received"] > LAST:
                continue
            for p, u in sorted(sh["lines"].items()):
                got = u - sh["short"].get(p, 0)
                if got:
                    rows += [[day(sh["received"]), sh["id"], S(sh["store"]), P(p), got]] * (2 if (sh["id"], p) in self.copied else 1)
        rows.sort()
        save("receipts.csv", ["receipt", "received_on", "shipment", "store", "sku", "units"],
             [[f"R{n + 1:05d}"] + r for n, r in enumerate(rows)])

        key = sorted(self.key, key=lambda k: (k["problem"], k["kind"], S(k["store"]), str(k["sku"])))
        save("answer_key.csv", ["id", "problem", "kind", "store", "sku", "shipment", "from_store", "units", "value", "daily_demand"],
             [[f"K{n + 1:02d}", k["problem"], k["kind"], S(k["store"]), "" if k["sku"] is None else P(k["sku"]), k["shipment"] or "",
               "" if k.get("from_store") is None else S(k["from_store"]), k["units"], f"{k['value']:.2f}",
               f"{k['rate']:.4f}" if "rate" in k else ""] for n, k in enumerate(key)])
        look = sorted(self.lookalikes, key=lambda k: (k["kind"], S(k["store"]), str(k["sku"])))
        save("look_alikes.csv", ["id", "kind", "store", "sku", "shipment"],
             [[f"L{n + 1:02d}", k["kind"], S(k["store"]), "" if k["sku"] is None else P(k["sku"]), k["shipment"] or ""]
              for n, k in enumerate(look)])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "practice")
    a = ap.parse_args()
    c = Company(a.seed)
    c.write(a.out)
    print(f"seed {a.seed}: {len(c.key)} problems and {len(c.lookalikes)} look-alikes written to {a.out}")


if __name__ == "__main__":
    main()
