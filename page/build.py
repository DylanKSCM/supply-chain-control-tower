#!/usr/bin/env python3
"""Build the morning page from the rules' own output.

    python page/build.py            writes docs/index.html

One file, no outside requests. The accuracy figures on the page are worked out here,
on twenty companies the rules were not tuned on, so they can't go out of date unnoticed.
"""
import datetime as dt
import json
import sys
import tempfile
from collections import Counter
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tower"), str(ROOT / "ai")]
from check import check  # noqa: E402
from facts import ident, sheet, stamp  # noqa: E402
from find import find, load, settings  # noqa: E402
from score import FIRST_UNSEEN, companies, score  # noqa: E402
from words import Words, dollars, many  # noqa: E402

KINDS = {"stock_does_not_add_up": ("stock count that doesn't add up", "stock counts that don't add up"),
         "receipt_entered_twice": ("receipt entered twice", "receipts entered twice"),
         "sales_feed_late": ("late sales feed", "late sales feeds"),
         "unknown_product": ("unknown product", "unknown products")}


def build():
    rules = settings()
    data = load(ROOT / "data" / "practice")
    found, w = find(data, rules), Words(data, rules)
    faults = [f for f in found if f["problem"] == "bad_data"]
    late = {f["store"] for f in faults if f["kind"] == "sales_feed_late"}
    doubtful = {(f["store"], f["sku"]) for f in faults if f["kind"] == "stock_does_not_add_up"}

    saved = json.loads((ROOT / "ai" / "answers.json").read_text(encoding="utf-8"))["page"]

    def help_with(f):
        """The assistant's answer, only if it fits today's facts and passes every check."""
        facts, a = sheet(f, w, late, doubtful), saved.get(ident(f))
        if not a or a["facts"] != stamp(facts):
            return ""
        if check(facts, a["answer"]):
            return '<p class="ai held">The AI draft for this one failed its fact check, so it isn\'t shown.</p>'
        a = {k: escape(v) for k, v in a["answer"].items()}
        to = facts["send_to"]
        return (f'<details class="ai"><summary>Explain and draft a message</summary><p>{a["explain"]}</p>'
                f'<p class="msg"><b>Draft to {escape(to)}</b><span>{a["message"]}</span></p>'
                f'<p><b>Check first:</b> {a["check_first"]}</p></details>')

    def row(f):
        warn = ""
        if f["problem"] == "will_run_out" and f["store"] in late:
            warn = "This store's sales feed is late, so check stock before acting."
        elif (f["store"], f["sku"]) in doubtful:
            warn = "This stock count doesn't add up, so check it before acting."
        return (f'<li data-region="{escape(w.region[f["store"]])}" data-value="{f["value"]}">'
                f'<span class="do">{escape(w.do(f))}</span><span class="worth">{dollars(f["value"])}</span>'
                f'<span class="why">{escape(w.why(f))}</span><span class="when">{w.when(f)}</span>'
                + (f'<span class="warn">{warn}</span>' if warn else "") + help_with(f) + "</li>")

    def section(ident, title, problem, tail, none):
        mine = [f for f in found if f["problem"] == problem]
        return (f'<section class="cd sec" id="{ident}"><h2>{title}</h2>'
                f'<p class="sum"><b class="count">{len(mine)}</b> to decide, <b class="total">{dollars(sum(f["value"] for f in mine))}</b> {tail}</p>'
                f'<ol class="list">{"".join(row(f) for f in mine)}</ol>'
                f'<p class="none" hidden>{none}</p><button class="more" type="button" hidden></button></section>')

    top = next(f for f in found if f["problem"] != "bad_data")
    counts = Counter(f["kind"] for f in faults)
    with tempfile.TemporaryDirectory() as tmp:
        n = 20
        total = sum((score(f, rules) for f in companies(range(FIRST_UNSEEN, FIRST_UNSEEN + n), tmp)), Counter())
    caught, missed = total["will_run_out", "caught"], total["will_run_out", "missed"]
    alarms, lost = total["will_run_out", "false"] / n, total["missing_shipment", "caught"]
    trust = (f"<p>Tested on {n} made-up companies it wasn't tuned on, this list caught {caught / (caught + missed):.0%} of coming "
             f"stockouts, with about {many(round(alarms), 'false alarm')} per company. So expect it to miss some.</p>"
             f"<p>It caught {lost} of {lost + total['missing_shipment', 'missed']} missing shipments, but those are easier: "
             f"the made-up records are tidier than real ones.</p>"
             f"<p>The explanations and draft messages were written by AI ahead of time. Each one shown passed an automatic check of "
             f"its numbers and names against the data. Nothing is sent.</p>")
    today = dt.date.fromisoformat(rules["today"])
    parts = {
        "<!--DATE-->": f"{today:%A, %B} {today.day}, {today.year}",
        "<!--REGIONS-->": "".join(f"<option>{escape(r)}</option>" for r in sorted(set(w.region.values()))),
        "<!--FIRST_DO-->": escape(w.do(top)),
        "<!--FIRST_WHY-->": f"{escape(w.why(top))} <b>Worth {dollars(top['value'])}.</b>",
        "<!--DATA_SUMMARY-->": f"{many(len(faults), 'data problem')} to fix across the company: " + ", ".join(many(counts[k], *KINDS[k]) for k in KINDS if counts[k]),
        "<!--DATA_ROWS-->": "".join(
            f"<li><b>{escape(w.store[f['store']])}{', ' + escape(w.product.get(f['sku'], f['sku'])) if f['sku'] else ''}:</b> "
            f"{escape(f['do'].replace(f['store'], 'this store'))}. {escape(f['if_you_wait'])}.</li>" for f in faults),
        "<!--SECTIONS-->": section("stockouts", "Shelves about to run out", "will_run_out", "in lost sales if you wait",
                                   "No shelves about to run out here.")
        + section("claims", "Missing shipments to claim", "missing_shipment", "to recover, at cost",
                  "No missing shipments here."),
        "<!--TRUST-->": trust,
    }
    kit = ROOT / "page" / "kit"
    page = (ROOT / "page" / "template.html").read_text(encoding="utf-8")
    for k, v in parts.items():
        if page.count(k) != 1:
            raise SystemExit(f"{k} should be in the template exactly once")
        page = page.replace(k, v)
    page = page.replace("/*KIT_CSS*/", "\n".join((kit / n).read_text(encoding="utf-8") for n in ("brand.css", "dashboard.css", "glass-motion.css")))
    return page.replace("/*KIT_JS*/", (kit / "motion.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    out = ROOT / "docs" / "index.html"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(build())
    print(f"wrote {out.relative_to(ROOT)} ({out.stat().st_size // 1024} KB)")
