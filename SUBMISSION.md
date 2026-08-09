# IPO Setu — Hackathon Submission

**SEBI Securities Market TechSprint @ GFF 2026 · Problem Statement 4 — “Simplifying IPO Offer Document Preparation for SMEs”**

---

## Project Title

**IPO Setu — AI-Assisted SME IPO Offer Document Studio**
*(the bridge from an SME to a listed company)*

## Team Members

- Himanshu Chavda
- Tirth Nandha
- Dhrupal Nandha

## GitHub Repository

https://github.com/himanshu-systems/SEBI-Hackathon

---

## Brief Description of the Idea

India listed **243 SME IPOs in 2024** (~₹8,700 crore raised, average issue ~₹36 crore — over 20 a month), yet every one of those offer documents is still assembled by hand, over **months of drafting**, at issue costs running from ~₹50 lakh to several crore. IPO Setu inverts this: the promoter uploads the records they already have (audited financials, MOA, shareholder register), and the system returns a **disclosure-ready draft offer document** — the newly-mandated Draft Abridged Prospectus (Reg 246) and the full Draft Red Herring Prospectus (ICDR Schedule VI) — formatted exactly like a live exchange filing. A regulation-as-code engine validates every rule with citations, and a provenance layer guarantees **zero AI-invented numbers**. The merchant banker still reviews and certifies. The tool doesn't disintermediate — it removes the manual assembly, consistency and completeness burden that is the real bottleneck.

## Proposed Solution

A guided, auditable document-engineering pipeline, delivered as an **eight-step wizard**: **Issuer → Worklist → Financials → Documents → Diligence → AI Draft → Generate → Review.**

1. **Upload, don't type** — the promoter uploads existing documents; an LLM extraction layer pulls the text layer and populates a canonical Issuer Data Model (versioned JSON, single source of truth — revenue entered once, rendered everywhere). A sector-licensing registry (18 industries, 135 approvals) tells the promoter which licences their filing needs, and an image asset register tracks who owes each of the 15 figures/photos a filing carries.
2. **Regulation as code** — a deterministic rules engine runs 59 citation-backed checks (ICDR Chapter IX eligibility, BSE/NSE criteria, offer-structure legality, sector licensing, ~40 arithmetic ties, completeness) on a RED/AMBER/GREEN diligence dashboard, each flag naming its regulation.
3. **Zero-hallucinated-numbers AI** — narrative sections (Business, Risk Factors) are drafted where every figure is a token bound to a source field; a deterministic numeric audit flags anything the model invents — demonstrated live via an “adversarial test” toggle.
4. **Generation with guarantees** — outputs the DAP and the full 36-chapter DRHP, with a *computed* Basis for Offer Price and MD&A derived from the restated financials (not templated); `[●]` for price-dependent values, exactly as in real filings. A live preview renders the same chapter functions as the `.docx`, so what you review on screen is provably what gets generated.
5. **Intermediary in the loop** — a merchant-banker reviewer workspace: chapter-wise sign-off, an ICDR Schedule V due-diligence checklist, an immutable audit trail, and a certification gate.

Validated on a fictional NSE Emerge issuer *and* end-to-end against a real, live BSE SME filing — Norspin International Limited (504-page filed DRHP). The generated structure matches exactly (36 chapters against the filing's 33, same Schedule VI order); every spot-checked figure lands correctly; the mandatory Draft Abridged Prospectus reaches 92% word-parity with the filed version. The full DRHP is a computed, validated skeleton — ~7% of the filed document by word count — because the tool generates structure, figures and audited narrative, not the hundreds of pages of legal prose and commissioned industry-report content a real filing carries. Detail: `norspin-drhp-test/README.md`.

## Business Model / Commercial Potential

- **Primary customer:** merchant banks / lead managers who prepare offer documents across many SME IPOs, and SME promoters directly.
- **Revenue model:** B2B SaaS — annual subscription (seats) for merchant-banking firms + a per-document generation fee; a self-serve tier for SMEs to produce a hand-off-ready first draft for their lead manager.
- **Market:** 243 SME IPOs listed in 2024 across BSE SME + NSE Emerge (~₹8,700 crore raised, >20/month) — a large, repeatable, growing volume of documents. Issue costs run from ~₹50 lakh to several crore (merchant-banker fees alone ~₹25–30 lakh). IPO Setu targets a **50–70% reduction** in early-stage drafting cost and time — capturing a fraction of that spend per issue is a strong unit economic.
- **Why now / moat:** first tool native to the March-2026 Draft Abridged Prospectus regime (Reg 246); rules-as-data keep it current to the week without code changes; the accuracy/provenance guarantee is built for a regulator's bar.
- **Scalability:** swap the rulebook to extend to mainboard IPOs, rights issues (same DAP mandate) and migration filings; and — a natural fit for the SEBI Innovation Sandbox — the same engine that helps issuers draft can help exchanges screen incoming drafts.

## Technology Stack Details

- **Frontend:** Next.js 16 (React 18, TypeScript) — 8-step intake wizard, RED/AMBER/GREEN diligence dashboard, provenance-highlighted AI drafts, live document preview, reviewer workspace.
- **Backend:** Python + FastAPI; `python-docx` (filing-grade DOCX generation); `pypdf` (PDF text extraction); `jsonschema` (Issuer Data Model validation); `qrcode`.
- **AI layer:** provider-agnostic LLM client — Anthropic Claude / Google Gemini / OpenAI, **or any OpenAI-compatible endpoint** (OpenRouter, Together, Groq, local Ollama/LM Studio/vLLM) — with structured JSON-schema output and a deterministic keyless mock so it runs offline. Includes the zero-hallucinated-numbers narrative engine (fact-token substitution) + numeric-audit guardrail.
- **Compliance engine:** rules-as-data validation registry (59 citation-backed rules across 18 sectors), crash-safe, RED/AMBER/GREEN + JSON/HTML reports.
- **Reviewer workspace:** JSON-persisted review sessions, ICDR Schedule V due-diligence checklist, immutable audit trail, certification gate.
- **DevOps / quality:** Docker Compose (one-command run), Playwright end-to-end browser tests, JSON-Schema-validated data model.

## Process Flow / Architecture

```
             Issuer Data Model  (one JSON — entered once, rendered everywhere)
                              │
  Upload ─► Extract ─► Validate ─► AI Draft ─► Generate ─► Review
 (PDF/docs) (LLM +    (rules-as-  (narrative  (DAP + full  (Schedule V
            provenance) data,     + numeric   DRHP, computed checklist +
                        RAG dash)  audit)      Basis-for-Price audit trail
                                               & MD&A)        + certify gate)
                              │
                    FastAPI orchestrates ── Next.js wizard (browser)
```

One canonical Issuer Data Model is the single source of truth. Extraction populates it; the rules engine validates it; the document generators render the DAP and the 36-chapter DRHP from it; the AI narrative layer drafts prose under a numeric-audit guarantee; and the reviewer workspace governs sign-off — the whole thing exposed via FastAPI and driven by the Next.js frontend.

## Run It

```bash
# Docker (one command)
docker compose up --build            # → http://localhost:3471

# or manually — see GETTING-STARTED.md
```

Idea deck (PPT/PDF): uploaded separately in the submission portal.
