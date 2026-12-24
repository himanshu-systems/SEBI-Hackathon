"""Provider-neutral LLM client with structured (JSON-schema) output.

Uses whichever API key is present: Anthropic, Google Gemini or OpenAI. With no key the product
runs without a model: each caller has an answer of its own that needs none.

Selection order:
  1. LLM_PROVIDER, if set ("anthropic" | "gemini" | "openai" | "mock")
  2. the first provider whose key is set
  3. "mock"

Environment:
  ANTHROPIC_API_KEY                + optional ANTHROPIC_MODEL (default claude-opus-4-8)
  GEMINI_API_KEY / GOOGLE_API_KEY  + optional GEMINI_MODEL (default gemini-flash-latest),
                                     GEMINI_MAX_RPM (default 10), GEMINI_THINKING_LEVEL (default low)
  OPENAI_API_KEY                   + optional OPENAI_MODEL (default gpt-4o), OPENAI_BASE_URL,
                                     OPENAI_JSON_MODE=object for gateways without strict schemas
  LLM_TIMEOUT_S    (default 180)   how long one request may take, all attempts together
  LLM_RETRIES      (default 3)     how often a fault that passes is tried again
  LLM_AT_ONCE      (default 8)     requests that may run at the same time
  AI_CALLS_PER_DAY (default 2000)  for the whole server, so that nobody can run up a bill; 0 for no limit

Any OpenAI-compatible gateway or a local server (Ollama, LM Studio, vLLM) works through
OPENAI_BASE_URL. A local server is also how to keep every document on your own machine.

What this layer guarantees, whatever the provider:

* Personal identifiers are masked before text leaves the server (see ``privacy``).
* A cut-off reply is never parsed as if it were complete. It is asked for again with more room.
* A reply is what the schema says or it is no reply. One that is not is asked for once more.
* A provider that is slow, down or over its limit cannot take the site down with it: every request ends
  by its time limit, and only so many run at once.
* Whatever goes wrong is an ``LLMError`` whose message can be shown to the person at the screen.
  What the provider said, which can name accounts and keys, goes to the log.
"""
from __future__ import annotations

import contextlib
import copy
import importlib.util
import json
import logging
import math
import os
import random
import re
import threading
import time
from typing import NamedTuple

from .. import clock, privacy
from ..knowledge.textnorm import printable

log = logging.getLogger(__name__)
_ANTHROPIC_DEFAULT = "claude-opus-4-8"   # set ANTHROPIC_MODEL to use a newer one
_GEMINI_DEFAULT = "gemini-flash-latest"  # moving alias: survives model retirements
_OPENAI_DEFAULT = "gpt-4o"
_PACKAGE = {"anthropic": "anthropic", "gemini": "google.genai", "openai": "openai"}
_KEYS = {"anthropic": ("ANTHROPIC_API_KEY",), "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"), "openai": ("OPENAI_API_KEY",)}
_MOST = 48000                            # output tokens allowed on a second attempt
_MOST_IN = 400_000                       # characters sent at once, about 100,000 tokens of English
_WAIT_FOR_A_PLACE_S = 8


class LLMError(RuntimeError):
    """The provider did not give a usable answer. The message is written for the person at the screen."""


class LLMUnavailable(LLMError):
    """No provider is configured, and the caller has no answer of its own."""


class Truncated(LLMError):
    """The reply was cut off before it finished."""


class Refused(LLMError):
    """The provider declined to answer."""


class Unusable(LLMError):
    """The reply is not JSON, or not of the form that was asked for."""


class Busy(LLMError):
    """This server has no place or no allowance left for another request."""


class _Broke(Exception):
    """The reply stopped in the middle without saying why."""


class _Slow(TimeoutError):
    """The time limit was reached."""


def _env(name: str, default: str = "") -> str:
    """An empty value counts as unset: docker-compose passes undeclared variables through as ""."""
    return (os.environ.get(name) or "").strip() or default


def _number(name: str, default: float) -> float:
    """A setting that is a number. A slip of the pen in it must not stop the server."""
    try:
        return float(_env(name) or default)
    except ValueError:
        log.warning("%s is not a number, so %g is used", name, default)
        return default


def _detect_provider() -> str:
    if forced := _env("LLM_PROVIDER").lower():
        return forced
    return next((p for p, names in _KEYS.items() if any(_env(n) for n in names)), "mock")


def _installed(package: str) -> bool:
    try:
        return importlib.util.find_spec(package) is not None
    except ModuleNotFoundError:
        return False


# ---------------------------------------------------------------- what went wrong

class _Fault(NamedTuple):
    said: str                   # for the person at the screen
    passes: bool = False        # asking again may help


def _status(e: Exception) -> int:
    """The HTTP status. The three packages keep it in different places, and OpenAI has a word in ``code``."""
    return next((v for v in (getattr(e, "status_code", None), getattr(e, "code", None)) if isinstance(v, int)), 0)


_TOO_LONG = ("too long", "too large", "context length", "context window", "maximum context", "token count", "exceeds the maximum")


def _fault(e: Exception, provider: str, model: str) -> _Fault:
    name, status, words = type(e).__name__, _status(e), str(e).lower()
    keys, setting = " or ".join(_KEYS[provider]), f"{provider.upper()}_MODEL"
    if status == 402 or "credit balance" in words or "insufficient_quota" in words or "spend limit" in words:
        return _Fault("The AI account of this server has no credit left.")
    if status in (401, 403) or "api key" in words or "api_key" in words or "credential" in words:
        return _Fault(f"The AI service did not accept the key of this server ({keys}).")
    if status == 404:
        return _Fault(f"The AI model '{model}' is not available with this key ({setting}).")
    if status == 413 or status in (400, 422) and any(w in words for w in _TOO_LONG):
        return _Fault("This is more text than the AI model can read at once.")
    if status == 429:
        return _Fault("The AI service is getting more requests than this key allows. Try again in a minute.", True)
    if isinstance(e, TimeoutError) or "timeout" in name.lower() or status in (408, 504):
        return _Fault("The AI service did not answer in time.", not isinstance(e, _Slow))
    if status in (409, 425) or status >= 500:
        return _Fault("The AI service has a fault of its own at the moment. Try again in a few minutes.", True)
    if isinstance(e, (_Broke, ConnectionError)) or any(w in name for w in ("Connect", "Protocol", "ReadError", "WriteError", "NetworkError")):
        return _Fault("The connection to the AI service broke off.", True)
    if status:
        return _Fault(f"The AI service did not accept the request ({status}).")
    return _Fault(f"The AI service could not be asked ({name}).")


def _pause(e: Exception, n: int) -> float:
    """Seconds until the next attempt: what the provider asks for, else longer every time."""
    headers = getattr(getattr(e, "response", None), "headers", None) or {}
    with contextlib.suppress(TypeError, ValueError):
        return max(0.0, float(headers.get("retry-after")))
    if m := re.search(r"retryDelay\W+(\d+(?:\.\d+)?)s", str(e)):       # Gemini writes it into the message
        return float(m[1])
    return (1, 4, 10, 20)[min(n, 3)] * random.uniform(0.8, 1.2)


# ---------------------------------------------------------------- how much at once

class _Pacer:
    """Spaces out calls so that a burst does not trip a low requests-per-minute quota."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self, interval: float, end: float) -> None:
        if interval <= 0:
            return
        with self._lock:                                    # take the next place in the queue, then wait outside the lock
            now = time.monotonic()
            due = max(self._next, now)
            if due > end - 5:
                raise Busy("The AI key of this server allows only a few requests a minute and others are waiting. Try again in a minute.")
            self._next = due + interval
        time.sleep(due - now)


_gemini_pace = _Pacer()
_places = threading.BoundedSemaphore(max(1, int(_number("LLM_AT_ONCE", 8))))
_lock = threading.Lock()
_today = {"day": "", "calls": 0}
_last_problem: dict[str, tuple[float, str]] = {}            # provider -> when and what, until a call succeeds


@contextlib.contextmanager
def _turn():
    """A place among the requests that run at the same time. Waiting for long would use up the server's threads."""
    if not _places.acquire(timeout=_WAIT_FOR_A_PLACE_S):
        raise Busy("Many people are using the AI at this moment. Try again in a minute.")
    try:
        yield
    finally:
        _places.release()


def _count() -> None:
    most = int(_number("AI_CALLS_PER_DAY", 2000))
    with _lock:
        day = clock.today().isoformat()
        if _today["day"] != day:
            _today.update(day=day, calls=0)
        if most > 0 and _today["calls"] >= most:
            raise Busy("This server has used up its AI requests for today. Everything that needs no AI works as before.")
        _today["calls"] += 1


class LLM:
    def __init__(self, provider: str | None = None):
        self.provider = provider or _detect_provider()

    # ------------------------------------------------------------------ public

    @property
    def problem(self) -> str:
        """Why a configured provider cannot be used, or ""."""
        if self.provider == "mock":
            return ""
        if self.provider not in _PACKAGE:
            return f"LLM_PROVIDER is set to '{self.provider}', which is not one of {', '.join(_PACKAGE)}."
        if not any(_env(k) for k in _KEYS[self.provider]) and not (self.provider == "openai" and _env("OPENAI_BASE_URL")):     # a local one needs no key
            return f"LLM_PROVIDER is set to '{self.provider}' but its key is not ({' or '.join(_KEYS[self.provider])})."
        if not _installed(_PACKAGE[self.provider]):
            return f"A key for {self.provider} is set but its Python package is not installed."
        return ""

    @property
    def live(self) -> bool:
        return self.provider != "mock" and not self.problem

    def info(self) -> dict:
        """Who answers. ``lastProblem`` says that the last request failed: a key being set does not mean it works."""
        out = {"provider": self.provider, "model": self._model(), "live": self.live}
        if self.problem:
            return {**out, "problem": self.problem}
        at, said = _last_problem.get(self.provider, (0.0, ""))
        return {**out, "lastProblem": said} if said and time.time() - at < 3600 else out

    def complete(self, system: str, prompt: str, schema: dict, *, max_tokens: int = 16000, effort: str = "high") -> dict:
        """A dict that satisfies ``schema``, from the live provider. Raises nothing but LLMError."""
        if self.provider == "mock":
            raise LLMUnavailable("No AI key is set (ANTHROPIC_API_KEY, GEMINI_API_KEY or OPENAI_API_KEY).")
        if self.problem:
            raise LLMUnavailable(self.problem)
        text, table = privacy.mask(printable(prompt))
        if len(text) > _MOST_IN:
            raise LLMError(f"This is too much text for one question to the AI: {len(text):,} characters, and the limit is {_MOST_IN:,}.")
        with _turn():
            end = time.monotonic() + max(2.0, _number("LLM_TIMEOUT_S", 180))
            try:
                data = self._usable(printable(system), text, schema, max_tokens, effort, end, table)
            except LLMError as e:
                if not isinstance(e, (Busy, Refused)):
                    _last_problem[self.provider] = (time.time(), str(e))
                raise
        _last_problem.pop(self.provider, None)
        return data

    # --------------------------------------------------------------- asking

    def _usable(self, system: str, prompt: str, schema: dict, max_tokens: int, effort: str, end: float, table: dict) -> dict:
        """A reply cut off gets more room, one of the wrong form a second chance."""
        try:
            return _read(self._ask(system, prompt, schema, max_tokens, effort, end), schema, table)
        except Truncated:
            if max_tokens >= _MOST:
                raise
            max_tokens = _MOST
        except Unusable as e:
            log.warning("%s: %s Asking once more.", self.provider, e)
        return _read(self._ask(system, prompt, schema, max_tokens, effort, end), schema, table)

    def _ask(self, system: str, prompt: str, schema: dict, max_tokens: int, effort: str, end: float) -> str:
        """The text of the reply. A fault that passes is tried again while there is time."""
        call = {"anthropic": self._anthropic, "gemini": self._gemini, "openai": self._openai}[self.provider]
        tries = 1 + max(0, int(_number("LLM_RETRIES", 3)))
        for n in range(tries):
            _count()
            if self.provider == "gemini":
                rpm = _number("GEMINI_MAX_RPM", 10)
                _gemini_pace.wait(60.0 / rpm if rpm > 0 else 0.0, end)
            try:
                if end - time.monotonic() < 1:
                    raise _Slow
                return call(system, prompt, schema, max_tokens, effort, end)
            except LLMError:
                raise
            except Exception as e:
                fault, pause = _fault(e, self.provider, self._model()), _pause(e, n)
                again = fault.passes and n < tries - 1 and time.monotonic() + pause < end - 5
                log.warning("%s: %s %s %s%s", self.provider, type(e).__name__, _status(e) or "", " ".join(str(e).split())[:300],
                            f" (again in {pause:.0f} s)" if again else "")
                if not again:
                    raise LLMError(fault.said) from e
                time.sleep(pause)
        raise AssertionError("unreachable")

    def _model(self) -> str:
        return {"anthropic": _env("ANTHROPIC_MODEL", _ANTHROPIC_DEFAULT), "gemini": _env("GEMINI_MODEL", _GEMINI_DEFAULT),
                "openai": _env("OPENAI_MODEL", _OPENAI_DEFAULT)}.get(self.provider, "mock")

    # --------------------------------------------------------------- providers
    # Each makes one attempt and leaves by ``end``. A model that does not know an option says so, and is asked without it.

    def _anthropic(self, system: str, prompt: str, schema: dict, max_tokens: int, effort: str, end: float) -> str:
        import anthropic
        client = anthropic.Anthropic(max_retries=0, timeout=anthropic.Timeout(min(90.0, end - time.monotonic()), connect=10.0))
        ask: dict = {"model": self._model(), "system": system, "messages": [{"role": "user", "content": prompt}],
                     "max_tokens": max(max_tokens, 16000),      # thinking is paid from the same allowance as the reply
                     "output_config": {"format": {"type": "json_schema", "schema": _closed(schema)}, "effort": effort},
                     "thinking": {"type": "adaptive"}}
        if re.match(r"claude-(?:3|(?:opus|sonnet|haiku)-4-(?:[015]\b|2\d{7}))", ask["model"]):      # older: neither exists
            _without_thinking(ask)
        while True:
            try:
                with client.messages.stream(**ask) as stream:
                    for _ in stream:
                        if time.monotonic() > end:
                            raise _Slow
                    reply = stream.get_final_message()
                break
            except anthropic.BadRequestError as e:
                said = str(e).lower()
                if "thinking" in ask and ("thinking" in said or "effort" in said):
                    _without_thinking(ask)
                elif "output_config" in ask and any(w in said for w in ("output_config", "output format", "output_format", "structured output")):
                    ask.pop("output_config")
                    ask["messages"] = [{"role": "user", "content": prompt + _SCHEMA_IN_PROMPT + json.dumps(schema)}]
                else:
                    raise
        why = reply.stop_reason
        if why is None:
            raise _Broke("the stream ended without a stop reason")
        if why == "refusal":
            raise Refused("The AI declined to answer this.")
        if why == "max_tokens":
            raise Truncated("The AI's answer was longer than allowed and was cut off.")
        if why == "model_context_window_exceeded":
            raise LLMError("This is more text than the AI model can read at once.")
        if why not in ("end_turn", "stop_sequence"):            # schema_enforcement_failed and whatever comes
            raise Unusable(f"The AI could not give an answer in the required form ({why}).")
        return "".join(b.text for b in reply.content if b.type == "text")

    def _openai(self, system: str, prompt: str, schema: dict, max_tokens: int, effort: str, end: float) -> str:
        import openai
        base = _env("OPENAI_BASE_URL") or None              # OpenRouter, Together, Ollama, vLLM …
        client = openai.OpenAI(api_key=_env("OPENAI_API_KEY") or "none", base_url=base, max_retries=0,
                               timeout=openai.Timeout(max(1.0, end - time.monotonic()), connect=10.0))
        strict = _env("OPENAI_JSON_MODE").lower() != "object"
        limits = ["max_tokens", "max_completion_tokens"] if base else ["max_completion_tokens", "max_tokens"]   # newer models reject the old name
        while True:
            form = {"type": "json_schema", "json_schema": {"name": "answer", "schema": _all_required(schema), "strict": True}} if strict else {"type": "json_object"}
            text = prompt if strict else prompt + _SCHEMA_IN_PROMPT + json.dumps(schema)
            try:
                reply = client.chat.completions.create(model=self._model(), response_format=form, **{limits[0]: max_tokens},
                                                       messages=[{"role": "system", "content": system}, {"role": "user", "content": text}])
                break
            except (openai.BadRequestError, openai.UnprocessableEntityError) as e:
                said = str(e).lower()
                if strict and ("response_format" in said or "schema" in said):
                    strict = False
                elif len(limits) > 1 and limits[0] in said:
                    limits.pop(0)
                else:
                    raise
        if not getattr(reply, "choices", None):             # some gateways send an error with status 200
            raise _Broke(f"no choices: {getattr(reply, 'error', '')}")
        got = reply.choices[0]
        if getattr(got.message, "refusal", None) or got.finish_reason == "content_filter":
            raise Refused("The AI declined to answer this.")
        if got.finish_reason == "length":
            raise Truncated("The AI's answer was longer than allowed and was cut off.")
        return got.message.content or ""

    def _gemini(self, system: str, prompt: str, schema: dict, max_tokens: int, effort: str, end: float) -> str:
        from google import genai
        from google.genai import errors, types
        client = genai.Client(api_key=_env("GEMINI_API_KEY") or _env("GOOGLE_API_KEY"), http_options=types.HttpOptions(
            timeout=int(1000 * max(1.0, end - time.monotonic())), retry_options=types.HttpRetryOptions(attempts=1)))
        config: dict = {"system_instruction": system, "response_mime_type": "application/json",
                        # Thinking is paid from the same allowance as the reply and cannot be switched off
                        "max_output_tokens": max(max_tokens, int(_number("GEMINI_MIN_OUTPUT_TOKENS", 32000)))}
        level = os.environ.get("GEMINI_THINKING_LEVEL", "low").strip()      # low|medium|high; empty omits it
        if level:
            config["thinking_config"] = {"thinking_level": level}
        while True:
            try:
                # The schema goes in the prompt: how response_schema is typed differs between SDK versions
                reply = client.models.generate_content(model=self._model(), contents=prompt + _SCHEMA_IN_PROMPT + json.dumps(schema), config=config)
                break
            except errors.ClientError as e:
                if "thinking_config" not in config or _status(e) != 400 or "think" not in str(e).lower():
                    raise
                config.pop("thinking_config")               # an older model
        if not reply.candidates:
            why = getattr(getattr(reply, "prompt_feedback", None), "block_reason", None)
            if why:
                raise Refused("The AI declined to answer this.")
            raise _Broke("no candidates")
        why = reply.candidates[0].finish_reason
        why = getattr(why, "name", str(why or ""))
        if why == "MAX_TOKENS":
            raise Truncated("The AI's answer was longer than allowed and was cut off.")
        if why in ("SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "MODEL_ARMOR"):
            raise Refused("The AI declined to answer this.")
        return reply.text or ""


def _without_thinking(ask: dict) -> None:
    ask.pop("thinking", None)
    ask.get("output_config", {}).pop("effort", None)


# ---------------------------------------------------------------- the reply

_DECODER = json.JSONDecoder(strict=False)                   # models put real line breaks inside a text


def _read(raw: str, schema: dict, table: dict) -> dict:
    """The reply as data of the required form. Local models think aloud first or wrap the JSON in a code fence;
    what comes after it is ignored."""
    text = re.sub(r"<think>.*?(?:</think>|\Z)", "", raw or "", flags=re.S)
    at = min((i for i in (text.find("{"), text.find("[")) if i >= 0), default=-1)
    if at < 0:
        raise Unusable("The AI's reply was empty." if not text.strip() else "The AI's reply was not in the required form (no JSON).")
    try:
        data, _ = _DECODER.raw_decode(text, at)
    except (ValueError, RecursionError):
        raise Unusable("The AI's reply was not in the required form (broken JSON).") from None
    # Seen live from a provider without server-side schemas: the object wrapped in a one-item list
    if isinstance(data, list) and len(data) == 1 and schema.get("type") == "object":
        data = data[0]
    data = privacy.unmask(_drop_nulls(_clean(data), schema), table)
    _validate(data, schema)
    return data


def _clean(value):
    """No character that a Word file, a database or a JSON reply cannot hold, and no number that is none."""
    if isinstance(value, str):
        return printable(value)
    if isinstance(value, float) and not math.isfinite(value):
        raise Unusable("The AI's reply was not in the required form (a number that is none).")
    if isinstance(value, list):
        return [_clean(v) for v in value]
    if isinstance(value, dict):
        return {printable(k): _clean(v) for k, v in value.items()}
    return value


# ---------------------------------------------------------------- schemas

_SCHEMA_IN_PROMPT = "\n\nReturn ONLY valid JSON matching this JSON Schema:\n"


def _walk(node, fn) -> None:
    if isinstance(node, dict):
        fn(node)
        for v in list(node.values()):
            _walk(v, fn)
    elif isinstance(node, list):
        for v in node:
            _walk(v, fn)


def _typed(node: dict) -> None:
    """An enum with no type is legal JSON Schema, but strict modes want the type spelled out."""
    if "enum" in node and "type" not in node:
        kinds = sorted({"null" if v is None else "boolean" if isinstance(v, bool) else "string" if isinstance(v, str)
                        else "number" for v in node["enum"]})
        node["type"] = kinds[0] if len(kinds) == 1 else kinds


def _closed(schema: dict) -> dict:
    s = copy.deepcopy(schema)

    def fix(node: dict) -> None:
        _typed(node)
        if node.get("type") == "object":
            node.setdefault("additionalProperties", False)
    _walk(s, fix)
    return s


def _all_required(schema: dict) -> dict:
    """OpenAI's strict mode wants every property listed as required, so an optional one becomes nullable.
    Without this every schema here with an optional field is rejected outright."""
    s = _closed(schema)

    def fix(node: dict) -> None:
        props = node.get("properties")
        if node.get("type") != "object" or not isinstance(props, dict):
            return
        for name in set(props) - set(node.get("required", [])):
            p = props[name]
            kind = p.get("type")
            kinds = kind if isinstance(kind, list) else [kind] if kind else []
            if kinds and "null" not in kinds:
                p["type"] = [*kinds, "null"]
                if "enum" in p and None not in p["enum"]:
                    p["enum"] = [*p["enum"], None]
        node["required"] = list(props)
    _walk(s, fix)
    return s


def _drop_nulls(value, schema: dict):
    """An optional field sent as null means it was not found. Leave it out, unless the schema allows null."""
    if isinstance(value, dict):
        props, need, out = schema.get("properties", {}), set(schema.get("required", [])), {}
        for k, v in value.items():
            p = props.get(k, {})
            kinds = p.get("type")
            nullable = None in p.get("enum", ()) or kinds == "null" or (isinstance(kinds, list) and "null" in kinds)
            if v is None and k not in need and not nullable:
                continue
            out[k] = _drop_nulls(v, p)
        return out
    if isinstance(value, list):
        return [_drop_nulls(v, schema.get("items", {})) for v in value]
    return value


def _validate(data, schema: dict) -> None:
    import jsonschema
    try:
        jsonschema.validate(data, schema)
    except jsonschema.ValidationError as e:
        log.warning("the reply does not fit: %s", e.message[:200])
        raise Unusable("The AI's reply was not in the required form.") from None
