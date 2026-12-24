"""Questions as people type them: misspelt, half in Hindi, about the meaning of a term, or about something else.

    python eval/asks.py                 development set (tune against this one)
    python eval/asks.py --set test      held-out set, written from the law before anything was tried on it
    python eval/asks.py --misses        also list what went wrong

A question the law covers passes when it is answered and the expected provision is among the first three; one that
asks what a term means, when its definition comes first. A question about something else passes when it is declined.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipo_setu.knowledge import embedder, law as L          # noqa: E402

KINDS = {"spelling": "misspelt", "mixed": "half in Hindi or in another script", "meaning": "what a term means",
         "named": "a provision named by its number", "elsewhere": "about something else or another law"}


def passes(kind: str, expect: list[str] | None, got: dict) -> bool:
    if expect is None:
        return not got["answerable"]
    lead = got["lanes"][got["leads"]][:1 if kind == "meaning" else 3]
    there = [r for h in lead for r in ([h["clause"]] if h.get("clause") else [h["ref"], *h["refs"]])]
    return got["answerable"] and (not expect or any(r == e or r.startswith((e + "(", e + ",")) for e in expect for r in there))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", choices=["dev", "test"], default="dev")
    ap.add_argument("--misses", action="store_true")
    ap.add_argument("--min-on", type=float, default=0.0, help="fail below this share of the questions the law covers")
    ap.add_argument("--min-off", type=float, default=0.0, help="fail below this share of the questions it does not cover")
    a = ap.parse_args()
    law, model = L.library(), embedder.get(wait=True)
    items = [json.loads(line) for line in open(ROOT / "eval" / f"asks_{a.set}.jsonl", encoding="utf-8")]
    right, wrong = defaultdict(list), []
    for i in items:
        got = law.search(i["q"])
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
