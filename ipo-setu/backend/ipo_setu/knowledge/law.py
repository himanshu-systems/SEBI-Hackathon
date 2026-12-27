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
from functools import cached_property
from pathlib import Path

import numpy as np

from ..policy import registry
from . import embedder, query as Q
from .decided import Asked, asked
from .rank import TOKENIZER, fuse, idf, match_any
from .refs import COMPANIES_ACT, Named
from .textnorm import fold

log = logging.getLogger(__name__)
FOLDER = Path(__file__).resolve().parents[2] / "data" / "law"

LANES = {"in_force": "law", "approved": "coming", "proposed": "coming", "notes": "notes"}
_TAKE = 60
_SAYS = set("say says said mean means meaning require requires required state states tell explain provide provides regulation regulations "
            "rule rules section sections schedule clause item part form text sebi".split())       # words about a provision, not about its subject
#: A question is ours when a topic is this much closer in meaning than any everyday question. In English, where every word
#: is understood, it takes more to outweigh the words. It is somebody else's when an everyday question is ``_THEIRS`` closer
#: in meaning, or ``_THEIRS_SAID`` more alike in its words. One topic wins outright when it is ``_AHEAD`` of the next
#: and ``_SURE`` closer than any everyday question.
_OURS, _OURS_EN, _THEIRS, _THEIRS_SAID, _AHEAD, _SURE = 0.03, 0.05, 0.02, 0.22, 0.013, 0.015
_HEARD = 0.3                    # the part of a question a topic must say to be found by its words
_ENOUGH = 0.335                 # halfway between what the development questions that have an answer here score and what the others do
_PLAIN_END = re.compile(r"(?:ings?|e[dsr]|ers|ments?|ly|ions?|s)$")
_ENDING = re.compile(r"(?:e?s|ings?|e?d|ers?|ors?|ments?|ly|ions?|ional|ables?|als?|ives?|ance|ity|y|ies|e)")
_FIRST = re.compile(r"(?:Reg|Rule) \w+\(1\)")
_DIVISION = re.compile(r"(?:chapter|part|schedule|annexure?|form [a-h]{1,2})\b", re.I)
_OBJECTIVE = re.compile(r"(?:[\d.]+ )?objective", re.I)
_PROPOSES = re.compile(r"recommendation|(?<!on the )proposal$|deliberation|rationale", re.I)
_BESIDE_IT = re.compile(r"existing|need for review|illustration|background|questions? for|proposed amendments", re.I)     # the last prints the rule it strikes out
_OTHER_THAN = re.compile(r"\bother than (?:the )?(\w{5,})", re.I)
#: chapters that are not about an SME's public issue are searched when the question names what they are about
_OTHER_ISSUE = re.compile(r"\b(?:main ?board|rights? (?:issues?|entitlements?)|renounc\w*|further public|fpo|preferential (?:issues?|allotments?)|"
                          r"qualified institutions placements?|qips?|idrs?|depository receipts?|innovators growth|social stock exchange)\b")
_NEEDED = re.compile(r"^(?!\W*(?:which|who|what|how|where)\b).*\b(?:need(?:ed|s)?|requir\w+|compulsory|mandatory|necessary|"
                     r"appl(?:y|ies|icable)|have to|must)\b", re.I | re.S)
#: (oo) “promoter” includes a person: …, with its other names: “wilful defaulter” or “fraudulent borrower”
_DEFINED = re.compile(r"(?:^\((?P<label>\w{1,4})\)\s*)?[“\"](?P<term>[^”\"\n]{2,90})[”\"](?P<more>(?:\s*(?:,|or|and|/)+\s*[“\"][^”\"\n]{2,90}[”\"])*)\s*,?\s*"
                      r"(?:(?:when used|in relation to|for the purposes? of)[^,;\n]{0,80},\s*)?(?:shall\s+)?(?:mean|means|include|includes|(?:have|has) the (?:same )?meaning)\b", re.M | re.I)
_MEANING = re.compile(r"\b(?:mean(?:s|ing|ings)?|defin(?:e|es|ed|ition|itions)|what (?:is|are) (?:it|they|these|those)|differen(?:t|ce) (?:between|from))\b")
_TITLED = re.compile(r"\(?(\d{1,2})[.)]\s+(?:([A-Z][^\n:;.|]{2,75}):(?:\s|$)|([A-Z][^\n:;.|]{2,75}[a-z)])$)")
_LEADERS = re.compile(r"\.{5,}")
_SECTION = re.compile(r"\d{1,2}\.\d{1,2}\.?\s")
_ACT = re.compile(r"\bcompanies act\b|\bsections? \d|\bs\. ?\d|" + COMPANIES_ACT, re.I)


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
        self.everyday = [line for path in folder.glob("everyday.txt") for line in path.read_text("utf-8").splitlines() if line.strip() and line[0] != "#"]
        #: every passage as it is matched. Cleaning them takes most of the time a start needs, so it is done once
        self._matched = [fold(r["text"]) for r in self.rows]
        self._by_ref: dict[tuple[str, str], list[int]] = {}
        for r in self.rows:
            for level in dict.fromkeys(x for ref in (r["ref"], *r["refs"]) for x in _levels(_plain(ref))):
                self._by_ref.setdefault((r["source"], level), []).append(r["id"])
        #: circulars, papers and notes number nothing: one with a published PDF is opened by its page, a note by its heading
        self._places: dict[str, list[str]] = {}
        for r in self.rows:
            if not r["ref"]:
                for place in [f"Page {n}" for n in range(r["page"][0], r["page"][-1] + 1)] if self.sources[r["source"]]["url"] else [r["heading"]]:
                    self._places.setdefault(r["source"], [])
                    if place not in self._places[r["source"]]:
                        self._places[r["source"]].append(place)
                    self._by_ref.setdefault((r["source"], _plain(place)), []).append(r["id"])
        for t in self.topics:
            source, _, ref = t["ref"].partition("#")
            t["passages"] = self.find(source, ref) if ref else self.saying(source, t["says"])
        self._variants = [(i, text) for i, t in enumerate(self.topics) for text in [t["topic"], *t["ask"]]]
        self._is_note = np.array([self.sources[r["source"]]["status"] == "notes" for r in self.rows])
        self._lock = threading.Lock()
        self._db = self._index()
        self._counts = self._vocabulary()
        self._usual = {w for line in self.everyday for w in Q.tokens(line)}
        self._defined = self._definitions()
        ours = " ".join(fold(" ".join((t["topic"], *t["ask"]))) for t in self.topics) + " ".join((*Q.SYNONYMS, *Q.SYNONYMS.values(), *(g["en"] for g in Q.glossary() if not g.get("everyday"))))
        self.folded = [fold(line) for line in self.everyday]
        self._lines = [[fold(line) for line in (t["topic"], *t["ask"])] for t in self.topics]
        self._topic_words = [" ".join(lines) for lines in self._lines]
        self._asked = {t["topic"]: lines for t, lines in zip(self.topics, self._lines)}
        #: words of everyday questions that no topic has and the law hardly ever: "passport", "recipe"
        self._elsewhere = {w for line in self.everyday for w in Q.tokens(line) if len(w) > 2 and w not in Q._STOP and not Q.present(w, ours) and self.count(w) < 4}
        #: subjects of the glossary that belong to a company's life and not to this law, by the name they have there
        self._everyday = {g["en"]: {w for w in Q.tokens(g["en"]) if not Q.present(w, " ".join(self._topic_words))} for g in Q.glossary() if g.get("everyday")}
        for w in sorted(self._elsewhere):               # so that "passport" and "ration" are known in every script
            if w.isalpha() and len(w) > 3:
                self.sounds.setdefault(Q.sound(w), []).append(w)
                self.sounds.setdefault("ta:" + Q.sound(w, hard=True), []).append(w)
        #: neighbours in everyday questions that the law never brings together: "home loan", "driving licence"
        self._together = {p for line in self.everyday for p in _pairs(line) if not self._near(*p)}
        self._vectors, self._topic_vectors, self._everyday_vectors = self._load_vectors()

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
                       ((r["id"] + 1, fold(r["ref"]), fold(r["heading"]), text) for r, text in zip(self.rows, self._matched)))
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
        words = [set(re.findall(r"[a-z]{4,}", text)) for text in self._matched]
        full = Counter(w for r, said in zip(self.rows, words) if r["scope"] == "sme" for w in said)
        ours = {fold(w) for w in {w for r in self.rows for w in re.findall(r"\b[a-z]{4,}\b", r["text"])}}
        sounds: dict[str, list[str]] = {}
        for w, n in sorted(full.items(), key=lambda x: (-x[1], x[0])):       # the same after every start
            if n >= (3 if len(w) > 4 else 20) and w in ours and w not in Q._STOP:    # "cimc" must not answer to संख्या, nor a person's name to कटोरी
                one = w.removesuffix("s")
                for form in {w, one if len(one) > 3 and one[-1] not in "siu" and full[one] < 3 else w}:
                    sounds.setdefault(Q.sound(form), []).append(w)
                    sounds.setdefault("ta:" + Q.sound(form, hard=True), []).append(w)
        self.sounds = sounds
        written = Counter(w for said in words for w in said)
        named = [w for t in self.topics for text in (t["topic"], *t["ask"]) for w in Q.tokens(text)]
        self._spelt = Q.spelling({w: n for w, n in (written + Counter(named * 2) + Counter([*Q.SYNONYMS] * 2)).items() if n > 1})
        return counts

    def _definitions(self) -> dict[tuple, list[tuple[int, str]]]:
        """Every term the law defines, written as a question is compared with it -> (passage, clause)."""
        out: dict[tuple, list[tuple[int, str]]] = {}
        for source in ("icdr-2018", "scrr-1957", "lodr-2015"):
            for r in self.rows:
                if r["source"] != source or r["scope"] == "other":
                    continue
                for m in _DEFINED.finditer(r["text"]):
                    clause = next((x for x in r["refs"] if m["label"] and x.endswith(f"({m['label']})")), r["ref"])
                    names: list[str] = []
                    for term in [m["term"], *re.findall("[“\"]([^”\"]+)[”\"]", m["more"])]:
                        bare = re.sub(r"\s*\([^)]*\)", "", term)
                        names += [bare, *re.findall(r"\(([A-Z]{3,6})\)", term), *re.split(r"\s+or\s+(?:an?\s+)?", bare)]
                        first = [w[0] for w in Q.tokens(bare) if w not in Q._STOP]
                        names += ["".join(first)] if len(first) > 2 else []         # QIB, SCSB
                    for key in dict.fromkeys(Q.singular(Q.tokens(n)) for n in names):
                        if key and (r["id"], clause) not in out.setdefault(key, []) and all(c != clause for _, c in out[key]):
                            out[key].append((r["id"], clause))
        return out

    def defined(self, q: Q.Query) -> list[tuple[int, str]]:
        """Where the law says what the term asked about means. Its first definition: the ICDR's before another law's.
        A word like "price", explained for one regulation alone, counts only when its meaning is asked."""
        for term in q.means:
            key = Q.singular(Q.tokens(term))
            for i, clause in self._defined.get(key, [])[:1]:
                if q.defines or len(key) > 1 or re.match(r"(?:Reg|Rule) 2\b", clause):
                    return [(i, clause)]
        return []

    def _texts(self) -> list[str]:
        return [_embed_text(r) for r in self.rows] + [text for _, text in self._variants] + self.everyday

    def _load_vectors(self):
        """Vectors are matched to passages by a hash of the text, so a passage edited after the
        vectors were computed simply has none — it can never be found by its old meaning."""
        n = len(self.rows)
        files = [p for p in (self.folder / "vectors.npz", self.adopted and self.adopted / "vectors.npz") if p and p.exists()]
        if not files:
            return None, None, None
        loaded = [z for p in files if (z := _vectors_in(p))]
        if not loaded:
            return None, None, None
        where = {k: i for i, k in enumerate(k for z in loaded for k in z["keys"].tolist())}
        at = [where.get(k, -1) for k in map(_key, self._texts())]
        self.without_vector = [i for i, v in enumerate(at) if v < 0]
        if self.without_vector:
            log.warning("%d law passages have no vector and are found by their words only", len(self.without_vector))
        table = np.vstack([*(z["vectors"] for z in loaded), np.zeros((1, embedder.DIM), dtype=np.int8)]).astype(np.float32) / 127
        got, m = table[at], n + len(self._variants)
        return got[:n], got[n:m], got[m:]

    # -------------------------------------------------------------- looking up

    def find(self, source: str, ref: str) -> list[int]:
        """Passages for a reference, however finely it was asked for. 230(1)(d) lives in the
        passage "230(1)(a)-(d)"; asking for 230 returns all of it, and "Schedule VI, item 12" means Part A."""
        want = _plain(ref)
        while want:
            schedule, _, item = want.partition(", item ")
            for s in ([source] if source else ["icdr-2018", "lodr-2015", "scrr-1957"]):
                if hit := self._by_ref.get((s, want)):
                    return hit
                if item and "," not in schedule:
                    for (where, at), hit in self._by_ref.items():
                        if where == s and at.startswith(schedule + ",") and at.endswith(", item " + item):
                            return hit
            want = want[:want.rindex("(")].strip() if want.endswith(")") else ""    # a finer clause than the passages record
        return []

    def meant(self, source: str, typed: str) -> tuple[str, str]:
        """The provision somebody means who types "229 (2)", "Regulation 229(2)", "schedule vi part a" or "विनियम 229", as it
        is written here, and what was asked for when that very clause does not exist: Regulation 230 for "Reg 230(9)".
        ("", "") when nothing is found."""
        words = fold(typed).strip()
        if source in self._places:
            page = re.fullmatch(r"(?:pages?\b|pp?\.?|pg\.?)?\s*(\d{1,4})", words)
            want = _plain(f"Page {int(page[1])}" if page else typed)
            return next((p for p in self._places[source] if _plain(p) == want), ""), ""
        for ref in self._said(source, typed):
            ref = self._settled(source, ref)[1]
            found = self.find(source, ref)
            for level in _levels(ref) if found else ():
                if (source, _plain(level)) in self._by_ref or self.holds(source, level):
                    written = next((x for i in found for r in (*self.rows[i]["refs"], self.rows[i]["ref"]) for x in _levels(r)
                                    if _plain(x) == _plain(level)), level)
                    return written, "" if level == ref else ref
        return "", ""

    def _said(self, source: str, typed: str) -> list[str]:
        """The provisions that a few typed words can name, the likeliest first."""
        words, kind = fold(typed).strip(), "rule" if source == "scrr-1957" else "regulation"
        said = [typed] if (source, _plain(typed)) in self._by_ref else []
        return said + [n.ref for n in Q.named(f"{kind} {words}" if words[:1].isdigit() else words) if not n.law and n.source in ("", source)]

    def omitted(self, source: str, typed: str) -> dict | None:
        """What is known of a provision that was taken out of the law: since when, by which amendment, what it said, and
        what stands before and after its place."""
        for ref in self._said(source, typed):
            if there := self._omitted.get((source, _plain(ref))):
                i, a = there
                beside, top = self.around([i], _top(self.rows[i]["ref"])), _top(self.rows[i]["ref"])
                first = _order(top) < _order(ref)       # it stood after the provision that carries the note
                return {"ref": ref, **{k: a.get(k, "") for k in ("wef", "by", "prior")},
                        "before": top if first else beside["before"], "after": beside["after"] if first else top}
        return None

    @cached_property
    def _omitted(self) -> dict[tuple[str, str], tuple[int, dict]]:
        return {(r["source"], _plain(a["at"])): (i, a) for i, r in enumerate(self.rows) for a in r.get("meta", {}).get("amendments", ())
                if a["action"] == "omitted" and re.match(r"(?:Reg|Rule) \d", a.get("at", ""))}

    def around(self, found: list[int], ref: str) -> dict[str, str]:
        """What stands before and after a provision in the text, and what it is a part of."""
        source, top = self.rows[found[0]]["source"], _top(ref)
        if source in self._places:
            i, places = self._places[source].index(ref), ["", *self._places[source], ""]
            return {"before": places[i], "after": places[i + 2], "whole": ""}
        beside = {}
        for name, i, step in (("before", min(found), -1), ("after", max(found), 1)):
            i += step
            # from a whole regulation on to the next whole one, from a clause on to the next clause
            while 0 <= i < len(self.rows) and self.rows[i]["source"] == source and (not self.rows[i]["ref"] or ref == top and _top(self.rows[i]["ref"]) == top):
                i += step
            there = self.rows[i]["ref"] if 0 <= i < len(self.rows) and self.rows[i]["source"] == source else ""
            beside[name] = _top(there) if ref == top else there
        return {**beside, "whole": "" if ref == top else top}

    def contents(self, source: str) -> list[dict]:
        """The chapters and schedules of a text with their provisions, in its order. The chapters of a circular have their
        pages, a page on which one ends and the next begins stands under both; a note has its headings."""
        if source in self._places:
            return self._chapters(source) if self.sources[source]["url"] else self._headings(source)
        parts: list[dict] = []
        seen: set[str] = set()
        for row in self.rows:
            if row["source"] != source or not row["ref"] or (top := _top(row["ref"])) in seen:
                continue
            seen.add(top)
            above, _, own = row["heading"].rpartition(" > ")
            if _DIVISION.match(own):                # a provision without a title of its own
                above, own = row["heading"], ""
            if not parts or parts[-1]["title"] != above:
                parts.append({"title": above, "provisions": []})
            title = "" if own.startswith((top.partition(",")[0], "See ")) else re.sub(r"^\(?\d{1,2}\)?\s+", "", own)
            parts[-1]["provisions"].append({"ref": top, "title": title or self._items(source, top)})
        return parts

    def _items(self, source: str, ref: str) -> str:
        """What the items of a schedule are about, as their first words say: "(8) Capital structure:"."""
        m = re.search(r", items? \(?(\d+)\)?(?: to \(?(\d+)\)?)?$", ref)
        if not m:
            return ""
        names: dict[str, str] = {}
        for i in self.find(source, ref):
            for line in self.rows[i]["text"].split("\n"):
                if (t := _TITLED.match(line)) and int(m[1]) <= int(t[1]) <= int(m[2] or m[1]) and "follow" not in line.lower():
                    names.setdefault(t[1], (t[2] or t[3]).strip())
        return "; ".join(names.values())

    def _chapters(self, source: str) -> list[dict]:
        parts: list[dict] = []
        said: set[str] = set()
        for row in self.rows:
            if row["source"] != source:
                continue
            path = [h for h in row["heading"].split(" > ") if not _LEADERS.search(h)]   # "Chapter I ........ 6" stands in the printed contents
            deep = 2 if len(path) > 1 and _SECTION.match(path[1]) else 1
            title = " > ".join(path[:deep]) if path or not parts else parts[-1]["title"]
            if not parts or parts[-1]["title"] != title:
                parts.append({"title": title, "provisions": []})
                said = set()
            pages = {p["ref"]: p for p in parts[-1]["provisions"]}
            for n in range(row["page"][0], row["page"][-1] + 1):        # a table read column by column goes back a page
                pages.setdefault(f"Page {n}", {"ref": f"Page {n}", "title": ""})
            parts[-1]["provisions"] = sorted(pages.values(), key=lambda p: int(p["ref"][5:]))
            begins = pages[f"Page {row['page'][0]}"]
            begins["title"] = begins["title"] or next((h for h in path[deep:] if h not in said), "")
            said.update(path[deep:])
        return parts

    def _headings(self, source: str) -> list[dict]:
        paths = [p.split(" > ") for p in self._places[source]]
        title = len(paths) > 1 and all(p[0] == paths[0][0] for p in paths)              # everything stands under the title of the note
        parts: list[dict] = []
        for ref, path in zip(self._places[source], paths):
            top, *under = path[1:] if title and len(path) > 1 else path
            if not parts or parts[-1]["title"] != top:
                parts.append({"title": top, "provisions": []})
            parts[-1]["provisions"].append({"ref": ref, "title": " > ".join(under)})
        return parts

    def saying(self, source: str, words: str) -> list[int]:
        """Passages of a circular or a note, which have no numbers, by words that stand in them."""
        want = fold(words)
        return [r["id"] for r in self.rows if r["source"] == source and want in self._matched[r["id"]]]

    def holds(self, source: str, ref: str) -> bool:
        """Whether there is a provision with this very number. ``find`` is kinder: for Regulation 230(9) it gives Regulation 230."""
        want, finer = _plain(ref), []
        while want and not any(_plain(want) in _levels(_plain(r)) for i in self.find(source, want) for r in (self.rows[i]["ref"], *self.rows[i]["refs"])):
            if not want.endswith(")"):
                return False
            finer.append(want[want.rindex("("):])
            want = want[:want.rindex("(")].strip()
        return bool(want) and any(all(x in self._matched[i].replace(" ", "") for x in finer) for i in self.find(source, want))

    def _settled(self, source: str, ref: str) -> tuple[str, str]:
        """ "Rule 230" is how many people say Regulation 230, and "Regulation 19(2)(b)" how many say Rule 19(2)(b)."""
        kind, _, label = ref.partition(" ")
        other = {"Reg": f"Rule {label}", "Rule": f"Reg {label}"}.get(kind)
        return (source, other) if other and not self.holds(source, ref) and self.holds(source, other) else (source, ref)

    def _speak_of(self, away: Named) -> list[int]:
        """Passages that mention a provision of a law whose text is not here, those that name the very clause first."""
        kind, number = re.match(r"(\w+) (\w+)", away.ref).groups()
        how = {"Section": r"\b(?:sections?|secs?|ss?)\b", "Article": r"\barticles?\b", "Reg": r"\breg(?:ulation)?s?\b", "Rule": r"\brules?\b"}.get(kind, r"\bschedule\b")
        there = re.compile(rf"{how}[^;\n]{{0,80}}?(?<![\w(]){number}\b", re.I)
        whole, part = [], []
        for row in self.rows:
            if not there.search(row["text"]):
                continue
            its = "the Companies Act" if row["source"] == "notes-companies-act" else ""
            for n in Q.named(row["text"]):
                law = its if n.law == "an Act" and its else n.law
                if not law or n.ref.split(" ")[0] != away.ref.split(" ")[0] or "an Act" not in (law, away.law) and law != away.law:
                    continue
                if n.ref == away.ref or n.ref.startswith(away.ref + "("):
                    whole.append(row["id"])
                    break
                if away.ref.startswith(n.ref + "("):
                    part.append(row["id"])
        return list(dict.fromkeys(whole + part))

    def known(self, word: str) -> bool:
        with self._lock:
            row = self._db.execute("SELECT 1 FROM p WHERE p MATCH ? LIMIT 1", (match_any([word]),)).fetchone()
            return bool(row) or bool(self._db.execute("SELECT 1 FROM t WHERE t MATCH ? LIMIT 1",
                                                      (match_any([word]),)).fetchone())

    def written(self, word: str) -> bool:
        """Whether a word is spelt as the law or a topic spells it, whatever its ending. ``known`` is too kind for
        this: to the search index "hering" is a form of "here". And "discont" is no form of "discontinue"."""
        ends = _PLAIN_END.sub("", word)
        return word in self._usual or len(ends) >= 4 and any(w.startswith(ends) and _ENDING.fullmatch(w[len(ends):] or "s")
                                                             for w, _, _ in self._spelt.get(word[0], ()))

    def near(self, word: str, least: int = 5, before: str = "", after: str = "", among=None) -> str:
        """The word of the law that a misspelt one stands for, or "". Between two, the one its neighbours go with.
        ``among(word)`` says which words count, when it is not the law that is searched."""
        may = [w for w in Q.nearest(word, self._spelt, least) if among is None or among(w)][:4]
        if len(may) > 1:
            with self._lock:
                beside = {w: sum(self._db.execute("SELECT count(*) FROM p WHERE p MATCH ?", (f'"{a} {b}"',)).fetchone()[0]
                                 for a, b in ((before, w), (w, after)) if a and b) for w in may}
            may.sort(key=lambda w: -beside[w])
        return may[0] if may else ""

    def _near(self, a: str, b: str) -> bool:
        """Whether two words stand within three of each other anywhere in the law or in a topic."""
        both = (f'NEAR("{a}" "{b}", 2)',)
        with self._lock:
            return bool(self._db.execute("SELECT 1 FROM p WHERE p MATCH ? LIMIT 1", both).fetchone()
                        or self._db.execute("SELECT 1 FROM t WHERE t MATCH ? LIMIT 1", both).fetchone())

    def count(self, word: str) -> int:
        with self._lock:
            return self._db.execute("SELECT count(*) FROM p WHERE p MATCH ?", (match_any([word, Q.spelled(word)]),)).fetchone()[0]

    # -------------------------------------------------------------- searching

    def search(self, text: str, k: int = 6, *, everything: bool = False) -> dict:
        """Ranked passages in three lanes, with the reason when nothing is good enough."""
        started = time.perf_counter()
        q = Q.parse(text, self.sounds, self.known, self.near, self.written)
        q.refs = [self._settled(*r) for r in q.refs]
        lists, topic_hits, best, closest = self._candidates(q)
        scores = fuse(lists)
        for i, s in list(scores.items()):
            scores[i] = s * self._prior(i, q)
        meant = {} if q.refs else dict(self.defined(q))
        exact: list[int] = list(meant)
        for source, ref in q.refs:
            exact += [i for i in self.find(source, ref) if i not in exact]
        rest = [w for w in Q.tokens(Q.without(q.text)) if w not in Q._STOP and w not in _SAYS and len(w) > 1] if q.refs or q.foreign else []
        about = self._about(q, rest) if q.foreign and not exact else []
        decided = asked(q, self.count, len(self.rows)) if (q.asks_change or q.perhaps_change) and not (exact or q.refs or q.foreign) else None
        if decided and not q.asks_change and decided.sure < 0.6:
            decided = None
        first = {} if not decided else self._decided(decided) if not q.paper else self._papers() if decided.everything else {}
        if len(q.refs) > 1:                         # two regulations asked about are both shown
            found = [self.find(*r)[:max(2, k // len(q.refs))] for r in q.refs]
            exact = list(dict.fromkeys(i for f in found for i in f))
        if rest and len(q.refs) == 1:               # "what does regulation 230 say about firm finance?"
            exact.sort(key=lambda i: -scores.get(i, 0.0))
        lanes: dict[str, list[dict]] = {"law": [], "coming": [], "notes": []}
        wide = everything or bool(_OTHER_ISSUE.search(fold(q.english)) and not q.refs)
        its = set(self.topics[closest]["passages"]) if closest is not None else set()
        for i in [*exact, *about, *first, *sorted((i for i in scores if i not in {*exact, *about, *first}), key=scores.get, reverse=True)]:
            row = self.rows[i]
            lane = LANES[self.sources[row["source"]]["status"]]
            if len(lanes[lane]) >= k or (row["scope"] != "sme" and not wide and i not in its and i not in exact and i not in about and i not in first):
                continue
            clause, said = first.get(i, (meant.get(i, ""), []))
            lanes[lane].append({**self.present(i, scores.get(i, 0.0), topic_hits.get(i), i in exact), "clause": clause,
                                "mentions": i in about, "decided": i in first, "said": said})
        leads = "coming" if (q.asks_change or decided) and lanes["coming"] and not exact else "law"
        trust = self._trust(q, best, "law", lanes[leads] or lanes["coming"] or lanes["notes"], exact)
        if meant and not q.defines:                 # "promoter group", "who is the promoter?": perhaps their own is meant
            trust["score"] = 0.7
        if about:
            leads = LANES[self.sources[self.rows[about[0]]["source"]]["status"]]
            trust = {"ok": True, "score": 0.6, "why": ""}
        elif q.foreign and not exact:               # another law's section that nothing here speaks of
            if not rest or trust["score"] < 0.6:
                trust = {"ok": False, "score": min(trust["score"], 0.3), "why": _away(q.foreign, False)}
            return self._result(q, lanes, leads, meant, trust, _away(q.foreign, False) if trust["ok"] else "", started)
        elif first:
            trust = {"ok": True, "score": round(0.6 + 0.35 * min(1.0, decided.sure), 2), "why": ""}
            return self._result(q, lanes, "coming", meant, trust, "", started, decided)
        # the Companies Act and the fees of the exchanges are only in the notes
        act = not exact and not about and bool(_ACT.search(q.text))
        nearest = not exact and not about and best["ours"] >= _OURS and any(self._is_note[i] for i in its)
        if act or nearest or not trust["ok"]:
            other = self._trust(q, best, "notes", lanes["notes"], [])
            if other["ok"] and (act or nearest or other["score"] >= 0.6):
                leads, trust = "notes", other
        note = _away(q.foreign, bool(about)) or self._numbered(q)
        if note and not trust["ok"]:
            trust, note = {**trust, "why": note}, ""
        return self._result(q, lanes, leads, meant, trust, note, started, decided)

    def _about(self, q: Q.Query, rest: list[str]) -> list[int]:
        """Passages that mention the foreign provision a question names, and what else the question is about."""
        found = list(dict.fromkeys(i for n in q.foreign for i in self._speak_of(n)))
        weights = {w: self._weight(w) for w in rest}
        if not weights:
            return found
        covers = {i: sum(weights[w] for w in weights if Q.present(w, f"{fold(self.rows[i]['heading'])} {self._matched[i]}"))
                  / sum(weights.values()) for i in found}
        return sorted((i for i in found if covers[i] >= 0.5), key=lambda i: -covers[i])

    def _numbered(self, q: Q.Query) -> str:
        """What to say of a number that no provision here has."""
        said = []
        for source, ref in q.refs:
            if not self.holds(source, ref):
                got = self.find(source, ref)
                near = min((r for i in got for r in (self.rows[i]["ref"], *self.rows[i]["refs"])), key=len, default="")
                said.append(f"There is no {_full(ref)} in the texts held here" + (f"; what follows is {_full(near.split('(')[0])}." if near else "."))
        return " ".join(said)

    def _result(self, q: Q.Query, lanes: dict, leads: str, meant: dict, trust: dict, note: str, started: float, decided: Asked | None = None) -> dict:
        return {"question": q.asked or q.text, "language": q.language, "understoodAs": q.english if q.language != "en" else q.text if q.asked else "",
                "lanes": lanes, "leads": leads, "defines": bool(meant and q.defines),
                "answerable": trust["ok"], "why": trust["why"], "note": note, "confidence": trust["score"],
                "ms": round(1000 * (time.perf_counter() - started), 1), "query": q, "decided": decided}

    def _decided(self, what: Asked) -> dict[int, tuple[str, list[str]]]:
        """The passages of SEBI's decision that a question about it is answered from, with its words, and for the first two
        changes the rule of today they do away with."""
        out: dict[int, tuple[str, list[str]]] = {}
        for name in what.ids or (["decided", "applies"] if what.everything else ["applies"]):
            source, words = registry.in_words([name])
            for w in words:
                for i in self.saying(source, w)[:1]:
                    out.setdefault(i, ("", []))[1].append(w)
        for name in what.ids[:2]:
            for ref in next(c["affects"][:1] for c in registry.changes() if c["id"] == name):
                for i in self.find("icdr-2018", ref)[:1]:
                    out.setdefault(i, (ref, []))
        return out

    def _papers(self) -> dict[int, tuple[str, list[str]]]:
        """What the consultation papers are about, each in the words it begins with."""
        return {r["id"]: ("", []) for r in self.rows if self.sources[r["source"]]["status"] == "proposed" and _OBJECTIVE.fullmatch(r["heading"])}

    def _candidates(self, q: Q.Query):
        words = match_any([*q.words, *q.figures])
        with self._lock:
            kw = [r[0] - 1 for r in self._db.execute(
                "SELECT rowid FROM p WHERE p MATCH ? ORDER BY bm25(p, 2.0, 2.0, 1.0) LIMIT ?", (words, 4 * _TAKE))] \
                if words else []
            kt = [r[0] - 1 for r in self._db.execute(
                "SELECT rowid FROM t WHERE t MATCH ? ORDER BY bm25(t, 2.5, 1.0) LIMIT 25", (words,))] if words else []
        best = dict.fromkeys(("law", "notes", "topic", "elsewhere", "ours", "theirs"), 0.0)     # closest meaning found, by lane
        # a definition is not what a question about a limit asks for, however much alike the words are
        meanings = {t for t in kt if any(self._only_defines(self.rows[i]) for i in self.topics[t]["passages"][:1])} \
            if not self._asks_meaning(q) else set()
        dense: list[int] = []
        read: list[int] = []
        typed: list[int] = []
        clear: list[int] = []
        model = embedder.get()
        if model is None or self._vectors is None:
            clear, best["theirs"] = self._same_words(q, [t for t in kt if t not in meanings])
            best["ours"] = _OURS_EN if clear else 0.0
        else:
            if q.english:
                v = model.query(q.english)
                s = self._vectors @ v
                dense = np.argsort(-s)[:4 * _TAKE].tolist()
                best |= {"law": float(s[~self._is_note].max()), "notes": float(s[self._is_note].max(initial=0.0)),
                         "topic": float((self._topic_vectors @ v).max()), "elsewhere": float((self._everyday_vectors @ v).max())}
                read, ahead = self._closest_topics(v)
            asked = q.asked or q.text
            if asked != q.english:                  # what we recognised of another language is often only half the question
                v = model.query(asked)
                typed, ahead = self._closest_topics(v)
                if q.asked:                         # a word that was mended may have been right: "driving"
                    best["elsewhere"] = max(best["elsewhere"], float((self._everyday_vectors @ v).max()))
            best["ours"] = float((self._topic_vectors @ v).max()) - float((self._everyday_vectors @ v).max())
            best["theirs"] = best["ours"] <= -_THEIRS
            if ahead >= _AHEAD and best["ours"] >= _SURE:
                clear = [t for t in (typed or read)[:1] if t not in meanings]
        # a topic found by its words has to say a good part of the question: "fee" alone leads anywhere
        asked_for = {w: self._weight(w) for w in self._content(q)}
        part = _HEARD * sum(asked_for.values())
        kt = [t for t in kt if sum(n for w, n in asked_for.items() if Q.present(w, self._topic_words[t])) >= part]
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

        return [(kw, 1.0), (dense, 1.0), (spread(kt), 1.3), (spread(read), 0.8 if typed else 1.6), (spread(typed), 2.0),
                (spread(clear), 3.0)], topic_hits, best, clear[0] if clear else None

    def _same_words(self, q: Q.Query, topics: list[int]) -> tuple[list[int], bool]:
        """Without the model: the topic with a line that says nearly all the question says and little else, when it stands
        out; and whether an everyday question says it better. The figures in a line are its answer and not something else:
        "Limit on general corporate purposes: fifteen per cent or ten crore rupees"; and those of the question a guess at it,
        when it is about two other things at least: "regulation 999" is not about regulations."""
        units = [(w,) for w in self._content(q)] if q.language == "en" else q.units
        others = [u for u in units if not all(w.isdigit() or w in Q.NUMBERS for w in u)]
        weights = {u: max(map(self._weight, u)) for u in (others if len(others) > 1 else units)}
        total = sum(weights.values())
        if not total:
            return [], False

        def alike(line: str) -> float:
            said = [u for u in weights if Q.present(u, line)]
            words = [w for w in Q.tokens(line) if w not in Q._STOP and w not in Q.NUMBERS and not w.isdigit()] if said else []
            return sum(weights[u] for u in said) / total + 0.4 * sum(any(Q.present(w, x) for u in said for w in u) for x in words) / max(1, len(words))
        scores = {t: max(map(alike, self._lines[t])) for t in topics}
        best = sorted(scores, key=scores.get, reverse=True)
        first, second = [*(scores[t] for t in best[:2]), 0.0, 0.0][:2]
        theirs = max(map(alike, self.folded), default=0.0) - first >= _THEIRS_SAID
        return best[:1] if first >= 1.0 and first - second >= 0.05 else [], theirs

    def _closest_topics(self, v) -> tuple[list[int], float]:
        """The topics closest in meaning, and how far the first is ahead of the second."""
        similar = self._topic_vectors @ v
        seen: dict[int, float] = {}
        for j in np.argsort(-similar)[:60]:
            seen.setdefault(self._variants[j][0], float(similar[j]))
        first = [*seen.values(), 0.0][:2]
        return list(seen)[:25], first[0] - first[1]

    def usual(self, q: Q.Query, model) -> float | None:
        """How close in meaning a question is to the everyday questions that no filing answers. Without their
        vectors nobody can tell."""
        if self._everyday_vectors is None or not len(self._everyday_vectors):
            return None
        asked = [q.text if q.language == "en" or not q.english else q.english, q.asked, q.text if q.language != "en" else ""]
        return max(float((self._everyday_vectors @ model.query(t)).max()) for t in dict.fromkeys(asked) if t)

    def _asks_meaning(self, q: Q.Query) -> bool:
        return q.defines or bool(self.defined(q)) or bool(_MEANING.search(fold(q.text)))

    @staticmethod
    def _only_defines(row: dict) -> bool:
        """Says what a word means. "How much may go to general corporate purposes?" does not ask what these are."""
        return row["source"] == "icdr-2018" and row["ref"].startswith("Reg 2(1)")

    def _prior(self, i: int, q: Q.Query) -> float:
        row = self.rows[i]
        src = self.sources[row["source"]]
        p = {1: 1.0, 2: 0.85, 3: 1.15, 4: 1.0, 5: 1.0}[src["authority"]]
        if row["source"] == q.law:
            p *= 1.3
        if row["source"] == "lodr-2015":
            # LODR governs a company after it lists; before that the ICDR answers
            p *= 1.1 if re.search(r"\b(listed|after listing|post.listing|annual report|lodr)\b", fold(q.english)) else 0.8
        # A Board decision replaces the consultation it came from, unless the paper itself is asked about
        if q.paper:
            p *= {"proposed": 1.3, "approved": 0.6}.get(src["status"], 1.0)
            under = row["heading"].rsplit(" > ", 1)[-1]     # what it proposes, and not today's rule or an example, which it prints first
            p *= 1.2 if _PROPOSES.search(under) else 0.7 if _BESIDE_IT.search(under) else 1.0
        elif src["status"] == "proposed" and not re.search(r"\b(consult\w*|propos\w*|paper|october)\b", fold(q.english)):
            p *= 0.75
        if self._only_defines(row) and not self._asks_meaning(q):
            p *= 0.7
        # "held by persons other than the promoters" is not about promoters
        if (m := _OTHER_THAN.search(row["heading"])) and m.group(1).lower()[:7] in fold(q.english) \
                and not re.search(r"\b(other|others|non|not|except|public|besides)\b", fold(q.english)):
            p *= 0.75
        # "Do we need one?" is answered where the requirement is laid down, which is sub-regulation (1).
        # What follows it says how, when and by whom.
        if _FIRST.fullmatch(row["ref"]) and q.expects in ("", "date", "place") and (q.must or _NEEDED.search(q.english)):
            p *= 1.25
        if q.expects in ("duration", "amount"):     # "how long…" is answered by a period, "how much…" by a figure
            has = (Q.HAS_DURATION if q.expects == "duration" else Q.HAS_AMOUNT).search(row["text"])
            p *= 1.15 if has else 0.85
        return p

    def _trust(self, q: Q.Query, best: dict, lane: str, lead: list[dict], exact: list[int]) -> dict:
        """Is there an answer here at all? Judged on what the best passage says, not on how it ranked: how much of
        the question it covers, how close it is in meaning, and whether an everyday question is closer still
        ("how do I open a savings bank account" shares every word with some regulation)."""
        if exact:
            return {"ok": True, "score": 1.0, "why": ""}
        if not lead:
            return {"ok": False, "score": 0.0, "why": "Nothing in the library matches this question."}
        weights = {w: self._weight(w) for w in self._content(q)}
        if weights and all(w.isdigit() or w in Q.NUMBERS for w in weights):
            return {"ok": False, "score": 0.0, "why": "A number alone does not say what you would like to know."}
        total = sum(weights.values()) or 1.0

        def covers(body: str) -> float:
            return sum(weights[w] for w in weights if Q.present(w, body)) / total
        bodies = [fold(f"{h['ref']} {h['heading']} {h['topic']} {h['text']}") for h in lead[:3]]
        covered = max(map(covers, bodies))
        said = max((covers(line) for h in lead[:3] for line in self._asked.get(h["topic"], ())), default=0.0)
        if said >= 0.6:                             # a line of its topic asks the same; a word here and there proves nothing
            covered = max(covered, said)
        strange = self._elsewhere | {w for p in _pairs(q.text) if p in self._together for w in p}
        if q.language != "en":                          # in English a "house" may be a clearing house
            strange |= {w for term in q.gloss if term in self._everyday for w in Q.tokens(term)}
        away = sum(weights[w] for w in weights if w in strange) / total
        meaning = max(best[lane], best["topic"] if lane == "law" else 0.0)
        if meaning:
            score = 0.65 * covered + 0.35 * _within(meaning - 0.82, 0.08) - 0.3 * away \
                - 0.5 * _within(best["elsewhere"] - max(best["topic"], best[lane] - 0.03), 0.03)
        else:
            score = covered - away - 0.5 * _within(max(map(covers, self.folded), default=0.0) - covered, 0.3)
        score = round(max(0.0, score), 2)
        if q.language != "en" and (not q.specific and not self._one_topic(q) or q.daily):       # only everyday words were recognised
            score = min(score, 0.3)
        ours = _OURS if q.language != "en" else _OURS_EN
        if lane == "law" and best["ours"] >= ours and not away:
            score = max(score, round(0.5 + 0.4 * _within(best["ours"] - ours, 0.05), 2))
        elif best["theirs"]:
            score = min(score, 0.3)
        lost = [w for w in weights if not Q.present(w, " ".join(bodies))]
        why = "" if score >= _ENOUGH else "The regulations here do not seem to cover this" + (
            ": nothing found about " + ", ".join(f"“{w}”" for w in lost[:3]) if lost else "") + "."
        return {"ok": score >= _ENOUGH, "score": score, "why": why}

    def _content(self, q: Q.Query) -> list[str]:
        """The words of a question that say what it is about."""
        return list(dict.fromkeys([w for w in Q.tokens(q.subject) if w not in Q._STOP] if q.language == "en" else q.words + q.unknown))

    def _one_topic(self, q: Q.Query) -> bool:
        """Everyday words that belong together in one topic of the law: "newspaper" and "advertisement"."""
        about = q.subjects
        return len(about) > 1 and any(all(Q.present(u, text) for u in about) for text in self._topic_words)

    def _weight(self, word: str) -> float:
        return idf(self.count(word), len(self.rows))

    def present(self, i: int, score: float = 0.0, topic: int | None = None, exact: bool = False) -> dict:
        row = self.rows[i]
        src = self.sources[row["source"]]
        return {"id": i, "ref": row["ref"], "refs": row["refs"], "heading": row["heading"], "text": row["text"],
                "page": row["page"], "kind": row["kind"], "meta": row.get("meta", {}), "score": round(score, 5),
                "topic": self.topics[topic]["topic"] if topic is not None else "",
                "topicRef": self.topics[topic]["ref"].partition("#")[2] if topic is not None else "", "exact": exact,
                "source": {k: src[k] for k in ("id", "title", "short", "status", "as_of", "url", "page")}}


def _away(foreign: list[Named], mentioned: bool) -> str:
    """Said when a question names a provision of a law whose text is not here."""
    if not foreign:
        return ""
    laws = " and ".join(dict.fromkeys("that Act" if n.law == "an Act" else "that law" if n.law == "another law" else n.law for n in foreign))
    which = " and ".join(dict.fromkeys(_full(n.ref) for n in foreign))
    return f"The text of {laws} is not in this library. " + (f"What follows only mentions {which}." if mentioned else f"Nothing here speaks of {which}.")


def _full(ref: str) -> str:
    return re.sub(r"^Reg ", "Regulation ", ref)


def _plain(ref: str) -> str:
    """A reference as it is looked up: "Schedule VI, Part A, item (10)(F)" is "schedule vi, part a, item 10(f)"."""
    return re.sub(r"\bitem \((\w+)\)", r"item \1", re.sub(r"\s+", " ", ref).strip().lower())


def _levels(ref: str):
    """"schedule vi, part a, item 10(f)" and everything it is a part of, up to "schedule vi"."""
    while ref:
        yield ref
        shorter = re.sub(r"\([^()]*\)$", "", ref).strip()
        ref = shorter if shorter != ref else ref.rpartition(",")[0]


def _top(ref: str) -> str:
    """The regulation, rule or item of a schedule that a clause is a part of: "Reg 229" of "Reg 229(2)"."""
    return re.sub(r",\s*items?$", "", re.sub(r"(?:\([^()]*\)(?:\s*(?:-|to|and)\s*(?=\())?)+$", "", ref).strip())


def _order(ref: str) -> tuple[int, str]:
    """Where "Reg 59A" comes among the regulations."""
    m = re.search(r"(\d+)([A-Z]*)", ref)
    return (int(m[1]), m[2]) if m else (0, "")


def _pairs(text: str) -> list[tuple[str, str]]:
    """The words of a question that stand side by side when the small ones are left out."""
    words = [w for w in Q.tokens(text) if w not in Q._STOP and len(w) > 1]
    return list(zip(words, words[1:]))


def _within(x: float, width: float) -> float:
    """0 up to nought, 1 from ``width`` on, and evenly between."""
    return min(1.0, max(0.0, x / width))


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


def _vectors_in(path: Path):
    """The vectors kept in a file, unless another model made them: then they mean something else."""
    if not path.exists():
        return None
    z = np.load(path, allow_pickle=False)
    made_by = str(z["model"]) if "model" in z.files else "an unknown model"
    if made_by == embedder.MADE_BY:
        return z
    log.warning("the vectors in %s were made by %s and are not used; this version searches with %s", path, made_by, embedder.MADE_BY)
    return None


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
        if z := _vectors_in(path):
            keys, vectors = z["keys"].tolist() + keys, np.vstack([z["vectors"], vectors])
        with open(path.with_suffix(".tmp"), "wb") as f:
            np.savez_compressed(f, keys=np.array(keys), vectors=vectors, model=np.array(embedder.MADE_BY))
        path.with_suffix(".tmp").replace(path)


def build_vectors(folder: Path = FOLDER) -> None:
    """Compute vectors for the committed corpus. Only text that changed is computed again."""
    path = folder / "vectors.npz"
    old = {}
    if z := _vectors_in(path):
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
                        model=np.array(embedder.MADE_BY))
    print(f"vectors: {len(todo)} computed, {len(kept) - len(set(keys[i] for i in todo))} unchanged")


def _key(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:20]
