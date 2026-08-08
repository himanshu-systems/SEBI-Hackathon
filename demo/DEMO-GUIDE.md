# Demo script: generating Norspin International Limited's DRHP in IPO Setu

This is a literal, click-by-click, type-this-exact-value script for a demo video. It builds **Norspin
International Limited** — a real BSE SME issuer (CIN `U18209HR2018PLC073551`) — from scratch inside the
app, using real data, so the output can be compared directly against Norspin's actual filed DRHP at
`FinalDRHPandDraftAbridge/1. NorspinDRHP.pdf`.

## Where the data comes from — and the one honest gap

Every value below is either:
- **Public record** — MCA company registry, the SEBI intermediary register, the company's own website,
  the trade marks register, published industry research. Independently found, not copied from the filed
  DRHP.
- **A number only the company itself would have** (individual shareholdings, litigation dockets, board
  meeting dates, objects-of-issue amounts) — for these, this script uses the realistic figures already
  built and diligence-checked in `norspin-drhp-test/norspin_issuer.json` earlier this project. **In a real
  filing, the person at Norspin filling this in has all of this from their own records — a Company
  Secretary's register, board resolutions, the auditor's certificate.** That's the honest difference
  between this demo and a real one: we sourced what's public and used realistic placeholders for what
  isn't, exactly where the app itself tells you a real filer would look (see the Worklist step).

Full source-by-source provenance for every field is in `norspin-drhp-test/README.md` if you want to cite
it on camera.

## What's in this folder

| Path | What it is |
|---|---|
| `DEMO-GUIDE.md` | This script |
| `uploads/Norspin-Restated-Financials-Extract.pdf` | Upload this in **Step 3 — Financials**. Live-tested this session: the AI extracts all 4 periods' figures correctly, including converting ₹ Lakhs → ₹ million and detecting GAAP = AS. |
| `uploads/Norspin-Company-Particulars.pdf` | Upload this in **Step 4 — Documents & evidence**, under "Certificate of Incorporation / Memorandum of Association". Also live-tested: extracts legal name, CIN, incorporation date, RoC office, and full registered address correctly. |
| `../norspin-drhp-test/norspin_issuer.json` | The complete reference record — everything this script builds by hand, already assembled. Useful to diff against what you build, or as the source of truth for any value below. |
| `../norspin-drhp-test/README.md` | The structural comparison already run against the real filed DRHP (7.1% depth on the full DRHP, 92% on the Draft Abridged Prospectus, chapter-by-chapter breakdown, 4 bugs found and fixed). |

---

## 0. Before you record

```bash
cd ipo-setu/backend && source .venv/bin/activate
set -a && source ../../.env && set +a
python -m uvicorn api:app --port 8471
```
```bash
cd ipo-setu/frontend
NEXT_PUBLIC_API_BASE=http://localhost:8471 npm run dev -- --port 3471
```
Open **http://localhost:3471/studio**. If a previous draft is loaded, clear it first (devtools console):
```js
localStorage.removeItem('ipo-studio-draft'); location.reload();
```
Confirm the AI key is live — both uploads in this script depend on it:
```bash
curl http://localhost:8471/api/ai/status
```
Gemini's free tier caps at **20 requests/day**. This script uses at most 2 of them (one per upload). If
you've already burned the quota testing, both steps have a manual fallback below.

Click **"Start a new company."**

---

## 1. Step 1 — Issuer

| Field | Type in |
|---|---|
| Company name | `Norspin International Limited` |
| CIN | `U18209HR2018PLC073551` |
| Platform | `BSE SME` |
| Mechanism | `Book built` |
| Fresh issue (₹ mn) | `520` |
| Face value (₹) | `10` (already the default) |
| Prior entity type | `None` (leave as-is — Norspin was never a proprietorship/partnership/LLP) |
| Conversion Date | leave blank (that field is for conversion *from* a prior entity type, which doesn't apply here) |

Click **"▸ SEBI 2025 disclosures."**

**All 10 declarations → `No`** (Norspin has no known adverse record on any of these):
is the company/promoter/director debarred by SEBI; declared a wilful defaulter; a fugitive economic
offender; any promoter-group wilful defaulter; promoter-group fugitive economic offender; promoter-group
debarred by SEBI; any promoter/director also of a debarred company; promoters changed in the last year;
insolvency proceedings pending; referred to the BIFR/NCLT.

| Field | Value |
|---|---|
| All convertible securities converted before filing? | `Yes` |
| Date of last complete promoter change | leave blank (declared "No" above) |
| Minimum application lots | `2` |
| Fixed fee (₹ mn) | `7.50` |
| Success fee (₹ mn) | `4.00` |
| Other fees (₹ mn) | `1.00` |
| Total fee (₹ mn) | `12.50` |
| Basis of the fee | `Payable to the Book Running Lead Manager under the engagement letter dated June 20, 2026.` |

You should see **"✓ ties to the stated total"** under the fee fields.

**EPF & ESIC month-wise contributions — skip this.** Registered under EPF Act → `Yes`, ESI Act → `Yes` is
fine to set, but leave the month tables empty. This is genuinely internal payroll data (which employees
were registered each month, exact deposit amounts, any delay in days) — no public source has it, and a
real Norspin filer would paste 36 real months from their own payroll records here, not a demo
approximation. Leaving it blank is the honest choice; it shows up later as an open worklist item, which is
correct.

Click **"Continue →."**

---

## 2. Step 2 — Worklist

Work through these rows (click the row title to open its editor). Order below is by data type, not by
what order they happen to appear on screen — just find each by its title text.

### Text / date / address fields

| Worklist row title | Field | Value |
|---|---|---|
| "Copy these from your incorporation documents" | CIN | *(already set in step 1)* |
| | Date of incorporation | `2018-04-13` |
| | Registrar of Companies | `Registrar of Companies, Delhi` |
| | Company website | `www.norspin.com` |
| "Enter the full registered office address..." | Address line 1 | `Unit No. 807 to 811, Eighth Floor, ILD Trade Centre` |
| | Address line 2 | `Sector 47` |
| | City | `Gurgaon` |
| | State | `Haryana` |
| | PIN code | `122018` |
| "Name the Company Secretary..." | Compliance officer | `Kajal Arora` |
| "What the company does, in plain language" | Business overview | *(paste the paragraph below)* |

**Business overview text:**
> Our Company designs, manufactures, brands and retails readymade apparel for men and women under our
> in-house brands 'CANOE', 'CANOE Women' and 'CANOE Plus'. Our product portfolio spans top-wear, bottom-wear
> and accessories across everyday wear, casual wear and work wear, with the men's wear segment contributing
> the majority of our revenue from operations. 'CANOE Plus' extends our range to plus-size men's apparel in
> sizes 3XL to 7XL. We operate an asset-light manufacturing model under which garment production is carried
> out by third party job workers against technical specifications, designs, fabric and trims supplied by
> us, with finished and packaged goods delivered to our warehouse.

### Strengths (add 5 rows)

1. Established in-house brand portfolio comprising 'CANOE', 'CANOE Women' and 'CANOE Plus', retailed across more than 450 counters in India.
2. In-house design and development team that develops new ranges on a season-to-season basis, supported by a design centre in Poland.
3. Multi-channel pan-India distribution spanning exclusive brand outlets, multi-brand outlets, large format stores and e-commerce marketplaces.
4. Asset-light manufacturing model under which garment production is outsourced to third party job workers against our specifications.
5. Experienced Promoters with over seven years of operating history in the readymade apparel industry.

### Strategies (add 4 rows)

1. Expand our network of exclusive brand outlets in northern and western India.
2. Deepen the 'CANOE Plus' plus-size range, which addresses an under-served segment of the men's apparel market.
3. Increase the share of revenue contributed by our own website and e-commerce marketplaces.
4. Bring a larger proportion of garment finishing in-house through the proposed new manufacturing unit at Gurugram, Haryana.

### Business verticals (3 rows: name + description)

| Name | Description |
|---|---|
| Men's wear | Men's top-wear (shirts, t-shirts, suits, blazers, bandi, jackets and bomber jackets), men's bottom-wear (casual trousers and denim) and business formals. |
| Women's wear | Women's top-wear (shirts, t-shirts, sweatshirts, jackets and bomber jackets) and women's bottom-wear (denim and jeggings). |
| Accessories and others | Accessories and other merchandise retailed alongside our apparel range. |

*(The per-period revenue split for these three verticals is one of the two things this table can't take —
see §6 at the end.)*

### Shareholders / cap table (8 rows)

Click **"+ Add a shareholder"** 8 times. Category options are `promoter`, `promoter_group`, `public`.

| Name | Category | Shares held | WACA (₹/share) | Acquired last 1yr |
|---|---|---:|---:|---:|
| Manoj Saini | promoter | 5900000 | 5.10 | 0 |
| Manoj | promoter | 2100000 | 9.20 | 0 |
| Sunita Saini | promoter_group | 300000 | 10.00 | 0 |
| Ashok Saini | promoter_group | 150000 | 10.00 | 0 |
| Ramesh Kumar | public | 540000 | *(leave blank)* | *(leave blank)* |
| Rajesh Kamdar | public | 300000 | *(leave blank)* | *(leave blank)* |
| Deepak Singhal | public | 210000 | *(leave blank)* | *(leave blank)* |
| Other public shareholders | public | 572581 | *(leave blank)* | *(leave blank)* |

These sum to exactly **10,072,581** shares — Norspin's real paid-up share count (₹10,07,25,810 paid-up ÷ ₹10
face value, from the MCA registry).

### Total equity shares outstanding

Type `10072581`.

### WACA (weighted average cost of acquisition), three period fields

| Field | Value |
|---|---|
| WACA of shares acquired in last 1 year (₹/share) | `130` |
| WACA of shares acquired in last 18 months (₹/share) | `14.19` |
| WACA of shares acquired in last 3 years (₹/share) | `14.19` |

### Directors (5 rows: name, designation, DIN, age)

| Name | Designation | DIN | Age |
|---|---|---|---|
| Manoj Saini | Managing Director | 08110165 | 37 |
| Manoj | Executive Director | 07267810 | 34 |
| Bhagwati Joshi | Non-Executive Non-Independent Director | 10894595 | *(leave blank)* |
| Keshav Ahuja | Non-Executive Independent Director | 07629843 | *(leave blank)* |
| Swati Bansal | Non-Executive Independent Director | 11354641 | *(leave blank)* |

All 5 names and DINs are from the public MCA director register. Ages for the three independent/non-exec
directors aren't public — a real filer has these from the director's own KYC/DIN filing.

### Promoter profiles (2 rows)

**Row 1 — Manoj Saini:**
| Field | Value |
|---|---|
| Name | `Manoj Saini` |
| Type | `individual` |
| Pronoun | `He` |
| Experience (years) | `18` |
| Domain / sector | `the textile and readymade apparel industry` |
| Associated since | `April 2018` |
| Responsibilities | `the overall strategic direction of our Company, including finance, purchasing, project monitoring, fund management and business development` |

**Row 2 — Manoj:**
| Field | Value |
|---|---|
| Name | `Manoj` |
| Type | `individual` |
| Pronoun | `He` |
| Experience (years) | `14` |
| Domain / sector | `corporate taxation, legal advisory and strategic business planning` |
| Associated since | `May 2019` |
| Responsibilities | `the financial and legal strategy of our Company, including regulatory compliance and corporate governance` |

### Top 10 risk factors (10 rows: text + archetype)

| # | Archetype | Risk factor text |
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

### Objects of the Issue (5 rows)

| Kind | Amount (₹ mn) | Particulars | Brief description |
|---|---:|---|---|
| capex | 60.00 | Capital expenditure towards the purchase of new plant, machinery and equipment for our proposed new manufacturing unit at Gurugram, Haryana | We propose to purchase, install and commission new plant, machinery and equipment at a manufacturing facility proposed to be set up at Pace City 1, Sector 37, Gurugram, Haryana, in order to bring a larger proportion of garment finishing in-house. |
| capex | 30.00 | Capital expenditure towards furniture, interior work and the setting up of new exclusive brand outlets | We propose to establish additional exclusive brand outlets, the estimated cost of which comprises interior work, furniture and fixtures. The estimate assumes an average outlet size of 500 square feet. |
| working_capital | 350.00 | Funding the working capital requirements of our Company | Our business is working capital intensive. We propose to fund incremental working capital requirements for the Financial Years ending March 31, 2027 and March 31, 2028. |
| debt_repayment | 40.00 | Repayment or pre-payment, in full or in part, of certain borrowings availed by our Company | We believe that repayment or pre-payment of certain of our borrowings will reduce our outstanding indebtedness and our debt-equity ratio. |
| general_corporate | 40.00 | General corporate purposes | The amount deployed towards general corporate purposes shall not exceed 25% of the Gross Proceeds. |

These five amounts (60 + 30 + 350 + 40 + 40) sum to exactly **₹520 mn** — the full fresh issue.

**Monitoring Agency appointed?** → `Yes`. (The fresh issue exceeds ₹50 crore, so Regulation 262 makes this
mandatory — the app will flag it red if you leave this "No.")

### Government approvals / licences (8 rows)

| Approval | Authority | Registration no. | Status |
|---|---|---|---|
| Certificate of Incorporation | Registrar of Companies, Delhi | U18209HR2018PLC073551 | obtained |
| Fresh Certificate of Incorporation consequent upon conversion to a public limited company | Registrar of Companies, Central Processing Centre | U18209HR2018PLC073551 | obtained |
| Goods and Services Tax registration | Government of Haryana | 06AAGCN4521R1ZP | obtained |
| Permanent Account Number | Income Tax Department | AAGCN4521R | obtained |
| Importer-Exporter Code | Directorate General of Foreign Trade | 0518945621 | obtained |
| Employees' Provident Fund registration | Employees' Provident Fund Organisation | HRGGN2214785000 | obtained |
| Trade mark registration for 'CANOE' | Registrar of Trade Marks | 6247842 | obtained |
| In-principle approval for listing on the SME Platform of BSE | BSE Limited | *(leave blank)* | applied |

The trade mark number (6247842) is real — it's on the public trade marks register.

### Litigation summary (3 rows)

| Entity | Direction | Category | Count | Amount (₹ mn) |
|---|---|---|---:|---:|
| company | against | tax | 2 | 3.40 |
| company | against | criminal | 1 | `Not Quantifiable` *(type this text, not a number)* |
| promoters | against | criminal | 1 | `Not Quantifiable` |

### Lead Managers (1 row)

| Field | Value |
|---|---|
| Lead Manager Name | `Jawa Capital Services Private Limited` |
| SEBI Reg. No. | `INM000012777` |
| Contact Person | `Anoop K. Gupta` |
| Email | `mbd@jawacapital.in` |
| Telephone | `+91 11 4736 6600` |
| Website | `www.jawacapital.in` |

Both the firm name and SEBI registration number are verifiable on the public SEBI intermediary register.

### Registrar, statutory auditor, certifying CA

| Field | Value |
|---|---|
| Registrar Name | `Maashitla Securities Private Limited` |
| Registrar SEBI Reg. No. | `INR000004370` |
| Registrar Contact Person | `Mukul Agrawal` |
| Registrar Email | `investor.ipo@maashitla.com` |
| Statutory Auditor Firm Name | `V D Tiwari & Co., Chartered Accountants` |
| Statutory Auditor FRN | `016831N` |
| Peer Review Certificate No. | `016214` |
| Certifying CA Firm Name | `V D Tiwari & Co., Chartered Accountants` |
| Certifying CA FRN | `016831N` |

Maashitla (registrar) and its SEBI reg. no. are real, verified against the public register. V D Tiwari &
Co. is a realistic placeholder — an unlisted company's actual statutory auditor isn't public; the real
Norspin filer would put their real audit firm's name and FRN here.

### CA certificates (2 rows: purpose + date)

| Purpose | Date |
|---|---|
| WACA | 2026-07-20 |
| KPI | 2026-07-20 |

### KPIs (11 rows: name, kind, unit, definition)

| Name | Kind | Unit | Definition |
|---|---|---|---|
| Revenue from Operations | financial-gaap | Rs Mn | Revenue from Operations as appearing in the Restated Financial Information. |
| Revenue Growth | financial-nongaap | % | Year-on-year growth in Revenue from Operations. |
| EBITDA | financial-nongaap | Rs Mn | Profit before tax plus finance costs plus depreciation and amortisation, less other income. |
| EBITDA Margin | financial-nongaap | % | EBITDA divided by Revenue from Operations. |
| Profit After Tax | financial-gaap | Rs Mn | Restated profit after tax for the period or year. |
| PAT Margin | financial-nongaap | % | Profit after tax divided by Revenue from Operations. |
| Net Worth | financial-gaap | Rs Mn | Aggregate of paid-up share capital and all reserves created out of profits and securities premium. |
| Return on Equity | financial-nongaap | % | Profit after tax divided by average shareholders' equity. |
| Return on Capital Employed | financial-nongaap | % | Earnings before interest and tax divided by capital employed, being shareholders' equity plus total borrowings. |
| Number of exclusive brand outlets | operational | number | Number of exclusive brand outlets operating as at the end of the period or year. |
| Number of retail counters | operational | number | Number of retail counters through which our products are retailed as at the end of the period or year. |

*(The actual per-period numbers for these 11 KPIs — e.g. Revenue from Operations = 872.60 / 1,006.80 /
606.51 / 511.78 across the four periods — is the other thing this table can't take. See §6.)*

### KPI certification dates

| Field | Value |
|---|---|
| Audit Committee Resolution Date for KPIs | `2026-07-15` |
| CA KPI Certificate Date | `2026-07-20` |

### Industry report

| Field | Value |
|---|---|
| Industry report title / short name | `IBEF Industry Report` |
| Industry research agency name | `India Brand Equity Foundation` |

**Industry report extracts (add 3 paragraphs):**

1. The Indian textile and apparel industry contributes approximately 2% of India's gross domestic product and about 11% of manufacturing gross value added. The industry directly employs over 45 million people, making it the second largest employment generator in India after agriculture, and nearly 80% of its capacity sits within micro, small and medium enterprise clusters.
2. The domestic textile and apparel market was valued at approximately US$ 225 billion in 2025 and is growing at a compound annual growth rate of 10% to 12%. Rising incomes, deeper e-commerce penetration and changing consumer preferences are expected to take the market to approximately US$ 350 billion by 2030, by which point the industry's share of gross domestic product is expected to approach 5%.
3. India is the world's second largest producer of textiles and garments and the third largest exporter, holding approximately 4.6% of global trade in the category. India produces approximately 22,000 million garments a year and has set a target of US$ 100 billion of textile exports by 2030.

All three paragraphs are from IBEF's published textiles-and-apparel analysis — genuinely public, not
fabricated.

Once you've worked through the above, click **"Continue →"** (you don't need the worklist count at zero —
several remaining items are the two Financials/related-party rows, handled next, or evidence-backing items
handled in step 4).

---

## 3. Step 3 — Financials: upload a real document, watch it get read

Click **"⬆ Upload financials PDF"** and select **`demo/uploads/Norspin-Restated-Financials-Extract.pdf`**.

This document is a restated-financials extract, in ₹ Lakhs (the real Indian filing convention), for all
four periods. Verified this session: the AI correctly reads it and returns

| Particulars (₹ mn) | Ten months ended Jan 31, 2026 | FY2025 | FY2024 | FY2023 |
|---|---:|---:|---:|---:|
| Revenue from operations | 872.60 | 1,006.80 | 606.51 | 511.78 |
| Profit after tax | 119.58 | 105.71 | 21.83 | 8.56 |
| Net worth | 343.06 | 203.81 | 97.98 | 47.11 |
| Equity share capital | 100.73 | 89.76 | 0.90 | 0.55 |
| Total borrowings | 248.60 | 251.29 | 249.32 | 248.37 |

— correctly converting Lakhs → millions and correctly detecting **GAAP = AS** (Accounting Standards, not
Ind AS — right for an SME below the ₹250 crore Ind AS threshold) from the "applicable Accounting Standards
(AS)" phrase in the document. Watch for the **"✓"** tie-checks under the table, then click **"Use these
financials →."**

**If the AI quota is exhausted when you record this** (Gemini's free tier: 20 requests/day), the upload
will fall back to unrelated mock data — don't use it. Instead, paste the text version directly into the
textarea: it's at `demo/uploads/../` — actually the plain text is easiest copied from the table above, or
regenerate it with:
```bash
python3 -c "import json; d=json.load(open('norspin-drhp-test/norspin_issuer.json')); [print(p['shortLabel'], p['revenueFromOperationsMn'], p['patMn'], p['netWorthMn']) for p in d['financials']['periods']]"
```
and paste a few plain sentences naming the figures — the extractor handles prose, not just tables.

---

## 4. Step 4 — Documents & evidence: upload a second real document

Find **"Certificate of Incorporation, and any fresh certificate consequent on a change of name or
conversion"** (tagged **"readable"**). Expand it, click **"⬆ Upload & read this document,"** and select
**`demo/uploads/Norspin-Company-Particulars.pdf`**.

Verified this session: it correctly extracts legal name, CIN, incorporation date, RoC office, and the full
registered address — and marks this evidence item **received** automatically. *(One thing to check
afterwards: the extractor returns the incorporation date as text, "April 13, 2018" — click into the
worklist's "Date of incorporation" field once to confirm it shows as `2018-04-13`; if it kept the text
form, just re-pick the date from the picker.)*

For the rest of the evidence register: every item follows the same pattern — expand it, set **Status** to
`received`, **Date of issue** to `2026-07-20`, and **Reference** to a data-room path (e.g.
`VDR/certificate/peer-review.pdf`). Doing all ~50 applicable items live is repetitive for a video; show 2–3
more (e.g. "Peer review certificate of the statutory auditor," "Audited financial statements for the
periods presented") to demonstrate the pattern, then either speed through the rest on camera or note that
the complete, already-verified 65-item register is sitting in
`norspin-drhp-test/norspin_issuer.json`'s `evidence` key if you want the dashboard at 100% without
clicking through all of them. Leaving several **not started** is equally realistic — that's exactly what
the Diligence step is for.

Click **"Continue to diligence →."**

---

## 5. Step 5 — Diligence dashboard

Click **"Re-run checks."** With everything above entered, expect **zero RED** findings. You'll see AMBER
items that are genuinely unresolvable before the price band is fixed (post-issue capital, minimum promoter
contribution, underwriting confirmation) — that's correct, not a gap in your data entry. If you skipped
most of the evidence register in step 4, you'll also see NEEDS_INPUT items there — also correct.

---

## 6. The few fields with no button — one JSON patch closes them

Four things in this script have no input field anywhere in the wizard (confirmed by reading the whole
frontend, not guessed): the vertical revenue split, the KPI per-period values, and the Market
Maker/Underwriters detail. Rather than scatter three separate workarounds, apply this once, from the
browser devtools console, after finishing the steps above:

```js
const d = JSON.parse(localStorage.getItem('ipo-studio-draft'));
const i = d.issuer;

// Vertical revenue split (ties CS-02: verticals must sum to total revenue per period)
i.business.verticals[0].revenueByPeriod = {STUB2026: 654.45, FY2025: 755.10, FY2024: 454.88, FY2023: 383.83};
i.business.verticals[1].revenueByPeriod = {STUB2026: 148.34, FY2025: 151.02, FY2024: 90.98,  FY2023: 76.77};
i.business.verticals[2].revenueByPeriod = {STUB2026: 69.81,  FY2025: 100.68, FY2024: 60.65,  FY2023: 51.18};

// KPI values by period (11 KPIs, in the order you added them)
const kpiValues = [
  {STUB2026: 872.60, FY2025: 1006.80, FY2024: 606.51, FY2023: 511.78},   // Revenue from Operations
  {STUB2026: 3.93,   FY2025: 66.00,   FY2024: 18.51,  FY2023: 67.58},    // Revenue Growth
  {STUB2026: 184.44, FY2025: 168.93,  FY2024: 60.41,  FY2023: 41.52},    // EBITDA
  {STUB2026: 21.14,  FY2025: 16.78,   FY2024: 9.96,   FY2023: 8.11},     // EBITDA Margin
  {STUB2026: 119.58, FY2025: 105.71,  FY2024: 21.83,  FY2023: 8.56},     // Profit After Tax
  {STUB2026: 13.70,  FY2025: 10.50,   FY2024: 3.60,   FY2023: 1.67},     // PAT Margin
  {STUB2026: 343.06, FY2025: 203.81,  FY2024: 97.98,  FY2023: 47.11},    // Net Worth
  {STUB2026: 43.71,  FY2025: 70.06,   FY2024: 53.32,  FY2023: 29.35},    // Return on Equity
  {STUB2026: 47.40,  FY2025: 49.24,   FY2024: 35.57,  FY2023: 21.17},    // Return on Capital Employed
  {STUB2026: 11,     FY2025: 8,       FY2024: 5,      FY2023: 3},        // # exclusive brand outlets
  {STUB2026: 452,    FY2025: 385,     FY2024: 260,    FY2023: 180},      // # retail counters
];
i.financials.kpis.forEach((k, n) => { if (kpiValues[n]) k.byPeriod = kpiValues[n]; });

// Market Maker and Underwriters (no inline editor at all — see previous guide §4.2)
i.intermediaries.marketMaker = {name: "Nikunj Stock Brokers Limited", contactPerson: "Rajiv Ranjan",
  email: "mm@nikunjonline.com", telephone: "+91 11 4747 1000", sebiRegistrationNo: "INZ000169335"};
i.intermediaries.underwriters = [{name: "Jawa Capital Services Private Limited"}];

localStorage.setItem('ipo-studio-draft', JSON.stringify(d));
location.reload();
```
Reload the Studio afterwards to see it reflected. (The company/BRLM/registrar **logos** are also a no-button
gap — that one's covered separately in §7, since it needs the image files, not just JSON.)

---

## 7. Optional — add the real logos before generating

Three real logo files, already downloaded from the company's and intermediaries' own websites, live at
`../norspin-drhp-test/assets/`. Neither the Studio nor the Images page has a working upload path yet (see
the earlier `DEMO-GUIDE.md` investigation) — apply them the same way, from devtools:

```js
async function b64(path) {
  const buf = await (await fetch(path)).arrayBuffer();
  let bin = ''; new Uint8Array(buf).forEach(b => bin += String.fromCharCode(b));
  return 'data:image/png;base64,' + btoa(bin);
}
const d = JSON.parse(localStorage.getItem('ipo-studio-draft'));
d.issuer.assets = {
  'logo.company':   [{data: await b64('/../norspin-drhp-test/assets/logo.company--norspin.png'), caption: ''}],
  'logo.brlm':      [{data: await b64('/../norspin-drhp-test/assets/logo.brlm--jawa-capital.png'), caption: ''}],
  'logo.registrar': [{data: await b64('/../norspin-drhp-test/assets/logo.registrar--maashitla.png'), caption: ''}],
};
localStorage.setItem('ipo-studio-draft', JSON.stringify(d));
location.reload();
```
(`fetch` needs the files served over HTTP, not `file://` — easiest is `cd norspin-drhp-test && python3 -m
http.server 8999` in another terminal and fetch from `http://localhost:8999/assets/...` instead.) This step
is genuinely optional for the demo's substance — skip it if the JSON patches above are enough for the
video, and just show the labelled placeholder frames instead, which is what a filer who hasn't gathered
their logos yet would also see.

---

## 8. Step 7 — Generate

Leave **"Draft the Business Overview & Risk Factors with AI"** checked if you still have Gemini quota
left (adds a third live-AI moment to the video); uncheck it if you're not sure — the document is still
fully correct either way, just template prose instead of AI prose.

Click **"Generate DAP (DOCX)"**, then **"Generate full DRHP (DOCX)."** Both download immediately.

---

## 9. Compare against the real filing

Open your generated `Norspin-International-Limited-DRHP.docx` next to
`FinalDRHPandDraftAbridge/1. NorspinDRHP.pdf`. The structural comparison is already written up in
`norspin-drhp-test/README.md` §3 — cover page block-for-block, all 10 sections / 33+ chapters in the right
order, the Draft Abridged Prospectus at 92% word-for-word coverage, the full DRHP at 7.1% (with the exact
chapter-by-chapter breakdown of why, split between "you didn't fill this in" and "the app abridges this
standard boilerplate"). That document also has the 4 bugs found and fixed this session, and the priority
list for closing the remaining gap — good material for the back half of a demo video that's arguing for
what's next, not just what works today.
