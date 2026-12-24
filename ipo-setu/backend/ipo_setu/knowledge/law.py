"""The law library: what SEBI's text says, what is about to change, and nothing invented.

Four kinds of text sit side by side and must never be confused:

    in_force   notified regulations, rules and circulars        the only basis for a finding
    approved   decided by the SEBI Board, not yet notified      a warning about what is coming
    proposed   consultation papers                              may never happen
    notes      this project's own research notes                secondary, always labelled

They are kept in separate lanes because ranking them together goes wrong in a predictable
way: a consultation paper *discusses* a rule in plain words, so it matches a plain question
better than the rule does, and a proposal would be quoted as the law.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sqlite3
import threading
import time
from collections import Counter
from pathlib import Path

import numpy as np

from . import embedder, query as Q
from .rank import TOKENIZER, fuse, idf, match_any
from .textnorm import fold

log = logging.getLogger(__name__)
FOLDER = Path(__file__).resolve().parents[2] / "data" / "law"

LANES = {"in_force": "law", "approved": "coming", "proposed": "coming", "notes": "notes"}
_TAKE = 60
_OTHER_THAN = re.compile(r"\bother than (?:the )?(\w{5,})", re.I)
_NEEDED = re.compile(r"^(?!\W*(?:which|who|what|how|where)\b).*\b(?:need(?:ed|s)?|requir\w+|compulsory|mandatory|necessary|"
                     r"appl(?:y|ies|icable)|have to|must)\b", re.I | re.S)
_ACT = re.compile(r"\bcompanies act\b|\bsections? \d|\bs\. ?\d|कंपनी अधिनियम|कंपनी कायदा|કંપની અધિનિયમ|কোম্পানি আইন|நிறுவனங்கள் சட்ட", re.I)


class Law:
    """``adopted`` is where newer texts live that a person accepted after this version was shipped
    (``policy.watch``). Each replaces the shipped text of the same law until a release catches up."""

    def __init__(self, folder: Path = FOLDER, adopted: Path | None = None):
        self.folder, self.adopted = folder, adopted
        manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
        self.built = manifest["built"]
        self.sources = {s["id"]: s for s in manifest["sources"]}
        self.rows: list[dict] = []
        for sid, src in self.sources.items():
            newer = self._adopted_text(sid, src["as_of"])
            if newer:
                self.sources[sid] = {**src, **newer["info"]}
                rows = newer["rows"]
            else:
                with open(folder / f"{sid}.jsonl", encoding="utf-8") as f:
                    rows = [json.loads(line) for line in f]
            for row in rows:
                self.rows.append({**row, "source": sid, "id": len(self.rows)})
        with open(folder / "topics.jsonl", encoding="utf-8") as f:
            self.topics = [json.loads(line) for line in f]
        self._by_ref: dict[tuple[str, str], list[int]] = {}
        for r in self.rows:
            for ref in dict.fromkeys([r["ref"], *r["refs"]]):
                if ref:
                    self._by_ref.setdefault((r["source"], ref), []).append(r["id"])
        for t in self.topics:
            source, ref = t["ref"].split("#")
            t["passages"] = self.find(source, ref)
        self._variants = [(i, text) for i, t in enumerate(self.topics) for text in [t["topic"], *t["ask"]]]
        self._is_note = np.array([self.sources[r["source"]]["status"] == "notes" for r in self.rows])
        self._lock = threading.Lock()
        self._db = self._index()
        self._counts = self._vocabulary()
        self._vectors, self._topic_vectors = self._load_vectors()

    # -------------------------------------------------------------- building

    def _adopted_text(self, sid: str, shipped: str) -> dict | None:
        try:
            got = json.loads((self.adopted / f"{sid}.json").read_text("utf-8")) if self.adopted else None
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            log.exception("the adopted text of %s cannot be read, so the shipped one is used", sid)
            return None
        return got if got and got["info"]["as_of"] > shipped else None

    def _index(self) -> sqlite3.Connection:
        db = sqlite3.connect(":memory:", check_same_thread=False)
        db.execute(f'CREATE VIRTUAL TABLE p USING fts5(ref, heading, body, tokenize="{TOKENIZER}")')
        db.execute(f'CREATE VIRTUAL TABLE t USING fts5(topic, ask, tokenize="{TOKENIZER}")')
        db.executemany("INSERT INTO p(rowid, ref, heading, body) VALUES (?,?,?,?)",
                       ((r["id"] + 1, fold(r["ref"]), fold(r["heading"]), fold(r["text"])) for r in self.rows))
        db.executemany("INSERT INTO t(rowid, topic, ask) VALUES (?,?,?)",
                       ((i + 1, fold(t["topic"]), fold(" ; ".join(t["ask"]))) for i, t in enumerate(self.topics)))
        return db

    def _vocabulary(self) -> Counter:
        self._db.execute("CREATE VIRTUAL TABLE v USING fts5vocab(p, row)")
        counts = Counter({w: n for w, n in self._db.execute("SELECT term, doc FROM v")})
        self._db.execute("CREATE VIRTUAL TABLE vt USING fts5vocab(t, row)")
        for w, n in self._db.execute("SELECT term, doc FROM vt"):
            counts[w] += n
        # sound -> words, commonest first, so a borrowed word in any script finds its English form
        full = Counter(w for r in self.rows if r["scope"] == "sme" for w in set(re.findall(r"[a-z]{4,}", fold(r["text"]))))
        sounds: dict[str, list[str]] = {}
        for w, n in full.most_common():
            if n >= (3 if len(w) > 4 else 20):          # "cimc" must not answer to संख्या
                sounds.setdefault(Q.sound(w), []).append(w)
        self.sounds = sounds
        return counts

    def _texts(self) -> list[str]:
        return [_embed_text(r) for r in self.rows] + [text for _, text in self._variants]

    def _load_vectors(self):
        """Vectors are matched to passages by a hash of the text, so a passage edited after the
        vectors were computed simply has none — it can never be found by its old meaning."""
        n = len(self.rows)
        files = [p for p in (self.folder / "vectors.npz", self.adopted and self.adopted / "vectors.npz") if p and p.exists()]
        if not files:
            return None, None
        loaded = [np.load(p, allow_pickle=False) for p in files]
        where = {k: i for i, k in enumerate(k for z in loaded for k in z["keys"].tolist())}
        at = [where.get(k, -1) for k in map(_key, self._texts())]
        self.without_vector = [i for i, v in enumerate(at) if v < 0]
        if self.without_vector:
            log.warning("%d law passages have no vector and are found by their words only", len(self.without_vector))
        table = np.vstack([*(z["vectors"] for z in loaded), np.zeros((1, embedder.DIM), dtype=np.int8)]).astype(np.float32) / 127
        got = table[at]
        return got[:n], got[n:]

    # -------------------------------------------------------------- looking up

    def find(self, source: str, ref: str) -> list[int]:
        """Passages for a reference, however finely it was asked for. 230(1)(d) lives in the
        passage "230(1)(a)-(d)"; asking for 230 returns all of it."""
        for s in ([source] if source else ["icdr-2018", "lodr-2015", "scrr-1957"]):
            hit = self._by_ref.get((s, ref))
            if hit:
                return hit
            inside = [r["id"] for r in self.rows if r["source"] == s
                      and any(x.startswith((ref + "(", ref + ",")) for x in r["refs"] or [r["ref"]])]
            if inside:
                return inside
            if "(" in ref:                              # a finer clause than the passages record
                got = self.find(s, ref[:ref.rindex("(")])
                if got:
                    return got
        return []

    def known(self, word: str) -> bool:
        with self._lock:
            row = self._db.execute("SELECT 1 FROM p WHERE p MATCH ? LIMIT 1", (match_any([word]),)).fetchone()
            return bool(row) or bool(self._db.execute("SELECT 1 FROM t WHERE t MATCH ? LIMIT 1",
                                                      (match_any([word]),)).fetchone())

    def count(self, word: str) -> int:
        with self._lock:
            return self._db.execute("SELECT count(*) FROM p WHERE p MATCH ?", (match_any([word]),)).fetchone()[0]

    # -------------------------------------------------------------- searching

    def search(self, text: str, k: int = 6, *, everything: bool = False) -> dict:
        """Ranked passages in three lanes, with the reason when nothing is good enough."""
        started = time.perf_counter()
        q = Q.parse(text, self.sounds, self.known)
        lists, topic_hits, best = self._candidates(q)
        scores = fuse(lists)
        for i, s in list(scores.items()):
            scores[i] = s * self._prior(i, q)
        exact: list[int] = []
        for source, ref in q.refs:
            exact += [i for i in self.find(source, ref) if i not in exact]
        lanes: dict[str, list[dict]] = {"law": [], "coming": [], "notes": []}
        wide = everything or bool(re.search(r"\bmain ?board\b", fold(q.english)) and not q.refs)
        for i in exact + sorted((i for i in scores if i not in set(exact)), key=scores.get, reverse=True):
            row = self.rows[i]
            lane = LANES[self.sources[row["source"]]["status"]]
            if len(lanes[lane]) >= k or (row["scope"] != "sme" and not wide and i not in exact):
                continue
            lanes[lane].append(self.present(i, scores.get(i, 0.0), topic_hits.get(i), i in exact))
        leads = "coming" if q.asks_change and lanes["coming"] and not exact else "law"
        trust = self._trust(q, best["law"], lanes[leads] or lanes["coming"] or lanes["notes"], exact)
        act = bool(_ACT.search(q.text)) and not exact
        if act or not trust["ok"]:                  # the Companies Act is only in the notes
            other = self._trust(q, best["notes"], lanes["notes"], [])
            if other["ok"] and (act or other["score"] >= 0.6):
                leads, trust = "notes", other
        return {"question": q.text, "language": q.language, "understoodAs": q.english if q.language != "en" else "",
                "lanes": lanes, "leads": leads,
                "answerable": trust["ok"], "why": trust["why"], "confidence": trust["score"],
                "ms": round(1000 * (time.perf_counter() - started), 1), "query": q}

    def _candidates(self, q: Q.Query):
        words = match_any(q.words)
        with self._lock:
            kw = [r[0] - 1 for r in self._db.execute(
                "SELECT rowid FROM p WHERE p MATCH ? ORDER BY bm25(p, 2.0, 2.0, 1.0) LIMIT ?", (words, 4 * _TAKE))] \
                if words else []
            kt = [r[0] - 1 for r in self._db.execute(
                "SELECT rowid FROM t WHERE t MATCH ? ORDER BY bm25(t, 2.5, 1.0) LIMIT 25", (words,))] if words else []
        best = {"law": 0.0, "notes": 0.0}           # closest meaning found, by lane
        dense: list[int] = []
        dt: list[int] = []
        model = embedder.get()
        if model is not None and self._vectors is not None and q.english:
            v = model.query(q.english)
            s = self._vectors @ v
            dense = np.argsort(-s)[:4 * _TAKE].tolist()
            best = {"law": float(s[~self._is_note].max()), "notes": float(s[self._is_note].max(initial=0.0))}
            st = self._topic_vectors @ v
            seen: dict[int, float] = {}
            for j in np.argsort(-st)[:60]:
                seen.setdefault(self._variants[j][0], float(st[j]))
            dt = list(seen)[:25]
            best["law"] = max(best["law"], float(st.max()))
        topic_hits: dict[int, int] = {}

        def spread(topics: list[int]) -> list[int]:
            out = []
            for t in topics:
                for i in self.topics[t]["passages"][:3]:
                    if i not in topic_hits:
                        topic_hits[i] = t
                    if i not in out:
                        out.append(i)
            return out

        return [(kw, 1.0), (dense, 1.0), (spread(kt), 1.3), (spread(dt), 1.6)], topic_hits, best

    def _prior(self, i: int, q: Q.Query) -> float:
        row = self.rows[i]
        src = self.sources[row["source"]]
        p = {1: 1.0, 2: 0.85, 3: 1.15, 4: 1.0, 5: 1.0}[src["authority"]]
        if row["source"] == "lodr-2015":
            # LODR governs a company after it lists; before that the ICDR answers
            p *= 1.1 if re.search(r"\b(listed|after listing|post.listing|annual report|lodr)\b", fold(q.english)) else 0.8
        # A Board decision replaces the consultation it came from, unless the paper itself is asked about
        if src["status"] == "proposed" and not re.search(r"\b(consult\w*|propos\w*|paper|october)\b", fold(q.english)):
            p *= 0.75
        # "held by persons other than the promoters" is not about promoters
        if (m := _OTHER_THAN.search(row["heading"])) and m.group(1).lower()[:7] in fold(q.english) \
                and not re.search(r"\b(other|others|non|not|except|public|besides)\b", fold(q.english)):
            p *= 0.75
        # "Do we need one?" is answered where the requirement is laid down, which is sub-regulation (1).
        # What follows it says how, when and by whom.
        if row["ref"].endswith("(1)") and not q.expects and _NEEDED.search(q.english):
            p *= 1.25
        if q.expects in ("duration", "amount"):     # "how long…" is answered by a period, "how much…" by a figure
            has = (Q.HAS_DURATION if q.expects == "duration" else Q.HAS_AMOUNT).search(row["text"])
            p *= 1.15 if has else 0.85
        return p

    def _trust(self, q: Q.Query, meaning: float, lead: list[dict], exact: list[int]) -> dict:
        """Is there an answer here at all? Judged on what the top passages say, not on how they ranked."""
        if exact:
            return {"ok": True, "score": 1.0, "why": ""}
        if not lead:
            return {"ok": False, "score": 0.0, "why": "Nothing in the library matches this question."}
        body = " ".join(fold(f"{h['ref']} {h['heading']} {h['topic']} {h['text']}") for h in lead[:3])
        content = [w for w in Q.tokens(q.text) if w not in Q._STOP] if q.language == "en" else q.words + q.unknown
        weights = {w: self._weight(w) for w in dict.fromkeys(content)}
        lost = [w for w in weights if not Q.present(w, body)]
        covered = 1 - sum(weights[w] for w in lost) / (sum(weights.values()) or 1.0)
        if not weights:
            covered = 0.0
        meaning = min(1.0, max(0.0, (meaning - 0.82) / 0.08)) if meaning else covered
        score = round(0.65 * covered + 0.35 * meaning, 2)
        if q.language != "en" and not q.specific:       # only everyday words were recognised
            score = min(score, 0.3)
        ok = score >= 0.45
        why = "" if ok else "The regulations here do not seem to cover this" + (
            ": nothing found about " + ", ".join(f"“{w}”" for w in lost[:3]) if lost else "") + "."
        return {"ok": ok, "score": score, "why": why}

    def _weight(self, word: str) -> float:
        return idf(self.count(word), len(self.rows))

    def present(self, i: int, score: float = 0.0, topic: int | None = None, exact: bool = False) -> dict:
        row = self.rows[i]
        src = self.sources[row["source"]]
        return {"id": i, "ref": row["ref"], "refs": row["refs"], "heading": row["heading"], "text": row["text"],
                "page": row["page"], "kind": row["kind"], "meta": row.get("meta", {}), "score": round(score, 5),
                "topic": self.topics[topic]["topic"] if topic is not None else "",
                "topicRef": self.topics[topic]["ref"].split("#")[1] if topic is not None else "", "exact": exact,
                "source": {k: src[k] for k in ("id", "title", "short", "status", "as_of", "url", "page")}}


def _embed_text(row: dict) -> str:
    tail = row["heading"].split(" > ")[-1]
    return f"{tail}\n{row['text']}" if tail else row["text"]


_building, _adding = threading.Lock(), threading.Lock()
_held: tuple[tuple, Law] | None = None


def _adopted_files(folder: Path) -> tuple:
    """Which adopted texts there are, and when each last changed."""
    try:
        with os.scandir(folder) as files:
            return (str(folder), *sorted((f.name, f.stat().st_mtime_ns) for f in files
                                         if f.name.endswith((".json", ".npz")) and f.name != "watch.json" and not f.name.startswith("new-")))
    except OSError:
        return (str(folder),)


def library() -> Law:
    """The law in use. Loaded once, and again as soon as a person has adopted a newer text.

    What is held is compared with the files on every call. A copy somebody has to remember to throw away can
    come back: a request that began loading the old text just before the change would store it just after."""
    global _held
    from ..policy import watch
    folder = watch.folder()
    now = _adopted_files(folder)
    held = _held
    if held is None or held[0] != now:
        with _building:                         # one loads it, the others wait for that copy
            now, held = _adopted_files(folder), _held
            if held is None or held[0] != now:
                held = _held = (now, Law(adopted=folder))
    return held[1]


def add_vectors() -> None:
    """Give the passages of an adopted text their meaning vectors. They are used from the next question on."""
    with _adding:
        law = library()
        model = embedder.get(wait=True) if law.adopted and getattr(law, "without_vector", []) else None
        if model is None:
            return
        texts = law._texts()
        todo = [texts[i] for i in law.without_vector]
        path = law.adopted / "vectors.npz"
        keys, vectors = [_key(t) for t in todo], embedder.pack(model.passages(todo))
        if path.exists():
            z = np.load(path, allow_pickle=False)
            keys, vectors = z["keys"].tolist() + keys, np.vstack([z["vectors"], vectors])
        with open(path.with_suffix(".tmp"), "wb") as f:
            np.savez_compressed(f, keys=np.array(keys), vectors=vectors)
        path.with_suffix(".tmp").replace(path)


def build_vectors(folder: Path = FOLDER) -> None:
    """Compute vectors for the committed corpus. Only text that changed is computed again."""
    path = folder / "vectors.npz"
    old = {}
    if path.exists():
        z = np.load(path, allow_pickle=False)
        old = dict(zip(z["keys"].tolist(), z["vectors"]))
    texts = Law(folder)._texts()
    keys = [_key(t) for t in texts]
    todo = [i for i, k in enumerate(keys) if k not in old]
    if todo:
        model = embedder.get(wait=True)
        if model is None:
            raise SystemExit("the language model is not available: " + str(embedder.status()))
        new = embedder.pack(model.passages([texts[i] for i in todo]))
        old.update({keys[i]: new[j] for j, i in enumerate(todo)})
    kept = list(dict.fromkeys(keys))
    np.savez_compressed(path, keys=np.array(kept), vectors=np.stack([old[k] for k in kept]),
                        model=np.array(embedder.MODEL))
    print(f"vectors: {len(todo)} computed, {len(kept) - len(set(keys[i] for i in todo))} unchanged")


def _key(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:20]
