"""The numbers the checks rely on, each tied to the words of the law it comes from.

A threshold typed into a rule is right on the day it is typed. When SEBI amends the regulation
nothing in the code notices, and the product goes on telling issuers the old limit with full
confidence. So no rule holds a number. It asks for one by name:

    share("gcp_share")            0.15, because Reg 230(2) says "fifteen per cent."
    mn("gcp_ceiling")             100.0, ₹10 crore in ₹ million

and gets the value under the regime being asked about: the law on the filing date, or the
framework SEBI's Board has approved but not yet notified (``using(upcoming=True)``). A number that
came from law has a quotation, and a test fails if the quotation is not in the notified text or
does not state the number.

Approved updates are kept apart from the shipped file, in ``LIBRARY_DIR/policy.json``, each with who
approved it, when, and on what quotation. See ``watch``.
"""
from __future__ import annotations

import contextlib
import copy
import datetime as dt
import functools
import json
import threading
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

from .. import clock
from ..machine import library_folder

FOLDER = Path(__file__).resolve().parents[2] / "data" / "policy"
_lock = threading.Lock()


@dataclass(frozen=True)
class Regime:
    on: dt.date | None = None       # the law on this date; None is today
    upcoming: bool = False          # the approved framework, as if it had been notified

    @property
    def label(self) -> str:
        return "Approved by SEBI's Board, not yet law" if self.upcoming else "Law in force"


_IN_FORCE = Regime()
_regime: ContextVar[Regime] = ContextVar("regime", default=_IN_FORCE)


def current() -> Regime:
    return _regime.get()


@contextlib.contextmanager
def using(*, on: dt.date | str | None = None, upcoming: bool = False):
    """Everything inside reads the numbers of this regime. Safe with concurrent requests."""
    token = _regime.set(Regime(dt.date.fromisoformat(on) if isinstance(on, str) else on, upcoming))
    try:
        yield
    finally:
        _regime.reset(token)


# ------------------------------------------------------------------ the registry

def _updates_path() -> Path:
    return library_folder() / "policy.json"


@functools.lru_cache(maxsize=1)
def _shipped() -> tuple[list[dict], dict]:
    return (json.loads((FOLDER / "parameters.json").read_text("utf-8"))["items"],
            json.loads((FOLDER / "changes.json").read_text("utf-8")))


def stamp() -> str:
    """Changes whenever something worked out from the law could change: a new day, an approved number,
    a new or adopted text. Remembered results carry it, so none outlives the law it was computed from."""
    parts = [clock.today().isoformat()]
    for path in (_updates_path(), _updates_path().parent / "law" / "watch.json"):
        try:
            parts.append(str(path.stat().st_mtime_ns))
        except OSError:
            parts.append("")
    return "|".join(parts)


def updates() -> list[dict]:
    """Values a person approved after this version was shipped, oldest first."""
    try:
        return json.loads(_updates_path().read_text("utf-8"))
    except (OSError, ValueError):
        return []


def approve(pid: str, new_value: float | None, *, effective: str, quote: str, source: str, by: str) -> dict:
    """Record a new value. The quotation must state it: a number nobody can point to is refused."""
    from ..figures import figures
    item = next((p for p in _shipped()[0] if p["id"] == pid), None)
    if item is None:
        raise KeyError(pid)
    dt.date.fromisoformat(effective)
    if not by.strip():
        raise ValueError("Say who is approving this change.")
    if len(quote.strip()) < 15:
        raise ValueError("Give the words of the notification this number comes from.")
    if new_value is not None and not states(quote, new_value, item["unit"]):
        found = ", ".join(f.text.strip() for f in figures(quote)) or "no figure"
        raise ValueError(f"The quotation does not state {new_value:g} {item['unit']} (it has {found}).")
    entry = {"id": pid, "value": new_value, "from": effective, "quote": quote.strip(), "source": source.strip(),
             "by": by.strip(), "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    with _lock:
        path = _updates_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = [*updates(), entry]
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
        tmp.replace(path)
    return entry


def states(quote: str, value: float, unit: str) -> bool:
    """Does this quotation state this number in this unit?"""
    from ..figures import figures
    scale = {"₹ crore": 10 ** 7, "₹ lakh": 10 ** 5}.get(unit)
    for f in figures(quote):
        if scale and (f.unit.startswith("1e") or f.words) and abs(float(f.amount) - value * scale) < 1:
            return True
        if unit == "%" and f.unit == "%" and abs(float(f.value) - value) < 1e-9:
            return True
        if not scale and unit != "%" and not f.unit and abs(float(f.value) - value) < 1e-9:
            return True
    # "a period of one year": figures() reads a bare "one" as a pronoun
    return unit != "%" and not scale and value == 1 and " one " in f" {quote.lower()} "


def parameter(pid: str, regime: Regime | None = None) -> dict:
    """One number with its evidence, as it stands under the regime."""
    regime = regime or current()
    item = next((p for p in _shipped()[0] if p["id"] == pid), None)
    if item is None:
        raise KeyError(f"unknown policy number '{pid}'")
    out = {**copy.deepcopy(item), "provision": item["ref"]}
    on = (regime.on or clock.today()).isoformat()
    if out["from"] and on < out["from"] and "before" in out:
        out.update(value=out["before"], quote="", superseded=True)
    for u in updates():
        if u["id"] == pid and u["from"] <= on:
            out.update(value=u["value"], quote=u["quote"], source=u["source"], ref="", approvedBy=u["by"], **{"from": u["from"]})
    if regime.upcoming:
        for c in _shipped()[1]["items"]:
            if pid in c["sets"] and not _notified(pid, c):
                out.update(value=c["sets"][pid], quote=c["quote"], source=c["decision"], ref="", change=c["id"], **{"from": ""})
    return out


def _notified(pid: str, change: dict) -> bool:
    return any(u["id"] == pid and u["from"] > change["decided"] for u in updates())


def value(pid: str) -> float | None:
    """The number in its own unit, or None where the requirement does not exist under this regime."""
    return parameter(pid)["value"]


def share(pid: str) -> float | None:
    v = value(pid)
    return None if v is None else v / 100


def mn(pid: str) -> float | None:
    """A rupee amount in ₹ million, the unit of the issuer data model."""
    p = parameter(pid)
    if p["value"] is None:
        return None
    return p["value"] * {"₹ crore": 10.0, "₹ lakh": 0.1}[p["unit"]]


def parameters(regime: Regime | None = None) -> list[dict]:
    return [parameter(p["id"], regime) for p in _shipped()[0]]


def changes() -> list[dict]:
    """Approved changes, each marked with whether the Gazette has caught up."""
    out = copy.deepcopy(_shipped()[1]["items"])
    for c in out:
        del c["ask"]
        c["notified"] = bool(c["sets"]) and all(_notified(p, c) for p in c["sets"])
    return out


def transition() -> dict:
    """How the approved changes come into force: how long both frameworks may be used, and SEBI's words for it."""
    t = _shipped()[1]["transition"]
    return {"days": t["days"], "quote": t["quote"]}


def in_words(ids: list[str]) -> tuple[str, list[str]]:
    """Where SEBI's decision stands and its words for these changes; under "decided" for all of them together, and under
    "applies" for when they apply."""
    t = _shipped()[1]["transition"]
    said = {c["id"]: [c["quote"]] for c in _shipped()[1]["items"]}
    return t["source"], [q for i in ids for q in (t[i] if i in ("decided", "applies") else said[i])]


def asked_as() -> dict[str, tuple[str, str]]:
    """What people call each approved change, by its id, and what it says; under "" how they ask when the changes apply."""
    said = {c["id"]: (" ; ".join([c["title"], *c["ask"]]), f"{c['now']} ; {c['then']}") for c in _shipped()[1]["items"]}
    return {**said, "": (" ; ".join(_shipped()[1]["transition"]["ask"]), "")}


def touches(a: str, b: str) -> bool:
    """ "Reg 230" covers "Reg 230(2)" and "Schedule VI" its item 12, and the reverse."""
    return bool(a and b) and (a == b or a.startswith((b + "(", b + ",")) or b.startswith((a + "(", a + ",")))


def numbers(*refs: str) -> list[dict]:
    """The numbers these provisions set, as they stand now. ``approvedBy`` marks one that changed after
    the text in the library was published, so an old quotation is never shown as if it were current."""
    return [p for p in parameters() if any(touches(p["provision"], r) for r in refs)]


def coming(*refs: str) -> list[dict]:
    """Approved changes that touch any of these provisions."""
    return [c for c in changes() if not c["notified"] and any(touches(a, r) for a in c["affects"] for r in refs if r)]
