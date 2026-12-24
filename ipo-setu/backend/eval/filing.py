"""Measure search inside a large uploaded document: a real 504-page draft prospectus.

    python eval/filing.py               development questions
    python eval/filing.py --held        held-out questions (report these; do not tune against them)
    python eval/filing.py --misses

Every question carries a pattern taken from the filing by hand. It passes when a passage in the
first few results contains that text — the figure or name itself, not merely the right chapter.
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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--held", action="store_true")
    ap.add_argument("--misses", action="store_true")
    ap.add_argument("--min-top3", type=float, help="exit 1 when top-3 accuracy falls below this")
    ap.add_argument("--where", type=Path, default=ROOT / "data" / "library" / "eval")
    a = ap.parse_args()
    embedder.get(wait=True)
    store, wid = library(a.where)
    with open(ROOT / "eval" / "filing.jsonl", encoding="utf-8") as f:
        items = [i for i in map(json.loads, f) if i["held"] == a.held]
    store.search(wid, "warm up")
    ranks, took = defaultdict(list), []
    for item in items:
        t = time.perf_counter()
        got = store.search(wid, item["q"], k=10)
        took.append(1000 * (time.perf_counter() - t))
        rank = next((i for i, h in enumerate(got["hits"]) if re.search(item["must"], h["text"])), None)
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
    print(f"  time per question: median {statistics.median(took):.0f} ms")
    every = [x for r in ranks.values() for x in r]
    top3 = sum(r is not None and r < 3 for r, _ in every) / len(every)
    if a.min_top3 is not None and top3 < a.min_top3:
        print(f"\nFAILED: top-3 accuracy {top3:.0%} is below {a.min_top3:.0%}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
