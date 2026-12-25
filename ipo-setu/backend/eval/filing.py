"""Measure search inside a large uploaded document: a real 504-page draft prospectus.

    python eval/filing.py               development questions
    python eval/filing.py --held        held-out questions (report these; do not tune against them)
    python eval/filing.py --misses

Every question carries a pattern taken from the filing by hand. It passes when a passage in the
first few results contains that text — the figure or name itself, not merely the right chapter.
A question with no pattern is one the filing does not answer: about something else ("everyday"), or about a
company but not in this filing, which was looked up in its text ("absent"). It passes when it is declined.
No line of the filing may be missing from the passages: what is in none of them can never be found.
The filing is read once into data/library/eval and reused.
"""
import argparse
import json
import re
import shutil
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipo_setu.knowledge import embedder             # noqa: E402
from ipo_setu.knowledge.jobs import Worker          # noqa: E402
from ipo_setu.knowledge.store import Store          # noqa: E402

FILING = ROOT.parents[1] / "demo files" / "1. NorspinDRHP.pdf"


def library(where: Path) -> tuple[Store, str]:
    fresh = not (where / "key").exists()
    store = Store(where)
    if fresh:
        (where / "key").write_text(store.open_workspace())
    wid = store.workspace((where / "key").read_text())
    if not store.documents(wid):
        shutil.copy(FILING, where / "incoming.pdf")
        store.add(wid, FILING.name, where / "incoming.pdf")
    worker = Worker(store)
    worker.start()
    t = time.time()
    if not worker.wait(600):
        raise SystemExit("reading the filing took too long")
    if time.time() - t > 2:
        print(f"read and indexed in {time.time() - t:.0f} s")
    return store, wid


def lost(store: Store, wid: str) -> list[str]:
    """Lines of the filing with a word that no passage of the same or the next page holds."""
    doc = store.documents(wid)[0]
    held: dict[int, str] = defaultdict(str)
    for a, b, heading, text in store.db.execute("SELECT first, last, heading, body FROM passage WHERE doc=?", (doc["id"],)):
        for n in range(a, b + 1):
            held[n] += "\n" + _flat(f"{heading} {text}")
    out = []
    for page in store.pages(doc["id"], 1, doc["pages"]):
        near = held[page.number - 1] + held[page.number] + held[page.number + 1]
        out += [f"page {page.number}: {b.text[:100]}" for b in page.blocks
                if (t := _flat(b.text)) and t not in near and (b.kind == "heading" or not all(_flat(w) in near for w in b.text.split()))]
    return out


def _flat(text: str) -> str:
    return re.sub(r"\W+", "", text).lower()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--held", action="store_true")
    ap.add_argument("--misses", action="store_true")
    ap.add_argument("--min-top3", type=float, help="exit 1 when top-3 accuracy falls below this")
    ap.add_argument("--min-declined", type=float, help="exit 1 when fewer than this share of the unanswerable questions are declined")
    ap.add_argument("--where", type=Path, default=ROOT / "data" / "library" / "eval")
    a = ap.parse_args()
    embedder.get(wait=True)
    store, wid = library(a.where)
    with open(ROOT / "eval" / "filing.jsonl", encoding="utf-8") as f:
        items = [i for i in map(json.loads, f) if i["held"] == a.held]
    store.search(wid, "warm up")
    ranks, took, declined = defaultdict(list), [], defaultdict(list)
    for item in items:
        t = time.perf_counter()
        got = store.search(wid, item["q"], k=10)
        took.append(1000 * (time.perf_counter() - t))
        if item["must"] is None:
            declined[item["kind"]].append(not got["answerable"])
            if a.misses and got["answerable"]:
                print(f"  not declined, conf={got['confidence']} [{item['lang']}] {item['q']}\n       p{got['hits'][0]['page'][0]} {got['hits'][0]['text'][:110]!r}")
            continue
        rank = next((i for i, h in enumerate(got["hits"]) if re.search(item["must"], h["heading"].rsplit(" > ", 1)[-1] + "\n" + h["text"])), None)
        ranks["English" if item["lang"] == "en" else "other languages"].append((rank, got["answerable"]))
        if a.misses and (rank is None or rank > 2 or not got["answerable"]):
            print(f"  rank {rank} answerable={got['answerable']} conf={got['confidence']} [{item['lang']}] {item['q']}"
                  + (f"  (read as: {got['understoodAs']})" if got["understoodAs"] else ""))
            for h in got["hits"][:3]:
                print(f"       p{h['page'][0]} {h['kind']}: {h['heading'][-40:]} | {h['text'][:90]!r}")
    print(f"\n{'held-out' if a.held else 'development'} questions on a {store.documents(wid)[0]['pages']}-page filing")
    for name, v in [*ranks.items(), ("all", [x for r in ranks.values() for x in r])]:
        n = len(v)
        print(f"  {name:16} n={n:<3} first {sum(r == 0 for r, _ in v) / n:4.0%}  top 3 "
              f"{sum(r is not None and r < 3 for r, _ in v) / n:4.0%}  top 5 "
              f"{sum(r is not None and r < 5 for r, _ in v) / n:4.0%}  answered {sum(x for _, x in v) / n:4.0%}")
    for kind, said in (("everyday", "about something else"), ("absent", "not in this filing")):
        print(f"  {said + ', declined':32} {sum(declined[kind])} of {len(declined[kind])}")
    print(f"  time per question: median {statistics.median(took):.0f} ms")
    gone = lost(store, wid)
    print(f"  lines of the filing with a word in no passage: {len(gone)}")
    every, none = [x for r in ranks.values() for x in r], [x for d in declined.values() for x in d]
    top3 = sum(r is not None and r < 3 for r, _ in every) / len(every)
    refused = sum(none) / len(none)
    failed = bool(gone)
    if gone:
        print("\nFAILED: this text can never be found:\n  " + "\n  ".join(gone[:10]))
    for name, got, floor in (("top-3 accuracy", top3, a.min_top3), ("questions rightly declined", refused, a.min_declined)):
        if floor is not None and got < floor:
            print(f"\nFAILED: {name} {got:.0%} is below {floor:.0%}")
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
