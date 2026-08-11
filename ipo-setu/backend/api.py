"""IPO Setu API — thin FastAPI wrapper over the generator + validation engine.

Run:  uvicorn api:app --reload --port 8000
The Next.js frontend consumes these endpoints; they are also directly demo-able via /docs.
"""
from __future__ import annotations

import os
import json
import os
import re
import tempfile
import logging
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

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response
from starlette.requests import Request

from ipo_setu.model import Issuer, SCHEMA_PATH, fmt_date_long
from ipo_setu.docgen.dap import build_dap
from ipo_setu.docgen.prospectus import build_prospectus
from ipo_setu.docgen import preview as preview_mod
from ipo_setu import assets as assets_mod
from ipo_setu import sectors as sectors_mod
from ipo_setu import cache
from ipo_setu.validation.engine import run_all, summary
from ipo_setu.validation import report
from ipo_setu.ai.llm import LLM, LLMUnavailable
from ipo_setu.ai import extract as extract_mod
from ipo_setu.ai import narrative as narrative_mod
from ipo_setu.review import workspace as review_ws
from ipo_setu import evidence as evidence_mod
from ipo_setu import worklist as worklist_mod

app = FastAPI(title="IPO Setu API", version="0.1.0",
              description="SME IPO offer-document generation and compliance validation")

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
)

logger = logging.getLogger("ipo_setu")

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


def _issuer(payload: dict) -> Issuer:
    try:
        iss = Issuer(payload)
        # schema validation on demand (loud, structured errors)
        import jsonschema
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        jsonschema.validate(payload, schema)
        return iss
    except jsonschema.ValidationError as e:
        raise HTTPException(422, detail={"schemaError": e.message, "path": list(e.absolute_path)})
    except KeyError as e:
        raise HTTPException(422, detail={"schemaError": f"missing key {e}"})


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
    return report.to_html(findings, iss.identity["legalName"], draft)


@app.post("/api/generate/dap")
def generate_dap(payload: dict, ai: bool = False):
    """Generate the Draft Abridged Prospectus. Pass ?ai=true to draft the Business
    Overview and Risk Factors sections with the numeric-audit-guarded AI narrative."""
    iss = _issuer(payload)
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "dap.docx"
        build_dap(iss, str(out), use_ai_narrative=ai)
        data = out.read_bytes()
    name = iss.identity["legalName"].replace(" ", "-")
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{name}-DAP.docx"'})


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
def preview_prospectus(payload: dict, ai: bool = False):
    """The prospectus as structured blocks, for on-screen reading.

    This runs the same chapter functions as /api/generate/prospectus against a
    recording sink instead of a .docx writer, so the preview cannot drift from the
    file you download. tests/preview_matches_docx.py asserts the two agree string
    for string, in document order. Body = full issuer JSON."""
    iss = _issuer(payload)
    return preview_mod.render(iss, use_ai_narrative=ai)


@app.post("/api/preview/dap")
def preview_dap(payload: dict, ai: bool = False):
    """The Draft Abridged Prospectus as structured blocks, for on-screen reading.

    Same guarantee as /api/preview/prospectus: runs the real dap.build_dap against a
    recording sink, so this cannot drift from the file /api/generate/dap returns.
    tests/preview_matches_dap_docx.py asserts the two agree string for string.
    """
    iss = _issuer(payload)
    return preview_mod.render_dap(iss, use_ai_narrative=ai)


@app.post("/api/generate/prospectus")
def generate_prospectus(payload: dict, ai: bool = False):
    """Generate the full Draft (Red Herring) Prospectus — SEBI ICDR Schedule VI, all
    ten sections / ~33 chapters, with computed Basis-for-Price and MD&A. Pass ?ai=true
    to draft the Risk Factors and Our Business chapters with the numeric-audit-guarded
    AI narrative engine. Body = full issuer JSON."""
    iss = _issuer(payload)
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "prospectus.docx"
        build_prospectus(iss, str(out), use_ai_narrative=ai)
        data = out.read_bytes()
    name = iss.identity["legalName"].replace(" ", "-")
    suffix = "DRHP" if iss.is_book_built else "Draft-Prospectus"
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{name}-{suffix}.docx"'})


# ---------------------------------------------------------------- AI (any provider)

@app.get("/api/ai/status")
def ai_status():
    """Which LLM provider is active (anthropic / gemini / openai / mock)."""
    return LLM().info()


def _extractor_text(payload: dict, what: str) -> str:
    """Resolve text from either pasted `text` or an uploaded `pdfBase64`."""
    from ipo_setu.ai import pdf as pdf_mod
    try:
        text = pdf_mod.text_from_payload(payload)
    except Exception as e:  # malformed base64 / unreadable PDF
        raise HTTPException(422, detail=f"Could not read the uploaded PDF: {e}")
    if not (text or "").strip():
        raise HTTPException(422, detail=f"Provide `text` or a `pdfBase64` upload ({what}). "
                                        "If you uploaded a scanned PDF, it has no text layer to extract.")
    return text


@app.get("/api/extract/kinds")
def extract_kinds():
    """What a promoter can upload, and which model group each populates."""
    return {"kinds": [{"kind": k, "group": v["group"], "label": v["label"],
                       "evidenceId": v["evidenceId"]}
                      for k, v in extract_mod.EXTRACTORS.items()]}


@app.post("/api/extract/{kind}")
def extract_any(kind: str, payload: dict):
    """Body: {text} or {pdfBase64}. Dispatches to the named extractor and returns the model
    fragment, its provenance and rule-based checks. Deterministic mock when no key is set."""
    spec = extract_mod.EXTRACTORS.get(kind)
    if spec is None:
        raise HTTPException(404, detail=f"Unknown extractor '{kind}'. "
                                        f"Available: {', '.join(extract_mod.EXTRACTORS)}.")
    text = _extractor_text(payload, spec["label"])
    try:
        return {"kind": kind, "group": spec["group"], **spec["fn"](text)}
    except LLMUnavailable as e:
        raise HTTPException(503, detail=str(e))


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
    # empty so the wizard has something to write into.
    return {
        "identity": {"legalName": "", "registeredOffice": {}, "complianceOfficer": {},
                     "priorEntityType": "none"},
        "offer": {"platform": "BSE_SME", "mechanism": "BOOK_BUILT", "faceValue": 10,
                  "components": {"freshIssue": {}, "offerForSale": []},
                  "documentDates": {}},
        "business": {"overview": "", "verticals": [], "strengths": [], "strategies": []},
        "financials": {"basis": "standalone", "periods": []},
        "capitalStructure": {"holders": []},
        "people": {"directors": [], "kmp": []},
        "objects": {"items": []},
        "legal": {"regulatoryDeclarations": {}},
        "evidence": {"certificates": [], "consents": [], "agreements": [], "documents": []},
        "meta": {"modelVersion": "1", "fieldProvenance": {}},
    }


@app.post("/api/extract/financials")
def extract_financials(payload: dict):
    """Body: {text} or {pdfBase64}. Returns structured periods + provenance + rule-based
    tie checks. Uses whichever provider key is set; deterministic mock otherwise."""
    text = _extractor_text(payload, "pasted statement or uploaded financials PDF")
    try:
        return extract_mod.extract_financials(text)
    except LLMUnavailable as e:
        raise HTTPException(503, detail=str(e))


@app.post("/api/extract/identity")
def extract_identity(payload: dict):
    """Body: {text} or {pdfBase64} (MOA / Certificate of Incorporation). Returns identity
    fields + provenance."""
    text = _extractor_text(payload, "MOA / Certificate of Incorporation")
    try:
        return extract_mod.extract_identity(text)
    except LLMUnavailable as e:
        raise HTTPException(503, detail=str(e))


# ------------------------------------------------ AI narrative + numeric audit

@app.post("/api/narrative/draft")
def narrative_draft(payload: dict, adversarial: bool = False):
    """Draft the Business Overview + Risk Factors from the Issuer Data Model.

    Every figure in the prose is rendered from a fact token and carries provenance
    (source field path); a deterministic numeric audit flags any figure that does not
    trace to the data model. Pass ?adversarial=true to plant hallucinated numbers and
    watch the audit catch them. Body = full issuer JSON (e.g. from /api/demo)."""
    iss = _issuer(payload)
    return narrative_mod.draft(iss, adversarial=adversarial)


@app.post("/api/narrative/business")
def narrative_business(payload: dict, adversarial: bool = False):
    iss = _issuer(payload)
    return narrative_mod.draft_business_overview(iss, adversarial=adversarial)


@app.post("/api/narrative/risks")
def narrative_risks(payload: dict, adversarial: bool = False):
    iss = _issuer(payload)
    return narrative_mod.draft_risk_factors(iss, adversarial=adversarial)


# ------------------------------------------------ merchant-banker reviewer workspace

def _with_gate(session: dict) -> dict:
    return {**session, "gate": review_ws.gate(session)}


@app.post("/api/review/init")
def review_init(payload: dict, reset: bool = False):
    """Create (or refresh) a reviewer session from an issuer. Body = full issuer JSON.
    Seeds the offer-document chapters, the ICDR Schedule V due-diligence checklist and a
    live validation snapshot. Pass ?reset=true to start a fresh review."""
    iss = _issuer(payload)
    return _with_gate(review_ws.store().init(iss, reset=reset))


@app.get("/api/review/{sid}")
def review_get(sid: str):
    session = review_ws.store().get(sid)
    if session is None:
        raise HTTPException(404, detail=f"No review session {sid!r}. POST the issuer to /api/review/init first.")
    return _with_gate(session)


@app.post("/api/review/{sid}/section/{section_id}")
def review_section(sid: str, section_id: str, payload: dict | None = None):
    """Body: {status?: pending|in_review|approved|flagged, comment?: str, actor?: str}."""
    body = payload or {}
    try:
        session = review_ws.store().update_section(
            sid, section_id, status=body.get("status"), comment=body.get("comment"),
            actor=body.get("actor", "reviewer"))
    except KeyError as e:
        raise HTTPException(404, detail=f"Not found: {e}")
    except ValueError as e:
        raise HTTPException(422, detail=str(e))
    return _with_gate(session)


@app.post("/api/review/{sid}/checklist/{item_id}")
def review_checklist(sid: str, item_id: str, payload: dict | None = None):
    """Body: {checked: bool, actor?: str}."""
    body = payload or {}
    try:
        session = review_ws.store().toggle_checklist(
            sid, item_id, bool(body.get("checked")), actor=body.get("actor", "reviewer"))
    except KeyError as e:
        raise HTTPException(404, detail=f"Not found: {e}")
    return _with_gate(session)


@app.post("/api/review/{sid}/certify")
def review_certify(sid: str, payload: dict | None = None):
    """Record the merchant banker's due-diligence certification. Blocked unless every
    section is approved, every checklist item is ticked and there are no RED findings."""
    body = payload or {}
    try:
        session = review_ws.store().certify(sid, actor=body.get("actor", "reviewer"))
    except KeyError as e:
        raise HTTPException(404, detail=f"Not found: {e}")
    except ValueError as e:
        raise HTTPException(409, detail=str(e))
    return _with_gate(session)
