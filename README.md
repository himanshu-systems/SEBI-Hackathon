# IPO Setu — SME IPO offer documents, re-engineered

> **SEBI Securities Market TechSprint @ GFF 2026 · Problem Statement 4 — “Simplifying IPO Offer Document Preparation for SMEs”**

India listed **243 SME IPOs in 2024** — ~₹8,700 crore raised, average issue ~₹36 crore, more than 20 a
month. Yet every one of those offer documents is still assembled by hand, over **months of drafting**,
at issue costs running from ~₹50 lakh to several crore. **IPO Setu** inverts that: the promoter brings
the records they already have, and the system returns a **disclosure-ready draft offer document** —
formatted like a live exchange filing, validated against SEBI ICDR Chapter IX with citations, and
guaranteed free of AI-invented numbers. The merchant banker still reviews and certifies. The tool
accelerates; it does not disintermediate.
*(Every figure is sourced in [`hackathon-presentation/FACTS.md`](hackathon-presentation/FACTS.md).)*

*Setu* (सेतु) means **bridge** — the bridge from an SME to a listed company.


---

## What it does

From a single **Issuer Data Model** (versioned JSON), IPO Setu produces two filing-format documents
and the compliance apparatus around them:

| Capability | Detail |
|---|---|
| **Draft Abridged Prospectus** | The standardized salient-features summary mandated from March 2026 (ICDR Reg 246) — reverse-engineered from three live 2026 filings down to typography. |
| **Full Draft (Red Herring) Prospectus** | SEBI ICDR **Schedule VI** — 10 statutory sections, **36 chapters**, with a *computed* Basis for Offer Price and Management's Discussion & Analysis derived from the restated financials (not templated). |
| **Regulation-as-code validation** | 60 citation-backed checks — eligibility (ICDR Ch. IX + BSE/NSE criteria), offer-structure legality, sector licensing (18 sectors, 135 approvals), ~40 arithmetic ties, completeness — on a RED / AMBER / GREEN diligence dashboard. |
| **Zero-hallucinated-numbers AI** | Narrative drafting where every figure is a token bound to a source field; a deterministic **numeric audit** flags anything the model invents. Provider-agnostic (Anthropic / Gemini / OpenAI), with a keyless mock so the demo always runs. |
| **Merchant-banker reviewer workspace** | Chapter-by-chapter sign-off, the ICDR **Schedule V** due-diligence checklist, an immutable audit trail, and a certification gate. |
| **Intake wizard** | An 8-step Next.js flow that ties it together: **Issuer → Worklist → Financials → Documents → Diligence → AI Draft → Generate → Review**. |

The whole flow is verified end-to-end in a headless browser with zero runtime errors, on a fictional
NSE Emerge issuer (*Meridian Precision Components*) that is arithmetically consistent to the rupee.

---

## Why it wins

- **First-mover on the March-2026 regime.** The Draft Abridged Prospectus (Reg 246) format is months
  old; incumbents' Word templates predate it.
- **Zero-hallucinated-numbers guarantee.** The model may not type a digit — every figure is substituted
  from a source field, and the audit catches anything that slips through. Built for a regulator's
  accuracy bar, not a demo's.
- **Citation-backed validation.** Every check names its regulation, so the output doubles as a
  compliance work-paper.
- **Computed, not templated.** Basis for Offer Price (weighted-average EPS & RoNW, NAV, peer table) and
  MD&A (period-over-period analysis) are derived from the restated financials.
- **Intermediary-preserving.** An acceleration layer under the existing accountability chain SEBI's
  problem statement explicitly protects.

---

## Architecture

```
                 Issuer Data Model  (schemas/issuer-data-model.schema.json)
                          │  one number, entered once → rendered everywhere
   ┌──────────────────────┼───────────────────────────────────────────────┐
   │                      │                                                │
 Extraction          Validation                 Generation            Review
 (ai/extract, pdf)   (validation/engine,        (docgen/dap,          (review/workspace)
  ↳ any LLM or         rules → RAG dashboard)     docgen/prospectus)    ↳ Schedule V checklist
    keyless mock                                  ↳ AI narrative           + audit trail + gate
                                                    (ai/narrative +
                                                     ai/numeric_audit)
   └──────────────────────┴─────────────── FastAPI (api.py) ──────────────┘
                                                   │
                                        Next.js wizard (frontend/)
```

---

## Quickstart

> New to the project? See **[GETTING-STARTED.md](GETTING-STARTED.md)** for a step-by-step setup guide
> (prerequisites, both terminals, troubleshooting).

### With Docker (one command)

```bash
docker compose up --build       # then open http://localhost:3471  (API at :8471/docs)
```

### Manually (Python 3.10+ and Node 18+)

```bash
# Backend  (Python 3.10+)
cd ipo-setu/backend
pip install python-docx qrcode jsonschema fastapi uvicorn pypdf docx2pdf  # docx2pdf needs MS Word (optional, for PDF)
uvicorn api:app --port 8471

# Frontend  (Node 18+)
cd ipo-setu/frontend
npm install
npm run dev            # http://localhost:3471
```

Optional — for the *live* AI (the demo works without it): export any one of `ANTHROPIC_API_KEY`,
`GEMINI_API_KEY` / `GOOGLE_API_KEY`, or `OPENAI_API_KEY`.

Generate the documents from the CLI:

```bash
cd ipo-setu/backend
python generate.py            data/demo-meridian.json         # Draft Abridged Prospectus  → out/*-DAP.docx
python generate_prospectus.py data/demo-meridian.json --ai    # Full DRHP (AI narrative)   → out/*-DRHP.docx
python validate.py            data/demo-meridian.json          # Verdict + HTML dashboard
```

A **6-minute demo walkthrough** is in [`ipo-setu/DEMO.md`](ipo-setu/DEMO.md).

---

## Repository structure

```
.
├── ipo-setu/
│   ├── backend/                 # Python — generators, validation, AI, review, FastAPI
│   │   ├── ipo_setu/
│   │   │   ├── model.py          # Issuer accessor: schema validation, derived metrics, formats
│   │   │   ├── boilerplate.py    # DAP legends (book-built/fixed, SME/mainboard, ±OFS)
│   │   │   ├── docgen/           # dap.py · prospectus.py · prospectus_bp.py · docx_helpers.py
│   │   │   ├── ai/               # llm · extract · pdf · narrative · numeric_audit
│   │   │   ├── validation/       # engine · rules · report (RED/AMBER/GREEN)
│   │   │   └── review/           # workspace: sign-off, Schedule V checklist, audit trail, gate
│   │   ├── api.py · generate.py · generate_prospectus.py · validate.py
│   │   └── data/demo-meridian.json
│   ├── frontend/                # Next.js intake wizard (8 steps) + Playwright e2e.js
│   └── DEMO.md
├── SUBMISSION.md                # hackathon submission summary (title, team, solution, stack)
├── docs/                        # FORMAT-BLUEPRINT.md · ARCHITECTURE.md
├── research/                    # 00-REGULATORY-RULEBOOK.md · 07-companies-act-scrr.md
├── schemas/                     # issuer-data-model.schema.json
└── norspin-drhp-test/           # real BSE SME filing (Norspin Intl.) regenerated end-to-end, diffed
```

The typography/boilerplate research also cross-checked three live 2026 **mainboard** filings (Pragyawan,
REIL, SWARA) — the format research is in `docs/FORMAT-BLUEPRINT.md`. `norspin-drhp-test/` is the one
end-to-end test against a real *SME* filing, which is this project's actual regulatory scope.

---

## Regulatory grounding

The rules engine encodes, as data, the framework that has changed three times in eighteen months: the
**March-2025 SME reforms** (operating-profit eligibility, OFS caps, 15% GCP ceiling, ban on repaying
promoter loans from proceeds), **NSE's FCFE eligibility criterion** (methodology revised April 2026),
and the **March-2026 ICDR Amendment** mandating the standardized Draft Abridged Prospectus. Sources and
thresholds are consolidated in [`research/00-REGULATORY-RULEBOOK.md`](research/00-REGULATORY-RULEBOOK.md).

---

*The whole P0→P3 pipeline is built and verified end-to-end. Remaining runway to the
September finals is depth: more issuer archetypes, OCR for scanned uploads, and sharpening the ruleset
against real exchange observation letters.*
