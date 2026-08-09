# IPO Setu — knowledge model and coverage report

**What this is.** An audit of what the system knows against what a complete SME DRHP
requires, and an honest statement of where it falls short. Every number here was
measured from the running code or from the three real SME DRHPs in `OutputExamples/`,
not estimated.

**What this is not.** A restatement of the IPO process. The canonical knowledge base
is the code — the modules below are machine-readable and drive the product. This
document exists so a reader can see the shape of it, and see the holes.

---

## 1. Where the knowledge actually lives

| Module | Holds | Size |
|---|---|---|
| `schemas/issuer-data-model.schema.json` | Every field an issuer supplies, JSON-Schema validated at the API boundary | **381 field paths**, 13 sections |
| `ipo_setu/evidence.py` | Certificates, consents, agreements and documents behind each disclosure | **65 items**, 15 parties, 3 filing stages |
| `ipo_setu/sectors.py` | Licensing regime per industry — what to ask for and who issues it | **18 sectors**, 135 approvals, 101 risk themes, 77 metrics |
| `ipo_setu/assets.py` | Images the document needs, and who owes each | **15 slots**, 4 sources |
| `ipo_setu/validation/rules.py` | Checks, each citing the provision it enforces | **60 rules** → 99 findings on the demo issuer |
| `ipo_setu/docgen/prospectus.py` | The document itself | **36 chapters** in 10 sections |
| `ipo_setu/worklist.py` | Findings turned around to face whoever holds the answer | **12 owners** |

Each layer references the next, so a single fact propagates: a missing Consent to
Operate is a `sectors.py` entry → an unrecorded approval in `SEC-01` → a worklist task
addressed to the Company Secretary → a `[●]` in the approvals chapter of the generated
document.

---

## 2. Format conformance — is the DRHP shaped as SEBI requires?

Tested by extracting the table of contents from all three reference filings and
diffing against ours.

| Filing | Pages | TOC entries | Entries with no counterpart in ours |
|---|---|---|---|
| Sai Primus | 480 | 43 | 0 |
| Shree Krishna | 432 | 10 (partial TOC) | 0 |
| RFL | 491 | 43 | 0 |

**Chapter coverage is complete.** The three items initially flagged were section
headers whose dot-leaders defeated the parser — *Group Companies*, *Other Regulatory
and Statutory Disclosures*, *Main Provisions of the Articles of Association* — all
present in our TOC.

One real difference: the reference filings number *Financial Information* as Section V
where we place it at Section VI. Schedule VI prescribes the **content** of each part,
not a fixed roman numeral, and the three filings do not agree with each other either.
Not a defect, but worth knowing before a reviewer asks.

**Structural fidelity of the generated document** is verified continuously:
`tests/preview_matches_docx.py` asserts the on-screen preview and the `.docx` agree on
**3,326 strings in document order**. They share the chapter functions, so they cannot
drift.

---

## 3. Coverage by area

Measured by probing the schema, evidence catalogue, rules and generator for each of
the variations in the brief. `yes` means the concept is modelled somewhere.

### Well covered

Restated financials · financial indebtedness · contingent liabilities · accounting
ratios · working capital · cash flow · segment reporting · auditor qualifications ·
directors · KMP · senior management · board committees · related-party transactions ·
remuneration · other directorships · DIN and disqualification · family relationships ·
criminal and tax proceedings · material civil litigation · government approvals ·
environmental clearance · factory and labour licences · IP · property and title ·
subsidiaries · group companies · joint ventures · ESOP · bonus · preferential
allotment · convertibles · buy-back · share split · OFS selling shareholders ·
pre-IPO placement.

### Newly closed in this pass

**Sector licensing**, which was the largest hole: 12 of 14 industries in the brief had
no model at all. `sectors.py` now covers manufacturing, food, pharma, healthcare, NBFC,
real estate, mining, chemicals, SaaS, renewable, logistics, export/import, education,
telecom/media, defence, brokerage, insurance intermediation and agriculture — each with
its approvals, the issuing authority, the statute behind it, typical validity, the
chapters it backs, sector risk themes and the operating metrics that sector's chapter
is expected to carry.

Two rules apply it. `SEC-01` reads the business description, decides which regimes
apply, and lists what has not been recorded. `SEC-02` checks the risk factors against
the themes filings in that sector normally address.

Detection deliberately ignores who the company *sells to*. A precision-machining shop
"catering primarily to the automotive, agricultural equipment and industrial machinery
industries" is not an agricultural business and must not be asked for a seed licence.
Export status is read from the export figures rather than from prose, because it is a
fact rather than a description.

### Still open — genuine gaps

| Gap | Why it matters | Difficulty |
|---|---|---|
| **Warrant / debenture / NCD corporate actions have no structured terms** | `corporateActions.kind` now accepts `warrant`/`debenture`/`ncd` (renders as a note, same as bonus/split/rights/preferential always did) but there is no dedicated field for conversion terms, coupon or ISIN the way `shareCapitalHistory` structures an allotment | Low — follow the `shareCapitalHistory` pattern |
| **Lock-in schedule as data** | Present in the generator and rules as prose, absent as a structured table. Reg 236–238 lock-in is per-tranche with different expiry dates | Low |
| **Merger / demerger / slump sale** | Any scheme under s.230–232 changes the financial presentation and needs its own disclosure. Not modelled at all | Medium — touches restated financials |
| **Holding company and international operations** | Subsidiaries are modelled; a holding company above the issuer, and branches outside India, are not | Low |
| **Foreign shareholding and FDI compliance** | FC-GPR/FC-TRS filings, sectoral caps, and the Press Note 3 restriction on land-bordering countries. Referenced in the generator, absent from the schema | Medium |
| **Directors' interest and shareholding** | Schedule VI requires the interest of each director in the issuer, in property, and in any contract. Partially generated, not structured | Low |
| **Statutory/regulatory actions distinct from litigation** | SEBI, RBI, ROC and tribunal actions against the issuer, its promoters and its directors are a separate disclosure class from civil suits | Medium |
| **Material creditors and MSME dues** | The materiality threshold is board-determined and the MSME split must be stated. In evidence and rules, not in the schema | Low |
| **Capitalisation statement, deferred tax, changes in accounting policy** | Generated from financials but not separately modelled, so they cannot be validated | Medium |
| **Insurance cover as a register** | Referenced in evidence but has no policy-level fields — insurer, policy number, sum insured, expiry | Low |
| **`legal.governmentApprovals` id-matching is partial** | Fixed the field-name bug (`SEC-01` was reading `legal.approvals`, a key nothing else writes to) and added `sectors.classify_registration_number()`, which credits an approval from its registration number's own statutory shape (GSTIN/PAN/TAN/EPF) — verified against the Norspin record, 19→16 missing. The schema now also carries an optional `id` for a promoter to tag explicitly. What's still open: no UI surfaces that `id` field for tagging, and approvals whose format isn't one of the four recognised (Factory licence, Consents to Establish/Operate, Fire NOC, Trade licence, …) still can't be credited automatically | Low — a picker in the review workspace |

---

## 4. Field-level depth

The brief asks for field level, not document level. Where the model reaches it:

- **Approvals** — `sectors.FIELDS_BY_KIND` defines 12 fields every licence row must
  carry (number, authority, issue date, validity, holder, premises, renewal date,
  status, conditions, breaches, document reference), plus capacity and product fields
  for consents and licences specifically.
- **Evidence** — each of the 65 items carries party, citation, what it backs, whether a
  UDIN is required, and which filing stage it falls due at.
- **Assets** — each of the 15 image slots carries kind, chapter, source, owner, whether
  it is required, expected count derived from the record, and what real filings carry.
- **Financials** — 66 field paths across three restated periods.

Where it does not yet: the sub-fields inside a licence are specified but not yet
schema-enforced, so a licence row with no expiry date is accepted and only caught in
prose. That is the highest-value next increment.

---

## 5. Hidden due-diligence artefacts

The brief asks for what never appears in the DRHP but is collected on the way. Current
position:

**Modelled** — the evidence register (65 items with request/receipt status), the
worklist (tasks by owner, with source document and plain-language ask), the review
workspace (section-by-section approval, due-diligence checklist, audit trail of who
approved what and when, persisted per CIN).

**Not modelled** — management representation letters, auditor and merchant-banker
working papers, lawyer notes, vendor/customer/bank confirmations, site-visit and plant
inspection reports, internal questionnaires, the observation and clarification trackers
that run between the exchange and the banker, and the data-room index itself.

These are real omissions. The review workspace is the natural home for the trackers;
the evidence register is the natural home for the confirmations.

---

## 6. Assumptions

1. **Notified law only.** Thresholds follow the gazette of 8 March 2025. Proposals from
   the November 2024 consultation paper that were not notified are deliberately not
   enforced — filing against a proposal is worse than filing against nothing.
2. **State-administered regimes are named generically.** "State Pollution Control
   Board" rather than a specific board, because the right one depends on where the
   plant is, which the issuer supplies.
3. **The registry is not legal advice** and does not replace the legal due diligence
   the merchant banker's counsel performs. It is a prompt list with citations.
4. **Sector detection is a heuristic over prose.** It errs toward matching more
   regimes rather than fewer: over-asking is recoverable, silently omitting a required
   licence from a filing is not.
5. **Three filings is a small sample.** Chapter weights, image counts and annexure
   counts are measured from them and may not generalise.

---

## 7. Blind spots

- **No filing has been made using this.** Structural fidelity is not regulatory
  approval, and nothing here has survived an actual exchange review.
- **Exchange observation letters were not available.** The XD-* rules encode published
  BSE guidance on common defects; the actual observation letters issued to these three
  issuers are not public, so the most direct evidence of what reviewers catch is absent.
- **No mainboard comparison.** Everything is calibrated to SME Chapter IX.
- **Industry report content is out of scope by design.** The largest single block of a
  real filing — 26 to 66 chart exhibits in the Industry Overview — arrives with a
  commissioned report. The system asks for it and will not synthesise it.
- **Sub-field validation is specified but not enforced**, as noted in §4.

---

## 8. Estimated completeness

Stated per layer, because a single percentage would hide where the weakness is.

| Layer | Estimate | Basis |
|---|---|---|
| Chapter structure | **~95%** | 0 unmatched TOC entries across three filings |
| Generator fidelity to its own model | **100%** | 3,326/3,326 strings agree with the `.docx` |
| Validation rules | **~70%** | 60 rules; the gaps in §3 are unchecked |
| Evidence register | **~85%** | 65 items derived from what the three filings annexe (39–41 each) |
| Sector licensing | **~75%** | 18 sectors; long-tail industries and state variations absent |
| Field-level depth | **~60%** | Approvals specified but not schema-enforced; several areas document-level only |
| Due-diligence artefacts | **~40%** | Evidence and worklist modelled; working papers and trackers not |
| Issuer-supplied substance | **~25%** | Real filings run 227–264k words; the gap is the industry report, the verbatim AoA and ~110 filing-length risk factors |

**Weighted overall: roughly 65–70%** of what a filing-ready IPO operating system needs,
with the remaining third concentrated in field-level enforcement and due-diligence
workflow rather than in document structure.

---

## 9. Next increments, in value order

1. Schema-enforce the licence sub-fields already specified in `FIELDS_BY_KIND` — turns
   135 approvals from prompts into validated data.
2. Capital-history events as structured allotment rows (rights, private placement,
   warrants, debentures, pledges), feeding the Capital Structure tables.
3. Lock-in as a per-tranche table with computed expiry dates.
4. Statutory and regulatory actions as a disclosure class separate from litigation.
5. Observation and clarification trackers in the review workspace.
6. Scheme of arrangement (merger, demerger, slump sale) and its effect on the restated
   presentation.
