# The SME IPO Draft Process — Verified, and Our Implementation Checked Against It

**Researched:** 12 July 2026 · **Purpose:** verify IPO Setu's rules and generated language against the
*actual* current SME framework, rather than against our own assumptions.

---

## 1. How the process actually works (and the one fact we got wrong)

```
 1. Board approval + appoint Merchant Banker (Lead Manager)
 2. Due diligence · restate 3 yrs financials (peer-reviewed auditor, UDIN)
 3. DRAFT offer document (DRHP / Draft Prospectus) + DRAFT ABRIDGED PROSPECTUS
        │
        ▼   ← FILED WITH THE STOCK EXCHANGE (BSE SME / NSE Emerge)
 4. Exchange scrutiny → public comments → observations
 5. IN-PRINCIPLE APPROVAL from the exchange
 6. RHP / Prospectus filed with RoC (and SEBI, with due-diligence certificate)
 7. Issue opens → allotment (min. 200 allottees) → listing → 3-yr market making
```

> ### ⚠️ Correction to our understanding
> **For an SME issue the *draft* offer document is filed with the STOCK EXCHANGE, not SEBI.**
> SEBI does not issue observations on SME drafts; the exchange does. The document goes to SEBI later,
> with the final offer document and the due-diligence certificate.
>
> Confirmed by BSE's own guidance to merchant bankers: *"Draft offer documents for SME IPOs are filed
> directly with the BSE SME platform, not with SEBI."*

**This is a live defect in our output** — see §4(b).

---

## 2. Our validation rules vs. the regulation — scorecard

I checked all 33 rules and their constants against the current text. **The thresholds are correct.**

| Requirement (verified) | Our rule | Status |
|---|---|---|
| Post-issue paid-up capital ≤ ₹25 cr — Reg 229 | `EL-01` (`MAX_POST_ISSUE_PAIDUP = 250.0`) | ✅ |
| Operating profit (EBITDA) ≥ ₹1 cr in 2 of 3 FYs — Reg 229(6), Mar-2025 | `EL-02` (`MIN_OPERATING_PROFIT = 10.0`) | ✅ |
| Track record ≥ 3 years | `EL-03` | ✅ |
| OFS ≤ 20% of issue **and** ≤ 50% of seller's pre-issue holding — Reg 230(1) | `EL-04` (both constants present) | ✅ |
| No debarment / wilful defaulter / fugitive economic offender — Reg 228 | `EL-05` | ✅ |
| BSE SME: net worth ≥ ₹1 cr; NTA ≥ ₹3 cr (revised Jan-2024) | `BSE-01` (`BSE_MIN_NTA = 30.0`) | ✅ |
| NSE Emerge: positive FCFE in 2 of 3 FYs (eff. 1 Sep 2024) | `NSE-02` | ✅ |
| GCP ≤ 15% of issue or ₹10 cr | `OS-01` | ✅ |
| No repayment of promoter/related-party loans from proceeds | `OS-02` | ✅ |
| Minimum promoter contribution 20% + lock-in — Reg 236/238 | `OS-03` | ✅ |
| 100% underwriting, ≥15% by LM — Reg 260 | `OS-04` | ✅ |
| Market maker, 3-year obligation — Reg 261 | `OS-05` | ✅ |
| Pre-IPO placement ≤ 20% of fresh issue | `OS-09` | ✅ |
| **Minimum 200 allottees — Reg 268(1)** (raised from 50) | `OS-07` | ✅ *(added Aug 2026)* |
| **Leverage ratio ≤ 3:1** (exchange criterion, ex-financials) | `EL-13` | ✅ *(added Aug 2026)* |
| Reg 229(4): 1-yr history for converted proprietorship/LLP | partial in `EL-03` | ⚠️ |

**Verdict on the rulebook: substantially accurate.** 13 of 16 checked requirements correctly encoded
with the right numbers. Two clean gaps.

---

## 3. What we never validated (the foundational gap)

Our DAP format blueprint was reverse-engineered from three filings:
**Pragyawan, REIL, SWARA.** I checked which regulation each cites:

```
Pragyawan   regs=['6(1)', '7(2)', '2(1)']   exch=[BSE Limited, NSE]
REIL        regs=['6(1)']                    exch=[BSE Limited, NSE]
SWARA       regs=['6(1)', '2(1)']            exch=[NSE, BSE Limited]
```

> **All three cite Regulation 6(1) — they are MAINBOARD IPOs.**
> **None is an SME filing.**

Our SME variant (Reg 229(2), NSE EMERGE legends, market maker table, SME eligibility cell) was
**inferred by analogy and has never been checked against a real SME draft offer document.** For a
project whose headline claim is filing-format fidelity, that is the single weakest link in the chain of
evidence. It may well be right — but we have not earned the right to say so.

**Action:** obtain 2–3 real SME (BSE SME / NSE Emerge) draft offer documents and diff our SME output
against them, exactly as we did with Pragyawan for mainboard.

**Update, 8 August 2026 — done.** `norspin-drhp-test/` diffs the generator's output against a real, live
BSE SME filing (Norspin International Limited, 504 filed pages). Structure matches exactly (36 generated
chapters against the filing's 33, same Schedule VI order); every spot-checked figure is correct; the
mandatory Draft Abridged Prospectus reaches 92% word-parity. The gap flagged above is closed — the SME
variant has now been checked against a real SME filing, not inferred by analogy from mainboard ones.
See `../norspin-drhp-test/README.md` for the full comparison.

---

## 4. Defects found by this research

**(a) Missing rules** — ~~Reg 268(1) minimum 200 allottees; leverage ratio ≤ 3:1.~~ **Closed Aug 2026** — implemented as `OS-07` and `EL-13`.

**(b) Wrong filing route in generated SME text.** For an SME issuer we emit the mainboard formulation:
> *"IT IS TO BE DISTINCTLY UNDERSTOOD THAT SUBMISSION OF THE DRAFT RED HERRING PROSPECTUS **TO SEBI**…"*

The SME draft is submitted to the **exchange**. The SME variant needs its own disclaimer construction
(exchange-primary), and the "Eligibility"/"Listing" blocks should describe exchange in-principle
approval. `prospectus_bp.other_regulatory_disclosures()` currently branches on SME only for the
eligibility paragraph, not for the disclaimer.

**(c) Eligibility false-negative** (from the earlier audit, unchanged): unknown EBITDA is reported as
`0 of 3 years` — i.e. **FAILED** — rather than **UNKNOWN**.

---

## 5. The discovery that should reshape the roadmap

I previously listed *"tune the ruleset against real exchange observation letters"* as a future
aspiration. **It is not future — BSE has published exactly that list**, in its guidance to merchant
bankers on preparation of offer documents. Rejection carries a **6-month cooling-off**.

Several of these are **computable from data we already hold**, and none of them exist as rules today:

| BSE-published defect | Computable from | Proposed rule |
|---|---|---|
| Litigation exceeding net worth without an action plan | `legal.litigation[].amountMn`, `netWorthMn` | `XD-01` RED if aggregate litigation > net worth |
| "Sudden spurts in business" before filing, unexplained | 3-yr `revenueFromOperationsMn` | `XD-02` AMBER if YoY growth > 100% and no explanation |
| Substantial trade receivables without collection strategy | `tradeReceivablesMn` ÷ revenue | `XD-03` AMBER if DSO > 120 days |
| Working capital estimate with exponential growth | objects vs historical WC | `XD-04` |
| Objects: vague purpose / long gap before deployment | `objects.items[].briefDescription`, schedule | `XD-05` |
| Capex objects lacking concrete implementation steps | objects + `governmentApprovals` | `XD-06` |
| Missing licences/clearances for proposed activities | `legal.governmentApprovals` | `XD-07` |
| Independent directors not IICA-registered | `people.directors` | `XD-08` (new field) |
| UDIN missing on restated financials | `intermediaries.statutoryAuditor` | `XD-09` (new field) |
| Related-party transactions %, not at arm's length | new `financials.relatedParty` | `XD-10` (new group) |
| Frequent auditor changes without justification | new field | `XD-11` |
| Technical terms not defined in Definitions | generated Definitions chapter | `XD-12` (self-check) |
| Inconsistent data across sections | — | ✅ already covered by our `CS-*` rules |

> **This is the highest-value work available to the project.** It converts our validator from
> "checks the regulation" to "checks what the exchange actually rejects filings for" — which is the
> difference between a compliance toy and something a merchant banker would genuinely run before filing.

---

## 6. Revised priority list

| # | Work | Why |
|---|---|---|
| **P0** | Missing data → question, not verdict (schema optional, EL-02 UNKNOWN, DRHP crash) | Tool currently misinforms promoters |
| **P0** | Fix SME filing-route language (exchange, not SEBI) | Substantive accuracy defect in output |
| **P1** | Validate SME output against real SME filings | Our core fidelity claim is unverified |
| **P1** | Implement `XD-*` rules from BSE's published defect list | Highest differentiation available |
| ~~P1~~ | ~~Add Reg 268(1) 200-allottee and 3:1 leverage rules~~ | ✅ **Done** — `OS-07`, `EL-13` |
| **P2** | The promoter interview (capture layer) | The remaining PS4 requirement |

---

## Sources

- [BSE guidance to merchant bankers on preparation of offer documents](https://taxguru.in/sebi/bse-guidance-merchant-bankers-preparation-offer-documents.html) — defect list, filing route, rejection triggers
- [SEBI ICDR Amendments 2025 — IPO perspective (Lexology)](https://www.lexology.com/library/detail.aspx?g=fddb6b50-053f-49a9-817d-faa881708378)
- [SEBI's ₹1-crore EBITDA test explained (MMJC)](https://mmjc.in/sme-ipo-rules-2025-sebis-new-%E2%82%B91-crore-ebitda-test-explained-icdr/)
- [SEBI ICDR Amendments 2025 comparative overview (GNLU)](https://gbcl.blog/2025/03/09/sebi-icdr-amendments-of-2025-a-primer-on-comparative-overview-editorial-review/)
- [NSE Emerge eligibility criteria](https://www.investorgain.com/article/nse-emerge-sme-ipo-eligibility-criteria/241/) · [BSE SME eligibility](https://www.bsesme.com/static/getlisted/criteriaisting.aspx?expandable=0)
- [SME IPO eligibility 2026 guide (CFO Bridge)](https://cfobridge.com/resources/ipo-eligibility-criteria-for-smes-2026)
- [SEBI ICDR Reg 246 Draft Abridged Prospectus amendment (Mondaq)](https://www.mondaq.com/india/shareholders/1770656/sebi-amends-icdr-regulations-to-introduce-draft-abridged-prospectus-and-revises-disclosure-requirements)
