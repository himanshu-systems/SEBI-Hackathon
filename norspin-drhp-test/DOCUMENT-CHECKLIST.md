# Every document a real SME DRHP needs — and how to test IPO Setu against it

This is the checklist behind the Norspin test: every report, certificate, consent, agreement
and source document that a real SME company and its merchant banker assemble to file a DRHP,
cross-referenced against what IPO Setu actually reads, tracks, or deliberately leaves alone.
Nothing here is invented — every item is pulled straight from the code that runs the app
(`ipo_setu/evidence.py`, `ipo_setu/sectors.py`), not re-typed by hand, so this document cannot
drift out of sync with what the app does.

**Two different things happen to a document in this app, and they should not be confused:**

1. **Upload it and the app reads it.** Six categories go through an LLM extractor
   (`ipo_setu/ai/extract.py`) that turns PDF/text into structured fields with provenance and
   rule-based tie-checks. This is what `/documents` in the running app does.
2. **Track it as a checklist item.** The other ~59 items — certificates, consents and
   agreements that by their nature require a named professional's signature and (for most
   certificates) an ICAI/ICSI UDIN — are not parsed by an LLM. They are tracked in the evidence
   register (`ipo_setu/evidence.py`) and the reviewer workspace as a status: not started →
   requested → received. Auto-extracting a chartered accountant's certificate would be
   meaningless; what matters is whether it exists, who issued it, and whether its UDIN is
   recorded.

---

## Part 1 — Upload these and watch the app read them

`norspin-drhp-test/uploads/` has one reconstructed source document per extractable category,
built from Norspin's own record (`norspin_issuer.json`) and, where available, the real filed
DRHP. Every file opens with a line stating plainly that it is an internal working document
assembled for the offer-document data room, not a statutory certificate — the same convention
the two original files in this set (`Norspin-Company-Particulars.pdf`,
`Norspin-Restated-Financials-Extract.pdf`) already used. **None of these carry a signature,
a UDIN, or a digital certificate** — they are data, formatted the way a real source document
would present it, for the extraction pipeline to read.

| # | File | Upload as | Endpoint | What it should produce |
|---|---|---|---|---|
| 1 | `Norspin-Company-Particulars.pdf` | Certificate of Incorporation / MOA | `POST /api/extract/identity` | Legal name, CIN, incorporation date, registered office, compliance officer |
| 2 | `Norspin-Restated-Financials-Extract.pdf` | Restated or audited financial statements | `POST /api/extract/financials` | 4 periods × revenue, PAT, net worth, borrowings, cash flows |
| 3 | `Norspin-Shareholding-Register-Extract.pdf` | Register of members / share transfer history | `POST /api/extract/capital` | 8 holders classified promoter / promoter group / public, summing to 1,00,72,581 shares |
| 4 | `Norspin-Board-KMP-Extract.pdf` | MGT-7 annual return / DIR-12 / board resolution | `POST /api/extract/people` | 5 directors with DIN + designation, 2 KMP |
| 5 | `Norspin-Objects-Board-Resolution-Extract.pdf` | Board resolution / project report | `POST /api/extract/objects` | 5 objects (2 capex, working capital, debt repayment, GCP) totalling ₹5,200 lakh |
| 6 | `Norspin-Legal-Diligence-Extract.pdf` | Legal due-diligence report / litigation schedule / licence file | `POST /api/extract/legal` | 3 litigation matters (2 quantified tax, 1 unquantified criminal) + 8 government approvals |

**How to test it:** run `docker compose up --build`, open `/documents`, pick the matching
kind from the dropdown for each file, and drop it in. Each upload shows what the model read,
its provenance (`live` model name, or the honest "rate-limited / no key" message the
extraction pipeline now surfaces — see the `Read by` line under each result), and the
rule-based tie-checks (register sums to shares outstanding, litigation matters quantified,
objects have a stated purpose). Compare the extracted JSON against the corresponding section
of `norspin_issuer.json` — they should agree, because these six files were built from it.

**Verified before writing this down:** every one of the six PDFs above passes through
`ipo_setu.ai.pdf.extract_text()` cleanly (no encoding gaps) and `ipo_setu.ai.extract.run()`
end-to-end with no schema errors, checked directly against the running code. What has *not*
been verified here is live-model comprehension — that needs your API key, which is exactly
what uploading them through `/documents` will exercise.

---

## Part 2 — The 65-item evidence register (tracked, not parsed)

The full catalogue, grouped as the app groups it. `party` is who is allowed to issue it — the
issuer cannot self-certify a WACA or a peer-review certificate. `UDIN` marks certificates that
carry an ICAI/ICSI Unique Document Identification Number; a received certificate with no UDIN
recorded is flagged by the app as incomplete, not just "done." `stage` distinguishes what a
draft filing actually owes today (`drhp`) from what genuinely only arises with the RHP filed
at the RoC (`rhp`) or after the exchange has scrutinised the draft (`post_filing`) — telling a
day-one promoter they're missing a Sponsor Bank consent is misinformation, not diligence.

In `norspin_issuer.json` all 65 are recorded `status: "received"` — this record was built to
be a complete, filing-ready fixture, not a simulation of what a first-time promoter actually
has on day one. (For that experiment, see `docs/PS4-GAP-AUDIT.md`, which starts from a company
with nothing.)

### Certificates (32)

| id | title | party | citation | UDIN | stage |
|---|---|---|---|---|---|
| `cert.chartered-engineer` | Chartered Engineer's certificate on installed and production capacity, the capacity expansion proposed, the machinery to be installed, and verification of the quotations obtained for it | Independent Chartered Engineer | Companies Act, 2013 s.26(5) and s.2(38) (expert) | | drhp |
| `cert.basis-offer-price` | Certificate on the Basis for Offer Price, including the accounting ratios | Independent CA (peer-reviewed) | ICDR Schedule VI (Basis for Offer Price) | yes | drhp |
| `cert.bonus-split` | Certificate on bonus issues and share splits | Independent CA (peer-reviewed) | ICDR Schedule VI (Capital Structure) | yes | drhp |
| `cert.financial-kpi` | Certificate on the financial KPIs used in MD&A and Our Business, with the agreed-upon procedure applied | Independent CA (peer-reviewed) | ICDR (KPI disclosure) | yes | drhp |
| `cert.group-companies` | Certificate on the identification of group companies | Independent CA (peer-reviewed) | ICDR Reg 2(1)(t); Schedule VI | yes | drhp |
| `cert.insurance` | Certificate on insurance cover maintained | Independent CA (peer-reviewed) | ICDR Schedule VI (Our Business) | yes | drhp |
| `cert.issue-expenses` | Certificate on the estimated issue expenses | Independent CA (peer-reviewed) | ICDR Schedule VI (Objects of the Offer) | yes | drhp |
| `cert.operational-kpi` | Certificate on the operational KPIs used in MD&A and Our Business | Independent CA (peer-reviewed) | ICDR (KPI disclosure) | yes | drhp |
| `cert.promoter-contribution` | Certificate on minimum promoters' contribution and lock-in | Independent CA (peer-reviewed) | ICDR Reg 236 & 238 | yes | drhp |
| `cert.share-capital-buildup` | Certificate on the build-up of share capital since incorporation | Independent CA (peer-reviewed) | ICDR Schedule VI (Capital Structure) | yes | drhp |
| `cert.source-deployment` | Certificate on the source and deployment of funds as at the cut-off date | Independent CA (peer-reviewed) | ICDR Schedule VI (Objects of the Offer) | yes | drhp |
| `cert.waca` | Certificate on weighted average cost of acquisition of shares — 1 year, 3 years, and 10 days prior to filing | Independent CA (peer-reviewed) | ICDR (WACA disclosure) | yes | drhp |
| `cert.working-capital` | Certificate on the working capital requirement and its basis | Independent CA (peer-reviewed) | ICDR Schedule VI (Objects of the Offer) | yes | drhp |
| `cert.due-diligence` | Due diligence certificate in the Schedule V format, filed with the draft offer document | Lead Manager / BRLM | ICDR Schedule V; Reg 246(3) | | drhp |
| `cert.due-diligence-sebi` | Due diligence certificate addressed to SEBI, with the Form G confirmations | Lead Manager / BRLM | ICDR Schedule V, Form A and Form G | | rhp |
| `cert.approvals` | Certificate on government and other statutory approvals held and applied for | Practising CS | ICDR Schedule VI (Government and Other Approvals) | | drhp |
| `cert.corporate-governance` | Certificate on the composition of the Board and its committees | Practising CS | SEBI LODR; Companies Act, 2013 | yes | drhp |
| `cert.eligibility` | Certificate of eligibility to make the offer under Chapter IX of the ICDR Regulations | Practising CS | ICDR Reg 229 & 230 | yes | drhp |
| `cert.esop` | Certificate that the ESOP/ESPS scheme complies with the SEBI regulations | Practising CS | SEBI (SBEB & SE) Regulations | yes | drhp |
| `cert.independent-director-eligibility` | Certificate on the eligibility of the independent directors, including IICA databank registration | Practising CS | Companies Act, 2013 s.150; LODR | yes | drhp |
| `cert.litigation` | Certificate on outstanding litigation, applying the board-approved materiality policy | Practising CS | ICDR Schedule VI (Litigation) | | drhp |
| `cert.search-report` | Search report on the charges registered against the Company | Practising CS | Companies Act, 2013 (Registration of Charges) | | drhp |
| `cert.accounting-policy-changes` | Certificate on changes in accounting policies during the periods presented | Statutory Auditor (peer-reviewed) | ICAI Guidance Note on Reports in Company Prospectuses | yes | drhp |
| `cert.dividend` | Certificate on dividends declared during the periods presented | Statutory Auditor (peer-reviewed) | ICDR Schedule VI (Dividend Policy) | yes | drhp |
| `cert.indebtedness` | Certificate on financial indebtedness as at the agreed cut-off date | Statutory Auditor (peer-reviewed) | ICDR Schedule VI (Financial Indebtedness) | yes | drhp |
| `cert.msme-creditors` | Certificate on outstanding dues to micro/small enterprises and other material creditors | Statutory Auditor (peer-reviewed) | ICDR Schedule VI; MSMED Act | yes | drhp |
| `cert.no-material-developments` | Certificate that there have been no material developments since the last audited financials | Statutory Auditor (peer-reviewed) | ICDR Schedule VI | yes | drhp |
| `cert.peer-review` | Peer review certificate of the statutory auditor, valid at the date of filing | Statutory Auditor (peer-reviewed) | ICAI Peer Review Board; ICDR Schedule VI | | drhp |
| `cert.related-party` | Certificate on related-party transactions | Statutory Auditor (peer-reviewed) | Ind AS 24; ICDR Schedule VI | yes | drhp |
| `cert.restated-examination` | Examination report on the restated financial information | Statutory Auditor (peer-reviewed) | ICDR Schedule VI; ICAI Guidance Note | | drhp |
| `cert.subsidiary-financials` | Certificate on the restated financial information of subsidiaries used for consolidation | Statutory Auditor (peer-reviewed) | ICDR Schedule VI | yes | drhp |
| `cert.tax-benefits` | Statement of special tax benefits available to the Company and its shareholders | Statutory Auditor (peer-reviewed) | ICDR Schedule VI | yes | drhp |

### Consents (9)

| id | title | party | citation | stage |
|---|---|---|---|---|
| `consent.issue-banks` | Consents of the Public Issue Account Bank, Sponsor Bank, Refund Bank, Syndicate Member and Monitoring Agency | Banker to the Issue | Companies Act, 2013 s.26(5) | rhp |
| `consent.company-bankers` | Consent of the Bankers to the Company to being named | Bankers to the Company | Companies Act, 2013 s.26(5) | drhp |
| `consent.compliance-officer` | Consent of the Company Secretary and Compliance Officer to being named | Issuer | Companies Act, 2013 s.26(5) | drhp |
| `consent.directors-promoters` | Consents of directors, promoters, promoter group and KMPs to being named | Issuer | Companies Act, 2013 s.26; ICDR Schedule VI | drhp |
| `consent.intermediaries` | Consents of the Lead Manager, Registrar, Bankers, Market Maker and Underwriters | Lead Manager / BRLM | Companies Act, 2013 s.26(5) | drhp |
| `consent.legal-advisor` | Consent of the Legal Advisor to the Issue to being named | Legal Counsel | Companies Act, 2013 s.26(5) | drhp |
| `consent.auditor` | Consent of the statutory auditor to being named and to the inclusion of the examination report | Statutory Auditor | Companies Act, 2013 s.26(5) | drhp |
| `consent.industry-expert` | Consent of the industry report agency to reproduce extracts and be named | Third party | ICDR Schedule VI (Industry Overview) | drhp |
| `consent.lenders` | Lender consents / NOCs for the offer and the resulting change in capital structure | Third party | Loan documentation; ICDR Schedule VI | drhp |

### Agreements (10)

| id | title | party | citation | stage |
|---|---|---|---|---|
| `agr.banker` | Banker to the Issue Agreement | Banker to the Issue | ICDR Schedule VI (Material Contracts) | rhp |
| `agr.tripartite-cdsl` | Tripartite Agreement among CDSL, the Company and the Registrar | Depository | Depositories Act, 1996; ICDR Reg 230 | drhp |
| `agr.tripartite-nsdl` | Tripartite Agreement among NSDL, the Company and the Registrar | Depository | Depositories Act, 1996; ICDR Reg 230 | drhp |
| `agr.non-compete` | Non-compete agreements with group companies and promoter group entities | Issuer | ICDR Schedule VI (Our Group Companies) | drhp |
| `agr.issue` | Issue Agreement between the Company and the Lead Manager | Lead Manager / BRLM | ICDR Schedule VI (Material Contracts) | drhp |
| `agr.market-making` | Market Making Agreement (SME) | Lead Manager / BRLM | ICDR Reg 261 | rhp |
| `agr.monitoring` | Monitoring Agency Agreement | Lead Manager / BRLM | ICDR Reg 262 | rhp |
| `agr.underwriting` | Underwriting Agreement (100% underwriting for SME offers) | Lead Manager / BRLM | ICDR Reg 260 | rhp |
| `agr.registrar` | Registrar Agreement | Registrar to the Issue | ICDR Schedule VI (Material Contracts) | drhp |
| `agr.syndicate` | Syndicate Agreement | Syndicate Member | ICDR Schedule VI (Material Contracts) | rhp |

### Source documents (14)

| id | title | party | citation | stage |
|---|---|---|---|---|
| `doc.audit-committee-kpi` | Audit Committee resolution approving the KPIs | Audit Committee | ICDR (KPI disclosure) | drhp |
| `doc.in-principle-approval` | In-principle listing approval issued by the Stock Exchange | Stock Exchange | ICDR Reg 246; exchange listing procedure | post_filing |
| `doc.annual-reports` | Annual reports for the three preceding financial years | Issuer | Companies Act, 2013 s.129 | drhp |
| `doc.audited-financials` | Audited financial statements for the periods presented | Issuer | Companies Act, 2013 s.129 | drhp |
| `doc.board-resolution` | Board resolution approving the offer and constituting the IPO Committee | Issuer | Companies Act, 2013 s.179 | drhp |
| `doc.board-resolution-drhp` | Board resolution approving the draft offer document | Issuer | Companies Act, 2013 s.179 | drhp |
| `doc.coi` | Certificate of Incorporation, and any fresh certificate on name change/conversion | Issuer | Companies Act, 2013 | drhp |
| `doc.moa-aoa` | Certified copies of the Memorandum and Articles of Association, as amended | Issuer | Companies Act, 2013 s.26 | drhp |
| `doc.property-title` | Title/lease deeds for the properties from which the Company operates | Issuer | ICDR Schedule VI (Our Business — Properties) | drhp |
| `doc.shareholder-register` | Register of members and the share transfer history | Issuer | Companies Act, 2013 s.88 | drhp |
| `doc.shareholder-resolution` | Special resolution of shareholders approving the offer u/s 62(1)(c) | Issuer | Companies Act, 2013 s.62(1)(c) | drhp |
| `doc.statutory-dues` | EPF and ESIC challans evidencing deposit of employee statutory dues | Issuer | EPF Act, 1952; ESI Act, 1948 | drhp |
| `doc.site-visit-report` | Site visit report of the issuer, issued by the Lead Manager | Lead Manager / BRLM | Exchange due diligence | drhp |
| `doc.industry-report` | The commissioned industry report relied on in the Industry Overview | Third party | ICDR Schedule VI (Industry Overview) | drhp |

---

## Part 3 — Sector-specific approvals (what Norspin needs *because it's a garment manufacturer*)

`ipo_setu/sectors.py` runs a second, orthogonal registry: not "what every offer document
needs" but "what this specific business needs, because of what it makes." Running the actual
detector (`sectors.detect`) against `norspin_issuer.json` today returns:

> **Manufacturing and engineering · Software, SaaS and IT services · Logistics and transport ·
> Export and import**

Two of those four are real. Norspin designs, manufactures (via job workers) and exports
apparel — Manufacturing and Export/Import both apply. **SaaS and Logistics are false
positives**, and a known one: the detector matches on prose, and Norspin's business overview
mentions "e-commerce marketplaces" (→ SaaS keyword hit) and its own finished-goods "warehouse"
(→ Logistics keyword hit) without either being what the company actually does. This is the
same failure mode already recorded in this project's own notes — a precision-machining
company's raw-material customers reading as agriculture, a company's own warehouse reading as
a logistics business. Treat only the Manufacturing and Export/Import approvals below as
operative for Norspin; the SaaS/Logistics approvals the detector also returns are noise.

### Manufacturing and engineering — universal + factory approvals

Norspin operates its own manufacturing and finishing unit at Pace City 2, Gurugram
(`business.facilities`), so the full factory-operator set applies, not just the universal
baseline.

| id | title | authority | mandatory | **in Norspin's `governmentApprovals`?** |
|---|---|---|---|---|
| `gst` | GST registration | GSTN / State Commercial Taxes | yes | ✅ recorded |
| `pan` | Permanent Account Number | Income Tax Department | yes | ✅ recorded |
| `tan` | Tax Deduction Account Number | Income Tax Department | yes | ❌ **gap** |
| `shops` | Shops and Establishments registration | State Labour Dept. / Municipal authority | yes | ❌ **gap** |
| `epf` | EPF registration | EPFO | yes | ✅ recorded |
| `esic` | ESIC registration | ESIC | yes | ❌ **gap** |
| `pt` | Professional Tax registration | State Commercial Taxes | yes | ❌ **gap** |
| `trade` | Trade licence | Municipal Corporation | yes | ❌ **gap** |
| `fire` | Fire safety NOC | State Fire Services | yes | ❌ **gap** |
| `factory.licence` | Factory licence | State Factory Inspectorate | yes | ❌ **gap** |
| `pcb.cte` | Consent to Establish | State Pollution Control Board | yes | ❌ **gap** |
| `pcb.cto` | Consent to Operate | State Pollution Control Board | yes | ❌ **gap** |
| `bis` | BIS / ISI certification | Bureau of Indian Standards | no | not recorded (optional) |
| `hazwaste`, `boiler`, `legalmetrology`, `electricity` | — | — | no | not recorded (optional) |

### Export and import

Norspin's own record confirms genuine export activity — "international trade relationships
across the United Arab Emirates, China, Russia, Indonesia, Malaysia and South Africa"
(`business.geographies.narrative`).

| id | title | authority | mandatory | **in Norspin's `governmentApprovals`?** |
|---|---|---|---|---|
| `iec` | Importer Exporter Code | DGFT | yes | ✅ recorded |
| `adcode` | AD Code registration at each port | AD Bank + Customs | yes | ❌ **gap** |
| `rcmc` | RCMC from the Export Promotion Council (AEPC, for apparel) | relevant EPC | yes | ❌ **gap** |
| `epcg`, `lut` | — | DGFT / GST | no | not recorded (optional) |

**Reading this honestly:** eleven mandatory, sector-specific approvals that a garment
manufacturer/exporter needs are not itemised in Norspin's 8-entry `governmentApprovals` array,
even though the record is otherwise built to be "complete." This is the by-title cross-check
above — reading each recorded approval's title against the sector catalogue by hand, the way a
reviewer would.

`SEC-01` (`ipo_setu/validation/rules.py`) is *supposed* to catch exactly this and does run —
it reported 19 approvals missing, a superset of the 11 above, because it currently cannot
credit *any* recorded approval: checking while writing this table found it was reading
`legal.approvals`, a key nothing else in the codebase ever writes to (the schema, the
extractor and every other rule use `legal.governmentApprovals`). Fixed the field name; the
deeper reason it still can't match a recorded approval to a catalogue entry is that
`governmentApprovals` items carry a free-text title ("Goods and Services Tax registration"),
not the short id (`gst`) the catalogue is keyed on, and there is no reliable way to bridge
that without either a schema field or a fuzzy-match heuristic that risks the opposite failure
— silently crediting an approval that was never actually recorded. Logged as a genuine gap in
`docs/KNOWLEDGE-MODEL.md` rather than guessed at with a text-matching hack. Until it's closed,
treat `SEC-01`'s finding as "the sector was identified, and here is everything it might need,"
not as "here is what's actually missing" — for that, this table's by-title check is more
trustworthy than the rule itself, which is the opposite of how it should be.

---

## Part 4 — What a real filing needs that this app deliberately does not touch

Not a gap to close, a boundary this app draws on purpose (see `docs/KNOWLEDGE-MODEL.md` §5, §7
for the full reasoning):

- **The commissioned Industry Overview report** — the largest single content block in a real
  SME DRHP (15–40+ chart exhibits). The app asks the issuer to supply it and will not
  synthesise industry statistics.
- **Auditor and merchant-banker working papers** behind each certificate — the certificate
  itself is tracked (Part 2); the file that produced it is the professional's own record.
- **Site-visit and plant-inspection reports**, beyond the one line-item already in the
  register (`doc.site-visit-report`) — the report's *existence* is tracked; its content is
  the Lead Manager's.
- **Observation and clarification trackers** between the exchange and the banker — arise only
  after the draft is filed, so they cannot exist at this stage by definition.
- **The verbatim Articles of Association and ~110 filing-length risk factors** — the app
  drafts risk-factor *archetypes* under the numeric-audit guarantee; a real filing's risk
  section runs to tens of thousands of words of legal prose no LLM should be trusted to invent
  wholesale, and this app doesn't try.

---

## How to reproduce this checklist

Everything in Parts 2 and 3 was generated by running the actual registries, not transcribed
by hand:

```bash
cd ipo-setu/backend
python -c "from ipo_setu import evidence as ev; print(len(ev.CATALOGUE))"          # 65
python -c "
import json, sys
from ipo_setu.model import Issuer
from ipo_setu import sectors as SEC
iss = Issuer(json.load(open('../../norspin-drhp-test/norspin_issuer.json', encoding='utf-8')))
print([x.label for x in SEC.detect(iss)])
print(len(SEC.required_approvals(iss)))
"
```
