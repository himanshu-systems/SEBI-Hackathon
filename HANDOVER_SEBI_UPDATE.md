# SEBI 2025 SME Update — Status After Review

**Superseded document.** The original version of this file was a handover from a previous agent
describing a "4-phase upgrade" for the SEBI Board Memorandum of December 2024. That work has now been
audited and largely corrected. **The regulatory position asserted in the original handover was wrong**,
and this file records what was actually true, what was fixed, and what remains.

---

## 1. The central error: a proposal implemented as if it were law

The previous agent changed validation constants to figures from SEBI's **November 2024 consultation
paper** / December 2024 board discussion, citing a "SEBI Board Memorandum (December 2024)" with
section numbers (`§3.2.3`, `§3.2.5`, `§3.2.9`) that do not appear to exist. SEBI **relaxed** several of
those proposals before notifying the amendment in the Official Gazette on **8 March 2025**. The
gazetted text governs.

| Item | Proposal (implemented in error) | Notified March 2025 (now enforced) |
|---|---|---|
| Operating profit (EBITDA) | ₹3 crore in 2 of 3 FYs | **₹1 crore** in 2 of 3 FYs — Reg 229(6) |
| OFS cap per selling shareholder | 20% of holding | **50%** of pre-issue holding — Reg 230(1) |
| GCP cap | 10% of issue size | **15%** or ₹10 crore, whichever lower |
| Converted-entity cooling-off | 2 full FYs | **1 full FY** as a company — Reg 229(4) |
| Promoter-change cooling-off | 2 years | **1 year** (BSE SME / NSE Emerge norm, unchanged) |

The repository's own source-verified research (`docs/SME-IPO-PROCESS-VERIFIED.md`,
`research/00-REGULATORY-RULEBOOK.md`) had already recorded the correct figures and was overwritten.
A standing warning is now at `research/00-REGULATORY-RULEBOOK.md` §A.1 — **cite the gazette, not the
board memo.**

## 2. Other defects found and fixed

- **`EL-10` date arithmetic was off by one year in every case**, producing false REDs against eligible
  issuers. Now computes the first *full* financial year after conversion, including the 1-April
  boundary case.
- **The generator fabricated compliance representations.** A hard-coded paragraph asserted that no
  promoter or promoter-group member was a wilful defaulter / fugitive economic offender / debarred,
  without reading `legal.regulatoryDeclarations` at all — while the validator was simultaneously
  reporting those same fields as `NEEDS_INPUT`. A second paragraph asserted "Our Company confirms
  compliance" with the cooling-off test regardless of whether it was met. Both are now data-driven:
  withheld → `[●]`, true → disclosed, false → the clean statement. The same defect existed in
  pre-existing boilerplate (`prospectus_bp.other_regulatory_disclosures`) and was consolidated.
- **Promoter lock-in was changed from three years to five.** No basis; reverted.
- **`OS-17` and `OS-18` could never fire.** They read `obj["type"]` and `obj["description"]`, but
  object items carry `kind` and `briefDescription` — so both rules always returned GREEN without ever
  running, as did the `has_trigger` branch in the generator. `OS-17` was also mis-stated as a
  prohibition; the actual rule is a **cap: GCP + unidentified acquisitions ≤ 25% of issue size**.
- **Monitoring-agency threshold.** The generator hard-coded ₹200 million (₹20 crore) and overrode the
  issuer's own `monitoringAgencyRequired` input, making the document contradict its data. Reg 262 was
  reduced from ₹100 crore to **₹50 crore** by the 2025 amendment; that value is now a single shared
  constant (`MONITORING_THRESHOLD_MN`) used by both the validator (`OS-18`) and the generator, so they
  cannot disagree. The below-threshold statutory-auditor certificate requirement was added.
- **`EL-09` (face value must be ₹10) was removed.** It rested on a misreading of the *post-issue
  paid-up capital ≤ ₹25 crore* ceiling; no source supports a ₹10-per-share mandate.
- **`EL-08` (₹10 crore minimum issue size) downgraded RED → AMBER.** It is an exchange expectation, not
  a codified ICDR threshold, and is now cited as such.
- **Invented citations removed**, including the EPF/ESIC heading's "Regulation 245 of SEBI ICDR
  Regulations, 2018", which could not be substantiated.
- **`promoterChangeLastTwoYears` reverted to `promoterChangeLastYear`** (the notified norm is one year),
  which also repaired the demo datasets that the rename had silently broken.
- **Schema mass-reformat reverted.** The schema had been rewritten by `json.dump`, escaping every `₹`
  and `—` to `\uXXXX` and reindenting the whole file: 1,747 insertions / 337 deletions for about nine
  real fields. The additions are preserved; the diff is now 36 lines.

## 3. What was kept from the original work

The EPF/ESIC monthly tables, merchant-banker fee disclosure, `EL-12` (convertibles converted before
filing), the promoter-group extension of Reg 228, and the phased release of promoter holding above the
minimum contribution are all sound and remain — with corrected citations.

## 4. Environment (the original §3B is stale)

The default `python` (3.14) already has `fastapi`, `uvicorn`, `docx` and `pydantic` installed. The
original failure was only that the bare `uvicorn` command resolves to an unrelated virtual environment
on `PATH`. Run it as a module instead:

```
cd ipo-setu/backend && python -m uvicorn api:app --port 8000
```

## 5. Document length (the original §3C "350-page illusion")

Measured, not estimated — via `docx2pdf`:

| | Pages | Words |
|---|---|---|
| Before this work | 47 | 9,829 |
| After | **64** | 16,893 |

Added: the restated primary statements in full line-item detail, **32 notes to the restated financial
information**, and a **43-item risk-factor register**, all data-driven via the new
`$defs/financialSchedule` primitive. Every figure was asserted to tie to the summary period data
before being written — the build script fails rather than emit a number that does not reconcile.

**350 pages is not reachable by generation, and chasing it would damage the project.** The remaining
bulk of a real filing is:

1. **Industry Overview (30–60 pp)** — a commissioned market-research report the issuer licenses. It
   cannot be authored; it is quoted with attribution.
2. **Main Provisions of the Articles of Association (20–40 pp)** — the issuer's actual AoA reproduced
   verbatim.
3. **Our Business (30–50 pp)** — customer, product and process detail only the issuer holds.
4. **Litigation** — itemised case by case.

Generating prose to reach a page count would manufacture exactly the unsourced content this project's
numeric-audit guarantee exists to prevent. The correct framing is that the *structures* for the bulky
sections now exist and are data-driven, so a real issuer's data produces a real-length document.

The one genuinely generatable block still missing is the **Offer Procedure** chapter's standard
ASBA/bidding boilerplate (~20–30 pp in real filings, currently ~197 words). That is honest
boilerplate and is the highest-value remaining addition.

## 6. AI narrative

Already fully wired before this work (`api.py` passes the flag; the frontend checkbox defaults on) —
the original §3C was mistaken that it needed enabling. Changes made: per-section token budget raised
4,000 → 8,000, and a third section, **Industry Overview commentary**, added under the same
no-invented-digits guarantee. The commissioned report's own statistics are deliberately kept *outside*
the numeric audit (they are quoted source material, not drafted prose) — otherwise the chapter audits
as FLAGGED and misleads the reviewer into thinking the model fabricated attributed figures.

All three sections audit clean: 0 unsourced figures.

## 7. Frontend

`epfEsicDetails` (month-wise editor with add-a-financial-year, per-row delete, and a scrolling table),
`merchantBankerFees` (with a live components-vs-total tie-check), the promoter-group declarations, and
`allConvertiblesConverted` are all now editable, in a collapsible "SEBI 2025 disclosures" panel in
step 1.

Controls are **tri-state** — "Not answered yet" is representable and is the default. This is the point:
it is what lets a withheld declaration reach the validator as `NEEDS_INPUT` and render as `[●]` in the
document, rather than silently defaulting to "no". Verified end-to-end in a real browser: setting a
declaration back to "Not answered yet" makes the diligence dashboard ask for it by field name.

## 8. Verification performed

- `tests/coldstart_acceptance.py` — PASSED (includes schema validation)
- `demo-meridian.json` — 0 RED, 1 NEEDS_INPUT (pre-existing FCFE gap, unrelated), 58 GREEN
- `pragyawan.json` — 0 RED, 0 NEEDS_INPUT
- All four documents (DRHP + DAP × 2 datasets) generate without error
- `npx tsc --noEmit` and `npx next build` — clean
- Playwright click-through of the new UI — no runtime errors
- Three-way declaration rendering (withheld / true / false) proven by direct test

## 9. The evidence register (added after the audit above)

Research into how a DRHP is actually assembled — from the merchant banker's, the issuer's and the
exchange's side — produced the finding that shaped this work:

> **A draft offer document is not prose. It is an assembly in which every disclosure is expected to
> trace to a certificate, a consent, an executed agreement or a source document.** The exchange
> scrutinises "compliance, accuracy and sufficiency of disclosures" and issues observations; a draft
> whose numbers are unbacked is where those observations come from.

IPO Setu modelled **facts** and **rules** but had no model of **evidence**. `meta.fieldProvenance` was
declared in the schema for exactly this and had **zero references anywhere in the backend** — designed,
never built.

**`ipo_setu/evidence.py`** is now the knowledge layer: a 52-item catalogue of the certificates,
consents, agreements and source documents an SME issue depends on. Each carries the party who must
sign it (an issuer cannot self-certify a WACA), its citation, the chapters it supports, whether a UDIN
is required, and an **applicability predicate** — a WACA certificate is meaningless without an Offer
for Sale, an ESOP certificate without a scheme, a monitoring agreement below the Reg 262 threshold.
Where applicability cannot be determined the item is reported as applicable: silence is not evidence.

Built on it:

- **`EV-01…EV-05`** in a new `EVIDENCE` category. `EV-01` groups outstanding items **by the party who
  has to sign**, because that is how the work is actually chased — one request per professional, not
  one line per item. `EV-02` catches certificates received without a UDIN (a UDIN is what makes them
  verifiable on the ICAI/ICSI portal), `EV-03` undated items, `EV-04` the Schedule V due diligence
  certificate specifically, `EV-05` reports coverage.
- **Chapter 32 (Material Contracts and Documents for Inspection) is now composed from the register**
  instead of a static list, and marks what is still "to be executed prior to filing".
- **A new step 3, "Documents & evidence"** — the document-first intake. Coverage meter, items grouped
  by kind, each row showing the signing party, the citation and the chapters it supports, with
  status/date/UDIN/reference editable inline.
- `POST /api/evidence` and `GET /api/evidence/catalogue`.

On the demo issuer this yields 87.2% coverage with a realistic tail outstanding — the tripartite
NSDL/CDSL agreements, underwriting and banker agreements not yet executed, lender consents and the
PCS search report requested.

**`pragyawan.json` deliberately has no evidence register.** It reproduces a *real* company's filing;
inventing certificate UDINs and dates for it would be precisely the fabrication the rest of this work
removed. Its `EV-01` findings correctly report that the evidence is not on record.

A real bug was caught during browser verification: the diligence dashboard filtered findings through a
**hardcoded category list**, so the entire new rule family rendered nowhere. It now orders known
categories and appends any it does not recognise — a new rule family can never again be silently
invisible.

## 10. Known remaining gaps

- `NSE-02` needs per-year FCFE (`fcfeMn`) in the demo dataset — pre-existing.
- Reg 268(1) **200-allottee** rule and the **3:1 leverage** rule are still unimplemented; both were
  flagged in `docs/SME-IPO-PROCESS-VERIFIED.md` §4(a) before this work.
- The SME filing-route defect in generated text (draft goes to the **exchange**, not SEBI) — see
  `docs/SME-IPO-PROCESS-VERIFIED.md` §4(b). Not addressed here.
- The `XD-*` rules from BSE's published rejection list — still the highest-differentiation work
  available, per that document §5. With the evidence register in place these become the natural next
  layer: the exchange-reviewer simulation ("would this be accepted?").
- The Offer Procedure chapter's standard ASBA/bidding boilerplate (~20–30 pp in real filings,
  currently ~197 words) — honest boilerplate and the largest remaining page-count gain.
- **The exchange's literal in-principle document checklist could not be obtained** — BSE does not
  publish it, and the 52-item catalogue is therefore assembled from the ICAI/ICSI practice literature
  rather than from the exchange's own list. Closing this properly needs a real SME DRHP diffed against
  our output, which is the same evidence gap `docs/SME-IPO-PROCESS-VERIFIED.md` §3 already flags as the
  project's weakest link.
- `TEST_MERIDIAN_DRHP.docx` and `TEST_MERIDIAN_DRHP_V2.docx` in the repo root are untracked build
  artifacts from the previous agent and can be deleted.
