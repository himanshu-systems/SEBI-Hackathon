"""What every route shares: the library, the workspace key, a checked issuer, limits and downloads."""
from __future__ import annotations

import collections
import contextlib
import functools
import ipaddress
import json
import logging
import os
import re
import threading
import time
import unicodedata
from urllib.parse import quote as url_quote

import jsonschema
from fastapi import Depends, Header, HTTPException, Request
from fastapi.responses import Response
from pydantic_core import core_schema

from ..ai.llm import LLM
from ..knowledge.facts import say
from ..knowledge.jobs import Worker
from ..knowledge.store import NotFound, Store
from ..knowledge.textnorm import printable
from ..machine import once
from ..model import SCHEMA_PATH, Issuer

log = logging.getLogger("ipo_setu")
MB = 1024 * 1024
MAX_UPLOAD = int(float(os.environ.get("MAX_UPLOAD_MB") or 500) * MB)          # one file
MAX_WORKSPACE = int(float(os.environ.get("MAX_WORKSPACE_MB") or 3000) * MB)   # everything one company keeps here
MAX_JSON = int(float(os.environ.get("MAX_JSON_MB") or 60) * MB)               # an issuer with its photographs
KEEP_DAYS = float(os.environ.get("KEEP_DAYS") or 365)                         # erase a workspace nobody has opened for this long; 0 never
AI_PER_MINUTE = int(os.environ.get("AI_CALLS_PER_MINUTE") or 20)              # one company; three times that from one address
# Behind a proxy every visitor comes from the proxy's address, and the proxy says in a header who it is. A visitor can send
# that header too, so it is believed only where the proxy is known to replace it: on Railway's edge, or where named here.
CLIENT_HEADER = os.environ.get("CLIENT_IP_HEADER") or ("X-Real-IP" if os.environ.get("RAILWAY_ENVIRONMENT_ID") else "")


class Text(str):
    """Typed or pasted by a person: without characters that nobody can see and no file can hold. (A type of its own:
    of an ``Annotated`` parameter the web framework keeps only the plain type.)"""

    @classmethod
    def __get_pydantic_core_schema__(cls, source, handler):
        return core_schema.no_info_after_validator_function(printable, core_schema.str_schema())



# ------------------------------------------------------------------ the library

@once
def library() -> Store:
    return Store()


@once
def worker() -> Worker:
    return Worker(library(), separate=True)


def workspace(x_workspace: str = Header("", description="The key POST /api/workspace returned")) -> str:
    try:
        return library().workspace(x_workspace)
    except NotFound as e:
        raise HTTPException(401, detail=str(e))


def maybe_workspace(x_workspace: str = Header("")) -> str:
    return workspace(x_workspace) if x_workspace else ""


def start() -> None:
    """Finish what a previous run left half-read, warm the search up, and tidy once a day.
    All of it in the background: the server answers its health check straight away."""
    from ..knowledge import embedder
    from ..knowledge.law import library as law
    from ..policy import watch

    closing = threading.Event()

    def run() -> None:
        try:
            embedder.get()
            law().search("lock-in of promoters", k=1)
            if closing.is_set():
                return
            worker().start()
            if closing.is_set():                        # the server stopped just now
                worker().stop()
        except Exception:
            log.exception("warming up failed")
        while not closing.is_set():
            tidy()
            try:
                watch.every_day()
            except Exception:
                log.exception("checking SEBI's site failed")
            closing.wait(6 * 3600)
    thread = threading.Thread(target=run, name="housekeeping", daemon=True)
    _housekeeping[:] = [(thread, closing)]
    thread.start()


_housekeeping: list[tuple[threading.Thread, threading.Event]] = []


def stop(seconds: float = 5) -> None:
    for thread, closing in _housekeeping:
        closing.set()
        thread.join(seconds)
    if worker.made:
        worker().stop(seconds)


def tidy() -> None:
    try:
        if KEEP_DAYS:
            gone = library().expire(KEEP_DAYS)
            if gone:
                log.info("erased %d workspaces unused for %g days", gone, KEEP_DAYS)
        library().sweep()
        for part in incoming().iterdir():               # uploads somebody gave up on
            if time.time() - part.stat().st_mtime > 86400:
                part.unlink(missing_ok=True)
    except Exception:
        log.exception("tidying failed")


def incoming():
    where = library().where / "incoming"
    where.mkdir(exist_ok=True)
    return where


# ------------------------------------------------------------------ the issuer

@functools.lru_cache(maxsize=1)
def _validator():
    schema = json.loads(SCHEMA_PATH.read_text("utf-8"))
    return jsonschema.validators.validator_for(schema)(schema, format_checker=jsonschema.FormatChecker(["date"]))


# A whole prospectus of 500 pages has about 1.2 million characters.
MOST_TEXT, MOST_VALUES = 4_000_000, 200_000


def _sound(value, path: tuple = (), read: list | None = None):
    """The posted data without characters that no document can hold: text copied from Word or a PDF brings them along.
    A number that is none, or one no company can have, is refused here rather than in the middle of a calculation, and
    so is more text than an offer document has."""
    read = read or [0, 0]
    read[0] += 1
    if isinstance(value, str) and not value.startswith("data:"):
        read[1] += len(value)
        value = printable(value)
    if read[0] > MOST_VALUES or read[1] > MOST_TEXT:
        raise HTTPException(413, detail={"schemaError": "This is more text than an offer document can have.", "path": list(path)})
    if isinstance(value, (int, float)) and not abs(value) < 1e18:          # also false for NaN
        raise HTTPException(422, detail={"schemaError": "This number cannot be right.", "path": list(path)})
    if isinstance(value, dict):
        return {k: _sound(v, (*path, k), read) for k, v in value.items()}
    if isinstance(value, list):
        return [_sound(v, (*path, i), read) for i, v in enumerate(value)]
    return value


_TYPES = {"number": "a number", "integer": "a whole number", "string": "text", "boolean": "yes or no", "array": "a list", "object": "a group of fields"}
_FORMS = {"cin": "A CIN has 21 characters, such as U18209HR2018PLC073551."}


def _complaint(e: jsonschema.ValidationError) -> str:
    """What the schema objects to, as a sentence for the person who filled in the field."""
    v, want = e.instance, e.validator_value
    got = f"“{str(v)[:60]}”" if isinstance(v, (str, int, float)) else {list: "a list", dict: "a group of fields"}.get(type(v), "nothing")
    named = e.message.split("'")[1] if "'" in e.message else ""
    if e.validator == "pattern":
        return f"{got} does not have the right form. {_FORMS.get(str(e.absolute_path[-1]) if e.absolute_path else '', '')}".strip()
    if e.validator == "format":
        return f"{got} is not a date such as 2025-03-31."
    if e.validator == "type":
        return f"This needs {' or '.join(_TYPES.get(t, t) for t in ([want] if isinstance(want, str) else want) if t != 'null')}, not {got}."
    if e.validator in ("enum", "const"):
        return f"{got} is not one of the choices: {', '.join(str(x) for x in (want if isinstance(want, list) else [want]) if x is not None)}."
    if e.validator == "required":
        return f"This has no {say(named)} yet."
    if e.validator == "additionalProperties":
        return f"There is no field called “{named}”."
    limits = {"minimum": "at least", "exclusiveMinimum": "more than", "maximum": "at most", "exclusiveMaximum": "less than"}
    if e.validator in limits:
        return f"This must be {limits[e.validator]} {want}, not {got}."
    many = {"minItems": ("at least", "entries"), "maxItems": ("at most", "entries"), "minLength": ("at least", "characters"), "maxLength": ("at most", "characters")}
    if e.validator in many:
        return f"This can have {many[e.validator][0]} {want} {many[e.validator][1]} and has {len(v)}."
    return e.message[:500]


def _objections(payload: dict) -> list[jsonschema.ValidationError]:
    """What the schema objects to, once the fields that hold nothing are taken out. A form that was emptied sends null or ""
    where a number belongs, and that is a value nobody has given yet, not a wrong one."""
    while True:
        errors = list(_validator().iter_errors(payload))
        empty = {tuple(e.absolute_path) for e in errors if e.instance is None or e.instance == ""}
        taken = False
        for *way, last in filter(None, empty):
            at = functools.reduce(lambda x, k: x[k], way, payload)
            if isinstance(at, dict) and last in at:
                del at[last]
                taken = True
        if not taken:
            return errors


def issuer(payload: dict) -> Issuer:
    """The posted data model, checked against the schema, with a clear message when it does not fit."""
    payload = _sound(payload)
    error = jsonschema.exceptions.best_match(_objections(payload))
    if error is not None:
        raise HTTPException(422, detail={"schemaError": _complaint(error), "path": list(error.absolute_path)})
    try:
        return Issuer(payload)
    except KeyError as e:
        raise HTTPException(422, detail={"schemaError": f"missing key {e}"})


# ------------------------------------------------------------------ limits

_calls: dict[str, collections.deque] = {}
_calls_lock = threading.Lock()


def address(request: Request) -> str:
    said = (CLIENT_HEADER and request.headers.get(CLIENT_HEADER)) or (request.client.host if request.client else "")
    try:
        ip = ipaddress.ip_address(said.strip())
    except ValueError:
        return said.strip()[:60]
    if ip.version == 6 and not ip.ipv4_mapped:          # one household has a whole /64 to choose from
        return str(ipaddress.ip_network((ip, 64), strict=False).network_address)
    return str(ip.ipv4_mapped if ip.version == 6 else ip)


def ai_limit(request: Request) -> None:
    """Requests that reach a paid AI service are counted, so that one visitor cannot spend the whole budget: by company, and
    by address too, because anybody can open another workspace. A key that opens nothing is no name to count under."""
    if not LLM().live:
        return
    counted = [(f"from {address(request)}", 3 * AI_PER_MINUTE)]
    if key := request.headers.get("x-workspace"):
        with contextlib.suppress(NotFound):
            counted.append((library().workspace(key), AI_PER_MINUTE))
    if len(counted) == 1:
        counted = [(counted[0][0], AI_PER_MINUTE)]
    now = time.monotonic()
    with _calls_lock:
        if len(_calls) > 10_000:
            for who in [w for w, times in _calls.items() if not times or now - times[-1] > 60]:
                del _calls[who]
        for who, most in counted:
            times = _calls.setdefault(who, collections.deque())
            while times and now - times[0] > 60:
                times.popleft()
            if len(times) >= most:
                raise HTTPException(429, detail=f"That is more than {most} AI requests in a minute. Try again shortly.",
                                    headers={"Retry-After": str(int(61 - (now - times[0])))})
        for who, _ in counted:
            _calls[who].append(now)


class BodyLimit:
    """Refuse an oversized request while it arrives, not after it has filled the memory."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in ("POST", "PUT", "PATCH"):
            return await self.app(scope, receive, send)
        top = MAX_UPLOAD if scope["path"].startswith(("/api/uploads", "/api/documents")) else MAX_JSON
        length = dict(scope["headers"]).get(b"content-length", b"0")
        if length.isdigit() and int(length) > top:
            return await self.app(scope, self._refuse(top), send)
        got = 0

        async def counted():
            nonlocal got
            message = await receive()
            got += len(message.get("body", b""))
            if got > top:
                raise HTTPException(413, detail=f"That is larger than the {top // MB} MB this accepts.")
            return message
        await self.app(scope, counted, send)

    @staticmethod
    def _refuse(top: int):
        async def receive():
            raise HTTPException(413, detail=f"That is larger than the {top // MB} MB this accepts.")
        return receive


# ------------------------------------------------------------------ downloads

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def attachment(name: str) -> dict[str, str]:
    """Headers for a download. A header holds only Latin letters, so a Hindi name travels encoded."""
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", name).strip(" .-")[:150] or "document"
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().strip(" .-_") or "document"
    return {"Content-Disposition": f"attachment; filename=\"{plain}\"; filename*=UTF-8''{url_quote(name)}",
            "X-Content-Type-Options": "nosniff", "Access-Control-Expose-Headers": "Content-Disposition"}


def download(data: bytes, name: str, media_type: str = DOCX) -> Response:
    return Response(data, media_type=media_type, headers=attachment(name))


Workspace = Depends(workspace)
MaybeWorkspace = Depends(maybe_workspace)
AiLimit = Depends(ai_limit)
