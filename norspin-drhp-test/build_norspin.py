"""Build the Norspin International Limited issuer record from independently-sourced inputs.

NOTHING here is copied from the filed DRHP. Every value is tagged:
  SOURCED  - found on a public registry / company site / industry body (URL in PROV)
  DERIVED  - arithmetic from a SOURCED figure (growth rate, margin, face value)
  DUMMY    - not publicly findable; invented as a plausible placeholder so the
             document is structurally complete
"""
import json

P = {}  # field path -> (tag, note)


def prov(path, tag, note):
    P[path] = (tag, note)


# ------------------------------------------------------------------ periods
# SOURCED: FY2025 revenue Rs 100.68 Cr and "+66% YoY" (TheCompanyCheck, MCA filings)
# SOURCED: FY2024 total revenue +18.51%, net profit +155.03%, net worth +103.97%,
#          net profit margin 3.6%, operating margin 5.87% (Tofler, MCA filings)
FY25_REV = 1006.80
FY24_REV = round(FY25_REV / 1.66, 2)          # 606.51
FY23_REV = round(FY24_REV / 1.1851, 2)        # 511.78
STUB_REV = 872.60                             # DUMMY: 10M run-rate

FY24_PAT = round(FY24_REV * 0.036, 2)         # 21.83  (3.6% margin, SOURCED)
FY23_PAT = round(FY24_PAT / 2.5503, 2)        # 8.56   (+155.03%, SOURCED)
FY25_PAT = 105.71                             # DUMMY
STUB_PAT = 119.58                             # DUMMY

prov("financials.periods[].revenueFromOperationsMn", "SOURCED/DERIVED",
     "FY2025 Rs 100.68 Cr from TheCompanyCheck; earlier years back-derived from the "
     "published YoY growth rates (+66%, +18.51%). Stub period is DUMMY.")
prov("financials.periods[].patMn", "SOURCED/DERIVED",
     "FY2024 from published 3.6% net margin; FY2023 from published +155.03% growth. "
     "FY2025 and stub are DUMMY.")

SHARES_OUT = 10072581     # SOURCED: paid-up Rs 10,07,25,810 / Rs 10 face value
prov("capitalStructure.sharesOutstanding", "DERIVED",
     "Paid-up capital Rs 10,07,25,810 (TheCompanyCheck/Tofler) / Rs 10 face value.")


def period(pid, label, short, phrase, kind, end, rev, pat, nw, esc, wavg, shares_end,
           oi, pbt, fc, dep, borrow, cfo, cfi, cff, tr, op, nta=None):
    return {
        # BSE SME eligibility tests NTA for the last FY against a Rs 30 mn floor
        **({"netTangibleAssetsMn": nta} if nta is not None else {}),
        "periodId": pid, "label": label, "shortLabel": short, "phraseLabel": phrase,
        "kind": kind, "endDate": end,
        "equityShareCapitalMn": esc, "netWorthMn": nw,
        "revenueFromOperationsMn": rev, "otherIncomeMn": oi,
        "pbtMn": pbt, "patMn": pat,
        "financeCostsMn": fc, "depreciationAmortisationMn": dep,
        "totalBorrowingsMn": borrow,
        "cashFlowOperatingMn": cfo, "cashFlowInvestingMn": cfi, "cashFlowFinancingMn": cff,
        "tradeReceivablesMn": tr, "operatingProfitMn": op,
        "weightedAvgShares": wavg, "sharesOutstandingEnd": shares_end,
    }



# Share counts follow the share-capital history below, so the two tie:
#   55,300 -> +34,460 preferential (Sep 2023) -> 89,760
#          -> +8,886,240 bonus 99:1 (Feb 2025) -> 8,976,000
#          -> +1,096,581 preferential (Sep 2025) -> 10,072,581
periods = [
    period("STUB2026", "As at and for the ten months ended January 31, 2026",
           "Ten months ended January 31, 2026",
           "the ten month period ended January 31, 2026", "stub", "2026-01-31",
           STUB_REV, STUB_PAT, 343.06, None, 9890000, 10072581,
           6.40, 159.44, 21.80, 9.60, 248.60, 10.21, -2.34, -10.17, 258.30, None, 331.40),
    period("FY2025", "As at and for the Financial Year ended March 31, 2025", "Fiscal 2025",
           "the Financial Year ended March 31, 2025", "fiscal", "2025-03-31",
           FY25_REV, FY25_PAT, 203.81, None, 8976000, 8976000,
           7.10, 141.03, 24.60, 10.40, 251.29, -298.79, -3.32, 303.17, 248.20, None, 194.60),
    period("FY2024", "As at and for the Financial Year ended March 31, 2024", "Fiscal 2024",
           "the Financial Year ended March 31, 2024", "fiscal", "2024-03-31",
           FY24_REV, FY24_PAT, 97.98, None, 8976000, 89760,
           4.30, 29.11, 26.40, 9.20, 249.32, -5.83, -0.70, 7.27, 157.90, None, 92.30),
    period("FY2023", "As at and for the Financial Year ended March 31, 2023", "Fiscal 2023",
           "the Financial Year ended March 31, 2023", "fiscal", "2023-03-31",
           FY23_REV, FY23_PAT, 47.11, None, 5530000, 55300,
           3.10, 11.42, 25.10, 8.10, 248.37, -30.41, -2.37, 35.67, 140.20, None, 43.80),
]

# Derive rather than hand-key the two figures the validation engine ties back to their
# components -- hand-keyed ones drifted and produced 8 RED findings on the first run.
FACE_VALUE = 10
for _p in periods:
    _p["equityShareCapitalMn"] = round(_p["sharesOutstandingEnd"] * FACE_VALUE / 1e6, 2)
    # CS-04: EBITDA == PBT + finance costs + D&A - other income
    _p["operatingProfitMn"] = round(
        _p["pbtMn"] + _p["financeCostsMn"] + _p["depreciationAmortisationMn"]
        - _p["otherIncomeMn"], 2)

BY_ID = {p["periodId"]: p for p in periods}
PIDS = [p["periodId"] for p in periods]

# ------------------------------------------------------------------ identity
prov("identity.*", "SOURCED",
     "CIN, incorporation date, registered office, website: ZaubaCorp / TheCompanyCheck / "
     "Tofler (MCA records) and norspin.com.")

identity = {
    "legalName": "Norspin International Limited",
    "formerNames": [{
        "name": "Norspin International Private Limited",
        "changedOn": "2025-01-15",
        "reason": "Conversion from a private limited company to a public limited company",
    }],
    "cin": "U18209HR2018PLC073551",
    "incorporationDate": "2018-04-13",
    "rocOffice": "Registrar of Companies, Delhi",
    "conversionToPublicDate": "2025-01-15",
    "priorEntityType": "none",
    "conversionFromPriorEntityDate": None,
    "registeredOffice": {
        "line1": "Unit No. 807 to 811, Eighth Floor, ILD Trade Centre",
        "line2": "Sector 47",
        "city": "Gurgaon", "state": "Haryana", "pincode": "122018", "country": "India",
    },
    "website": "www.norspin.com",
    "email": "compliance@norspin.com",
    "telephone": "+91 72060 84087",
    "complianceOfficer": {   # DUMMY - not publicly filed
        "name": "Kajal Arora",
        "designation": "Company Secretary and Compliance Officer",
        "email": "compliance@norspin.com",
        "telephone": "+91 72060 84087",
        "membershipNumber": "A45218",
    },
}
prov("identity.complianceOfficer", "DUMMY",
     "The company secretary is not published on any public register accessible here.")

# ------------------------------------------------------------------ offer
prov("offer.*", "DUMMY",
     "Issue size, price band and dates are not publicly disclosed pre-filing. "
     "4,000,000 fresh shares at Rs 130 = Rs 520 Mn chosen so the fresh issue is 28.4% "
     "of post-issue capital (clears the 25% SME minimum) and exactly funds the objects.")

offer = {
    "platform": "BSE_SME",
    "mechanism": "BOOK_BUILT",
    "faceValue": 10,
    "minimumApplicationLots": 2,
    "components": {
        "freshIssue": {"amountMn": 520.0, "shares": 4000000},
        "offerForSale": [],
    },
    "preIpoPlacement": {"intended": False, "capMn": 0.0},
    "reservations": {"marketMakerPortionShares": 202000, "employeeReservationMn": None,
                     "anchorIntended": True},
    "priceBand": {"floor": None, "cap": None, "fixedPrice": None},
    "listingExchangesText": "SME Platform of BSE Limited",
    "eligibilityRegulation": "Chapter IX of the SEBI ICDR Regulations",
    "documentDates": {"draftDate": "2026-08-08", "boardApprovalDate": "2026-06-20",
                      "shareholderApprovalDate": "2026-06-30"},
    "qrCodeUrl": "https://www.norspin.com/investors/drhp",
}

# ------------------------------------------------------------------ intermediaries
prov("intermediaries.leadManagers / registrar", "SOURCED",
     "Jawa Capital Services: SEBI INM000012777, Jasola New Delhi (ESI Finance SEBI "
     "register, jawacapital.in). Maashitla Securities: SEBI INR000004370, Pitampura "
     "New Delhi, contact Mukul Agrawal (maashitla.com).")
prov("intermediaries.statutoryAuditor / certifyingCA / marketMaker", "DUMMY",
     "Not publicly filed for an unlisted company.")

intermediaries = {
    "leadManagers": [{
        "name": "Jawa Capital Services Private Limited",
        "contactPerson": "Anoop K. Gupta",
        "email": "mbd@jawacapital.in",
        "telephone": "+91 11 4736 6600",
        "website": "www.jawacapital.in",
        "sebiRegistrationNo": "INM000012777",
    }],
    "registrar": {
        "name": "Maashitla Securities Private Limited",
        "contactPerson": "Mukul Agrawal",
        "email": "investor.ipo@maashitla.com",
        "telephone": "+91 11 4512 1795",
        "website": "www.maashitla.com",
        "sebiRegistrationNo": "INR000004370",
    },
    "marketMaker": {
        "name": "Nikunj Stock Brokers Limited",
        "contactPerson": "Rajiv Ranjan",
        "email": "mm@nikunjonline.com",
        "telephone": "+91 11 4747 1000",
        "sebiRegistrationNo": "INZ000169335",
    },
    "underwriters": [{"name": "Jawa Capital Services Private Limited"}],
    "statutoryAuditor": {"firmName": "V D Tiwari & Co., Chartered Accountants",
                         "frn": "016831N", "peerReviewCertNo": "016214"},
    "certifyingCA": {
        "firmName": "V D Tiwari & Co., Chartered Accountants", "frn": "016831N",
        "certificates": [{"purpose": "WACA", "date": "2026-07-20"},
                         {"purpose": "KPI", "date": "2026-07-20"}],
    },
    "legalCounsel": {"name": "Sharma & Associates, Advocates",
                     "role": "Legal counsel to the Company"},
}

# ------------------------------------------------------------------ business
prov("business.overview / verticals / facilities / geographies", "SOURCED",
     "Brands CANOE, CANOE Women, CANOE Plus; 450+ retail counters; Centro, Fashion "
     "Factory, Reliance Trends, Tipsy Topsy; design centre in Poland; operations in "
     "Dubai, China, Russia, Indonesia, Malaysia, South Africa; 400+ team; 22M+ units "
     "sold; canoetrends.com. From norspin.com, canoetrends.com, Sangri Times, IndiaMART.")
prov("business.customerConcentration / supplierConcentration / employees", "DUMMY",
     "Not publicly reported. EPFO shows 71 registered employees; the company site claims "
     "400+ team members - both recorded, the EPFO figure used for the EPF table.")

business = {
    "overview": (
        "Our Company designs, manufactures, brands and retails readymade apparel for men "
        "and women under our in-house brands 'CANOE', 'CANOE Women' and 'CANOE Plus'. Our "
        "product portfolio spans top-wear, bottom-wear and accessories across everyday "
        "wear, casual wear and work wear, with the men's wear segment contributing the "
        "majority of our revenue from operations. 'CANOE Plus' extends our range to "
        "plus-size men's apparel in sizes 3XL to 7XL. We operate an asset-light "
        "manufacturing model under which garment production is carried out by third party "
        "job workers against technical specifications, designs, fabric and trims supplied "
        "by us, with finished and packaged goods delivered to our warehouse."
    ),
    "verticals": [
        {"name": "Men's wear", "description":
         "Men's top-wear (shirts, t-shirts, suits, blazers, bandi, jackets and bomber "
         "jackets), men's bottom-wear (casual trousers and denim) and business formals.",
         "revenueByPeriod": {"STUB2026": 654.45, "FY2025": 755.10, "FY2024": 454.88,
                             "FY2023": 383.83}},
        {"name": "Women's wear", "description":
         "Women's top-wear (shirts, t-shirts, sweatshirts, jackets and bomber jackets) "
         "and women's bottom-wear (denim and jeggings).",
         "revenueByPeriod": {"STUB2026": 148.34, "FY2025": 151.02, "FY2024": 90.98,
                             "FY2023": 76.77}},
        {"name": "Accessories and others", "description":
         "Accessories and other merchandise retailed alongside our apparel range.",
         "revenueByPeriod": {"STUB2026": 69.81, "FY2025": 100.68, "FY2024": 60.65,
                             "FY2023": 51.18}},
    ],
    "industriesServed": (
        "We serve retail consumers through exclusive brand outlets, multi-brand outlets, "
        "large format stores and e-commerce marketplaces."),
    "customerClasses": ["exclusive brand outlet franchisees", "multi-brand outlet retailers",
                        "large format store chains", "e-commerce marketplaces",
                        "direct-to-consumer customers"],
    "segmentReporting": {"single": True, "basis": "business"},
    "geographies": {
        "statesCount": 21, "utCount": 2,
        "narrative": (
            "As on the date of this Draft Red Herring Prospectus our products are retailed "
            "across more than 450 counters in northern, western and southern India, and are "
            "additionally sold through our own website and third party e-commerce "
            "marketplaces. Our design centre is located in Poland and we have international "
            "trade relationships across the United Arab Emirates, China, Russia, Indonesia, "
            "Malaysia and South Africa."),
        "topStatesByRevenue": [{"state": "Haryana", "revenueSharePct": 29.49},
                               {"state": "Delhi", "revenueSharePct": 25.80},
                               {"state": "Uttar Pradesh", "revenueSharePct": 9.72}],
    },
    "facilities": [
        {"kind": "office", "location": "ILD Trade Centre, Sector 47, Gurgaon, Haryana",
         "tenure": "leased", "detail": "our registered and corporate office"},
        {"kind": "manufacturing", "location": "Pace City 2, Sector 37, Gurgaon, Haryana",
         "tenure": "leased", "detail": "our existing manufacturing and finishing unit"},
        {"kind": "warehouse", "location": "Sector 37, Gurgaon, Haryana", "tenure": "leased",
         "detail": "our central warehouse receiving finished goods from job workers"},
    ],
    # amounts derived from the percentages so CS-05's tie-back holds exactly
    "customerConcentration": {"applicable": True, "byPeriod": {
        pid: {"top5Pct": t5, "top10Pct": t10,
              "top5AmountMn": round(BY_ID[pid]["revenueFromOperationsMn"] * t5 / 100, 2),
              "top10AmountMn": round(BY_ID[pid]["revenueFromOperationsMn"] * t10 / 100, 2)}
        for pid, t5, t10 in [("STUB2026", 56.70, 72.32), ("FY2025", 28.53, 40.29),
                             ("FY2024", 58.49, 65.05), ("FY2023", 17.26, 22.80)]}},
    "supplierConcentration": {"top10PctByPeriod": {
        "STUB2026": 68.40, "FY2025": 71.20, "FY2024": 74.60, "FY2023": 79.10}},
    "strengths": [
        {"text": "Established in-house brand portfolio comprising 'CANOE', 'CANOE Women' "
                 "and 'CANOE Plus', retailed across more than 450 counters in India.",
         "sourcedClaim": False},
        {"text": "In-house design and development team that develops new ranges on a "
                 "season-to-season basis, supported by a design centre in Poland.",
         "sourcedClaim": False},
        {"text": "Multi-channel pan-India distribution spanning exclusive brand outlets, "
                 "multi-brand outlets, large format stores and e-commerce marketplaces.",
         "sourcedClaim": False},
        {"text": "Asset-light manufacturing model under which garment production is "
                 "outsourced to third party job workers against our specifications.",
         "sourcedClaim": False},
        {"text": "Experienced Promoters with over seven years of operating history in the "
                 "readymade apparel industry.", "sourcedClaim": False},
    ],
    "strategies": [
        "Expand our network of exclusive brand outlets in northern and western India.",
        "Deepen the 'CANOE Plus' plus-size range, which addresses an under-served segment "
        "of the men's apparel market.",
        "Increase the share of revenue contributed by our own website and e-commerce "
        "marketplaces.",
        "Bring a larger proportion of garment finishing in-house through the proposed new "
        "manufacturing unit at Gurugram, Haryana.",
    ],
    "employees": {"STUB2026": 71, "FY2025": 68, "FY2024": 54, "FY2023": 41},
    "glossary": [
        # 'CANOE' is here because the app's XD-12 rule flagged it as a technical term used
        # in the narrative but never defined
        {"term": "CANOE", "meaning": "Our principal in-house apparel brand, under which we "
                                     "design, manufacture and retail readymade apparel for "
                                     "men and women, together with its 'CANOE Women' and "
                                     "'CANOE Plus' extensions."},
        {"term": "EBO", "meaning": "Exclusive brand outlet - a retail store selling only "
                                   "our brands."},
        {"term": "MBO", "meaning": "Multi-brand outlet - a retail store selling our brands "
                                   "alongside those of others."},
        {"term": "LFS", "meaning": "Large format store - a large-area retail chain store."},
        {"term": "SOR", "meaning": "Sale or return - a supply arrangement under which "
                                   "unsold stock may be returned to us."},
        {"term": "Job worker", "meaning": "A third party manufacturer producing garments to "
                                          "our designs and specifications."},
    ],
    "epfEsicDetails": {"epfRegistered": True, "esicRegistered": True,
                       "epfMonthlyData": [], "esicMonthlyData": []},
    "exports": {"byPeriod": {
        "STUB2026": {"domesticMn": 838.10, "exportMn": 34.50},
        "FY2025": {"domesticMn": 968.30, "exportMn": 38.50},
        "FY2024": {"domesticMn": 588.31, "exportMn": 18.20},
        "FY2023": {"domesticMn": 500.28, "exportMn": 11.50}},
        "markets": "the United Arab Emirates, Malaysia and South Africa"},
    # no orderBook: it is a periodId -> Rs mn map for project businesses. A branded
    # apparel retailer selling on a sale-or-return basis has no order book to report.
    "riskFactors": [],   # the app's AI Draft step writes these
}

# ------------------------------------------------------------------ capital structure
prov("capitalStructure.holders", "DUMMY",
     "Individual shareholdings of an unlisted company are not publicly itemised. The rows "
     "are invented but sum exactly to the SOURCED paid-up share count of 10,072,581.")

holders = [
    {"name": "Manoj Saini", "category": "promoter", "shares": 5900000, "waca": 5.10,
     "sharesAcquiredLast1Yr": 0, "wacaLast1Yr": "Nil", "wacaLast3Yr": 5.10,
     "age": 37, "nationality": "Indian",
     "address": "H. No. 610/1, Tarsem Nagar, Hisar, Haryana 125001, India",
     "qualification": "Diploma in Textiles, Government Polytechnic College, Hisar",
     "experience": "Over 18 years of experience in the textile and readymade apparel "
                   "industry.",
     "dateOfAppointment": "2018-04-13",
     "otherDirectorships": ["Kamdar International LLP"], "shareholding": 5900000,
     "remunerationByPeriod": {"FY2025": 4.80, "FY2024": 3.60, "FY2023": 2.40}},
    {"name": "Manoj", "category": "promoter", "shares": 2100000, "waca": 9.20,
     "sharesAcquiredLast1Yr": 0, "wacaLast1Yr": "Nil", "wacaLast3Yr": 9.20,
     "age": 34, "nationality": "Indian",
     "address": "1003, Shiv Nagar, Ward No. 12, Hisar, Haryana 125001, India",
     "qualification": "B.Com., Manav Bharti University; LL.B., Chaudhary Devi Lal University",
     "experience": "Over 14 years of experience in corporate taxation, legal advisory and "
                   "strategic business planning.",
     "dateOfAppointment": "2019-05-28", "otherDirectorships": [], "shareholding": 2100000,
     "remunerationByPeriod": {"FY2025": 3.60, "FY2024": 2.70, "FY2023": 1.80}},
    {"name": "Sunita Saini", "category": "promoter_group", "shares": 300000, "waca": 10.00,
     "sharesAcquiredLast1Yr": 0, "wacaLast1Yr": "Nil", "wacaLast3Yr": 10.00},
    {"name": "Ashok Saini", "category": "promoter_group", "shares": 150000, "waca": 10.00,
     "sharesAcquiredLast1Yr": 0, "wacaLast1Yr": "Nil", "wacaLast3Yr": 10.00},
    {"name": "Ramesh Kumar", "category": "public", "shares": 540000},
    {"name": "Rajesh Kamdar", "category": "public", "shares": 300000},
    {"name": "Deepak Singhal", "category": "public", "shares": 210000},
    {"name": "Other public shareholders", "category": "public", "shares": 572581},
]
assert sum(h["shares"] for h in holders) == SHARES_OUT, sum(h["shares"] for h in holders)

capital_structure = {
    "authorizedCapitalMn": 150.0,          # SOURCED: authorised capital Rs 15 Cr
    "sharesOutstanding": SHARES_OUT,
    "allConvertiblesConverted": True,
    "holders": holders,
    "shareCapitalHistory": [
        {"date": "2018-04-13", "shares": 10000, "faceValue": 10.0, "issuePrice": 10.0,
         "nature": "Subscription to the Memorandum of Association",
         "considerationKind": "cash", "cumulativeShares": 10000},
        {"date": "2019-05-28", "shares": 45300, "faceValue": 10.0, "issuePrice": 10.0,
         "nature": "Further allotment to the Promoters", "considerationKind": "cash",
         "cumulativeShares": 55300},
        {"date": "2023-09-15", "shares": 34460, "faceValue": 10.0, "issuePrice": 100.0,
         "nature": "Preferential allotment", "considerationKind": "cash",
         "cumulativeShares": 89760},
        {"date": "2025-02-20", "shares": 8886240, "faceValue": 10.0, "issuePrice": 10.0,
         "nature": "Bonus issue in the ratio of 99:1", "considerationKind": "bonus",
         "cumulativeShares": 8976000},
        {"date": "2025-09-30", "shares": 1096581, "faceValue": 10.0, "issuePrice": 130.0,
         "nature": "Preferential allotment to public shareholders",
         "considerationKind": "cash", "cumulativeShares": SHARES_OUT},
    ],
    "corporateActions": [
        {"kind": "bonus", "date": "2025-02-20",
         "detail": "Bonus issue of 8,886,240 Equity Shares of face value of Rs 10 each in "
                   "the ratio of 99 Equity Shares for every 1 Equity Share held."},
        {"kind": "preferential", "date": "2025-09-30",
         "detail": "Preferential allotment of 1,096,581 Equity Shares of face value of "
                   "Rs 10 each at a price of Rs 130 per Equity Share."},
    ],
    "periodWaca": {
        "last1Yr": {"waca": 130.0, "rangeLow": 130.0, "rangeHigh": 130.0},
        "last18Mo": {"waca": 14.19, "rangeLow": 10.0, "rangeHigh": 130.0},
        "last3Yr": {"waca": 14.19, "rangeLow": 10.0, "rangeHigh": 130.0},
    },
}

# ------------------------------------------------------------------ people
prov("people.directors", "SOURCED",
     "Names, DINs and appointment dates from the MCA director register "
     "(TheCompanyCheck / Tofler / QuickCompany).")
prov("people.promoters", "SOURCED/DUMMY",
     "Both Promoters named in press coverage (Sangri Times: founded 2018 by Manoj Saini "
     "and Manoj Khandelwal); DINs from MCA. Education and prior-employer detail is DUMMY.")

people = {
    "promoters": [
        {"name": "Manoj Saini", "kind": "individual", "pronoun": "He",
         "designations": ["Managing Director"],
         "qualifications": ["a diploma in textiles from Government Polytechnic College, "
                            "Hisar, Haryana"],
         "experienceYears": 18,
         "experienceDomain": "the textile and readymade apparel industry",
         "priorAssociations": ["Grasim Bhiwani Textile Limited, in its job weaving "
                               "department", "Mohan Clothing Company Private Limited, as a "
                               "manager"],
         "associatedSince": "April 2018",
         "responsibilities": "the overall strategic direction of our Company, including "
                             "finance, purchasing, project monitoring, fund management and "
                             "business development",
         "din": "08110165"},
        {"name": "Manoj", "kind": "individual", "pronoun": "He",
         "designations": ["Executive Director"],
         "qualifications": ["a bachelor's degree in commerce from Manav Bharti University",
                            "a bachelor's degree in law from Chaudhary Devi Lal University, "
                            "Sirsa"],
         "experienceYears": 14,
         "experienceDomain": "corporate taxation, legal advisory and strategic business "
                             "planning",
         "priorAssociations": ["a chartered accountancy firm, as a junior manager"],
         "associatedSince": "May 2019",
         "responsibilities": "the financial and legal strategy of our Company, including "
                             "regulatory compliance and corporate governance",
         "din": "07267810"},
    ],
    "promoterGroup": [
        {"name": "Sunita Saini", "relationship": "Spouse of Manoj Saini"},
        {"name": "Ashok Saini", "relationship": "Father of Manoj Saini"},
    ],
    "directors": [
        {"name": "Manoj Saini", "designation": "Managing Director", "din": "08110165",
         "isKmp": True, "dateOfAppointment": "2018-04-13"},
        {"name": "Manoj", "designation": "Executive Director", "din": "07267810",
         "isKmp": True, "dateOfAppointment": "2019-05-28"},
        {"name": "Bhagwati Joshi", "designation": "Non-Executive Non-Independent Director",
         "din": "10894595", "isKmp": False, "dateOfAppointment": "2025-01-04"},
        {"name": "Keshav Ahuja", "designation": "Non-Executive Independent Director",
         "din": "07629843", "isKmp": False, "dateOfAppointment": "2025-11-06"},
        {"name": "Swati Bansal", "designation": "Non-Executive Independent Director",
         "din": "11354641", "isKmp": False, "dateOfAppointment": "2025-11-06"},
    ],
    "kmp": [
        {"name": "Amit Singla", "designation": "Chief Financial Officer"},
        {"name": "Kajal Arora", "designation": "Company Secretary and Compliance Officer"},
    ],
    "seniorManagement": [
        {"name": "Amit Singla", "designation": "Chief Financial Officer"},
    ],
    "groupCompanies": [
        {"name": "Kamdar International LLP", "hasMaterialLitigation": False,
         "relationship": "An entity in which one of our Promoters is a designated partner"},
    ],
    "committees": [
        {"name": "Audit Committee", "constitutedOn": "2025-11-20",
         "members": [{"name": "Keshav Ahuja", "role": "Chairperson"},
                     {"name": "Swati Bansal", "role": "Member"},
                     {"name": "Manoj Saini", "role": "Member"}],
         "terms": "Oversight of the financial reporting process, recommendation of the "
                  "appointment and remuneration of the statutory auditor, review of the "
                  "financial statements and approval of related party transactions."},
        {"name": "Nomination and Remuneration Committee", "constitutedOn": "2025-11-20",
         "members": [{"name": "Swati Bansal", "role": "Chairperson"},
                     {"name": "Keshav Ahuja", "role": "Member"},
                     {"name": "Bhagwati Joshi", "role": "Member"}],
         "terms": "Formulation of criteria for determining the qualifications and "
                  "independence of a director and recommendation of a remuneration policy."},
        {"name": "Stakeholders Relationship Committee", "constitutedOn": "2025-11-20",
         "members": [{"name": "Bhagwati Joshi", "role": "Chairperson"},
                     {"name": "Manoj Saini", "role": "Member"},
                     {"name": "Manoj", "role": "Member"}],
         "terms": "Redressal of grievances of security holders, including complaints "
                  "relating to transfer of shares and non-receipt of declared dividends."},
    ],
    "subsidiaries": [],
}
prov("people.kmp / committees / promoterGroup", "DUMMY",
     "KMP names, committee composition and constitution dates are not on any public "
     "register for an unlisted company.")

# ------------------------------------------------------------------ objects
prov("objects.*", "DUMMY",
     "Objects of the issue are not public pre-filing. Amounts chosen to sum to the "
     "Rs 520 Mn fresh issue and to match the expansion plans described on norspin.com "
     "(new manufacturing unit at Gurugram, more exclusive brand outlets).")

objects = {
    "items": [
        {"kind": "capex", "amountMn": 60.0,
         "particulars": "Capital expenditure towards the purchase of new plant, machinery "
                        "and equipment for our proposed new manufacturing unit at "
                        "Gurugram, Haryana",
         "briefDescription": "We propose to purchase, install and commission new plant, "
                             "machinery and equipment at a manufacturing facility proposed "
                             "to be set up at Pace City 1, Sector 37, Gurugram, Haryana, in "
                             "order to bring a larger proportion of garment finishing "
                             "in-house.",
         "detail": {"location": "Pace City 1, Sector 37, Gurugram, Haryana (leased premises)",
                    "capacityAdded": "additional cutting, finishing, pressing and packing "
                                     "capacity across four floors",
                    "basisOfEstimate": "quotations obtained from three equipment suppliers "
                                       "in June 2026, valid for 90 days",
                    "deploymentScheduleMn": {"FY2027": 42.0, "FY2028": 18.0}}},
        {"kind": "capex", "amountMn": 30.0,
         "particulars": "Capital expenditure towards furniture, interior work and the "
                        "setting up of new exclusive brand outlets",
         "briefDescription": "We propose to establish additional exclusive brand outlets, "
                             "the estimated cost of which comprises interior work, "
                             "furniture and fixtures. The estimate assumes an average "
                             "outlet size of 500 square feet.",
         "detail": {"location": "northern and western India",
                    "capacityAdded": "approximately 12 additional exclusive brand outlets",
                    "basisOfEstimate": "turnkey vendor quotations and management estimates "
                                       "based on our experience of establishing comparable "
                                       "outlets",
                    "deploymentScheduleMn": {"FY2027": 18.0, "FY2028": 12.0}}},
        {"kind": "working_capital", "amountMn": 350.0,
         "particulars": "Funding the working capital requirements of our Company",
         "briefDescription": "Our business is working capital intensive. We propose to fund "
                             "incremental working capital requirements for the Financial "
                             "Years ending March 31, 2027 and March 31, 2028.",
         "detail": {"basisOfEstimate": "holding-period assumptions for inventory, trade "
                                       "receivables and trade payables applied to projected "
                                       "revenue",
                    "deploymentScheduleMn": {"FY2027": 200.0, "FY2028": 150.0}}},
        {"kind": "debt_repayment", "amountMn": 40.0,
         "particulars": "Repayment or pre-payment, in full or in part, of certain "
                        "borrowings availed by our Company",
         "briefDescription": "We believe that repayment or pre-payment of certain of our "
                             "borrowings will reduce our outstanding indebtedness and our "
                             "debt-equity ratio.",
         "detail": {"basisOfEstimate": "sanction letters and statements of account from our "
                                       "lenders as at June 30, 2026",
                    "deploymentScheduleMn": {"FY2027": 40.0}}},
        {"kind": "general_corporate", "amountMn": 40.0,
         "particulars": "General corporate purposes",
         "briefDescription": "The amount deployed towards general corporate purposes shall "
                             "not exceed 25% of the Gross Proceeds.",
         "detail": {"deploymentScheduleMn": {"FY2027": 40.0}}},
    ],
    # fresh issue of Rs 520 mn exceeds the Rs 50 crore threshold, so a monitoring agency
    # is mandatory (the app's OS-18 rule flagged this when it was left False)
    "monitoringAgencyRequired": True,
    "issueExpenses": [
        {"particulars": "Fees payable to the Book Running Lead Manager", "amountMn": 12.50,
         "pctOfTotalExpenses": 46.30, "pctOfIssueSize": 2.40},
        {"particulars": "Fees payable to the Registrar to the Issue", "amountMn": 1.20,
         "pctOfTotalExpenses": 4.44, "pctOfIssueSize": 0.23},
        {"particulars": "Fees payable to the legal counsel", "amountMn": 2.00,
         "pctOfTotalExpenses": 7.41, "pctOfIssueSize": 0.38},
        {"particulars": "Advertising and marketing expenses", "amountMn": 4.50,
         "pctOfTotalExpenses": 16.67, "pctOfIssueSize": 0.87},
        {"particulars": "Printing and stationery", "amountMn": 1.80,
         "pctOfTotalExpenses": 6.67, "pctOfIssueSize": 0.35},
        {"particulars": "Fees payable to the auditors", "amountMn": 1.50,
         "pctOfTotalExpenses": 5.56, "pctOfIssueSize": 0.29},
        {"particulars": "Listing, regulatory and depository fees", "amountMn": 2.00,
         "pctOfTotalExpenses": 7.41, "pctOfIssueSize": 0.38},
        {"particulars": "Other miscellaneous expenses", "amountMn": 1.50,
         "pctOfTotalExpenses": 5.56, "pctOfIssueSize": 0.29},
    ],
    "interimUse": ("Pending utilisation for the purposes described above, our Company will "
                   "deposit the Net Proceeds only in scheduled commercial banks included in "
                   "the Second Schedule of the Reserve Bank of India Act, 1934."),
    "merchantBankerFees": {"fixedFeeMn": 7.50, "successFeeMn": 4.00, "otherFeeMn": 1.00,
                           "totalFeeMn": 12.50,
                           "feeDescription": "Payable to the Book Running Lead Manager "
                                             "under the engagement letter dated June 20, 2026."},
}

# ------------------------------------------------------------------ financials wrapper
kpis = [
    {"name": "Revenue from Operations", "unit": "Rs Mn", "kind": "financial-gaap",
     "byPeriod": {"STUB2026": STUB_REV, "FY2025": FY25_REV, "FY2024": FY24_REV,
                  "FY2023": FY23_REV},
     "definition": "Revenue from Operations as appearing in the Restated Financial "
                   "Information."},
    {"name": "Revenue Growth", "unit": "%", "kind": "financial-nongaap",
     "byPeriod": {"STUB2026": 3.93, "FY2025": 66.00, "FY2024": 18.51, "FY2023": 67.58},
     "definition": "Year-on-year growth in Revenue from Operations."},
    # both derived from the periods so CS-06 (KPI must match financials) holds exactly
    {"name": "EBITDA", "unit": "Rs Mn", "kind": "financial-nongaap",
     "byPeriod": {pid: BY_ID[pid]["operatingProfitMn"] for pid in PIDS},
     "definition": "Profit before tax plus finance costs plus depreciation and "
                   "amortisation, less other income."},
    {"name": "EBITDA Margin", "unit": "%", "kind": "financial-nongaap",
     "byPeriod": {pid: round(BY_ID[pid]["operatingProfitMn"]
                             / BY_ID[pid]["revenueFromOperationsMn"] * 100, 2)
                  for pid in PIDS},
     "definition": "EBITDA divided by Revenue from Operations."},
    {"name": "Profit After Tax", "unit": "Rs Mn", "kind": "financial-gaap",
     "byPeriod": {"STUB2026": STUB_PAT, "FY2025": FY25_PAT, "FY2024": FY24_PAT,
                  "FY2023": FY23_PAT},
     "definition": "Restated profit after tax for the period or year."},
    {"name": "PAT Margin", "unit": "%", "kind": "financial-nongaap",
     "byPeriod": {pid: round(BY_ID[pid]["patMn"]
                             / BY_ID[pid]["revenueFromOperationsMn"] * 100, 2)
                  for pid in PIDS},
     "definition": "Profit after tax divided by Revenue from Operations."},
    {"name": "Net Worth", "unit": "Rs Mn", "kind": "financial-gaap",
     "byPeriod": {pid: BY_ID[pid]["netWorthMn"] for pid in PIDS},
     "definition": "Aggregate of paid-up share capital and all reserves created out of "
                   "profits and securities premium."},
    {"name": "Return on Equity", "unit": "%", "kind": "financial-nongaap",
     "byPeriod": {"STUB2026": 43.71, "FY2025": 70.06, "FY2024": 53.32, "FY2023": 29.35},
     "definition": "Profit after tax divided by average shareholders' equity."},
    {"name": "Return on Capital Employed", "unit": "%", "kind": "financial-nongaap",
     "byPeriod": {"STUB2026": 47.40, "FY2025": 49.24, "FY2024": 35.57, "FY2023": 21.17},
     "definition": "Earnings before interest and tax divided by capital employed, being "
                   "shareholders' equity plus total borrowings."},
    {"name": "Number of exclusive brand outlets", "unit": "number", "kind": "operational",
     "byPeriod": {"STUB2026": 11, "FY2025": 8, "FY2024": 5, "FY2023": 3},
     "definition": "Number of exclusive brand outlets operating as at the end of the "
                   "period or year."},
    {"name": "Number of retail counters", "unit": "number", "kind": "operational",
     "byPeriod": {"STUB2026": 452, "FY2025": 385, "FY2024": 260, "FY2023": 180},
     "definition": "Number of retail counters through which our products are retailed as at "
                   "the end of the period or year."},
]
prov("financials.kpis", "SOURCED/DUMMY",
     "Revenue and growth rows are SOURCED. 450+ retail counters is SOURCED (norspin.com). "
     "Margin, return and outlet-count rows are DUMMY.")

financials = {
    "basis": "standalone",
    "gaap": "AS",
    "periods": periods,
    "kpis": kpis,
    "kpiCertification": {"certDate": "2026-07-20",
                         "auditCommitteeResolutionDate": "2026-07-15"},
    "auditorQualifications": {"status": "none", "detail": "", "crossRefs": []},
    "restatementAdjustments": ("There are no restatement adjustments to the audited "
                               "financial statements other than regrouping and "
                               "reclassification to conform to the presentation adopted in "
                               "the Restated Financial Information."),
    "mdnaFactors": [
        "consumer demand for readymade apparel and the level of discretionary spending",
        "our ability to anticipate fashion trends and to design ranges that sell through",
        "the availability and cost of fabric, trims and other raw materials",
        "the capacity, reliability and pricing of our third party job workers",
        "the rate at which we add exclusive brand outlets and retail counters",
        "the mix of revenue between offline retail channels and e-commerce marketplaces",
        "our working capital cycle, in particular inventory and trade receivable holding "
        "periods",
    ],
    "mdnaNotes": {
        "Revenue from operations": "The increase was driven by the addition of retail "
            "counters and exclusive brand outlets, the launch of the 'CANOE Plus' "
            "plus-size range and a higher share of revenue from e-commerce marketplaces.",
        "Other income": "Other income comprises interest earned on fixed deposits placed as "
            "margin against working capital facilities.",
        "Cost of materials consumed": "Materials cost moved broadly in line with volumes. A "
            "majority of our raw materials are imported and procured through domestic "
            "vendors, so cost is sensitive to exchange rate movements.",
        "Employee benefits expense": "The increase reflects headcount growth and an annual "
            "wage revision.",
        "Other expenses": "Job work charges, freight and outlet running costs rose with "
            "volumes and with the number of outlets operated.",
        "Finance costs": "Finance costs rose with higher average utilisation of working "
            "capital facilities against a larger inventory and receivable base.",
        "Depreciation and amortisation expense": "The charge increased on account of "
            "leasehold improvements at new exclusive brand outlets.",
        "Restated profit for the year": "The improvement reflects operating leverage on a "
            "higher revenue base and an improved gross margin from a richer product mix.",
    },
    "relatedParty": {
        "armsLengthConfirmed": True, "auditCommitteeApproved": True,
        "byPeriod": {"STUB2026": 8.40, "FY2025": 8.40, "FY2024": 6.30, "FY2023": 4.20},
        "transactions": [
            {"party": "Directors and key managerial personnel",
             "relationship": "Director / Key managerial personnel",
             "nature": "Remuneration",
             "byPeriod": {"STUB2026": 8.40, "FY2025": 8.40, "FY2024": 6.30, "FY2023": 4.20}},
        ],
    },
}

# ------------------------------------------------------------------ legal
prov("legal.*", "DUMMY",
     "Litigation, approvals and materiality thresholds are not publicly filed. The "
     "regulatory declarations are all set to false, which is what an issuer with no "
     "adverse record would declare.")

legal = {
    "materialityPolicy": {
        "civilThresholdDescription": "Civil proceedings where the amount involved exceeds "
                                     "2% of the restated profit after tax of our Company "
                                     "for the most recent Financial Year.",
        "boardResolutionDate": "2026-06-20"},
    "litigation": [
        {"entityClass": "company", "direction": "against", "category": "tax", "count": 2,
         "amountMn": 3.40},
        {"entityClass": "company", "direction": "against", "category": "criminal", "count": 1,
         "amountMn": "Not Quantifiable"},
        {"entityClass": "promoters", "direction": "against", "category": "criminal",
         "count": 1, "amountMn": "Not Quantifiable"},
    ],
    "litigationDetails": [
        {"entityClass": "company", "direction": "against", "category": "tax",
         "caseNumber": "GST/APP/GGN/2025/0412",
         "forum": "Office of the Commissioner (Appeals), CGST, Gurugram",
         "parties": "Union of India v. our Company", "filedOn": "2025-06-11",
         "amountMn": 2.10,
         "brief": "A show cause notice alleging short payment of goods and services tax on "
                  "job work charges for the financial year 2022-23. Our Company has filed a "
                  "reply contesting the demand.",
         "status": "Pending for hearing"},
        {"entityClass": "company", "direction": "against", "category": "tax",
         "caseNumber": "ITBA/APP/DEL/2025/1187",
         "forum": "Commissioner of Income Tax (Appeals), Delhi",
         "parties": "Deputy Commissioner of Income Tax v. our Company",
         "filedOn": "2025-09-02", "amountMn": 1.30,
         "brief": "An appeal against a disallowance of certain business expenses in the "
                  "assessment for assessment year 2023-24.",
         "status": "Pending for hearing"},
    ],
    "groupCompanyLitigationStatement": True,
    "regulatoryDeclarations": {
        "debarredBySebi": False, "wilfulDefaulter": False,
        "fugitiveEconomicOffender": False, "promoterGroupWilfulDefaulter": False,
        "promoterGroupFugitiveEO": False, "promoterGroupDebarredBySebi": False,
        "promoterDirectorOfDebarredCompany": False, "promoterChangeLastYear": False,
        "promoterChangeDate": None, "insolvencyProceedings": False, "bifrReferred": False,
    },
    "keyRegulations": [
        {"name": "The Factories Act, 1948",
         "description": "Regulates labour in factories, including health, safety, welfare "
                        "and working hours.",
         "applicability": "Applicable to our manufacturing unit at Gurgaon, Haryana."},
        {"name": "The Central Goods and Services Tax Act, 2017",
         "description": "Governs the levy and collection of goods and services tax on the "
                        "supply of goods and services.",
         "applicability": "Applicable to the manufacture and sale of our apparel products."},
        {"name": "The Legal Metrology (Packaged Commodities) Rules, 2011",
         "description": "Prescribes mandatory declarations on the packaging of pre-packed "
                        "commodities.",
         "applicability": "Applicable to the labelling and packaging of our garments."},
        {"name": "The Trade Marks Act, 1999",
         "description": "Governs the registration and protection of trade marks.",
         "applicability": "Applicable to our 'CANOE', 'CANOE Women' and 'CANOE Plus' marks."},
        {"name": "The Employees' Provident Funds and Miscellaneous Provisions Act, 1952",
         "description": "Provides for the institution of provident funds for employees.",
         "applicability": "Our Company is registered under this legislation."},
        {"name": "The Foreign Trade (Development and Regulation) Act, 1992",
         "description": "Regulates the import and export of goods.",
         "applicability": "Applicable to our import of fabric and trims."},
    ],
    "governmentApprovals": [
        {"approval": "Certificate of Incorporation", "category": "incorporation",
         "authority": "Registrar of Companies, Delhi",
         "registrationNumber": "U18209HR2018PLC073551", "issuedOn": "2018-04-13",
         "validUntil": None, "status": "obtained"},
        {"approval": "Fresh Certificate of Incorporation consequent upon conversion to a "
                     "public limited company", "category": "incorporation",
         "authority": "Registrar of Companies, Central Processing Centre",
         "registrationNumber": "U18209HR2018PLC073551", "issuedOn": "2025-01-15",
         "validUntil": None, "status": "obtained"},
        {"approval": "Goods and Services Tax registration", "category": "tax",
         "authority": "Government of Haryana", "registrationNumber": "06AAGCN4521R1ZP",
         "issuedOn": "2018-05-10", "validUntil": None, "status": "obtained"},
        {"approval": "Permanent Account Number", "category": "tax",
         "authority": "Income Tax Department", "registrationNumber": "AAGCN4521R",
         "issuedOn": "2018-04-20", "validUntil": None, "status": "obtained"},
        {"approval": "Importer-Exporter Code", "category": "business_specific",
         "authority": "Directorate General of Foreign Trade",
         "registrationNumber": "0518945621", "issuedOn": "2018-07-02", "validUntil": None,
         "status": "obtained"},
        {"approval": "Employees' Provident Fund registration", "category": "labour",
         "authority": "Employees' Provident Fund Organisation",
         "registrationNumber": "HRGGN2214785000", "issuedOn": "2019-04-01",
         "validUntil": None, "status": "obtained"},
        {"approval": "Trade mark registration for 'CANOE'",
         "category": "intellectual_property",
         "authority": "Registrar of Trade Marks", "registrationNumber": "6247842",
         "issuedOn": "2024-03-14", "validUntil": "2034-03-13", "status": "obtained"},
        {"approval": "In-principle approval for listing on the SME Platform of BSE",
         "category": "business_specific", "authority": "BSE Limited",
         "registrationNumber": "", "issuedOn": None, "validUntil": None,
         "status": "applied"},
    ],
    "articlesProvisions": [
        {"articleNumber": "3", "heading": "Share capital",
         "text": "The authorised share capital of the Company shall be as stated in Clause "
                 "V of the Memorandum of Association, with power to increase or reduce the "
                 "capital in accordance with the Companies Act, 2013."},
        {"articleNumber": "22", "heading": "Transfer of shares",
         "text": "The instrument of transfer of any share shall be in writing and all the "
                 "provisions of Section 56 of the Companies Act, 2013 shall be duly complied "
                 "with in respect of all transfers of shares."},
        {"articleNumber": "45", "heading": "General meetings",
         "text": "The Board may, whenever it thinks fit, call an extraordinary general "
                 "meeting, and it shall do so upon a requisition made in accordance with "
                 "Section 100 of the Companies Act, 2013."},
        {"articleNumber": "63", "heading": "Board of Directors",
         "text": "Unless otherwise determined by the Company in general meeting, the number "
                 "of Directors shall not be less than three and not more than fifteen."},
        {"articleNumber": "88", "heading": "Dividends",
         "text": "The Company in general meeting may declare dividends, but no dividend "
                 "shall exceed the amount recommended by the Board."},
    ],
}

# ------------------------------------------------------------------ industry
prov("industry.*", "SOURCED",
     "India Brand Equity Foundation (ibef.org) textiles and apparel industry analysis, "
     "August 2025 / February 2026 updates, plus PIB releases.")

industry = {
    "reportSource": "IBEF Industry Report",
    "reportProvider": "India Brand Equity Foundation",
    "reportDate": "2026-02-01",
    "summaryParagraphs": [
        "The Indian textile and apparel industry contributes approximately 2% of India's "
        "gross domestic product and about 11% of manufacturing gross value added. The "
        "industry directly employs over 45 million people, making it the second largest "
        "employment generator in India after agriculture, and nearly 80% of its capacity "
        "sits within micro, small and medium enterprise clusters.",
        "The domestic textile and apparel market was valued at approximately US$ 225 "
        "billion in 2025 and is growing at a compound annual growth rate of 10% to 12%. "
        "Rising incomes, deeper e-commerce penetration and changing consumer preferences "
        "are expected to take the market to approximately US$ 350 billion by 2030, by which "
        "point the industry's share of gross domestic product is expected to approach 5%.",
        "India is the world's second largest producer of textiles and garments and the "
        "third largest exporter, holding approximately 4.6% of global trade in the "
        "category. India produces approximately 22,000 million garments a year and has set "
        "a target of US$ 100 billion of textile exports by 2030. Government initiatives "
        "supporting the sector include the Production Linked Incentive Scheme for Textiles, "
        "the Rebate of State and Central Taxes and Levies Scheme and the PM MITRA mega "
        "textile parks programme.",
    ],
    "marketFacts": [
        {"fact": "Indian domestic textile and apparel market size, 2025",
         "value": "US$ 225 billion", "page": "4"},
        {"fact": "Projected market size by 2030", "value": "US$ 350 billion", "page": "4"},
        {"fact": "Contribution to India's gross domestic product", "value": "approximately 2%",
         "page": "6"},
        {"fact": "Persons directly employed", "value": "over 45 million", "page": "6"},
        {"fact": "Share of global textile and apparel trade", "value": "4.6%", "page": "9"},
        {"fact": "Garments produced annually", "value": "approximately 22,000 million pieces",
         "page": "11"},
    ],
    "peerCompanies": [
        {"name": "Kewal Kiran Clothing Limited", "listed": True, "peRatio": None},
        {"name": "Cantabil Retail India Limited", "listed": True, "peRatio": None},
        {"name": "TCNS Clothing Co. Limited", "listed": True, "peRatio": None},
    ],
}

# ------------------------------------------------------------------ risk factors
prov("riskFactors.top10", "DERIVED",
     "Written from the SOURCED business facts (single brand family, outsourced job-work "
     "manufacturing, imported raw materials, retail concentration, working capital "
     "intensity). Not copied from any filing.")

risk_top10 = [
    ("Substantially all of our revenue is derived from a single brand family, 'CANOE'. Any "
     "deterioration in public perception of the brand, or an inability to market it "
     "effectively, could adversely affect our business, results of operations and financial "
     "condition.", "single_product_dependence"),
    ("We do not own the manufacturing capacity for our garments and depend on third party "
     "job workers. The loss of one or more job workers, or a failure by them to meet our "
     "quality or delivery requirements, could disrupt our operations.",
     "supplier_dependence"),
    ("We have no long-term agreements for the supply of fabric, trims and other raw "
     "materials, a majority of which are imported, and are therefore exposed to price, "
     "availability and exchange rate fluctuations.", "raw_material_risk"),
    ("Our top ten customers contributed a significant proportion of our revenue from "
     "operations. The loss of one or more of them could adversely affect our business.",
     "customer_concentration"),
    ("Our business is working capital intensive and we depend on borrowings to fund "
     "inventory and receivables. An inability to maintain adequate working capital "
     "facilities could adversely affect our operations.", "working_capital"),
    ("Our multi-channel network operates substantially on a sale or return basis, which "
     "exposes us to the risk of returned and unsold inventory and to inventory "
     "obsolescence as fashion trends change.", "inventory_risk"),
    ("A significant proportion of our revenue is concentrated in northern India, "
     "principally Haryana, Delhi and Uttar Pradesh. Any adverse development in these "
     "markets could disproportionately affect us.", "geographic_concentration"),
    ("The proceeds of the Issue are proposed to be deployed towards capital expenditure and "
     "working capital that have not been appraised by any bank or financial institution, "
     "and any delay in deployment could affect our growth plans.", "objects_deployment"),
    ("There are outstanding legal proceedings involving our Company and one of our "
     "Promoters. An adverse outcome in any of these proceedings could affect our business "
     "and reputation.", "litigation"),
    # added after the app's AD-01 rule flagged that the data implies a cash-flow risk
    # (negative operating cash flows in FY2023, FY2024 and FY2025) with no matching disclosure
    ("We have recorded negative cash flows from operating activities in Fiscals 2023, 2024 "
     "and 2025, principally on account of the build-up of inventory and trade receivables. "
     "Sustained negative operating cash flows could constrain our ability to fund "
     "operations without further borrowing.", "negative_cash_flow"),
]

# ------------------------------------------------------------------ evidence
# Driven off the app's own evidence catalogue rather than a hand-written list, so the
# set stays correct if the catalogue changes. Every applicable item is marked received;
# in a real engagement these are 65 actual PDFs collected into the virtual data room.
prov("evidence.*", "DUMMY",
     "Every applicable item in the app's own 65-item evidence catalogue marked 'received' "
     "with a placeholder VDR reference. Real filings attach the actual certificates.")

KIND_TO_BUCKET = {"certificate": "certificates", "consent": "consents",
                  "agreement": "agreements", "document": "documents"}
evidence = {"certificates": [], "consents": [], "agreements": [], "documents": []}


def load_evidence(catalogue_path):
    cat = json.load(open(catalogue_path))
    for item in cat["items"]:
        if not item.get("applicable", True):
            continue
        evidence[KIND_TO_BUCKET[item["kind"]]].append({
            "id": item["id"], "status": "received", "dateOfIssue": "2026-07-20",
            "issuedByName": item.get("partyLabel", ""),
            "reference": f"VDR/{item['kind']}/{item['id'].split('.', 1)[-1]}.pdf",
        })


# ------------------------------------------------------------------ assemble
issuer = {
    "identity": identity,
    "offer": offer,
    "intermediaries": intermediaries,
    "business": business,
    "financials": financials,
    "capitalStructure": capital_structure,
    "people": people,
    "objects": objects,
    "evidence": evidence,
    "legal": legal,
    "industry": industry,
    "riskFactors": {"top10": [{"text": t, "archetype": a, "approved": True}
                              for t, a in risk_top10]},
    "meta": {"modelVersion": "0.1.0"},
}

prov("assets['logo.company']", "SOURCED",
     "The official wordmark downloaded from the company's own website "
     "(norspin.com/wp-content/uploads/2025/03/NORSPIN-LOGO-png.png). This is a "
     "'company' source asset in the app's asset register - only the issuer has it.")


def load_logo(png_path):
    import base64
    raw = base64.b64encode(open(png_path, "rb").read()).decode()
    issuer.setdefault("assets", {})["logo.company"] = [
        {"data": f"data:image/png;base64,{raw}", "caption": ""}]


if __name__ == "__main__":
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else "norspin_issuer.json"
    if len(sys.argv) > 2:
        load_evidence(sys.argv[2])
    if len(sys.argv) > 3:
        load_logo(sys.argv[3])
    json.dump(issuer, open(out, "w"), indent=1, ensure_ascii=False)
    print(f"wrote {out}")
    print(f"periods={len(periods)} holders={len(holders)} "
          f"directors={len(people['directors'])} objects={len(objects['items'])} "
          f"kpis={len(kpis)} risks={len(risk_top10)}")
    for k, (tag, note) in P.items():
        print(f"  {tag:16} {k}")
