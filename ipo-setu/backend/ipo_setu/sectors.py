"""Sector licence and approval registry.

The "Government and Other Approvals" chapter of a DRHP is the one place where the
question "what do we need?" has no general answer — it depends entirely on what the
company does. A precision-machining company needs a factory licence and a
Consent to Operate; a hospital needs a Clinical Establishments registration, an AERB
licence for its imaging, and a biomedical-waste authorisation; an NBFC needs none of
those and a Certificate of Registration from the RBI instead.

Until now the model asked for "approvals" generically, which pushes the work of
knowing what is required back onto the issuer — exactly the expertise they came here
lacking. This registry names them.

Each entry is field-level on purpose: an approval is not a yes/no, it is a number,
an authority, a validity window and a renewal date, and the DRHP has to state all
four. `FIELDS_BY_KIND` below is what a licence row must carry.

Scope and honesty
-----------------
This is a working registry for the sectors an SME IPO most often comes from, not an
exhaustive statute-by-statute index of Indian licensing. Every entry names the
authority so it can be checked. Where a regime is state-administered the authority
is given generically ("State Pollution Control Board") because the specific board
depends on the plant's location — which the issuer supplies.

Nothing here is legal advice, and the register is explicitly not a substitute for
the legal due diligence the merchant banker's counsel performs.
"""
from __future__ import annotations

import functools
import re
from dataclasses import dataclass

from .model import Issuer

# --------------------------------------------------------------------------- kinds

KINDS = {
    "licence": "Licence to operate",
    "registration": "Registration with an authority",
    "consent": "Environmental or statutory consent",
    "approval": "Project or product approval",
    "accreditation": "Voluntary or quality accreditation",
    "clearance": "Clearance or no-objection",
    "membership": "Membership of a body or exchange",
}

#: Every licence row in the DRHP's approvals table carries these. A row missing any
#: of them is an incomplete disclosure, not merely untidy data.
FIELDS_BY_KIND = {
    "*": [
        ("number", "Licence / registration number", True),
        ("authority", "Issuing authority (named, with office)", True),
        ("issuedOn", "Date of issue", True),
        ("validFrom", "Valid from", False),
        ("validUpto", "Valid up to (or 'perpetual')", True),
        ("heldBy", "Entity holding it — the issuer, a subsidiary or a promoter", True),
        ("premises", "Premises or project it attaches to", False),
        ("renewalAppliedOn", "Date a renewal was applied for, if expired or expiring", False),
        ("status", "valid | expired | applied | rejected | not_applicable", True),
        ("conditions", "Material conditions attached to it", False),
        ("breaches", "Any breach, show-cause notice or penalty", False),
        ("documentRef", "The scanned copy in the data room", True),
    ],
    "consent": [
        ("capacityAuthorised", "Capacity or quantum the consent permits", True),
        ("effluentLimits", "Discharge or emission limits imposed", False),
    ],
    "licence": [
        ("capacityAuthorised", "Authorised capacity, where the licence caps it", False),
        ("productsCovered", "Products or activities the licence covers", False),
    ],
}


@dataclass(frozen=True)
class Approval:
    id: str
    kind: str                       # key of KINDS
    title: str
    authority: str
    statute: str                    # the law that requires it
    why: str                        # what breaks in the DRHP without it
    mandatory: bool = True          # within its sector
    renewable: bool = True
    typical_validity: str = ""
    backs: tuple[str, ...] = ()     # chapters that depend on it
    note: str = ""


@dataclass(frozen=True)
class Sector:
    id: str
    label: str
    aliases: tuple[str, ...]        # whole words of the company's own description; "manufactur*" stands for all that begin so
    approvals: tuple[Approval, ...]
    risk_themes: tuple[str, ...] = ()   # risk factors a filing in this sector must address
    metrics: tuple[str, ...] = ()       # operating metrics the chapter is expected to carry
    note: str = ""


_APPROVALS = "Government and Other Approvals"
_BUSINESS = "Our Business"
_RISK = "Risk Factors"
_LEGAL = "Outstanding Litigation and Material Developments"


# --------------------------------------------------------------- shared baselines

#: Applies to essentially every issuer with employees and premises, whatever it does.
UNIVERSAL: tuple[Approval, ...] = (
    Approval("gst", "registration", "GST registration (each state of operation)",
             "Goods and Services Tax Network / State Commercial Taxes",
             "CGST Act 2017 s.22", "Revenue recognition and the tax disclosures rest on it.",
             renewable=False, typical_validity="perpetual", backs=(_APPROVALS, "Restated Financial Information")),
    Approval("pan", "registration", "Permanent Account Number",
             "Income Tax Department", "Income-tax Act 2025 (before April 2026: Income-tax Act 1961 s.139A)",
             "Identity of the issuer in every filing.", renewable=False,
             typical_validity="perpetual", backs=(_APPROVALS,)),
    Approval("tan", "registration", "Tax Deduction Account Number",
             "Income Tax Department", "Income-tax Act 2025 (before April 2026: Income-tax Act 1961 s.203A)",
             "Withholding compliance; a gap shows up as a tax proceeding.",
             renewable=False, typical_validity="perpetual", backs=(_APPROVALS,)),
    Approval("shops", "registration", "Shops and Establishments registration",
             "State Labour Department / Municipal authority",
             "State Shops and Establishments Act",
             "Required for every office; commonly missed for branch offices.",
             typical_validity="1-5 years", backs=(_APPROVALS,)),
    Approval("epf", "registration", "EPF registration",
             "Employees' Provident Fund Organisation", "Code on Social Security 2020 (earlier: EPF and MP Act 1952)",
             "Monthly remittance data is a standing SEBI 2025 disclosure.",
             renewable=False, typical_validity="perpetual",
             backs=(_APPROVALS, "Other Regulatory and Statutory Disclosures")),
    Approval("esic", "registration", "ESIC registration",
             "Employees' State Insurance Corporation", "Code on Social Security 2020 (earlier: ESI Act 1948)",
             "Same monthly-remittance disclosure as EPF.",
             renewable=False, typical_validity="perpetual",
             backs=(_APPROVALS, "Other Regulatory and Statutory Disclosures")),
    Approval("pt", "registration", "Professional Tax registration",
             "State Commercial Taxes", "State Professions Tax Act",
             "State-wise; a common gap where the issuer has sales offices.",
             renewable=False, typical_validity="perpetual", backs=(_APPROVALS,)),
    Approval("trade", "licence", "Trade licence",
             "Municipal Corporation / local body", "Municipal Acts",
             "Premises-level; each location needs its own.",
             typical_validity="1 year", backs=(_APPROVALS,)),
    Approval("fire", "clearance", "Fire safety NOC",
             "State Fire Services", "State Fire Prevention Act",
             "Required per premises above the prescribed size; a lapsed NOC is an "
             "exchange observation.", typical_validity="1-3 years", backs=(_APPROVALS,)),
)

#: Anything that runs a plant.
_FACTORY: tuple[Approval, ...] = (
    Approval("factory.licence", "licence", "Factory licence",
             "State Factory Inspectorate / Directorate of Industrial Safety and Health",
             "Occupational Safety, Health and Working Conditions Code 2020 (earlier: Factories Act 1948 s.6)",
             "Names the authorised capacity the Our Business chapter must not exceed.",
             typical_validity="1-5 years", backs=(_APPROVALS, _BUSINESS)),
    Approval("pcb.cte", "consent", "Consent to Establish",
             "State Pollution Control Board",
             "Water Act 1974 s.25 / Air Act 1981 s.21",
             "Precedes construction; expansion funded by the issue needs a fresh one.",
             typical_validity="project period", backs=(_APPROVALS, "Objects of the Issue")),
    Approval("pcb.cto", "consent", "Consent to Operate",
             "State Pollution Control Board",
             "Water Act 1974 s.25 / Air Act 1981 s.21",
             "Caps authorised production. An expansion beyond it without a fresh consent "
             "is a disclosure and a risk factor.",
             typical_validity="1-5 years", backs=(_APPROVALS, _BUSINESS, _RISK)),
    Approval("hazwaste", "approval", "Hazardous and Other Wastes authorisation",
             "State Pollution Control Board",
             "Hazardous and Other Wastes (Management) Rules 2016",
             "Only where hazardous waste is generated, stored or handled.",
             mandatory=False, typical_validity="1-5 years", backs=(_APPROVALS,)),
    Approval("boiler", "licence", "Boiler registration and certificate",
             "State Directorate of Boilers", "Boilers Act 1923",
             "Per boiler; renewal is annual and often lapses.",
             mandatory=False, typical_validity="1 year", backs=(_APPROVALS,)),
    Approval("legalmetrology", "registration", "Legal Metrology packaged-commodity registration",
             "Department of Legal Metrology", "Legal Metrology Act 2009",
             "Where goods are pre-packed for retail sale.",
             mandatory=False, typical_validity="1-5 years", backs=(_APPROVALS,)),
    Approval("electricity", "approval", "HT / LT power connection and CEIG approval",
             "State Electricity Board / Chief Electrical Inspector",
             "Electricity Act 2003", "Capacity expansion usually needs a load enhancement.",
             mandatory=False, typical_validity="contract period",
             backs=(_APPROVALS, "Objects of the Issue")),
)


CATALOGUE: tuple[Sector, ...] = (
    Sector("manufacturing", "Manufacturing and engineering",
           ("manufactur*", "fabrication", "fabricator*", "machining", "machined", "foundry", "foundries", "casting*", "forging*",
            "moulding*", "molding*", "assembling", "assembly of", "weaving", "knitting", "dyeing", "spinning mill*", "textile mill*",
            "precision engineering", "engineering goods", "engineering product*", "engineering component*",
            "packaging material*", "processing unit*", "production unit*"),
           _FACTORY + (
               Approval("bis", "certification", "BIS / ISI certification",
                        "Bureau of Indian Standards", "BIS Act 2016",
                        "Mandatory for products under a Quality Control Order.",
                        mandatory=False, typical_validity="1-2 years", backs=(_APPROVALS, _BUSINESS)),
           ),
           risk_themes=("customer concentration", "raw material price volatility",
                        "capacity utilisation", "labour unrest", "plant shutdown",
                        "environmental non-compliance", "product liability"),
           metrics=("installed capacity", "capacity utilisation %", "order book",
                    "raw material cost as % of revenue")),

    Sector("food", "Food processing and FMCG",
           ("food*", "beverage*", "dairy", "milk", "snack*", "agro-process*", "agro process*", "fmcg", "spice*", "bakery",
            "bakeries", "confectioner*", "edible oil*", "rice mill*", "rice", "basmati", "flour", "sugar", "tea", "coffee",
            "pulses", "rock salt", "edible salt", "ghee", "pickles", "namkeen", "biscuits", "noodles", "ice cream", "frozen vegetables",
            "dry fruits", "seafood", "meat", "restaurant*", "cloud kitchen*", "catering service*", "packaged drinking water"),
           _FACTORY + (
               Approval("fssai", "licence", "FSSAI licence (Central or State)",
                        "Food Safety and Standards Authority of India",
                        "FSS Act 2006 s.31",
                        "Central licence above the turnover threshold; one per premises.",
                        typical_validity="1-5 years", backs=(_APPROVALS, _BUSINESS)),
               Approval("fssai.product", "approval", "Product approval / label approval",
                        "FSSAI", "FSS (Packaging and Labelling) Regulations",
                        "For proprietary foods and novel ingredients.",
                        mandatory=False, backs=(_APPROVALS,)),
               Approval("agmark", "certification", "AGMARK certification",
                        "Directorate of Marketing and Inspection",
                        "Agricultural Produce (Grading and Marking) Act 1937",
                        "Where the product is graded under AGMARK.",
                        mandatory=False, backs=(_APPROVALS,)),
           ),
           risk_themes=("food safety recall", "shelf life and spoilage",
                        "cold chain failure", "commodity price volatility",
                        "labelling non-compliance"),
           metrics=("installed capacity", "capacity utilisation %", "SKU count",
                    "distributor network")),

    Sector("pharma", "Pharmaceuticals and life sciences",
           ("pharma*", "drug*", "active pharmaceutical*", "nutraceutical*", "medical device*", "medicine*", "ayurved*",
            "vaccine*", "capsules"),
           _FACTORY + (
               Approval("drug.mfg", "licence", "Drug manufacturing licence (Form 25 / 28)",
                        "State Food and Drug Administration",
                        "Drugs and Cosmetics Act 1940; Rules 1945",
                        "Per premises and per schedule of drug.",
                        typical_validity="5 years", backs=(_APPROVALS, _BUSINESS)),
               Approval("gmp", "certification", "WHO-GMP / Schedule M compliance certificate",
                        "State FDA / CDSCO", "Drugs and Cosmetics Rules Schedule M",
                        "Required to export and to supply institutional buyers.",
                        typical_validity="3 years", backs=(_APPROVALS, _BUSINESS)),
               Approval("coppa", "certification", "Certificate of Pharmaceutical Product (CoPP)",
                        "CDSCO", "WHO certification scheme",
                        "Export-facing; names the markets reachable.",
                        mandatory=False, typical_validity="2 years", backs=(_APPROVALS,)),
               Approval("narcotics", "licence", "Narcotics and psychotropic substances licence",
                        "Narcotics Commissioner / State Excise", "NDPS Act 1985",
                        "Only where a controlled substance is handled.",
                        mandatory=False, backs=(_APPROVALS,)),
               Approval("usfda", "registration", "Foreign regulator registration (USFDA / EDQM / MHRA)",
                        "Foreign regulator", "Host-country law",
                        "Where the issuer supplies regulated export markets; an inspection "
                        "observation is a material risk factor.",
                        mandatory=False, backs=(_APPROVALS, _RISK)),
           ),
           risk_themes=("regulatory inspection observation", "product recall",
                        "patent litigation", "price control under DPCO",
                        "clinical trial outcome", "single-source API dependence"),
           metrics=("installed capacity", "number of approved products",
                    "regulated vs unregulated market split", "R&D spend as % of revenue")),

    Sector("healthcare", "Hospitals and healthcare services",
           ("hospital", "hospitals", "healthcare", "health care", "clinic", "clinics", "clinical service*", "diagnostic centre*",
            "diagnostic center*", "diagnostic lab*", "medical diagnostic*", "pathology", "medical imaging", "nursing home*",
            "medical centre*", "medical center*"),
           (
               Approval("clinical.est", "registration", "Clinical Establishments registration",
                        "State Health Department",
                        "Clinical Establishments (Registration and Regulation) Act 2010",
                        "Per facility; the licence to operate at all.",
                        typical_validity="1-5 years", backs=(_APPROVALS, _BUSINESS)),
               Approval("aerb", "licence", "AERB licence for radiological equipment",
                        "Atomic Energy Regulatory Board", "Atomic Energy Act 1962",
                        "Per machine — X-ray, CT, cath lab, linear accelerator.",
                        typical_validity="5 years", backs=(_APPROVALS,)),
               Approval("pcpndt", "registration", "PC-PNDT registration",
                        "District Appropriate Authority", "PC-PNDT Act 1994",
                        "Wherever ultrasound equipment is used. Breach is criminal.",
                        typical_validity="5 years", backs=(_APPROVALS, _LEGAL)),
               Approval("biomedical", "approval", "Bio-medical waste authorisation",
                        "State Pollution Control Board",
                        "Bio-Medical Waste Management Rules 2016",
                        "Per facility.", typical_validity="1-5 years", backs=(_APPROVALS,)),
               Approval("bloodbank", "licence", "Blood bank / blood storage licence",
                        "State FDA and CDSCO", "Drugs and Cosmetics Rules Part XIIB",
                        "Only where blood is stored or transfused.",
                        mandatory=False, typical_validity="5 years", backs=(_APPROVALS,)),
               Approval("pharmacy", "licence", "In-house pharmacy licence",
                        "State FDA", "Drugs and Cosmetics Act 1940",
                        "Retail and wholesale forms differ.",
                        mandatory=False, typical_validity="5 years", backs=(_APPROVALS,)),
               Approval("nabh", "accreditation", "NABH / NABL accreditation",
                        "Quality Council of India", "Voluntary",
                        "Not mandatory, but empanelment with insurers and government "
                        "schemes usually turns on it — so its absence is a revenue risk.",
                        mandatory=False, typical_validity="3 years", backs=(_BUSINESS, _RISK)),
               Approval("fire.hosp", "clearance", "Fire NOC for a healthcare occupancy",
                        "State Fire Services", "State Fire Prevention Act",
                        "Stricter than a commercial NOC.", typical_validity="1-3 years",
                        backs=(_APPROVALS,)),
           ),
           risk_themes=("medical negligence litigation", "doctor attrition",
                        "insurance and scheme empanelment", "occupancy rate",
                        "accreditation lapse", "equipment obsolescence"),
           metrics=("bed count", "occupancy rate %", "average revenue per occupied bed",
                    "average length of stay", "doctor and nurse headcount")),

    Sector("nbfc", "NBFC and lending",
           ("nbfc*", "non-banking financ*", "non banking financ*", "lending", "microfinance", "micro finance", "housing finance",
            "gold loan*", "vehicle finance", "vehicle loan*"),
           (
               Approval("rbi.cor", "registration", "Certificate of Registration as an NBFC",
                        "Reserve Bank of India", "RBI Act 1934 s.45-IA",
                        "Without it the business is unlawful. Layer and category "
                        "(NBFC-ICC / MFI / Factor) determine the rest of the regime.",
                        renewable=False, typical_validity="perpetual",
                        backs=(_APPROVALS, _BUSINESS)),
               Approval("nof", "approval", "Net Owned Funds compliance",
                        "Reserve Bank of India", "RBI Master Directions",
                        "A continuing condition of the CoR, certified by the auditor.",
                        renewable=False, backs=("Restated Financial Information", _RISK)),
               Approval("cic", "membership", "Credit Information Company membership",
                        "CIBIL / Experian / Equifax / CRIF", "CIC (Regulation) Act 2005",
                        "Membership of all four is required.",
                        typical_validity="annual", backs=(_APPROVALS,)),
               Approval("fiu", "registration", "FIU-IND registration",
                        "Financial Intelligence Unit - India", "PMLA 2002",
                        "AML/CFT reporting obligation.", renewable=False, backs=(_APPROVALS,)),
               Approval("sro", "membership", "Self-regulatory organisation membership",
                        "MFIN / Sa-Dhan", "RBI Master Directions (MFI)",
                        "For microfinance lenders.", mandatory=False, backs=(_APPROVALS,)),
           ),
           risk_themes=("asset quality and NPA", "capital adequacy (CRAR)",
                        "ALM and liquidity mismatch", "borrowing cost and rating",
                        "concentration of borrowers", "regulatory change by RBI",
                        "recovery and collection practices"),
           metrics=("AUM", "gross and net NPA %", "CRAR %", "net interest margin",
                    "cost of funds", "collection efficiency %"),
           note="An NBFC files under the same Schedule VI but the financial chapters "
                "carry a different metric set, and Reg 229 eligibility interacts with "
                "the leverage test — the 3:1 exchange criterion is applied ex-financials."),

    Sector("realestate", "Real estate and construction",
           ("real estate", "real-estate", "realty", "property develop*", "land develop*", "township*", "housing project*",
            "residential project*", "residential complex*", "commercial project*", "builders and developers", "builder"),
           (
               Approval("rera.project", "registration", "RERA project registration",
                        "State Real Estate Regulatory Authority", "RERA Act 2016 s.3",
                        "Per project. An unregistered project cannot be marketed and "
                        "cannot be shown as revenue-generating.",
                        typical_validity="project period", backs=(_APPROVALS, _BUSINESS)),
               Approval("rera.agent", "registration", "RERA agent registration",
                        "State RERA", "RERA Act 2016 s.9", "Where the issuer also brokers.",
                        mandatory=False, backs=(_APPROVALS,)),
               Approval("cc", "approval", "Commencement Certificate",
                        "Local planning authority", "State Town Planning Act",
                        "Per project.", backs=(_APPROVALS, _BUSINESS)),
               Approval("oc", "approval", "Occupancy / Completion Certificate",
                        "Local planning authority", "State Municipal Act",
                        "Absence blocks revenue recognition on handover.",
                        backs=(_APPROVALS, "Restated Financial Information")),
               Approval("ec.env", "clearance", "Environmental Clearance",
                        "SEIAA / MoEFCC", "EIA Notification 2006",
                        "Above the built-up area threshold.", mandatory=False,
                        backs=(_APPROVALS,)),
               Approval("layout", "approval", "Layout and building plan sanction",
                        "Local planning authority", "State Town Planning Act",
                        "", backs=(_APPROVALS,)),
               Approval("landuse", "approval", "Land use conversion (NA permission)",
                        "District Collector / Revenue Department", "State Land Revenue Code",
                        "Agricultural land must be converted before development.",
                        mandatory=False, backs=(_APPROVALS, "Our Business")),
           ),
           risk_themes=("project delay and cost overrun", "title defect",
                        "approval delay", "RERA penalty", "inventory overhang",
                        "customer financing dependence"),
           metrics=("land bank", "saleable area", "projects under development",
                    "sold vs unsold inventory", "collection against bookings")),

    Sector("mining", "Mining and minerals",
           ("mining", "minerals", "quarr*", "stone crush*", "stone aggregate*", "coal mine*", "iron ore", "ore"),
           _FACTORY + (
               Approval("mining.lease", "licence", "Mining lease / Letter of Intent",
                        "State Department of Mines and Geology", "MMDR Act 1957",
                        "The core asset. Area, mineral, period and royalty all disclosed.",
                        typical_validity="up to 50 years", backs=(_APPROVALS, _BUSINESS)),
               Approval("mine.plan", "approval", "Approved Mining Plan / Scheme",
                        "Indian Bureau of Mines", "MCDR 2017",
                        "Caps extraction; the Objects chapter cannot promise beyond it.",
                        typical_validity="5 years", backs=(_APPROVALS, "Objects of the Issue")),
               Approval("forest", "clearance", "Forest Clearance",
                        "MoEFCC", "Forest (Conservation) Act 1980",
                        "Where the lease touches forest land.", mandatory=False,
                        backs=(_APPROVALS, _RISK)),
               Approval("ec.mine", "clearance", "Environmental Clearance",
                        "MoEFCC / SEIAA", "EIA Notification 2006",
                        "Capacity-linked; expansion needs an amendment.",
                        backs=(_APPROVALS, "Objects of the Issue")),
               Approval("explosives", "licence", "Explosives licence",
                        "Petroleum and Explosives Safety Organisation", "Explosives Act 1884",
                        "Where blasting is used.", mandatory=False,
                        typical_validity="1-5 years", backs=(_APPROVALS,)),
           ),
           risk_themes=("lease renewal", "environmental and forest clearance",
                        "illegal mining allegation", "royalty and levy change",
                        "community and land acquisition dispute", "mineral price volatility"),
           metrics=("reserves and resources", "extraction capacity",
                    "royalty per tonne", "stripping ratio")),

    Sector("chemical", "Chemicals and petrochemicals",
           ("chemical", "petrochemical*", "agrochemical*", "dyes", "dyestuff*", "pigment*", "resin*", "solvent*", "fertiliser*",
            "fertilizer*", "pesticide*", "insecticide*", "paints", "adhesive*"),
           _FACTORY + (
               Approval("peso", "licence", "PESO licence for storage of hazardous substances",
                        "Petroleum and Explosives Safety Organisation",
                        "Petroleum Act 1934 / SMPV Rules / Gas Cylinder Rules",
                        "Per storage installation.", typical_validity="1-3 years",
                        backs=(_APPROVALS,)),
               Approval("msihc", "approval", "MSIHC / Chemical Accidents compliance",
                        "State Factory Inspectorate and SPCB",
                        "Manufacture, Storage and Import of Hazardous Chemical Rules 1989",
                        "Above threshold quantities; requires an on-site emergency plan.",
                        mandatory=False, backs=(_APPROVALS, _RISK)),
               Approval("insecticide", "registration", "Insecticide registration",
                        "Central Insecticides Board and Registration Committee",
                        "Insecticides Act 1968", "Per formulation.", mandatory=False,
                        backs=(_APPROVALS,)),
               Approval("fertiliser", "licence", "Fertiliser manufacturing licence",
                        "State Agriculture Department", "Fertiliser (Control) Order 1985",
                        "", mandatory=False, backs=(_APPROVALS,)),
           ),
           risk_themes=("chemical accident and process safety", "effluent and emission",
                        "REACH and export compliance", "feedstock price volatility",
                        "storage and transport of hazardous goods"),
           metrics=("installed capacity", "capacity utilisation %", "product mix")),

    Sector("saas", "Software, SaaS and IT services",
           ("software*", "saas", "technology platform*", "it service*", "it solution*", "it consult*", "it-enabled",
            "information technology", "mobile app*", "app-based", "app develop*", "web develop*", "website develop*", "cloud computing",
            "cloud service*", "cloud solution*", "cloud-based", "data analytics", "analytics", "cyber security", "cybersecurity"),
           (
               Approval("stpi", "registration", "STPI / SEZ unit registration",
                        "Software Technology Parks of India / SEZ Development Commissioner",
                        "STP Scheme / SEZ Act 2005",
                        "Where export benefits are claimed; withdrawal is a tax risk.",
                        mandatory=False, typical_validity="scheme period",
                        backs=(_APPROVALS, "Statement of Special Tax Benefits")),
               Approval("iso27001", "certification", "ISO 27001 / SOC 2",
                        "Accredited certification body", "Voluntary",
                        "Not mandatory, but enterprise contracts usually require it, so "
                        "absence is a customer-concentration risk.",
                        mandatory=False, typical_validity="3 years", backs=(_BUSINESS, _RISK)),
               Approval("dpdp", "registration", "Data protection compliance posture",
                        "Data Protection Board of India",
                        "Digital Personal Data Protection Act 2023",
                        "Obligations attach to any processor of personal data; a breach "
                        "is a disclosable event.", renewable=False, backs=(_RISK, _LEGAL)),
               Approval("cert-in", "registration", "CERT-In incident reporting readiness",
                        "Indian Computer Emergency Response Team",
                        "CERT-In Directions 2022",
                        "Six-hour incident reporting obligation.", renewable=False,
                        backs=(_RISK,)),
           ),
           risk_themes=("customer concentration and churn", "data breach and privacy",
                        "key personnel dependence", "intellectual property ownership",
                        "open source licence compliance", "revenue recognition on subscriptions",
                        "foreign exchange on export revenue"),
           metrics=("ARR / MRR", "net revenue retention %", "customer count",
                    "gross margin %", "CAC payback", "attrition %")),

    Sector("renewable", "Renewable energy",
           ("solar power", "solar energy", "solar plant*", "solar project*", "solar park*", "wind power", "wind energy",
            "wind farm*", "windmill*", "renewable energy", "power generat*", "power plant*", "biomass", "biogas", "hydropower",
            "hydro power", "hydroelectric*", "generation of power", "generation of electricity"),
           _FACTORY + (
               Approval("ppa", "approval", "Power Purchase Agreement",
                        "DISCOM / SECI / NTPC", "Electricity Act 2003",
                        "The revenue contract. Tariff, tenure and offtaker credit quality "
                        "are all disclosable.", typical_validity="20-25 years",
                        backs=(_BUSINESS, _RISK, "Restated Financial Information")),
               Approval("ceig", "approval", "CEIG / Electrical Inspector approval",
                        "Chief Electrical Inspector to Government", "Electricity Act 2003",
                        "Before energisation.", backs=(_APPROVALS,)),
               Approval("grid", "approval", "Grid connectivity and evacuation approval",
                        "State Transmission Utility / CTU", "Electricity Act 2003",
                        "Curtailment risk lives here.", backs=(_APPROVALS, _RISK)),
               Approval("almm", "registration", "ALMM / MNRE empanelment",
                        "Ministry of New and Renewable Energy", "MNRE orders",
                        "Where domestic-content rules apply.", mandatory=False,
                        backs=(_APPROVALS,)),
           ),
           risk_themes=("offtaker payment delay", "curtailment", "resource variability",
                        "tariff revision", "land acquisition and right of way",
                        "module supply and price"),
           metrics=("installed capacity MW", "plant load factor %", "PPA tenure remaining",
                    "receivable days from DISCOMs")),

    Sector("logistics", "Logistics and transport",
           ("logistics", "transportation", "transport service*", "transport business", "transporter*", "freight*", "warehousing",
            "courier*", "3pl", "third-party logistics", "fleet of", "supply chain management", "supply chain solution*",
            "supply chain service*", "cold chain"),
           (
               Approval("permit.national", "licence", "National and State transport permits",
                        "State Transport Authority", "Motor Vehicles Act 1988",
                        "Per vehicle; fitness and permit lapses are a fleet-wide risk.",
                        typical_validity="1-5 years", backs=(_APPROVALS, _BUSINESS)),
               Approval("fitness", "certification", "Vehicle fitness certificates",
                        "Regional Transport Office", "Motor Vehicles Act 1988",
                        "Per vehicle, renewed frequently.", typical_validity="1-2 years",
                        backs=(_APPROVALS,)),
               Approval("warehouse", "registration", "Warehouse registration",
                        "Warehousing Development and Regulatory Authority",
                        "WDRA Act 2007", "Where negotiable warehouse receipts are issued.",
                        mandatory=False, backs=(_APPROVALS,)),
               Approval("hazmat", "licence", "Hazardous goods transport authorisation",
                        "PESO / State Transport Authority",
                        "Central Motor Vehicles Rules r.9",
                        "Where hazardous cargo is carried.", mandatory=False,
                        backs=(_APPROVALS,)),
               Approval("customs.broker", "licence", "Customs broker licence",
                        "Commissioner of Customs", "CBLR 2018",
                        "Where the issuer clears cargo.", mandatory=False,
                        backs=(_APPROVALS,)),
           ),
           risk_themes=("fuel price volatility", "driver availability",
                        "vehicle utilisation", "cargo loss and insurance claims",
                        "e-way bill and GST compliance"),
           metrics=("fleet size", "vehicle utilisation %", "warehouse area",
                    "tonne-kilometres", "cost per km")),

    Sector("exportimport", "Export and import",
           ("export*", "import", "imports", "importer*", "importing", "merchant trad*", "overseas customer*"),
           (
               Approval("iec", "registration", "Importer Exporter Code",
                        "Directorate General of Foreign Trade", "Foreign Trade Act 1992",
                        "Without it no consignment moves.", renewable=False,
                        typical_validity="perpetual, annual confirmation",
                        backs=(_APPROVALS, _BUSINESS)),
               Approval("adcode", "registration", "AD Code registration at each port",
                        "Authorised Dealer bank and Customs", "FEMA 1999",
                        "Per port of export.", renewable=False, backs=(_APPROVALS,)),
               Approval("rcmc", "membership", "RCMC from the Export Promotion Council",
                        "Relevant EPC / Commodity Board", "Foreign Trade Policy",
                        "Precondition for most export incentives.",
                        typical_validity="5 years", backs=(_APPROVALS,)),
               Approval("epcg", "approval", "EPCG / Advance Authorisation",
                        "DGFT", "Foreign Trade Policy",
                        "Carries an export obligation — an unmet obligation is a "
                        "contingent liability that must be disclosed.",
                        mandatory=False, backs=(_APPROVALS, "Restated Financial Information", _RISK)),
               Approval("lut", "approval", "LUT for export without payment of IGST",
                        "GST authorities", "CGST Rules r.96A",
                        "Annual.", mandatory=False, typical_validity="1 year",
                        backs=(_APPROVALS,)),
           ),
           risk_themes=("foreign exchange volatility", "export obligation default",
                        "trade barrier and anti-dumping", "geographic concentration",
                        "shipping cost and container availability"),
           metrics=("export revenue %", "country mix", "unhedged exposure",
                    "export obligation outstanding")),

    Sector("education", "Education and training",
           ("education*", "schools", "k-12", "preschool*", "pre-school*", "play school*", "playschool*", "college*", "edtech",
            "university", "universities", "coaching", "training institute*", "training centre*", "training center*",
            "vocational training", "skill training", "training service*"),
           (
               Approval("affiliation", "approval", "Board or university affiliation",
                        "CBSE / ICSE / State Board / affiliating University",
                        "Respective statutes and regulations",
                        "Per institution and per course.", typical_validity="1-5 years",
                        backs=(_APPROVALS, _BUSINESS)),
               Approval("aicte", "approval", "AICTE / NCTE / PCI / MCI approval",
                        "Regulatory council for the discipline", "AICTE Act 1987 and peers",
                        "Course-wise intake is capped by it.", mandatory=False,
                        typical_validity="1 year", backs=(_APPROVALS, _BUSINESS)),
               Approval("ugc", "recognition", "UGC recognition",
                        "University Grants Commission", "UGC Act 1956",
                        "For degree-granting institutions.", mandatory=False,
                        backs=(_APPROVALS,)),
               Approval("naac", "accreditation", "NAAC / NBA accreditation",
                        "NAAC / NBA", "Voluntary",
                        "Affects grant eligibility and admissions.", mandatory=False,
                        typical_validity="5 years", backs=(_BUSINESS,)),
           ),
           risk_themes=("affiliation or approval withdrawal", "admission and intake shortfall",
                        "fee regulation by the state", "faculty availability",
                        "not-for-profit structure constraints"),
           metrics=("student enrolment", "capacity utilisation %", "fee per student",
                    "faculty-student ratio")),

    Sector("telecom", "Telecom, media and broadcasting",
           ("telecom*", "broadcast*", "internet service provider*", "isp", "cable tv", "cable television", "dth",
            "radio station*", "fm radio", "media company", "media production", "media and entertainment", "digital media",
            "outdoor media", "content production", "content creation", "film production", "television production"),
           (
               Approval("dot", "licence", "DoT Unified Licence / ISP registration",
                        "Department of Telecommunications", "Indian Telegraph Act 1885",
                        "Category and service area define what may be sold.",
                        typical_validity="10-20 years", backs=(_APPROVALS, _BUSINESS)),
               Approval("wpc", "licence", "WPC / SACFA clearance",
                        "Wireless Planning and Coordination Wing", "Indian Wireless Telegraphy Act 1933",
                        "Per spectrum use and per site.", mandatory=False,
                        typical_validity="1 year", backs=(_APPROVALS,)),
               Approval("mib", "approval", "MIB uplink / downlink permission",
                        "Ministry of Information and Broadcasting", "MIB Guidelines",
                        "For broadcasters.", mandatory=False, typical_validity="10 years",
                        backs=(_APPROVALS,)),
               Approval("trai", "registration", "TRAI registration and tariff filings",
                        "Telecom Regulatory Authority of India", "TRAI Act 1997",
                        "", mandatory=False, backs=(_APPROVALS,)),
           ),
           risk_themes=("licence fee and AGR liability", "spectrum availability",
                        "content regulation and takedown", "technology obsolescence",
                        "subscriber churn"),
           metrics=("subscriber count", "ARPU", "churn %", "network coverage")),

    Sector("defence", "Defence and aerospace",
           ("defence", "defense", "aerospace", "ordnance", "military", "ammunition"),
           _FACTORY + (
               Approval("dpiit.il", "licence", "Industrial Licence for defence items",
                        "DPIIT, Ministry of Commerce and Industry",
                        "Industries (Development and Regulation) Act 1951; Arms Act 1959",
                        "Item-wise; the licence defines what may be made.",
                        typical_validity="perpetual with conditions",
                        backs=(_APPROVALS, _BUSINESS)),
               Approval("export.auth", "approval", "Defence export authorisation",
                        "DDP / DGFT", "SCOMET provisions of the Foreign Trade Policy",
                        "Per contract.", mandatory=False, backs=(_APPROVALS,)),
               Approval("security.clearance", "clearance", "Security clearance",
                        "Ministry of Home Affairs / Ministry of Defence", "Government policy",
                        "For the company and often for its directors — a foreign director "
                        "can complicate it.", mandatory=False, backs=(_APPROVALS, _RISK)),
               Approval("greenchannel", "registration", "Green Channel / vendor registration",
                        "DGQA / DRDO / defence PSUs", "Procurement manuals",
                        "Determines who may bid.", mandatory=False, backs=(_BUSINESS,)),
           ),
           risk_themes=("single-buyer dependence on government", "order deferral",
                        "offset obligation", "security clearance of directors",
                        "technology transfer restriction", "long payment cycles"),
           metrics=("order book", "order book to revenue ratio",
                    "indigenous content %", "qualification status by platform")),

    Sector("brokerage", "Capital markets intermediaries",
           ("stock brok*", "share brok*", "securities brok*", "commodity brok*", "broking", "depository participant*",
            "wealth management", "portfolio management", "investment advis*", "merchant bank*"),
           (
               Approval("sebi.broker", "registration", "SEBI registration as a stock broker",
                        "Securities and Exchange Board of India",
                        "SEBI (Stock Brokers) Regulations 1992",
                        "Segment-wise.", renewable=False, typical_validity="perpetual",
                        backs=(_APPROVALS, _BUSINESS)),
               Approval("exchange.member", "membership", "Exchange membership",
                        "NSE / BSE / MCX", "Exchange bye-laws",
                        "Per exchange and segment.", backs=(_APPROVALS,)),
               Approval("dp", "registration", "Depository Participant registration",
                        "NSDL / CDSL and SEBI", "SEBI (Depositories and Participants) Regulations",
                        "", mandatory=False, backs=(_APPROVALS,)),
               Approval("pms", "registration", "Portfolio Manager / RIA registration",
                        "SEBI", "SEBI (Portfolio Managers) Regulations 2020",
                        "", mandatory=False, backs=(_APPROVALS,)),
           ),
           risk_themes=("regulatory penalty and inspection", "client default and margin",
                        "technology and outage risk", "market volume dependence",
                        "net worth and deposit maintenance"),
           metrics=("active clients", "market share by turnover", "AUM",
                    "revenue per client")),

    Sector("insurance", "Insurance intermediation",
           ("insurance brok*", "insurance agen*", "insurance distribution", "third party administrator*",
            "third-party administrator*", "irdai"),
           (
               Approval("irdai", "licence", "IRDAI broker / corporate agent licence",
                        "Insurance Regulatory and Development Authority of India",
                        "IRDAI (Insurance Brokers) Regulations 2018",
                        "Category defines permitted activity.", typical_validity="3 years",
                        backs=(_APPROVALS, _BUSINESS)),
               Approval("pi.cover", "approval", "Professional indemnity cover",
                        "Insurer", "IRDAI Regulations",
                        "A continuing licence condition, sized to income.",
                        typical_validity="1 year", backs=(_APPROVALS, _RISK)),
           ),
           risk_themes=("licence renewal", "commission regulation",
                        "insurer concentration", "mis-selling and conduct action"),
           metrics=("premium placed", "commission rate", "insurer mix", "client retention %")),

    Sector("agriculture", "Agriculture and allied",
           ("agriculture", "agricultural produce", "agri commodit*", "agro commodit*", "agri-commodit*", "seeds", "hybrid seed*",
            "farming", "horticultur*", "aquacultur*", "aqua farming", "poultry", "cattle", "plantation*"),
           (
               Approval("seed", "licence", "Seed licence",
                        "State Agriculture Department", "Seeds Act 1966",
                        "", mandatory=False, typical_validity="1-3 years", backs=(_APPROVALS,)),
               Approval("apmc", "licence", "APMC / mandi licence",
                        "Agricultural Produce Market Committee", "State APMC Act",
                        "", mandatory=False, backs=(_APPROVALS,)),
               Approval("plantquarantine", "certification", "Phytosanitary certification",
                        "Directorate of Plant Protection, Quarantine and Storage",
                        "Destructive Insects and Pests Act 1914",
                        "Per export consignment.", mandatory=False, backs=(_APPROVALS,)),
           ),
           risk_themes=("monsoon and climate dependence", "commodity price volatility",
                        "government procurement policy", "perishability",
                        "land holding and tenancy"),
           metrics=("acreage", "yield per acre", "procurement volume")),
)

BY_ID = {s.id: s for s in CATALOGUE}


# --------------------------------------------------------------------- detection

#: Facility kinds that are themselves a regulated activity. A warehouse or an office
#: attached to a factory says nothing about which licensing regime applies.
_SECTOR_FACILITY_KINDS = {
    "manufacturing", "plant", "factory", "processing", "refinery", "mine", "quarry",
    "hospital", "clinic", "laboratory", "power plant", "cold storage",
}

#: Clauses that describe the MARKET a company sells into rather than what it does.
#: "catering primarily to the automotive, agricultural equipment and industrial
#: machinery industries" must not make the issuer an agricultural business.
_CUSTOMER_CLAUSE = re.compile(
    r"(\b(?:cater|serv|suppl|sell|sold|provid|offer|manufactur|mak|develop|design|deliver)\w*\b[^.;]*?)\b(?:to|for)\b[^.;]*|"
    r"\bfor\s+the\s+[^.;]*?\bindustr(?:y|ies)\b|"
    r"\b(?:customers?|clients?|services?|solutions?)\s+(?:in|across|include|to|for|from)\b[^.;]*",
    re.I,
)
#: "We do not manufacture any products", "without a warehouse of our own"
_DENIED = re.compile(r"\b(?:not(?!\s+only)|no|without|neither|nor|never|except|other than)\b[^.,;]*", re.I)
#: Whoever builds hospitals, schools and factories is in none of these trades
_BUILDS = re.compile(r"\b(?:builds?|constructs?|construction\s+of|building\s+of|contractors?\s+for)\b[^.;]*", re.I)
_HOMES = re.compile(r"\b(?:real estate|housing|township|residential|commercial)\s+(?:projects?|complex(?:es)?)", re.I)
#: Words of a trade that say something else here
_NOT_A_TRADE = re.compile(r"\bdata mining\b|\b(?:chemical|sugar|dairy|drug)[- ]free\b|\bfood[- ]grade\b|\bunder construction\b", re.I)
#: A sentence that says what the company does. "Finished goods are delivered to our warehouse", "We have installed an ERP software"
#: say something about the company too, and nothing about its trade.
_SAYS_WHAT = re.compile(
    r"\bengaged\b|\bbusiness(?:es)?\s+of\b|\b(?:principal|main|core)\s+(?:business|activit)|\bspeciali[sz]|\bdeals?\s+in\b|"
    r"\b(?:we|company|firm|group|which|and|also)\s+(?:(?:also|primarily|mainly|currently|now)\s+)?(?:are|is|manufactures?|makes?|produces?|process(?:es)?|provides?|offers?|operates?|runs?|"
    r"designs?|develops?|builds?|constructs?|trades?|distributes?|sells?|exports?|imports?|suppl(?:y|ies)|undertakes?|executes?|lends?|cultivates?|grows?|owns?)\b", re.I)
#: "food processing machinery", "agricultural equipment", "school uniforms": things made for a trade, by somebody of another one
_MADE_FOR_IT = r"(?!(?:[\s-]+\w+){0,2}?[\s-]+(?:machin\w*|equipments?|furniture|uniforms?|bags?|packaging)\b)"
_ITS_OWN_KIT = {"manufacturing", "defence", "exportimport"}


def _own_activity(text: str) -> str:
    """Only what a description says about the company's own trade, not its customers and not what it does not do."""
    text = _NOT_A_TRADE.sub(" ", text or "")
    text = _BUILDS.sub(lambda m: " " + ", ".join(home[0] for home in _HOMES.finditer(m[0])), text)
    return _DENIED.sub(" ", _CUSTOMER_CLAUSE.sub(lambda m: m[1] or " ", text))


@functools.lru_cache(maxsize=None)
def _spoken(sid: str) -> re.Pattern:
    sector = BY_ID[sid]
    words = "|".join(re.escape(a[:-1]) + r"\w*" if a.endswith("*") else re.escape(a) + r"(?!\w)" for a in sector.aliases)
    return re.compile(rf"(?<![\w-])(?:{words})" + ("" if sid in _ITS_OWN_KIT else _MADE_FOR_IT), re.I)


def detect(iss: Issuer) -> list[Sector]:
    """Which sectors an issuer plausibly falls in, from its own description, unless somebody has said which.

    Returns every match, not a single best guess: an exporter that manufactures
    pharmaceuticals is subject to all three regimes at once, and picking one would
    silently drop two sets of licences from the approvals chapter.
    """
    biz = iss.d.get("business") or {}
    if (chosen := biz.get("sectors")) is not None:
        return [s for s in CATALOGUE if s.id in chosen]
    # `industriesServed` is deliberately excluded: who a company sells to is not what
    # it is. A precision-machining shop supplying "agricultural equipment manufacturers"
    # is not an agricultural business and does not need a seed licence.
    said = re.split(r"(?<=[.;!?])\s+|\n+", str(biz.get("overview") or "").strip())
    hay = ". ".join(str(x) for x in (
        " ".join(_own_activity(x) for i, x in enumerate(said) if not i or _SAYS_WHAT.search(x)),
        ". ".join(_own_activity(f"{v.get('name') or ''}. {v.get('description') or ''}")
                  for v in (biz.get("verticals") or []) if isinstance(v, dict)),
        # Only facility kinds that are themselves a regulated activity. A warehouse
        # attached to a factory does not make the issuer a logistics company.
        " ".join(str(f.get("kind", "")) for f in (biz.get("facilities") or [])
                 if isinstance(f, dict)
                 and str(f.get("kind", "")).lower() in _SECTOR_FACILITY_KINDS),
        (iss.identity or {}).get("legalName") or "",
    ))
    hits = [s for s in CATALOGUE if _spoken(s.id).search(hay)]

    # Exporting is a regime layered on top of whatever the company does, and it is a
    # fact rather than a description — read it from the numbers where there are any.
    abroad = [p.get("exportMn") for p in ((biz.get("exports") or {}).get("byPeriod") or {}).values() if isinstance(p, dict) and p.get("exportMn") is not None]
    ei = BY_ID["exportimport"]
    if any(abroad) and ei not in hits:
        hits.append(ei)
    elif abroad and not any(abroad) and ei in hits and not re.search(r"\bimport", hay, re.I):
        hits.remove(ei)
    return hits


# --------------------------------------------------------- matching a held approval to the catalogue

# A handful of Indian registration numbers are checksum-structured enough that their SHAPE alone
# identifies the scheme, with no risk of the false-positive failure a text match has (see the note
# on SEC-01 in validation/rules.py: a wrong "already declared" match hides a genuinely missing
# approval, which is worse than not matching at all). Deliberately narrow — only formats verified
# against a real record (norspin-drhp-test) rather than assumed from memory. PAN and the modern IEC
# share exactly the same 10-character shape (AAAAA9999A); the schema's own `category` breaks that
# tie (PAN -> "tax", IEC -> "business_specific").
_PAN_RE = re.compile(r"^[A-Z]{5}\d{4}[A-Z]$")
_TAN_RE = re.compile(r"^[A-Z]{4}\d{5}[A-Z]$")
_GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]$")
_EPF_RE = re.compile(r"^[A-Z]{2}[A-Z]{3}\d{7,13}$")


def classify_registration_number(number: str, category: str = "") -> str | None:
    """Best-effort catalogue id for a held approval, from its registration number's own
    shape rather than its free-text title (titles vary too much to match safely — "Goods
    and Services Tax registration" shares no substring with the catalogue's "GST
    registration"). Returns None rather than a low-confidence guess: a missed match is
    recoverable by the promoter tagging the record explicitly; a wrong one is not."""
    n = re.sub(r"\s+", "", (number or "").strip().upper())
    if not n:
        return None
    if _GSTIN_RE.match(n):
        return "gst"
    if _TAN_RE.match(n):
        return "tan"
    if _PAN_RE.match(n):
        return "iec" if category == "business_specific" else "pan"
    if _EPF_RE.match(n):
        return "epf"
    return None


def declared_approval_ids(iss: Issuer) -> set[str]:
    """Catalogue ids the issuer's own legal.governmentApprovals array already covers: an
    explicit `id` where the record carries one (the schema allows but does not yet require
    it), else a number-format match. Shared by `to_dict` (the /api/sectors view) and SEC-01
    so the two cannot silently disagree about what counts as declared."""
    out: set[str] = set()
    for a in ((iss.d.get("legal") or {}).get("governmentApprovals") or []):
        if not isinstance(a, dict):
            continue
        explicit = str(a.get("id") or "").strip().lower()
        if explicit:
            out.add(explicit)
            continue
        guessed = classify_registration_number(str(a.get("registrationNumber") or ""),
                                               str(a.get("category") or ""))
        if guessed:
            out.add(guessed)
    return out


def required_approvals(iss: Issuer) -> list[tuple[Sector | None, Approval]]:
    """Everything this issuer needs, universal baseline first, de-duplicated."""
    out: list[tuple[Sector | None, Approval]] = [(None, a) for a in UNIVERSAL]
    seen = {a.id for a in UNIVERSAL}
    for sec in detect(iss):
        for ap in sec.approvals:
            if ap.id in seen:
                continue
            seen.add(ap.id)
            out.append((sec, ap))
    return out


def to_dict(iss: Issuer) -> dict:
    detected = detect(iss)
    req = required_approvals(iss)
    held = declared_approval_ids(iss)
    return {
        "detected": [{"id": s.id, "label": s.label, "note": s.note,
                      "riskThemes": list(s.risk_themes), "metrics": list(s.metrics)}
                     for s in detected],
        "unmatched": not detected,
        "chosen": (iss.d.get("business") or {}).get("sectors") is not None,
        "choices": [{"id": s.id, "label": s.label} for s in CATALOGUE],
        "kinds": KINDS,
        "fields": {k: [{"key": f[0], "label": f[1], "required": f[2]} for f in v]
                   for k, v in FIELDS_BY_KIND.items()},
        "summary": {
            "sectors": len(detected),
            "approvals": len(req),
            "mandatory": sum(1 for _, a in req if a.mandatory),
            "conditional": sum(1 for _, a in req if not a.mandatory),
        },
        "approvals": [
            {
                "id": a.id, "kind": a.kind, "title": a.title, "authority": a.authority,
                "statute": a.statute, "why": a.why, "mandatory": a.mandatory,
                "renewable": a.renewable, "validity": a.typical_validity,
                "backs": list(a.backs), "note": a.note,
                "sector": s.id if s else "universal",
                "sectorLabel": s.label if s else "Applies to every issuer",
                "declared": a.id.lower() in held,
            }
            for s, a in req
        ],
    }
