"""Questions about what SEBI has decided to change, and from when.

    python eval/changes.py                 development set (tune against this one)
    python eval/changes.py --set test      written together with it and kept apart: run it to measure, do not tune on it
    python eval/changes.py --misses        also list what went wrong

"expect" names the changes in data/policy/changes.json that belong in the answer, the one that must not be missing first.
"*" stands for all of them together, "when" for SEBI's words on when they apply, "paper" for the consultation paper, and an
empty list for a question about today's rules, which must not be answered with what may come.

A question passes when that is shown, and at most one change nobody asked about.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipo_setu.knowledge import embedder, quote            # noqa: E402
from ipo_setu.knowledge.answer import answer              # noqa: E402
from ipo_setu.policy import registry                      # noqa: E402

KINDS = {"one": "about one change or a few", "*": "what changes altogether", "when": "from when", "paper": "what the paper proposed", "": "about today's rules"}


def passes(expect: list[str], got: dict) -> bool:
    if not expect:
        return got["leads"] != "coming"
    return got["status"] == "answered" and any(_shows(e, expect, got) for e in (expect if {"*", "when", "paper"} & set(expect) else expect[:1]))


def _shows(what: str, expect: list[str], got: dict) -> bool:
    shown, all_ = [c["id"] for c in got["coming"]], {c["id"] for c in registry.changes() if not c["notified"]}
    if what == "*":
        return set(shown) == all_
    first = got["sources"][0] if got["sources"] else {"status": "", "text": "", "quote": []}
    if what == "when":
        said = quote.flat(quote.excerpt(first["text"], first["quote"]))
        return quote.flat(registry.transition()["quote"]) in said
    if what == "paper":
        return first["status"] == "proposed"
    return what in shown and len(set(shown) - set(expect)) <= 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", choices=["dev", "test"], default="dev")
    ap.add_argument("--misses", action="store_true")
    ap.add_argument("--min", type=float, default=0.0, help="fail below this share of right answers")
    a = ap.parse_args()
    model = embedder.get(wait=True)
    items = [json.loads(line) for line in open(ROOT / "eval" / f"changes_{a.set}.jsonl", encoding="utf-8")]
    right, wrong = defaultdict(list), []
    for i in items:
        got = answer(i["q"], write=False)
        ok = passes(i["expect"], got)
        kind = next((e for e in i["expect"] if e in KINDS), "one" if i["expect"] else "")
        right[kind].append(ok)
        if not ok:
            wrong.append((i, got))
    print(f"\n{a.set} set, {'with the meaning model' if model else 'by words only'}")
    for kind, name in KINDS.items():
        if kind in right:
            print(f"  {name:28} {sum(right[kind]):3} of {len(right[kind])}")
    if a.misses:
        for i, got in wrong:
            print(f"  - {i['q']}  read as: {got['understoodAs'] or 'typed'}\n      wanted {i['expect']}, got {got['status']}, leads with {got['leads']}, "
                  f"changes {[c['id'] for c in got['coming']][:6]}, first {(got['sources'] or [{'short': '-', 'ref': ''}])[0]['short']} {(got['sources'] or [{'ref': ''}])[0]['ref']}")
    share = sum(map(sum, right.values())) / len(items)
    print(f"  right {share:.0%} of {len(items)}")
    if share < a.min:
        print("  below the limit")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
