# Live Demo Flow (≈ 2 minutes, cue from Slide 10)

Keep it tight. Rehearse once so it never stalls. Runs with **no API key** (mock), so it never depends on
the network. Backend `uvicorn api:app --port 8471`; frontend `npm run dev` → localhost:3471.

**Pre-flight (before you present):** both servers up; browser on `localhost:3471`; demo issuer ready.

1. **Load demo issuer** (5s) — click "Load demo issuer (Meridian Precision Components)".
   *Say:* "One data model — entered once."

2. **Diligence dashboard** (15s) — jump to the Diligence step.
   *Say:* "Regulation as code — RED/AMBER/GREEN, and every finding cites its regulation. Zero RED here."

3. **AI Draft — the money shot** (40s) — click **Draft with AI**.
   *Say:* "The AI wrote this. Every figure is green — click one …" (click a green number → source path shows)
   "… and it traces to a source field. Banner: ALL FIGURES TRACED TO SOURCE."
   Now click **⚠ Adversarial test**.
   *Say:* "Watch — I'll plant fake numbers." (numbers flip red) "The audit catches exactly them, and the verdict
   flips to HALLUCINATION FLAGGED. This is the accuracy bar a regulator needs — the tool catches its own AI lying."

4. **Generate** (20s) — download the **DRHP**. Open it.
   *Say:* "A 36-chapter offer document — and the Basis for Price and MD&A are *computed* from the financials,
   not templated. Each AI chapter carries an audit footnote."

5. **Review** (20s) — open the Review step.
   *Say:* "The merchant-banker workspace — sign off each chapter, tick the ICDR Schedule V checklist, immutable
   audit trail. Certify stays locked until everything's approved and there are no RED findings. The tool
   prepares; the banker certifies."

**Fallback if live fails:** show the pre-rendered PNGs (assets/) and the generated `.docx`/`.pdf` in
`ipo-setu/backend/out/`, and the real-filing regeneration (`norspin-drhp-test/`) side-by-side with the
original Norspin DRHP.

**One-liner to end the demo:** "That whole flow — upload to certify — is the four-to-six-month process, in
an afternoon."
