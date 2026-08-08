"""Validate the full Laxyo Limited issuer dataset against the validation engine and document generators."""
import json
from pathlib import Path
from ipo_setu.model import Issuer
from ipo_setu.validation.engine import run_all, summary
from ipo_setu.docgen.dap import build_dap
from ipo_setu.docgen.prospectus import build_prospectus

LAXYO_DATA = {
    "identity": {
        "legalName": "Laxyo Limited",
        "formerNames": [
            {"name": "Laxyo Energy Limited", "changedOn": "2024-08-14", "reason": "Change of name upon expanding into diversified infrastructure services"}
        ],
        "cin": "U40101MP2007PLC019448",
        "incorporationDate": "2007-03-20",
        "rocOffice": "RoC, Gwalior",
        "conversionToPublicDate": "2018-09-12",
        "priorEntityType": "none",
        "registeredOffice": {
            "line1": "Laxyo House, County Walk Township",
            "line2": "Jhalariya",
            "city": "Indore",
            "state": "Madhya Pradesh",
            "pincode": "452016",
            "country": "India"
        },
        "website": "https://www.laxyo.com",
        "email": "cs@laxyo.com",
        "telephone": "+91 731 4043730",
        "complianceOfficer": {
            "name": "Ankit Soni",
            "designation": "Company Secretary and Compliance Officer",
            "email": "cs@laxyo.com",
            "telephone": "+91 731 4043730",
            "membershipNumber": "A32451"
        }
    },
    "offer": {
        "platform": "MAINBOARD",
        "mechanism": "BOOK_BUILT",
        "faceValue": 10,
        "minimumApplicationLots": 2,
        "components": {
            "freshIssue": {
                "amountMn": 1500.0,
                "shares": None
            },
            "offerForSale": []
        },
        "priceBand": {
            "floor": 140.0,
            "cap": 147.0,
            "fixedPrice": None
        },
        "documentDates": {
            "draftDate": "2026-03-23",
            "boardApprovalDate": "2026-01-15",
            "shareholderApprovalDate": "2026-02-10"
        },
        "qrCodeUrl": "https://www.laxyo.com/investor-relations/ipo"
    },
    "intermediaries": {
        "leadManagers": [
            {
                "name": "GYR Capital Advisors Private Limited",
                "sebiRegistrationNo": "INM000012810",
                "contactPerson": "Mohit Baid",
                "email": "ipo@gyrcapitaladvisors.com",
                "telephone": "+91 877 756 4648",
                "website": "https://www.gyrcapitaladvisors.com"
            }
        ],
        "registrar": {
            "name": "Bigshare Services Private Limited",
            "sebiRegistrationNo": "INR000001385",
            "contactPerson": "Babu Rapheal",
            "email": "ipo@bigshareonline.com",
            "telephone": "+91 22 6263 8200",
            "website": "https://www.bigshareonline.com"
        },
        "statutoryAuditor": {
            "firmName": "R.K. Patwa & Co.",
            "frn": "012345C",
            "peerReviewCertNo": "PR012345/2021"
        },
        "certifyingCA": {
            "firmName": "V.K. Sharma & Associates",
            "frn": "009876C",
            "certificates": [
                {"purpose": "KPI", "date": "2026-03-15"},
                {"purpose": "WACA", "date": "2026-03-15"}
            ]
        }
    },
    "business": {
        "overview": "We are an infrastructure and energy services provider engaged in engineering, operations and maintenance, heavy equipment hiring, project execution and trading of industrial minerals and energy commodities across India.",
        "industriesServed": "Infrastructure, energy, railways, power, mining and industrial manufacturing sectors",
        "customerClasses": ["Central and State PSUs", "Private Infrastructure Developers", "Industrial Corporates"],
        "verticals": [
            {
                "name": "Infrastructure, Energy and Engineering Support Services",
                "description": "Operations, maintenance, fabrication, equipment hiring and EPC project execution for energy and infrastructure sectors",
                "revenueByPeriod": {
                    "FY2025": 2111.05,
                    "FY2024": 1971.21,
                    "FY2023": 1712.34
                }
            }
        ],
        "geographies": {
            "statesCount": 16,
            "utCount": 2,
            "narrative": "As on December 31, 2025, we have executed projects and operations across 16 states and 2 union territories in India, with primary operations in Madhya Pradesh, Maharashtra, Gujarat, Chhattisgarh and Rajasthan."
        },
        "facilities": [
            {
                "kind": "office",
                "location": "Indore, Madhya Pradesh",
                "tenure": "owned",
                "detail": "Corporate and registered headquarters"
            },
            {
                "kind": "warehouse",
                "location": "Pithampur, Madhya Pradesh",
                "tenure": "leased",
                "detail": "Heavy equipment workshop, fabrication yard and spare parts depot"
            }
        ],
        "strengths": [
            {"text": "Diversified service offerings across energy, engineering and infrastructure sectors"},
            {"text": "Established track record and longstanding relationships with public and private sector clients"},
            {"text": "Integrated fleet of specialized heavy machinery and equipment ensuring timely execution"},
            {"text": "Experienced promoter-led management team and technically qualified workforce"}
        ],
        "strategies": [
            "Expand heavy equipment rental fleet and fabrication capabilities",
            "Deepen presence in railways, metro rail and renewable energy infrastructure projects",
            "Pursue selective inorganic expansion and joint ventures to enter complementary geographies",
            "Optimize operating efficiencies and working capital cycle"
        ],
        "epfEsicDetails": {
            "epfRegistered": True,
            "esicRegistered": True
        }
    },
    "financials": {
        "basis": "standalone",
        "gaap": "IndAS",
        "periods": [
            {
                "periodId": "FY2025",
                "label": "As at and for the Financial Year ended March 31, 2025",
                "shortLabel": "Fiscal 2025",
                "phraseLabel": "the Financial Year ended March 31, 2025",
                "kind": "fiscal",
                "endDate": "2025-03-31",
                "revenueFromOperationsMn": 2111.05,
                "otherIncomeMn": 34.12,
                "totalIncomeMn": 2145.17,
                "operatingProfitMn": 248.60,
                "ebitdaMn": 248.60,
                "financeCostsMn": 48.20,
                "depreciationAmortisationMn": 35.20,
                "pbtMn": 165.20,
                "patMn": 116.53,
                "netWorthMn": 664.29,
                "equityShareCapitalMn": 436.07,
                "totalBorrowingsMn": 512.40,
                "cashFlowOperatingMn": 185.30,
                "tradeReceivablesMn": 420.15,
                "weightedAvgShares": 43607300,
                "sharesOutstandingEnd": 43607300,
                "basicEps": 2.67,
                "dilutedEps": 2.67,
                "navPerShare": 15.23,
                "ronwPct": 17.54,
                "netTangibleAssetsMn": 650.10
            },
            {
                "periodId": "FY2024",
                "label": "As at and for the Financial Year ended March 31, 2024",
                "shortLabel": "Fiscal 2024",
                "phraseLabel": "the Financial Year ended March 31, 2024",
                "kind": "fiscal",
                "endDate": "2024-03-31",
                "revenueFromOperationsMn": 1971.21,
                "otherIncomeMn": 28.50,
                "totalIncomeMn": 1999.71,
                "operatingProfitMn": 210.40,
                "ebitdaMn": 210.40,
                "financeCostsMn": 46.10,
                "depreciationAmortisationMn": 38.50,
                "pbtMn": 125.80,
                "patMn": 89.42,
                "netWorthMn": 547.76,
                "equityShareCapitalMn": 436.07,
                "totalBorrowingsMn": 480.10,
                "weightedAvgShares": 43607300,
                "sharesOutstandingEnd": 43607300,
                "basicEps": 2.05,
                "dilutedEps": 2.05,
                "navPerShare": 12.56,
                "ronwPct": 16.32
            },
            {
                "periodId": "FY2023",
                "label": "As at and for the Financial Year ended March 31, 2023",
                "shortLabel": "Fiscal 2023",
                "phraseLabel": "the Financial Year ended March 31, 2023",
                "kind": "fiscal",
                "endDate": "2023-03-31",
                "revenueFromOperationsMn": 1712.34,
                "otherIncomeMn": 22.10,
                "totalIncomeMn": 1734.44,
                "operatingProfitMn": 180.20,
                "ebitdaMn": 180.20,
                "financeCostsMn": 43.80,
                "depreciationAmortisationMn": 37.80,
                "pbtMn": 98.60,
                "patMn": 71.18,
                "netWorthMn": 458.34,
                "equityShareCapitalMn": 436.07,
                "totalBorrowingsMn": 440.50,
                "weightedAvgShares": 43607300,
                "sharesOutstandingEnd": 43607300,
                "basicEps": 1.63,
                "dilutedEps": 1.63,
                "navPerShare": 10.51,
                "ronwPct": 15.53
            }
        ],
        "kpis": [
            {
                "name": "EBITDA Margin",
                "kind": "financial-nongaap",
                "unit": "%",
                "byPeriod": {"FY2025": 11.78, "FY2024": 10.67, "FY2023": 10.52},
                "definition": "EBITDA divided by Revenue from operations"
            },
            {
                "name": "PAT Margin",
                "kind": "financial-nongaap",
                "unit": "%",
                "byPeriod": {"FY2025": 5.52, "FY2024": 4.54, "FY2023": 4.16},
                "definition": "Profit after tax divided by Revenue from operations"
            },
            {
                "name": "Return on Net Worth (RoNW)",
                "kind": "financial-nongaap",
                "unit": "%",
                "byPeriod": {"FY2025": 17.54, "FY2024": 16.32, "FY2023": 15.53},
                "definition": "Profit after tax divided by Net Worth at period end"
            },
            {
                "name": "Fleet Size (Heavy Equipment)",
                "kind": "operational",
                "unit": "number",
                "byPeriod": {"FY2025": 142, "FY2024": 128, "FY2023": 115},
                "definition": "Total heavy equipment and commercial machines deployed"
            }
        ],
        "kpiCertification": {
            "auditCommitteeResolutionDate": "2026-02-15",
            "certDate": "2026-03-15"
        },
        "relatedParty": {
            "armsLengthConfirmed": True,
            "auditCommitteeApproved": True
        }
    },
    "capitalStructure": {
        "authorizedCapitalMn": 500.0,
        "sharesOutstanding": 43607300,
        "allConvertiblesConverted": True,
        "periodWaca": {
            "last1Yr": {"waca": "Nil", "rangeLow": "Nil", "rangeHigh": 0.0, "footnote": "No equity shares acquired in the preceding one year"},
            "last18Mo": {"waca": "Nil", "rangeLow": "Nil", "rangeHigh": 0.0, "footnote": "No equity shares acquired in the preceding 18 months"},
            "last3Yr": {"waca": 10.0, "rangeLow": 10.0, "rangeHigh": 10.0, "footnote": "Allotted pursuant to bonus issue in ratio 4:1 on October 12, 2023"}
        },
        "holders": [
            {"name": "Narayan Prasad Soni", "category": "promoter", "shares": 12500000, "waca": 10.0, "sharesAcquiredLast1Yr": 0},
            {"name": "Amit Soni", "category": "promoter", "shares": 11250000, "waca": 10.0, "sharesAcquiredLast1Yr": 0},
            {"name": "Sumit Soni", "category": "promoter", "shares": 10000000, "waca": 10.0, "sharesAcquiredLast1Yr": 0},
            {"name": "Laxminarayan Soni", "category": "promoter", "shares": 3000000, "waca": 10.0, "sharesAcquiredLast1Yr": 0},
            {"name": "Geeta Soni", "category": "promoter", "shares": 2000000, "waca": 10.0, "sharesAcquiredLast1Yr": 0},
            {"name": "Anita Soni", "category": "promoter_group", "shares": 1500000, "waca": 10.0, "sharesAcquiredLast1Yr": 0},
            {"name": "Priya Soni", "category": "promoter_group", "shares": 1200000, "waca": 10.0, "sharesAcquiredLast1Yr": 0},
            {"name": "Laxyo Energy Solutions Pvt Ltd", "category": "promoter_group", "shares": 1000000, "waca": 10.0, "sharesAcquiredLast1Yr": 0},
            {"name": "Soni Buildcon Pvt Ltd", "category": "promoter_group", "shares": 600000, "waca": 10.0, "sharesAcquiredLast1Yr": 0},
            {"name": "Soni Logistics LLP", "category": "promoter_group", "shares": 557300, "waca": 10.0, "sharesAcquiredLast1Yr": 0}
        ]
    },
    "people": {
        "promoters": [
            {
                "name": "Narayan Prasad Soni",
                "kind": "individual",
                "pronoun": "He",
                "experienceYears": 35,
                "experienceDomain": "infrastructure and equipment management",
                "associatedSince": "2007",
                "responsibilities": "strategic direction, business development and overall corporate vision",
                "designations": ["Chairman and Managing Director"],
                "qualifications": ["Bachelor of Commerce, Devi Ahilya Vishwavidyalaya, Indore"]
            },
            {
                "name": "Amit Soni",
                "kind": "individual",
                "pronoun": "He",
                "experienceYears": 20,
                "experienceDomain": "energy operations and project execution",
                "associatedSince": "2007",
                "responsibilities": "day-to-day operations, project management and financial control",
                "designations": ["Whole-Time Director"],
                "qualifications": ["Bachelor of Engineering (Mechanical), RGPV Bhopal", "MBA, Indore University"]
            },
            {
                "name": "Sumit Soni",
                "kind": "individual",
                "pronoun": "He",
                "experienceYears": 18,
                "experienceDomain": "engineering services and procurement",
                "associatedSince": "2008",
                "responsibilities": "procurement, plant maintenance and equipment operations",
                "designations": ["Whole-Time Director"],
                "qualifications": ["Bachelor of Engineering (Electrical), RGPV Bhopal"]
            }
        ],
        "directors": [
            {"name": "Narayan Prasad Soni", "designation": "Chairman and Managing Director", "din": "01358942", "age": 62},
            {"name": "Amit Soni", "designation": "Whole-Time Director", "din": "01358970", "age": 45},
            {"name": "Sumit Soni", "designation": "Whole-Time Director", "din": "01984210", "age": 42},
            {"name": "Rajesh Sharma", "designation": "Independent Director", "din": "07123456", "age": 52},
            {"name": "Meenakshi Verma", "designation": "Independent Director", "din": "08234567", "age": 48}
        ],
        "committees": [
            {
                "name": "Audit Committee",
                "constitutedOn": "2026-01-20",
                "members": [
                    {"name": "Rajesh Sharma", "role": "Chairperson"},
                    {"name": "Meenakshi Verma", "role": "Member"},
                    {"name": "Amit Soni", "role": "Member"}
                ]
            },
            {
                "name": "Nomination and Remuneration Committee",
                "constitutedOn": "2026-01-20",
                "members": [
                    {"name": "Meenakshi Verma", "role": "Chairperson"},
                    {"name": "Rajesh Sharma", "role": "Member"},
                    {"name": "Narayan Prasad Soni", "role": "Member"}
                ]
            },
            {
                "name": "Stakeholders Relationship Committee",
                "constitutedOn": "2026-01-20",
                "members": [
                    {"name": "Rajesh Sharma", "role": "Chairperson"},
                    {"name": "Amit Soni", "role": "Member"},
                    {"name": "Sumit Soni", "role": "Member"}
                ]
            }
        ]
    },
    "objects": {
        "items": [
            {
                "kind": "debt_repayment",
                "particulars": "Repayment or prepayment of certain borrowings availed by our Company",
                "amountMn": 700.0,
                "briefDescription": "Prepayment/repayment of working capital and term loans from scheduled commercial banks"
            },
            {
                "kind": "capex",
                "particulars": "Capital expenditure for purchase of commercial vehicles and heavy engineering equipment",
                "amountMn": 97.50,
                "briefDescription": "Procurement of hydraulic cranes, earthmovers and specialized transportation fleet"
            },
            {
                "kind": "working_capital",
                "particulars": "Funding long-term working capital requirements of our Company",
                "amountMn": 230.0,
                "briefDescription": "Meeting incremental working capital requirements for turnkey EPC and O&M contracts"
            },
            {
                "kind": "issue_expenses",
                "particulars": "Estimated issue expenses",
                "amountMn": 72.50,
                "briefDescription": "BRLM fees, underwriting commissions, registrar fees, legal and printing costs"
            },
            {
                "kind": "general_corporate",
                "particulars": "General corporate purposes",
                "amountMn": None,
                "briefDescription": "Strategic initiatives, brand building and corporate contingencies"
            }
        ],
        "monitoringAgencyRequired": True
    },
    "legal": {
        "regulatoryDeclarations": {
            "debarredBySebi": False,
            "wilfulDefaulter": False,
            "fugitiveEconomicOffender": False,
            "promoterGroupWilfulDefaulter": False,
            "promoterGroupFugitiveEO": False,
            "promoterGroupDebarredBySebi": False,
            "promoterDirectorOfDebarredCompany": False,
            "promoterChangeLastYear": False,
            "insolvencyProceedings": False,
            "bifrReferred": False
        },
        "litigation": [
            {"entityClass": "company", "direction": "against", "category": "tax", "count": 2, "amountMn": 4.85},
            {"entityClass": "company", "direction": "by", "category": "material_civil", "count": 1, "amountMn": 12.50},
            {"entityClass": "directors", "direction": "against", "category": "criminal", "count": "Nil", "amountMn": "Nil"},
            {"entityClass": "promoters", "direction": "against", "category": "criminal", "count": "Nil", "amountMn": "Nil"},
            {"entityClass": "group_companies", "direction": "against", "category": "material_civil", "count": 1, "amountMn": "Not Quantifiable"}
        ]
    },
    "industry": {
        "reportSource": "KEN Research Report",
        "reportProvider": "Ken Research Private Limited",
        "reportDate": "2026-02-28",
        "summaryParagraphs": [
            "The Indian infrastructure support and equipment rental market is projected to grow at a CAGR of 11.8% between Fiscal 2024 and Fiscal 2030, driven by significant capital outlays in transportation, power transmission and industrial manufacturing corridors under the National Infrastructure Pipeline (NIP).",
            "Operations and maintenance (O&M) services for power utilities and heavy process industries are increasingly being outsourced to specialized third-party engineering contractors, enhancing operating availability and reducing maintenance downtime.",
            "The government's push towards multi-modal logistics networks and PM Gati Shakti initiatives has accelerated demand for modern material handling, heavy lifting and specialized earthmoving equipment across Tier-II and Tier-III industrial hubs."
        ]
    },
    "riskFactors": {
        "top10": [
            {"text": "Our business operations are significantly dependent on contracts awarded by public and private infrastructure and power developers.", "archetype": "concentration"},
            {"text": "We require significant amounts of working capital for our EPC projects and heavy equipment fleet maintenance.", "archetype": "working_capital"},
            {"text": "Fluctuations in the prices of steel, spare parts, fuel and skilled engineering labour may adversely affect our operating margins.", "archetype": "raw_material"},
            {"text": "Our heavy machinery and specialized transportation fleet are subject to operating risks, breakdowns and insurance limitations.", "archetype": "capex"},
            {"text": "We have certain outstanding tax proceedings and material civil litigation pending before various judicial forums.", "archetype": "litigation"},
            {"text": "Our Company requires various statutory and regulatory licences, registrations and environmental consents to operate.", "archetype": "statutory"},
            {"text": "We are dependent on our Promoters, Key Managerial Personnel and senior management team for executing our growth strategy.", "archetype": "key_person"},
            {"text": "Our debt service obligations require dedicated cash flows, and any inability to comply with financing covenants may affect liquidity.", "archetype": "leverage"},
            {"text": "High customer concentration in our top ten clients exposes our revenues to risks of contract termination or deferred execution.", "archetype": "customer_concentration"},
            {"text": "Our geographic concentration in central and western India exposes us to regional economic, environmental and regulatory risks.", "archetype": "geographic_concentration"}
        ]
    }
}

if __name__ == "__main__":
    iss = Issuer(LAXYO_DATA)
    findings = run_all(iss)
    summ = summary(findings)
    print("VALIDATION SUMMARY FOR LAXYO LIMITED:")
    print(summ)
    print("\nFINDINGS BY SEVERITY:")
    for f in findings:
        if f.severity in ("RED", "NEEDS_INPUT", "AMBER"):
            print(f"[{f.severity}] {f.rule_id} ({f.category}): {f.title} -> {f.message[:120]}")
    
    # Test document generation
    out_dir = Path(".playwright-mcp")
    out_dir.mkdir(exist_ok=True)
    dap_path = str(out_dir / "Laxyo-Limited-DAP.docx")
    drhp_path = str(out_dir / "Laxyo-Limited-DRHP.docx")
    build_dap(iss, dap_path, use_ai_narrative=False)
    build_prospectus(iss, drhp_path, use_ai_narrative=False)
    print(f"\nGENERATED DAP: {dap_path}")
    print(f"GENERATED DRHP: {drhp_path}")
