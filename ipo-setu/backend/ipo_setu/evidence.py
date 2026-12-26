"""The evidence register — what actually backs an offer document.

A draft offer document is not prose; it is an assembly in which every disclosure is expected to
trace to a certificate, a consent, an executed agreement, or an audited figure. The exchange
scrutinises "compliance, accuracy and sufficiency of disclosures" and issues observations; a draft
whose numbers are unbacked is where those observations come from.

This module is the knowledge layer for that: a canonical catalogue of the certificates, consents,
agreements and source documents a merchant banker assembles, each with

  * the party who issues it (the issuer cannot self-certify a WACA),
  * an applicability predicate — a WACA certificate is meaningless without an Offer for Sale,
    an ESOP certificate without an ESOP scheme, a monitoring agreement below the Reg 262 threshold,
  * the disclosures it backs, so a missing certificate can be reported against the chapter that
    depends on it rather than as an abstract to-do.

Applicability is deliberately conservative: where we cannot tell whether an item applies, it is
reported as applicable so the banker makes the call. Silence is not evidence.

Sources: SEBI ICDR Schedule V (due diligence certificate) and Chapter IX; ICAI peer review
requirement; the auditor/independent-CA deliverable list used in Indian IPO practice.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Callable

from .model import Issuer

# Who signs. The issuer may not certify matters that require an independent professional.
PARTIES = {
    "statutory_auditor": "Statutory Auditor (peer-reviewed)",
    "independent_ca": "Independent Chartered Accountant (peer-reviewed)",
    "practising_cs": "Practising Company Secretary",
    "lead_manager": "Lead Manager / BRLM",
    "legal_counsel": "Legal Counsel",
    "issuer": "Issuer (Board / Company Secretary)",
    "registrar": "Registrar to the Issue",
    "depository": "Depository (NSDL / CDSL)",
    "banker": "Banker to the Issue",
    "company_banker": "Bankers to the Company",
    "chartered_engineer": "Independent Chartered Engineer",
    "syndicate": "Syndicate Member",
    "audit_committee": "Audit Committee of the Board",
    "exchange": "Stock Exchange",
    "third_party": "Third party",
}

#: When an item actually falls due. A promoter told at draft stage that a Sponsor Bank consent is
#: missing is being misinformed — it is not due until the RHP is filed with the RoC. Real filings
#: draw exactly this line: some consents are "obtained", others "will be obtained".
STAGES = {
    "drhp": "Required for the draft filing",
    "rhp": "Required later, with the RHP filed with the RoC",
    "post_filing": "Arises only after the draft is filed",
}

KINDS = ("certificate", "consent", "agreement", "document")

STATUSES = ("not_started", "requested", "received", "not_applicable")


@dataclass(frozen=True)
class EvidenceSpec:
    id: str
    kind: str                      # certificate | consent | agreement | document
    title: str
    party: str                     # key of PARTIES
    citation: str
    backs: tuple[str, ...] = ()    # chapters / disclosures that depend on this
    udin_required: bool = False    # ICAI/ICSI certificates carry a UDIN
    stage: str = "drhp"            # key of STAGES — when this actually falls due
    applies: Callable[[Issuer], bool] | None = None   # None → always applies
    note: str = ""
    main: dict | None = None       # what is different on the main board: citation, title, note

    def is_applicable(self, iss: Issuer) -> bool:
        if self.applies is None:
            return True
        try:
            return bool(self.applies(iss))
        except Exception:
            # An applicability test that cannot be evaluated must not silently drop the item.
            return True


# --------------------------------------------------------------------- predicates

def _has_ofs(iss: Issuer) -> bool:
    return bool((iss.offer.get("components") or {}).get("offerForSale"))


def _has_esop(iss: Issuer) -> bool:
    cap = iss.capital or {}
    return bool(cap.get("esopScheme") or cap.get("esops") or cap.get("outstandingOptions"))


def _has_kpis(iss: Issuer) -> bool:
    return bool(iss.financials.get("kpis"))


def _has_borrowings(iss: Issuer) -> bool:
    return any((p.get("totalBorrowingsMn") or 0) > 0 for p in iss.periods())


def _has_subsidiaries(iss: Issuer) -> bool:
    return bool(iss.people.get("subsidiaries"))


def _has_group_companies(iss: Issuer) -> bool:
    return bool(iss.people.get("groupCompanies"))


def _has_litigation(iss: Issuer) -> bool:
    return bool(iss.legal.get("litigation"))


def _needs_monitoring(iss: Issuer) -> bool:
    from . import policy
    fi = ((iss.offer.get("components") or {}).get("freshIssue") or {}).get("amountMn")
    if iss.objects.get("monitoringAgencyRequired"):
        return True
    return fi is not None and fi > policy.mn("monitoring_threshold" if iss.is_sme else "main_monitoring_threshold")


def _is_sme(iss: Issuer) -> bool:
    return iss.is_sme


def _has_bonus_or_split(iss: Issuer) -> bool:
    hist = iss.capital.get("shareCapitalHistory") or iss.capital.get("history") or []
    return any(str(h.get("nature", "")).lower() in ("bonus", "split", "sub-division", "subdivision")
               for h in hist if isinstance(h, dict))


def _has_dividend(iss: Issuer) -> bool:
    dp = iss.d.get("dividendPolicy") or {}
    return bool(dp.get("declared") or dp.get("history"))


# --------------------------------------------------------------------- the catalogue

CATALOGUE: tuple[EvidenceSpec, ...] = (
    # ---- certificates from the auditor / independent CA ----------------------
    EvidenceSpec("cert.peer-review", "certificate",
                 "Peer review certificate of the statutory auditor, valid as at the date of filing",
                 "statutory_auditor", "ICDR Reg 229(3) and Schedule VI, Part A, item 11; ICAI Peer Review Board",
                 backs=("Restated Financial Information",),
                 main={"citation": "ICDR Schedule VI, Part A, item 11; ICAI Peer Review Board"},
                 note="The restated financials are only acceptable if the auditor holds a valid peer "
                      "review certificate on the filing date."),
    EvidenceSpec("cert.restated-examination", "certificate",
                 "Examination report on the restated financial information",
                 "statutory_auditor", "ICDR Schedule VI, Part A, item 11; ICAI Guidance Note",
                 backs=("Restated Financial Information", "Other Financial Information")),
    EvidenceSpec("cert.share-capital-buildup", "certificate",
                 "Certificate on the build-up of share capital since incorporation",
                 "independent_ca", "ICDR Schedule VI, Part A, item 8(B) (capital structure)", udin_required=True,
                 backs=("Capital Structure",)),
    EvidenceSpec("cert.waca", "certificate",
                 "Certificate on weighted average cost of acquisition of shares — last 1 year, "
                 "last 3 years, and as at 10 days prior to filing",
                 "independent_ca", "ICDR Schedule VI, Part A, item 9(K)(4) (weighted average cost of acquisition)", udin_required=True,
                 backs=("Capital Structure", "Basis for Offer Price"), applies=_has_ofs),
    EvidenceSpec("cert.promoter-contribution", "certificate",
                 "Certificate on minimum promoters' contribution and lock-in",
                 "independent_ca", "ICDR Reg 236 and 238", udin_required=True,
                 backs=("Capital Structure",), main={"citation": "ICDR Reg 14 and 16"}),
    EvidenceSpec("cert.basis-offer-price", "certificate",
                 "Certificate on the Basis for Offer Price, including the accounting ratios",
                 "independent_ca", "ICDR Schedule VI, Part A, item 9(K)(1) (basis for issue price)", udin_required=True,
                 backs=("Basis for Offer Price",)),
    EvidenceSpec("cert.financial-kpi", "certificate",
                 "Certificate on the financial KPIs used in MD&A and Our Business, together with "
                 "the agreed-upon procedure applied",
                 "independent_ca", "ICDR Schedule VI, Part A, item 9(K)(3)(c) (KPIs certified)", udin_required=True,
                 backs=("Other Financial Information", "Our Business"), applies=_has_kpis,
                 note="KPIs must also be approved by the Audit Committee."),
    EvidenceSpec("cert.operational-kpi", "certificate",
                 "Certificate on the operational KPIs used in MD&A and Our Business, together with "
                 "the agreed-upon procedure applied",
                 "independent_ca", "ICDR Schedule VI, Part A, item 9(K)(3)(c) (KPIs certified)", udin_required=True,
                 backs=("Our Business",), applies=_has_kpis),
    EvidenceSpec("cert.related-party", "certificate",
                 "Certificate on related-party transactions",
                 "statutory_auditor", "Ind AS 24 / AS 18; ICDR Schedule VI, Part A, item 6(D) and item 11", udin_required=True,
                 backs=("Restated Financial Information", "Our Promoters and Promoter Group")),
    EvidenceSpec("cert.no-material-developments", "certificate",
                 "Certificate that there have been no material developments since the date of the "
                 "last audited financial statements",
                 "statutory_auditor", "ICDR Schedule VI, Part A, item 12(A)(3) (material developments)", udin_required=True,
                 backs=("Restated Financial Information",)),
    EvidenceSpec("cert.indebtedness", "certificate",
                 "Certificate on financial indebtedness as at the agreed cut-off date",
                 "statutory_auditor", "ICDR Schedule VI, Part A, item 11 (borrowings and capitalisation statement)", udin_required=True,
                 backs=("Financial Indebtedness",), applies=_has_borrowings),
    EvidenceSpec("cert.msme-creditors", "certificate",
                 "Certificate on outstanding dues to micro and small enterprises and to other "
                 "creditors, including overdues to material creditors",
                 "statutory_auditor", "ICDR Schedule VI, Part A, item 12(A)(2) (dues to creditors); MSMED Act", udin_required=True,
                 backs=("Restated Financial Information", "Outstanding Litigation and Material Developments")),
    EvidenceSpec("cert.accounting-policy-changes", "certificate",
                 "Certificate on changes in accounting policies during the periods presented",
                 "statutory_auditor", "ICAI Guidance Note on Reports in Company Prospectuses",
                 udin_required=True, backs=("Restated Financial Information",)),
    EvidenceSpec("cert.issue-expenses", "certificate",
                 "Certificate on the estimated issue expenses",
                 "independent_ca", "ICDR Schedule VI, Part A, item 9(J) (expenses of the issue)", udin_required=True,
                 backs=("Objects of the Offer",)),
    EvidenceSpec("cert.source-deployment", "certificate",
                 "Certificate on the source and deployment of funds as at the cut-off date",
                 "independent_ca", "ICDR Schedule VI, Part A, item 9(F)(1) (deployment of funds)", udin_required=True,
                 backs=("Objects of the Offer",)),
    EvidenceSpec("cert.working-capital", "certificate",
                 "Certificate on the working capital requirement and its basis",
                 "independent_ca", "ICDR Schedule VI, Part A, item 9(A)(5) (working capital as an object)", udin_required=True,
                 backs=("Objects of the Offer",)),
    EvidenceSpec("cert.dividend", "certificate",
                 "Certificate on dividends declared during the periods presented",
                 "statutory_auditor", "ICDR Schedule VI, Part A, item 10(H) (dividend policy)", udin_required=True,
                 backs=("Dividend Policy",), applies=_has_dividend),
    EvidenceSpec("cert.bonus-split", "certificate",
                 "Certificate on bonus issues and share splits",
                 "independent_ca", "ICDR Schedule VI, Part A, item 8(B) (capital structure)", udin_required=True,
                 backs=("Capital Structure",), applies=_has_bonus_or_split),
    EvidenceSpec("cert.esop", "certificate",
                 "Certificate that the ESOP/ESPS scheme complies with the SEBI regulations, with "
                 "the related disclosures",
                 "practising_cs", "SEBI (SBEB & SE) Regulations", udin_required=True,
                 backs=("Capital Structure",), applies=_has_esop),
    EvidenceSpec("cert.group-companies", "certificate",
                 "Certificate on the identification of group companies",
                 "independent_ca", "ICDR Reg 2(1)(t); Schedule VI, Part A, item 13", udin_required=True,
                 backs=("Our Group Companies",), applies=_has_group_companies),
    EvidenceSpec("cert.subsidiary-financials", "certificate",
                 "Certificate on the restated financial information of subsidiaries used for "
                 "consolidation",
                 "statutory_auditor", "ICDR Schedule VI, Part A, item 11", udin_required=True,
                 backs=("Restated Financial Information",), applies=_has_subsidiaries),
    EvidenceSpec("cert.insurance", "certificate",
                 "Certificate on insurance cover maintained",
                 "independent_ca", "Diligence practice; supports ICDR Schedule VI, Part A, item 10(B) (business overview)", udin_required=True,
                 backs=("Our Business",)),
    EvidenceSpec("cert.tax-benefits", "certificate",
                 "Statement of special tax benefits available to the Company and its shareholders",
                 "statutory_auditor", "ICDR Schedule VI, Part A, item 9(L) (tax benefits)",
                 udin_required=True, backs=("Statement of Special Tax Benefits",)),

    # ---- certificates from the practising company secretary -------------------
    EvidenceSpec("cert.eligibility", "certificate",
                 "Certificate of eligibility to make the offer under Chapter IX of the ICDR "
                 "Regulations",
                 "practising_cs", "ICDR Reg 229 and 230", udin_required=True,
                 backs=("Other Regulatory and Statutory Disclosures",),
                 main={"citation": "ICDR Reg 6 and 7", "title": "Certificate of eligibility to make the offer under Chapter II of the ICDR Regulations"}),
    EvidenceSpec("cert.corporate-governance", "certificate",
                 "Certificate on the composition of the Board and its committees",
                 "practising_cs", "ICDR Schedule VI, Part A, item 10(F)(g); Companies Act, 2013", udin_required=True,
                 backs=("Our Management",)),
    EvidenceSpec("cert.independent-director-eligibility", "certificate",
                 "Certificate on the eligibility of the independent directors, including IICA "
                 "databank registration",
                 "practising_cs", "Companies Act, 2013 s.150; LODR", udin_required=True,
                 backs=("Our Management",)),
    EvidenceSpec("cert.search-report", "certificate",
                 "Search report on the charges registered against the Company",
                 "practising_cs", "Companies Act, 2013 (Registration of Charges)",
                 backs=("Financial Indebtedness",)),
    EvidenceSpec("cert.litigation", "certificate",
                 "Certificate on outstanding litigation, applying the board-approved materiality "
                 "policy",
                 "practising_cs", "ICDR Schedule VI, Part A, item 12(A) (litigation)",
                 backs=("Outstanding Litigation and Material Developments",), applies=_has_litigation),
    EvidenceSpec("cert.approvals", "certificate",
                 "Certificate on government and other statutory approvals held and applied for",
                 "practising_cs", "ICDR Schedule VI, Part A, item 12(B) (government approvals)",
                 backs=("Government and Other Approvals",)),

    # ---- the lead manager's own deliverable -----------------------------------
    EvidenceSpec("cert.due-diligence", "certificate",
                 "Due diligence certificate in the format prescribed under Schedule V, filed with "
                 "the draft offer document",
                 "lead_manager", "ICDR Reg 246(3); Schedule V, Form A and Form G",
                 backs=("Other Regulatory and Statutory Disclosures",),
                 main={"citation": "ICDR Reg 25(2)(b); Schedule V, Form A",
                       "note": "Filed with SEBI along with the draft offer document. Without it the draft is not a valid filing."},
                 note="Filed with the exchange along with the draft offer document. Without it the "
                      "draft is not a valid filing."),

    # ---- consents --------------------------------------------------------------
    EvidenceSpec("consent.auditor", "consent",
                 "Consent of the statutory auditor to being named in the offer document and to the "
                 "inclusion of the examination report",
                 "statutory_auditor", "Companies Act, 2013 s.26(5); ICDR Schedule VI, Part A, item 14(L)",
                 backs=("Other Regulatory and Statutory Disclosures",)),
    EvidenceSpec("consent.directors-promoters", "consent",
                 "Consents of the directors, promoters, promoter group members and KMPs to being "
                 "named in the offer document",
                 "issuer", "Companies Act, 2013 s.26; ICDR Schedule VI, Part A, item 14(L)",
                 backs=("Our Management", "Our Promoters and Promoter Group")),
    EvidenceSpec("consent.intermediaries", "consent",
                 "Consents of the Lead Manager, Registrar, Bankers, Market Maker and Underwriters",
                 "lead_manager", "Companies Act, 2013 s.26(5); ICDR Schedule VI, Part A, item 14(L)",
                 backs=("General Information",), main={"title": "Consents of the Lead Managers, Registrar, Bankers and Underwriters"}),
    EvidenceSpec("consent.industry-expert", "consent",
                 "Consent of the industry report agency to the reproduction of extracts and to "
                 "being named",
                 "third_party", "ICDR Schedule VI, Part A, item 14(L) (consent of experts)",
                 backs=("Industry Overview",)),
    EvidenceSpec("consent.lenders", "consent",
                 "Lender consents and no-objection certificates for the offer and for the "
                 "consequent change in capital structure",
                 "third_party", "Terms of the loan documents",
                 backs=("Financial Indebtedness", "Capital Structure"), applies=_has_borrowings),

    # ---- agreements ------------------------------------------------------------
    EvidenceSpec("agr.issue", "agreement",
                 "Issue Agreement between the Company and the Lead Manager",
                 "lead_manager", "ICDR Reg 244(5); Schedule VI, Part A, item 18 (material contracts)",
                 backs=("Material Contracts and Documents for Inspection",),
                 main={"citation": "ICDR Reg 23(5); Schedule VI, Part A, item 18 (material contracts)"}),
    EvidenceSpec("agr.registrar", "agreement",
                 "Registrar Agreement between the Company and the Registrar to the Issue",
                 "registrar", "ICDR Reg 244(5) and 244(7); Schedule VI, Part A, item 18 (material contracts)",
                 backs=("Material Contracts and Documents for Inspection",),
                 main={"citation": "ICDR Reg 23(5) and 23(7); Schedule VI, Part A, item 18 (material contracts)"}),
    EvidenceSpec("agr.market-making", "agreement",
                 "Market Making Agreement between the Company, the Lead Manager and the Market Maker",
                 "lead_manager", "ICDR Reg 261 (SME market making)", stage="rhp",
                 backs=("Material Contracts and Documents for Inspection", "Offer Structure"),
                 applies=_is_sme),
    EvidenceSpec("agr.underwriting", "agreement",
                 "Underwriting Agreement between the Company, the Lead Manager and the Underwriters",
                 "lead_manager", "ICDR Reg 260 (100% underwriting for SME offers)", stage="rhp",
                 backs=("Material Contracts and Documents for Inspection",),
                 main={"citation": "ICDR Reg 40 (underwriting)"}),
    EvidenceSpec("agr.banker", "agreement",
                 "Banker to the Issue Agreement among the Company, the Lead Manager, the Banker to "
                 "the Issue and the Registrar",
                 "banker", "ICDR Reg 244(6); Schedule VI, Part A, item 18 (material contracts)", stage="rhp",
                 backs=("Material Contracts and Documents for Inspection",),
                 main={"citation": "ICDR Reg 23(6); Schedule VI, Part A, item 18 (material contracts)"}),
    EvidenceSpec("agr.tripartite-nsdl", "agreement",
                 "Tripartite Agreement among NSDL, the Company and the Registrar to the Issue",
                 "depository", "Depositories Act, 1996; ICDR Reg 230(1)(b)",
                 backs=("Material Contracts and Documents for Inspection",),
                 main={"citation": "Depositories Act, 1996; ICDR Reg 7(1)(b)"}),
    EvidenceSpec("agr.tripartite-cdsl", "agreement",
                 "Tripartite Agreement among CDSL, the Company and the Registrar to the Issue",
                 "depository", "Depositories Act, 1996; ICDR Reg 230(1)(b)",
                 backs=("Material Contracts and Documents for Inspection",),
                 main={"citation": "Depositories Act, 1996; ICDR Reg 7(1)(b)"}),
    EvidenceSpec("agr.monitoring", "agreement",
                 "Monitoring Agency Agreement",
                 "lead_manager", "ICDR Reg 262", stage="rhp",
                 backs=("Objects of the Offer",), applies=_needs_monitoring, main={"citation": "ICDR Reg 41"}),

    # ---- source documents the issuer already holds -----------------------------
    EvidenceSpec("doc.coi", "document",
                 "Certificate of Incorporation, and any fresh certificate consequent on a change "
                 "of name or conversion",
                 "issuer", "Companies Act, 2013",
                 backs=("History and Certain Corporate Matters",)),
    EvidenceSpec("doc.moa-aoa", "document",
                 "Certified copies of the Memorandum and Articles of Association, as amended",
                 "issuer", "Companies Act, 2013 s.26",
                 backs=("History and Certain Corporate Matters",
                        "Main Provisions of the Articles of Association")),
    EvidenceSpec("doc.board-resolution", "document",
                 "Board resolution approving the offer and constituting the IPO Committee",
                 "issuer", "Companies Act, 2013 s.179; ICDR Schedule VI, Part A, item 14(A)",
                 backs=("Other Regulatory and Statutory Disclosures",)),
    EvidenceSpec("doc.shareholder-resolution", "document",
                 "Special resolution of the shareholders approving the offer under section 62(1)(c)",
                 "issuer", "Companies Act, 2013 s.62(1)(c); ICDR Schedule VI, Part A, item 14(A)",
                 backs=("Other Regulatory and Statutory Disclosures",)),
    EvidenceSpec("doc.audited-financials", "document",
                 "Audited financial statements for the periods presented",
                 "issuer", "Companies Act, 2013 s.129",
                 backs=("Restated Financial Information",)),
    EvidenceSpec("doc.industry-report", "document",
                 "The commissioned industry report relied on in the Industry Overview",
                 "third_party", "ICDR Schedule VI, Part A, item 10(A) (industry overview)",
                 backs=("Industry Overview",)),
    EvidenceSpec("doc.shareholder-register", "document",
                 "Register of members and the share transfer history",
                 "issuer", "Companies Act, 2013 s.88",
                 backs=("Capital Structure",)),
    EvidenceSpec("doc.property-title", "document",
                 "Title deeds or lease deeds for the properties from which the Company operates",
                 "issuer", "ICDR Schedule VI, Part A, item 10(B)(5) (property)",
                 backs=("Our Business",)),
    EvidenceSpec("doc.statutory-dues", "document",
                 "EPF and ESIC challans evidencing the deposit of employee statutory dues",
                 "issuer", "ICDR Reg 245(2)(c); Code on Social Security, 2020",
                 backs=("Our Business",), main={"citation": "Diligence practice; Code on Social Security, 2020"}),
    # ---- items evidenced by the Material Documents list of a real SME filing ----
    EvidenceSpec("cert.chartered-engineer", "certificate",
                 "Chartered Engineer's certificate on installed and production capacity, the "
                 "capacity expansion proposed, the machinery to be installed, and verification of "
                 "the quotations obtained for it",
                 "chartered_engineer", "Companies Act, 2013 s.26(5) and s.2(38) (expert)",
                 backs=("Objects of the Offer", "Our Business"),
                 applies=lambda iss: any(o.get("kind") == "capex"
                                         for o in (iss.objects.get("items") or [])),
                 note="This is the evidence that actually backs a capex object. XD-06 tests the "
                      "disclosure; this is the certificate behind it."),
    EvidenceSpec("cert.due-diligence-sebi", "certificate",
                 "Due diligence certificate addressed to SEBI, with the Form G confirmations",
                 "lead_manager", "ICDR Schedule V, Form A and Form G", stage="rhp",
                 backs=("Other Regulatory and Statutory Disclosures",),
                 main={"citation": "ICDR Reg 25(9)(b); Schedule V, Form C", "title": "Due diligence certificate in Form C, filed with SEBI together with the offer document",
                       "note": "Distinct from the certificate in Form A that goes to SEBI with the draft."},
                 note="Distinct from the exchange-addressed certificate filed with the draft: an "
                      "SME draft goes to the exchange, and SEBI receives the final offer document."),
    EvidenceSpec("doc.site-visit-report", "document",
                 "Site visit report of the issuer, issued by the Lead Manager",
                 "lead_manager", "ICDR Reg 245(2)(d) and 246(3)",
                 backs=("Our Business",), applies=_is_sme),
    EvidenceSpec("doc.in-principle-approval", "document",
                 "In-principle listing approval issued by the Stock Exchange",
                 "exchange", "ICDR Reg 230(1)(a) and 246; exchange listing procedure", stage="post_filing",
                 backs=("Other Regulatory and Statutory Disclosures",),
                 main={"citation": "ICDR Reg 7(1)(a); exchange listing procedure", "note": "Follows the exchange's scrutiny of the draft. It cannot exist at draft stage."},
                 note="Follows the exchange's scrutiny, site visit and promoter interview before "
                      "its Listing Advisory Committee. It cannot exist at draft stage."),
    EvidenceSpec("doc.board-resolution-drhp", "document",
                 "Board resolution approving the draft offer document",
                 "issuer", "ICDR Schedule VI, Part A, item 18(5) (approved by the Board and signed by every director)",
                 backs=("Other Regulatory and Statutory Disclosures",),
                 note="Separate from the resolution authorising the issue itself."),
    EvidenceSpec("doc.audit-committee-kpi", "document",
                 "Audit Committee resolution approving the key performance indicators",
                 "audit_committee", "ICDR Schedule VI, Part A, item 9(K)(3)(b) (KPIs approved by the audit committee)",
                 backs=("Other Financial Information", "Basis for Offer Price"),
                 applies=_has_kpis,
                 note="A resolution of the committee, distinct from the chartered accountant's "
                      "certificate on the same KPIs."),
    EvidenceSpec("doc.annual-reports", "document",
                 "Annual reports of the Company for the three preceding financial years",
                 "issuer", "Companies Act, 2013 s.129; listed as a material document",
                 backs=("Restated Financial Information",)),
    EvidenceSpec("agr.non-compete", "agreement",
                 "Non-compete agreements with group companies and promoter group entities",
                 "issuer", "ICDR Schedule VI, Part A, item 13(G) (common pursuits)",
                 applies=_has_group_companies,
                 backs=("Our Group Companies", "Our Promoters and Promoter Group")),
    EvidenceSpec("agr.syndicate", "agreement",
                 "Syndicate Agreement between the Company, the Lead Manager, the Syndicate Member "
                 "and the Registrar to the Issue",
                 "syndicate", "ICDR Reg 244(6); Schedule VI, Part A, item 18 (material contracts)", stage="rhp",
                 backs=("Material Contracts and Documents for Inspection",),
                 main={"citation": "ICDR Reg 23(6); Schedule VI, Part A, item 18 (material contracts)"},
                 applies=lambda iss: iss.is_book_built),
    EvidenceSpec("consent.company-bankers", "consent",
                 "Consent of the Bankers to the Company to being named in the offer document",
                 "company_banker", "Companies Act, 2013 s.26(5)",
                 backs=("General Information",),
                 note="The Company's own bankers, distinct from the Banker to the Issue."),
    EvidenceSpec("consent.compliance-officer", "consent",
                 "Consent of the Company Secretary and Compliance Officer to being named",
                 "issuer", "Companies Act, 2013 s.26(5)",
                 backs=("General Information",)),
    EvidenceSpec("consent.legal-advisor", "consent",
                 "Consent of the Legal Advisor to the Issue to being named",
                 "legal_counsel", "Companies Act, 2013 s.26(5)",
                 backs=("General Information",)),
    EvidenceSpec("consent.issue-banks", "consent",
                 "Consents of the Public Issue Account Bank, Sponsor Bank, Refund Bank, Syndicate "
                 "Member and Monitoring Agency to act in their respective capacities",
                 "banker", "Companies Act, 2013 s.26(5)", stage="rhp",
                 backs=("General Information",),
                 note="A real filing records these as consents that WILL be obtained and filed with "
                      "the RHP at the RoC — they are not due at draft stage."),
)

BY_ID = {s.id: s for s in CATALOGUE}


# --------------------------------------------------------------------- runtime view

def recorded(iss: Issuer) -> dict[str, dict]:
    """The issuer's recorded evidence, keyed by catalogue id, across all four buckets."""
    ev = iss.d.get("evidence") or {}
    out: dict[str, dict] = {}
    for bucket in ("certificates", "consents", "agreements", "documents"):
        for item in (ev.get(bucket) or []):
            if isinstance(item, dict) and item.get("id"):
                out[item["id"]] = item
    return out


@dataclass
class EvidenceState:
    spec: EvidenceSpec
    status: str                    # not_started | requested | received | not_applicable
    record: dict = field(default_factory=dict)

    @property
    def due_now(self) -> bool:
        """Whether this is owed for the DRAFT filing. Items that fall due with the RHP, or that
        can only exist after the draft is filed, are tracked but not chased."""
        return self.spec.stage == "drhp"

    @property
    def missing_udin(self) -> bool:
        return (self.status == "received" and self.spec.udin_required
                and not str(self.record.get("udin") or "").strip())

    @property
    def missing_date(self) -> bool:
        return self.status == "received" and not str(self.record.get("dateOfIssue") or "").strip()


def assess(iss: Issuer) -> list[EvidenceState]:
    """Catalogue × issuer → the state of every applicable item."""
    rec = recorded(iss)
    out: list[EvidenceState] = []
    for spec in CATALOGUE:
        r = rec.get(spec.id) or {}
        status = r.get("status")
        if status not in STATUSES:
            status = None
        if spec.main and not iss.is_sme:
            spec = replace(spec, **spec.main)
        if not spec.is_applicable(iss):
            # An item the issuer has explicitly marked applicable stays applicable.
            if status in (None, "not_applicable"):
                out.append(EvidenceState(spec, "not_applicable", r))
                continue
        out.append(EvidenceState(spec, status or "not_started", r))
    return out


def summary(iss: Issuer) -> dict:
    states = assess(iss)
    applicable = [s for s in states if s.status != "not_applicable"]
    # Coverage measures what is owed FOR THE DRAFT. Counting a Sponsor Bank consent against a
    # promoter at draft stage would understate readiness for something not yet due.
    due = [s for s in applicable if s.due_now]
    received = [s for s in due if s.status == "received"]
    return {
        "total": len(states),
        "applicable": len(applicable),
        "dueNow": len(due),
        "later": len(applicable) - len(due),
        "received": len(received),
        "requested": len([s for s in due if s.status == "requested"]),
        "outstanding": len([s for s in due if s.status == "not_started"]),
        "pctComplete": round(100.0 * len(received) / len(due), 1) if due else 0.0,
    }


def catalogue_for(iss: Issuer | None = None) -> list[dict]:
    """Serialisable catalogue, with per-issuer applicability and status when an issuer is given."""
    if iss is None:
        return [{"id": s.id, "kind": s.kind, "title": s.title, "party": s.party,
                 "partyLabel": PARTIES.get(s.party, s.party), "citation": s.citation,
                 "backs": list(s.backs), "udinRequired": s.udin_required, "note": s.note,
                 "stage": s.stage, "stageLabel": STAGES.get(s.stage, s.stage), "dueNow": s.stage == "drhp",
                 "applicable": True, "status": "not_started", "record": {}} for s in CATALOGUE]
    out = []
    for st in assess(iss):
        s = st.spec
        out.append({"id": s.id, "kind": s.kind, "title": s.title, "party": s.party,
                    "partyLabel": PARTIES.get(s.party, s.party), "citation": s.citation,
                    "backs": list(s.backs), "udinRequired": s.udin_required, "note": s.note,
                    "applicable": st.status != "not_applicable", "status": st.status,
                    "stage": s.stage, "stageLabel": STAGES.get(s.stage, s.stage),
                    "dueNow": st.due_now, "record": st.record})
    return out
