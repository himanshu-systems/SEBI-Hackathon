# TechSprint Application Package — Track: Simplifying IPO Offer Document Preparation for SMEs

> Copy-paste blocks sized for typical Hack2Skill form fields. Long and short variants provided.
> Submit at hack2skill.com/event/sebi-hackathon **before July 12, 2026**.

---

## Solution name

**IPO Setu** — the bridge from SME to listed company.
*(Alternate if a plainer name is preferred: "DraftReady — SME Offer Document Studio")*

## One-line pitch (≤140 chars)

AI-assisted platform that turns an SME's own records into a disclosure-ready draft offer document — in days, not months — with every rule checked and every number traceable.

## Elevator pitch (~100 words)

An SME IPO offer document takes 4–6 months and crores in intermediary fees before a promoter sees a first draft. IPO Setu inverts this: the promoter uploads what they already have — audited financials, MOA, shareholder register — answers a plain-language wizard, and receives a substantially complete Draft Prospectus plus the newly mandated Draft Abridged Prospectus (Reg 246, March 2026), formatted exactly like live exchange filings. A regulation-as-code engine validates eligibility and completeness against SEBI ICDR Chapter IX with citations; a provenance layer guarantees no AI-invented numbers; and a built-in reviewer workspace keeps the merchant banker's certification role intact — exactly as the problem statement requires.

## Problem understanding (~250 words)

Preparing an SME IPO offer document is the single most expensive, opaque step between a growing SME and the public market. A typical BSE SME / NSE Emerge listing consumes 4–6 months of drafting, with total issue expenses frequently ₹1.5–2.5 crore — disproportionate to issues that average ₹30–60 crore. The draft offer document (Draft Prospectus for fixed-price issues, DRHP for book-built) must satisfy SEBI ICDR Schedule VI disclosures, Chapter IX eligibility (Reg 228–270), Companies Act 2013 ss. 26–35, SCRR Rule 19(2)(b), and exchange-specific checklists — a framework that has changed materially three times in 18 months: the March 2025 SME reforms (₹1-crore operating-profit test, OFS caps, 15% GCP ceiling, ban on repaying promoter loans from proceeds), NSE's FCFE eligibility criterion (revised again in April 2026), and the March 2026 ICDR Amendment that now requires a standardized 10–15 page **Draft Abridged Prospectus** to be filed alongside every SME draft offer document.

Promoters, running lean teams with no capital-markets exposure, cannot navigate this alone — so they depend on intermediaries from day zero, and the intermediaries themselves assemble documents manually in Word across dozens of contributor versions, where numbers drift, cross-references break, and exchanges return filings for fixable defects. The bottleneck is not judgment — it is assembly, consistency, and completeness. That is precisely what software should do, leaving judgment and certification to the merchant banker.

## Proposed solution (~350 words)

IPO Setu is a guided, auditable document-engineering pipeline:

**1. Upload, don't type.** The promoter uploads documents they already possess — audited financial statements, Certificate of Incorporation/MOA, shareholder register, GST registration, board resolutions. An LLM extraction layer (Claude, structured-output mode) populates a canonical Issuer Data Model; a plain-language wizard (English/Hindi tooltips) fills the gaps. No capital-markets jargon at intake.

**2. One number, entered once.** The Issuer Data Model (versioned JSON, ~10 data groups: identity, offer, financial periods, cap table, people, objects, litigation, industry) is the single source of truth. Revenue appears in a dozen places across the offer document — all rendered from one field. Consistency by construction, not proofreading.

**3. Regulation as code.** A deterministic rules engine (no LLM in the loop) validates: eligibility (ICDR Ch. IX + BSE SME / NSE Emerge criteria, incl. the 2025 operating-profit test and NSE's revised FCFE), offer-structure legality (OFS ≤20%, GCP ≤15%/₹10 cr, prohibited objects), completeness (every Schedule VI slot), and ~40 arithmetic cross-checks (EPS = PAT/weighted shares; shareholding sums to 100%). Every flag carries its regulation citation on a RED/AMBER/GREEN diligence dashboard.

**4. Generation with guarantees.** A template engine produces the full Draft Prospectus (Schedule VI structure) and the **Draft Abridged Prospectus in the exact standardized format mandated from March 21, 2026** — reverse-engineered from live 2026 filings down to typography. LLM drafts narrative sections (business overview, risk factors from data archetypes); a post-generation numeric audit rejects any number not present in the data model, and a provenance layer lets a reviewer click any sentence to see its source field, rule, or template.

**5. Intermediary in the loop, by design.** A merchant-banker workspace provides section-wise review states, tracked edits, a due-diligence checklist mapped to ICDR Schedule V certificates, and an immutable audit trail. The tool prepares; the banker certifies — preserving the role SEBI's problem statement explicitly protects.

Output: filing-ready DOCX + PDF (with live QR code), plus a gap report the SME can hand its lead manager on day one.

## What makes it different / innovation

1. **First tool native to the March-2026 Draft Abridged Prospectus regime** — the format is 3.5 months old; incumbents' Word templates predate it.
2. **Zero-hallucinated-numbers guarantee** — numeric audit + sentence-level provenance, built for a regulator's accuracy bar, not a demo's.
3. **Citation-backed validation** — every check names its regulation (ICDR Reg 229(6), Reg 230(1)…), so output doubles as a compliance work-paper.
4. **Current to the week** — rules engine encodes March 2025 SME reforms and NSE's April 2026 FCFE revision as data, updateable without code changes.
5. **Intermediary-preserving workflow** — not a disintermediation play; an acceleration layer under the existing accountability chain.

## Feasibility & current progress

This is not a slide deck — a working end-to-end system already runs. Built and verified: (1) a **Draft Abridged Prospectus generator** (Reg 246 standardized format, reverse-engineered from three live 2026 filings down to typography); (2) a **full Draft Red Herring Prospectus generator** — SEBI ICDR Schedule VI, ten statutory sections / 33 chapters, with a *computed* Basis for Offer Price and Management's Discussion & Analysis derived from the restated financials (not templated); (3) a **regulation-as-code validation engine** (~64 citation-backed checks across eligibility, offer-structure legality, ~40 arithmetic ties and completeness, on a RED/AMBER/GREEN dashboard); (4) the **zero-hallucinated-numbers AI layer** — narrative drafting where every figure is a token bound to a source field, plus a deterministic numeric audit that flags anything invented (provider-agnostic across Anthropic/Gemini/OpenAI, with a keyless mock); (5) a **merchant-banker reviewer workspace** — chapter sign-off, the ICDR Schedule V due-diligence checklist, an immutable audit trail and a certification gate; and (6) a **Next.js intake wizard** tying it together (upload → extract → validate → AI draft → generate → review). The full flow is verified end-to-end in a headless browser with zero runtime errors, on a fictional NSE Emerge issuer that is arithmetically consistent to the rupee. Remaining runway to the September finals is depth: more issuer archetypes (fixed-price, mainboard, consolidated), OCR for scanned uploads, and sharpening the ruleset against real exchange observation letters.

## Tech stack

Next.js/React (wizard, diligence dashboard, reviewer workspace) · Python FastAPI (rules engine, document assembly) · Claude API (structured extraction, narrative drafting under numeric-audit guardrails) · python-docx + QR generation (filing-grade DOCX/PDF) · JSON-Schema-validated issuer data model · rules-as-data compliance engine.

## Impact & scalability

- Cuts early-stage drafting from months to days; targets 50–70% reduction in pre-filing preparation cost.
- Broadens the SME listing pipeline — SEBI's stated desired outcome — by making the first draft accessible to promoters directly.
- Scales beyond SME IPOs by swapping rulebooks: mainboard IPOs, rights issues (which got the same DAP mandate in 2026), migration filings, and eventually exchange-side automated screening of incoming drafts.
- Natural fit for the SEBI Innovation Sandbox: the same engine that helps issuers draft can help exchanges scrutinize.

## Team

Solo entry — **Karan** (full-stack + AI engineer; builder of AI document-automation systems). Contact: karan@usevelo.ai.

## Ask (if the form has a "support needed" field)

Access to anonymized exchange observation letters / defect statistics on returned SME drafts (to sharpen the validation ruleset), and SEBI Innovation Sandbox mentorship on the certification workflow.
