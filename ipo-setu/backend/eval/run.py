"""Measure search on questions with known answers.

    python eval/run.py                  development set (tune against this one)
    python eval/run.py --set test       held-out set (report this one; do not tune against it)
    python eval/run.py --misses         also list what went wrong
    python eval/run.py --compare        each part of the pipeline on its own

A question passes when the expected regulation is in the list the user would see first: the
law in force, or the coming changes when the question asks about proposals.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipo_setu.knowledge import embedder, law as L          # noqa: E402


def matches(hit: dict, expected: list[str]) -> bool:
    for e in expected:
        if e.startswith("src:"):
            if hit["source"]["id"] == e[4:]:
                return True
            continue
        source, _, ref = e.rpartition("#")
        ok = hit["source"]["id"] == source if source else hit["source"]["id"] in ("icdr-2018", "scrr-1957")
        if ok and any(x == ref or x.startswith((ref + "(", ref + ",")) for x in [hit["ref"], *hit["refs"]]):
            return True
    return False


def run(law: L.Law, questions: list[dict], misses: bool = False) -> dict:
    ranks, refused, took, wrong = defaultdict(list), [], [], []
    for item in questions:
        t = time.perf_counter()
        got = law.search(item["q"], k=10)
        took.append(1000 * (time.perf_counter() - t))
        if not item["expect"]:
            refused.append(not got["answerable"])
            if got["answerable"]:
                wrong.append(("answered, should have declined", item, got))
            continue
        wants_change = all(e.startswith("src:") for e in item["expect"])
        lane = got["lanes"]["coming" if wants_change else "law"]
        rank = next((i for i, h in enumerate(lane) if matches(h, item["expect"])), None)
        if wants_change and got["leads"] != "coming":
            rank = None
        ranks[item["lang"]].append((rank, got["answerable"]))
        if rank != 0 or not got["answerable"]:
            wrong.append((f"rank {rank}" if got["answerable"] else f"declined (rank {rank})", item, got))
    rows = {lang: score(v) for lang, v in ranks.items()}
    rows["all"] = score([x for v in ranks.values() for x in v])
    rows["not English"] = score([x for k, v in ranks.items() if k != "en" for x in v])
    out = {"languages": rows, "declined": (sum(refused), len(refused)),
           "ms": (statistics.median(took), sorted(took)[int(0.95 * len(took))])}
    if misses:
        for why, item, got in wrong:
            lane = got["lanes"][got["leads"]]
            print(f"  {why:24} [{item['lang']}] {item['q']}\n      want {item['expect']}  got "
                  f"{[h['ref'] or h['source']['short'] for h in lane[:4]]}  confidence {got['confidence']}"
                  + (f"  read as: {got['understoodAs']}" if got["understoodAs"] else ""))
    return out


def score(v) -> dict:
    n = len(v) or 1
    return {"n": len(v), "first": sum(r == 0 for r, _ in v) / n, "top3": sum(r is not None and r < 3 for r, _ in v) / n,
            "top5": sum(r is not None and r < 5 for r, _ in v) / n,
            "mrr": sum(1 / (r + 1) for r, _ in v if r is not None) / n, "answered": sum(a for _, a in v) / n}


def show(title: str, out: dict) -> None:
    print(f"\n{title}")
    print(f"  {'language':14}{'n':>4}{'first':>8}{'top 3':>8}{'top 5':>8}{'MRR':>7}{'answered':>10}")
    for lang, s in out["languages"].items():
        print(f"  {lang:14}{s['n']:>4}{s['first']:>8.0%}{s['top3']:>8.0%}{s['top5']:>8.0%}{s['mrr']:>7.2f}"
              f"{s['answered']:>10.0%}")
    print(f"  off-topic questions declined: {out['declined'][0]} of {out['declined'][1]}")
    print(f"  time per question: median {out['ms'][0]:.0f} ms, 95th percentile {out['ms'][1]:.0f} ms")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", choices=["dev", "test"], default="dev")
    ap.add_argument("--misses", action="store_true")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--min-top3", type=float, help="exit 1 when top-3 accuracy falls below this")
    a = ap.parse_args()
    with open(ROOT / "eval" / f"law_{a.set}.jsonl", encoding="utf-8") as f:
        questions = [json.loads(line) for line in f]
    law = L.library()
    model = embedder.get(wait=os.environ.get("EMBEDDINGS") != "off")
    if model:
        model.query("warm up")
    label = "keywords, glossary, topic index and meaning" if model and law._vectors is not None else \
        "keywords, glossary and topic index only"
    if a.compare:
        full = law._candidates
        for name, keep in (("keywords only", (0,)), ("meaning only", (1,)), ("both, no topic index", (0, 1)),
                           ("everything", (0, 1, 2, 3))):
            def cut(q, keep=keep):
                lists, hits, best = full(q)
                return [x for i, x in enumerate(lists) if i in keep], hits, best
            law._candidates = cut
            show(name, run(law, questions))
        law._candidates = full
        return 0
    out = run(law, questions, a.misses)
    show(f"{a.set} set — {label}", out)
    if a.min_top3 is not None and out["languages"]["all"]["top3"] < a.min_top3:
        print(f"\nFAILED: top-3 accuracy {out['languages']['all']['top3']:.0%} is below {a.min_top3:.0%}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
