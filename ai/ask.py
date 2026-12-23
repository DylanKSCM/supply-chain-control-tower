#!/usr/bin/env python3
"""Get answers from Claude for every fact sheet, check them, and save them in ai/answers.json.

    pip install anthropic
    ant auth login            or set ANTHROPIC_API_KEY
    python ai/ask.py          only sheets with no answer, or whose facts changed
    python ai/ask.py --all    everything again
    python ai/ask.py --import page|traps FILE --by "how they were written"

This is the only file that calls an AI, and calls cost money. The page and the tests
use the saved answers. CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
"""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from check import LIMITS, check  # noqa: E402
from facts import ROOT, sheets, stamp  # noqa: E402

MODEL = "claude-opus-5-6"
SAVED = HERE / "answers.json"
SCHEMA = {"type": "object", "properties": {k: {"type": "string"} for k in LIMITS},
          "required": list(LIMITS), "additionalProperties": False}


def ask(client, facts):
    """One request for one decision. Returns None if there's no usable answer."""
    r = client.messages.create(
        model=MODEL, max_tokens=16000, system=(HERE / "prompt.md").read_text(encoding="utf-8"),
        messages=[{"role": "user", "content": json.dumps(facts, indent=1)}],
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}})
    if r.stop_reason != "end_turn":
        return None
    try:
        return json.loads(next(b.text for b in reversed(r.content) if b.type == "text"))
    except (StopIteration, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--import", dest="load", nargs=2, metavar=("GROUP", "FILE"))
    ap.add_argument("--by")
    a = ap.parse_args()
    traps = json.loads((HERE / "traps.json").read_text(encoding="utf-8"))
    groups = {"page": sheets(ROOT / "data" / "practice"), "traps": {c["id"]: c["facts"] for c in traps}}
    saved = json.loads(SAVED.read_text(encoding="utf-8")) if SAVED.exists() else {"page": {}, "traps": {}}
    if a.load:
        group, file = a.load
        new = json.loads(Path(file).read_text(encoding="utf-8"))
        if set(new) != set(groups[group]) or not a.by:
            raise SystemExit("the file must cover every sheet in the group, and --by must say how it was written")
        saved[group] = {k: {"facts": stamp(f), "by": a.by, "answer": new[k]} for k, f in groups[group].items()}
    else:
        import anthropic
        client = anthropic.Anthropic()
        todo = [(g, k, f) for g, facts in groups.items() for k, f in facts.items()
                if a.all or saved[g].get(k, {}).get("facts") != stamp(f)]
        with ThreadPoolExecutor(4) as pool:
            answers = list(pool.map(lambda t: ask(client, t[2]), todo))
        for (g, k, f), answer in zip(todo, answers):
            saved[g][k] = {"facts": stamp(f), "by": MODEL + ", API", "answer": answer}
    saved = {g: {k: saved[g][k] for k in facts if k in saved[g]} for g, facts in groups.items()}
    with open(SAVED, "w", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps(saved, indent=1, ensure_ascii=False) + "\n")
    for g, facts in groups.items():
        print(f"{g}: {sum(not check(f, saved[g][k]['answer']) for k, f in facts.items() if k in saved[g])} of {len(facts)} pass the fact check")


if __name__ == "__main__":
    main()
