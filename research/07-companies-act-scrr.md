# Companies Act 2013 + SCRA/SCRR Requirements for an Indian SME IPO Prospectus (in addition to SEBI ICDR)

**Research date: 8 July 2026. Position stated as currently in force, including 2024–2026 amendments (Companies (Amendment) Act 2020 changes, SEBI ICDR Amendments of March 2025 and March 2026, and the Securities Contracts (Regulation) Amendment Rules, 2026 notified 13 March 2026).**

**Audience: build team for an automated SME IPO offer-document generation system (BSE SME / NSE Emerge). This report covers the non-ICDR statutory layer that a Draft Prospectus / Prospectus (or DRHP/RHP in a book-built SME issue) must satisfy: Chapter III of the Companies Act 2013, the Companies (Prospectus and Allotment of Securities) Rules 2014 ("PAS Rules"), and the Securities Contracts (Regulation) Act 1956 ("SCRA") / Securities Contracts (Regulation) Rules 1957 ("SCRR").**

---

## 0. Regulatory architecture — who governs what

| Layer | Instrument | What it controls for an SME IPO |
|---|---|---|
| Statute | Companies Act 2013, Chapter III Part I (ss. 23–41) | What a prospectus IS, dating/signing, RoC registration, expert consent, abridged prospectus with application forms, criminal/civil liability for misstatements, listing mandate, separate bank account, allotment mechanics |
| Statute | Companies Act 2013, Chapter III Part II (s. 42) + s. 25 | The boundary between private placement and a (deemed) public offer |
| Rules | PAS Rules 2014 | Forms and procedure: PAS-1 (variation), PAS-3 (return of allotment), PAS-4/5 (private placement only), refund, commission |
| Statute | SCRA 1956 (esp. s. 21, s. 23) | Compliance with listing conditions; penalties |
| Rules | SCRR 1957, Rules 19, 19A | Minimum offer to public (listing precondition) and minimum public shareholding (continuing) |
| Regulations | SEBI ICDR Regulations 2018, Chapter IX (Regs 228–270) + Schedule VI | Content of the offer document (by delegation from s. 26(1)(a)), eligibility, process |
| Regulations | SEBI LODR 2015, Reg 38 | Obliges listed entity to comply with SCRR 19(2)/19A |
| Exchange | BSE SME / NSE Emerge listing criteria, circulars, fee schedules | Additional eligibility, processing/listing fees, in-principle and listing approval |

Key architectural fact: since the Companies (Amendment) Act 2017 (relevant provisions effective **7 May 2018**), the Companies Act no longer prescribes the *contents* of a prospectus — it defers to SEBI. But it still prescribes the *form, execution, registration, liability and process* around the prospectus. An SME prospectus generator therefore needs two compliance checklists: (i) ICDR Schedule VI content, and (ii) the Companies Act/SCRR "wrapper" set out below.

---

## 1. Section 26 — Matters to be stated in prospectus (post-2018 position)

### 1.1 What the 2017 Amendment removed and what survives

Original s. 26(1) contained long lists: clause (a) — 17 items of information (names of officers/bankers/underwriters, dates, capital structure, objects, risk factors, litigation, directors' interests, etc.); clause (b) — financial reports (auditor's reports on P&L and assets/liabilities for 5 preceding financial years, business-acquisition reports); clause (d) — "such other matters as may be prescribed" (implemented by PAS Rules 3–6).

The Companies (Amendment) Act 2017 (s. 8), **effective 7 May 2018** (MCA commencement notification of 7 May 2018), substituted these with a single deferral clause. MCA simultaneously **omitted PAS Rules 3, 4, 5 and 6** via the Companies (Prospectus and Allotment of Securities) Amendment Rules 2018, also dated 7 May 2018 (see Vinod Kothari, "Contents of prospectus to be regulated by SEBI", May 2018).

**What survives in s. 26 today (the entire compliance surface for the generator):**

1. **s. 26(1) chapeau** — every prospectus issued by or on behalf of a public company must be **dated and signed**. The date on a prospectus is deemed the date of publication (s. 26(3) analog carried in the chapeau/practice).
2. **s. 26(1)(a)** — the prospectus shall "state such information and set out such reports on financial information **as may be specified by the Securities and Exchange Board** in consultation with the Central Government". *Proviso:* until SEBI so specifies, the regulations made by SEBI under the SEBI Act 1992 (i.e., ICDR Schedule VI) apply. **Practical effect: ICDR Schedule VI Part A (as applied to SME issues by Chapter IX) IS the statutory content requirement.**
3. **s. 26(1)(b)** — the prospectus shall **make a declaration about compliance with the provisions of the Companies Act** and a statement that **nothing in the prospectus is contrary to the Companies Act 2013, the SCRA 1956 and the SEBI Act 1992** and the rules/regulations thereunder. (This is the statutory root of the "Declaration" page of every SME prospectus — see §7.)
4. **s. 26(2)** — the section does not apply to (a) rights issues to existing members (with or without renunciation rights), and (b) prospectuses relating to securities uniform in all respects with securities already listed and dealt in on a recognised stock exchange.
5. **s. 26(3)** — statements/inclusions required by s. 26 must appear per the section (savings for conditions requiring waiver — the classic "no waiver of compliance" rule).
6. **s. 26(4) — registration with the Registrar (RoC):** *"No prospectus shall be issued by or on behalf of a company... unless on or before the date of its publication, there has been delivered to the Registrar for filing, a copy thereof signed by every person who is named therein as a director or proposed director of the company or by his duly authorised attorney."* → Filing at RoC must precede issue; the RoC copy must carry the signature (or power-of-attorney signature) of **every director and proposed director named in the prospectus**.
7. **s. 26(5) — expert statements:** a prospectus may include a statement purporting to be made by an **expert only if**: (i) the expert **is not and has not been engaged or interested in the formation, promotion or management** of the company; (ii) the expert has given **written consent** to the issue of the prospectus with the statement in the form and context in which it is included; (iii) the expert **has not withdrawn** that consent before delivery of the prospectus copy to the Registrar; and (iv) **a statement to that effect is included in the prospectus**. "Expert" is defined in **s. 2(38)**: includes an engineer, a valuer, a chartered accountant, a company secretary, a cost accountant, and any other person who has the power or authority to issue a certificate in pursuance of any law. (For an SME IPO the practical "experts" are the statutory/peer-reviewed auditor for the restated financials and examination report, and, where used, IPO-grading/valuation professionals; legal counsel typically expressly disclaims expert status.)
8. **s. 26(6)** — the prospectus must **state on its face** that a copy has been delivered to the Registrar under s. 26(4), and **specify the documents attached** to that copy (consents, material contracts as required to be attached).
9. **s. 26(7)** — the Registrar **shall not register** a prospectus unless the s. 26 requirements are complied with and the prospectus is accompanied by the **written consents of all persons named** in it (auditors, bankers, legal advisers, registrar to the issue, lead manager, experts, etc.).
10. **s. 26(8) — 90-day validity:** a prospectus is not valid if issued **more than 90 days after** the date on which the copy was delivered to the Registrar. (Generator rule: issue-open date minus RoC filing date must be ≤ 90 days.)
11. **s. 26(9) — penalty (as amended by Companies (Amendment) Act 2020, effective 21 December 2020):** company — fine **₹50,000 to ₹3,00,000**; every person knowingly a party to the issue of the non-compliant prospectus — fine **₹50,000 to ₹3,00,000**. (The words "imprisonment for a term which may extend to three years or" were omitted by CAA 2020 — issuance-process breaches of s. 26 are now fine-only; misstatement liability under ss. 34/35 is separate and much harsher.)

Sources: [indiacode s. 26](https://www.indiacode.nic.in/show-data?actid=AC_CEN_22_29_00008_201318_1517807327856&sectionId=209&sectionno=26&orderno=28), [ca2013.com s. 26](https://ca2013.com/matters-to-be-stated-in-prospectus/), [Vinod Kothari May 2018](https://vinodkothari.com/2018/05/contents-of-prospectus-to-be-regulated-by-sebi/), [CAA 2020 text (PRS)](https://prsindia.org/files/bills_acts/acts_parliament/2020/Companies%20(Amendment)%20Act,%202020.pdf).

### 1.2 Generator checklist derived from s. 26

- Prospectus dated; signature blocks for **all** directors/proposed directors (with attorney option) — both in the Declaration section and on the RoC-filed copy.
- Cover/inside statement: "A copy of this Prospectus has been delivered to the Registrar of Companies, [state], for filing/registration as required under Section 26(4) of the Companies Act, 2013" + list of documents attached (material contracts and documents referenced in "Material Contracts and Documents for Inspection").
- Expert-consent statements: named consent language for auditor (as "expert" under s. 26(5) read with s. 2(38)) and all named persons under s. 26(7).
- Declaration per s. 26(1)(b) (see §7 for standard wording).
- Validity check: 90-day rule (s. 26(8)).

---

## 2. Section 32 — Red herring prospectus; fixed-price vs book-built SME issues

**s. 32(1):** a company proposing to make an offer of securities **may** issue a red herring prospectus (RHP) prior to the issue of a prospectus. RHP defined (Explanation): a prospectus which does not include complete particulars of the quantum or price of the securities.

**s. 32(2):** the RHP must be **filed with the Registrar at least three days before the opening** of the subscription list and the offer.

**s. 32(3):** the RHP carries the **same obligations as a prospectus** (i.e., ss. 26, 33–36 all bite on the RHP), and any variation between the RHP and the final prospectus must be **highlighted as variations** in the prospectus.

**s. 32(4):** upon closing of the offer, the **prospectus** stating (i) the total capital raised (debt/share capital), (ii) the **closing price** of the securities, and (iii) any other details not included in the RHP, must be **filed with the Registrar and with SEBI**.

SME application: SME IPOs may be **fixed price** (document = "Draft Prospectus" → "Prospectus"; s. 32 not engaged) or **book built** (Draft Red Herring Prospectus → RHP → Prospectus; s. 32 fully engaged — the "3 working days before opening" RoC filing and the post-closure prospectus filing with RoC + SEBI are hard workflow steps). NSE Emerge issues are almost universally book-built; BSE SME permits both. s. 31 (shelf prospectus) is irrelevant to SME equity (available only to SEBI-notified classes, in practice debt issuers).

Source: [ca2013.com s. 32](https://ca2013.com/red-herring-prospectus/).

---

## 3. Section 33 — Abridged prospectus with application forms; penalty

- **s. 2(1)** defines "abridged prospectus" as *a memorandum containing such salient features of a prospectus as may be specified by SEBI by making regulations* → format lives in **ICDR Schedule VI Part E (Annexure I)**, operationalised by SEBI circular "Revised Format of Abridged Prospectus" (October 2021), now consolidated into the **ICDR Master Circular** (current consolidated version dated **9 February 2026**, incorporating circulars up to 31 December 2025 — see NSDL-hosted copy of Master Circular HO/49/14/14(2)2026-CFD).
- **s. 33(1):** *no application form* for purchase of securities of a company may be issued **unless accompanied by an abridged prospectus**. Exceptions (proviso): bona fide underwriting invitations, and securities not offered to the public.
- **s. 33(2):** a copy of the **full prospectus** must be furnished to any person who requests it **before the closing** of the subscription list/offer.
- **s. 33(3) penalty:** company liable to a penalty of **₹50,000 for each default** (per non-compliant form/default; civil penalty, adjudicated by RoC adjudicating officers).
- **2026 interaction:** the SEBI ICDR (Amendment) Regulations 2026 (notified 16 March 2026, in force 21 March 2026) replaced the physical attachment model — application forms must now carry **QR codes and links** to the RHP, abridged prospectus and price-band advertisement, with the abridged prospectus hosted on the websites of the issuer, SEBI, stock exchanges and lead managers; a **draft abridged prospectus** must be filed along with the draft offer document (for SME: Reg 246 amended accordingly). Practitioners treat the QR/link regime as satisfying "accompanied by" in s. 33(1); note this deemed-compliance reading has not been legislatively confirmed — keep the abridged prospectus downloadable/printable from the same form. ([Mondaq on ICDR Amendment 2026](https://www.mondaq.com/india/shareholders/1770656/sebi-amends-icdr-regulations-to-introduce-draft-abridged-prospectus-and-revises-disclosure-requirements), [DMD Advocates](https://www.dmd.law/publications/sebi-strengthens-ipo-framework-with-icdr-amendments-2026/), [ca2013.com s. 33](https://ca2013.com/issue-of-application-forms-for-securities/))

---

## 4. Sections 34, 35, 36 (and 37/38) — Liability for misstatements: exact exposure

### 4.1 s. 34 — Criminal liability

Where a prospectus (includes DRHP/RHP/abridged prospectus — s. 2(70) definition of prospectus covers "any notice, circular, advertisement or other document inviting offers from the public") is issued, circulated or distributed and it **includes any statement which is untrue or misleading in form or context**, or **any inclusion or omission of any matter likely to mislead**, then **every person who authorises the issue of such prospectus** is liable **under s. 447** (fraud).

- **s. 447 quantum:** imprisonment **6 months to 10 years** AND fine of **1x to 3x the amount involved in the fraud**; where the fraud **involves public interest** (a public offer inherently does), the **minimum imprisonment is 3 years**. (The sub-₹10-lakh/1%-of-turnover leniency limb of s. 447 is unavailable where public interest is involved.)
- **Defence (proviso to s. 34):** the person proves the statement/omission was **immaterial**, or that he had **reasonable grounds to believe, and did up to the time of issue of the prospectus believe, that the statement was true** or the inclusion/omission was necessary.
- Who is exposed: every person who "authorises the issue" — in practice **all signing directors, promoters who authorised the issue, and the company**; experts are not "authorisers" merely by consenting (s. 26(5) consent ≠ authorising issue), but face s. 35 civil liability and professional-law consequences.

### 4.2 s. 35 — Civil liability (compensation)

Where a person **subscribes** for securities acting on a misleading statement/inclusion/omission in the prospectus and sustains loss, the following are liable, **without prejudice to s. 36**, to **pay compensation to every person who has sustained such loss**:

- (a) every person who **is a director** at the time of issue of the prospectus;
- (b) every person who **authorised himself to be named** as a director/agreed to become a director (immediately or after an interval);
- (c) every **promoter**;
- (d) every person who has **authorised the issue** of the prospectus (per s. 26(7) consent — but see expert carve-out below);
- (e) every **expert** referred to in s. 26(5) — liability confined to the untrue/misleading statement **purported to be made by him as an expert**.

**Defences — s. 35(2):** (a) consent withdrawn before issue and prospectus issued without his authority/consent; (b) prospectus issued without his knowledge/consent and on becoming aware he gave reasonable public notice; (c) (for reliance on experts) reasonable ground to believe, and belief up to allotment, that the expert was competent, had given and not withdrawn s. 26(5) consent.

**s. 35(3) — fraud escalation:** where it is proved the prospectus was issued **with intent to defraud** applicants or for any fraudulent purpose, **every person in s. 35(1) is personally responsible, without any limitation of liability**, for **all** losses/damages of any subscriber. (Piercing provision: unlimited personal liability of directors/promoters/experts.)

### 4.3 s. 36 — Fraudulently inducing persons to invest

Any person who, **knowingly or recklessly**, makes a false/deceptive/misleading statement, promise or forecast, or dishonestly conceals material facts, to induce another to enter into securities-related agreements → punishable **under s. 447**. Broader than s. 34 (covers roadshow statements, marketing material, oral representations — not just the prospectus).

### 4.4 s. 37 and s. 38

- **s. 37:** a suit or other action under ss. 34/35/36 may be filed by **any person, group of persons or association of persons** affected by the misleading statement — statutory basis for group actions (in addition to s. 245 class actions).
- **s. 38(1):** personation/fictitious/multiple applications → liability under **s. 447**. **s. 38(2): the provisions of s. 38(1) MUST be prominently reproduced in every prospectus and in every application form** — one of the few pieces of literal text the Companies Act still forces into the document. **s. 38(3)-(4):** disgorgement and transfer of gains to IEPF.

Sources: [ca2013.com s. 34](https://ca2013.com/criminal-liability-for-mis-statements-in-prospectus/), [ca2013.com s. 35](https://ca2013.com/civil-liability-for-mis-statements-in-prospectus/), [indiacode s. 35](https://www.indiacode.nic.in/show-data?actid=AC_CEN_22_29_00008_201318_1517807327856&orderno=37).

### 4.5 Liability matrix (for the diligence dashboard)

| Person | s. 34 (criminal, via s. 447) | s. 35 (civil compensation) | s. 35(3) fraud | Notes |
|---|---|---|---|---|
| Company | Yes (authorises issue) | Yes | Yes | Plus s. 26(9) fine ₹50k–3L for process breach |
| Directors (incl. proposed, named) | Yes | Yes — s. 35(1)(a)/(b) | Unlimited personal | Sign prospectus + RoC copy; due-diligence defence available |
| Promoters | Yes if they authorised issue | Yes — s. 35(1)(c), strict | Unlimited personal | No signing requirement, still liable |
| Experts (auditor, valuer, CA, CS, cost accountant, engineer) | Generally no (unless authorised issue) | Yes — s. 35(1)(e), limited to their own statement | Unlimited personal | Must satisfy s. 26(5) independence + written consent |
| Every person authorising issue (e.g., signing KMP) | Yes | Yes — s. 35(1)(d) | Unlimited personal | CFO/CS sign the Declaration in practice |

---

## 5. Sections 23(1)(a), 24, 25, 39, 40, 42 — the rest of the statutory wrapper

### 5.1 s. 23(1)(a) — the gateway

*A public company may issue securities — (a) to public through prospectus ("public offer") by complying with the provisions of Part I of Chapter III.* Explanation: **"public offer" includes IPO, FPO and an offer for sale (OFS) of securities to the public by existing shareholders through issue of a prospectus.** Consequences for SME pipeline: (i) the issuer **must be a public company** — private companies must first convert (alter AoA, name change, ≥3 directors, ≥7 members) before filing; (ii) an OFS component in an SME IPO is itself a "public offer" and rides on the same prospectus (note ICDR March-2025 SME caps: OFS ≤ 20% of issue size; each selling shareholder ≤ 50% of pre-issue holding).

### 5.2 s. 24 — SEBI's jurisdiction

Issue and transfer of securities (and dividend non-payment) for **listed companies and companies which intend to get their securities listed** are administered by **SEBI** (s. 24(1)(a)); prospectus-registration functions remain with the RoC/Central Government (proviso). This is the statutory basis for ICDR governing the SME offer document while RoC handles s. 26(4)-(7) registration.

### 5.3 s. 25 — Deemed prospectus

Where a company allots/agrees to allot securities with a view to their being **offered for sale to the public**, the document by which the offer for sale is made is **deemed a prospectus** by the company, and all prospectus content/liability rules (ss. 26, 34–36) apply, with modifications (s. 25(3)-(4): the offering persons sign, etc.). Relevant if any SME structure routes an offer through an intermediary; also the anti-avoidance backstop behind s. 42's 6-month/renunciation tests.

### 5.4 s. 39 — Allotment mechanics

- **s. 39(1):** no allotment unless the **minimum subscription stated in the prospectus** has been subscribed and application money received. (For SME issues, ICDR Chapter IX requires **100% underwriting** (Reg 260, merchant banker to underwrite ≥15% on own account) and minimum subscription of 100% of the offer, plus **minimum allottees: 50** (post-March-2025: minimum application size **₹2 lakh / 2 lots**).)
- **s. 39(2):** application money ≥ **5% of nominal amount** or such other percentage/amount as SEBI specifies.
- **s. 39(3) + PAS Rule 11:** if minimum subscription not received **within 30 days** of issue of the prospectus (or SEBI-specified period), application money must be refunded **within 15 days from closure of the issue**; directors/officers in default are **jointly and severally liable with 15% p.a. interest** (Rule 11(2)).
- **s. 39(4) + PAS Rule 12:** **return of allotment in Form PAS-3 within 30 days** of allotment, with the certified list of allottees (name, address, occupation, securities allotted). **PAS-3 is filed for the IPO allotment itself** — a hard post-issue workflow step before listing/trading approval (exchanges ask for PAS-3 evidence).
- **s. 39(5) penalty:** company and officer in default — **₹1,000 per day of default up to ₹1,00,000**.

### 5.5 s. 40 — Securities to be dealt in stock exchanges

- **s. 40(1):** every company making a public offer must, **before making the offer**, make an application to one or more recognised stock exchanges and **obtain permission** for the securities to be dealt with there. (For an SME IPO: the in-principle approval of BSE SME / NSE Emerge; the exchange is also the post-issue listing approver.)
- **s. 40(2):** the prospectus **must state the name(s) of the stock exchange(s)** where the securities are proposed to be dealt with. (Cover-page statement in every SME prospectus.)
- **s. 40(3):** all application monies must be kept in a **separate bank account with a scheduled bank**, and used only for (a) adjustment against allotment where listing permission granted, or (b) refund where the company cannot allot. (Operationally implemented via ASBA/UPI-block under SEBI rules, but the statutory statement is still made in the prospectus and the public-issue account/monitoring flows from it.)
- **s. 40(4):** conditions purporting to waive compliance are void.
- **s. 40(5) punishment (as amended by CAA 2020, effective 21.12.2020):** company — fine **₹5,00,000 to ₹50,00,000**; every officer in default — fine **₹50,000 to ₹3,00,000** (imprisonment up to 1 year **omitted** by CAA 2020).
- **s. 40(6) + PAS Rule 13 — underwriting commission:** a company may pay commission in connection with subscription **only if**: authorised by the articles; paid out of proceeds of the issue or profits; **≤ 5% of the price of shares** (or lower rate in articles) for shares (≤ 2.5% for debentures); and the prospectus **discloses** the names of underwriters, the rate/amount of commission and the number of securities underwritten firm; no commission on securities not offered to the public. Directly relevant since SME issues are 100% underwritten — the underwriting section of the prospectus must satisfy Rule 13 disclosure, not just ICDR.

Sources: [ca2013.com s. 40](https://ca2013.com/securities-to-be-dealt-with-in-stock-exchanges/), [CAA 2020 (PRS)](https://prsindia.org/files/bills_acts/acts_parliament/2020/Companies%20(Amendment)%20Act,%202020.pdf).

### 5.6 s. 42 — Private placement boundary (why it matters to an IPO tool)

- Private placement only through a **private placement offer-cum-application (Form PAS-4)** to identified persons; **maximum 200 persons per financial year** (aggregate, excluding QIBs and ESOP allottees; count per security class) — Rule 14 of PAS Rules.
- Offer/invitation **to more than the prescribed number is deemed a public offer**, attracting the full Part I Chapter III + SCRA + SEBI Act machinery (s. 42(11) read with Rule 14; i.e., prospectus, listing, s. 26 registration).
- No fresh offer unless prior offer completed/withdrawn (s. 42(5)); money only via banking channels, kept in separate bank account (s. 42(6)); **no public advertisement or media/marketing** of the offer (s. 42(7)); allotment within **60 days** or refund with **12% p.a.** interest (s. 42(6)); **PAS-3 within 15 days** of private-placement allotment (s. 42(8)/Rule 14 — note: 15 days for private placement vs 30 days for public allotment under s. 39(4)); record of offerees in **Form PAS-5**.
- **Penalty (s. 42(10)):** company, promoters and directors — up to **the amount raised or ₹2 crore, whichever is LOWER**, plus refund of all monies with interest within 30 days of the penalty order. Advertising breach (s. 42(7)) has the same cap.
- Relevance to the generator: (i) **pre-IPO placements** (common in SME deals between DRHP and issue) must be run under s. 42/PAS-4/PAS-5 and disclosed in the offer document's capital-structure section; (ii) any solicitation of >200 persons without a prospectus poisons the offer as a deemed public offer; (iii) ICDR restricts changes in issue size after filing without re-filing.

Sources: [ca2013.com s. 42](https://ca2013.com/offer-or-invitation-for-subscription-of-securities-on-private-placement/), [ClearTax s. 42](https://cleartax.in/s/private-placement-section-42-companies-act-2013).

---

## 6. PAS Rules 2014 — which rules/forms actually apply to an SME IPO

| Rule | Status / content | IPO relevance | Form |
|---|---|---|---|
| Rules 3–6 (prospectus information, financial reports, other matters, period) | **OMITTED w.e.f. 7 May 2018** | Content now solely ICDR Schedule VI | — |
| Rule 7 (+ s. 27) | Variation in terms of contracts or objects stated in prospectus: **special resolution via postal ballot**; dissenting shareholders exit per SEBI (ICDR Reg 59/Chapter IX analog); advertisement of notice | Post-IPO objects change; the "Objects" section should be drafted knowing variation requires SR + exit offer | **PAS-1** (advertisement, published simultaneously with dispatch of postal ballot notices) |
| Rule 8 | Offer of sale of shares by members (s. 28) — OFS mechanics | If SME IPO has OFS component: selling shareholders authorise; deemed prospectus rules | — |
| Rule 9 / s. 29 | Public offer securities **only in dematerialised form** (Depositories Act); promoters' entire holding to be demat before offer (ICDR requires demat of promoter holdings pre-filing) | Demat is a filing precondition; disclose ISIN/depository arrangements | — |
| Rule 11 | Refund of application money if minimum subscription not received (15 days after the 30-day window; 15% p.a. interest, officers jointly liable) | Refund/unblocking language in prospectus | — |
| Rule 12 | **Return of allotment within 30 days** with certified allottee list; contracts for non-cash consideration stamped and attached | **The** post-allotment RoC filing for the IPO | **PAS-3** |
| Rule 13 | Commission limits and prospectus disclosure (see §5.5) | Underwriting section content | — |
| Rule 14 | Private placement procedure, 200-person cap, PAS-4/PAS-5 | Pre-IPO placements only; **not** for the public offer | **PAS-4, PAS-5** |

Also filed around an IPO (outside PAS Rules): **MGT-14** (s. 62(1)(c)/s. 23 board & special resolutions approving the issue and the prospectus), **GNL-2** (the prospectus/RHP itself delivered to RoC — see §9), **SH-7/PAS-3** capital updates, and **DIR-12** where board changes occur pre-filing.

Sources: [ca2013.com PAS Rule 7](https://ca2013.com/rule-7-companies-prospectus-and-allotment-of-securities-rules2014/), [ibclaw PAS Rules text](https://ibclaw.in/the-companies-prospectus-and-allotment-of-securities-rules-2014/), [AUBSP PAS Rules](https://www.aubsp.com/prospectus-allotment-securities-rules-2014/).

---

## 7. Declaration, signing and material-contracts inspection

### 7.1 The Declaration page (statutory root: s. 26(1)(b); format: ICDR Schedule VI)

Every SME prospectus ends with a Declaration in substantially this form (Schedule VI-conformant market wording):

> "We hereby certify and declare that all relevant provisions of the Companies Act, 2013 and the guidelines/regulations issued by the Government of India or the guidelines/regulations issued by the Securities and Exchange Board of India, established under Section 3 of the Securities and Exchange Board of India Act, 1992, as the case may be, have been complied with and no statement made in this Prospectus is contrary to the provisions of the Companies Act, 2013, the Securities Contracts (Regulation) Act, 1956, the Securities and Exchange Board of India Act, 1992 or the rules made or guidelines or regulations issued thereunder, as the case may be. We further certify that all statements in this Prospectus are true and correct."

- **Signed by ALL directors** (each named director signs individually — this mirrors s. 26(4)'s requirement that the RoC copy be signed by every director/proposed director or duly authorised attorney), **and by the Chief Financial Officer and the Company Secretary & Compliance Officer** (ICDR practice; the KMP signatures are SEBI-driven, the all-director signatures are Companies-Act-driven).
- Selling shareholders (OFS) sign a separate certification limited to statements about themselves and their shares.
- A director may sign through a **duly authorised attorney** (s. 26(4)) — the PoA must be attached to the RoC filing; disclose in the Declaration.

### 7.2 Material contracts and documents for inspection

- ICDR Schedule VI requires a **"Material Contracts and Documents for Inspection"** section: copies of material contracts (issue agreement, underwriting/market-making agreements, registrar agreement, banker/sponsor-bank agreements, tripartite agreements with NSDL/CDSL, market making agreement with the market maker/nominated investor) and material documents (COI/MoA/AoA, board/shareholder resolutions, auditor consents and reports, exchange in-principle approvals, s. 26(5) expert consents) must be **available for inspection at the registered office** (and, current practice, on the issuer's website) **from date of the prospectus until the issue closing date**.
- Companies Act hooks: **s. 26(6)** (prospectus states what documents are attached to the RoC copy) and **s. 26(7)** (RoC registers only with all named-person consents). The CA-1956 s. 60 practice of physically endorsing material contracts on the registrar's copy survives as the GNL-2 attachment set: consents + material contracts + declaration.

---

## 8. SCRA / SCRR — listing preconditions and continuing obligations

### 8.1 SCRA anchors

- **SCRA s. 21:** where securities are listed, the company **shall comply with the conditions of the listing agreement** (today: LODR + exchange requirements). **SCRA s. 23** penalises contraventions (up to ₹25 crore / imprisonment up to 10 years under s. 23(2) for certain breaches; SEBI adjudication under ss. 23A–23H).
- **SCRR Rule 19(1):** the listing application to the exchange must be accompanied by prescribed documents — MoA/AoA, **copies of prospectuses/statements in lieu**, specimen certificates, capital history, agreements etc. (the exchange listing-application checklist implements this).
- **SCRR Rule 19(7):** SEBI may relax any of Rule 19's requirements (historically the source of SME-platform accommodations and institutional-platform carve-outs).

### 8.2 SCRR Rule 19(2)(b) — minimum offer to the public (**as substituted by the Securities Contracts (Regulation) Amendment Rules, 2026, notified 13 March 2026**)

Rule 19(2)(b) prescribes the minimum percentage/value of each class of equity shares (or convertible debentures) that must be **offered and allotted to the public under an offer document** as a listing precondition. Current tiers (post-issue capital computed at offer price — Explanation to the Rule):

| Post-issue capital (at offer price) | Minimum offer & allotment to public | MPS build-up obligation (Rule 19A) |
|---|---|---|
| ≤ ₹1,600 crore | **at least 25%** | Maintain 25% (no build-up needed) |
| > ₹1,600 cr and ≤ ₹4,000 cr | shares equal to **₹400 crore** in value | 25% within **3 years** of listing |
| > ₹4,000 cr and ≤ ₹50,000 cr | **at least 10%** | 25% within **3 years** |
| > ₹50,000 cr and ≤ ₹1,00,000 cr | **₹1,000 crore AND at least 8%** | 25% within **5 years** |
| > ₹1,00,000 cr and ≤ ₹5,00,000 cr | **₹6,250 crore AND at least 2.75%** | 15% in 5 yrs & 25% in 10 yrs (if <15% at listing); 25% in 5 yrs (if ≥15%) |
| > ₹5,00,000 cr | **₹15,000 crore AND at least 2.5%** | same as previous tier |

(The pre-13-March-2026 regime — 25% / ₹400cr+? / 10% for >₹4,000cr / ₹5,000cr+5% for >₹1,00,000cr — is superseded; use the table above for any 2026+ filing.)

**Application to SME listings:** an SME issuer's post-issue **face-value capital is capped at ₹25 crore** (ICDR Reg 229) and post-issue market capitalisation is far below ₹1,600 crore ⇒ SME IPOs always fall in the **first band: minimum 25% of the post-issue capital must be offered AND allotted to the public**. ICDR Chapter IX and the exchanges (BSE SME/NSE Emerge listing criteria) apply Rule 19(2)(b)(i) directly — a generator validation rule: `offer_to_public_shares / post_issue_shares >= 25%` (the market-maker reservation counts within the offer; promoter/promoter-group allotments do not count as "public").

Sources: [Trilegal on SCRR Amendments 2026](https://trilegal.com/knowledge_repository/trilegal-update-revisiting-minimum-public-shareholding-and-minimum-public-offer-requirements-the-scrr-amendments-2026/), [Taxmann SCRR Amendment 2026](https://www.taxmann.com/post/blog/scrr-amendment-new-ipo-public-offer-norms), [AZB](https://www.azbpartners.com/bank/securities-contracts-regulation-amendment-rules-2026/), [MMJC](https://mmjc.in/big-ipos-just-got-easier-understanding-the-2026-amendment-to-scrr-rule-19-and-its-impact-on-the-indian-ipo-market/), [SCRR consolidated (SEBI)](https://www.sebi.gov.in/sebi_data/attachdocs/1399433501593.pdf).

### 8.3 SCRR Rule 19A — minimum public shareholding (MPS), and SME position

- **Rule 19A(1):** every listed company (other than exempted PSUs/IFSC-listed entities) shall **maintain public shareholding of at least 25%**. Companies listed with less than 25% under the tiered Rule 19(2)(b) must build up per the timelines in the table above (as amended 13 March 2026).
- **Rule 19A(2):** if public shareholding **falls below 25%** at any time, restore within **a maximum of 12 months** (methods per SEBI circular on MPS methods — OFS, QIP, rights/bonus to public, sale by promoters into the market, etc.).
- **CIRP companies (Rules 19A(4)-(5)):** post-resolution relisting — minimum 5% at relisting, 10% within 12 months, 25% within 3 years (2021 recalibration).
- **IFSC listings:** MPS reduced to **10%** (2026 Amendment).
- **One-time relief:** entities whose MPS compliance deadlines fall between **1 April and 30 September 2026** get a penalty-suspension window (2026 Amendment transition).
- **SME-listed companies: there is NO SME carve-out in Rule 19A** — the 25% MPS applies from listing (they list at ≥25% public by construction) and continuously thereafter; **LODR Reg 38** makes Rule 19(2)/19A compliance a listing obligation. Post-IPO events that dilute public holding below 25% (e.g., preferential allotments to promoters, mergers) trigger the 12-month restoration duty. On migration to the main board (post-issue face-value capital exceeding ₹25 crore / Reg 277 route), the 25% MPS continues.

Sources: [indiankanoon Rule 19A](https://indiankanoon.org/doc/96433855/), [ca2013.com LODR Reg 38](https://ca2013.com/lodr-regulation-38/), [Taxguru MPS implications](https://taxguru.in/sebi/implications-compliance-minimum-public-shareholding-requirements.html), Trilegal (above).

---

## 9. Fees and stamp duty on prospectus/IPO filings

### 9.1 RoC (MCA) filing — the prospectus itself

- The prospectus/RHP is delivered to the RoC as an attachment to **eForm GNL-2** (there is no dedicated prospectus eForm; GNL-2 under Rule 12(2) of the Companies (Registration Offices and Fees) Rules 2014 is the vehicle for "filing of prospectus and other documents"). Processed non-STP by the RoC.
- **Fee:** the normal document-filing fee by authorised capital — ₹200 (< ₹25 lakh... slabs) up to **₹500 (₹25 lakh–₹1 crore)** and **₹600 (≥ ₹1 crore)**. Most SME issuers (authorised capital ≥ ₹1 crore) pay **₹600 per GNL-2**. MGT-14 and PAS-3 carry the same slab-based normal fees (plus additional fees on delay).
- **No stamp duty is payable on the prospectus document itself** — a prospectus is not a chargeable instrument under the Indian Stamp Act 1899.

Sources: [GNL-2 instruction kit (MCA)](https://www.mca.gov.in/MCA21/dca/help/instructionkit/NCA/Form_GNL-2_help.pdf), [Legal Suvidha GNL-2 2026](https://legalsuvidha.com/blog/understanding-eform-gnl-2), [ca2013.com Registration Offices & Fees Rule 12](https://ca2013.com/rule-12-companies-registration-offices-and-fees-rules-2014/).

### 9.2 SEBI fees — ICDR Schedule III; SME position

- **Main-board issues:** at the time of filing the draft offer document with SEBI (Reg 25 read with **Schedule III** of ICDR 2018), fees are payable: issue size **≤ ₹10 crore → flat ₹1,00,000**; **> ₹10 crore and ≤ ₹5,000 crore → 0.1% of issue size**; higher slabs for mega issues. (ICDR-2009 lineage: Schedule IV; in ICDR 2018 the fee schedule is Schedule III.)
- **SME issues (Chapter IX, Reg 246):** the draft offer document (plus, since 21 March 2026, the **draft abridged prospectus**) is filed **with the SME exchange(s)** (with lead managers' due-diligence certificate — Form A of Schedule V — and the additional confirmations in Form G of Schedule V, including a site-visit report); a **copy is furnished to SEBI (soft copy) for records — SEBI does not issue observations on SME offer documents**; the exchange gives in-principle approval. The DRHP/Draft Prospectus must be **made public for comments for at least 21 days**, and — per the March 2025 amendment — the issuer must make a **public announcement (in one English, one Hindi national and one regional newspaper) within two working days of filing**, carrying a **QR code/link** to the document, with the 21-day comment clock running from that announcement; lead managers file the comments received and their responses with the exchange. Some market checklists reference Schedule III fees being tendered with the SEBI copy; multiple SME practitioners state no SEBI vetting charge applies to SME filings — **verify the current Schedule III table (whether it covers Reg 246 filings) before hard-coding a SEBI fee line-item for SME (open question §11).**
- The final offer document is filed with the **RoC first (s. 26/32), then with SEBI and the SME exchange** through the lead manager.

Sources: [ipoplatform SME issuance conditions](https://www.ipoplatform.com/sme-ipo-eligibility-criteria/issuance-conditions-and-procedure), [lawrbit SME IPO procedure](https://www.lawrbit.com/companies-act-procedures/sme-ipo-procedure-steps-eligibility-listing/), [Mondaq ICDR 2026](https://www.mondaq.com/india/shareholders/1770656/sebi-amends-icdr-regulations-to-introduce-draft-abridged-prospectus-and-revises-disclosure-requirements), [AM Shardul alert on ICDR 2025](https://www.amsshardul.com/wp-content/uploads/2025/03/Alert-CM-SEBI-ICDR-Amendment-Regulations-March-2025.pdf).

### 9.3 Exchange fees (indicative — confirm against live fee circulars at build time)

- **NSE Emerge:** processing fee for in-principle approval ≈ **₹25,000** (+GST) (NSE "Listing Fees — SME & ITP" page; fee schedule updated effective 1 November 2023); initial/one-time listing fee ≈ **₹50,000**; annual listing fees per NSE SME slab (FY 2025-26 schedule published).
- **BSE SME:** one-time listing fee ≈ **₹50,000**; **annual listing fee: higher of ₹25,000 or 0.01% of full market capitalisation** (market cap at 31 March closing) (BSE listing-fees page); BSE SME also levies a draft-offer-document processing fee (amount varies by circular — confirm).
- **1% security deposit ABOLISHED:** the former requirement to deposit 1% of the issue size with the designated stock exchange (ICDR Regs 38 (main board) and 259 (SME)) was **deleted by the SEBI ICDR amendment gazetted 17/18 May 2024** (following the Expert Committee's January 2024 interim recommendations). Do not include the 1% deposit in cost models or in the offer-document "deposit" boilerplate.

Sources: [NSE SME listing fees](https://www.nseindia.com/companies-listing/raising-capital-sme-itp-public-issues-listing-fees), [BSE listing fees](https://www.bseindia.com/Static/about/listing_fees.aspx), [Bathiya on 1% deposit removal](https://www.bathiyalegal.com/post/sebi-scraps-1-mandatory-security-deposit-for-public-issues), [LexComply](https://lexcomply.com/blog/sebi-abolishes-1-security-deposit-requirement-for-public-issues/).

### 9.4 Stamp duty on the issue (allotment) — Indian Stamp Act 1899 as amended by Finance Act 2019 (effective 1 July 2020)

- **Issue of securities (other than debentures): 0.005% of the issue price**, uniform across India, levied once, **collected by the depository** (issuance in demat — mandatory for public offers under s. 29 CA 2013) on the allotment records; for exchange-traded transactions the exchange/clearing corporation collects. The issuer funds the duty; typically shown in issue expenses.
- Transfers: 0.015% (delivery) / 0.003% (non-delivery) — secondary-market, not an IPO cost.
- **Friction note (Dec 2025):** some States have begun demanding stamp duty on allotments already dutied under the central collection mechanism (see Vinod Kothari, "Dilemma of Duty", Dec 2025) — a live dispute, flag in issue-expense assumptions.

Sources: [PIB press release 1 July 2020](https://www.pib.gov.in/PressReleasePage.aspx?PRID=1635399), [PwC note](https://www.pwc.in/assets/pdfs/news-alert-tax/2020/pwc_news_alert_3_july_2020_stamp_duty_on_securities_transactions_effective_from_1_july_2020.pdf), [Vinod Kothari Dec 2025](https://vinodkothari.com/2025/12/state-demands-stamp-duties-already-paid-as-per-central-law/).

---

## 10. Traceability: which standard prospectus/abridged-prospectus statements come from where

For the generator's citation engine — each boilerplate block mapped to its legal source:

| Standard statement (as appears in SME offer documents / abridged prospectus) | Source of obligation |
|---|---|
| "ISSUER'S ABSOLUTE RESPONSIBILITY — The Issuer, having made all reasonable inquiries, accepts responsibility for and confirms that this Prospectus contains all information with regard to the Issuer and the Issue, which is material..., that the information is true and correct in all material aspects and is not misleading..., and that there are no other facts, the omission of which makes this Prospectus as a whole or any information misleading in any material respect." | **SEBI ICDR** — Schedule VI Part A cover-page format (and abridged prospectus format, Master Circular Annexure). *Not* a Companies Act clause — though it operationalises the ss. 34/35 standard. |
| "GENERAL RISK — Investment in equity involves a degree of risk... investors must rely on their own examination... The securities have not been recommended or approved by SEBI, nor does SEBI guarantee the accuracy or adequacy of the contents..." | **SEBI ICDR** — Schedule VI cover-page format. |
| SEBI Disclaimer clause / SME Exchange (BSE SME / NSE Emerge) disclaimer clause | **SEBI ICDR** Schedule VI + exchange in-principle approval letter conditions. |
| "Any person who makes or abets making of an application in a fictitious name... or otherwise induces... shall be liable for action under Section 38(1) of the Companies Act, 2013" (reproduced prominently) | **Companies Act s. 38(2)** — mandatory reproduction in every prospectus AND every application form. |
| Declaration: "all relevant provisions of the Companies Act, 2013 and the regulations of SEBI have been complied with, and no statement made in this Prospectus is contrary to the Companies Act 2013, the SCRA 1956 or the SEBI Act 1992..." — signed by all directors + CFO + CS | **Companies Act s. 26(1)(b)** (content of declaration) + **s. 26(4)** (every director signs the RoC copy) + ICDR Schedule VI (format, KMP signatures). |
| "A copy of this Prospectus has been delivered to the RoC for registration/filing as required under Section 26(4)... The following documents are attached to the copy..." | **Companies Act s. 26(4) & 26(6)**. |
| Expert consent statements ("...has given and not withdrawn its written consent to the inclusion of its report/statement in the form and context in which it appears...") | **Companies Act s. 26(5) & 26(7)** (+ ICDR consent requirements). |
| Statement naming BSE SME / NSE Emerge as the exchange where securities are proposed to be listed; "in-principle approval received on..." | **Companies Act s. 40(1)-(2)** (+ ICDR cover-page format). |
| Application-money / separate bank account / public issue account statements; refund and unblocking commitments | **Companies Act s. 40(3)** and **s. 39(3)** + PAS Rule 11 (+ SEBI ASBA/UPI circulars in the Master Circular). |
| Minimum subscription / minimum allottees / underwriting ("this issue is 100% underwritten...") with underwriter names, commission, firm-underwritten quantity | s. 39(1) + **s. 40(6)/PAS Rule 13** (disclosure of commission) + ICDR Chapter IX Reg 260 (100% underwriting, 15% merchant-banker own account) & minimum 50 allottees. |
| "The Issue is being made in terms of Rule 19(2)(b)(i) of the SCRR read with Regulation 253 of the SEBI ICDR Regulations, wherein at least 25% of the post-issue paid-up capital is offered to the public" (percentage-of-offer statement in Issue Structure / Issue Procedure) | **SCRR Rule 19(2)(b)** (first band, ≤ ₹1,600 crore) — as substituted 13 March 2026. |
| 90-day validity language / "this Prospectus is valid until..." | **Companies Act s. 26(8)**. |
| Highlighted changes between DRHP/RHP and Prospectus; post-closure filing of Prospectus with RoC & SEBI showing capital raised and closing price | **Companies Act s. 32(3)-(4)** (book-built issues). |
| QR code on application form linking to RHP/abridged prospectus/price-band ad; abridged prospectus contents | **Companies Act s. 33(1)** (abridged prospectus must accompany form; penalty ₹50,000/default) + s. 2(1) (SEBI specifies salient features) + **ICDR (Amendment) 2026** (QR/link regime, draft abridged prospectus with DRHP) + Master Circular format. |
| Material Contracts and Documents for Inspection section | ICDR Schedule VI (inspection at registered office until issue closure) + **s. 26(6)-(7)** (attachments/consents to RoC copy). |

---

## 11. Open questions / items to verify before hard-coding

1. **SEBI Schedule III fee for SME filings:** conflicting secondary sources — some checklists tender Schedule III fees with the SEBI copy of an SME draft offer document; most practitioner guides say no SEBI vetting fee applies because SEBI issues no observations on SME issues (Reg 246). Verify against the current text of ICDR Schedule III (whether its fee table references Reg 246 filings) or with the exchanges before building the fee calculator.
2. **Exact current exchange fee amounts** (BSE SME DRHP processing fee; NSE Emerge processing fee ₹25,000 figure; annual listing fee slabs FY 2026-27) — pull the live BSE SME and NSE Emerge fee circulars; figures above are indicative from exchange pages/aggregators.
3. **s. 33(1) vs QR-code regime:** whether a QR code/link legally satisfies "accompanied by an abridged prospectus" has not been tested; conservative design keeps a print-on-demand abridged prospectus bound to the form.
4. **Effective-date nuance of the March 2025 ICDR SME amendments:** gazette notification dated 3 March 2025; secondary sources cite publication/effect on 4 or 8 March 2025 — immaterial for 2026 filings but pin the date if generating historical compliance notes.
5. **State stamp-duty double-demand dispute** (Dec 2025, e.g., Maharashtra demands on allotments already dutied centrally at 0.005%) — monitor; affects issue-expense disclosure.
6. **Monitoring agency threshold for SME:** March 2025 amendment set it at issue size > **₹50 crore** (Reg 262(1), reduced from ₹100 crore), with statutory-auditor certification below that — one aggregator reported ₹20 crore; the ₹50 crore figure is corroborated by GNLU/Juris summaries but confirm Reg 262(1) text in the compiled ICDR.
7. **Rule 19(2)(b) "offered and allotted":** the 25% must be both offered and allotted to the public — confirm the treatment of the market-maker reservation within "public" for the validation engine against the exchanges' basis-of-allotment formats.

---

## 12. Consolidated key numbers (quick reference)

| Item | Value | Source |
|---|---|---|
| Prospectus content authority | SEBI (ICDR Sch VI) | s. 26(1)(a), CAA 2017, w.e.f. 7.5.2018 |
| RoC copy signatories | Every director/proposed director (or attorney) | s. 26(4) |
| Prospectus validity | 90 days from RoC delivery | s. 26(8) |
| s. 26 breach fine | ₹50k–₹3L (company & knowing parties; no imprisonment since 21.12.2020) | s. 26(9), CAA 2020 |
| RHP RoC filing | ≥ 3 days before opening | s. 32(2) |
| Abridged prospectus default penalty | ₹50,000 per default | s. 33(3) |
| Misstatement (criminal) | s. 447: 6 months–10 years + fine 1–3x; min 3 years (public interest) | s. 34 |
| Misstatement (civil) | Compensation; unlimited personal liability if fraudulent intent | s. 35, 35(3) |
| Personation warning | Must be reproduced in prospectus + application form | s. 38(2) |
| Minimum application money | ≥ 5% of nominal | s. 39(2) |
| PAS-3 (public issue) | Within 30 days of allotment | s. 39(4), PAS Rule 12 |
| s. 40 breach | Company ₹5L–₹50L; officer ₹50k–₹3L (no imprisonment since 21.12.2020) | s. 40(5), CAA 2020 |
| Underwriting commission cap (shares) | 5% of price (or lower per articles); prospectus disclosure mandatory | s. 40(6), PAS Rule 13 |
| Private placement cap | 200 persons/FY (excl. QIB/ESOP); penalty ≤ amount raised or ₹2 cr (lower) | s. 42, PAS Rule 14 |
| SME minimum offer to public | 25% (post-issue capital ≤ ₹1,600 cr band) | SCRR 19(2)(b)(i), subst. 13.3.2026 |
| MPS | 25% continuing; 12-month cure on breach; applies to SME | SCRR 19A; LODR Reg 38 |
| SEBI fee (main board reference) | ₹1L flat ≤ ₹10 cr; 0.1% for > ₹10 cr–≤ ₹5,000 cr | ICDR Sch III |
| GNL-2 RoC fee | ₹600 (auth. capital ≥ ₹1 cr) | Registration Offices & Fees Rules 2014 |
| Stamp duty on allotment | 0.005% of issue price, via depository | Indian Stamp Act (Fin. Act 2019), w.e.f. 1.7.2020 |
| 1% exchange security deposit | Abolished (Regs 38/259 deleted, May 2024) | ICDR amendment, gazetted 17/18.5.2024 |
| SME EBITDA eligibility | Operating profit ≥ ₹1 cr in 2 of 3 preceding FYs | ICDR Amendment 2025 (Reg 229), w.e.f. Mar 2025 |
| SME OFS caps | OFS ≤ 20% of issue; seller ≤ 50% of holding | ICDR Amendment 2025 |
| SME GCP cap | ≤ 15% of issue size or ₹10 cr (lower); no promoter-loan repayment from proceeds | ICDR Amendment 2025 |
| SME min application | ₹2 lakh (2 lots) | ICDR Amendment 2025 |
| SME monitoring agency | Issue size > ₹50 cr (Reg 262(1)) | ICDR Amendment 2025 |
| SME DRHP public comments | ≥ 21 days from public announcement (newspapers + QR) | ICDR Amendment 2025 (Reg 246) |
| Draft abridged prospectus with DRHP; QR on application forms | Required | ICDR Amendment 2026, w.e.f. 21.3.2026 |

---

## 13. Sources (primary and secondary)

1. India Code — Companies Act 2013, s. 26: https://www.indiacode.nic.in/show-data?actid=AC_CEN_22_29_00008_201318_1517807327856&sectionId=209&sectionno=26&orderno=28
2. CAIRR (ca2013.com) — ss. 26, 32, 33, 34, 35, 40, 42; PAS Rules; LODR Reg 38: https://ca2013.com/matters-to-be-stated-in-prospectus/ ; https://ca2013.com/red-herring-prospectus/ ; https://ca2013.com/issue-of-application-forms-for-securities/ ; https://ca2013.com/criminal-liability-for-mis-statements-in-prospectus/ ; https://ca2013.com/civil-liability-for-mis-statements-in-prospectus/ ; https://ca2013.com/securities-to-be-dealt-with-in-stock-exchanges/ ; https://ca2013.com/offer-or-invitation-for-subscription-of-securities-on-private-placement/ ; https://ca2013.com/rule-7-companies-prospectus-and-allotment-of-securities-rules2014/ ; https://ca2013.com/lodr-regulation-38/
3. Companies (Amendment) Act, 2020 (No. 29 of 2020) — PRS: https://prsindia.org/files/bills_acts/acts_parliament/2020/Companies%20(Amendment)%20Act,%202020.pdf
4. Vinod Kothari Consultants — "Contents of prospectus to be regulated by SEBI — MCA omits Rules under Act, 2013" (May 2018): https://vinodkothari.com/2018/05/contents-of-prospectus-to-be-regulated-by-sebi/
5. Trilegal — "Revisiting minimum public shareholding and minimum public offer requirements: The SCRR Amendments, 2026": https://trilegal.com/knowledge_repository/trilegal-update-revisiting-minimum-public-shareholding-and-minimum-public-offer-requirements-the-scrr-amendments-2026/
6. Taxmann — "SCRR Amendment | New IPO Public Offer Norms": https://www.taxmann.com/post/blog/scrr-amendment-new-ipo-public-offer-norms
7. AZB & Partners — Securities Contracts (Regulation) Amendment Rules, 2026: https://www.azbpartners.com/bank/securities-contracts-regulation-amendment-rules-2026/
8. MMJC — "Big IPOs Just Got Easier: 2026 Amendment to SCRR Rule 19": https://mmjc.in/big-ipos-just-got-easier-understanding-the-2026-amendment-to-scrr-rule-19-and-its-impact-on-the-indian-ipo-market/
9. SCRR 1957 consolidated (SEBI): https://www.sebi.gov.in/sebi_data/attachdocs/1399433501593.pdf ; Rule 19A (Indian Kanoon): https://indiankanoon.org/doc/96433855/
10. SEBI — ICDR (Amendment) Regulations, 2025 (gazette page, Mar 2025): https://www.sebi.gov.in/legal/regulations/mar-2025/securities-and-exchange-board-of-india-issue-of-capital-and-disclosure-requirements-amendment-regulations-2025_92539.html
11. Shardul Amarchand Mangaldas — "SEBI ICDR Amendments, 2025 — Key Takeaways from an IPO Perspective": https://www.amsshardul.com/wp-content/uploads/2025/03/Alert-CM-SEBI-ICDR-Amendment-Regulations-March-2025.pdf
12. Transique Advisors — "SEBI Tightens SME IPO Regulations, 3 March 2025": https://www.transiqueadvisors.com/sme_ipo_sebi_changes_march2025/
13. GNLU Blog on Corporate Laws — "SEBI (ICDR) Amendments of 2025: A Primer" (Reg 262 monitoring): https://gbcl.blog/2025/03/09/sebi-icdr-amendments-of-2025-a-primer-on-comparative-overview-editorial-review/
14. Mondaq — "SEBI Amends ICDR Regulations To Introduce Draft Abridged Prospectus..." (ICDR Amendment 2026, notified 16.3.2026, effective 21.3.2026): https://www.mondaq.com/india/shareholders/1770656/sebi-amends-icdr-regulations-to-introduce-draft-abridged-prospectus-and-revises-disclosure-requirements
15. DMD Advocates — "SEBI Strengthens IPO Framework with ICDR Amendments, 2026": https://www.dmd.law/publications/sebi-strengthens-ipo-framework-with-icdr-amendments-2026/
16. Cyril Amarchand Mangaldas — Client alert "Unlocking IPOs: SEBI's ICDR Amendments" (24 March 2026): https://www.cyrilshroff.com/wp-content/uploads/2026/03/Client-Alert-SEBI-ICDR-Amendment-Regulations-2026.pdf
17. SEBI ICDR Master Circular (consolidated, dated 9 Feb 2026 — NSDL-hosted copy): https://nsdl.co.in/downloadables/pdf/05_SEBI_Circular_dated_09_February_2026.pdf
18. SEBI Board memorandum, Jan 2025 — Review of SME framework under ICDR: https://www.sebi.gov.in/sebi_data/meetingfiles/jan-2025/1735725342588_1.pdf
19. SEBI FAQs on ICDR (May 2025): https://www.sebi.gov.in/sebi_data/faqfiles/may-2025/1747290561386.pdf
20. PIB — Implementation of Indian Stamp Act amendments w.e.f. 1 July 2020: https://www.pib.gov.in/PressReleasePage.aspx?PRID=1635399 ; PwC note: https://www.pwc.in/assets/pdfs/news-alert-tax/2020/pwc_news_alert_3_july_2020_stamp_duty_on_securities_transactions_effective_from_1_july_2020.pdf
21. Vinod Kothari — "Dilemma of Duty" (state stamp-duty double demand, Dec 2025): https://vinodkothari.com/2025/12/state-demands-stamp-duties-already-paid-as-per-central-law/
22. MCA — eForm GNL-2 instruction kit: https://www.mca.gov.in/MCA21/dca/help/instructionkit/NCA/Form_GNL-2_help.pdf ; Legal Suvidha GNL-2 guide (FY 2026-27 fees): https://legalsuvidha.com/blog/understanding-eform-gnl-2
23. NSE — Listing fees SME & ITP: https://www.nseindia.com/companies-listing/raising-capital-sme-itp-public-issues-listing-fees ; BSE — listing fees: https://www.bseindia.com/Static/about/listing_fees.aspx
24. Bathiya Legal — SEBI scraps 1% security deposit: https://www.bathiyalegal.com/post/sebi-scraps-1-mandatory-security-deposit-for-public-issues ; LexComply: https://lexcomply.com/blog/sebi-abolishes-1-security-deposit-requirement-for-public-issues/
25. ClearTax — s. 42 private placement: https://cleartax.in/s/private-placement-section-42-companies-act-2013 ; ibclaw PAS Rules 2014: https://ibclaw.in/the-companies-prospectus-and-allotment-of-securities-rules-2014/
26. lawrbit — SME IPO procedure: https://www.lawrbit.com/companies-act-procedures/sme-ipo-procedure-steps-eligibility-listing/ ; ipoplatform — SME issuance conditions & procedure: https://www.ipoplatform.com/sme-ipo-eligibility-criteria/issuance-conditions-and-procedure
