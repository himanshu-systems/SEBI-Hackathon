# IPO Setu — backend

An automated SME IPO offer-document engine: from one Issuer Data Model it produces a
filing-format **Draft Abridged Prospectus** and a substantially-complete **Draft (Red
Herring) Prospectus** (SEBI ICDR Schedule VI), validates them against a citation-backed
rulebook, drafts narrative under a zero-hallucinated-numbers guarantee, and hands the
result to a merchant-banker reviewer workspace for sign-off.

## Run

```bash
pip install python-docx qrcode jsonschema fastapi uvicorn pypdf docx2pdf  # docx2pdf needs MS Word (optional)
python generate.py            data/demo-meridian.json          # -> out/<Company>-DAP.docx
python generate_prospectus.py data/demo-meridian.json [--ai]   # -> out/<Company>-DRHP.docx (full Schedule VI)
python validate.py            data/demo-meridian.json           # -> verdict + out/<Company>-validation.{html,json}
uvicorn api:app --reload --port 8000                            # REST API (see /docs)
```

### API surface
```
GET  /api/demo · /api/schema · /api/ai/status
POST /api/validate · /api/validate/html
POST /api/generate/dap
POST /api/generate/prospectus[?ai=true]          # full DRHP / Draft Prospectus
POST /api/extract/financials · /api/extract/identity     # body: {text} or {pdfBase64}
POST /api/narrative/draft[?adversarial=true] · /narrative/business · /narrative/risks
POST /api/review/init[?reset=true] · GET /api/review/{sid}
POST /api/review/{sid}/section/{id} · /checklist/{id} · /certify
```

## Documents

- **DAP** (`docgen/dap.py`) — the standardized Draft Abridged Prospectus (Reg 246): front
  header block → preamble (QR) → 12 numbered sections → closing legends.
- **Prospectus** (`docgen/prospectus.py` + `prospectus_bp.py`) — the full offer document:
  cover page, table of contents and the **ten statutory sections / 36 chapters**. The
  financial-narrative chapters are *computed*, not templated: **Basis for Offer Price**
  (weighted-average EPS/RoNW, NAV, peer comparison) and **MD&A** (period-over-period
  results-of-operations analysis) derive every figure from the restated financials.
  `use_ai_narrative=True` drafts Risk Factors and Our Business via the AI engine, embedding
  the numeric-audit result as a footnote.

## AI layer — provider-agnostic (`ipo_setu/ai/`)
Works with **whichever API key is present** (`ANTHROPIC_API_KEY` → `GEMINI/GOOGLE_API_KEY`
→ `OPENAI_API_KEY`, or force with `LLM_PROVIDER`). With **no key** a deterministic **mock**
keeps the pipeline and demo fully runnable.
- `llm.py` — unified `LLM.complete_json(system, prompt, schema)`; SDKs imported lazily.
- `extract.py` — `extract_financials` / `extract_identity` (restated periods / MOA-COI →
  model fragments, with rule-based tie checks + provenance).
- `pdf.py` — `extract_text(bytes)` / `text_from_payload`: pull the text layer from an
  uploaded PDF so extraction works from files, not just pasted text.
- **`narrative.py` — zero-hallucinated-numbers drafting.** `build_fact_sheet(iss)` flattens
  the model into ~99 facts (value + source field path); the drafter writes prose where
  every figure is a `{{factId}}` token (the model may not type a digit); `render_tokens`
  substitutes values while recording char spans → per-number provenance.
- **`numeric_audit.py`** — re-scans the rendered prose and flags any numeric literal not
  covered by a fact span and not a benign date/structural count. Clean demo draft → "ALL
  FIGURES TRACED TO SOURCE"; `?adversarial=true` plants fakes → the audit catches exactly them.

## Validation engine (`ipo_setu/validation/`)
Rules-as-data registry → Finding{rule_id, category, severity, message, citation, fields};
RED/AMBER/GREEN/INFO; crash-safe. 59 rules → 98 findings on the demo (ICDR Ch. IX
eligibility, exchange criteria incl. NSE Apr-2026 FCFE, offer structure, sector licensing
across 18 sectors, ~40 arithmetic ties, completeness). Adversarial test: 6 planted defects → 9 RED, NOT FILING-READY.
`report.py` renders a console / JSON / self-contained HTML diligence dashboard.

## Reviewer workspace (`ipo_setu/review/`)
`workspace.py` — a review session seeded from the offer-document chapters, a due-diligence
checklist mapped to the **ICDR Schedule V** certificate, and a live validation snapshot.
Section sign-off (pending/in_review/approved/flagged) + comments + a checklist, all writing
to an **immutable audit trail**; a certification `gate()` blocks sign-off until every chapter
is approved, every DD item ticked and there are no RED findings. Persists as JSON.

## Layout
```
ipo_setu/
  model.py               # Issuer accessor: schema validation, derived metrics, Indian number formats
  boilerplate.py         # DAP legends (book-built/fixed, SME/mainboard, ±OFS); [●] for price-dependent
  docgen/
    docx_helpers.py      # US Letter, Times New Roman, dense bordered tables, title bars, QR, page footer
    dap.py               # Draft Abridged Prospectus
    prospectus.py        # Full Draft (Red Herring) Prospectus — 10 sections / 36 chapters
    prospectus_bp.py     # Schedule VI legends: definitions, conventions, tax, offer terms, AoA, declaration
  ai/                    # llm · extract · pdf · narrative · numeric_audit
  validation/            # engine · rules · report
  review/                # workspace (section sign-off, Schedule V DD checklist, audit trail, gate)
data/demo-meridian.json  # Fictional NSE Emerge book-built demo issuer, arithmetically consistent
generate.py · generate_prospectus.py · validate.py · api.py
```
Schema: `../../schemas/issuer-data-model.schema.json` · Format: `../../docs/FORMAT-BLUEPRINT.md`
· Rulebook: `../../research/00-REGULATORY-RULEBOOK.md`. Frontend: `../frontend` (Next.js wizard:
Issuer → Financials → Diligence → AI Draft → Generate → Review; run `npm run dev`).
