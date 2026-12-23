"""Provider-neutral LLM client with structured (JSON-schema) output.

Uses whichever API key is present: Anthropic, Google Gemini or OpenAI. With no key it falls
back to a deterministic answer supplied by the caller, so the product runs without one.

Selection order:
  1. LLM_PROVIDER, if set ("anthropic" | "gemini" | "openai" | "mock")
  2. the first provider whose key is set
  3. "mock"

Environment:
  ANTHROPIC_API_KEY                + optional ANTHROPIC_MODEL (default claude-opus-4-8)
  GEMINI_API_KEY / GOOGLE_API_KEY  + optional GEMINI_MODEL (default gemini-flash-latest),
                                     GEMINI_MAX_RPM (default 10), GEMINI_MAX_RETRIES (default 4)
  OPENAI_API_KEY                   + optional OPENAI_MODEL (default gpt-4o), OPENAI_BASE_URL,
                                     OPENAI_JSON_MODE=object for gateways without strict schemas

Any OpenAI-compatible gateway or a local server (Ollama, LM Studio, vLLM) works through
OPENAI_BASE_URL. A local server is also how to keep every document on your own machine.

What this layer guarantees, whatever the provider:

* Personal identifiers are masked before text leaves the server (see ``privacy``).
* A cut-off reply is never parsed as if it were complete. It is asked for again with more room.
* A refusal, a missing package or an exhausted quota is reported, never dressed up as an answer:
  ``call_info()`` says what happened to the last call, so the screen can say it too.

Free Gemini keys allow only a few requests a minute. GEMINI_MAX_RPM spaces calls out, and a 429
that happens anyway is retried after the delay the provider asks for. The real fix is a billed key.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import os
import re
import threading
import time

from .. import privacy

_ANTHROPIC_DEFAULT = "claude-opus-4-8"   # set ANTHROPIC_MODEL to use a newer one
_GEMINI_DEFAULT = "gemini-flash-latest"  # moving alias: survives model retirements
_OPENAI_DEFAULT = "gpt-4o"
_PACKAGE = {"anthropic": "anthropic", "gemini": "google.genai", "openai": "openai"}
_KEYS = {"anthropic": ("ANTHROPIC_API_KEY",), "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"), "openai": ("OPENAI_API_KEY",)}
_MOST = 48000                            # output tokens allowed on a second attempt


class LLMError(RuntimeError):
    """The provider did not give a usable answer."""


class LLMUnavailable(LLMError):
    """No provider is configured, and the caller has no answer of its own."""


class Truncated(LLMError):
    """The reply was cut off before it finished."""


class Refused(LLMError):
    """The provider declined to answer."""


class _Pacer:
    """Spaces out calls so a burst does not trip a low requests-per-minute quota."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last = 0.0

    def wait(self, interval: float) -> None:
        if interval <= 0:
            return
        with self._lock:
            due = self._last + interval
            if (now := time.monotonic()) < due:
                time.sleep(due - now)
            self._last = time.monotonic()


_gemini_pace = _Pacer()
_RETRYABLE = ("429", "resource_exhausted", "rate limit", "quota", "503", "unavailable", "overloaded")


def _is_retryable(exc: Exception) -> bool:
    return getattr(exc, "code", None) in (429, 503) or any(m in str(exc).lower() for m in _RETRYABLE)


def _retry_after(exc: Exception) -> float | None:
    """Seconds to wait, if the provider said. The message text is stabler than the SDK's classes."""
    m = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', str(exc))
    return float(m.group(1)) if m else None


def _env(name: str, default: str = "") -> str:
    """An empty value counts as unset: docker-compose passes undeclared variables through as ""."""
    return (os.environ.get(name) or "").strip() or default


def _detect_provider() -> str:
    if forced := _env("LLM_PROVIDER").lower():
        return forced
    return next((p for p, names in _KEYS.items() if any(_env(n) for n in names)), "mock")


def _installed(package: str) -> bool:
    try:
        return importlib.util.find_spec(package) is not None
    except ModuleNotFoundError:
        return False


class LLM:
    def __init__(self, provider: str | None = None):
        self.provider = provider or _detect_provider()
        # Whether the last call was really answered by the provider. A key being set does not mean it was.
        self.last_call_degraded = False
        self.last_call_error: str | None = None

    # ------------------------------------------------------------------ public

    @property
    def problem(self) -> str:
        """Why a configured provider cannot be used, or ""."""
        if self.provider == "mock":
            return ""
        if self.provider not in _PACKAGE:
            return f"LLM_PROVIDER is set to '{self.provider}', which is not one of {', '.join(_PACKAGE)}."
        if not _installed(_PACKAGE[self.provider]):
            return f"A key for {self.provider} is set but its Python package is not installed."
        return ""

    @property
    def live(self) -> bool:
        return self.provider != "mock" and not self.problem

    def info(self) -> dict:
        out = {"provider": self.provider, "model": self._model(), "live": self.live}
        return {**out, "problem": self.problem} if self.problem else out

    def call_info(self) -> dict:
        """Like info(), but about the last call: a call that failed and fell back is not live."""
        d = self.info()
        if self.last_call_degraded:
            d = {**d, "live": False, "degradedFrom": d["provider"], "degradedReason": self.last_call_error}
        return d

    def complete(self, system: str, prompt: str, schema: dict, *, max_tokens: int = 16000,
                 effort: str = "high") -> dict:
        """A dict that satisfies ``schema``, from the live provider. Raises LLMError or the SDK's error."""
        if self.provider == "mock":
            raise LLMUnavailable("No AI key is set (ANTHROPIC_API_KEY, GEMINI_API_KEY or OPENAI_API_KEY).")
        if self.problem:
            raise LLMUnavailable(self.problem)
        call = {"anthropic": self._anthropic, "gemini": self._gemini, "openai": self._openai}[self.provider]
        text, table = privacy.mask(prompt)
        try:
            raw = call(system, text, schema, max_tokens, effort)
        except Truncated:
            if max_tokens >= _MOST:
                raise
            raw = call(system, text, schema, _MOST, effort)
        try:
            data = json.loads(raw)
        except ValueError as e:
            raise LLMError(f"The reply was not valid JSON: {e}") from None
        # Seen live from a provider without server-side schemas: the object wrapped in a one-item list
        if isinstance(data, list) and len(data) == 1 and schema.get("type") == "object":
            data = data[0]
        data = privacy.unmask(_drop_nulls(data, schema), table)
        _validate(data, schema)
        return data

    def complete_json(self, system: str, prompt: str, schema: dict, *, mock_fn=None, max_tokens: int = 16000,
                      effort: str = "high") -> dict:
        """``complete``, with a deterministic answer from ``mock_fn`` when there is no provider or the
        call fails. A failure is recorded in ``last_call_degraded`` / ``last_call_error``, never hidden."""
        self.last_call_degraded, self.last_call_error = False, None
        if self.provider == "mock" and mock_fn is not None:
            return mock_fn(system, prompt, schema)
        try:
            return self.complete(system, prompt, schema, max_tokens=max_tokens, effort=effort)
        except Exception as e:
            if mock_fn is None:
                raise
            self.last_call_degraded = True
            self.last_call_error = f"{type(e).__name__}: {e}"[:400]
            return mock_fn(system, prompt, schema)

    # --------------------------------------------------------------- providers

    def _model(self) -> str:
        return {"anthropic": _env("ANTHROPIC_MODEL", _ANTHROPIC_DEFAULT), "gemini": _env("GEMINI_MODEL", _GEMINI_DEFAULT),
                "openai": _env("OPENAI_MODEL", _OPENAI_DEFAULT)}.get(self.provider, "mock")

    def _anthropic(self, system: str, prompt: str, schema: dict, max_tokens: int, effort: str) -> str:
        import anthropic
        model = self._model()
        config: dict = {"format": {"type": "json_schema", "schema": _closed(schema)}}
        extra: dict = {}
        if not re.match(r"claude-(?:3|(?:opus|sonnet|haiku)-4-(?:[015]\b|2\d{7}))", model):     # older: neither exists
            config["effort"] = effort
            extra["thinking"] = {"type": "adaptive"}
        client = anthropic.Anthropic(max_retries=3)         # the SDK waits as long as the server asks
        for again in (True, False):
            # Thinking is paid from the same allowance as the reply, so it needs headroom
            with client.messages.stream(model=model, max_tokens=max(max_tokens, 16000), system=system,
                                        output_config=config, messages=[{"role": "user", "content": prompt}],
                                        **extra) as stream:
                reply = stream.get_final_message()
            if reply.stop_reason != "schema_enforcement_failed" or not again:
                break
        if reply.stop_reason == "refusal":
            raise Refused(f"The model declined this request ({getattr(reply, 'stop_details', None)}).")
        if reply.stop_reason == "max_tokens":
            raise Truncated(f"The reply was cut off at {max_tokens} tokens.")
        if reply.stop_reason == "schema_enforcement_failed":
            raise LLMError("The model could not produce a reply in the required form.")
        return next((b.text for b in reply.content if b.type == "text"), "")

    def _openai(self, system: str, prompt: str, schema: dict, max_tokens: int, effort: str) -> str:
        from openai import OpenAI
        base = _env("OPENAI_BASE_URL") or None              # OpenRouter, Together, Ollama, vLLM …
        client = OpenAI(base_url=base, max_retries=3)
        if _env("OPENAI_JSON_MODE").lower() == "object":
            prompt += _SCHEMA_IN_PROMPT + json.dumps(schema)
            form: dict = {"type": "json_object"}
        else:
            form = {"type": "json_schema", "json_schema": {"name": "answer", "schema": _all_required(schema), "strict": True}}
        limit = "max_tokens" if base else "max_completion_tokens"       # newer OpenAI models reject the old name
        reply = client.chat.completions.create(
            model=self._model(), response_format=form,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            **{limit: max_tokens}).choices[0]
        if getattr(reply.message, "refusal", None):
            raise Refused(f"The model declined this request ({reply.message.refusal}).")
        if reply.finish_reason == "length":
            raise Truncated(f"The reply was cut off at {max_tokens} tokens.")
        return reply.message.content or ""

    def _gemini(self, system: str, prompt: str, schema: dict, max_tokens: int, effort: str) -> str:
        from google import genai
        client = genai.Client(api_key=_env("GEMINI_API_KEY") or _env("GOOGLE_API_KEY"))
        # The schema goes in the prompt: how response_schema is typed differs between SDK versions
        prompt += _SCHEMA_IN_PROMPT + json.dumps(schema)
        # Thinking is paid from the same allowance as the reply and cannot be switched off
        ceiling = max(max_tokens, int(_env("GEMINI_MIN_OUTPUT_TOKENS", "32000")))
        config = {"system_instruction": system, "response_mime_type": "application/json", "max_output_tokens": ceiling}
        level = os.environ.get("GEMINI_THINKING_LEVEL", "low").strip()      # low|medium|high; empty omits it
        if level:
            config["thinking_config"] = {"thinking_level": level}

        def once():
            try:
                return client.models.generate_content(model=self._model(), contents=prompt, config=config)
            except Exception as e:
                # An older model that rejects thinking_level, but not a quota error: asking again
                # at once would spend a rate-limited quota twice for one answer
                if "thinking_config" in config and not _is_retryable(e):
                    config.pop("thinking_config")
                    return client.models.generate_content(model=self._model(), contents=prompt, config=config)
                raise

        rpm = float(_env("GEMINI_MAX_RPM", "10"))
        attempts = max(1, int(_env("GEMINI_MAX_RETRIES", "4")))
        for n in range(attempts):
            _gemini_pace.wait(60.0 / rpm if rpm > 0 else 0.0)
            try:
                reply = once()
                break
            except Exception as e:
                if not _is_retryable(e) or n == attempts - 1:
                    raise
                time.sleep(_retry_after(e) or (2, 5, 12, 25)[min(n, 3)])
        finish = str(getattr(reply.candidates[0], "finish_reason", "")) if reply.candidates else "no candidates"
        if finish.endswith("MAX_TOKENS"):
            raise Truncated(f"The reply was cut off at {ceiling} tokens.")
        if not reply.text:
            raise Refused(f"The model returned nothing ({finish}).")
        return reply.text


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
        raise LLMError(f"The reply does not have the required form: {e.message[:200]}") from None
