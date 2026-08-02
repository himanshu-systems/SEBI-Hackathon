"""Visual assets: what a real SME DRHP contains, and who is actually supposed to supply it.

Measured from the three reference filings in OutputExamples/ (432, 480 and 491 pages;
57, 94 and 135 images). Where the images sit:

    Industry Overview            138    charts, from the commissioned industry report
    Our Business                  75    facility and product photographs, process flow, maps
    Management / Our Management   36    director photographs
    cover and front matter        22    company logo, BRLM logo, registrar logo, QR
    Our Promoter                   8    promoter photographs
    scattered                      7    objects, group companies, approvals

The point of this module is the SOURCE field. "Upload your images" is the wrong ask
for most of that inventory:

  auto             We already hold the data, so asking would be asking twice. A revenue
                   chart is the restated financials the company already keyed in. Rendering
                   it is our job, not theirs.
  company          Only the issuer has it — its own logo, its own plant, its own directors.
  intermediary     Belongs to the BRLM, the registrar or the exchange. Asking an SME for
                   its banker's logo sends the request to the wrong desk.
  industry_report  The single largest bucket, and not the company's to produce. These
                   charts arrive with the commissioned industry report; the correct ask
                   is "commission the report", not "upload 46 charts".

Nothing here fabricates an image. An asset that is absent renders as a labelled frame
in the document — the visual equivalent of [●] — naming what belongs there and who owes it.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .model import Issuer

# --------------------------------------------------------------------------- sources

SOURCES = {
    "auto": "Generated from data you have already given",
    "company": "Only your company has it",
    "intermediary": "Held by an appointed intermediary",
    "industry_report": "Arrives with the commissioned industry report",
}

#: Which worklist owner an ask should be addressed to. Mirrors worklist.OWNERS.
SOURCE_OWNER = {
    "auto": None,
    "company": "issuer",
    "intermediary": "lead_manager",
    "industry_report": "industry_analyst",
}

KINDS = {
    "logo": "Logo or wordmark",
    "photo": "Photograph",
    "chart": "Chart or graph",
    "diagram": "Diagram or flow",
    "map": "Map",
    "code": "Machine-readable code",
}


@dataclass(frozen=True)
class AssetSpec:
    id: str
    kind: str                       # key of KINDS
    title: str
    chapter: str                    # where it lands in the document
    source: str                     # key of SOURCES
    required: bool = False          # a filing without it is visibly incomplete
    typical: str = ""               # how many the reference filings carry
    note: str = ""                  # the plain-language ask, or why we do not ask
    applies: Callable[[Issuer], bool] | None = None
    #: How many files this slot should end up with, derived from the issuer. Turns
    #: "upload director photographs" into "6 photographs, one per director".
    expected: Callable[[Issuer], int] | None = None

    def is_applicable(self, iss: Issuer) -> bool:
        if self.applies is None:
            return True
        try:
            return bool(self.applies(iss))
        except Exception:
            # An applicability test that cannot be evaluated must not silently drop it.
            return True

    def expected_count(self, iss: Issuer) -> int | None:
        if self.expected is None:
            return None
        try:
            n = int(self.expected(iss))
        except Exception:
            return None
        return n if n > 0 else None

    @property
    def owner(self) -> str | None:
        return SOURCE_OWNER.get(self.source)


def _facilities(iss: Issuer) -> list:
    return [f for f in ((iss.d.get("business") or {}).get("facilities") or [])
            if isinstance(f, dict)]


def _is_manufacturer(iss: Issuer) -> bool:
    """Facility and process imagery only makes sense for a company that makes things.

    Tested against the structured `business.facilities` list rather than keyword-matching
    the overview prose: a declared manufacturing facility is a fact, a word in a paragraph
    is a guess. Falls back to the overview only when no facility is declared, and defaults
    to applicable -- over-asking is recoverable, silently dropping a required photograph
    from the filing is not.
    """
    fac = _facilities(iss)
    if fac:
        return any(str(f.get("kind", "")).lower() in
                   ("manufacturing", "plant", "factory", "processing", "workshop")
                   for f in fac)
    overview = str((iss.d.get("business") or {}).get("overview") or "").strip().lower()
    if not overview:
        return True
    return any(w in overview for w in
               ("manufact", "produc", "plant", "process", "engineer", "fabric", "assembl"))


def _multi_site(iss: Issuer) -> bool:
    """A location map earns its place only when there is more than one location."""
    if len(_facilities(iss)) > 1:
        return True
    geo = (iss.d.get("business") or {}).get("geographies") or {}
    try:
        return int(geo.get("statesCount") or 0) > 1
    except (TypeError, ValueError):
        return False


def _people(iss: Issuer, key: str) -> list:
    v = (iss.d.get("people") or {}).get(key)
    return v if isinstance(v, list) else []


def _count_directors(iss: Issuer) -> int:
    return len(_people(iss, "directors"))


def _count_promoters(iss: Issuer) -> int:
    return len(_people(iss, "promoters"))


def _count_lead_managers(iss: Issuer) -> int:
    """One logo per appointed Lead Manager; a co-managed issue carries several."""
    v = (iss.d.get("intermediaries") or {}).get("leadManagers")
    return len(v) if isinstance(v, list) else 0


def _industry_report_provider(iss: Issuer) -> str:
    ind = iss.d.get("industry") or {}
    return str(ind.get("reportProvider") or ind.get("reportSource") or "").strip()


CATALOGUE: tuple[AssetSpec, ...] = (
    # ---------------------------------------------------------------- cover block
    AssetSpec(
        "logo.company", "logo", "Your company logo", "Cover page", "company",
        required=True, typical="on the cover, and in the running header",
        note="A PNG or SVG with a transparent background, at least 600px wide. "
             "Used once on the cover and reused everywhere else automatically."),
    AssetSpec(
        "logo.brlm", "logo", "Lead Manager logo", "Cover page", "intermediary",
        required=True, typical="1 on the cover", expected=_count_lead_managers,
        note="Your Lead Manager supplies this with their engagement pack. We do not ask "
             "you for it — it is not yours to give."),
    AssetSpec(
        "logo.registrar", "logo", "Registrar logo", "Cover page", "intermediary",
        required=True, typical="1 on the cover",
        note="Comes from the Registrar to the Issue, alongside the RTA agreement."),
    AssetSpec(
        "code.qr", "code", "QR code to the filed document", "Cover page", "auto",
        required=True, typical="1 on the cover",
        note="We generate this from the filing URL. Nothing to upload."),

    # ------------------------------------------------------------- our business
    AssetSpec(
        "photo.facility", "photo", "Photographs of your plant or premises",
        "Our Business", "company", required=False,
        typical="6-20 across the three reference filings",
        note="Wide shots of the unit, the shop floor and the main machinery. These are "
             "the pictures a visiting analyst would take.",
        applies=_is_manufacturer),
    AssetSpec(
        "photo.product", "photo", "Photographs of your products",
        "Our Business", "company", required=False, typical="8-30",
        note="One clean shot per product family, on a plain background.",
        applies=_is_manufacturer),
    AssetSpec(
        "diagram.process", "diagram", "Manufacturing or service process flow",
        "Our Business", "company", required=False, typical="1-3",
        note="The flow from raw material to despatch. A clear hand drawing scans fine — "
             "it does not need to be professionally drawn.",
        applies=_is_manufacturer),
    AssetSpec(
        "map.facilities", "map", "Map of your locations", "Our Business", "company",
        required=False, typical="0-2",
        note="A simple map marking each location you operate from.",
        applies=_multi_site),

    # ----------------------------------------------------------- people chapters
    AssetSpec(
        "photo.directors", "photo", "Photographs of your directors",
        "Our Management", "company", required=False, typical="up to 24 in one filing",
        note="Passport-style, one per director on the board.",
        expected=_count_directors),
    AssetSpec(
        "photo.promoters", "photo", "Photographs of your promoters",
        "Our Promoters", "company", required=False, typical="3-5",
        note="Passport-style, one per promoter.",
        expected=_count_promoters),
    AssetSpec(
        "diagram.orgchart", "diagram", "Organisation chart", "Our Management", "company",
        required=False, typical="1",
        note="Reporting lines below the board. A drawing is fine."),

    # --------------------------------------------------------- industry overview
    AssetSpec(
        "chart.industry", "chart", "Industry charts and exhibits", "Industry Overview",
        "industry_report", required=True, typical="26-66 — the largest block in a real filing",
        note="These are not yours to draw. They arrive as exhibits inside the industry "
             "report you commission from a research agency, and the agency's consent "
             "letter is what lets you reproduce them."),

    # ------------------------------------------------------- generated from data
    AssetSpec(
        "chart.revenue", "chart", "Revenue and profit trend", "Restated Financial Information",
        "auto", required=False, typical="1-2",
        note="Drawn from the three years of restated figures you have already entered."),
    AssetSpec(
        "chart.shareholding", "chart", "Shareholding pattern", "Capital Structure",
        "auto", required=False, typical="1",
        note="Drawn from the shareholder register you have already entered."),
    AssetSpec(
        "chart.objects", "chart", "Deployment of issue proceeds", "Objects of the Issue",
        "auto", required=False, typical="1",
        note="Drawn from the objects table you have already entered."),
)

BY_ID = {a.id: a for a in CATALOGUE}


# --------------------------------------------------------------------------- state

@dataclass
class AssetState:
    spec: AssetSpec
    applicable: bool
    supplied: int              # how many files the issuer has attached for this slot
    status: str                # supplied | partial | generated | outstanding | not_applicable
    expected: int | None = None


def _attached(iss: Issuer) -> dict[str, int]:
    """Counts of files attached per asset id, from issuer.assets.

    The issuer document is the single source of truth here as everywhere else; this
    reads it and never writes.
    """
    raw = (iss.d.get("assets") or {})
    out: dict[str, int] = {}
    for key, val in raw.items():
        if isinstance(val, list):
            out[key] = len(val)
        elif isinstance(val, (str, dict)) and val:
            out[key] = 1
    return out


def assess(iss: Issuer) -> list[AssetState]:
    have = _attached(iss)
    states: list[AssetState] = []
    for spec in CATALOGUE:
        applicable = spec.is_applicable(iss)
        n = have.get(spec.id, 0)
        want = spec.expected_count(iss)
        if not applicable:
            status = "not_applicable"
        elif spec.source == "auto":
            status = "generated"          # nothing to collect; we draw it
        elif want and n and n < want:
            status = "partial"            # some directors photographed, not all
        elif n:
            status = "supplied"
        else:
            status = "outstanding"
        states.append(AssetState(spec, applicable, n, status, want))
    return states


def summary(iss: Issuer) -> dict:
    st = assess(iss)
    applicable = [s for s in st if s.applicable]
    to_collect = [s for s in applicable if s.spec.source != "auto"]
    supplied = [s for s in to_collect if s.status == "supplied"]
    partial = [s for s in to_collect if s.status == "partial"]
    required_missing = [s for s in to_collect
                        if s.status == "outstanding" and s.spec.required]
    by_source: dict[str, int] = {}
    for s in applicable:
        by_source[s.spec.source] = by_source.get(s.spec.source, 0) + 1
    return {
        "total": len(CATALOGUE),
        "applicable": len(applicable),
        "generated": len([s for s in applicable if s.spec.source == "auto"]),
        "toCollect": len(to_collect),
        "supplied": len(supplied),
        "partial": len(partial),
        "outstanding": len(to_collect) - len(supplied) - len(partial),
        "requiredMissing": len(required_missing),
        "pctCollected": round(100 * len(supplied) / len(to_collect), 1) if to_collect else 100.0,
        "bySource": by_source,
    }


def to_dict(iss: Issuer) -> dict:
    return {
        "summary": summary(iss),
        "sources": SOURCES,
        "kinds": KINDS,
        "items": [
            {
                "id": s.spec.id, "kind": s.spec.kind, "title": s.spec.title,
                "chapter": s.spec.chapter, "source": s.spec.source,
                "sourceLabel": SOURCES[s.spec.source], "owner": s.spec.owner,
                "required": s.spec.required, "typical": s.spec.typical,
                "note": s.spec.note, "applicable": s.applicable,
                "supplied": s.supplied, "expected": s.expected, "status": s.status,
            }
            for s in assess(iss)
        ],
    }
