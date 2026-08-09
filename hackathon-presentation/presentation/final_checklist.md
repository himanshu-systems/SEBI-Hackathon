# Final Presentation Checklist

## Deliverables (in this folder)
- [x] `../IPO-Setu.pptx` — 14-slide deck (speaker notes embedded per slide)
- [x] `../IPO-Setu.pdf` — PDF export (safe fallback if PowerPoint misbehaves on the venue laptop)
- [x] `assets/slide_01…14.png` — every slide as an image (ultimate fallback / for the submission portal)
- [x] `presentation/slides.md` · `speaker_notes.md` · `judges_questions.md` · `demo_flow.md`

## 24 hours before
- [ ] Rehearse full run twice — target **8:30**, leaving buffer for Q&A.
- [ ] Rehearse the live demo once end-to-end (see `demo_flow.md`); confirm both servers start clean.
- [ ] Regenerate fresh outputs: `python generate_prospectus.py data/demo-meridian.json --ai` and the Norspin set (see `norspin-drhp-test/README.md`).
- [ ] Read `judges_questions.md` aloud once — know the compliance answers cold.

## On the venue laptop
- [ ] Copy `IPO-Setu.pptx` **and** `IPO-Setu.pdf` (present from PDF if fonts shift — Segoe UI is standard on Windows).
- [ ] Test the projector aspect ratio (deck is 16:9).
- [ ] Backend + frontend running locally *before* you walk up; browser pre-loaded on `localhost:3471`.
- [ ] Have `ipo-setu/backend/out/` open with the generated `.docx`/`.pdf` as a demo fallback.

## Delivery
- [ ] Lead with the **problem** and land the **guarantee** (slide 8) and **real-filing proof** (slide 10) hardest.
- [ ] One message per slide — resist adding words. Let the diagrams carry it.
- [ ] Slide 9 (tech) in under 30 seconds — it's credibility, not the story.
- [ ] End on the bridge line + the GitHub link; invite questions confidently.

## Speaking reminders
- Talk to the judges, not the slides. Pause after each key number.
- If the demo glitches, switch to the PNGs without apology and keep the narrative moving.
- Own the tradeoffs slide — it signals maturity and pre-empts the hard questions.

## Facts to have on the tip of your tongue (all verified — see ../FACTS.md)
- **Market:** 243 SME IPOs in 2024 · ~₹8,700 cr raised · avg issue ~₹36 cr · >20/month
- **Regulation:** Reg 246 Draft Abridged Prospectus, standardized 10–15 pp, **in force 21 Mar 2026**; 2025 SME reforms (₹1 cr op-profit, OFS ≤20%, GCP 15%/₹10 cr)
- **Cost/time:** issue costs ~₹50 lakh–a few crore (MB fee ~₹25–30 lakh); months to draft
- **System:** 60 citation-backed checks across 18 sectors · 36-chapter DRHP · zero-hallucinated-numbers · provider-agnostic AI
- **Proof:** Norspin Intl. (real BSE SME filing) — structure matches exactly, DAP at 92% word-parity, 0 unsourced figures
- Repo: github.com/himanshu-systems/SEBI-Hackathon · Team: Himanshu Chavda, Tirth Nandha
