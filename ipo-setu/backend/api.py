"""IPO Setu API — thin FastAPI wrapper over the generator + validation engine.

Run:  uvicorn api:app --reload --port 8000
The Next.js frontend consumes these endpoints; they are also directly demo-able via /docs.
"""
from __future__ import annotations

import json
import logging
import os
import re
import tempfile
import traceback
from pathlib import Path


def _load_env():
    for p in [Path(__file__).parents[2] / ".env", Path(__file__).parents[1] / ".env", Path(__file__).parent / ".env"]:
        if p.is_file():
            for line in p.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, _, v = line.partition("=")
                    k, v = k.strip(), v.strip()
                    if k and k not in os.environ:
                        os.environ[k] = v

_load_env()

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response

from ipo_setu import assets as assets_mod
from ipo_setu import cache
from ipo_setu import evidence as evidence_mod
from ipo_setu import sectors as sectors_mod
from ipo_setu import worklist as worklist_mod
from ipo_setu.ai import extract as extract_mod
from ipo_setu.ai import narrative as narrative_mod
from ipo_setu.ai.llm import LLM
from ipo_setu.docgen import preview as preview_mod
from ipo_setu.docgen.dap import build_dap
from ipo_setu.docgen.prospectus import build_prospectus
from ipo_setu.knowledge.readers import UnreadableFile
from ipo_setu.knowledge.store import NotFound
from ipo_setu.model import SCHEMA_PATH, fmt_date_long
from ipo_setu.routes import common, documents, law, review
from ipo_setu.routes.common import AiLimit, BodyLimit, ai_limit, download, issuer as _issuer
from ipo_setu.validation import report
from ipo_setu.validation.engine import run_all, summary


@asynccontextmanager
async def _lifespan(app: FastAPI):
    common.start()              # in the background, so the health check is answered at once
    yield
    common.stop()               # a file being read goes on after the restart


app = FastAPI(title="IPO Setu API", version="0.2.0", lifespan=_lifespan,
              description="SME IPO offer documents: reading what the company has, checking it against the law as it stands, "
                          "and writing the prospectus")

# ---- CORS ----
# Allow: localhost (dev), any *.netlify.app subdomain (Netlify deploy), and
# any explicit origins in the ALLOWED_ORIGINS env var (comma-separated).
_extra_origins = [o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "").split(",") if o.strip()]
_ORIGIN_RE = re.compile(r"https?://(localhost|127\.0\.0\.1)(:\d+)?|https://[a-z0-9-]+\.netlify\.app")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_extra_origins,          # explicit full origins (e.g. https://my-app.netlify.app)
    allow_origin_regex=_ORIGIN_RE.pattern,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "X-Marked", "X-Mark-At", "Retry-After"],
)
app.add_middleware(BodyLimit)
for part in (documents, law, review):
    app.include_router(part.router)

logger = logging.getLogger("ipo_setu")

@app.exception_handler(NotFound)
async def _not_there(request: Request, exc: NotFound):
    """Something erased between two steps of a request is not there any more. That is no fault of the server."""
    return JSONResponse({"detail": str(exc)}, 404)


@app.exception_handler(Exception)
async def _global_exception_handler(request: Request, exc: Exception):
    """Catch-all: return a clean JSON error instead of a raw Python traceback.
    The traceback is logged server-side for debugging but never sent to the client.

    Sets the CORS header itself rather than relying on CORSMiddleware to add it to this
    response — observed live (a malformed Gemini response tripped a jsonschema.ValidationError
    here) that the browser saw no Access-Control-Allow-Origin on the resulting 500 and reported
    it as a CORS failure, hiding the real error behind a misleading one. Same allow-list
    CORSMiddleware uses above, so this widens nothing."""
    logger.error("Unhandled error on %s %s: %s", request.method, request.url.path,
                 traceback.format_exc())
    headers = {}
    origin = request.headers.get("origin")
    if origin and (origin in _extra_origins or _ORIGIN_RE.fullmatch(origin)):
        headers["Access-Control-Allow-Origin"] = origin
        headers["Vary"] = "Origin"
    return Response(
        content=json.dumps({"detail": "An internal error occurred. Please try again or contact support."}),
        status_code=500,
        media_type="application/json",
        headers=headers,
    )

DATA_DIR = Path(__file__).parent / "data"


DOCX_SUFFIX = {True: "DRHP", False: "Draft-Prospectus"}


@app.get("/api/schema")
def get_schema():
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


@app.get("/api/demo")
def get_demo():
    return json.loads((DATA_DIR / "demo-norspin.json").read_text(encoding="utf-8"))


@app.post("/api/evidence")
def evidence(payload: dict):
    def _run():
        """The evidence register for an issuer: every certificate, consent, agreement and source
        document the draft depends on, with applicability resolved and current status."""
        iss = _issuer(payload)
        return {"summary": evidence_mod.summary(iss),
                "parties": evidence_mod.PARTIES,
                "items": evidence_mod.catalogue_for(iss)}
    return cache.memo("evidence", payload, _run)


@app.get("/api/evidence/catalogue")
def evidence_catalogue():
    """The catalogue alone — what any SME issue needs, before an issuer exists."""
    return {"parties": evidence_mod.PARTIES, "items": evidence_mod.catalogue_for(None)}


@app.post("/api/validate")
def validate(payload: dict):
    def _run():
        iss = _issuer(payload)
        findings = run_all(iss)
        return {"summary": summary(findings), "findings": [f.to_dict() for f in findings]}
    return cache.memo("validate", payload, _run)


@app.post("/api/validate/html", response_class=HTMLResponse)
def validate_html(payload: dict):
    iss = _issuer(payload)
    findings = run_all(iss)
    draft = fmt_date_long((iss.offer.get("documentDates") or {}).get("draftDate"))
    return report.to_html(findings, _name(iss), draft)


def _name(iss) -> str:
    return " ".join(str(iss.identity.get("legalName") or "").split()) or "Your company"


def _docx(build, iss, ai: bool, suffix: str) -> Response:
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "out.docx"
        build(iss, str(out), use_ai_narrative=ai)
        return download(out.read_bytes(), f"{_name(iss).replace(' ', '-')}-{suffix}.docx")


@app.post("/api/generate/dap")
def generate_dap(payload: dict, request: Request, ai: bool = False):
    """Generate the Draft Abridged Prospectus. Accepted text is always printed; ?ai=true also drafts
    the sections that have none, marked as drafts."""
    if ai:
        ai_limit(request)
    return _docx(build_dap, _issuer(payload), ai, "DAP")


@app.get("/api/cache/stats")
def cache_stats():
    """Hit rate for the memoised pure derivations. Exposed so the speed-up can be
    measured rather than claimed."""
    return cache.stats()


@app.post("/api/sectors")
def sectors(payload: dict):
    """Which licensing regime the issuer falls under, and every approval it implies.

    The approvals chapter is the one part of a DRHP whose contents depend entirely on
    what the company does. The registry maps 18 sectors to the licences, consents and
    registrations each requires, with the issuing authority and the statute behind it,
    plus the risk themes and operating metrics a filing in that sector is expected to
    carry. Body = full issuer JSON."""
    iss = _issuer(payload)
    return cache.memo("sectors", payload, lambda: sectors_mod.to_dict(iss))


@app.post("/api/assets")
def assets(payload: dict):
    def _run():
        """The visual assets a real SME DRHP carries, and who is supposed to supply each.

        Measured from the three reference filings: the images cluster in Industry Overview
        (138), Our Business (75), Management (36) and the cover block (22). The `source`
        field is the useful part — it separates what we generate from what only the company
        has, what belongs to an intermediary, and what arrives with the commissioned
        industry report. Body = full issuer JSON."""
        iss = _issuer(payload)
        return assets_mod.to_dict(iss)
    return cache.memo("assets", payload, _run)


@app.post("/api/preview/prospectus")
def preview_prospectus(payload: dict, request: Request, ai: bool = False):
    """The prospectus as structured blocks, for on-screen reading.

    This runs the same chapter functions as /api/generate/prospectus against a
    recording sink instead of a .docx writer, so the preview cannot drift from the
    file you download. tests/preview_matches_docx.py asserts the two agree string
    for string, in document order. Body = full issuer JSON."""
    if ai:
        ai_limit(request)
    return preview_mod.render(_issuer(payload), use_ai_narrative=ai)


@app.post("/api/preview/dap")
def preview_dap(payload: dict, request: Request, ai: bool = False):
    """The Draft Abridged Prospectus as structured blocks, for on-screen reading.

    Same guarantee as /api/preview/prospectus: runs the real dap.build_dap against a
    recording sink, so this cannot drift from the file /api/generate/dap returns.
    tests/preview_matches_dap_docx.py asserts the two agree string for string.
    """
    if ai:
        ai_limit(request)
    return preview_mod.render_dap(_issuer(payload), use_ai_narrative=ai)


@app.post("/api/generate/prospectus")
def generate_prospectus(payload: dict, request: Request, ai: bool = False):
    """Generate the full Draft (Red Herring) Prospectus — SEBI ICDR Schedule VI, all
    ten sections / 36 chapters, with computed Basis-for-Price and MD&A. Accepted text is
    always printed; ?ai=true also drafts the sections of running text that have none, marked
    as drafts. Body = full issuer JSON."""
    if ai:
        ai_limit(request)
    iss = _issuer(payload)
    return _docx(build_prospectus, iss, ai, DOCX_SUFFIX[bool(iss.is_book_built)])


# ---------------------------------------------------------------- AI (any provider)

@app.get("/api/ai/status")
def ai_status():
    """Which LLM provider is active (anthropic / gemini / openai / mock)."""
    return LLM().info()


@app.get("/api/extract/kinds")
def extract_kinds():
    """What a promoter can upload, and which model group each populates."""
    return {"kinds": [{"kind": k, "group": v["group"], "label": v["label"],
                       "evidenceId": v["evidenceId"]}
                      for k, v in extract_mod.EXTRACTORS.items()]}


@app.post("/api/extract/{kind}", dependencies=[AiLimit])
def extract_any(kind: str, payload: dict):
    """Body: {text}, or {fileBase64, name} for a PDF, scan, Word, Excel, CSV or image. Returns the part of the form it fills,
    where each value was read, and whether it adds up. What is not in the document is missing, never made up."""
    if kind not in extract_mod.EXTRACTORS:
        raise HTTPException(404, detail=f"Unknown extractor '{kind}'. Available: {', '.join(extract_mod.EXTRACTORS)}.")
    try:
        return extract_mod.run(kind, extract_mod.pages_of(payload))
    except UnreadableFile as e:
        raise HTTPException(422, detail=str(e))


@app.post("/api/worklist")
def get_worklist(payload: dict):
    """The diligence report turned around to face the company: what is still needed, grouped by
    who inside (or around) the company actually holds it, in their language rather than the
    offer document's."""
    return cache.memo("worklist", payload, lambda: worklist_mod.build(_issuer(payload)))


@app.get("/api/blank")
def get_blank():
    """A structurally-valid but empty issuer, so a first-time promoter can start from their own
    company rather than editing a demo one. Every disclosure renders as a placeholder and the
    validator reports it as an answer needed — which is the honest starting state."""
    # Unknown scalars are OMITTED rather than sent as null or "" — an absent field is an honest
    # "not answered yet", whereas a null is a claim about the company. Containers are present but
    # empty so the wizard has something to write into, except where an empty list says "there are none"
    # (sellers, pledges, disputes, group companies ...): nobody has said that yet.
    return {
        "identity": {"legalName": "", "registeredOffice": {}, "complianceOfficer": {}},
        "offer": {"platform": "BSE_SME", "mechanism": "BOOK_BUILT",
                  "components": {"freshIssue": {}},
                  "documentDates": {}},
        "business": {"overview": "", "verticals": [], "strengths": [], "strategies": []},
        "financials": {"periods": []},
        "capitalStructure": {"holders": []},
        "people": {"directors": [], "kmp": []},
        "objects": {"items": []},
        "legal": {"regulatoryDeclarations": {}},
        "evidence": {"certificates": [], "consents": [], "agreements": [], "documents": []},
        "meta": {"modelVersion": "1", "fieldProvenance": {}},
    }


# ------------------------------------------------ running text: drafted, checked, accepted

@app.post("/api/narrative/draft", dependencies=[AiLimit])
def narrative_draft(payload: dict, adversarial: bool = False):
    """Draft the summary of the business, the risk factors and the industry section from the data.

    Each figure is filled in from the data and says which field it came from. A sentence that fails
    a check (a figure, a name or a claim that the data does not have, the wrong period, a forecast) is
    left out and listed with the reason. ?adversarial=true slips false sentences in, to show that they
    are caught. Body = full issuer JSON (e.g. from /api/demo)."""
    return narrative_mod.draft(_issuer(payload), adversarial=adversarial)


@app.post("/api/narrative/section/{key}", dependencies=[AiLimit])
def narrative_section(key: str, payload: dict, adversarial: bool = False):
    """One of the three: business-overview, risk-factors, industry-overview."""
    _known_section(key)
    return narrative_mod.draft_section(_issuer(payload), key, adversarial=adversarial)


@app.post("/api/narrative/business", dependencies=[AiLimit])
def narrative_business(payload: dict, adversarial: bool = False):
    return narrative_mod.draft_section(_issuer(payload), "business-overview", adversarial=adversarial)


@app.post("/api/narrative/risks", dependencies=[AiLimit])
def narrative_risks(payload: dict, adversarial: bool = False):
    return narrative_mod.draft_section(_issuer(payload), "risk-factors", adversarial=adversarial)


@app.post("/api/narrative/check")
def narrative_check(payload: dict):
    """Body: {issuer, section, paragraphs: [{topic, text}]}. A text as somebody has edited it: figures that are the company's
    own are tied to their field, others are marked, and sentences that contradict the data are listed. No AI is involved.
    What comes back as ``raw`` is what belongs into ``narrative`` of the data once the text is accepted."""
    key = _known_section(payload.get("section"))
    own = payload.get("issuer")
    if not isinstance(own, dict):
        raise HTTPException(422, detail="The company's data is missing (issuer).")
    text = {"paragraphs": payload.get("paragraphs") or []}
    iss = _issuer({**own, "narrative": {narrative_mod.SECTIONS[key][0]: text}})
    return narrative_mod.review(iss, key, iss.d["narrative"][narrative_mod.SECTIONS[key][0]]["paragraphs"])


def _known_section(key) -> str:
    if not isinstance(key, str) or key not in narrative_mod.SECTIONS:
        raise HTTPException(404, detail=f"There is no such section. There are: {', '.join(narrative_mod.SECTIONS)}.")
    return key
