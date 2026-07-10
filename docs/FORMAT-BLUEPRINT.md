# Draft Abridged Prospectus (DAP) — Format Blueprint

**Derived from three 2026 filings:**
| Sample | Company | Type | Pages | BRLM(s) |
|---|---|---|---|---|
| A | Pragyawan Technologies Limited | Mainboard, book-built, Fresh + OFS (₹4,000 mn FI) | 10 | Pantomath Capital |
| B | Renfra Energy India Limited (REIL) | Mainboard, book-built, Fresh + OFS (₹4,300 mn FI) | 13 | Unistone Capital |
| C | SWARA Baby Products Limited | Mainboard, book-built, Fresh + OFS (₹5,000 + ₹5,000 mn) | 12 | JM Financial + Avendus |

All three are titled **"IN THE NATURE OF DRAFT ABRIDGED PROSPECTUS - MEMORANDUM CONTAINING SALIENT FEATURES OF THE DRAFT RED HERRING PROSPECTUS"** and follow the SEBI-prescribed abridged prospectus structure (Feb 2022 circular format, as applied to draft filings). The structure is invariant; only content and minor styling vary.

> **SME adaptation note:** For an SME IPO the underlying document is a Draft Prospectus (fixed price) or DRHP (book-built) filed with the SME exchange, references to "BRLM/Book Running Lead Manager" become "Lead Manager/LM" for fixed-price issues, investor categories change (Market Maker reservation portion appears), and Regulation 6(1) is replaced by Chapter IX (Reg 229) eligibility language. Every slot below still applies.

---

## GLOBAL CONVENTIONS

- **Currency**: ₹ in million, two decimals (e.g., `7,770.79`). Indian digit grouping in share counts (`121,365,000`; REIL sometimes lakh-style `12,60,900` — inconsistency to AVOID; normalize to millions convention).
- **Placeholders**: `[●]` for every value not yet determined (price-dependent numbers, dates, post-offer shareholding). The generator must emit `[●]` wherever a value is price/allotment-dependent.
- **Footnote markers**: `*`, `**`, `^`, `#`, `@`, `$`, `(1)(2)(3)` — each table carries its own footnotes immediately below, including CA certification lines: `As certified by <firm>, Chartered Accountants, pursuant to their certificate dated <date>`.
- **Cross-references**: every section ends with `For further details, see "<chapter>" on page <n> of the Draft Red Herring Prospectus.` Page numbers refer to the full offer document (generator resolves them after full-doc pagination, or emits `[●]` in early drafts).
- **Defined terms**: quoted-bold on first use with parenthetical definition, e.g., `("SEBI ICDR Regulations")`.
- **Tone**: first person plural ("our Company", "we"); legal-formal; no marketing adjectives except sourced claims (`(Source: F&S Report)` / `(Source: TKC Report)` / `(Source: CRISIL Report)`).
- **Every fact that is a claim of market position must carry a source attribution to a named industry report.**

---

## PART 1 — FRONT HEADER BLOCK (pages 1–2/3)

Ordered elements:

### 1.1 Company identity banner
```
<COMPANY NAME> LIMITED
CORPORATE IDENTITY NUMBER: <CIN>
```

### 1.2 Offices/contact table (5 columns; 4 if reg office = corp office)
`REGISTERED OFFICE | CORPORATE OFFICE | CONTACT PERSON | EMAIL AND TELEPHONE | WEBSITE`
- Contact person = Company Secretary and Compliance Officer (name + designation).
- SWARA merges: "REGISTERED AND CORPORATE OFFICE". REIL puts "NA" for corporate office. Support both.

### 1.3 Promoters line
`OUR PROMOTERS: <NAME 1>, <NAME 2> AND <NAME 3>` (all caps; includes corporate promoters and LLPs — SWARA lists 5 including a listed company and an LLP).

### 1.4 "DETAILS OF THE OFFER" table
Columns: `TYPE | FRESH ISSUE SIZE | OFFER FOR SALE SIZE | TOTAL OFFER SIZE | ELIGIBILITY AND SHARE RESERVATION AMONG QIBs, NIIs AND RIIs`
- Type: `Fresh Issue and Offer for Sale` / `Fresh Issue` / `Offer for Sale`.
- Size cells: `Up to [●] Equity Shares of face value of ₹ <FV> each aggregating up to ₹ <amt> million`.
- Eligibility cell (boilerplate + slots): cites Reg 6(1)/6(2) for mainboard — **for SME: Regulation 229(1)/(2) of Chapter IX** — plus cross-refs to "Other Regulatory and Statutory Disclosures – Eligibility for the Offer" and "Offer Structure" pages. For SME add Eligible Employees / Market Maker reservation mention where applicable.
- Footnote chain on sizes: Pre-IPO Placement footnote (see 1.11 boilerplate library).

### 1.5 Selling shareholders + WACA table (only if OFS)
`DETAILS OF THE [PROMOTER] SELLING SHAREHOLDERS, OFFER FOR SALE AND WEIGHTED AVERAGE COST OF ACQUISITION`
Columns: `NAME | TYPE | NUMBER OF EQUITY SHARES OFFERED/AMOUNT (₹ MN) | WACA PER EQUITY SHARE (₹)*`
- Type values: `Promoter Selling Shareholder` / `Promoter Group Selling Shareholder` / `Other Selling Shareholder`.
- WACA values can be `Nil`, `Negligible`, or number. CA certificate footnote mandatory.
- REIL (28 sellers) lists 10 largest here and cross-refs section 9 for the complete list — support overflow behavior.

### 1.6 "RISKS IN RELATION TO THE FIRST OFFER" legend
Boilerplate with slots: face value ₹`<FV>`, price mechanism wording differs:
- Book-built: "The Floor Price, Cap Price and Offer Price as determined by our Company, in consultation with the <BRLM(s)> ... by way of the Book Building Process ... as stated in 'Basis for Offer Price' on page <n> ... should not be taken to be indicative of the market price ..."
- **Fixed-price SME variant**: "...The Offer Price as determined and justified by our Company in consultation with the Lead Manager as stated in 'Basis for Offer Price'..." (no floor/cap/book language).

### 1.7 "GENERAL RISK" legend
Fixed boilerplate; slots: document name (Draft Red Herring Prospectus / Draft Prospectus), Risk Factors page number. Sentence "The Equity Shares in the Offer have not been recommended or approved by SEBI, nor does SEBI guarantee the accuracy or adequacy..." — **for SME, this legend must say the draft has NOT been filed with SEBI and reference the exchange** (verify exact SME wording in research; ICDR Sch VI prescribes an SME-specific disclaimer).

### 1.8 "COMPANY'S AND SELLING SHAREHOLDERS' ABSOLUTE RESPONSIBILITY" legend
Fixed boilerplate (two paragraphs: company responsibility; several-not-joint selling shareholder responsibility). Omit second para if no OFS.

### 1.9 "LISTING" legend
`The Equity Shares ... are proposed to be listed on <BSE/NSE/both>. ... Designated Stock Exchange shall be [●].`
**SME variant**: "...proposed to be listed on the SME Platform of BSE Limited ('BSE SME') / NSE ('NSE Emerge')..."

### 1.10 Intermediary tables
- `DETAILS OF THE BOOK RUNNING LEAD MANAGER[S]` (SME: LEAD MANAGER): `LOGO | NAME | CONTACT PERSON | EMAIL AND TELEPHONE`
- `REGISTRAR TO THE OFFER`: same columns.

### 1.11 "BID/OFFER PERIOD" (book-built) / "OFFER PERIOD" (fixed price) table
`ANCHOR INVESTOR BIDDING DATE [●]* | BID/OFFER OPENS ON [●] | BID/OFFER CLOSES ON [●]**^`
Footnote library (include as applicable):
- Anchor investor participation footnote (anchor date = 1 WD before opening).
- QIB early-close footnote.
- **Pre-IPO Placement footnote** (full standard para: up to ₹<amt> mn, ≤20% of Fresh Issue, price in consultation with BRLM, reduction from Fresh Issue, Rule 19(2)(b) SCRR compliance, intimation to subscribers, 24-hr reporting to exchanges).
- UPI mandate end time 5:00 pm on closing date.

---

## PART 2 — PREAMBLE PAGE

- Centered title: `IN THE NATURE OF DRAFT ABRIDGED PROSPECTUS - MEMORANDUM CONTAINING SALIENT FEATURES OF THE DRAFT RED HERRING PROSPECTUS` (SME fixed-price: `...OF THE DRAFT PROSPECTUS`).
- **QR code box** (left) with caption `Please scan this QR code to view the Draft Red Herring Prospectus and the Draft Abridged Prospectus`.
- Standard paragraph 1: "The following is a general summary of certain disclosures ... not exhaustive ... qualified in its entirety by ... available at the websites of SEBI at www.sebi.gov.in, <exchanges>, the Company at <url> and the BRLM at <url>." (For SME: exchange website + LM website; draft is NOT on SEBI site — verify in research.)
- Standard paragraph 2: "References below to page numbers are to page numbers of the Draft Red Herring Prospectus dated <date>. Unless otherwise specified all capitalised terms ... bear the same meaning as ascribed to them in the Draft Red Herring Prospectus."

---

## PART 3 — THE 12 NUMBERED SECTIONS

### §1. Summary of the primary business
Optional lead paragraph (SWARA/REIL open with a positioning paragraph, with sourced market-share claims). Then **seven lettered sub-items** (a–g; lettering style varies: `a.` / `a)` — normalize to `a.`):

| Sub | Heading | Content pattern |
|---|---|---|
| a | Business Overview – Products and Services | 1–2 paras: what the company makes/does, business model verbs (procurement, manufacturing, integration, execution, lifecycle support) |
| b | Industries Served and Typical Customers | 1 para: verticals + customer classes (Govt/PSU/private/corporate/retail D2C) |
| c | Segment Reporting and Revenue Contribution | Either single-segment statement (Ind AS 108 CODM language — REIL) or **revenue-by-vertical table**: rows = verticals, cols = (Revenue ₹mn, % of RevOps) × each period; cross-ref to Restated FI segment note |
| d | Key Geographies Served | Para or table; states/UT count, projects, capacity stats |
| e | Revenue Concentration Among Top 5 Customers | Table(s): top-5 / top-10 amounts + % per period (Pragyawan: one table, periods as columns; SWARA: one table per fiscal with anonymized `Customer 1..5` where consent not given — footnote explaining anonymization). REIL: `Not applicable.` |
| f | Key Manufacturing/Other Facilities | Para: registered/corporate office + facilities count, ownership (leased/owned) |
| g | Business Strengths and Strategies | Two bullet lists: `Strengths:` (5–7 bullets, sourced claims flagged) and `Strategies:` (4–7 bullets) + cross-refs to Our Business chapter |

### §2. Summary of the Industry (Source: <Report>)
2–4 paragraphs distilled from the commissioned industry report; heading itself carries `(Source: X Report)`; ends with cross-ref to Industry Overview chapter. Market sizes with CAGR figures.

### §3. Promoters
- Lead line: `The Promoters of our Company are <names>.`
- One bio block per promoter (paragraph style; REIL uses a 2-col name|bio table — normalize to paragraphs):
  - Individual: designation in company, qualification history (degrees + universities — exhaustive), prior associations, years of experience, association-with-company date, current responsibilities.
  - Corporate promoter: incorporation date, registration, registered office, business description; LLP: incorporation under LLP Act 2008, office, business.
- Cross-ref to "Our Promoters and Promoter Group" + "Our Management"; SWARA also cross-refs a litigation risk factor here.

### §4. Objects of the Offer
- Optional lead sentence describing Fresh Issue/OFS split (SWARA).
- **Objects table**: `Sr. No | Particulars | [Brief Description] | Estimated Amount (₹ mn)` — description column optional (SWARA has it; Pragyawan folds description under particulars; REIL has none).
- Standard rows: capex project / debt repayment / working capital / investment in subsidiaries / inorganic growth+GCP / general corporate purposes `[●]` / Net Proceeds `[●]`.
- Footnotes: GCP ≤25% of Gross Proceeds (mainboard; **SME: GCP ≤15% of issue size or ₹10 cr, whichever lower — confirm in research**); combined unidentified-acquisition+GCP ≤35%; Pre-IPO Placement para; "to be finalised upon determination of Offer Price".
- **SME restriction: objects cannot include repayment of loans from promoters/promoter group** (2025 amendment — validation rule).
- Cross-ref to Objects chapter.

### §5. Pre-Offer and Post-Offer shareholding
Table: groups = Promoters / Promoter Group / Public-top-10 (+ SWARA adds Other Public + Total row).
Columns: `S.No | Name | Pre-Offer: No. of Equity Shares, % | Post-Offer at lower end (₹[●]): No., % | Post-Offer at upper end (₹[●]): No., %`
- All post-offer cells `[●]` at draft stage. Footnotes: "To be filled at Prospectus stage", full-subscription assumption.
- Fixed-price SME variant: single post-offer column (no price band ends).

### §6. Summary of Restated [Consolidated] Financial Information
Table, columns = periods (up to 3 fiscals + optional stub period), rows (superset seen; ✓ = in circular-prescribed core):
- Equity share capital ✓, Net Worth ✓, Revenue from operations ✓, Profit/PAT ✓, Basic EPS ✓, Diluted EPS ✓, NAV per Equity Share ✓, Total Borrowings ✓
- Plus commonly added: EBITDA, RoNW %, cash flow from operating/investing/financing activities, PBT, Total income, margins (REIL adds many).
- **Numbered notes defining every metric** (Net Worth per Reg 2(1)(hh) ICDR — exact standard wording; EBITDA formula; EPS per Ind AS 33; NAV formula). Notes are semi-boilerplate with company-adjusted details (bonus/split adjustments).
- Consolidated vs standalone label depends on subsidiaries. Stub period appears if used in DRHP (Pragyawan: 9M ended Dec 31, 2025).
- Cross-ref to Restated FI / Other Financial Information / MD&A chapters.

### §7. Summary of Key Performance Indicators
- Table: `Particulars | Units | <periods>`; grouped `Operational KPIs` / `Financial KPIs` (REIL) or `GAAP / Non-GAAP` (SWARA). Domain-specific operational KPIs (Order Book, MW commissioned, units produced, lines, employees).
- Notes: metric definitions + **CA/statutory-auditor certification line + Audit Committee confirmation** that no other KPIs were shared with investors in preceding 3 years (REIL wording).
- Cross-refs: Definitions–KPIs page; REIL/peer comparison in "Basis for Offer Price".

### §8. Risk Factors (Top 10)
`The following are the top 10 internal risk factors as disclosed in the Draft Red Herring Prospectus:` — numbered list (Pragyawan/SWARA prose list; REIL 2-col table `Sr. No | Description` — normalize to list).
- Each risk: fact-loaded sentence(s) with quantification (%, ₹) then consequence clause "...may adversely affect our business, results of operations, financial condition and cash flows."
- Canonical SME risk archetypes: customer concentration, supplier concentration, geographic concentration, segment revenue dependence, growth-rate non-repeatability (CAGR), order book cancellation, litigation, raw material prices, working capital intensity, receivables, capex funding, competition, pricing pressure, import dependence, weather/seasonality, negative cash flows.
- Ends: cross-ref + "Investors are advised to read the risk factors carefully..."

### §9. Weighted average cost of acquisition (WACA)
Two blocks:
1. **Promoter/Selling-shareholder WACA table**: `Name | No. of shares held as on date of DRHP | WACA per share (₹) | [shares acquired in last 1 yr] | WACA of shares acquired in last one year [and 3 years]` — column sets vary; core = holdings + overall WACA + last-1-year WACA. Values: number/`Nil`/`Negligible`/`NA`; footnotes for bonus/split/gift adjustments. CA certification.
2. **Period WACA table** (fixed 3 rows): `Last one year | Last eighteen months | Last three years` × `WACA (₹) | Cap Price is 'X' times the WACA [●] | Range of acquisition price: lowest – highest (₹)`. (Fixed-price SME: "Offer Price is 'X' times...".) CA certification + "to be updated at Prospectus/price-band stage".

### §10. Board of Directors and Key Managerial Personnel
Table: `S. No | Name | Designation`, split `Board of Directors` / `Key Managerial Personnel [(other than Executive Directors)]`.
- Designation vocabulary: Chairman and Managing Director; Whole-Time Director; Executive Director; Non-Executive Director; Non-Executive Non-Independent Director; Independent Director; CFO; CS & Compliance Officer.
- Footnotes: `*Also a Key Managerial Personnel.` `**Nominee director of <corporate promoter>.`
- Cross-ref to Our Management.

### §11. Auditor Qualifications
One of three patterns:
- None: `There are no qualifications of the Statutory Auditor which have not been given effect to in the Restated [Consolidated] Financial Information.`
- Except-as-stated: `Except as stated in "MD&A – <heading>" on page <n> ... there are no qualifications...`
- Pragyawan long-form: references Emphasis of Matter items in both Risk Factors and MD&A.

### §12. Summary table of outstanding litigations
Lead sentence referencing SEBI ICDR Regulations + Materiality Policy. Matrix table:
- Rows: per entity class × direction (`By / Against`): Company, Subsidiaries (if any), Directors (other than Promoters), Promoters, KMP (other than Directors/Promoters), Senior Management.
- Columns: `Criminal proceedings | Tax proceedings | Statutory or regulatory proceedings/actions | Disciplinary actions incl. penalties by SEBI/Stock Exchanges against Promoters in last 5 FYs | Material civil litigations | Aggregate amount involved (₹ mn)*`
- Cell values: number / `Nil` / `NA` / `Not Quantifiable`. Footnotes: `*To the extent quantifiable.` `#As per Materiality Policy.`
- Follow-up para: Group Companies litigation materiality statement + cross-ref to Outstanding Litigation chapter.

---

## PART 4 — CLOSING LEGENDS (last page)

1. Foreign-jurisdiction eligibility para (Pragyawan opens with "No person outside India is eligible to Bid...").
2. **US Securities Act legend** — two variants: Reg S-only (Pragyawan, SWARA — offshore transactions outside the US) vs Rule 144A/3(c)(7) + Reg S (REIL — US QIB language). SME issues: Reg S-only variant.
3. "Not registered in any jurisdiction outside India" para.
4. Optional investor-limits para (Pragyawan).

---

## RENDERING SPEC (target artifact)

**Measured from the samples (pdfplumber):**
- Page: **US Letter (612×792 pt / 8.5"×11")** portrait — all three samples. Not A4.
- Font: **Times New Roman** exclusively (regular/bold/italic/bold-italic).
- Sizes: body **9–10 pt** (Pragyawan 9 & 10; REIL 10.1; SWARA 10 & 9), table footnotes/certifications **7.6–8 pt**, occasional 11–12 pt for the company-name banner.
- Bold caps for section headings and table headers; italics for footnotes and defined-term emphasis.
- Dense compact layout, narrow margins, table-heavy.
- Tables: full-width, thin borders, header rows in bold caps or title case, footnotes at 7–7.5pt italic/regular directly beneath.
- Header block on page 1 is a borderless/lined table stack, company name centered bold caps ~14pt.
- Page numbers bottom/top; total length target ≤ 12–13 pages (regulatory cap for abridged prospectus per Feb-2022 circular: confirm 5 sheets/10 pages + permitted expansions for tables).
- Output: DOCX (editable for merchant banker markup) + PDF with live QR code; `[●]` rendered literally.

## GENERATOR IMPLICATIONS — DATA GROUPS (intake schema skeleton)

1. **Identity**: name, CIN, incorporation date, RoC, reg/corp office, website, CS contact, logo.
2. **Offer**: type (FI/OFS/both), platform (BSE SME/NSE Emerge/mainboard), mechanism (fixed/book), face value, FI amount, OFS shares per seller, pre-IPO placement intent+amount, employee/market-maker reservations, price band or `[●]`.
3. **Intermediaries**: LM(s), Registrar, Market Maker, Underwriters, CA certifying firm (+ certificate dates), industry report provider.
4. **Business**: description, verticals, products, customer classes, geographies, facilities (owned/leased), strengths[], strategies[], segment note (single/multi).
5. **Financials (per period ×3–4)**: equity capital, net worth, revenue, other income, PBT, PAT, EPS b/d, NAV, borrowings, EBITDA, cash flows ×3, receivables, segment/vertical revenue split, top-5/top-10 customer revenue, KPI values + definitions.
6. **Capital structure**: shareholder register (name, class: promoter/group/public, shares, acquisition history for WACA), bonus/split events, ESOPs.
7. **People**: promoters (bios: quals, experience, history), directors (designations, DIN), KMP, senior management.
8. **Objects**: list (type, description, amount), working-capital math, capex details, GCP.
9. **Legal**: litigation register (entity, direction, category, count, amount, quantifiable?), auditor qualifications/EoM, group companies, materiality policy thresholds.
10. **Industry**: report source name, market sizes, CAGRs, positioning claims.

Every §-slot above maps to one or more of these groups → this becomes the JSON schema for the intake wizard and the validation engine (completeness = every required slot has a source datum; consistency = cross-checks like §6 revenue equals §1(c) vertical totals; eligibility = ICDR Chapter IX rules against financial data).
