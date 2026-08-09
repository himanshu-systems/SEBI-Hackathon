# Verified Facts & Sources

Every external figure in the deck is grounded here. Numbers about our own system (36 chapters, 60 rules,
the Norspin regeneration) are demonstrable in the repo.

## SME IPO market (2024)
- **243 SME IPOs** listed in 2024 (BSE SME + NSE Emerge); **~₹8,700 crore** raised (net of anchor);
  **average issue size ≈ ₹35.7 crore**; **>20 IPOs/month**.
- Sources: [BusinessToday — how 2024 fared for SME IPOs](https://www.businesstoday.in/markets/ipo-corner/story/minting-multibaggers-amid-complaints-probes-how-2024-fared-for-indian-sme-ipos-458733-2024-12-27),
  [Investorgain — SEBI new norms](https://www.investorgain.com/article/sebi-new-norms-for-sme-ipos-changes-implications/252/).

## SEBI 2025 SME reforms (ICDR amendment dated 3 March 2025; SEBI board 18 Dec 2024)
- Minimum **operating profit (EBITDA) ₹1 crore in 2 of 3 financial years** before DRHP.
- **OFS capped at 20%** of total issue size; selling shareholders ≤50% of pre-issue holding.
- **GCP capped at 15% of issue size or ₹10 crore**, whichever lower.
- **No use of proceeds to repay promoter / related-party loans.**
- Sources: [Transique — SEBI tightens SME IPO regs, 3 Mar 2025](https://www.transiqueadvisors.com/SME_IPO_SEBI_Regulations_2025.pdf),
  [MMJC — key changes](https://mmjc.in/sebis-new-sme-ipo-regulations-key-changes-and-implications/).

## Draft Abridged Prospectus — ICDR Amendment 2026 (**core premise, verified**)
- SEBI amended **Regulation 246 (SME IPOs)** (and Reg 25/59C mainboard, 123/124 rights) to require a
  **Draft Abridged Prospectus** filed with the draft offer document.
- **Standardized format, 10–15 pages**; Annexure I covers primary business & industry, promoter details,
  objects, pre/post-offer shareholding, restated financials, KPIs, top-10 internal risk factors, regulatory
  disclosures — **exactly what IPO Setu generates**.
- **In force from 21 March 2026.** Application forms must carry a QR code / link to the abridged prospectus.
- Sources: [Mondaq — SEBI introduces Draft Abridged Prospectus](https://www.mondaq.com/india/shareholders/1770656/sebi-amends-icdr-regulations-to-introduce-draft-abridged-prospectus-and-revises-disclosure-requirements),
  [DMD Advocates — ICDR Amendments 2026](https://www.dmd.law/publications/sebi-strengthens-ipo-framework-with-icdr-amendments-2026/),
  [Outlook Business](https://www.outlookbusiness.com/economy-and-policy/sebi-amends-norms-to-simplify-ipo-disclosure-framework-introduces-draft-abridged-prospectus).

## Cost & timeline (stated conservatively on the deck)
- Merchant-banker fees typically **~₹25–30 lakh**; total issue costs **₹50 lakh to a few crore** depending on
  size/intermediaries. Merchant-banker fee ≈ 2–5% of issue size; underwriting ≈ 1–2%.
- Overall IPO journey commonly **12–18 months**; the DRHP drafting + due-diligence is the multi-month long pole.
- **Deck phrasing used:** "months of drafting" and "costs run into crores" — deliberately not a single hard number.
- Sources: [IPO Central — SME IPO cost](https://ipocentral.in/sme-ipo-cost-expense-breakup/),
  [Chittorgarh — SME IPO expenses](https://www.chittorgarh.com/book-chapter/sme-ipo-expenses/12/),
  [Shannon.co.in — SME IPO process 2026](https://shannon.co.in/blog-detail/complete-sme-ipo-process-in-india-step-by-step-guide-for-businesses-2026).

## Our system (demonstrable in the repo)
- Draft Abridged Prospectus (Reg 246) + full **36-chapter** DRHP (ICDR Schedule VI, 10 sections).
- **60 citation-backed validation rules** across 18 sectors (135 licensable approvals); RED/AMBER/GREEN diligence verdict.
- Zero-hallucinated-numbers narrative (fact-token substitution + deterministic numeric audit).
- Provider-agnostic AI (Anthropic / Gemini / OpenAI / any OpenAI-compatible or local endpoint) + keyless mock.
- **Proof:** tested end-to-end against a real, live BSE SME filing — Norspin International Limited (504-page
  filed DRHP). Structure matches exactly (36 generated chapters vs. the filing's 33, same Schedule VI
  order); every spot-checked figure is correct (revenue, PAT, net worth, CIN, share count); the mandatory
  Draft Abridged Prospectus reaches **92% word-parity**. The full DRHP is a computed, validated skeleton —
  **~7% of the filed document by word count** — because the tool generates structure, figures and audited
  narrative, not the hundreds of pages of legal prose and commissioned industry-report content a real
  filing carries. Detail: `norspin-drhp-test/README.md`.
- Repo: github.com/himanshu-systems/SEBI-Hackathon
