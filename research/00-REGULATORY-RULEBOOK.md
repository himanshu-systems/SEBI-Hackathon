# SME IPO Regulatory Rulebook — consolidated research synthesis
*Compiled July 8, 2026. Sources: web research (citations inline) + salvaged deep report `07-companies-act-scrr.md`. This file feeds the validation engine (rules-as-data) and the template variants.*

---

## A. Regime map

| Layer | Instrument | Role |
|---|---|---|
| SEBI | ICDR Regulations 2018, **Chapter IX (Reg 228–270)** | SME IPO eligibility, process, disclosure (Schedule VI), lock-in, underwriting, market making |
| SEBI | **ICDR (Amendment) Regulations, March 2025** (gazette Mar 8, 2025) | Operating-profit test, OFS caps, GCP cap, promoter-loan-repayment ban, lock-in phased release |
| SEBI | **ICDR (Amendment) Regulations, 2026** (notified Mar 16, 2026; effective Mar 21, 2026) | **Draft Abridged Prospectus regime** — Reg 246 amended for SME IPOs (Reg 25/59C mainboard; 123/124 rights); QR-code application forms; Schedule VI adds contingent-liabilities & RPT summaries |
| SEBI | Circular SEBI/HO/CFD/SSEP/CIR/P/2022/14 (Feb 4, 2022) + Master Circular for Issue of Capital (consolidations, e.g. SEBI/HO/CFD/PoD-2/P/CIR/2023/00094) | Abridged prospectus format under **Reg 34(1)** — replaced Part E of Schedule VI; KPI substantiation; QR codes; hosting |
| Exchanges | BSE SME / NSE Emerge listing criteria + DRHP checklists | Additional eligibility over ICDR; the exchange (not SEBI) reviews the draft offer document (Reg 246) |
| Statute | Companies Act 2013 ss. 23–42 (esp. 26, 32–35, 40); PAS Rules 2014 | Prospectus registration with RoC, liability, abridged prospectus (s.33), listing precondition (s.40) — see `07-companies-act-scrr.md` |
| Statute | SCRR Rule 19(2)(b)/19A | Minimum public offer % (SME: ≥25% post-issue capital offered per SCRR as applied to SME) — details in 07 report §8 |

## A.1 ⚠ Proposal vs. notified law — read this before changing any constant

The **Nov 19, 2024 consultation paper** and the **Dec 18, 2024 board approval** are *not* the operative law.
Several proposals were **relaxed** before the ICDR amendment was gazetted on **March 8, 2025**. The gazetted
text governs. A previous agent overwrote four verified constants with consultation-paper figures, citing a
"SEBI Board Memorandum (December 2024)" with invented section numbers, which produced false RED verdicts:

| Item | Consultation-paper proposal (**not law**) | Notified March 2025 (**operative**) |
|---|---|---|
| Operating profit (EBITDA) | ₹3 cr in 2 of 3 FYs | **₹1 cr** in 2 of 3 FYs — Reg 229(6) |
| OFS cap, per selling shareholder | 20% of holding | **50%** of pre-issue holding — Reg 230(1) |
| GCP cap | 10% of issue size | **15%** or ₹10 cr, whichever lower |
| Converted-entity cooling-off | 2 full FYs | **1 full FY** as a company — Reg 229(4) |
| Promoter-change cooling-off | 2 years | **1 year** (BSE SME / NSE Emerge norm, unchanged) |

**Rule for this project: cite the gazette, not the board memo.** If a constant cannot be traced to notified
text or a published exchange criterion, it does not get to emit RED — see `EL-08`, which is an exchange
expectation and therefore caps out at AMBER.

## B. Eligibility rules (validation constants)

### B.1 ICDR Chapter IX (both platforms)
| ID | Rule | Citation |
|---|---|---|
| EL-01 | Post-issue paid-up capital ≤ ₹25 crore (face value) | Reg 229(1)/(2) ICDR |
| EL-02 | **Operating profit (EBITDA) ≥ ₹1 crore in ≥2 of the 3 preceding FYs** at DRHP filing | Reg 229 (Mar 2025 amendment, gazette Mar 8, 2025) |
| EL-03 | Track record ≥ 3 years (issuer); if converted from partnership/proprietorship/LLP, ≥1 full FY as company with combined track record | Reg 229 / exchange norms |
| EL-04 | **OFS ≤ 20% of total issue size; each selling shareholder ≤ 50% of their pre-issue holding** | Reg 230(1) (2025 amendment) |
| EL-05 | Issuer, promoters, promoter group, directors, selling shareholders not debarred by SEBI; not wilful defaulters/fraudulent borrowers; no fugitive economic offender promoters/directors | Reg 228 |
| EL-06 | No promoter change in preceding 1 year (cooling-off) — 1-yr norm confirmed still current on both platforms | Exchange criteria |
| EL-07 | Issuer must have a functional website; shares fully dematerialised; 100% promoter holding in demat | Reg 230 / exchange norms |
| EL-08 | Issue size ≥ ₹10 cr — **exchange expectation, not codified in ICDR**; emits AMBER, never RED | BSE SME / NSE Emerge |
| EL-10 | Converted from proprietorship/partnership/LLP → **1 full FY** as a company before filing; prior entity's operational track record may still count | Reg 229(4) |
| EL-11 | **1 year** from a complete change of promoters, or a new promoter acquiring >50%, before the draft may be filed | Exchange criteria |
| EL-12 | All outstanding convertible securities converted before filing (ESOPs excepted) | Reg 5(2) read with Ch. IX |
| EL-13 | **Leverage ≤ 3:1** (debt ÷ net worth), applied **excluding financial-sector issuers**; nil/negative net worth fails outright | Exchange criteria |

### B.2 BSE SME additional
| ID | Rule |
|---|---|
| BSE-01 | Net worth ≥ ₹1 crore in each of the 2 preceding FYs |
| BSE-02 | Net Tangible Assets ≥ ₹3 crore in the last full FY |
| BSE-03 | Operating profit (EBITDA) positive in ≥2 of 3 preceding FYs |
| BSE-04 | Public limited company under Companies Act; leverage-ratio and no-negative-networth checks |
*(Source: bsesme.com criteria page; verify exact live text at build time)*

### B.3 NSE Emerge additional
| ID | Rule |
|---|---|
| NSE-01 | Positive net worth |
| NSE-02 | **Positive Free Cash Flow to Equity (FCFE) in ≥2 of 3 preceding FYs** (effective Sep 1, 2024) |
| NSE-03 | FCFE computation revised **April 2026**: includes "Proceeds from Issuance of Capital" (equity + preference + securities premium received in cash) as positive component |
| NSE-04 | Operating profit ₹1 cr in 2/3 FYs; 3-yr track record; paid-up ≤ ₹25 cr (mirrors ICDR) |
*(Source: NSE Emerge eligibility page; NSE circular CML65739; Mondaq/CorporateProfessionals Apr 2026 notes)*

## C. Offer-structure rules
| ID | Rule | Citation |
|---|---|---|
| OS-01 | **GCP ≤ 15% of issue size or ₹10 crore, whichever is lower** (SME) | 2025 amendment |
| OS-02 | **Objects may NOT include repayment of loans from promoters/promoter group/related parties** (directly or indirectly) | Reg 7(3)-type insertion, 2025 amendment |
| OS-03 | Minimum promoter contribution 20% of post-issue capital; lock-in 3 years (MPC) with **phased release**; excess promoter holding lock-in 1 year (verify phasing detail at build) | Reg 236/238 |
| OS-04 | 100% underwriting mandatory; ≥15% underwritten by Lead Manager own account | Reg 260 |
| OS-05 | Market making compulsory for ≥3 years | Reg 261 |
| OS-06 | Minimum application size ₹2 lakh (verify: 2024-25 proposal to move to 2 lots ≈ ₹4 lakh — confirm final position at build) | Reg 267 area |
| OS-07 | **Minimum allottees: 200** (raised from 50) — tested at draft stage for structural achievability: issue size ÷ ₹2 lakh minimum application must exceed 200 | Reg 268(1) |
| OS-08 | Minimum subscription 90% of fresh issue | Reg 260/Companies Act s.39 |
| OS-09 | Pre-IPO placement disclosure if intended; reduces fresh issue; ≤20% of fresh issue | standard practice per samples |
| OS-17 | **GCP + unidentified acquisitions ≤ 25% of issue size (combined)** — a cap, not a prohibition | 2025 amendment |
| OS-18 | **Monitoring agency mandatory where fresh issue > ₹50 cr** (threshold reduced from ₹100 cr); below it, a statutory auditor's utilisation certificate goes to the exchange with each half-yearly result | Reg 262 (2025 amendment) |
| OS-11 | Fixed price OR book building both available on SME platform; book-built SME follows Chapter II allocation with market-maker portion | Reg 253 area |
| OS-12 | Migration to main board on crossing paid-up capital thresholds; 2025 reforms allow further SME-platform fund-raising without migration subject to conditions | Reg 277 area |

## D. Filing & process (SME)
1. Draft offer document (Draft Prospectus for fixed price / DRHP for book built) filed **with the SME exchange, NOT SEBI** — exchange gives observations + in-principle approval. **Reg 246.**
2. **Since Mar 21, 2026: a DRAFT ABRIDGED PROSPECTUS must be filed along with the draft offer document** (amended Reg 246). Hosted on websites of issuer, SEBI, exchange(s), LM(s). 10–15 page standardized format; QR code + weblink to full document.
3. DRHP public for comments (21 days) with newspaper announcement + QR code.
4. Exchange due diligence: site visit, promoter interview, document checklist.
5. Prospectus registered with RoC (Companies Act s.26); then issue opens.
6. T+3 listing timeline post-close (2023 circular applies to SME).
7. Application forms carry QR code + link to RHP/abridged prospectus/price-band ad (2026 amendment — replaced physical abridged prospectus attachment, amended s.33 mechanics).
8. Due-diligence certificates by LM per ICDR Schedule V at filing and at each stage.

## E. Draft Abridged Prospectus — format law
- Legal basis chain: Reg 34(1) ICDR (abridged prospectus shall contain disclosures as specified) → Feb 4, 2022 circular replaced Part E Schedule VI format → Master Circular consolidations → **2026 Amendment** extends to DRAFT stage (Reg 246 for SME) and adds Schedule VI items (contingent liabilities summary, RPT summary).
- Requirements: adequate/accurate/non-misleading; **qualitative statements must be substantiated with KPIs**; QR code on front page; hosted by issuer/LM/registrar; linked in price-band ad; page limit 10–15 pages.
- The 12-section structure + front header block as reverse-engineered in `docs/FORMAT-BLUEPRINT.md` **is the current standardized format** (our 3 samples are all post-Mar-2026 filings). Add to blueprint: contingent-liabilities summary + RPT summary slots (2026 Schedule VI change) — appear in newer filings' §6 area (verify against a post-March-2026 SME DAP during build).
- SME variants: "Lead Manager" (not BRLM) for fixed price; "SME Platform of BSE/NSE Emerge" listing legend; Market Maker reservation in offer table; eligibility citation = Reg 229 Chapter IX (not Reg 6(1)).

## F. Full Draft Prospectus TOC (Schedule VI Part A canonical order — for skeleton generator)
SECTION I GENERAL: Definitions and Abbreviations · Certain Conventions/Currency/Market Data · Forward-Looking Statements · Summary of the Offer Document
SECTION II RISK FACTORS
SECTION III INTRODUCTION: The Offer · Summary of Financial Information · General Information · Capital Structure · Objects of the Offer · Basis for Offer Price · Statement of Special Tax Benefits
SECTION IV ABOUT OUR COMPANY: Industry Overview · Our Business · Key Industry Regulations and Policies · History and Certain Corporate Matters · Our Management · Our Promoters and Promoter Group · Our Group Companies · Dividend Policy
SECTION V FINANCIAL INFORMATION: Restated Financial Information (3 FYs + stub) · Other Financial Information · Capitalisation Statement · Financial Indebtedness · MD&A
SECTION VI LEGAL AND OTHER INFORMATION: Outstanding Litigation and Material Developments · Government and Other Approvals · Other Regulatory and Statutory Disclosures
SECTION VII OFFER INFORMATION: Terms of the Offer · Offer Structure · Offer Procedure · Restrictions on Foreign Ownership of Indian Securities
SECTION VIII MAIN PROVISIONS OF ARTICLES OF ASSOCIATION
SECTION IX OTHER INFORMATION: Material Contracts and Documents for Inspection · Declaration
*(SME additions: Market Making arrangement chapter/paragraphs; exchange-specific disclaimer clause. Verify against a live 2026 NSE Emerge DRHP during template build: nsearchives.nseindia.com/emerge has current examples.)*

## G. Hackathon — SEBI Securities Market TechSprint @ GFF 2026
| Item | Fact |
|---|---|
| Organizer | SEBI (PR No. 34/2026, June 22, 2026), with MIIs/industry bodies; portal on Hack2Skill; GFF 2026 hackathon series |
| Tracks | 4: synthetic-media/phishing detection · agentic compliance · multi-asset investor super app · **simplified IPO offer document preparation for SMEs (ours)** |
| **Application deadline** | **July 12, 2026** |
| Finals | Sept 9–11, 2026, GFF, Jio World Centre, Mumbai |
| Teams | 1–5 members; SEBI officials excluded; original work |
| Prizes | ₹8L+ pool; grand prize ₹2.5L (per track); shortlisted teams considered for **SEBI Innovation Sandbox** mentorship |
| Tech encouraged | AI, ML, Blockchain, NLP, DPI, Advanced Analytics |
| Judging (from PR framing) | practical, scalable, real-world applicability (get exact rubric from portal) |
| Portal | hack2skill.com/event/sebi-hackathon (JS app — check manually for application requirements) |

**Strategy implications:** (1) Apply BEFORE July 12 — likely idea-stage submission (concept note/deck). (2) The DAP regime is only ~3.5 months old — a generator natively targeting the March-2026 format is a first-mover story judges will recognize. (3) "Preserve intermediary role" and "checks for accuracy" are explicit PS4 requirements — the diligence dashboard + provenance layer directly answer them. (4) SEBI Innovation Sandbox is the post-win path — architect for it.

## H. Sources
- MMJC — SME IPO Rules 2025 ₹1-cr EBITDA test: https://mmjc.in/sme-ipo-rules-2025-sebis-new-%E2%82%B91-crore-ebitda-test-explained-icdr/
- GNLU Blog — ICDR Amendments 2025 comparative: https://gbcl.blog/2025/03/09/sebi-icdr-amendments-of-2025-a-primer-on-comparative-overview-editorial-review/
- Cyril Amarchand client alert (Mar 21, 2025): https://www.cyrilshroff.com/wp-content/uploads/2025/03/Client-Alert-SEBI-ICDR-Amendments.pdf
- Shardul Amarchand alert (Mar 2025): https://www.amsshardul.com/wp-content/uploads/2025/03/Alert-CM-SEBI-ICDR-Amendment-Regulations-March-2025.pdf
- Mondaq — ICDR Amendment 2026 introduces Draft Abridged Prospectus: https://www.mondaq.com/india/shareholders/1770656/
- SEBI circular Feb 4, 2022 (CDSL mirror): https://www.cdslindia.com/downloads/Publications/Communique/Disclosures%20in%20the%20abridged%20prospectus%20and%20front%20cover%20page%20of%20the%20offer%20document.pdf
- Master Circular June 21, 2023: SEBI/HO/CFD/PoD-2/P/CIR/2023/00094
- BSE SME criteria: https://www.bsesme.com/static/getlisted/criteriaisting.aspx?expandable=0
- NSE Emerge criteria: https://www.nseindia.com/static/companies-listing/raising-capital-public-issues-emerge-eligibility-criteria
- NSE FCFE revision (Apr 2026): https://www.mondaq.com/india/securities/1776034/ · https://www.corporateprofessionals.com/articles/decoding-nses-revised-fcfe-framework-for-sme-listings-implications-for-issuers-and-transaction-advisors/
- SEBI PR 34/2026 TechSprint launch: https://www.sebi.gov.in/media-and-notifications/press-releases/jun-2026/launch-of-securities-market-techsprint-at-global-fintech-fest-2026-gff-26-_102286.html
- TechSprint portal: https://hack2skill.com/event/sebi-hackathon · https://www.globalfintechfest.com/gff-hackathons
- LiveLaw Biz on TechSprint: https://www.livelawbiz.com/securities-law/sebi/securities-and-exchange-board-of-india-invites-innovators-securities-market-techsprint-gff-2026-538606

## I. Verify-at-build list (marked ⚠ in rules above)
1. Exact promoter lock-in phasing post-2025 amendment (Reg 238).
2. Final minimum-application-size rule (₹2L vs 2-lot ≈ ₹4L).
3. ~~SME monitoring-agency threshold.~~ **Resolved:** ₹50 cr fresh issue (reduced from ₹100 cr by the 2025 amendment) — encoded as `MONITORING_THRESHOLD_MN` and shared by the validator and the generator.
4. Contingent-liabilities/RPT summary placement in the current DAP format (fetch a post-Mar-2026 SME DAP from nsearchives/bseindia).
5. Exact judging rubric + application-stage deliverables from the Hack2Skill portal (manual check — JS app).
6. Exchange security-deposit requirements (1% — current status).
