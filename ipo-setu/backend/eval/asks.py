"""Questions as people type them: in everyday words of ten Indian languages, misspelt, half in Hindi, about the meaning
of a term, or about something else.

    python eval/asks.py                 development set (tune against this one)
    python eval/asks.py --set test      written from the law before anything was tried on it; used since to find faults
    python eval/asks.py --set faq       held-out set: questions other people wrote, from public pages (see "from")
    python eval/asks.py --misses        also list what went wrong

A question the law covers passes when it is answered and the expected provision is among the first three; one that
asks what a term means, when its definition comes first. A question about something else passes when it is declined.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipo_setu.knowledge import embedder, law as L          # noqa: E402
from ipo_setu.knowledge.answer import rules_answer        # noqa: E402

KINDS = {"faq": "from public question pages, in English", "translated": "the same, in ten Indian languages",
         "everyday": "in everyday words, ten Indian languages", "spelling": "misspelt", "mixed": "half in Hindi or in another script",
         "meaning": "what a term means", "named": "a provision named by its number", "elsewhere": "about something else or another law"}


def passes(kind: str, expect: list[str] | None, got: dict) -> bool:
    if expect is None:
        return not got["answerable"]
    lead = got["lanes"][got["leads"]][:1 if kind == "meaning" else 3]
    return got["answerable"] and (not expect or any(fits(h, e) for e in expect for h in lead))


def ask(law, question: str) -> dict:
    """What a person sees: what was found, and whether it is given as an answer."""
    got = law.search(question)
    return {**got, "answerable": rules_answer(got, question)}


def fits(hit: dict, expected: str) -> bool:
    """"Reg 230(2)", "lodr-2015#Reg 18(2)" where the law matters, "mc-icdr-2026#Chapter 10" for texts without numbered provisions."""
    law, _, what = expected.rpartition("#")
    if law and hit["source"]["id"] != law:
        return False
    refs = [hit["clause"]] if hit.get("clause") else [r for r in (hit["ref"], *hit["refs"]) if r]
    parts = [] if refs else hit["heading"].split(" > ")
    return any(r == what or r.startswith((what + "(", what + ",")) for r in refs) or any(re.match(re.escape(what) + r"\b", p) for p in parts)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", choices=["dev", "test", "faq"], default="dev")
    ap.add_argument("--misses", action="store_true")
    ap.add_argument("--min-on", type=float, default=0.0, help="fail below this share of the questions the law covers")
    ap.add_argument("--min-off", type=float, default=0.0, help="fail below this share of the questions it does not cover")
    a = ap.parse_args()
    law, model = L.library(), embedder.get(wait=True)
    items = [json.loads(line) for line in open(ROOT / "eval" / f"asks_{a.set}.jsonl", encoding="utf-8")]
    right, wrong = defaultdict(list), []
    for i in items:
        got = ask(law, i["q"])
        ok = passes(i["kind"], i["expect"], got)
        right[i["kind"]].append(ok)
        if not ok:
            wrong.append((i, got))
    print(f"\n{a.set} set, {'with the meaning model' if model else 'by words only'}")
    for kind, name in KINDS.items():
        if kind in right:
            print(f"  {name:36} {sum(right[kind]):3} of {len(right[kind])}")
    if a.misses:
        for i, got in wrong:
            lead = got["lanes"][got["leads"]][:3]
            print(f"  - {i['q']}  [{got['confidence']}]  read as: {got['understoodAs'] or 'typed'}\n      wanted {i['expect']}, got "
                  f"{'answered' if got['answerable'] else 'declined'} {[h.get('clause') or h['ref'] or h['heading'][:40] for h in lead]}")
    on = [ok for kind, all_ in right.items() if kind != "elsewhere" for ok in all_]
    off = right["elsewhere"]
    share = sum(on) / len(on), sum(off) / len(off)
    print(f"  covered by the law {share[0]:.0%}, about something else {share[1]:.0%}")
    if share[0] < a.min_on or share[1] < a.min_off:
        print("  below the limit")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
