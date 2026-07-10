# SME IPO Offer-Document Generator — System Architecture

> Working thesis: an IPO offer document is ~70% deterministic (prescribed tables, legends, boilerplate),
> ~25% patterned narrative (business/risk/industry prose — company-specific but structurally formulaic),
> ~5% judgment (materiality calls) that must stay with the merchant banker. The system automates the 95%
> and gives the intermediary a professional-grade review surface for the 5% — exactly what SEBI's problem
> statement asks: reduce early-stage dependence on intermediaries while preserving their certification role.

## 1. Product pillars (the pitch)

1. **Upload, don't type** — promoters upload what they already have (audited financials, MOA/COI,
   GST certificate, shareholder register, board resolutions); AI extraction auto-fills the issuer data model.
   A plain-language wizard (Hindi/English tooltips) covers the rest. No capital-markets jargon at intake.
2. **One number, entered once** — a canonical Issuer Data Model (JSON schema). Revenue appears in §1(c),
   §6, §7, §8 of the DAP and a dozen chapters of the full prospectus — all rendered from one field.
   Consistency by construction, not by proofreading.
3. **Compliance engine with citations** — deterministic rule engine (not LLM) validating eligibility
   (ICDR Ch. IX + exchange criteria), completeness (every Schedule VI slot), and cross-document
   consistency (EPS = PAT/WANS, shareholding sums to 100%, segment totals = revenue). Every flag carries
   the regulation/circular citation. RED/AMBER/GREEN diligence dashboard.
4. **Zero hallucinated numbers** — LLM drafts narrative only; a post-generation numeric audit verifies
   every number in the output exists in the data model (or is a derived value with a shown formula).
   Provenance layer: click any sentence → see the source field / rule / template that produced it.
5. **Intermediary-in-the-loop** — merchant banker workspace: section-wise review states, tracked edits,
   comment threads, due-diligence checklist mapped to SEBI Schedule V certificate items, immutable audit
   trail. Export DOCX for counsel. The tool prepares; the banker certifies.
6. **Exchange-ready output** — Draft Prospectus / DRHP (full Schedule VI structure) + Draft Abridged
   Prospectus (the 10–13 page format matching real 2026 filings, per docs/FORMAT-BLUEPRINT.md), DOCX + PDF
   with live QR code.

## 2. Pipeline

```
[Uploads]──AI extraction──┐
[Wizard]──plain-language──┤→ Issuer Data Model (JSON) → Validation Engine → Diligence Dashboard
[APIs: MCA/GST*]──────────┘            │                      (RED/AMBER/GREEN + citations)
                                       ▼
                        Document Generator
                        ├─ deterministic: structure, tables, legends, footnotes (template engine)
                        ├─ LLM narrative: business overview, strengths/strategies, industry summary,
                        │   risk-factor drafting from facts, promoter bios (from CV data)
                        └─ numeric audit + provenance annotation
                                       ▼
                 Draft Prospectus (full) + Draft Abridged Prospectus (DAP)
                                       ▼
                 Reviewer Workspace (merchant banker) → certify → filing-ready package
```
*API integrations can be mocked for the demo; architecture shows the slot.

## 3. Components

### 3.1 Intake
- **Wizard**: ~10 modules mirroring the data groups in FORMAT-BLUEPRINT.md §"GENERATOR IMPLICATIONS".
  Each question in promoter language ("How much money do you want to raise, and what will you spend it
  on?") mapped to regulatory fields. Progressive disclosure; save/resume; completeness meter.
- **Extractors**: financial statements (P&L/BS/CF → 3-year restated-format tables), MOA/COI (name, CIN,
  objects, registered office), shareholder register (cap table + WACA computation from transaction
  history), litigation register template. Extraction = Claude with structured output + rule-based
  post-validation (totals must tie).

### 3.2 Issuer Data Model
- Versioned JSON document per issuer; JSON-Schema validated; every field has: value, source
  (upload/wizard/derived), confidence, reviewer-approval state.
- Derived-field layer (EPS, NAV, RoNW, EBITDA, margins, WACA per period, D/E) computed with visible
  formulas — matches the exact definitions in the sample DAP footnotes (Reg 2(1)(hh) net worth, Ind AS 33 EPS).

### 3.3 Validation Engine (rules as data, each rule = {id, check, citation, severity, message})
- **Eligibility**: post-issue capital bounds, operating-profit track record, OFS caps, promoter
  contribution & lock-in feasibility, GCP cap, prohibited objects (promoter-loan repayment),
  debarment/wilful-defaulter declarations, exchange-specific criteria (BSE SME vs NSE Emerge). ← thresholds
  finalized from research/01, 05, 06.
- **Completeness**: every DAP slot + every Schedule VI chapter has required inputs; missing → RED with
  "what to provide and who typically provides it (CA / CS / lawyer)".
- **Consistency**: ~40 cross-checks (arithmetic ties, period alignment, name consistency, footnote
  obligations e.g. every WACA table needs a CA certificate reference).
- **Red-flag advisories**: negative cash flows, auditor qualifications, high customer concentration →
  auto-suggest corresponding mandatory risk factors.

### 3.4 Generator
- Templates: the DAP template (from FORMAT-BLUEPRINT.md) + full Draft Prospectus chapter templates
  (Schedule VI order, from research/02). Variant axes: platform (BSE SME / NSE Emerge), mechanism
  (fixed price → Lead Manager/Offer Price wording; book-built → BRLM/price-band wording), FI/OFS/both,
  consolidated/standalone.
- LLM narrative calls are section-scoped with the relevant data-model slice injected; style guide =
  legal-formal first-person-plural, sourced claims only, consequence-clause risk phrasing.
- Rendering: DOCX (docx library) styled to match samples (compact serif, dense tables, footnote blocks);
  PDF via headless conversion; QR code generated to hosted document URL.

### 3.5 Reviewer Workspace
- Role-based: Promoter (edit inputs), Merchant Banker (review/approve/annotate), read-only (auditor/counsel).
- Per-section states: Draft → Reviewed → Approved; blocking issues from validation engine must be
  cleared or waived-with-reason before "filing-ready" status. Full audit log (who/what/when) — mirrors
  the accountability SEBI expects of the certifying intermediary.

## 4. Tech stack (proposed — confirm with user)
- **Frontend**: Next.js + React + Tailwind; dashboard-style UI.
- **Backend**: Next.js API routes or FastAPI; SQLite/Postgres for issuer records; file storage local/S3.
- **AI**: Claude API (claude-fable-5 / claude-sonnet-5) for extraction + narrative; strict structured output.
- **Docs**: `docx` (JS) or `python-docx`; QR via `qrcode`; PDF via Chromium print or LibreOffice headless.
- Demo-ready seed: the three sample companies + one fictional SME ("demo issuer") with full data.

## 5. Build phases
1. **P0 — Data model + DAP generator** (the visible wow: JSON in → 12-page DAP out, side-by-side
   comparable with the real Pragyawan/REIL/SWARA filings).
2. **P1 — Validation engine + diligence dashboard** (the regulatory-credibility wow).
3. **P2 — Intake wizard + document extraction** (the accessibility wow).
4. **P3 — Full Draft Prospectus skeleton generation** (coverage of "all material disclosure requirements").
5. **P4 — Reviewer workspace + provenance viewer** (the "preserve intermediary role" requirement).
6. **P5 — Polish: bilingual tooltips, demo script, pitch deck.**

## 6. Open items pending research/user
- Exact current thresholds for all Ch. IX rules (research/01,05,06) → rule engine constants.
- Whether SME DAP differs formally from mainboard DAP (research/03) → template variant.
- Hackathon deliverable format & judging criteria (research/08) → phase prioritization.
- User's stack preference, team composition, deadline.
