"""Validation engine core: rules-as-data, citation-backed findings.

Severity model:
  RED         — blocking: data was supplied and it is non-compliant
  NEEDS_INPUT — the promoter has not supplied this data yet — we could not perform the check
  AMBER       — indeterminate at draft stage / requires confirmation before filing
  GREEN       — check performed and passed
  INFO        — diligence prompt (not a defect)

At draft stage a missing answer is a QUESTION, not a judgment: an eligible issuer must never
be told it FAILS a test that was never run for want of data.
"""
from __future__ import annotations

from dataclasses import dataclass, field

SEVERITY_ORDER = {"RED": 0, "NEEDS_INPUT": 1, "AMBER": 2, "INFO": 3, "GREEN": 4}


@dataclass
class Finding:
    rule_id: str
    category: str          # ELIGIBILITY | OFFER_STRUCTURE | CONSISTENCY | COMPLETENESS | ADVISORY
    severity: str          # RED | NEEDS_INPUT | AMBER | GREEN | INFO
    title: str
    message: str
    citation: str
    fields: list[str] = field(default_factory=list)
    refs: list[str] = field(default_factory=list)      # provisions in the law library, "icdr-2018#Reg 230(2)"

    def to_dict(self):
        return self.__dict__ | {}


_REGISTRY: list = []


def rule(rule_id: str, category: str, citation: str, title: str, ref: str | list[str] = (), main: tuple[str, str | list[str]] | bool | None = None):
    """Decorator: register a rule. The function receives the Issuer and returns
    a Finding, a list of Findings, or None (rule not applicable).

    ``ref`` names the provisions behind it in the law library, so the reader can open the text
    itself, and so a change to a provision can be traced to the checks that depend on it.

    ``main`` is about an issue on the main board: (citation, provisions) where the same is asked for in another
    regulation there, and False where only an SME issue is asked for it. Left out, the rule holds for both as cited."""
    def provisions(ref):
        return [ref] if isinstance(ref, str) else list(ref)

    def wrap(fn):
        fn._meta = dict(rule_id=rule_id, category=category, citation=citation, title=title, refs=provisions(ref),
                        main=dict(citation=main[0], refs=provisions(main[1])) if main else main)
        _REGISTRY.append(fn)
        return fn
    return wrap


def some(n: int, one: str, many: str | None = None) -> str:
    """"1 paper is", "3 papers are"."""
    return f"{n} {one if n == 1 else many or one + 's'}"


def make(fn_meta: dict, severity: str, message: str, fields: list[str] | None = None) -> Finding:
    return Finding(rule_id=fn_meta["rule_id"], category=fn_meta["category"],
                   severity=severity, title=fn_meta["title"], message=message,
                   citation=fn_meta["citation"], fields=fields or [], refs=fn_meta["refs"])


def registered() -> list[dict]:
    """Every rule's id, category, citation, title and provisions, those for the main board included."""
    from . import offer_rules, rules  # noqa: F401  (populate _REGISTRY on import)
    out = []
    for fn in _REGISTRY:
        main = fn._meta["main"]
        out.append(fn._meta | {"refs": list(dict.fromkeys(fn._meta["refs"] + (main["refs"] if main else []))), "main": main is not False})
    return out


def run_all(iss) -> list[Finding]:
    from . import offer_rules, rules  # noqa: F401  (populate _REGISTRY on import)
    findings: list[Finding] = []
    for fn in _REGISTRY:
        meta, main = fn._meta, None if iss.is_sme else fn._meta["main"]
        if main is False:
            continue
        try:
            out = fn(iss) or []
        except Exception as e:  # a rule crash is itself a finding, never a silent skip
            out = make(meta, "AMBER", f"Check could not be evaluated ({e.__class__.__name__}: {e}). Provide the underlying data and re-run.")
        found = out if isinstance(out, list) else [out]
        for f in found if main else []:
            f.citation, f.refs = main["citation"], main["refs"]
        findings.extend(found)
    _doubt(findings)
    findings.sort(key=lambda f: (SEVERITY_ORDER[f.severity], f.category, f.rule_id))
    return findings


def _doubt(findings: list[Finding]) -> None:
    """A pass or a failure measured against words SEBI has since changed is neither. Until somebody has
    read the change it is something to confirm, and it says so."""
    from ..policy import registry, watch
    for d in watch.doubts():
        changed = [f"{d['source']}#{ref}" for ref in d["refs"]]
        for f in findings:
            if f.severity in ("RED", "GREEN") and any(registry.touches(a, b) for a in f.refs for b in changed):
                f.severity = "AMBER"
                f.message += (f" But SEBI amended this provision ({d['title']}, amended on {d['on']}) and {d['why']}, "
                              "so check it against the new text.")


def summary(findings: list[Finding]) -> dict:
    counts = {"RED": 0, "NEEDS_INPUT": 0, "AMBER": 0, "GREEN": 0, "INFO": 0}
    for f in findings:
        counts[f.severity] += 1
    n = counts["NEEDS_INPUT"]
    verdict = ("NOT FILING-READY" if counts["RED"] else
               f"INCOMPLETE — {n} answer{'' if n == 1 else 's'} needed" if n else
               "CONDITIONALLY READY — resolve AMBER items" if counts["AMBER"] else "FILING-READY")
    return {"counts": counts, "verdict": verdict, "total": len(findings)}
