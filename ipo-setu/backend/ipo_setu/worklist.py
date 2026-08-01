"""The promoter's worklist — the diligence report, turned around to face the company.

The validator says what is missing in the language of the offer document ("business.strengths not
yet provided"). An SME does not think in field paths or ICDR chapters. It has a company secretary,
a CFO, a plant head and a legal advisor, and — per research/03-WHO-SUPPLIES-WHAT.md §2 — most of
what a DRHP needs **already exists as a document somebody in the building holds**.

So this module re-expresses the same findings as a work list:

  * grouped by **who in the company owns it**, because that is how the work is actually divided;
  * saying **which document it comes out of**, so the answer is "fetch the factory licence", not
    "populate legal.governmentApprovals";
  * separating **fetch a document** from **write something**, because those are different jobs on
    different timescales — see §3 of the research for what is irreducibly written;
  * and hiding what is not yet due, so a promoter is not chased at draft stage for a consent that
    is only filed with the RHP.

Nothing here is new truth. It is the same rule findings and the same evidence catalogue, addressed
to the person who has to act on them.
"""
from __future__ import annotations

from .model import Issuer
from . import evidence as ev
from .validation.engine import run_all

#: Who in (or around) an SME actually holds each thing.
OWNERS: dict[str, dict] = {
    "promoter":          {"label": "You and your promoters", "internal": True, "order": 1},
    "company_secretary": {"label": "Your Company Secretary", "internal": True, "order": 2},
    "cfo":               {"label": "Your CFO / accounts team", "internal": True, "order": 3},
    "plant_head":        {"label": "Your plant or operations head", "internal": True, "order": 4},
    "hr":                {"label": "Your HR / administration team", "internal": True, "order": 5},
    "statutory_auditor": {"label": "Your statutory auditor", "internal": False, "order": 6},
    "independent_ca":    {"label": "An independent chartered accountant", "internal": False, "order": 7},
    "practising_cs":     {"label": "A practising company secretary", "internal": False, "order": 8},
    "chartered_engineer": {"label": "A chartered engineer", "internal": False, "order": 9},
    "legal_counsel":     {"label": "Your legal counsel", "internal": False, "order": 10},
    "lead_manager":      {"label": "Your merchant banker", "internal": False, "order": 11},
    "third_party":       {"label": "Other outside parties", "internal": False, "order": 12},
}

#: Specific items whose natural owner inside the company is not the generic party. The audited
#: accounts belong to the accounts team, the licence file to the plant, the challans to HR.
_EVIDENCE_OWNER_OVERRIDE = {
    "doc.audited-financials": "cfo", "doc.annual-reports": "cfo",
    "doc.statutory-dues": "hr", "doc.property-title": "plant_head",
    "doc.shareholder-register": "company_secretary",
    "doc.industry-report": "lead_manager",
    "doc.board-resolution": "company_secretary",
    "doc.board-resolution-drhp": "company_secretary",
    "doc.shareholder-resolution": "company_secretary",
    "doc.audit-committee-kpi": "company_secretary",
    "agr.non-compete": "legal_counsel",
}

#: How an evidence-catalogue party maps onto someone the company recognises.
_PARTY_TO_OWNER = {
    "statutory_auditor": "statutory_auditor", "independent_ca": "independent_ca",
    "practising_cs": "practising_cs", "chartered_engineer": "chartered_engineer",
    "legal_counsel": "legal_counsel", "lead_manager": "lead_manager",
    "issuer": "company_secretary", "audit_committee": "company_secretary",
    "registrar": "lead_manager", "syndicate": "lead_manager", "banker": "lead_manager",
    "depository": "lead_manager", "company_banker": "cfo", "exchange": "lead_manager",
    "third_party": "third_party",
}

#: field-path prefix -> (owner, where it comes from, what to actually do).
#: Longest prefix wins, so a specific path can override its group.
_FIELD_MAP: tuple[tuple[str, str, str, str], ...] = (
    ("identity.registeredOffice", "company_secretary", "Certificate of Incorporation / utility bill",
     "Enter the full registered office address as it appears on your incorporation records."),
    ("identity.complianceOfficer", "company_secretary", "Board resolution appointing the Compliance Officer",
     "Name the Company Secretary who will handle investor grievances, with contact details."),
    ("identity.priorEntityType", "company_secretary", "Certificate of Incorporation",
     "Say whether the company was converted from a proprietorship, partnership or LLP."),
    ("identity", "company_secretary", "Certificate of Incorporation and MoA",
     "Copy these from your incorporation documents."),
    ("financials.periods", "cfo", "Audited financial statements for the last three years",
     "Upload the audited accounts — the figures are read out of them."),
    ("financials.kpis", "cfo", "Your internal MIS",
     "List the operating metrics you already report to your board. They must be certifiable."),
    ("financials.relatedParty", "cfo", "Related-party schedule in the audited accounts",
     "List transactions with promoters, directors and group entities, and confirm they were at arm's length."),
    ("financials", "cfo", "Audited financial statements",
     "Your accounts team has this in the audited financials."),
    ("capitalStructure.shareCapitalHistory", "company_secretary", "Register of members; PAS-3 filings",
     "List every allotment since incorporation — date, number of shares, price and why."),
    ("capitalStructure.holders", "company_secretary", "Register of members",
     "The current shareholding, share counts not percentages."),
    ("capitalStructure", "company_secretary", "Register of members and PAS-3 filings",
     "Your Company Secretary maintains this."),
    ("people.directors", "company_secretary", "MGT-7 / DIR-12 and director KYC",
     "Each director's name, DIN, designation, qualifications and a short biography."),
    ("people.committees", "company_secretary", "Board resolutions constituting the committees",
     "Audit, Nomination and Remuneration, and Stakeholders' Relationship committees, with members."),
    ("people", "company_secretary", "MGT-7 annual return and board resolutions",
     "Your Company Secretary maintains this."),
    ("legal.litigation", "legal_counsel", "Your litigation file",
     "Every pending matter involving the company, promoters, directors and group companies."),
    ("legal.governmentApprovals", "plant_head", "Your licence file",
     "Every licence and consent you hold — factory licence, pollution consent, GST, EPF, ESIC."),
    ("legal.articlesProvisions", "company_secretary", "Your Articles of Association",
     "The main articles, reproduced as adopted. Do not paraphrase them."),
    ("legal.keyRegulations", "legal_counsel", "Legal counsel's assessment",
     "Which statutes govern your operations, and why each applies to you."),
    ("legal.regulatoryDeclarations", "promoter", "Declarations by the promoters and directors",
     "Yes/no confirmations about debarment, wilful default and economic offences."),
    ("legal", "legal_counsel", "Legal due-diligence file", "Your legal advisor prepares this."),
    ("business.epfEsicDetails", "hr", "EPF and ESIC challans",
     "Month-wise contributions for three years, including any late deposits."),
    ("business.glossary", "plant_head", "Your own technical vocabulary",
     "Define the technical terms you use, so a lay investor can follow the document."),
    ("business.riskFactors", "promoter", "Written with your merchant banker",
     "What could go wrong, stated specifically and sized with your own numbers."),
    ("business.strengths", "promoter", "Written by you",
     "What you do better than competitors. Each must be evidenced, not asserted."),
    ("business.strategies", "promoter", "Written by you",
     "What you intend to do next, and how the issue proceeds support it."),
    ("business.overview", "promoter", "Written by you",
     "What the company does, in plain language."),
    ("business", "plant_head", "Operations records", "Your operations team has this."),
    ("objects", "cfo", "Board resolution, project report and supplier quotations",
     "What the money will be spent on, with amounts and a deployment schedule."),
    ("offer", "lead_manager", "Decided with your merchant banker",
     "Issue size, structure and timing are settled with the merchant banker."),
    ("intermediaries", "lead_manager", "Appointment letters",
     "The merchant banker, registrar, market maker and bankers, once appointed."),
    ("industry", "lead_manager", "Commissioned industry report",
     "An industry research agency must be engaged; this report is bought, not written."),
    ("riskFactors", "promoter", "Written with your merchant banker",
     "The risk factors for the offer document."),
)


def _owner_for(field_path: str) -> tuple[str, str, str]:
    best = None
    for prefix, owner, source, how in _FIELD_MAP:
        if field_path == prefix or field_path.startswith(prefix + ".") or \
                field_path.startswith(prefix + "["):
            if best is None or len(prefix) > len(best[0]):
                best = (prefix, owner, source, how)
    if best is None:
        return "company_secretary", "Your records", "Provide this detail."
    return best[1], best[2], best[3]


def build(iss: Issuer) -> dict:
    """The whole worklist: what to fetch, what to write, and who owns each."""
    tasks: list[dict] = []

    # 1. Documents and certificates still to be collected, from the evidence catalogue.
    for st in ev.assess(iss):
        if st.status in ("received", "not_applicable") or not st.due_now:
            continue
        owner = _EVIDENCE_OWNER_OVERRIDE.get(
            st.spec.id, _PARTY_TO_OWNER.get(st.spec.party, "company_secretary"))
        party_label = ev.PARTIES.get(st.spec.party, st.spec.party)
        internal = OWNERS.get(owner, {}).get("internal", False)
        if st.status == "requested":
            how = "Already requested — follow it up."
        elif internal and st.spec.party == "issuer":
            # Do not tell the company to obtain a document from itself.
            how = "This is in your own records — locate it and upload it."
        else:
            how = f"Request this from {party_label}."
        tasks.append({
            "id": f"ev:{st.spec.id}", "kind": "collect", "owner": owner,
            "title": st.spec.title, "how": how,
            "source": party_label,
            "supports": list(st.spec.backs),
            "priority": 1 if st.spec.kind in ("document", "certificate") else 2,
            "evidenceId": st.spec.id, "status": st.status,
        })

    # 2. Facts and narrative the document still needs, from the rule findings. Merged on the ASK
    #    rather than the field: ten declaration fields all resolve to "confirm the Regulation 228
    #    declarations", which is one job, and listing it ten times is noise.
    seen: dict[tuple[str, str], dict] = {}
    for f in run_all(iss):
        if f.severity not in ("NEEDS_INPUT", "AMBER"):
            continue
        for path in (f.fields or []):
            if path.startswith("evidence."):
                continue                        # already covered above
            root = path.split("[")[0]
            owner, source, how = _owner_for(root)
            if root == "financials.periods" and any(
                    x["id"] == "ev:doc.audited-financials" for x in tasks):
                continue    # the audited accounts are already on the list as a document to upload
            t = seen.setdefault((owner, how), {
                "id": f"fld:{root}", "kind": "write" if owner == "promoter" else "provide",
                "owner": owner, "title": how, "how": f"Source: {source}.", "source": source,
                "fields": [], "supports": [], "rules": [],
                "priority": 1 if f.severity == "NEEDS_INPUT" else 3,
            })
            if root not in t["fields"]:
                t["fields"].append(root)
            if f.rule_id not in t["rules"]:
                t["rules"].append(f.rule_id)
            t["priority"] = min(t["priority"], 1 if f.severity == "NEEDS_INPUT" else 3)
    for v in seen.values():
        if len(v["fields"]) > 1:
            v["how"] += f" Covers {len(v['fields'])} separate items."
    tasks.extend(seen.values())

    groups: dict[str, list[dict]] = {}
    for t in tasks:
        groups.setdefault(t["owner"], []).append(t)
    for lst in groups.values():
        lst.sort(key=lambda x: (x["priority"], x["title"]))

    ordered = sorted(groups.items(), key=lambda kv: OWNERS.get(kv[0], {}).get("order", 99))
    internal = sum(len(v) for k, v in ordered if OWNERS.get(k, {}).get("internal"))
    # Progress matters as much as what remains. The list can legitimately GROW as detail arrives —
    # once three periods exist the engine can ask about EBITDA and FCFE, which it could not while
    # there were no financials at all. Showing what is already done keeps that legible.
    ev_summary = ev.summary(iss)
    return {
        "summary": {
            "done": ev_summary["received"],
            "total": len(tasks),
            "collect": sum(1 for t in tasks if t["kind"] == "collect"),
            "provide": sum(1 for t in tasks if t["kind"] == "provide"),
            "write": sum(1 for t in tasks if t["kind"] == "write"),
            "yourTeam": internal,
            "outsideParties": len(tasks) - internal,
        },
        "owners": {k: OWNERS.get(k, {"label": k, "internal": True, "order": 99})
                   for k, _ in ordered},
        "groups": [{"owner": k, "label": OWNERS.get(k, {}).get("label", k),
                    "internal": OWNERS.get(k, {}).get("internal", True), "tasks": v}
                   for k, v in ordered],
    }
