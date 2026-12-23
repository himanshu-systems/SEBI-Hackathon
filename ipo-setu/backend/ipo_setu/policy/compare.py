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
        rows.append({"ruleId": rule, "title": (a or b)[0].title, "refs": ref, "now": _show(a), "then": _show(b),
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


def rules_for(refs: list[str]) -> list[dict]:
    """The checks that depend on any of these provisions ("icdr-2018#Reg 230(2)")."""
    from ..validation.engine import registered

    def touches(a: str, b: str) -> bool:
        return a == b or a.startswith(b + "(") or b.startswith(a + "(")
    return [r for r in registered() if any(touches(a, b) for a in r["refs"] for b in refs)]


def short(ref: str) -> str:
    """ "icdr-2018#Reg 230(2)" as people write it."""
    return re.sub(r"^.*#", "", ref)
