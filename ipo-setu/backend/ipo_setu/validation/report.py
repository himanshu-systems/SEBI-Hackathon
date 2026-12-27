"""Render validation findings: console text, JSON, and a self-contained HTML dashboard."""
from __future__ import annotations

import html
import json

from .engine import Finding, some, summary

BADGE = {"RED": "●", "NEEDS_INPUT": "◆", "AMBER": "●", "GREEN": "●", "INFO": "○"}
COLOR = {"RED": "#c0392b", "NEEDS_INPUT": "#2b5ce6", "AMBER": "#b9770e", "GREEN": "#1e7d46",
         "INFO": "#5d6d7e"}
CATEGORY_LABEL = {
    "ELIGIBILITY": "Eligibility (ICDR Chapter IX + exchange criteria)",
    "OFFER_STRUCTURE": "Offer structure",
    "CONSISTENCY": "Consistency (arithmetic ties)",
    "COMPLETENESS": "Completeness (disclosure slots)",
    "EVIDENCE": "Evidence (certificates, consents, agreements backing the disclosures)",
    "EXCHANGE_REVIEW": "Exchange review (what BSE/NSE actually send observations on)",
    "ADVISORY": "Advisory",
}


def to_console(findings: list[Finding]) -> str:
    s = summary(findings)
    lines = [f"VERDICT: {s['verdict']}   "
             f"(RED {s['counts']['RED']} | NEEDS INPUT {s['counts']['NEEDS_INPUT']} | "
             f"AMBER {s['counts']['AMBER']} | "
             f"GREEN {s['counts']['GREEN']} | INFO {s['counts']['INFO']})", ""]
    for f in findings:
        if f.severity == "GREEN":
            continue
        lines.append(f"[{f.severity}] {f.rule_id} {f.title}")
        lines.append(f"        {f.message}")
        lines.append(f"        cite: {f.citation}")
    lines.append("")
    if s["counts"]["NEEDS_INPUT"]:
        lines.append(f"({some(s['counts']['NEEDS_INPUT'], 'check')} could not be performed — supply the fields listed "
                     f"above and re-run; nothing above is a finding against the issuer)")
    lines.append(f"({s['counts']['GREEN']} GREEN checks passed — full detail in the HTML/JSON report)")
    return "\n".join(lines)


def to_json(findings: list[Finding]) -> str:
    return json.dumps({"summary": summary(findings),
                       "findings": [f.to_dict() for f in findings]}, indent=1, ensure_ascii=False)


def to_html(findings: list[Finding], issuer_name: str, draft_date: str) -> str:
    s = summary(findings)
    verdict_color = ("#c0392b" if s["counts"]["RED"] else
                     "#2b5ce6" if s["counts"]["NEEDS_INPUT"] else
                     "#b9770e" if s["counts"]["AMBER"] else "#1e7d46")
    cats: dict[str, list[Finding]] = {}
    for f in findings:
        cats.setdefault(f.category, []).append(f)

    def esc(x):
        return html.escape(str(x))

    rows_html = []
    order = ["ELIGIBILITY", "OFFER_STRUCTURE", "EXCHANGE_REVIEW", "EVIDENCE", "CONSISTENCY", "COMPLETENESS", "ADVISORY"]
    for cat in order + [c for c in cats if c not in order]:
        fs = cats.get(cat)
        if not fs:
            continue
        rows_html.append(f'<tr class="cat"><td colspan="4">{esc(CATEGORY_LABEL.get(cat, cat))}</td></tr>')
        for f in fs:
            c = COLOR[f.severity]
            rows_html.append(
                f'<tr><td><span class="badge" style="background:{c}1a;color:{c};border:1px solid {c}55">'
                f'{esc(f.severity)}</span></td>'
                f'<td class="rid">{esc(f.rule_id)}</td>'
                f'<td><div class="t">{esc(f.title)}</div><div class="m">{esc(f.message)}</div>'
                f'{f"<div class=fld>fields: {esc(chr(44).join(f.fields))}</div>" if f.fields else ""}</td>'
                f'<td class="cite">{esc(f.citation)}</td></tr>')

    counts = s["counts"]
    return f"""<!doctype html><html><head><meta charset="utf-8">
<title>Diligence Dashboard — {esc(issuer_name)}</title>
<style>
 body{{font-family:Segoe UI,system-ui,sans-serif;margin:0;background:#f6f7f9;color:#1c2733}}
 .wrap{{max-width:1080px;margin:0 auto;padding:28px 20px 60px}}
 h1{{font-size:20px;margin:0 0 2px}} .sub{{color:#5d6d7e;font-size:13px;margin-bottom:18px}}
 .verdict{{display:inline-block;padding:8px 16px;border-radius:8px;font-weight:600;font-size:15px;
   color:#fff;background:{verdict_color};margin-bottom:14px}}
 .tiles{{display:flex;gap:10px;margin-bottom:22px;flex-wrap:wrap}}
 .tile{{background:#fff;border:1px solid #e3e7ec;border-radius:10px;padding:10px 18px;min-width:96px}}
 .tile .n{{font-size:22px;font-weight:700}} .tile .l{{font-size:11px;letter-spacing:.06em;color:#5d6d7e}}
 table{{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e3e7ec;border-radius:10px;overflow:hidden}}
 td{{padding:9px 12px;border-top:1px solid #eef1f4;vertical-align:top;font-size:13px}}
 tr.cat td{{background:#eef1f5;font-weight:700;font-size:12px;letter-spacing:.05em;text-transform:uppercase;color:#3b4a5a}}
 .badge{{display:inline-block;font-size:11px;font-weight:700;padding:2px 8px;border-radius:20px}}
 .rid{{font-family:Consolas,monospace;color:#5d6d7e;white-space:nowrap}}
 .t{{font-weight:600}} .m{{color:#3b4a5a;margin-top:2px}} .fld{{color:#8592a0;font-size:11px;margin-top:2px;font-family:Consolas,monospace}}
 .cite{{color:#5d6d7e;font-size:11.5px;max-width:210px}}
 @media (prefers-color-scheme: dark){{
  body{{background:#12161b;color:#dfe6ec}} .tile,table{{background:#1a2027;border-color:#2a323b}}
  td{{border-top-color:#242c35}} tr.cat td{{background:#212933;color:#aeb9c4}}
  .m{{color:#aeb9c4}} .sub,.rid,.cite{{color:#8592a0}}}}
</style></head><body><div class="wrap">
<h1>IPO Setu — Diligence Dashboard</h1>
<div class="sub">{esc(issuer_name)} · draft dated {esc(draft_date)} · {s['total']} checks</div>
<div class="verdict">{esc(s['verdict'])}</div>
<div class="tiles">
 <div class="tile"><div class="n" style="color:{COLOR['RED']}">{counts['RED']}</div><div class="l">RED · BLOCKING</div></div>
 <div class="tile"><div class="n" style="color:{COLOR['NEEDS_INPUT']}">{counts['NEEDS_INPUT']}</div><div class="l">NEEDS INPUT · ANSWER</div></div>
 <div class="tile"><div class="n" style="color:{COLOR['AMBER']}">{counts['AMBER']}</div><div class="l">AMBER · CONFIRM</div></div>
 <div class="tile"><div class="n" style="color:{COLOR['GREEN']}">{counts['GREEN']}</div><div class="l">GREEN · PASSED</div></div>
 <div class="tile"><div class="n" style="color:{COLOR['INFO']}">{counts['INFO']}</div><div class="l">INFO · PROMPTS</div></div>
</div>
<table>{''.join(rows_html)}</table>
</div></body></html>"""
