# IPO Setu — System Architecture (as built)

> **The one idea:** a single canonical **Issuer Data Model** is the source of truth. Every document is a
> pure function of it. The LLM is confined to the edges — data in, prose out — and is **never allowed to
> touch a number**. Consistency and auditability are consequences of that decision, not features bolted on.

Scale: ~5,500 lines of backend Python · 17 REST endpoints · a 6-step Next.js wizard · browser-tested end to end.

---

## 1. Layers

```
                        ┌──────────────────────────────────────┐
                        │   Next.js wizard  (frontend/)        │  6 steps · lib/api.ts typed client
                        │   Issuer → Financials → Diligence →   │
                        │   AI Draft → Generate → Review        │
                        └───────────────┬──────────────────────┘
                                        │ HTTP · 17 endpoints
                        ┌───────────────▼──────────────────────┐
                        │        FastAPI  (api.py)  + 3 CLIs   │
                        └───────────────┬──────────────────────┘
   ┌────────────┬───────────────┬───────┴────────┬──────────────┬──────────────┐
   │  INTAKE    │  COMPLIANCE   │   NARRATIVE    │  GENERATION  │  GOVERNANCE  │
   │  ai/pdf    │  validation/  │  ai/narrative  │  docgen/dap  │  review/     │
   │  ai/extract│   engine·rules│  ai/numeric_   │  docgen/     │  workspace   │
   │  ai/llm    │   ·report     │     audit      │  prospectus  │              │
   │  (LLM IN)  │  (NO LLM)     │  (LLM OUT)     │  (NO LLM)    │  (HUMAN)     │
   └─────┬──────┴───────┬───────┴────────┬───────┴──────┬───────┴──────┬───────┘
         └──────────────┴────────────────┼──────────────┴──────────────┘
                                         ▼
                    ┌────────────────────────────────────────┐
                    │  ISSUER DATA MODEL — the single truth  │
                    │  schemas/issuer-data-model.schema.json │
                    │  + model.py (accessor + derived())     │
                    └────────────────────────────────────────┘
```

The LLM is permitted in exactly two places: **intake** (PDF → structured data) and **narrative** (data →
prose). Compliance and document generation are 100% deterministic Python — a regulator needs
reproducibility, not a black box.

---

## 2. The flow, end to end

**1 · Intake — "upload, don't type."** `ai/pdf.py` extracts the text layer (pypdf) → `ai/extract.py`
structures it via `ai/llm.py` → restated periods in ₹mn **with provenance and rule-based tie-checks**.
`ai/llm.py` selects a provider from whichever key is present (Anthropic → Gemini → OpenAI → **any
OpenAI-compatible endpoint** via `OPENAI_BASE_URL`: OpenRouter, Together, Groq, local Ollama/vLLM), and
degrades to a **deterministic mock** when no key exists — the demo never depends on the network.

**2 · The data model — "one number, entered once."** Validated against the JSON Schema. `model.py`
**recomputes every derived metric from base data** — EPS = PAT ÷ weighted shares, NAV = net worth ÷ shares,
RoNW, EBITDA, debt/equity — and never trusts input-supplied derivations. Revenue appears in a dozen places
across the offer document but is rendered from *one field*, so sections **cannot** disagree.

**3 · Compliance — "regulation as code."** `validation/rules.py` is a registry of rules-as-**data**
(**60 rules → 99 findings** on the demo issuer): ICDR Chapter IX eligibility (₹1 cr operating profit,
OFS ≤20%, GCP 15%/₹10 cr), exchange criteria, sector licensing (18 sectors, 135 approvals), ~40
arithmetic ties, completeness. Each yields
`Finding{rule_id, category, severity, message, citation, fields}` → RED/AMBER/GREEN. `engine.py` is
crash-safe (a failing rule becomes AMBER — never a silent skip). `report.py` renders console / JSON /
a self-contained HTML diligence dashboard.

**4 · Narrative — the zero-hallucinated-numbers guarantee.**
```
build_fact_sheet(iss)  → ~99 facts {id, formatted value, label, SOURCE FIELD PATH}
       ↓
LLM drafts prose       → forbidden from typing digits; must emit {{factId}} tokens
       ↓
render_tokens()        → substitutes values, RECORDS each value's character span
       ↓
numeric_audit.audit()  → re-scans the finished prose; classifies every numeric literal:
                          • sourced   (inside a fact span)    → green + clickable provenance
                          • benign    (date, "top 10")         → ignored
                          • UNSOURCED (the model invented it)  → FLAGGED
```
The guarantee is **structural, not a prompt** — and the audit is deterministic (runs with no API key).

**5 · Generation — deterministic rendering.** `docgen/docx_helpers.py` provides filing-grade primitives
(US Letter, Times New Roman 9.5 pt, dense bordered tables, shaded title bars, QR, page footer). Then:
- `docgen/dap.py` → **Draft Abridged Prospectus** (ICDR **Reg 246**, in force 21 Mar 2026): header block →
  QR preamble → 12 numbered sections → closing legends.
- `docgen/prospectus.py` + `prospectus_bp.py` → **full DRHP**: cover, TOC, **10 sections / 36 chapters**.
  **Basis for Offer Price** (weighted-average EPS & RoNW at ICDR 3-2-1 weights, NAV, peer table) and
  **MD&A** (period-over-period analysis) are *computed* from the restated financials, not templated.
- Anything price/allotment-dependent renders `[●]`, exactly as in a live draft filing.

**6 · Governance — "the tool prepares; the banker certifies."** `review/workspace.py` seeds a session with
the 36 chapters, a **12-item ICDR Schedule V** due-diligence checklist, and a live validation snapshot.
Every action appends to an **immutable audit trail**. `gate()` blocks certification until every chapter is
approved, every DD item ticked, and there are **0 RED** findings. Persists as JSON.

---

## 3. Design decisions (and the alternatives rejected)

| Decision | Rejected | Why |
|---|---|---|
| Data model as single source of truth | LLM writes the whole document | Numbers would drift between sections — recreating the manual problem, plus hallucination risk |
| Deterministic rules engine | LLM judges compliance | A regulator needs reproducible, citable checks |
| The model may never type a digit | Prompt it to "be accurate" | Prompts aren't guarantees; token substitution + audit is structural |
| Recompute all derived metrics | Trust input EPS/NAV | Catches upstream errors instead of silently propagating them |
| Provider-agnostic + keyless mock | Hard-wire one vendor | No lock-in; runs offline; issuer data can stay on a local model |
| Rules as data, not code | Hard-code thresholds | A regulation change is a data edit, not a redeploy |

**Failure modes:** LLM refusal/timeout → deterministic mock, pipeline still completes. Failing rule → AMBER,
never a silent skip. Missing data → `[●]`, exactly like a real draft.
**Security:** issuer data stays in your infra; the AI layer can run wholly against a local/self-hosted
OpenAI-compatible endpoint, so no financials need leave the premises.
**Cost/latency:** generation and validation are pure Python (milliseconds, no model cost); the LLM is used
only for bounded extraction/narrative calls.

---

## 4. Map

```
ipo-setu/backend/
  ipo_setu/
    model.py             # Issuer accessor · schema validation · derived() · Indian number formats
    boilerplate.py       # DAP legends (book-built/fixed · SME/mainboard · ±OFS)
    docgen/              # docx_helpers · dap · prospectus · prospectus_bp
    ai/                  # llm · extract · pdf · narrative · numeric_audit
    validation/          # engine · rules · report
    review/              # workspace (sign-off · Schedule V checklist · audit trail · gate)
  api.py                 # FastAPI, 17 endpoints
  generate.py · generate_prospectus.py · validate.py      # CLIs
  data/demo-meridian.json (fictional SME) · pragyawan.json (real mainboard filing, format research)
ipo-setu/frontend/       # Next.js wizard · lib/api.ts · e2e.js (Playwright)
schemas/                 # issuer-data-model.schema.json
norspin-drhp-test/       # real BSE SME filing (Norspin Intl.), regenerated and diffed end-to-end
```

**Validation of the whole thesis:** we transcribed a real, live BSE SME filing — Norspin International
Limited, 504 filed pages — into the data model and regenerated it end-to-end. The structure matches
exactly (36 generated chapters against the filing's 33, same Schedule VI order); every spot-checked figure
is correct; the mandatory Draft Abridged Prospectus reaches 92% word-parity. The full DRHP is a computed,
validated skeleton at ~7% of the filed document by word count — the tool generates structure, figures and
audited narrative, not the hundreds of pages of legal prose and commissioned industry-report content a
real filing carries. Detail: `../norspin-drhp-test/README.md`. Facts and sources:
`../hackathon-presentation/FACTS.md`.
