"""Turns findings into plain sentences, for the page and for the AI assistant."""
import datetime as dt


def many(n, one, more=None):
    return f"{n:,} {one if n == 1 else more or one + 's'}"


def dollars(x):
    return f"${x:,.0f}"


class Words:
    """Turns a finding into sentences a person can act on."""

    def __init__(self, data, rules):
        self.today = dt.date.fromisoformat(rules["today"])
        self.store = {r["store"]: r["name"] for r in data["stores"]}
        self.region = {r["store"]: r["region"] for r in data["stores"]}
        self.product = {r["sku"]: r["name"] for r in data["products"]}
        self.scan = {r["shipment"]: r["last_scan_on"] for r in data["shipments"]}

    def do(self, f):
        s, ship, n = self.store[f["store"]], f["shipment"], f["units"]
        if f["kind"] == "transfer":
            return f"Send {many(n, 'unit')} of {self.product[f['sku']]} from {self.store[f['from_store']]} to {s}"
        if f["kind"] == "order":
            return f"Rush an order of {many(n, 'unit')} of {self.product[f['sku']]} to {s}"
        return {"stuck": f"Trace shipment {ship} to {s}, then claim it",
                "returned": f"Claim shipment {ship} and reorder it for {s}",
                "delivered_not_received": f"Ask {s} if it has shipment {ship}, then claim it",
                "part_received": f"Ask {s} to recount shipment {ship}, then claim {many(n, 'missing unit')}"}[f["kind"]]

    def why(self, f):
        if f["problem"] == "will_run_out":
            return f["if_you_wait"].replace(", next delivery in ", ". Next delivery in ").replace(
                ": about ", " days. About ").replace("in 1 days", "in 1 day") + "."
        ago = many((self.today - dt.date.fromisoformat(self.scan[f["shipment"]])).days, "day")
        return {"stuck": f"No movement for {ago}.", "returned": f"Sent back {ago} ago.",
                "delivered_not_received": f"Delivered {ago} ago, never received.",
                "part_received": f"Delivered {ago} ago, but came up short."}[f["kind"]]

    def when(self, f):
        n = f["days_left"]
        if f["problem"] == "will_run_out":
            text = "Empty now" if f["if_you_wait"].startswith("Empty now") else "Empty today" if n == 0 else f"{many(n, 'day')} left"
            return f'<span class="{"pr2" if n <= 1 else "pa2" if n <= 3 else "calm"}">{text}</span>'
        return f'<span class="{"pr2" if n <= 3 else "pa2" if n <= 7 else "calm"}">{many(n, "day")} to claim</span>'
