"""Has SEBI changed the law since this library was built, and what does the change touch?

Once a day (``LAW_WATCH=off`` stops it) this reads SEBI's own lists of regulations, rules and master
circulars and compares each date with the text we hold. When a newer text is out it is downloaded and
compared provision by provision, which gives three things a person can act on:

* the words that changed, before and after;
* every number in the register whose quotation is no longer in the law, with the new number if the new
  text states one in the same place;
* every check that depends on a changed provision.

Nothing changes by itself. Until a person has read the change, the checks that depend on it stop
reporting a pass or a failure and say why (see ``doubts``). A person then adopts the text and approves
each number against its quotation, and both are recorded with a name and a time.

A list that cannot be read is reported as a problem, never as "no changes".
"""
from __future__ import annotations

import datetime as dt
import difflib
import html
import json
import logging
import os
import re
import tempfile
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from . import registry
from .. import clock
from ..machine import library_folder
from ..knowledge import corpus
from ..knowledge.textnorm import clean, fold

log = logging.getLogger("ipo_setu")
HOST = "www.sebi.gov.in"
_LIST = f"https://{HOST}/sebiweb/home/HomeAction.do?doListing=yes&"
LISTS = {"regulation": _LIST + "sid=1&ssid=3&smid=0", "rules": _LIST + "sid=1&ssid=2&smid=0",
         "circular": _LIST + "sid=1&ssid=6&smid=0"}
NEWS = {"Circular": _LIST + "sid=1&ssid=7&smid=0", "Press release": _LIST + "sid=6&ssid=23&smid=0",
        "Consultation": _LIST + "sid=4&ssid=38&smid=35", "Gazette notification": _LIST + "sid=1&ssid=82&smid=0"}
_AGENT = "Mozilla/5.0 (compatible; regulation-reader/1.0)"
_BIGGEST = 60 * 1024 * 1024
_SHORTENED = re.compile(r".{100,150} … .{100,150}")         # how the chunker repeats an introduction
_ABOUT = re.compile(
    r"issue of capital|\bicdr\b|small and medium|\bsmes?\b|public (?:issue|offer)|prospectus|offer document|merchant banker|"
    r"listing obligations|\blodr\b|book.?building|\basba\b|anchor investor|minimum public|securities contracts \(regulation\)|"
    r"board meeting|lock.?in|market maker|depositor(?:y|ies) act|companies act", re.I)
_MONTHS = {m: i for i, m in enumerate("january february march april may june july august september october november december"
                                      .split(), 1)}
_lock = threading.Lock()


# ------------------------------------------------------------------ where things are kept

def folder() -> Path:
    return library_folder() / "law"


def _read(name: str, default):
    try:
        return json.loads((folder() / name).read_text("utf-8"))
    except (OSError, ValueError):
        return default


def _write(name: str, value) -> None:
    folder().mkdir(parents=True, exist_ok=True)
    tmp = folder() / (name + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1), "utf-8")
    tmp.replace(folder() / name)


def state() -> dict:
    return {"checkedAt": "", "problem": "", "sources": {}, "news": [], "impact": {}, "log": [], **_read("watch.json", {})}


def _change(fn) -> dict:
    with _lock:
        s = state()
        fn(s)
        _write("watch.json", s)
        return s


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


# ------------------------------------------------------------------ reading SEBI's lists

def _open(url: str, start: int = 0):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname != HOST:
        raise ValueError(f"not an address on {HOST}")
    headers = {"User-Agent": _AGENT, **({"Range": f"bytes={start}-"} if start else {})}
    got = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=40)
    if urlsplit(got.url).hostname != HOST:
        raise ValueError(f"was sent away from {HOST}")
    return got


def fetch(url: str) -> str:
    for attempt in range(3):
        try:
            with _open(url) as r:
                return r.read(4_000_000).decode("utf-8", "replace")
        except (OSError, urllib.error.URLError):
            if attempt == 2:
                raise
            time.sleep(1 + attempt)
    raise AssertionError


def listing(page: str) -> list[dict]:
    """The rows of one of SEBI's list pages: title, address and the date it speaks to."""
    out = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        link = re.search(r'<a href="([^"]+)"[^>]*>(.*?)</a>', row, re.S)
        if not link:
            continue
        title = clean(html.unescape(re.sub(r"<[^>]+>", " ", link[2]))).replace("\n", " ").strip()
        amended = re.search(r"amended\s+(?:up\s*to|on|till)\s+(.{6,30})", title, re.I)
        out.append({"title": re.sub(r"\s+", " ", title), "url": urljoin(f"https://{HOST}/", link[1]),
                    "date": _date(amended[1]) if amended else _date(re.sub(r"<[^>]+>", " ", row[:link.start()]))})
    return out


def _date(text: str) -> str:
    m = re.search(r"([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", text)
    day, month, year = (m[2], m[1], m[3]) if m else ("", "", "")
    if not m and (m := re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9}),?\s+(\d{4})", text)):
        day, month, year = m[1], m[2], m[3]
    number = next((i for name, i in _MONTHS.items() if month and name.startswith(month.lower()[:3])), 0)
    try:
        return dt.date(int(year), number, int(day)).isoformat()
    except ValueError:
        return ""


def _same_title(watch: str, title: str) -> bool:
    return re.sub(r"\W+", " ", fold(watch)).strip() in re.sub(r"\W+", " ", fold(title))


def check() -> dict:
    """Read the lists. Records what is newer than the text in use, and what else is worth reading."""
    from ..knowledge.law import library
    law = library()
    pages, problems = {}, {}

    def look(url: str) -> None:
        try:
            pages[url] = listing(fetch(url))
            if not pages[url]:
                problems[url] = "the list was empty, so its layout may have changed"
        except Exception as e:
            problems[url] = f"{type(e).__name__}: {e}"
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(look, dict.fromkeys([*LISTS.values(), *NEWS.values()])))
    found: dict[str, dict] = {}
    for sid, src in law.sources.items():
        if not src.get("watch"):
            continue
        url = LISTS[src["kind"]]
        rows = [r for r in pages.get(url, []) if _same_title(src["watch"], r["title"])]
        latest = max(rows, key=lambda r: r["date"], default=None)
        if latest and latest["date"]:
            found[sid] = {"latest": latest["date"], "title": latest["title"], "page": latest["url"], "problem": "",
                          "newer": latest["date"] > src["as_of"]}
        else:
            found[sid] = {"latest": "", "title": "", "page": url, "newer": False, "problem": (
                f"SEBI's list could not be read ({problems[url]})." if url in problems else
                "SEBI's list no longer shows this title, or shows no date for it. Check it by hand.")}
    held = {s["page"] for s in law.sources.values()}
    since = (clock.today() - dt.timedelta(days=120)).isoformat()
    news = [{"kind": kind, **r, "new": r["date"] > law.built[:10]} for kind, url in NEWS.items() for r in pages.get(url, [])
            if r["date"] >= since and _ABOUT.search(r["title"]) and r["url"] not in held]
    news.sort(key=lambda r: r["date"], reverse=True)

    def save(s: dict) -> None:
        s.update(checkedAt=_now(), sources=found, news=news[:40],
                 problem="" if not problems else f"{len(problems)} of {len(LISTS) + len(NEWS)} lists on SEBI's site could not be read.")
    out = _change(save)
    for sid, f in found.items():
        if f["newer"] and out["impact"].get(sid, {}).get("to") != f["latest"]:
            try:
                read(sid)
            except Exception as e:
                log.exception("reading the new text of %s failed", sid)
                why = f"The new text could not be read ({type(e).__name__}: {e}). Open it on SEBI's site."
                _change(lambda s, sid=sid, why=why: s["sources"][sid].update(problem=why))
    return state()


# ------------------------------------------------------------------ reading a new text

def download(url: str, to: Path) -> None:
    """SEBI's server drops long transfers, so this continues from where it stopped."""
    for attempt in range(12):
        have = to.stat().st_size if to.exists() else 0
        try:
            with _open(url, have) as r:
                if have and r.status != 206:
                    have = 0
                whole = have + int(r.headers.get("Content-Length") or 0)
                if whole > _BIGGEST:
                    raise ValueError("that file is larger than expected")
                with open(to, "ab" if have else "wb") as f:
                    while part := r.read(1 << 16):
                        f.write(part)
                        if f.tell() > _BIGGEST:
                            raise ValueError("that file is larger than expected")
            if whole > have and to.stat().st_size >= whole:
                break
        except urllib.error.HTTPError as e:
            if e.code != 416:
                raise
            break
        except OSError:
            if attempt == 11:
                raise
        time.sleep(min(8, 1 + attempt))
    with open(to, "rb") as f:
        if f.read(5) != b"%PDF-":
            raise ValueError("SEBI's site did not return a PDF")


def pdf_address(page: str) -> str:
    m = re.search(r"https://www\.sebi\.gov\.in/[^\"'\s<>=]+\.pdf", page)
    if not m:
        raise ValueError("the page has no link to a PDF")
    return m[0]


def read(sid: str) -> dict:
    """Download the newer text of one source and work out what it changes. Kept aside until adopted."""
    from ..knowledge.law import library
    found = state()["sources"][sid]
    src = next(s for s in corpus.SOURCES if s["id"] == sid)
    pdf = pdf_address(fetch(found["page"]))
    with tempfile.TemporaryDirectory() as where:
        path = Path(where) / "new.pdf"
        download(pdf, path)
        info, rows = corpus.read_source({**src, "as_of": found["latest"], "page": found["page"], "url": pdf}, path)
    old = [r for r in library().rows if r["source"] == sid]
    if len(rows) < 0.6 * len(old):
        raise ValueError(f"only {len(rows)} passages were found where the old text has {len(old)}")
    _write(f"new-{sid}.json", {"info": info, "rows": rows})
    result = {"source": sid, "title": info["title"], "from": library().sources[sid]["as_of"], "to": found["latest"],
              "page": found["page"], "readAt": _now(), **impact(sid, old, rows)}
    _change(lambda s: s["impact"].__setitem__(sid, result))
    return result


def _base(row: dict) -> str:
    """The provision a passage belongs to: "Reg 230(1)(a)-(d)" is part of "Reg 230", and "Schedule VI, Part A,
    items 12 to 13" begins in item 12."""
    ref = (row.get("refs") or [row["ref"]])[0] or row["ref"]
    if ref.startswith(("Reg", "Rule")):
        return _whole(ref)
    return re.sub(r"(?:, item )?(?:\([^()]*\))+$", "", ref) or row.get("heading", "")


def _whole(ref: str) -> str:
    return re.split(r"[(,]", ref)[0].strip()


def _lines(row: dict) -> list[str]:
    """What a passage says of its own: not the introduction repeated in short form above it."""
    return [x for x in row["text"].split("\n") if x.strip() and not _SHORTENED.fullmatch(x)]


def impact(sid: str, old: list[dict], new: list[dict]) -> dict:
    """What changed between two texts of the same law, and what in this product depends on it.

    Paragraphs are compared, not passages: a long amendment moves the places where the passages begin and end,
    and a paragraph that only moved to the next passage has not changed."""
    from .compare import rules_for
    was, now = _group(old), _group(new)
    had, has = ({}, {})
    for rows, seen in ((old, had), (new, has)):
        for r in rows:
            seen.setdefault(_whole(_base(r)), set()).update(map(fold, _lines(r)))
    provisions = []
    for name in [*now, *(k for k in was if k not in now)]:
        a, b = was.get(name, []), now.get(name, [])
        before, after = had.get(_whole(name), set()), has.get(_whole(name), set())
        gone, came = ([(r, x) for r in rows for x in _lines(r) if fold(x) not in other] for rows, other in ((a, after), (b, before)))
        if not gone and not came:
            continue
        touched = [r for r, _ in (*gone, *came)]
        refs = list(dict.fromkeys(ref for r in touched for ref in (r["refs"] or [r["ref"]]) if ref))
        text_a, text_b = ("\n".join(dict.fromkeys(x for _, x in lines)) for lines in (gone, came))
        provisions.append({
            "name": name, "kind": "added" if not a else "removed" if not b else "changed", "refs": refs,
            "heading": touched[-1]["heading"], "page": touched[-1]["page"][0], "sme": any(r["scope"] == "sme" for r in touched),
            "edits": difference(text_a, text_b), "rules": [r["rule_id"] for r in rules_for([f"{sid}#{x}" for x in refs])]})
    whole = fold(" ".join(r["text"] for r in new))
    numbers = []
    for p in registry.parameters():
        if p["source"] != sid or not p["quote"] or fold(p["quote"]) in whole:
            continue
        place = " ".join(r["text"] for r in now.get(_base({"ref": p["ref"]}), []))
        numbers.append({"id": p["id"], "name": p["name"], "unit": p["unit"], "value": p["value"], "ref": p["ref"],
                        "quote": p["quote"], **_suggest(p, place), "effective": _effective(now.get(_base({"ref": p["ref"]}), []), old)})
    provisions.sort(key=lambda p: (not p["rules"], not p["sme"]))
    return {"provisions": provisions, "numbers": numbers,
            "rules": sorted({r for p in provisions for r in p["rules"]}), "sme": sum(p["sme"] for p in provisions)}


def _group(rows: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(_base(r), []).append(r)
    return out


def difference(before: str, after: str, around: int = 7) -> list[dict]:
    """The edits between two texts, each with a few words either side: [{context, before, after, rest}]."""
    a, b = before.split(), after.split()
    match = difflib.SequenceMatcher(None, [fold(w) for w in a], [fold(w) for w in b], autojunk=len(a) + len(b) > 8000)
    joined: list[list[int]] = []
    for op, i1, i2, j1, j2 in match.get_opcodes():
        if op == "equal":
            continue
        if joined and i1 - joined[-1][1] <= 3:          # "twenty five" → "fifteen" is one edit, not two
            joined[-1][1], joined[-1][3] = i2, j2
        else:
            joined.append([i1, i2, j1, j2])
    return [{"context": " ".join(b[max(0, j1 - around):j1]), "before": " ".join(a[i1:i2]), "after": " ".join(b[j1:j2]),
             "rest": " ".join(b[j2:j2 + around])} for i1, i2, j1, j2 in joined][:60]


def _suggest(p: dict, place: str) -> dict:
    """The number the new text states where the old one stood, or nothing if that is not clear."""
    from ..figures import figures
    def bare(w: str) -> str:
        return fold(w).strip(".,;:()")
    words, size = place.split(), len(p["quote"].split())
    want, have = [bare(w) for w in p["quote"].split()], [bare(w) for w in words]
    best, at = 0.0, 0
    for i in range(0, max(1, len(words) - size + 1)):
        score = difflib.SequenceMatcher(None, want, have[i:i + size], autojunk=False).ratio()
        score += 0.01 * (have[i:i + 1] == want[:1])         # of two equally near places, the one that begins alike
        if score > best:
            best, at = score, i
    if best < 0.55:
        return {"suggested": None, "suggestedQuote": ""}
    size_of = {"₹ crore": 1e7, "₹ lakh": 1e5}.get(p["unit"])

    def stated(window: str) -> set[float]:
        found = {round(float(f.amount) / size_of if size_of else float(f.value), 4) for f in figures(window)}
        return {v for v in found if registry.states(window, v, p["unit"]) and v != p["value"]}
    # "twenty five" takes more words than "ten", so look a little further, but quote no more than is needed. A number is
    # sure when the next word does not turn it into another one.
    windows = [" ".join(words[at:at + size + more]) for more in range(5)]
    values = [stated(w) for w in windows]
    for now, then, window in zip(values, values[1:], windows):
        if len(now) == 1 and now <= then:
            return {"suggested": next(iter(now)), "suggestedQuote": window}
    return {"suggested": None, "suggestedQuote": windows[0]}


def _effective(rows: list[dict], old: list[dict]) -> str:
    seen = {a.get("wef") for r in old for a in r.get("meta", {}).get("amendments", [])}
    fresh = {a.get("wef") for r in rows for a in r.get("meta", {}).get("amendments", [])} - seen - {None, ""}
    return max(fresh, default="")


# ------------------------------------------------------------------ what a person decides

def adopt(sid: str, by: str) -> dict:
    """Use the new text from now on. Numbers it changed still have to be approved one by one."""
    if not by.strip():
        raise ValueError("Say who has read this change.")
    new = _read(f"new-{sid}.json", None)
    if new is None:
        raise KeyError(sid)
    _write(f"{sid}.json", new)
    from ..knowledge import law

    def note(s: dict) -> None:
        s["impact"][sid].update(adoptedAt=_now(), adoptedBy=by.strip())
        s["sources"].get(sid, {}).update(newer=False)
        s["log"].append({"at": _now(), "by": by.strip(), "what": f"Adopted {new['info']['short']} as amended on {new['info']['as_of']}"})
    out = _change(note)
    (folder() / f"new-{sid}.json").unlink(missing_ok=True)
    threading.Thread(target=law.add_vectors, name="law-vectors", daemon=True).start()
    return out


def doubts() -> list[dict]:
    """Provisions that changed and that nobody has dealt with yet: {source, refs, on, why}.

    A changed text that has not been read puts every provision it touches in doubt. Once it has been
    adopted, only the numbers it took away and nobody has replaced are."""
    out = []
    done = {u["id"]: u["at"] for u in registry.updates()}
    for sid, i in state()["impact"].items():
        if not i.get("adoptedAt"):
            refs = [r for p in i["provisions"] if p["rules"] for r in p["refs"]]
            why = "nobody has read the change here yet"
        else:
            refs = [n["ref"] for n in i["numbers"] if done.get(n["id"], "") < i["readAt"]]
            why = "the new number has not been approved here yet"
        if refs:
            out.append({"source": sid, "refs": refs, "on": i["to"], "why": why, "title": i["title"]})
    return out


def every_day() -> None:
    """Called by the server's housekeeping. Quiet when it fails: the state says what went wrong."""
    if os.environ.get("LAW_WATCH", "on").lower() in ("off", "0", "no", "false"):
        return
    last = state()["checkedAt"]
    if last and dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(last) < dt.timedelta(hours=20):
        return
    check()


def main() -> int:
    """For a scheduled job. 0: the law here is current. 1: SEBI has published something newer. 2: a list could not be read."""
    from ..knowledge.law import library
    s, sources = check(), library().sources
    newer = {sid: f for sid, f in s["sources"].items() if f["newer"]}
    for sid, f in s["sources"].items():
        held = sources[sid]["as_of"]
        print(f"{'NEWER' if f['newer'] else 'unknown' if f['problem'] else 'current':8} {sources[sid]['short']}: we hold {held}, SEBI shows {f['latest'] or '?'}"
              + (f"  {f['page']}" if f["newer"] else "") + (f"  {f['problem']}" if f["problem"] else ""))
    for sid in newer:
        if i := s["impact"].get(sid):
            print(f"\n{i['title']}: {len(i['provisions'])} provisions changed, {len(i['numbers'])} numbers to check again.")
    for n in [n for n in s["news"] if n["new"]][:10]:
        print(f"to read  {n['date']} {n['title']}  {n['url']}")
    if s["problem"]:
        print(s["problem"])
    return 1 if newer else 2 if s["problem"] or any(f["problem"] for f in s["sources"].values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
