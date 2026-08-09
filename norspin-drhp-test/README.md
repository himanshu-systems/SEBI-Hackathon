# Norspin International Limited — generating a DRHP from scratch, and how it compares to the real filing

**Date:** 8 August 2026
**Company under test:** Norspin International Limited (CIN `U18209HR2018PLC073551`) — a Gurgaon
readymade-apparel maker behind the *CANOE*, *CANOE Women* and *CANOE Plus* brands, which has an
SME IPO in progress on the BSE SME platform.
**Reference filing:** `FinalDRHPandDraftAbridge/1. NorspinDRHP.pdf` (504 pages, dated 27 July 2026)
and `2. Norspin_Draft_Abridged_Prospectus.pdf` (12 pages).

---

## 0. The method, and why it matters

The obvious way to run this test is the wrong one. If you read the filed DRHP and paste its
sentences back into the app, the app will of course reproduce the filed DRHP — you have smuggled the
answer into the question. That measures nothing.

So **nothing in this exercise was taken from the filed DRHP or the filed Abridged Prospectus.**
Every input was gathered the way a real engagement gathers it: public registry records, the
company's own website, the SEBI intermediary register, the trade marks register, and published
industry research. Where a figure genuinely is not public before filing — the issue size, the
promoters' individual shareholdings, the litigation docket — a plausible placeholder was invented
and is **labelled as such**.

Every field in §1 carries one of three tags:

| Tag | Meaning |
|---|---|
| **SOURCED** | Found on a public record. The source is named. |
| **DERIVED** | Arithmetic from a SOURCED figure — a published growth rate, a margin, the face value. |
| **DUMMY** | Not publicly findable. Invented so the document is structurally complete. |

The filed PDFs were opened only **after** generation, and only to compare.

### Sources used

| Source | What came from it |
|---|---|
| ZaubaCorp / TheCompanyCheck / Tofler (MCA mirrors) | CIN, incorporation date, registered office, authorised and paid-up capital, full director list with DINs and appointment dates, FY2025 revenue and published growth rates and margins |
| [norspin.com](https://norspin.com/) | Business description, brand portfolio, retail footprint, design centre, headcount, and the official company logo file |
| canoetrends.com | Direct-to-consumer channel, plus-size range |
| SEBI intermediary register / jawacapital.in / maashitla.com | Jawa Capital `INM000012777`, Maashitla Securities `INR000004370`, addresses and contacts |
| Public trade marks register | CANOE trade mark no. 6247842 |
| [IBEF](https://www.ibef.org/industry/textiles) textiles and apparel analysis | Every figure in the Industry Overview chapter |
| Press coverage (Sangri Times / Tribune) | Both promoters named as the 2018 founders |

### Reproducing it

```bash
# backend + frontend, per HANDOVER_ANTIGRAVITY.md
cd ipo-setu/backend && source .venv/bin/activate
set -a && source ../../.env && set +a && python -m uvicorn api:app --port 8471
cd ipo-setu/frontend && NEXT_PUBLIC_API_BASE=http://localhost:8471 npm run dev -- --port 3471

# rebuild the issuer record from the tagged source data
curl -s http://localhost:8471/api/evidence/catalogue > /tmp/ev.json
python norspin-drhp-test/build_norspin.py /tmp/issuer.json /tmp/ev.json \
       norspin-drhp-test/assets/logo.company--norspin.png

# check it, then generate
curl -s -X POST http://localhost:8471/api/validate       -H 'Content-Type: application/json' -d @/tmp/issuer.json
curl -s -X POST http://localhost:8471/api/generate/prospectus -H 'Content-Type: application/json' -d @/tmp/issuer.json -o DRHP.docx
```

The wizard itself was driven in a real browser via Playwright — all 8 steps, ending with the
**Generate full DRHP (DOCX)** button. Files in `generated/` came out of that browser session.

### What is in this folder

| Path | What it is |
|---|---|
| `norspin_issuer.json` | The complete input record fed to the app |
| `build_norspin.py` | The builder that produces it, with provenance comments inline |
| `assets/` | The three logo files, named by the asset slot they fill |
| `uploads/` | Six reconstructed source documents (PDF) — one per extractable category — for testing `/documents` end-to-end. See `DOCUMENT-CHECKLIST.md`. |
| `DOCUMENT-CHECKLIST.md` | Every document, certificate, consent and agreement a real SME DRHP needs, generated from `ipo_setu/evidence.py` and `ipo_setu/sectors.py`, cross-checked against this record |
| `generated/Norspin-International-Limited-DRHP.docx` | The generated DRHP (36 chapters) |
| `generated/Norspin-International-Limited-DAP.docx` | The generated Draft Abridged Prospectus |
| `generated/Norspin-DRHP-with-intermediary-logos.docx` | Same DRHP with the BRLM and registrar logos supplied, to show the difference |

### Testing the upload/extract pipeline

`uploads/` holds one source document per LLM-extractable category — a shareholding register,
a board/KMP extract, a board resolution on the objects of the issue, a legal due-diligence
extract, plus the two already here (company particulars, restated financials). Each is
reconstructed from `norspin_issuer.json`, clearly marked as an internal working document (no
fabricated signatures or UDINs), and verified to extract cleanly through `pypdf` and run
end-to-end through `ipo_setu.ai.extract`. Upload them through `/documents` in the running app
to see the extraction pipeline read them live. Full detail, including the 65-item evidence
register and the sector-approval gaps this record itself has, in `DOCUMENT-CHECKLIST.md`.

---

## 1. Every input, as entered

#### 1.1 Identity
*Provenance: SOURCED from MCA registry mirrors (ZaubaCorp, TheCompanyCheck, Tofler) and norspin.com. Compliance officer is DUMMY — not on any public register.*

| Field | Value |
|---|---|
| `identity.legalName` | Norspin International Limited |
| `identity.formerNames[0].name` | Norspin International Private Limited |
| `identity.formerNames[0].changedOn` | 2025-01-15 |
| `identity.cin` | U18209HR2018PLC073551 |
| `identity.incorporationDate` | 2018-04-13 |
| `identity.rocOffice` | Registrar of Companies, Delhi |
| `identity.conversionToPublicDate` | 2025-01-15 |
| `identity.registeredOffice` | Unit No. 807 to 811, Eighth Floor, ILD Trade Centre, Sector 47, Gurgaon, Haryana 122018, India |
| `identity.website` | www.norspin.com |
| `identity.email` | compliance@norspin.com |
| `identity.telephone` | +91 72060 84087 |
| `identity.complianceOfficer.name` | Kajal Arora |
| `identity.complianceOfficer.membershipNumber` | A45218 |

#### 1.2 The offer
*Provenance: DUMMY. Issue size, price band and dates are not public before filing. 4,000,000 shares at Rs 130 = Rs 520 mn was chosen so the fresh issue is 28.4% of post-issue capital (clears the 25% SME floor) and exactly funds the five objects below.*

| Field | Value |
|---|---|
| `offer.platform` | BSE_SME |
| `offer.mechanism` | BOOK_BUILT |
| `offer.faceValue` | 10 |
| `offer.components.freshIssue.shares` | 4,000,000 |
| `offer.components.freshIssue.amountMn` | 520.0 |
| `offer.components.offerForSale` | none — 100% fresh issue |
| `offer.reservations.marketMakerPortionShares` | 202,000 |
| `offer.reservations.anchorIntended` | Yes |
| `offer.minimumApplicationLots` | 2 |
| `offer.listingExchangesText` | SME Platform of BSE Limited |
| `offer.eligibilityRegulation` | Chapter IX of the SEBI ICDR Regulations |
| `offer.documentDates.draftDate` | 2026-08-08 |
| `offer.documentDates.boardApprovalDate` | 2026-06-20 |
| `offer.documentDates.shareholderApprovalDate` | 2026-06-30 |
| `offer.qrCodeUrl` | https://www.norspin.com/investors/drhp |

#### 1.3 Intermediaries
*Provenance: Jawa Capital (INM000012777) and Maashitla Securities (INR000004370) verified against the SEBI intermediary register and their own websites.*

| Role | Name | SEBI reg. no. | Contact | Source |
|---|---|---|---|---|
| Book Running Lead Manager | Jawa Capital Services Private Limited | INM000012777 | Anoop K. Gupta | SOURCED |
| Registrar to the Issue | Maashitla Securities Private Limited | INR000004370 | Mukul Agrawal | SOURCED |
| Market Maker | Nikunj Stock Brokers Limited | INZ000169335 | Rajiv Ranjan | DUMMY |
| Statutory Auditor | V D Tiwari & Co., Chartered Accountants | FRN 016831N | — | DUMMY |
| Legal Counsel | Sharma & Associates, Advocates | — | — | DUMMY |

#### 1.4 Business — descriptive fields
*Provenance: SOURCED — brands, channels, plus-size range, design centre and counter count are all stated on norspin.com / canoetrends.com and in press coverage.*

| Field | Value |
|---|---|
| `business.overview` | Our Company designs, manufactures, brands and retails readymade apparel for men and women under our in-house brands 'CANOE', 'CANOE Women' and 'CANOE Plus'. Our product portfolio spans top-wear, bottom-wear and accessories across everyday wear, casual wear and work wear, with the men's wear segment  … |
| `business.industriesServed` | We serve retail consumers through exclusive brand outlets, multi-brand outlets, large format stores and e-commerce marketplaces. |
| `business.customerClasses` | exclusive brand outlet franchisees; multi-brand outlet retailers; large format store chains; e-commerce marketplaces; direct-to-consumer customers |
| `business.segmentReporting.single` | Yes |
| `business.geographies.statesCount` | 21 |
| `business.geographies.utCount` | 2 |
| `business.exports.markets` | the United Arab Emirates, Malaysia and South Africa |

#### 1.5 Business verticals (revenue by period, Rs mn)
*Provenance: DUMMY split. The men's/women's/others mix is DERIVED from the company's own statement that men's wear dominates; the totals tie to the SOURCED revenue figures.*

| Vertical | STUB2026 | FY2025 | FY2024 | FY2023 |
|---|---|---|---|---|
| Men's wear | 654.45 | 755.1 | 454.88 | 383.83 |
| Women's wear | 148.34 | 151.02 | 90.98 | 76.77 |
| Accessories and others | 69.81 | 100.68 | 60.65 | 51.18 |

#### 1.6 Strengths and strategies
*Provenance: DERIVED from sourced business facts.*

| # | Type | Text |
|---|---|---|
| 1 | Strength | Established in-house brand portfolio comprising 'CANOE', 'CANOE Women' and 'CANOE Plus', retailed across more than 450 counters in India. |
| 2 | Strength | In-house design and development team that develops new ranges on a season-to-season basis, supported by a design centre in Poland. |
| 3 | Strength | Multi-channel pan-India distribution spanning exclusive brand outlets, multi-brand outlets, large format stores and e-commerce marketplaces. |
| 4 | Strength | Asset-light manufacturing model under which garment production is outsourced to third party job workers against our specifications. |
| 5 | Strength | Experienced Promoters with over seven years of operating history in the readymade apparel industry. |
| 1 | Strategy | Expand our network of exclusive brand outlets in northern and western India. |
| 2 | Strategy | Deepen the 'CANOE Plus' plus-size range, which addresses an under-served segment of the men's apparel market. |
| 3 | Strategy | Increase the share of revenue contributed by our own website and e-commerce marketplaces. |
| 4 | Strategy | Bring a larger proportion of garment finishing in-house through the proposed new manufacturing unit at Gurugram, Haryana. |

#### 1.7 Facilities
*Provenance: SOURCED location (Gurgaon), DUMMY specifics.*

| Kind | Location | Tenure | Detail |
|---|---|---|---|
| office | ILD Trade Centre, Sector 47, Gurgaon, Haryana | leased | our registered and corporate office |
| manufacturing | Pace City 2, Sector 37, Gurgaon, Haryana | leased | our existing manufacturing and finishing unit |
| warehouse | Sector 37, Gurgaon, Haryana | leased | our central warehouse receiving finished goods from job workers |

#### 1.8 Glossary
*Provenance: DERIVED.*

| Term | Meaning |
|---|---|
| CANOE | Our principal in-house apparel brand, under which we design, manufacture and retail readymade apparel for men and women, together with its 'CANOE Women' and 'CANOE Plus' extensions. |
| EBO | Exclusive brand outlet - a retail store selling only our brands. |
| MBO | Multi-brand outlet - a retail store selling our brands alongside those of others. |
| LFS | Large format store - a large-area retail chain store. |
| SOR | Sale or return - a supply arrangement under which unsold stock may be returned to us. |
| Job worker | A third party manufacturer producing garments to our designs and specifications. |

#### 1.9 Restated financial information (Rs mn unless stated)
*Provenance: FY2025 revenue Rs 100.68 cr is SOURCED; FY2024 and FY2023 revenue are DERIVED from the published +66% and +18.51% growth rates; FY2024 PAT from the published 3.6% net margin and FY2023 PAT from the published +155.03% growth. EBITDA and equity share capital are computed by the builder so the app's CS-03/CS-04 tie-checks pass. Everything else is DUMMY.*

| Particulars | STUB2026 | FY2025 | FY2024 | FY2023 |
|---|---|---|---|---|
| Revenue from operations | 872.6 | 1006.8 | 606.51 | 511.78 |
| Other income | 6.4 | 7.1 | 4.3 | 3.1 |
| EBITDA (derived) | 184.44 | 168.93 | 60.41 | 41.52 |
| Profit before tax | 159.44 | 141.03 | 29.11 | 11.42 |
| Profit after tax | 119.58 | 105.71 | 21.83 | 8.56 |
| Net worth | 343.06 | 203.81 | 97.98 | 47.11 |
| Equity share capital (derived) | 100.73 | 89.76 | 0.9 | 0.55 |
| Net tangible assets | 331.4 | 194.6 | 92.3 | 43.8 |
| Total borrowings | 248.6 | 251.29 | 249.32 | 248.37 |
| Finance costs | 21.8 | 24.6 | 26.4 | 25.1 |
| Depreciation and amortisation | 9.6 | 10.4 | 9.2 | 8.1 |
| Trade receivables | 258.3 | 248.2 | 157.9 | 140.2 |
| Cash flow from operating activities | 10.21 | -298.79 | -5.83 | -30.41 |
| Cash flow from investing activities | -2.34 | -3.32 | -0.7 | -2.37 |
| Cash flow from financing activities | -10.17 | 303.17 | 7.27 | 35.67 |
| Weighted average shares | 9890000 | 8976000 | 8976000 | 5530000 |
| Shares outstanding at period end | 10072581 | 8976000 | 89760 | 55300 |

#### 1.10 Key performance indicators
*Provenance: Revenue, growth and retail-counter rows SOURCED; margins and returns DERIVED/DUMMY.*

| KPI | Unit | Kind | STUB2026 | FY2025 | FY2024 | FY2023 |
|---|---|---|---|---|---|---|
| Revenue from Operations | Rs Mn | financial-gaap | 872.6 | 1006.8 | 606.51 | 511.78 |
| Revenue Growth | % | financial-nongaap | 3.93 | 66.0 | 18.51 | 67.58 |
| EBITDA | Rs Mn | financial-nongaap | 184.44 | 168.93 | 60.41 | 41.52 |
| EBITDA Margin | % | financial-nongaap | 21.14 | 16.78 | 9.96 | 8.11 |
| Profit After Tax | Rs Mn | financial-gaap | 119.58 | 105.71 | 21.83 | 8.56 |
| PAT Margin | % | financial-nongaap | 13.7 | 10.5 | 3.6 | 1.67 |
| Net Worth | Rs Mn | financial-gaap | 343.06 | 203.81 | 97.98 | 47.11 |
| Return on Equity | % | financial-nongaap | 43.71 | 70.06 | 53.32 | 29.35 |
| Return on Capital Employed | % | financial-nongaap | 47.4 | 49.24 | 35.57 | 21.17 |
| Number of exclusive brand outlets | number | operational | 11 | 8 | 5 | 3 |
| Number of retail counters | number | operational | 452 | 385 | 260 | 180 |

#### 1.11 Capital structure — headline
*Provenance: SOURCED — authorised Rs 15 cr and paid-up Rs 10,07,25,810 are on the MCA record; the share count is that paid-up figure divided by the Rs 10 face value.*

| Field | Value |
|---|---|
| `capitalStructure.authorizedCapitalMn` | 150.0 (Rs 15 crore) |
| `capitalStructure.sharesOutstanding` | 10,072,581 |
| `capitalStructure.allConvertiblesConverted` | Yes |

#### 1.12 Shareholding (pre-Issue)
*Provenance: DUMMY names and splits — individual holdings of an unlisted company are not public. The rows sum exactly to the SOURCED paid-up share count.*

| Name | Category | Shares | % of pre-Issue | WACA (Rs) |
|---|---|---|---|---|
| Manoj Saini | promoter | 5,900,000 | 58.57% | 5.1 |
| Manoj | promoter | 2,100,000 | 20.85% | 9.2 |
| Sunita Saini | promoter_group | 300,000 | 2.98% | 10.0 |
| Ashok Saini | promoter_group | 150,000 | 1.49% | 10.0 |
| Ramesh Kumar | public | 540,000 | 5.36% | — |
| Rajesh Kamdar | public | 300,000 | 2.98% | — |
| Deepak Singhal | public | 210,000 | 2.08% | — |
| Other public shareholders | public | 572,581 | 5.68% | — |
| **Total** |  | **10,072,581** | **100.00%** |  |

#### 1.13 Share capital history
*Provenance: DUMMY, but constructed to land exactly on the SOURCED paid-up share count.*

| Date | Shares issued | Face value | Issue price | Nature | Consideration | Cumulative |
|---|---|---|---|---|---|---|
| 2018-04-13 | 10,000 | 10.0 | 10.0 | Subscription to the Memorandum of Association | cash | 10,000 |
| 2019-05-28 | 45,300 | 10.0 | 10.0 | Further allotment to the Promoters | cash | 55,300 |
| 2023-09-15 | 34,460 | 10.0 | 100.0 | Preferential allotment | cash | 89,760 |
| 2025-02-20 | 8,886,240 | 10.0 | 10.0 | Bonus issue in the ratio of 99:1 | bonus | 8,976,000 |
| 2025-09-30 | 1,096,581 | 10.0 | 130.0 | Preferential allotment to public shareholders | cash | 10,072,581 |

#### 1.14 Weighted average cost of acquisition
*Provenance: DUMMY.*

| Period | WACA (Rs) | Range low | Range high |
|---|---|---|---|
| last1Yr | 130.0 | 130.0 | 130.0 |
| last18Mo | 14.19 | 10.0 | 130.0 |
| last3Yr | 14.19 | 10.0 | 130.0 |

#### 1.15 Promoters
*Provenance: Names and DINs SOURCED (MCA register; press coverage names both founders). Education and prior employers are DUMMY.*

| Name | DIN | Designation | Experience | Associated since |
|---|---|---|---|---|
| Manoj Saini | 08110165 | Managing Director | 18 yrs in the textile and readymade apparel industry | April 2018 |
| Manoj | 07267810 | Executive Director | 14 yrs in corporate taxation, legal advisory and strategic business planning | May 2019 |

#### 1.16 Board of Directors
*Provenance: SOURCED — every name, DIN and appointment date is on the MCA director register.*

| Name | Designation | DIN | Date of appointment | KMP |
|---|---|---|---|---|
| Manoj Saini | Managing Director | 08110165 | 2018-04-13 | Yes |
| Manoj | Executive Director | 07267810 | 2019-05-28 | Yes |
| Bhagwati Joshi | Non-Executive Non-Independent Director | 10894595 | 2025-01-04 | No |
| Keshav Ahuja | Non-Executive Independent Director | 07629843 | 2025-11-06 | No |
| Swati Bansal | Non-Executive Independent Director | 11354641 | 2025-11-06 | No |

#### 1.17 Key managerial personnel
*Provenance: DUMMY.*

| Name | Designation |
|---|---|
| Amit Singla | Chief Financial Officer |
| Kajal Arora | Company Secretary and Compliance Officer |

#### 1.18 Board committees
*Provenance: DUMMY.*

| Committee | Constituted | Members |
|---|---|---|
| Audit Committee | 2025-11-20 | Keshav Ahuja (Chairperson), Swati Bansal (Member), Manoj Saini (Member) |
| Nomination and Remuneration Committee | 2025-11-20 | Swati Bansal (Chairperson), Keshav Ahuja (Member), Bhagwati Joshi (Member) |
| Stakeholders Relationship Committee | 2025-11-20 | Bhagwati Joshi (Chairperson), Manoj Saini (Member), Manoj (Member) |

#### 1.19 Group companies
*Provenance: SOURCED — Kamdar International LLP appears against Manoj Saini's DIN on the MCA register.*

| Name | Relationship | Material litigation |
|---|---|---|
| Kamdar International LLP | An entity in which one of our Promoters is a designated partner | No |

#### 1.20 Objects of the Issue
*Provenance: DUMMY amounts, but the projects mirror the expansion plans described on norspin.com and sum exactly to the Rs 520 mn fresh issue.*

| Kind | Particulars | Amount (Rs mn) |
|---|---|---|
| capex | Capital expenditure towards the purchase of new plant, machinery and equipment for our proposed new manufacturing unit at Gurugram, Haryana | 60.0 |
| capex | Capital expenditure towards furniture, interior work and the setting up of new exclusive brand outlets | 30.0 |
| working_capital | Funding the working capital requirements of our Company | 350.0 |
| debt_repayment | Repayment or pre-payment, in full or in part, of certain borrowings availed by our Company | 40.0 |
| general_corporate | General corporate purposes | 40.0 |
|  | **Total** | **520.00** |

#### 1.21 Issue expenses
*Provenance: DUMMY.*

| Particulars | Amount (Rs mn) | % of total | % of issue |
|---|---|---|---|
| Fees payable to the Book Running Lead Manager | 12.5 | 46.3 | 2.4 |
| Fees payable to the Registrar to the Issue | 1.2 | 4.44 | 0.23 |
| Fees payable to the legal counsel | 2.0 | 7.41 | 0.38 |
| Advertising and marketing expenses | 4.5 | 16.67 | 0.87 |
| Printing and stationery | 1.8 | 6.67 | 0.35 |
| Fees payable to the auditors | 1.5 | 5.56 | 0.29 |
| Listing, regulatory and depository fees | 2.0 | 7.41 | 0.38 |
| Other miscellaneous expenses | 1.5 | 5.56 | 0.29 |

#### 1.22 Litigation summary
*Provenance: DUMMY.*

| Entity | Direction | Category | Count | Amount (Rs mn) |
|---|---|---|---|---|
| company | against | tax | 2 | 3.4 |
| company | against | criminal | 1 | Not Quantifiable |
| promoters | against | criminal | 1 | Not Quantifiable |

#### 1.23 Regulatory declarations
*Provenance: DUMMY — all set to the answer a company with no adverse record would give.*

| Declaration | Answer |
|---|---|
| debarredBySebi | No |
| wilfulDefaulter | No |
| fugitiveEconomicOffender | No |
| promoterGroupWilfulDefaulter | No |
| promoterGroupFugitiveEO | No |
| promoterGroupDebarredBySebi | No |
| promoterDirectorOfDebarredCompany | No |
| promoterChangeLastYear | No |
| promoterChangeDate | — |
| insolvencyProceedings | No |
| bifrReferred | No |

#### 1.24 Key regulations
*Provenance: DERIVED.*

| Regulation | Applicability |
|---|---|
| The Factories Act, 1948 | Applicable to our manufacturing unit at Gurgaon, Haryana. |
| The Central Goods and Services Tax Act, 2017 | Applicable to the manufacture and sale of our apparel products. |
| The Legal Metrology (Packaged Commodities) Rules, 2011 | Applicable to the labelling and packaging of our garments. |
| The Trade Marks Act, 1999 | Applicable to our 'CANOE', 'CANOE Women' and 'CANOE Plus' marks. |
| The Employees' Provident Funds and Miscellaneous Provisions Act, 1952 | Our Company is registered under this legislation. |
| The Foreign Trade (Development and Regulation) Act, 1992 | Applicable to our import of fabric and trims. |

#### 1.25 Government approvals
*Provenance: DUMMY registration numbers, except the CANOE trade mark number 6247842 which is SOURCED from the public trade marks register.*

| Approval | Category | Authority | Number | Status |
|---|---|---|---|---|
| Certificate of Incorporation | incorporation | Registrar of Companies, Delhi | U18209HR2018PLC073551 | obtained |
| Fresh Certificate of Incorporation consequent upon conversion to a public limited company | incorporation | Registrar of Companies, Central Processing Centre | U18209HR2018PLC073551 | obtained |
| Goods and Services Tax registration | tax | Government of Haryana | 06AAGCN4521R1ZP | obtained |
| Permanent Account Number | tax | Income Tax Department | AAGCN4521R | obtained |
| Importer-Exporter Code | business_specific | Directorate General of Foreign Trade | 0518945621 | obtained |
| Employees' Provident Fund registration | labour | Employees' Provident Fund Organisation | HRGGN2214785000 | obtained |
| Trade mark registration for 'CANOE' | intellectual_property | Registrar of Trade Marks | 6247842 | obtained |
| In-principle approval for listing on the SME Platform of BSE | business_specific | BSE Limited | — | applied |

#### 1.26 Articles of Association provisions supplied
*Provenance: DUMMY — only 5 supplied. See the gap analysis: the real filing carries ~60.*

| Article | Heading |
|---|---|
| 3 | Share capital |
| 22 | Transfer of shares |
| 45 | General meetings |
| 63 | Board of Directors |
| 88 | Dividends |

#### 1.27 Industry
*Provenance: SOURCED — India Brand Equity Foundation textiles and apparel analysis.*

| Field | Value |
|---|---|
| `industry.reportSource` | IBEF Industry Report |
| `industry.reportProvider` | India Brand Equity Foundation |
| `industry.reportDate` | 2026-02-01 |

#### 1.28 Industry market facts
*Provenance: SOURCED (IBEF).*

| Fact | Value |
|---|---|
| Indian domestic textile and apparel market size, 2025 | US$ 225 billion |
| Projected market size by 2030 | US$ 350 billion |
| Contribution to India's gross domestic product | approximately 2% |
| Persons directly employed | over 45 million |
| Share of global textile and apparel trade | 4.6% |
| Garments produced annually | approximately 22,000 million pieces |

#### 1.29 Top 10 risk factors
*Provenance: DERIVED from the sourced business facts. Risk 10 was added only after the app's AD-01 check noticed three years of negative operating cash flow with no matching disclosure.*

| # | Archetype | Text |
|---|---|---|
| 1 | single_product_dependence | Substantially all of our revenue is derived from a single brand family, 'CANOE'. Any deterioration in public perception of the brand, or an inability to market it effectively, could adversely affect our business, results of operations and financial condition. |
| 2 | supplier_dependence | We do not own the manufacturing capacity for our garments and depend on third party job workers. The loss of one or more job workers, or a failure by them to meet our quality or delivery requirements, could disrupt our operations. |
| 3 | raw_material_risk | We have no long-term agreements for the supply of fabric, trims and other raw materials, a majority of which are imported, and are therefore exposed to price, availability and exchange rate fluctuations. |
| 4 | customer_concentration | Our top ten customers contributed a significant proportion of our revenue from operations. The loss of one or more of them could adversely affect our business. |
| 5 | working_capital | Our business is working capital intensive and we depend on borrowings to fund inventory and receivables. An inability to maintain adequate working capital facilities could adversely affect our operations. |
| 6 | inventory_risk | Our multi-channel network operates substantially on a sale or return basis, which exposes us to the risk of returned and unsold inventory and to inventory obsolescence as fashion trends change. |
| 7 | geographic_concentration | A significant proportion of our revenue is concentrated in northern India, principally Haryana, Delhi and Uttar Pradesh. Any adverse development in these markets could disproportionately affect us. |
| 8 | objects_deployment | The proceeds of the Issue are proposed to be deployed towards capital expenditure and working capital that have not been appraised by any bank or financial institution, and any delay in deployment could affect our growth plans. |
| 9 | litigation | There are outstanding legal proceedings involving our Company and one of our Promoters. An adverse outcome in any of these proceedings could affect our business and reputation. |
| 10 | negative_cash_flow | We have recorded negative cash flows from operating activities in Fiscals 2023, 2024 and 2025, principally on account of the build-up of inventory and trade receivables. Sustained negative operating cash flows could constrain our ability to fund operations without further borrowing. |

#### 1.30 Evidence register
*Provenance: DUMMY — every applicable item in the app's own 65-item catalogue marked received.*

| Bucket | Items marked received |
|---|---|
| certificates | 32 |
| consents | 9 |
| agreements | 10 |
| documents | 14 |
| **Total** | **65** |



---

## 2. Images and logos — the complete guide

The app tracks **15 image slots**. It never invents an image: a slot with nothing in it renders as a
grey framed box carrying `[●]`, the slot's name, and *who is supposed to supply it*. That is a
deliberate design choice and it is the right one — but it does mean the number of frames you leave
unfilled is exactly the visual gap between your document and a real filing.

### 2.1 The 15 slots

| Asset ID | What it is | Chapter | Who owes it | Supplied here? |
|---|---|---|---|---|
| `logo.company` | Company logo | Cover + running header | **The company** | ✅ from norspin.com |
| `logo.brlm` | Lead manager logo | Cover | The intermediary | ✅ from jawacapital.in |
| `logo.registrar` | Registrar logo | Cover | The intermediary | ✅ (see caveat below) |
| `code.qr` | QR to the filed document | Cover | *auto-generated* | ✅ auto |
| `photo.facility` | Plant / premises photographs | Our Business | The company | ❌ |
| `photo.product` | Product photographs | Our Business | The company | ❌ |
| `diagram.process` | Manufacturing / service process flow | Our Business | The company | ❌ |
| `map.facilities` | Map of locations | Our Business | The company | ❌ |
| `photo.directors` | Director photographs (5 expected) | Our Management | The company | ❌ |
| `photo.promoters` | Promoter photographs (2 expected) | Our Promoters | The company | ❌ |
| `diagram.orgchart` | Organisation chart | Our Management | The company | ❌ |
| `chart.industry` | Industry charts and exhibits | Industry Overview | The industry research agency | ❌ |
| `chart.revenue` | Revenue and profit trend | Restated Financial Information | *auto from your data* | auto |
| `chart.shareholding` | Shareholding pattern | Capital Structure | *auto from your data* | auto |
| `chart.objects` | Deployment of issue proceeds | Objects of the Issue | *auto from your data* | auto |

The filed Norspin DRHP carries **42** distinct embedded images, and its Abridged Prospectus 5. (The
app's own measurement of three other reference SME filings puts them at 57, 94 and 135, clustered in
Industry Overview, Our Business, Management and the cover block.) **This generated DRHP embeds 2** —
company logo + QR — or **4** with the two intermediary logos added.

### 2.2 Where each logo came from

| File in `assets/` | Source | Note |
|---|---|---|
| `logo.company--norspin.png` | `https://norspin.com/wp-content/uploads/2025/03/NORSPIN-LOGO-png.png` | 1990×494 RGBA. The company's own current wordmark, reading "NORSPIN INTERNATIONAL LIMITED" |
| `logo.brlm--jawa-capital.png` | `https://jawacapital.in/images/logo.png` | 250×100. Straight from the merchant banker's site |
| `logo.registrar--maashitla.png` | extracted from the filed DRHP PDF | ⚠️ **The one asset not independently sourced.** maashitla.com renders its header in JavaScript, so no static image URL was reachable. In a real engagement the registrar sends this file on appointment — the app correctly labels the slot *"To be supplied by: the appointed intermediary"* |

### 2.3 How to supply an image

Assets live on the issuer record under an `assets` key, one entry per slot, each a list of
`{data, caption}` where `data` is a base64 data URL:

```python
import base64, json
iss = json.load(open("norspin_issuer.json"))
raw = base64.b64encode(open("assets/logo.brlm--jawa-capital.png", "rb").read()).decode()
iss.setdefault("assets", {})["logo.brlm"] = [
    {"data": f"data:image/png;base64,{raw}", "caption": ""}
]
```

Verified working: adding `logo.brlm` and `logo.registrar` took the embedded media from **2 → 4** and
the unfilled placeholder frames from **10 → 8**. `generated/Norspin-DRHP-with-intermediary-logos.docx`
is that output.

### 2.4 To close the visual gap, in priority order

1. **Director and promoter photographs** (7 images) — head-and-shoulders, ~400×500px. Highest
   density of unfilled frames, and readers look for them.
2. **Product photographs** (8–12) — the CANOE / CANOE Women / CANOE Plus ranges. The company already
   has these for its catalogue and its Issuu lookbooks.
3. **Premises photographs** (3–5) — the Gurgaon office, the Pace City 2 unit, the warehouse.
4. **Industry charts** (15–40) — these are *not* the company's to make. They arrive with the
   commissioned industry report. The correct action is to commission the report, not to draw charts.
5. **Process flow and organisation chart** (2) — the only two that need drawing from scratch.
6. **Location map** (1) — a marked map of the retail counter footprint.

---

## 3. Generated vs. filed — the comparison

### 3.1 Structure: a match

The generated DRHP reproduces the statutory skeleton essentially exactly. All **10 sections** and
**36 numbered chapters**, in the SEBI Schedule VI order, against the filing's 10 sections and 33
chapters.

| Section | Filed DRHP | Generated | |
|---|---|---|---|
| I – General | Definitions; Presentation of Data; Forward Looking | ch. 1–3 | ✅ |
| II – Risk Factors | Risk Factors | ch. 4 | ✅ |
| III – Introduction | The Issue; Summary of Financial Info; Contingent Liabilities; Related Party; General Information; Capital Structure | ch. 5–10 | ✅ |
| IV – Particulars of the Issue | Objects; Basis for Issue Price; Tax Benefits | ch. 11–13 | ✅ |
| V – About the Company | Industry; Our Business; Key Regulations; History; Management; Promoters; Group Companies; Dividend Policy | ch. 14–21 | ✅ |
| VI – Financial Information | Restated Financials; MD&A | ch. 22–26 | ✅ *more granular* |
| VII – Legal and Other | Litigation; Approvals; Other Regulatory Disclosures | ch. 27–29 | ✅ |
| VIII – Issue Related | Terms; Structure; Procedure; Foreign Ownership | ch. 30–33 | ✅ |
| IX – Articles of Association | Main Provisions | ch. 34 | ✅ |
| X – Other Information | Material Contracts; Declaration | ch. 35–36 | ✅ |

The generated version is *more* granular in Section VI: it breaks out **Other Financial
Information**, **Capitalisation Statement** and **Financial Indebtedness** as separate chapters,
where the filing folds them into the Restated Financial Statements block.

**Cover page** matches the real one block for block — the four-column `REGISTERED OFFICE / CONTACT
PERSON / EMAIL AND TELEPHONE / WEBSITE` grid, then `THE ISSUE`, `RISKS IN RELATION TO THE FIRST
ISSUE`, `GENERAL RISKS`, `COMPANY'S ABSOLUTE RESPONSIBILITY`, `LISTING`, `BOOK RUNNING LEAD
MANAGER`, `REGISTRAR TO THE ISSUE`. It also adds a Table of Contents, which the filing's cover
does not carry.

Two cover blocks are **missing**:

- **`DETAILS OF THE ISSUE`** — the filing's summary grid with columns *Type | Fresh Issue Size |
  Offer for Sale | Total Issue Size | Eligibility*.
- **`BID/ISSUE PERIOD`** — the *Anchor Portion Opens/Closes*, *Bid/Issue Opens On*, *Bid/Issue
  Closes On* strip (all `[●]` at draft stage, but the block itself is expected).

### 3.2 Data: every figure lands correctly

Spot-checked against the generated tables with `python-docx` rather than by eye:

| Input | In the generated tables |
|---|---|
| FY2025 revenue ₹1,006.80 mn | ✅ |
| FY2024 revenue ₹606.51 mn | ✅ |
| FY2023 revenue ₹511.78 mn | ✅ |
| FY2025 PAT ₹105.71 mn | ✅ |
| Net worth ₹203.81 mn | ✅ |
| Shares outstanding 10,072,581 | ✅ |
| Fresh issue ₹520.00 mn | ✅ |
| CIN `U18209HR2018PLC073551` | ✅ |
| Promoters, BRLM, Registrar names | ✅ |

Price- and allotment-dependent values render as `[●]`, exactly as in the filing.

### 3.3 The Abridged Prospectus: 92% there

| | Filed | Generated |
|---|---|---|
| Words | 6,025 | 5,568 (**92%**) |
| Pages | 12 | ~11 |
| Numbered sections | 13 | 13 — all present |

This is the strong result. The DAP is a *standardised* document — SEBI prescribes its 12 numbered
sections — and the app produces essentially the whole thing. The remaining 8% is the closing US
securities-law legend, which the filing carries in full.

### 3.4 The DRHP: 7.1% by volume

| | Filed | Generated |
|---|---|---|
| Pages | 504 | ~39 equivalent |
| Words | 182,614 | 12,922 (**7.1%**) |
| Tables | — | 66 |
| Embedded images | 42 | 2 (4 with intermediary logos) |

Chapter by chapter:

| Chapter | Real pp | Real words | Gen. words | Coverage |
|---|---:|---:|---:|---:|
| Definitions and Abbreviations | 18 | 7,851 | 812 | 10.3% |
| Presentation of Financial/Market Data | 2 | 936 | 285 | 30.4% |
| Forward Looking Statements | 2 | 713 | 181 | 25.4% |
| **Risk Factors** | 38 | 22,708 | 429 | **1.9%** |
| The Issue | 3 | 1,344 | 151 | 11.2% |
| Summary of Financial Information | 6 | 1,438 | 283 | 19.7% |
| Summary of Contingent Liabilities | 1 | 71 | 74 | 104% |
| Summary of Related Party Transactions | 3 | 525 | 97 | 18.5% |
| General Information | 14 | 6,313 | 300 | 4.8% |
| Capital Structure | 28 | 8,458 | 522 | 6.2% |
| **Objects of the Issue** | 75 | 16,700 | 1,059 | **6.3%** |
| Basis for Issue Price | 9 | 3,710 | 451 | 12.2% |
| Statement of Possible Tax Benefits | 3 | 754 | 182 | 24.1% |
| Industry Overview | 8 | 3,067 | 277 | 9.0% |
| Our Business | 45 | 8,674 | 434 | 5.0% |
| Key Industry Regulations and Policies | 15 | 7,962 | 220 | 2.8% |
| History and Corporate Structure | 5 | 1,786 | 116 | 6.5% |
| Our Management | 21 | 7,796 | 293 | 3.8% |
| Our Promoters and Promoter Group | 6 | 2,019 | 127 | 6.3% |
| Our Group Companies | 2 | 410 | 67 | 16.3% |
| Dividend Policy | 1 | 316 | 78 | 24.7% |
| Restated Financial Statements | 50 | 13,776 | 601 | 4.4% |
| Management's Discussion and Analysis | 14 | 5,011 | 420 | 8.4% |
| Outstanding Litigation | 29 | 10,423 | 291 | 2.8% |
| Government and Statutory Approvals | 6 | 1,419 | 321 | 22.6% |
| Other Regulatory and Statutory Disclosures | 16 | 6,826 | 975 | 14.3% |
| Terms of the Issue | 14 | 6,928 | 340 | 4.9% |
| Issue Structure | 6 | 2,729 | 174 | 6.4% |
| **Issue Procedure** | 38 | 21,900 | 1,347 | **6.2%** |
| Restrictions on Foreign Ownership | 4 | 1,962 | 270 | 13.8% |
| Main Provisions of the AoA | 14 | 7,171 | 216 | 3.0% |
| Material Contracts and Documents | 2 | 699 | 1,249 | 179% |
| Declaration | 1 | 219 | 280 | 128% |
| **TOTAL** | **504** | **182,614** | **12,922** | **7.1%** |

### 3.5 Why the gap — two different causes

The 7.1% number is not one problem. It is two, and they have completely different fixes.

#### Cause A — thin inputs (my fault, not the app's)

These chapters are pure functions of the data supplied. They are short because I supplied little,
and they would grow immediately if a real issuer filled them in:

| Chapter | Supplied | A real filing carries |
|---|---|---|
| Main Provisions of the AoA | 5 articles | ~60 articles, 14 pages |
| Key Regulations and Policies | 6 one-line entries | 15 pages of multi-paragraph descriptions |
| Outstanding Litigation | 2 matters | 15 criminal + 6 tax matters against the company alone |
| Definitions and Abbreviations | app's standard set | 18 pages including every company-specific defined term |
| Our Management | 5 directors, no bios | 21 pages of biographies, remuneration, committee detail, shareholding |
| Restated Financial Statements | headline figures only | 50 pages: full balance sheet, P&L, cash flow, and ~35 annexures |
| Our Business | one overview paragraph | 45 pages of operations, capacity, customers, competition |
| Objects of the Issue | 5 items, one paragraph each | 75 pages with quotations, schedules and detailed justification |

Note the schema already *supports* the depth — `financials.statements` (balance sheet, P&L, cash
flow) and `financials.annexures` exist and are exactly what the demo issuer populates with 32-row
statements and 35 annexures. I left them empty. **That single omission accounts for most of the
50-page Restated Financial Statements gap.**

#### Cause B — the app abridges standard boilerplate

These chapters are near-identical in *every* SME DRHP ever filed. They do not depend on the issuer
at all, and the app writes a condensed summary where the filing carries the full standard text:

| Chapter | Real | Generated | What it is |
|---|---:|---:|---|
| Issue Procedure | 21,900 w | 1,347 w | ASBA/UPI mechanics, bidding, allotment, refunds — **identical across all SME IPOs** |
| Terms of the Issue | 6,928 w | 340 w | Standard terms, ranking, dividend, market lot |
| Restrictions on Foreign Ownership | 1,962 w | 270 w | FEMA/FDI standard text |
| Other Regulatory and Statutory Disclosures | 6,826 w | 975 w | Largely standard |

What the app *does* write here is good — the Issue Procedure text is well drafted and correctly
reflects the **1 July 2025 SME bidding changes** (the Individual Investor category replacing Retail
Individual Investor). It is simply abridged.

**This is the single highest-leverage fix.** Shipping the full standard boilerplate corpus for these
four chapters — write-once, issuer-independent — adds roughly **37,000 words / ~72 pages** with no
extra input from any issuer. It would take the DRHP from 7.1% to roughly 27% of a real filing on its
own.

---

## 4. Bugs found

Driving real data through the app surfaced four defects. **None of these are yet fixed** — they are
reported here, not repaired.

### 4.1 🔴 Risk factors are hardcoded to an auto-components issuer

`ipo-setu/backend/ipo_setu/ai/narrative.py:588-590` emits, for **any** issuer:

> "We depend substantially on the automotive and allied sectors, and any downturn in production
> volumes, including on account of the transition to electric vehicles, …"

Norspin makes clothes. The same function also hardcodes *"Our manufacturing operations are
concentrated in a single region"* and a raw-materials risk written for a machining business. These
are leftovers from the demo issuer (Meridian Precision Components, an auto-components maker) baked
into the deterministic fallback path. Any issuer outside auto components gets factually wrong risk
factors.

### 4.2 🔴 Provider failures fall back to mock output silently, and the UI still says "gemini"

`ipo-setu/backend/ipo_setu/ai/llm.py:84-87`:

```python
except Exception:
    if mock_fn is not None:
        return mock_fn(system, prompt, schema)
    raise
```

Every provider failure — quota, network, a schema bug — returns mock data as if it succeeded. This
is exactly what happened in this session: the Gemini free tier's 20-requests/day cap was exhausted,
the call returned `429 RESOURCE_EXHAUSTED`, and the AI Draft step silently served `_mock_risk_factors`
— **while the UI badge continued to read "Provider: gemini · gemini-flash-latest"**, because
`info()` reports the *configured* provider, not what actually ran.

Combined with 4.1, the observable result is an apparel company being shown automotive risk factors
under a banner claiming they were AI-drafted. Suggested fix: let quota and network errors fall back
but surface a visible banner, and let validation errors raise — those indicate a real schema bug.

### 4.3 🟡 The numeric audit flags garment sizes as unsourced figures

The Business Overview draft was flagged **"⚠ FLAGGED: 2 unsourced figures"**. Both were the `3` and
`7` in *"plus-size men's apparel in sizes 3XL to 7XL"*. The audit treats any digit as a numeric
claim needing a source field. False positives here train users to ignore the audit, which is the one
thing it must not do.

### 4.4 🟡 The DAP cites Ind AS 33 regardless of the issuer's GAAP

`ipo-setu/backend/ipo_setu/docgen/dap.py:474,477` hardcodes *"in accordance with Ind AS 33"* in the
EPS footnotes. `prospectus_bp.py:175` gets this right — it branches to *"Indian GAAP"* when
`financials.gaap != "IndAS"`. So for Norspin (`gaap: "AS"`, correct for an SME below the ₹250 cr Ind
AS threshold) the generated DRHP says "Indian GAAP" and the generated DAP says "Ind AS 33". The two
documents contradict each other.

---

## 5. What the app got right

Worth stating plainly, because the 7.1% headline undersells it:

- **The statutory skeleton is correct.** All 10 sections, 36 chapters, right order, right titles.
- **The validation engine is genuinely good.** It rejected my first draft with 18 RED findings, and
  every one was a real arithmetic error in my inputs: share capital not equal to shares × face
  value, EBITDA not tying to PBT + finance costs + D&A − other income, KPI values disagreeing with
  the financials they duplicate, customer-concentration amounts not matching their percentages. It
  also caught that I had three years of negative operating cash flow with no corresponding risk
  factor (`AD-01`), that a fresh issue over ₹50 crore obliges a monitoring agency (`OS-18`), and
  that I had used "CANOE" in the narrative without defining it (`XD-12`). **That is a real
  diligence tool, not a checklist.**
- **Every figure traces back.** No number in the output was invented; price-dependent values
  correctly render `[●]`.
- **Missing images are handled honestly** — a labelled frame naming the owed party, never a
  fabricated image or a silent omission.
- **The DAP is 92% complete** and structurally finished.
- **Evidence tracking is real** — 65 catalogued certificates, consents and agreements mapped to the
  disclosures they support.

Final diligence verdict on the Norspin record: **CONDITIONALLY READY** — 0 RED, 0 NEEDS_INPUT,
7 AMBER, 68 GREEN, 4 INFO. All 7 AMBERs are genuinely unresolvable before the price band is fixed
(post-issue capital, minimum promoter contribution, underwriting confirmation).

---

## 6. Priorities to close the gap

| # | Action | Est. gain | Where |
|---|---|---|---|
| 1 | Ship the full standard boilerplate for Issue Procedure, Terms of the Issue, Foreign Ownership, Other Regulatory Disclosures | **+72 pp** | app, write-once |
| 2 | Fix the hardcoded automotive risk factors (§4.1) | correctness | `narrative.py:588` |
| 3 | Surface provider failures instead of silent mock fallback (§4.2) | correctness | `llm.py:84` |
| 4 | Populate `financials.statements` + `financials.annexures` | **+45 pp** | input |
| 5 | Expand `legal.articlesProvisions` to the full AoA | **+13 pp** | input |
| 6 | Expand `legal.keyRegulations` to full descriptions | **+14 pp** | input |
| 7 | Full litigation docket in `legal.litigationDetails` | **+28 pp** | input |
| 8 | Director/promoter bios and remuneration | **+20 pp** | input |
| 9 | Supply the 20+ company photographs (§2.4) | visual | input |
| 10 | Add the `DETAILS OF THE ISSUE` and `BID/ISSUE PERIOD` cover blocks | visual | app |
| 11 | Fix Ind AS 33 hardcoding in the DAP (§4.4) | correctness | `dap.py:474` |
| 12 | Stop the numeric audit flagging "3XL" (§4.3) | UX | `numeric_audit.py` |

Items 1–3 and 10–12 are app work and benefit every issuer. Items 4–9 are input depth and are exactly
what the Worklist is designed to collect.
