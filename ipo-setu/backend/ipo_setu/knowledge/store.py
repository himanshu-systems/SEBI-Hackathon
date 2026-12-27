"""The document library: everything an issuer uploaded, page by page, in one SQLite file.

One file because the whole product should run on a laptop or a small server with nothing else
to install or operate. It holds the pages, the passages, a full-text index and the vectors.

Each workspace is reached with a long random key that only its owner holds. The key itself is
never stored — only its hash — so a copy of the database does not open anybody's workspace,
and one company can never list, search or guess at another's documents.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import secrets
import shutil
import sqlite3
import threading
import time
import zlib
from collections import Counter, OrderedDict
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Iterable

import numpy as np

from ..machine import library_folder
from . import embedder, query as Q
from .rank import ENOUGH, TOKENIZER, fuse, idf, is_column_word, match_any, rerank, row_labels, trust
from .readers import Block, Page
from .shortforms import short_forms
from .textnorm import fold, fold_lines

try:
    import fcntl
except ImportError:                     # Windows
    fcntl = None

log = logging.getLogger(__name__)

_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS workspace (id TEXT PRIMARY KEY, created REAL, used REAL);
CREATE TABLE IF NOT EXISTS document (
    id TEXT PRIMARY KEY, workspace TEXT NOT NULL REFERENCES workspace(id) ON DELETE CASCADE,
    name TEXT NOT NULL, kind TEXT, category TEXT, bytes INTEGER, sha256 TEXT,
    state TEXT NOT NULL, error TEXT, pages INTEGER, read INTEGER DEFAULT 0,
    passages INTEGER DEFAULT 0, vectors INTEGER DEFAULT 0, created REAL, finished REAL,
    starts INTEGER DEFAULT 0, cut INTEGER);
CREATE UNIQUE INDEX IF NOT EXISTS document_once ON document(workspace, sha256);
CREATE TABLE IF NOT EXISTS page (
    doc TEXT NOT NULL REFERENCES document(id) ON DELETE CASCADE, number INTEGER NOT NULL, label TEXT,
    method TEXT, language TEXT, confidence REAL, problem TEXT, blocks TEXT, layout BLOB, unsure TEXT, PRIMARY KEY (doc, number)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS passage (
    id INTEGER PRIMARY KEY, doc TEXT NOT NULL REFERENCES document(id) ON DELETE CASCADE,
    first INTEGER, last INTEGER, label TEXT, kind TEXT, heading TEXT, language TEXT, body TEXT, vector BLOB);
CREATE INDEX IF NOT EXISTS passage_doc ON passage(doc);
CREATE TABLE IF NOT EXISTS short (
    doc TEXT NOT NULL REFERENCES document(id) ON DELETE CASCADE, short TEXT, long TEXT, PRIMARY KEY (doc, short, long)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS record (
    workspace TEXT NOT NULL REFERENCES workspace(id) ON DELETE CASCADE, kind TEXT NOT NULL, id TEXT NOT NULL,
    body TEXT NOT NULL, changed REAL, PRIMARY KEY (workspace, kind, id));
CREATE TABLE IF NOT EXISTS setting (name TEXT PRIMARY KEY, value TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(heading, labels, body, tokenize="{TOKENIZER}");
"""


_GONE = "This workspace does not exist or has been erased."


class NotFound(LookupError):
    pass


class _Turns:
    """One line for everybody who writes: the threads of the server and the process that reads uploaded files. SQLite lets a
    process that has to wait ask again every tenth of a second; a busy server never left it such a gap, and after half a minute
    a file was given up as unreadable. Here whoever writes makes the next one stand at the door before letting others in line."""

    def __init__(self, folder: Path):
        self._ours = threading.RLock()
        self._deep = 0
        self._line = self._door = None
        if fcntl:
            try:
                self._line, self._door = ((folder / name).open("a") for name in ("next.lock", "write.lock"))
                fcntl.flock(self._line, fcntl.LOCK_EX)
                fcntl.flock(self._line, fcntl.LOCK_UN)
            except OSError:                                 # a disk that knows no such locks: SQLite's own still keep order
                self._line = None

    def __enter__(self) -> None:
        self._ours.acquire()
        try:
            if not self._deep and self._line:
                fcntl.flock(self._line, fcntl.LOCK_EX)
                try:
                    fcntl.flock(self._door, fcntl.LOCK_EX)
                finally:
                    fcntl.flock(self._line, fcntl.LOCK_UN)
        except BaseException:
            self._ours.release()
            raise
        self._deep += 1

    def __exit__(self, *_) -> None:
        self._deep -= 1
        if not self._deep and self._line:
            fcntl.flock(self._door, fcntl.LOCK_UN)
        self._ours.release()


class Store:
    def __init__(self, where: Path | None = None, patience: float = 30):
        """``patience``: seconds to wait for another program that is writing. Somebody waits for the server's answer; nobody
        for the process that reads files."""
        self.where = Path(where or library_folder())
        self.files = self.where / "files"
        self.files.mkdir(parents=True, exist_ok=True)
        self._patience = patience
        self._local = threading.local()
        self._write = _Turns(self.where)
        self._matrix: OrderedDict[str, tuple] = OrderedDict()      # workspace -> (stamp, ids, documents, vectors)
        self._matrices = threading.Lock()
        with self._write, self.db as db:
            db.executescript(_SCHEMA)
            for table, name, kind in (("page", "layout", "BLOB"), ("page", "unsure", "TEXT"), ("document", "starts", "INTEGER DEFAULT 0"), ("document", "cut", "INTEGER")):
                if name not in {r["name"] for r in db.execute(f"PRAGMA table_info({table})")}:      # made by an earlier version
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
            made_by = db.execute("SELECT value FROM setting WHERE name='vectors made by'").fetchone()
            if not made_by or made_by[0] != embedder.MADE_BY:   # another model's vectors point elsewhere: make them again
                db.execute("UPDATE passage SET vector=NULL WHERE vector IS NOT NULL")
                db.execute("UPDATE document SET vectors=0 WHERE vectors > 0")
                db.execute("INSERT OR REPLACE INTO setting VALUES ('vectors made by', ?)", (embedder.MADE_BY,))
            try:
                db.execute("INSERT INTO words(words, rank) VALUES ('secure-delete', 1)")
                self._scrubs = True
            except sqlite3.OperationalError:                # SQLite before 3.42
                self._scrubs = False

    @property
    def db(self) -> sqlite3.Connection:
        """One connection a thread. WAL lets people search while a file is being read in."""
        c = getattr(self._local, "db", None)
        if c is None:
            c = sqlite3.connect(self.where / "library.db", timeout=self._patience)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA synchronous=NORMAL")
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("PRAGMA secure_delete=ON")            # erased means overwritten, not just unlisted
            self._local.db = c
        return c

    @contextmanager
    def _moment(self):
        """Everything read inside is as it was at one moment. The numbers of erased passages are given out again: without
        this, a search that began before a file was erased could end by showing a passage of the file saved after it."""
        db = self.db
        if db.in_transaction:
            yield
            return
        db.execute("BEGIN")
        try:
            yield
        finally:
            db.commit()

    # -------------------------------------------------------------- workspaces

    def open_workspace(self) -> str:
        key = secrets.token_urlsafe(32)
        now = time.time()
        with self._write, self.db as db:
            db.execute("INSERT INTO workspace VALUES (?,?,?)", (_hash(key), now, now))
        return key

    def workspace(self, key: str | None) -> str:
        """The workspace a key opens. The same error whether the key is malformed or merely unknown."""
        if key and 32 <= len(key) <= 128:
            wid = _hash(key)
            row = self.db.execute("SELECT used FROM workspace WHERE id=?", (wid,)).fetchone()
            if row:
                if time.time() - row["used"] > 3600:
                    with self._write, self.db as db:
                        db.execute("UPDATE workspace SET used=? WHERE id=?", (time.time(), wid))
                return wid
        raise NotFound(_GONE)

    def erase_workspace(self, wid: str) -> int:
        gone, left = 0, True
        while left:
            for r in self.db.execute("SELECT id FROM document WHERE workspace=?", (wid,)).fetchall():
                gone += self._delete(wid, r["id"])
            with self._write, self.db as db:                # not while a file that arrived meanwhile still has to be erased
                db.execute("DELETE FROM workspace WHERE id=? AND NOT EXISTS (SELECT 1 FROM document WHERE workspace=?)", (wid, wid))
                left = db.execute("SELECT 1 FROM workspace WHERE id=?", (wid,)).fetchone() is not None
        self._scrub()
        return gone

    def expire(self, days: float) -> int:
        """Erase workspaces nobody has opened for this many days."""
        old = [r["id"] for r in self.db.execute("SELECT id FROM workspace WHERE used < ?",
                                                (time.time() - days * 86400,))]
        for wid in old:
            self.erase_workspace(wid)
        return len(old)

    def sweep(self) -> int:
        """Erase files no document points to: a server that stops in the middle of an erase leaves one behind."""
        gone = 0
        for file in self.files.iterdir():
            with suppress(FileNotFoundError):
                if time.time() - file.stat().st_mtime > 3600 and not self.has(file.name):
                    file.unlink()
                    gone += 1
        return gone

    # -------------------------------------------------------------- other things kept with the documents

    def record(self, wid: str, kind: str, id: str) -> dict | None:
        row = self.db.execute("SELECT body FROM record WHERE workspace=? AND kind=? AND id=?", (wid, kind, id)).fetchone()
        return json.loads(row["body"]) if row else None

    def records(self, wid: str, kind: str) -> list[dict]:
        """Newest first."""
        return [json.loads(r["body"]) for r in self.db.execute(
            "SELECT body FROM record WHERE workspace=? AND kind=? ORDER BY changed DESC", (wid, kind))]

    def change(self, wid: str, kind: str, id: str, fn, *, about: str = "") -> dict:
        """Read, change and write one record in a single step, so two people working at once both count. ``about`` is the
        document it was made from: when that has been erased meanwhile, nothing is written."""
        with self._write:
            db = self.db
            db.execute("BEGIN IMMEDIATE")           # other processes wait here too
            try:
                if about:
                    self._row(wid, about)
                body = fn(self.record(wid, kind, id))
                db.execute("INSERT OR REPLACE INTO record VALUES (?,?,?,?,?)",
                           (wid, kind, id, json.dumps(body, ensure_ascii=False), time.time()))
                db.commit()
            except sqlite3.IntegrityError:
                db.rollback()
                raise NotFound(_GONE) from None
            except BaseException:
                db.rollback()
                raise
        return body

    def forget(self, wid: str, kind: str, id: str | None = None) -> None:
        with self._write, self.db as db:
            db.execute("DELETE FROM record WHERE workspace=? AND kind=? AND (id=? OR ? IS NULL)", (wid, kind, id, id))

    # -------------------------------------------------------------- documents

    def add(self, wid: str, name: str, source: Path, category: str = "") -> tuple[dict, bool]:
        """Register a file already on disk. The same file twice in one workspace is one document."""
        sha = _file_hash(source)
        row = self.db.execute("SELECT * FROM document WHERE workspace=? AND sha256=?", (wid, sha)).fetchone()
        if row and row["state"] != "failed":
            Path(source).unlink(missing_ok=True)
            return self.describe(row), False
        if row:
            self._delete(wid, row["id"])
        doc = secrets.token_hex(8)
        size = Path(source).stat().st_size
        shutil.move(str(source), self.path(doc))
        try:
            with self._write, self.db as db:
                db.execute("INSERT INTO document(id,workspace,name,category,bytes,sha256,state,created) "
                           "VALUES (?,?,?,?,?,?,'queued',?)", (doc, wid, name[:240], category, size, sha, time.time()))
        except sqlite3.IntegrityError:              # the same file arrived twice at once, or the workspace is gone
            self.path(doc).unlink(missing_ok=True)
            row = self.db.execute("SELECT * FROM document WHERE workspace=? AND sha256=?", (wid, sha)).fetchone()
            if row is None:
                raise NotFound(_GONE) from None
            return self.describe(row), False
        return self.document(wid, doc), True

    def path(self, doc: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{16}", doc):
            raise NotFound("No such document.")
        return self.files / doc

    def _row(self, wid: str, doc: str) -> sqlite3.Row:
        row = self.db.execute("SELECT * FROM document WHERE id=? AND workspace=?", (doc, wid)).fetchone()
        if not row:
            raise NotFound("No such document in this workspace.")
        return row

    def document(self, wid: str, doc: str) -> dict:
        with self._moment():
            return self.describe(self._row(wid, doc))

    def documents(self, wid: str) -> list[dict]:
        with self._moment():
            return [self.describe(r) for r in self.db.execute(
                "SELECT * FROM document WHERE workspace=? ORDER BY created DESC", (wid,))]

    def describe(self, row: sqlite3.Row) -> dict:
        """What was read, how, and — just as prominently — what was not."""
        d = {k: row[k] for k in ("id", "name", "kind", "category", "bytes", "state", "error", "pages", "read",
                                 "passages", "vectors", "created", "finished")}
        methods: Counter = Counter()
        languages: Counter = Counter()
        problems: list[dict] = []
        for r in self.db.execute("SELECT number,label,method,language,problem FROM page WHERE doc=? ORDER BY number",
                                 (row["id"],)):
            methods[r["method"]] += 1
            languages[r["language"]] += 1
            if r["problem"] and r["problem"] != "blank page":
                problems.append({"page": r["number"], "label": r["label"], "problem": r["problem"],
                                 "unread": r["method"] == "unread"})
        d["methods"] = dict(methods)
        d["languages"] = [l for l, n in languages.most_common() if n >= max(1, 0.02 * sum(languages.values()))]
        d["problems"] = problems[:200]
        d["unread"] = methods.get("unread", 0)
        total = row["pages"] or sum(methods.values())
        d["coverage"] = round((sum(methods.values()) - methods.get("unread", 0)) / total, 4) if total else 0.0
        return d

    def delete(self, wid: str, doc: str) -> None:
        if not self._delete(wid, doc):
            raise NotFound("No such document in this workspace.")
        self._scrub()

    def _delete(self, wid: str, doc: str) -> bool:
        """Whether it was there. Of two who erase the same file at once, one finds it gone."""
        with self._write, self.db as db:
            db.execute("DELETE FROM words WHERE rowid IN (SELECT id FROM passage WHERE doc=(SELECT id FROM document WHERE id=? AND workspace=?))", (doc, wid))
            if not db.execute("DELETE FROM document WHERE id=? AND workspace=?", (doc, wid)).rowcount:
                return False
            db.execute("DELETE FROM record WHERE workspace=? AND id=? AND kind IN ('facts','found')", (wid, doc))
            if not self._scrubs:
                db.execute("INSERT INTO words(words) VALUES ('optimize')")
            self._touch(db, wid)
        self.path(doc).unlink(missing_ok=True)
        with self._matrices:
            self._matrix.pop(wid, None)
        return True

    def _scrub(self) -> bool:
        """The write-ahead log still holds the pages just erased. It can be emptied once nobody reads from it, and nobody can
        write while we wait for that: so wait a moment, let the others in, and wait longer the next time."""
        db = self.db
        for ms in (50, 100, 200, 400, 800, 1600, 3200, 6400, 12800):
            with self._write:
                db.execute(f"PRAGMA busy_timeout={ms}")
                try:
                    if not db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]:
                        return True
                finally:
                    db.execute(f"PRAGMA busy_timeout={int(1000 * self._patience)}")
            time.sleep(ms / 2000)
        log.warning("the log of the library could not be emptied yet; the next erase does it")
        return False

    def update(self, doc: str, **fields) -> None:
        names = ", ".join(f"{k}=?" for k in fields)
        with self._write, self.db as db:
            db.execute(f"UPDATE document SET {names} WHERE id=?", (*fields.values(), doc))

    def begin(self, doc: str) -> int:
        """How often reading has begun since a page was last saved. A file that takes the server down with it counts up."""
        with self._write, self.db as db:
            row = db.execute("UPDATE document SET starts=starts+1 WHERE id=? AND state NOT IN ('ready','failed') RETURNING starts", (doc,)).fetchone()
        return row[0] if row else 0

    def unfinished(self) -> list[tuple[str, str]]:
        return [(r["workspace"], r["id"]) for r in self.db.execute(
            "SELECT id, workspace FROM document WHERE state NOT IN ('ready','failed') ORDER BY created")]

    def progress(self) -> tuple:
        """Changes with every page, passage and vector that is stored: whoever waits can tell slow from stuck."""
        return tuple(self.db.execute("SELECT (SELECT COUNT(*) FROM page), COUNT(*), COUNT(vector), (SELECT TOTAL(starts) FROM document),"
                                     " (SELECT GROUP_CONCAT(state) FROM document) FROM passage").fetchone())

    def has(self, doc: str) -> bool:
        return self.db.execute("SELECT 1 FROM document WHERE id=?", (doc,)).fetchone() is not None

    def finished(self, doc: str) -> str | None:
        """The workspace of a file whose pages have all been read."""
        row = self.db.execute("SELECT workspace FROM document WHERE id=? AND state='ready'", (doc,)).fetchone()
        return row and row["workspace"]

    def outdated(self, version: int) -> list[str]:
        """Files whose passages were cut by an earlier version of the program."""
        return [r["id"] for r in self.db.execute(
            "SELECT id FROM document WHERE state='ready' AND (cut IS NULL OR cut <> ?) ORDER BY created", (version,))]

    def without_vectors(self) -> list[str]:
        return [r["id"] for r in self.db.execute(
            "SELECT id FROM document WHERE state='ready' AND vectors < passages ORDER BY created")]

    # -------------------------------------------------------------- pages and passages

    def save_pages(self, doc: str, pages: Iterable[Page]) -> None:
        rows = [(doc, p.number, p.label, p.method, p.language, p.confidence, p.problem,
                 json.dumps([[b.kind[0], b.text, int(b.bold)] for b in p.blocks], ensure_ascii=False),
                 zlib.compress(json.dumps(p.layout, ensure_ascii=False).encode()) if p.layout else None,
                 json.dumps(p.unsure) if p.unsure else None)
                for p in pages]
        with self._write, self.db as db:
            db.executemany("INSERT OR REPLACE INTO page(doc, number, label, method, language, confidence, problem, blocks, layout, unsure) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
            db.execute("UPDATE document SET read=(SELECT count(*) FROM page WHERE doc=?), starts=0 WHERE id=?", (doc, doc))

    def pages(self, doc: str, start: int = 1, count: int | None = None) -> Iterable[Page]:
        """A few at a time. Whoever is erased has to wait for everybody who is in the middle of reading, and cutting a long
        file into passages takes a while."""
        last = start + count if count else None
        while rows := self.db.execute("SELECT * FROM page WHERE doc=? AND number>=? AND (? IS NULL OR number<?) ORDER BY number LIMIT 50",
                                      (doc, start, last, last)).fetchall():
            yield from map(_page, rows)
            start = rows[-1]["number"] + 1

    def page(self, wid: str, doc: str, number: int) -> Page:
        self._row(wid, doc)
        r = self.db.execute("SELECT * FROM page WHERE doc=? AND number=?", (doc, number)).fetchone()
        if not r:
            raise NotFound("That page has not been read.")
        return _page(r)

    def clear_passages(self, doc: str) -> None:
        with self._write, self.db as db:
            self._clear(db, doc)

    @staticmethod
    def _clear(db: sqlite3.Connection, doc: str) -> None:
        db.execute("DELETE FROM words WHERE rowid IN (SELECT id FROM passage WHERE doc=?)", (doc,))
        db.execute("DELETE FROM passage WHERE doc=?", (doc,))
        db.execute("DELETE FROM short WHERE doc=?", (doc,))

    def replace_passages(self, doc: str, passages: list, version: int) -> None:
        """New passages for old ones in one step, so that nobody who searches meanwhile finds neither."""
        rows = self._prepared(doc, passages)
        with self._write, self.db as db:
            if not self.has(doc):
                return                                  # erased meanwhile
            self._clear(db, doc)
            self._add(db, doc, rows)
            db.execute("UPDATE document SET vectors=0, cut=? WHERE id=?", (version, doc))

    def save_passages(self, doc: str, passages: list) -> None:
        rows = self._prepared(doc, passages)
        with self._write, self.db as db:
            self._add(db, doc, rows)

    @staticmethod
    def _prepared(doc: str, passages: list) -> list[tuple]:
        """What takes time, done before anybody has to wait for it."""
        rows = []
        for p in passages:
            body = fold_lines(p.text)
            rows.append(((doc, p.page_from, p.page_to, p.label, p.kind, p.heading, p.language, p.text),
                         (fold(p.heading), " ; ".join(row_labels(body)), body), [(doc, *pair) for pair in short_forms(p.text)]))
        return rows

    @staticmethod
    def _add(db: sqlite3.Connection, doc: str, rows: list[tuple]) -> None:
        for passage, words, shorts in rows:
            cur = db.execute("INSERT INTO passage(doc,first,last,label,kind,heading,language,body) VALUES (?,?,?,?,?,?,?,?)", passage)
            db.execute("INSERT INTO words(rowid,heading,labels,body) VALUES (?,?,?,?)", (cur.lastrowid, *words))
            db.executemany("INSERT OR IGNORE INTO short VALUES (?,?,?)", shorts)
        db.execute("UPDATE document SET passages=(SELECT count(*) FROM passage WHERE doc=?) WHERE id=?", (doc, doc))

    def missing_vectors(self, doc: str, limit: int) -> list[tuple[int, str]]:
        return [(r["id"], f"{(r['heading'] or '').split(' > ')[-1]}\n{r['body']}".strip()) for r in self.db.execute(
            "SELECT id, heading, body FROM passage WHERE doc=? AND vector IS NULL LIMIT ?", (doc, limit))]

    def save_vectors(self, doc: str, ids: list[int], vectors: np.ndarray) -> None:
        packed = embedder.pack(vectors)
        with self._write, self.db as db:
            db.executemany("UPDATE passage SET vector=? WHERE id=? AND doc=?", [(packed[i].tobytes(), pid, doc) for i, pid in enumerate(ids)])
            db.execute("UPDATE document SET vectors=(SELECT count(*) FROM passage WHERE doc=? AND vector IS NOT NULL) "
                       "WHERE id=?", (doc, doc))

    # -------------------------------------------------------------- searching

    def search(self, wid: str, text: str, k: int = 8, *, docs: list[str] | None = None) -> dict:
        _law()                              # the first time this loads the law library, and an erase waits for whoever is reading
        with self._moment():
            return self._search(wid, text, k, docs)

    def _search(self, wid: str, text: str, k: int, docs: list[str] | None) -> dict:
        started = time.perf_counter()
        scope = [r["id"] for r in self.db.execute("SELECT id FROM document WHERE workspace=?", (wid,))
                 if not docs or r["id"] in docs]

        def known(word: str) -> bool:
            return self._count(scope, word) > 0

        # A slip is mended only when these documents have the right word and not the one that was typed.
        q = Q.parse(text, _law().sounds, known, lambda *a: _law().near(*a, among=known))
        if not scope:
            return self._answer(q, [], started, "There are no documents in this workspace yet.")
        marks = ",".join("?" * len(scope))
        native = {r["language"] for r in self.db.execute(
            f"SELECT DISTINCT language FROM passage WHERE doc IN ({marks})", scope)} - {"en", None}
        shorts, longs = q.learn(self.db.execute(f"SELECT DISTINCT short, long FROM short WHERE doc IN ({marks}) ORDER BY short, long", scope))
        own = [*q.own_words, *shorts]       # what was asked, before synonyms widen it
        wider = [w for w in dict.fromkeys((*q.words, *q.figures, *longs)) if w not in own]
        other = list(q.native)
        for lang in native:                 # an English question, a Gujarati land record
            for stem in Q.expand_to(q.words, lang):
                other += Q.tokens(stem)

        def look(query: str) -> list[int]:
            return [] if not query else [r[0] for r in self.db.execute(
                f"SELECT words.rowid FROM words JOIN passage ON passage.id = words.rowid WHERE words MATCH ? "
                f"AND passage.doc IN ({marks}) ORDER BY bm25(words, 1.5, 1.5, 1.0) LIMIT 80", (query, *scope))]

        # A line of a table named after the thing asked: every word of it, in the label
        line = [match_any(u) for u in q.units if not is_column_word(u)]
        named = look("labels : (" + " AND ".join(f"({x})" for x in line) + ")") if 0 < len(line) <= 6 and q.expects != "name" else []

        dense, near = self._dense(wid, q, set(scope))
        fused = fuse([(look(match_any(own)), 1.0), (look(match_any(wider)), 0.35),
                      (look(match_any(other, prefix=True)), 1.0), (dense, 1.0), (self._phrase(q, scope), 1.2), (named, 1.5)])
        pool = sorted(fused, key=fused.get, reverse=True)[:90]
        total = self.db.execute(f"SELECT count(*) FROM passage WHERE doc IN ({marks})", scope).fetchone()[0]
        seen: dict[str, float] = {}

        def weight(unit: tuple[str, ...]) -> float:
            for w in unit:
                if w not in seen:
                    seen[w] = idf(self._count(scope, w), total)
            return max(seen[w] for w in unit)

        rows = {r[0]: {"heading": r[1], "body": r[2]} for r in self.db.execute(
            f"SELECT rowid, heading, body FROM words WHERE rowid IN ({','.join('?' * len(pool))})", pool)} if pool else {}
        if q.expects in ("name", "place") and pool:
            for r in self.db.execute(f"SELECT id, body FROM passage WHERE id IN ({','.join('?' * len(pool))})", pool):
                rows[r[0]]["text"] = r[1]
        scores = rerank({i: fused[i] for i in pool}, rows, q.units, weight=weight, present=q.present,
                        tokens=Q.tokens, question=fold(q.text if q.language == "en" else q.english + " " + q.text),
                        expects=q.expects, counted=q.counted, also=q.also)
        best = sorted(scores, key=scores.get, reverse=True)[:k]
        hits = self._load(best, scores, scope)
        score, lost = trust(q, [(fold(h["heading"]), fold_lines(h["text"])) for h in hits[:3]], weight=weight, tokens=Q.tokens,
                            nowhere=lambda w: not known(w), everyday=_law().folded, near=near)
        why = "" if score >= ENOUGH else "Your documents do not seem to cover this" + (
            ": nothing found about " + ", ".join(f"“{x}”" for x in lost[:3]) if lost else "") + "."
        return self._answer(q, hits, started, why, score)

    def _phrase(self, q: Q.Query, scope: list[str]) -> list[int]:
        """Passages holding the question's own words next to each other: names, defined terms, line items."""
        w = [x for x in Q.tokens(q.text) if x not in Q._STOP and x not in Q._STOP_INDIC][:8]
        if len(w) < 2:
            return []
        pairs = " OR ".join(f'"{a} {b}"' for a, b in zip(w, w[1:]))
        marks = ",".join("?" * len(scope))
        return [r[0] for r in self.db.execute(
            f"SELECT words.rowid FROM words JOIN passage ON passage.id = words.rowid WHERE words MATCH ? "
            f"AND passage.doc IN ({marks}) ORDER BY bm25(words, 1.5, 1.5, 1.0) LIMIT 40", (pairs, *scope))]

    def _dense(self, wid: str, q: Q.Query, scope: set[str]) -> tuple[list[int], tuple[float, float] | None]:
        """The passages closest in meaning; and how close the best of them is, and the closest everyday question."""
        model = embedder.get()
        if model is None:
            return [], None
        ids, owners, matrix = self._vectors(wid)
        if not len(ids):
            return [], None
        v = model.query(q.text if q.language == "en" or not q.english else q.english)
        s = matrix @ v
        if q.language != "en":              # the documents may be in the asker's own language
            s = np.maximum(s, matrix @ model.query(q.text))
        if len(scope) < len(set(owners)):
            s = np.where(np.isin(owners, list(scope)), s, -1.0)
        take = min(80, len(ids))
        order = np.argpartition(-s, take - 1)[:take]
        order = order[np.argsort(-s[order])]
        usual = _law().usual(q, model)
        return [int(ids[i]) for i in order if s[i] > 0], None if usual is None else (float(s[order[0]]), usual)

    def _vectors(self, wid: str):
        """All vectors of a workspace as one matrix, kept until its documents change."""
        stamp = [tuple(r) for r in self.db.execute("SELECT id, vectors, cut FROM document WHERE workspace=? ORDER BY id", (wid,))]
        with self._matrices:
            got = self._matrix.get(wid)
            if got and got[0] == stamp:
                self._matrix.move_to_end(wid)
                return got[1:]
        ids, owners, blobs = [], [], []
        for r in self.db.execute("SELECT p.id, p.doc, p.vector FROM passage p JOIN document d ON d.id = p.doc "
                                 "WHERE d.workspace=? AND p.vector IS NOT NULL", (wid,)):
            ids.append(r["id"])
            owners.append(r["doc"])
            blobs.append(r["vector"])
        matrix = np.frombuffer(b"".join(blobs), dtype=np.int8).reshape(len(ids), -1).astype(np.float32) / 127 \
            if ids else np.zeros((0, embedder.DIM), dtype=np.float32)
        made = np.array(ids), np.array(owners), matrix
        with self._matrices:
            self._matrix[wid] = (stamp, *made)
            self._matrix.move_to_end(wid)
            while len(self._matrix) > 8:
                self._matrix.popitem(last=False)
        return made

    def _load(self, ids: list[int], scores: dict, scope: list[str]) -> list[dict]:
        if not ids:
            return []
        rows = {r["id"]: r for r in self.db.execute(
            f"SELECT p.*, d.name AS doc_name FROM passage p JOIN document d ON d.id=p.doc "
            f"WHERE p.id IN ({','.join('?' * len(ids))}) AND p.doc IN ({','.join('?' * len(scope))})", (*ids, *scope))}
        return [{"id": i, "doc": rows[i]["doc"], "name": rows[i]["doc_name"], "page": [rows[i]["first"], rows[i]["last"]],
                 "label": rows[i]["label"], "kind": rows[i]["kind"], "heading": rows[i]["heading"],
                 "language": rows[i]["language"], "text": rows[i]["body"], "score": round(scores[i], 5)}
                for i in ids if i in rows]

    def _count(self, scope: list[str], word: str) -> int:
        if not scope:
            return 0
        marks = ",".join("?" * len(scope))
        return self.db.execute(f"SELECT count(*) FROM words JOIN passage ON passage.id=words.rowid WHERE words MATCH ? "
                               f"AND passage.doc IN ({marks})", (match_any([word]), *scope)).fetchone()[0]

    @staticmethod
    def _answer(q: Q.Query, hits: list[dict], started: float, why: str, score: float = 0.0) -> dict:
        return {"question": q.asked or q.text, "language": q.language, "understoodAs": q.english if q.language != "en" else q.text if q.asked else "",
                "hits": hits, "answerable": score >= ENOUGH, "confidence": score, "why": why,
                "ms": round(1000 * (time.perf_counter() - started), 1), "query": q}

    @staticmethod
    def _touch(db: sqlite3.Connection, wid: str) -> None:
        db.execute("UPDATE workspace SET used=? WHERE id=?", (time.time(), wid))


def _law():
    from .law import library
    return library()


_KIND = {"h": "heading", "p": "para", "r": "row"}


def _page(r: sqlite3.Row) -> Page:
    return Page(r["number"], r["label"], [Block(_KIND[k], t, bool(b)) for k, t, b in json.loads(r["blocks"])],
                r["method"], r["language"], r["confidence"], r["problem"],
                json.loads(zlib.decompress(r["layout"])) if r["layout"] else None, json.loads(r["unsure"]) if r["unsure"] else None)


def _hash(key: str) -> str:
    return hashlib.sha256(b"ipo-setu workspace\x00" + key.encode()).hexdigest()


def _file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()
