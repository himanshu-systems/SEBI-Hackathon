# IPO Setu — demo walkthrough

*The bridge from SME to listed company.* This is the 6-minute flow to run live for judges.
Everything below works **with no API key** (a deterministic mock stands in for the LLM), so
the demo never depends on the network.

## 0 · Start it

```bash
# Terminal 1 — backend
cd ipo-setu/backend
pip install python-docx qrcode jsonschema fastapi uvicorn pypdf docx2pdf
uvicorn api:app --port 8000

# Terminal 2 — frontend
cd ipo-setu/frontend
npm install
npm run dev            # http://localhost:3000
```

Optional, for the *live* AI (not needed for the demo): export any one of `ANTHROPIC_API_KEY`,
`GEMINI_API_KEY`/`GOOGLE_API_KEY`, `OPENAI_API_KEY`. The badge top-right shows the active
provider (or "mock").

## The story (why this matters)

An SME IPO offer document takes **4–6 months and ₹1.5–2.5 crore** in intermediary effort
before a promoter sees a first draft. IPO Setu inverts that: the promoter brings the records
they already have, and the tool assembles a **disclosure-ready draft** — while a
regulation-as-code engine checks every rule and a provenance layer guarantees **no
AI-invented numbers**. The merchant banker still reviews and certifies — the tool accelerates,
it does not disintermediate.

## The 6 steps (what to click)

1. **Issuer** — "Load demo issuer (Meridian Precision Components)". A fictional Rajkot
   auto-components SME, NSE Emerge, book-built. Point out: one data model, entered once.

2. **Financials — upload, don't type.** Click **Upload financials PDF** (any of the sample
   PDFs, or the generated DRHP itself). The server pulls the text layer; the AI returns a
   structured 3-year table in ₹ million and runs **tie-checks**. Line to say: *"every number
   carries provenance back to the source."*

3. **Diligence dashboard.** Auto-runs the validation engine → RED / AMBER / GREEN verdict.
   Each finding **cites its regulation** (ICDR Reg 229/230, NSE FCFE, GCP cap…). On the demo:
   0 RED, 7 AMBER, 56 GREEN → *"CONDITIONALLY READY"*. This is the compliance work-paper.

4. **AI narrative — the money shot.** Click **Draft with AI**. The AI writes the Business
   Overview and Risk Factors; every figure renders **green** and is clickable → shows the
   exact source field. The banner reads **"ALL FIGURES TRACED TO SOURCE."**
   Then click **⚠ Adversarial test** — this plants fabricated numbers (a "38% market share",
   a "₹2,300 million backlog") into the draft. The numeric audit catches **exactly** those,
   in red, and the banner flips to **"HALLUCINATION FLAGGED."**
   Line to say: *"This is the accuracy bar a regulator needs — the tool catches its own AI
   lying, deterministically, with no key."*

5. **Generate.** Two documents, both editable DOCX with `[●]` for price-dependent values:
   - **Draft Abridged Prospectus** (Reg 246, the March-2026 standardized format).
   - **Full Draft Red Herring Prospectus** — 10 sections, 33 chapters. Tick *"Draft with AI"*
     to embed the audited narrative. Open it: the **Basis for Offer Price** and **MD&A**
     chapters are *computed* from the financials (weighted-avg EPS 4.95, RoNW 23.67%, revenue
     up 19.91% YoY) — not templated. Each AI chapter carries an audit footnote.

6. **Reviewer workspace.** The merchant-banker surface: approve / flag each of the 33 chapters,
   tick the **ICDR Schedule V due-diligence checklist**, watch the **immutable audit trail**
   fill. The **Certify** button stays locked until every chapter is approved, every DD item is
   ticked and there are **no RED findings** — then it records the certification with the
   reviewer's name and timestamp. *"The tool prepares; the banker certifies."*

## One-line differentiators (for Q&A)

- **First tool native to the March-2026 Draft Abridged Prospectus regime** (Reg 246).
- **Zero-hallucinated-numbers guarantee** — token-substitution + a deterministic numeric audit,
  demonstrated live via the adversarial toggle.
- **Citation-backed validation** — every check names its regulation, so the output doubles as a
  compliance work-paper.
- **Computed, not templated** — Basis for Price and MD&A are derived from the restated financials.
- **Intermediary-preserving** — the Schedule V reviewer workspace keeps the accountability chain
  SEBI's problem statement protects.
- **Provider-agnostic AI** — any of Anthropic / Gemini / OpenAI, or a keyless mock.

## Regenerate the sample outputs

```bash
cd ipo-setu/backend
python generate.py            data/demo-meridian.json        # DAP  → out/*-DAP.docx
python generate_prospectus.py data/demo-meridian.json --ai   # DRHP → out/*-DRHP.docx
python validate.py            data/demo-meridian.json        # verdict + HTML dashboard
```
