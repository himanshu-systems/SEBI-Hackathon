"""What an approved change would do to one issuer: the same checks, run under both regimes."""
from __future__ import annotations

import re

from . import registry
from ..validation.engine import SEVERITY_ORDER, run_all, summary

_WORSE = ("RED", "NEEDS_INPUT", "AMBER")


def compare(iss) -> dict:
    """Findings under today's law beside findings under the approved framework.

    A company filing in the 90 days after notification may choose between the two, so the
    difference is a decision it has to make, not just news."""
    now = _by_rule(run_all(iss))
    with registry.using(upcoming=True):
        listed = run_all(iss)
        then = _by_rule(listed)
    today = summary([f for fs in now.values() for f in fs])
    rows = []
    for rule in sorted(now.keys() | then.keys()):
        a, b = now.get(rule, []), then.get(rule, [])
        if [(f.severity, f.message) for f in a] == [(f.severity, f.message) for f in b]:
            continue
        ref = (a or b)[0].refs
        now_, then_ = _show(a), _show(b)
        only = _apart(now_["message"], then_["message"])
        if only:
            now_["differs"], then_["differs"] = only
        rows.append({"ruleId": rule, "title": (a or b)[0].title, "refs": ref, "now": now_, "then": then_,
                     "effect": _effect(a, b), "changes": [c["id"] for c in registry.coming(*[r.split("#")[-1] for r in ref])]})
    rows.sort(key=lambda r: ({"harder": 0, "easier": 1, "different": 2}[r["effect"]], r["ruleId"]))
    return {"now": today, "then": summary(listed), "rows": rows, "transition": registry.transition(),
            "counts": {e: sum(r["effect"] == e for r in rows) for e in ("easier", "harder", "different")}}


def _by_rule(findings) -> dict[str, list]:
    out: dict[str, list] = {}
    for f in findings:
        out.setdefault(f.rule_id, []).append(f)
    return out


def _worst(fs: list) -> int:
    return min((SEVERITY_ORDER[f.severity] for f in fs if f.severity in _WORSE), default=9)


def _effect(a: list, b: list) -> str:
    return "harder" if _worst(b) < _worst(a) else "easier" if _worst(b) > _worst(a) else "different"


def _show(fs: list) -> dict:
    if not fs:
        return {"severity": "", "message": "Does not apply."}
    worst = min(fs, key=lambda f: SEVERITY_ORDER[f.severity])
    return {"severity": worst.severity, "message": " ".join(f.message for f in fs)}


def _apart(now: str, then: str) -> tuple[str, str] | None:
    """The sentences of two long messages that are not in both. None when they are short, or when one of them only adds
    to the other: then the reader needs the whole."""
    a, b = (re.split(r"(?<=[.?!])\s+(?=[A-Z0-9₹“(])", s) for s in (now, then))
    left, right = [s for s in a if s not in b], [s for s in b if s not in a]
    if len(now) + len(then) < 500 or not left or not right or len(left) + len(right) == len(a) + len(b):
        return None
    return " ".join(left), " ".join(right)


def rules_for(refs: list[str]) -> list[dict]:
    """The checks that depend on any of these provisions ("icdr-2018#Reg 230(2)")."""
    from ..validation.engine import registered

    return [r for r in registered() if any(registry.touches(a, b) for a in r["refs"] for b in refs)]

