"""SEBI's site as the tests would like to have it, and a text of the regulations that says something new.

Used by test_watch.py and by amended_server.py, which the browser tests of the website start."""
import copy
from pathlib import Path

from ipo_setu.clock import today
from ipo_setu.knowledge import corpus
from ipo_setu.knowledge.law import library as law
from ipo_setu.policy import watch

PDF = "https://www.sebi.gov.in/sebi_data/attachdocs/jan-2027/1.pdf"


def page(kind, *rows):
    return "<table>" + "".join(f'<tr role="row"><td>{when}</td> <td><a href="{url}" target="_blank">{title}</a></td></tr>'
                               for when, title, url in rows) + "</table>"


def lists(icdr_date="March 21, 2026"):
    w = "https://www.sebi.gov.in/legal/x/"
    return {
        watch.LISTS["regulation"]: page("", (2018, "Securities and Exchange Board of India (Issue of Capital and Disclosure Requirements) "
                                             f"Regulations 2018 [[Last amended on {icdr_date}]", w + "icdr.html"),
                                        (2015, "Securities and Exchange Board of India (Listing Obligations and Disclosure Requirements) "
                                         "Regulations, 2015 [Last amended on October 15, 2026]", w + "lodr.html")),
        watch.LISTS["rules"]: page("", (1957, "Securities Contracts (Regulations) Rules, 1957 Last amended on March 13, 2026]", w + "scrr.html")),
        watch.LISTS["circular"]: page("", ("Jul 14, 2026", "Master Circular for Merchant Bankers", w + "mb.html"),
                                      ("Feb 09, 2026", "Master Circular for Issue of Capital and Disclosure Requirements", w + "mc.html")),
        **{u: page("", (today().strftime("%b %d, %Y"), t, w + k)) for (k, u), t in zip(watch.NEWS.items(), (
            "Review of the framework for public issues by SMEs", "Cautionary notice on fractional ownership", "Consultation on gold", "BSE Clearing"))},
        w + "icdr.html": f"<iframe src='../../../web/?file={PDF}'></iframe>"}


def amended(edit):
    """The text now in force, with the edits applied, as if it had been read from a new PDF."""
    rows = copy.deepcopy([{k: v for k, v in r.items() if k not in ("id", "source")} for r in law().rows if r["source"] == "icdr-2018"])
    return edit(rows) or rows


def halve(rows):
    for r in rows:
        if r["ref"] == "Reg 230(2)":
            r["text"] = r["text"].replace("fifteen per cent.", "ten per cent.").replace("₹10 crores", "₹3 crores")
            r["meta"]["amendments"].append({"note": 999, "action": "substituted", "wef": "2027-01-15"})
        if r["ref"] == "Reg 46(1)":
            r["text"] += " This sentence is new."
    rows.append({"ref": "Reg 230A", "refs": ["Reg 230A"], "heading": "Chapter IX: SME > New", "text": "Every issuer shall keep a website.",
                 "kind": "provision", "page": [176, 176], "scope": "sme"})


def info(src: dict, rows: list[dict]) -> dict:
    return {k: src[k] for k in ("id", "title", "short", "kind", "authority", "status", "as_of", "page", "url")} | {"passages": len(rows)}


def site_with(monkeypatch, site: dict) -> None:
    """The watcher asks this site instead of the real one, and every PDF there is the text `amended` made."""
    def fetch(url):
        if isinstance(site.get(url), Exception) or url not in site:
            raise site.get(url) or OSError("not found")
        return site[url]
    monkeypatch.setattr(watch, "fetch", fetch)
    monkeypatch.setattr(watch, "download", lambda url, to: Path(to).write_bytes(b"%PDF-"))


def now_reads(monkeypatch, rows: list[dict]) -> None:
    monkeypatch.setattr(corpus, "read_source", lambda src, path: (info(src, rows), rows))
