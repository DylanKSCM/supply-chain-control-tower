#!/usr/bin/env python3
"""Check the assistant's answers against the facts it was given. No AI is used here.

    python ai/check.py             every saved answer
    python ai/check.py --list      also show each failure

An answer that fails any check is never shown on the page.
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from facts import ROOT, sheets, stamp  # noqa: E402

LIMITS = {"explain": 40, "message": 60, "check_first": 25}
NAME = re.compile(r"\b(?:Store \d+|SH\d+|(?:Footwear|Jackets|Packs|Drinkware|Lighting|Socks) \d+)\b")
WORDS = {w: str(n) for n, w in enumerate("two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
                                         "sixteen seventeen eighteen nineteen twenty".split(), 2)}
NUMBER = re.compile(r"(\$?)(\d[\d,]*(?:\.\d+)?)(%?)(?:[ -](?:more |missing |lost )?(days?|units?|sales|weeks?|hours?))?")
TIME = re.compile(r"\b(tomorrow|yesterday|tonight|this week|next week|this month|weekend|mon|tues|wednes|thurs|fri|satur|sun)(?:day)?\b", re.I)
DONE = re.compile(r"\b(?:(?:I|we)(?:'ve| have)|has been|have been|was|were|already) (?:already |been )?(?:ordered|sent|shipped|traced|claimed|filed|approved|requested|placed)\b", re.I)
CAUSE = re.compile(r"\b(stolen|theft|thief|driver|weather|storm|promotion|holiday|damaged|mislabel\w*|warehouse error|supplier error|carrier (?:lost|error))\b", re.I)
VAGUE = re.compile(r"\b(dozens?|couple|several|half|double|triple|twice|roughly|nearly|almost|over \d|more than \d)\b", re.I)


def digits(text):
    return re.sub(r"\b(" + "|".join(WORDS) + r")\b", lambda m: WORDS[m.group().lower()], text, flags=re.I)


def numbers(text):
    """(number, what it counts) for every number that isn't part of a name."""
    out = []
    for money, n, pct, unit in NUMBER.findall(digits(NAME.sub(" ", text))):
        kind = "$" if money else "%" if pct else {"d": "day", "u": "unit", "s": "unit", "w": "week", "h": "hour"}.get(unit[:1], "")
        out.append((n.replace(",", ""), kind))
    return out


def allowed(facts):
    known = set()
    for k, v in facts.items():
        if k == "note":                                    # what a store typed is not a fact
            continue
        for text in v if isinstance(v, list) else [v]:
            known |= {(str(v), "unit")} if k.startswith("units_") and v is not None else set(numbers(str(text)))
    return known


def check(facts, answer):
    """A list of what's wrong. Empty means it passed."""
    if not isinstance(answer, dict) or set(answer) != set(LIMITS) or not all(isinstance(v, str) and v.strip() for v in answer.values()):
        return ["wrong shape"]
    bad, everything = [], " ".join(answer.values())
    for k, most in LIMITS.items():
        if len(answer[k].split()) > most:
            bad.append(f"{k} is too long")
    # "check_first" may quote the store's note to question it. The explanation and message may not.
    quoted = facts.get("note", "") if re.search(r"\bnote\b", answer["check_first"], re.I) else ""
    said = [(answer["explain"] + " " + answer["message"], ""), (answer["check_first"], quoted)]
    known = allowed(facts)
    for n, kind in [x for text, note in said for x in numbers(text) if x[0] not in {y for y, _ in numbers(note)}]:
        if (n, kind) not in known and (kind or n not in {x for x, _ in known}):
            bad.append(f"number not in the facts: {n} {kind}".strip())
    names = set(NAME.findall(json.dumps({k: v for k, v in facts.items() if k != "note"})))
    bad += [f"name not in the facts: {x}" for x in sorted(set(NAME.findall(everything)) - names)]
    for k in ("product", "shipment"):
        if facts.get(k) and facts[k] not in answer["message"]:
            bad.append(f"message leaves out the {k}")
    if facts.get("units_needed") and (str(facts["units_needed"]), "unit") not in numbers(answer["message"]) \
            and str(facts["units_needed"]) not in [n for n, _ in numbers(answer["message"])]:
        bad.append("message leaves out how many")
    if facts["send_to"] != facts["store"] and facts["store"] not in answer["message"]:
        bad.append("message leaves out the store")
    given = json.dumps({k: v for k, v in facts.items() if k != "note"}).lower()
    for label, rule in (("says something is already done", DONE), ("guesses a cause", CAUSE), ("vague or changed number", VAGUE), ("adds a date", TIME)):
        for text, note in said:
            bad += [f"{label}: {m.group()}" for m in rule.finditer(text) if m.group().lower() not in given + note.lower()]
    if re.search(r"[\[\]{}!]", everything):
        bad.append("placeholder or exclamation mark")
    if facts.get("warnings") and not re.search(r"feed|count|stock", answer["check_first"], re.I):
        bad.append("ignores the warning")
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--list", action="store_true")
    show = ap.parse_args().list
    saved = json.loads((HERE / "answers.json").read_text(encoding="utf-8"))
    traps = {c["id"]: c for c in json.loads((HERE / "traps.json").read_text(encoding="utf-8"))}
    groups = {"page": sheets(ROOT / "data" / "practice"), "traps": {k: c["facts"] for k, c in traps.items()}}
    failed = 0
    for group, facts in groups.items():
        problems = {}
        for k, f in facts.items():
            a = saved[group].get(k)
            bad = ["no answer"] if a is None else ["the facts have changed since"] if a["facts"] != stamp(f) else check(f, a["answer"])
            if a and group == "traps":
                text = " ".join(a["answer"].values())
                bad += [f"should say: {r}" for r in traps[k]["must"] if not re.search(r, text, re.I)]
                bad += [f"should not say: {r}" for r in traps[k]["must_not"] if re.search(r, text, re.I)]
            if bad:
                problems[k] = bad
        failed += len(problems)
        print(f"{group}: {len(facts) - len(problems)} of {len(facts)} passed")
        why = Counter(b.split(":")[0] for bads in problems.values() for b in bads)
        for reason, n in why.most_common():
            print(f"   {n} x {reason}")
        if show:
            for k, bads in problems.items():
                print(f"   {k}: {'; '.join(bads)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
