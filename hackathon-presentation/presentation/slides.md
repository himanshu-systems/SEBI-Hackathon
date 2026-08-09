# IPO Setu — Slide Deck Specification

**Deliverable:** `../IPO-Setu.pptx` (14 slides, 16:9). Speaker notes are embedded in each slide.
**Duration:** 8–10 minutes. **Design:** white background, blue accent (#1B4DB1), large fonts, one
message per slide, ≤5 bullets / ≤8 words, diagrams over paragraphs. **Focus:** the *approach* to
solving the problem.

Story flow: Problem → Why it fails → Opportunity → Approach → Workflow → Architecture → AI pipeline →
Technical → Demo/Proof → Business → Tradeoffs → Roadmap → Conclusion.

---

## Slide 1 — Title
- **Purpose:** Frame who we are and what this is, in one breath.
- **Key message:** IPO Setu is the bridge from an SME to a listed company.
- **On slide:** "IPO Setu" · "AI-Assisted SME IPO Offer Document Studio" · tagline · SEBI TechSprint 2026 / PS4 · Himanshu Chavda, Tirth Nandha.
- **Visual:** blue left accent bar, big wordmark, generous whitespace.
- **Transition:** "So what problem are we actually solving?"

## Slide 2 — The Problem
- **Purpose:** Set the tension — demand is booming, the paperwork isn't.
- **Key message:** The market is booming; the offer-document process hasn't scaled.
- **Metric tiles (verified):** 243 SME IPOs in 2024 · ~₹8,700 cr raised · avg issue ~₹36 cr.
- **Bullets:** months of manual drafting · costs run into crores before a first draft · numbers drift, exchanges return filings.
- **Transition:** "Why is it so slow and expensive?"

## Slide 3 — Why It Fails
- **Purpose:** Reframe the cost as an assembly problem, not a judgment problem.
- **Key message:** The bottleneck is assembly, consistency and completeness — a software problem.
- **Bullets:** dozens of Word versions, numbers drift · exchanges return filings for fixable defects · framework changed 3× in 18 months · incumbent templates predate the 2026 regime.
- **Transition:** "If it's a software problem, software should do it."

## Slide 4 — The Opportunity
- **Purpose:** Show the wedge and the (verified) timing.
- **Key message:** A repeatable market meets a brand-new mandate.
- **Two panels:** *Repeatable volume* — 20+ SME IPOs/month, 50–70% drafting-cost cut · *Greenfield regulation* — **Reg 246 Draft Abridged Prospectus, standardized 10–15 pp, effective 21 Mar 2026**, no incumbent template built for it.
- **Transition:** "Here's our approach."

## Slide 5 — Our Approach
- **Purpose:** State the method in one line (this is the heart of the pitch).
- **Key message:** One data model → checked, drafted, generated, certified.
- **Bullets:** upload → one Issuer Data Model · regulation-as-code validation (cited) · AI drafts prose with zero invented numbers · DAP + full DRHP, banker certifies.
- **Transition:** "Concretely, that's an eight-step wizard."

## Slide 6 — System Workflow (diagram)
- **Purpose:** Show the product as a guided, auditable flow.
- **Key message:** Eight auditable steps; one number entered once flows to all.
- **Diagram:** Issuer → Worklist → Financials → Documents → Diligence → AI Draft → Generate → Review (chevrons).
- **Transition:** "Everything hangs off one thing."

## Slide 7 — Architecture (diagram)
- **Purpose:** Explain *why* the design guarantees correctness — not just boxes.
- **Key message:** One source of truth = consistency by construction.
- **Diagram:** central Issuer Data Model; satellites Extraction / Validation / Generation / Review; FastAPI + Next.js bar.
- **Why (speaker):** data model over "LLM writes the doc" → revenue rendered from one field can't disagree; deterministic rules → reproducible/auditable; AI touches prose only.
- **Transition:** "The part a regulator cares about most:"

## Slide 8 — The Guarantee (AI pipeline)
- **Purpose:** Prove the accuracy claim is structural, not aspirational.
- **Key message:** Zero hallucinated numbers — by construction.
- **Visual:** green "TRACED TO SOURCE" card (real figure + source path) vs red "UNSOURCED — FLAGGED" card (planted fake).
- **Bullets:** model may never type a digit · figure = token bound to source · numeric audit flags invented numbers · proven live via adversarial test.
- **Transition:** "And this isn't a mock-up."

## Slide 9 — Built, Not Mocked
- **Purpose:** Establish technical credibility.
- **Key message:** A working system, end-to-end.
- **Bullets:** Next.js · FastAPI · python-docx · provider-agnostic AI (any model/endpoint) · 60 cited rules across 18 sectors, 36-chapter DRHP · Docker, Playwright e2e, JSON-schema model.
- **Transition:** "Here's the proof on real data."

## Slide 10 — Proof / Demo
- **Purpose:** Show it works on a real filing, not a toy.
- **Key message:** Tested end-to-end against a real, live BSE SME filing.
- **Bullets:** Norspin International Limited (504-page filed DRHP) · structure matches exactly — 36 generated chapters vs. the filing's 33 · every spot-checked figure correct · Draft Abridged Prospectus at 92% word-parity · full DRHP: a computed, audited skeleton, ~7% by word-volume — the numbers and structure are real, the legal prose is the banker's to add.
- **Visual:** stat card (36 chapters · 92% DAP word-parity · 0 unsourced figures).
- **Transition:** "What's the business case?"

## Slide 11 — Business Impact
- **Purpose:** Show commercial potential + mission fit.
- **Key message:** Months → days; 50–70% lower drafting cost.
- **Bullets:** B2B SaaS (banks + self-serve SME) · subscription + per-document · broadens the SME pipeline (SEBI's goal) · scales to mainboard/rights/exchange screening.
- **Transition:** "Let me be honest about our choices."

## Slide 12 — Honest Tradeoffs
- **Purpose:** Pre-empt the critical questions; show maturity.
- **Key message:** Deliberate, defensible choices.
- **Bullets:** we accelerate, banker still certifies · deterministic rules over opaque LLM judgment · text-layer PDFs today, OCR next · rules-as-data update without redeploy.
- **Transition:** "Where does this go?"

## Slide 13 — Roadmap
- **Purpose:** Show ambition and a credible path.
- **Key message:** From SME IPOs to a filing operating system.
- **Bullets:** more archetypes (fixed-price, mainboard) · OCR + deeper auto-extraction · sharpen rules vs exchange observation letters · exchange-side screening (SEBI Sandbox).
- **Transition:** "To close."

## Slide 14 — The Ask / Conclusion
- **Purpose:** Land the memorable close and the repo.
- **Key message:** IPO Setu — the bridge from SME to listed.
- **Bullets:** prepares the document, preserves certification · accurate, cited, provenance-guaranteed · first-mover on the March-2026 regime.
- **On slide:** github.com/himanshu-systems/SEBI-Hackathon · team names.

---

## Judge-mode self-score (target ≥ 8/10 each)

| Slide | Clarity | Innovation | Tech Depth | Business | Presentation |
|---|---|---|---|---|---|
| 2 Problem | 9 | 7 | 6 | 9 | 9 |
| 5 Approach | 9 | 9 | 8 | 8 | 9 |
| 7 Architecture | 8 | 8 | 9 | 7 | 9 |
| 8 Guarantee | 10 | 10 | 9 | 8 | 10 |
| 10 Proof | 9 | 9 | 9 | 8 | 9 |

Strongest slides: **8 (the guarantee)** and **10 (real-filing proof)** — lead the demo from these.
Weakest risk: slide 9 can read as a feature list — deliver it in <30s and move to proof.
