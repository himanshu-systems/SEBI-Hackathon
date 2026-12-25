"""Measure what stands under an answer when the law and a whole filing are searched together.

    python eval/together.py             development questions
    python eval/together.py -v          and one line for each question

People ask one question and expect one answer: "how long are promoters locked in" from the law, "who is the
registrar" from the filing, and "how many patents do we hold" from neither. Each question must be led by the right
side, list the passage that answers it, and show little of the other side. Uses the filing that eval/filing.py read.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]

from filing import library                              # noqa: E402
from ipo_setu.knowledge import answer, embedder         # noqa: E402


def rows(name: str) -> list[dict]:
    return [json.loads(line) for line in open(ROOT / "eval" / f"{name}.jsonl", encoding="utf-8")]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-v", action="store_true", dest="each")
    ap.add_argument("--held", action="store_true")
    ap.add_argument("--min-right", type=float, help="exit 1 when any share below falls under this")
    ap.add_argument("--where", type=Path, default=ROOT / "data" / "library" / "eval")
    a = ap.parse_args()
    embedder.get(wait=True)
    store, wid = library(a.where)
    law = {"n": 0, "led": 0, "files": 0}
    own = {"n": 0, "led": 0, "right": 0, "laws": 0}
    none = {"n": 0, "declined": 0}

    def look(q: str) -> tuple[dict, list, list]:
        got = answer.answer(q, store=store, workspace=wid, write=False)
        return got, *([s for s in got["sources"] if s["kind"] == k] for k in ("law", "document"))

    for r in rows("law_test" if a.held else "law_dev"):
        if r.get("expect"):
            got, _, files = look(r["q"])
            led = got["leads"] != "documents" and got["status"] == "answered"
            law["n"], law["led"], law["files"] = law["n"] + 1, law["led"] + led, law["files"] + len(files)
            if a.each and not led:
                print(f"  not led by the law: {r['q']}")
    for r in rows("filing"):
        if r["held"] != a.held:
            continue
        got, laws, files = look(r["q"])
        if r["must"] is None:
            none["n"], none["declined"] = none["n"] + 1, none["declined"] + (got["status"] == "not_covered")
            if a.each and got["status"] != "not_covered":
                print(f"  not declined: {r['q']}")
            continue
        right = any(re.search(r["must"], s["heading"].rsplit(" > ", 1)[-1] + "\n" + s["text"]) for s in files)
        led = got["leads"] == "documents"
        own["n"], own["led"], own["right"], own["laws"] = own["n"] + 1, own["led"] + led, own["right"] + right, own["laws"] + len(laws)
        if a.each and not (right and led):
            print(f"  {'' if led else 'not '}led by the filing, the right passage is {'' if right else 'not '}listed: {r['q']}")
    print(f"\nthe law and a 504-page filing searched together, {'held-out' if a.held else 'development'} questions")
    print(f"  about the law        {law['led']} of {law['n']} led by the law, with {law['files'] / law['n']:.1f} passages of the filing each")
    print(f"  about the company    {own['led']} of {own['n']} led by the filing, the right passage listed for {own['right']}, with {own['laws'] / own['n']:.1f} passages of law each")
    print(f"  answered by neither  {none['declined']} of {none['n']} declined")
    worst = min(law["led"] / law["n"], own["led"] / own["n"], own["right"] / own["n"], none["declined"] / none["n"])
    if a.min_right is not None and worst < a.min_right:
        print(f"\nFAILED: one of these shares is {worst:.0%}, below {a.min_right:.0%}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
