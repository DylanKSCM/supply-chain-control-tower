"""Builds the fact sheet the assistant gets for each decision. It sees nothing else."""
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tower"))
from find import find, load, settings  # noqa: E402
from words import Words, dollars, many  # noqa: E402

UNKNOWN = {
    "order": ["what a rush order would cost", "whether sales will keep up this pace"],
    "transfer": ["what the transfer would cost", "whether sales will keep up this pace"],
    "stuck": ["where the shipment is now"],
    "returned": ["why it was sent back"],
    "delivered_not_received": ["whether the store has the box"],
    "part_received": ["whether the missing units were left out or miscounted"],
}


def sheet(f, w, late=(), doubtful=()):
    """One decision as a fact sheet."""
    store, kind = w.store[f["store"]], f["kind"]
    facts = {"decision": w.do(f), "situation": w.why(f)}
    if f["problem"] == "will_run_out":
        facts.update(store=store, product=w.product[f["sku"]], units_needed=f["units"],
                     worth=f"{dollars(f['value'])} in lost sales",
                     send_to=w.store[f["from_store"]] if kind == "transfer" else "the buyer")
        if kind == "transfer":
            facts["from_store"] = w.store[f["from_store"]]
        if f["store"] in late:
            facts["warnings"] = ["This store's sales feed is late, so its stock figure may be wrong."]
        elif (f["store"], f["sku"]) in doubtful:
            facts["warnings"] = ["This stock count doesn't add up, so it may be wrong."]
    else:
        facts.update(store=store, shipment=f["shipment"], units_missing=f["units"],
                     worth=f"{dollars(f['value'])} at cost", time_left_to_claim=many(f["days_left"], "day"),
                     send_to={"stuck": "the carrier", "returned": "the supplier"}.get(kind, store))
    facts["not_known"] = UNKNOWN[kind]
    return facts


def sheets(folder):
    """{id: fact sheet} for every decision in a company's data."""
    data, rules = load(folder), settings()
    found, w = find(data, rules), Words(data, rules)
    late = {f["store"] for f in found if f["kind"] == "sales_feed_late"}
    doubtful = {(f["store"], f["sku"]) for f in found if f["kind"] == "stock_does_not_add_up"}
    return {ident(f): sheet(f, w, late, doubtful) for f in found if f["problem"] != "bad_data"}


def ident(f):
    return f["shipment"] or f"{f['store']}-{f['sku']}"


def stamp(facts):
    """Changes if any fact changes, so an old answer can't be shown beside new facts."""
    return hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()[:12]
