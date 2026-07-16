# IPO Setu — Speaker Script (8–9 minutes)

Natural and confident — talk *to* the judges, don't read. The same notes are embedded per-slide in the .pptx.
**All figures verified** (see `../FACTS.md` for sources).

---

**1 · Cover (0:20)**
"Good morning — we're Himanshu and Tirth, and our project is **IPO Setu**. *Setu* means *bridge* — because
preparing an SME IPO offer document is the most expensive, opaque step before a company reaches the public market.
We built the bridge across it. In nine minutes: the problem, our approach, a live proof on a *real* filing, and
why it's defensible."

**2 · Problem (0:45)**
"Here's the tension. The SME IPO market is *booming* — **243 SME IPOs listed in 2024**, raising around
**₹8,700 crore**, at an average issue size of about **₹36 crore**. Demand is real and growing. But the document that
gates every one of those listings — the offer document — is still assembled by hand, over months, at a cost that
runs into crores. The paperwork hasn't scaled with the market."

**3 · Why it fails (0:45)**
"Why so slow and expensive? Not because the judgment is hard — because the *assembly* is. The document is built by
hand in Word across dozens of versions. Revenue appears in a dozen places and drifts; cross-references break;
exchanges bounce filings back for fixable defects. And the rulebook keeps moving — SEBI's 2025 SME reforms, and the
brand-new 2026 abridged-prospectus mandate. Incumbent templates literally predate the current regime. This is an
assembly problem — and assembly is what software should own."

**4 · Opportunity (0:40)**
"So the opportunity, and the timing is unusually good. The market: more than twenty SME IPOs a month — a large,
repeatable volume of documents. And the regulation: SEBI's 2026 ICDR amendment introduced a standardized
ten-to-fifteen-page **Draft Abridged Prospectus under Regulation 246, effective this March**. A greenfield format no
incumbent template was built for. Software should assemble; the banker should judge."

**5 · Approach (0:45)** — *the heart*
"Our approach in one line: **one canonical data model — validated, drafted, generated, certified.** The promoter
uploads what they have; we extract it into a single Issuer Data Model, where every number is entered once and
rendered everywhere. A regulation-as-code engine validates it *with citations*. An AI layer drafts the narrative
with a hard guarantee of no invented numbers. We generate both documents. And the banker certifies."

**6 · Workflow (0:40)**
"Concretely it's a six-step pipeline: Upload, Extract, Validate, AI Draft, Generate, Review. Every step is
auditable, and because it's one data model, revenue entered once flows to all of them — consistency by
construction, not proofreading."

**7 · Architecture (0:50)**
"Everything hangs off one source of truth — the Issuer Data Model. Why not just ask an LLM to write the whole
document? Because revenue appears in a dozen places; render them from one field and they can *never* disagree. The
rules engine is fully deterministic — no LLM in the loop — so compliance is reproducible and auditable. The AI
touches only narrative prose, under audit. Swap the rulebook and it extends to mainboard or rights issues."

**8 · The Guarantee (0:55)** — *lead with energy*
"This is the slide that matters most to a regulator. An LLM that writes 'we hold a 38% market share' from thin air
is worse than useless. So we make it impossible *by construction*: the model is never allowed to type a digit —
every figure is a token bound to a source field, which we substitute ourselves. Then a deterministic audit re-scans
the finished prose and flags anything that doesn't trace to the data. Green — traced, clickable to source. Red — a
planted fake, caught. We prove it live with an adversarial toggle."

**9 · Built (0:30)** — *fast*
"And this isn't a mock-up. Next.js, FastAPI, python-docx. The AI is provider-agnostic — any model or endpoint, even
a local one, and it runs with no key via a deterministic mock. Around sixty-four cited rules, a thirty-three-chapter
full prospectus, Docker, a Playwright browser test, a schema-validated data model."

**10 · Proof (0:50)** — *the money moment*
"Here's the proof. We took a *real*, live 2026 filing — Pragyawan Technologies — transcribed it into our data model,
and had the tool regenerate it. It matches the original page-for-page. The Basis for Price and the MD&A are
*computed* from the financials, not templated. Verdict: CONDITIONALLY READY, and the audit reported **zero**
unsourced figures. Regenerating a real filing even surfaced two over-strict rules — we fixed them. This works on
real data." *(Cue the live demo here if time — see demo_flow.md.)*

**11 · Business (0:35)**
"The business case: months to days, fifty-to-seventy-percent lower drafting cost. B2B SaaS — a subscription for
merchant banks plus a per-document fee, and a self-serve tier for SMEs. It broadens the SME listing pipeline, which
is SEBI's own goal, and scales by swapping the rulebook."

**12 · Tradeoffs (0:35)**
"Honestly, about our choices: we deliberately do *not* disintermediate — the banker still certifies, preserving the
accountability chain the problem statement protects. We chose deterministic rules over LLM judgment for compliance,
because a regulator needs reproducibility, not a black box. Today we handle text-layer PDFs; OCR is next. And rules
are data, so they update the day a regulation changes."

**13 · Roadmap (0:30)**
"Where it goes: more archetypes, OCR for true zero-typing, sharpening the ruleset against real exchange observation
letters, and — the endgame — pointing the same engine the other way for exchange-side screening. A perfect fit for
the Innovation Sandbox."

**14 · Close (0:25)**
"IPO Setu is the bridge from an SME to a listed company. It prepares the document in an afternoon, it's accurate and
cited so the output doubles as a compliance work-paper, every number is provenance-guaranteed, and it preserves the
banker's certification. First-mover on the 2026 Reg 246 regime, built and working, all on GitHub. Thank you — we'd
love your questions."
