"""Provider-agnostic LLM client with structured (JSON-schema) output.

Works with whichever API key is present — Anthropic, Google Gemini, or OpenAI —
and degrades to a deterministic mock when none is configured, so the pipeline and
demo run without a key. Provider SDKs are imported lazily inside each branch, so
this module imports cleanly even when only one (or none) is installed.

Selection order:
  1. LLM_PROVIDER env var, if set ("anthropic" | "gemini" | "openai" | "mock")
  2. First provider whose API key is present in the environment
  3. "mock"

Env vars read:
  ANTHROPIC_API_KEY            + optional ANTHROPIC_MODEL   (default claude-opus-4-8)
  GEMINI_API_KEY / GOOGLE_API_KEY + optional GEMINI_MODEL   (default gemini-flash-latest)
                             + optional GEMINI_MAX_RPM       (default 10 — proactive pacing,
                               see below) + GEMINI_MAX_RETRIES (default 4)
  OPENAI_API_KEY              + optional OPENAI_MODEL       (default gpt-4o)
                             + optional OPENAI_BASE_URL

Use ANY model: the "openai" provider speaks the OpenAI-compatible API, so pointing
OPENAI_BASE_URL at any compatible gateway lets you run essentially any model without
new code — e.g. OpenRouter (https://openrouter.ai/api/v1), Together, Groq, Fireworks,
or a local server (Ollama http://localhost:11434/v1, LM Studio, vLLM). Set
OPENAI_MODEL to that gateway's model id and OPENAI_API_KEY to its key. If the model
does not support strict json_schema output, set OPENAI_JSON_MODE=object to fall back
to json_object mode with the schema embedded in the prompt.

Gemini free-tier keys (no Cloud Billing account linked) are commonly capped at
single-digit requests per minute and can exhaust their daily quota in a couple of
calls. Two things happen when that quota is hit, both handled here rather than in
callers: GEMINI_MAX_RPM proactively spaces calls out so a burst (several extractors
plus a narrative draft in quick succession) does not itself trigger the 429, and a
429/RESOURCE_EXHAUSTED/503 that happens anyway is retried with backoff (honouring the
provider's own retryDelay when it sends one) before this falls through to the
mock/degraded path. Neither substitutes for the real fix, which is upgrading the key's
project to Tier 1 in Google AI Studio (Settings → API keys → link a Cloud Billing
account — no minimum spend, takes effect immediately, and raises RPM/RPD/TPM roughly
an order of magnitude) and/or pointing GEMINI_MODEL at a Flash-Lite model, which is
both the cheapest per-token and the highest-quota tier Gemini offers.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time

_ANTHROPIC_DEFAULT = "claude-opus-4-8"   # per claude-api skill; set ANTHROPIC_MODEL=claude-fable-5 for max reasoning
_GEMINI_DEFAULT = "gemini-flash-latest"  # moving alias: survives model retirements. Pin
                                        # GEMINI_MODEL=gemini-3.6-flash for reproducible output.
_OPENAI_DEFAULT = "gpt-4o"


class LLMUnavailable(RuntimeError):
    """Raised by the mock provider when a real completion is required but no key is set."""


class _CallPacer:
    """Proactively spaces out calls to one provider so a burst from this process (several
    extractors plus a narrative draft, fired within a few seconds of each other) does not
    itself trip a low requests-per-minute quota. Blocking sleep is fine here: FastAPI runs
    sync route handlers in a thread pool, so one request pausing does not stall the others."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last = 0.0

    def wait(self, min_interval: float) -> None:
        if min_interval <= 0:
            return
        with self._lock:
            now = time.monotonic()
            due = self._last + min_interval
            if now < due:
                time.sleep(due - now)
                now = due
            self._last = now


_gemini_pace = _CallPacer()

_RETRYABLE_MARKERS = ("429", "resource_exhausted", "rate limit", "quota",
                      "503", "unavailable", "overloaded")


def _is_retryable(exc: Exception) -> bool:
    code = getattr(exc, "code", None)
    if isinstance(code, int) and code in (429, 503):
        return True
    text = str(exc).lower()
    return any(m in text for m in _RETRYABLE_MARKERS)


def _retry_after(exc: Exception) -> float | None:
    """Seconds to wait before retrying, if the provider told us. Gemini's 429 body
    commonly carries a RetryInfo with a retryDelay; honour it instead of guessing —
    the SDK's exception classes vary by version, but the message text does not."""
    m = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', str(exc))
    return float(m.group(1)) if m else None


def _env(name: str, default: str) -> str:
    """os.environ.get, but an empty/whitespace value counts as unset. docker-compose
    passes every declared variable through as "" when it is absent from the shell/.env,
    which would otherwise shadow these defaults with an empty model name."""
    return (os.environ.get(name) or "").strip() or default


def _detect_provider() -> str:
    forced = os.environ.get("LLM_PROVIDER", "").strip().lower()
    if forced:
        return forced
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        return "gemini"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    return "mock"


class LLM:
    """Thin unified client. `complete_json` is the only method the app needs."""

    def __init__(self, provider: str | None = None):
        self.provider = provider or _detect_provider()
        # Set by complete_json on a fallback so callers can tell "answered live" from
        # "provider failed and this is deterministic mock output" — info()'s `live` only
        # reports whether a key is configured, not whether the last call actually used it.
        self.last_call_degraded = False
        self.last_call_error: str | None = None

    # ------------------------------------------------------------------ public
    def info(self) -> dict:
        return {"provider": self.provider, "model": self._model(), "live": self.provider != "mock"}

    def call_info(self) -> dict:
        """Like info(), but reflects whether the MOST RECENT complete_json call actually
        reached the live provider. info()['live'] only means a key is configured — a call
        that fell back after a quota/network failure still has a live key configured, but
        did not run live. Every provenance block callers hand back to the UI ("extracted
        by...") should use this, not info(), or a degraded call reports as a successful
        one."""
        d = self.info()
        if self.last_call_degraded:
            d = {**d, "live": False, "degradedFrom": d["provider"], "degradedReason": self.last_call_error}
        return d

    def complete_json(self, system: str, prompt: str, schema: dict,
                      *, mock_fn=None, max_tokens: int = 8000) -> dict:
        """Return a dict validated against `schema`. Routes to the active provider.
        `mock_fn(system, prompt, schema) -> dict` supplies deterministic output when
        no provider key is set (keeps the demo runnable), and also when a configured
        provider call fails (network error, rate limit, quota) — that fallback is
        recorded on `last_call_degraded` / `last_call_error` rather than hidden."""
        self.last_call_degraded = False
        self.last_call_error = None
        fn = {
            "anthropic": self._anthropic_json,
            "gemini": self._gemini_json,
            "openai": self._openai_json,
        }.get(self.provider)
        if fn is None:  # mock
            if mock_fn is not None:
                return mock_fn(system, prompt, schema)
            raise LLMUnavailable(
                "No LLM provider key set (ANTHROPIC_API_KEY / GEMINI_API_KEY / OPENAI_API_KEY) "
                "and no mock provided. Set a key or pass mock_fn.")
        try:
            data = fn(system, prompt, schema, max_tokens)
        except Exception as e:
            if mock_fn is not None:
                self.last_call_degraded = True
                self.last_call_error = f"{type(e).__name__}: {e}"
                return mock_fn(system, prompt, schema)
            raise
        # A response that fails schema validation is a prompt/schema mismatch, not a
        # transient provider failure — let it raise rather than mask a real bug as mock
        # output labelled "drafted from the live provider".
        _validate(data, schema)
        return data

    # ------------------------------------------------------------- model names
    def _model(self) -> str:
        return {
            "anthropic": _env("ANTHROPIC_MODEL", _ANTHROPIC_DEFAULT),
            "gemini": _env("GEMINI_MODEL", _GEMINI_DEFAULT),
            "openai": _env("OPENAI_MODEL", _OPENAI_DEFAULT),
        }.get(self.provider, "mock")

    # ------------------------------------------------------------- Anthropic
    def _anthropic_json(self, system: str, prompt: str, schema: dict, max_tokens: int) -> dict:
        import anthropic  # lazy
        client = anthropic.Anthropic()  # resolves ANTHROPIC_API_KEY / ant profile
        model = self._model()
        strict = _strictify(schema)
        kwargs = dict(
            model=model,
            max_tokens=max_tokens,
            system=system,
            output_config={"format": {"type": "json_schema", "schema": strict}, "effort": "high"},
            messages=[{"role": "user", "content": prompt}],
        )
        # Fable requires server-side fallback + no explicit thinking-disable; adaptive is safe on all current models.
        if not model.startswith("claude-fable"):
            kwargs["thinking"] = {"type": "adaptive"}
        resp = client.messages.create(**kwargs)
        if getattr(resp, "stop_reason", None) == "refusal":
            raise RuntimeError(f"Anthropic refused the request: {getattr(resp, 'stop_details', None)}")
        text = next((b.text for b in resp.content if b.type == "text"), "")
        return json.loads(text)

    # ------------------------------------------------------------- Gemini
    def _gemini_json(self, system: str, prompt: str, schema: dict, max_tokens: int) -> dict:
        from google import genai  # lazy
        client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY") or os.environ["GOOGLE_API_KEY"])
        # Gemini honors a JSON mime type; embed the schema in the prompt for portability
        # across genai versions (response_schema typing varies by version).
        full = prompt + "\n\nReturn ONLY valid JSON matching this JSON Schema:\n" + json.dumps(schema)
        # Thinking tokens are drawn from the SAME budget as the response, so a reasoning
        # model can spend max_output_tokens before finishing its JSON — the draft then
        # dies on a mid-string JSONDecodeError. Two guards: ask for the cheapest thinking
        # level, and floor the ceiling well above what the JSON itself needs.
        # (Gemini 3.x rejects thinking_budget:0 outright — thinking cannot be disabled.)
        ceiling = max(max_tokens, int(_env("GEMINI_MIN_OUTPUT_TOKENS", "32000")))
        cfg = {"system_instruction": system,
               "response_mime_type": "application/json",
               "max_output_tokens": ceiling}
        level = _env("GEMINI_THINKING_LEVEL", "low")  # low|medium|high; empty omits the field
        if level:
            cfg["thinking_config"] = {"thinking_level": level}

        def _call_once(call_cfg: dict):
            try:
                return client.models.generate_content(model=self._model(), contents=full, config=call_cfg)
            except Exception as e:
                # Only reinterpret this as "older model rejects thinking_level" when it is
                # NOT a quota error — on a 429 the config was never the problem, and firing
                # a second request instantly (no backoff) would just spend quota twice for
                # one logical call, which is the opposite of what a rate-limited key needs.
                if "thinking_config" in call_cfg and not _is_retryable(e):
                    stripped = {k: v for k, v in call_cfg.items() if k != "thinking_config"}
                    return client.models.generate_content(model=self._model(), contents=full, config=stripped)
                raise

        rpm = float(_env("GEMINI_MAX_RPM", "10"))
        min_interval = 60.0 / rpm if rpm > 0 else 0.0
        max_attempts = max(1, int(_env("GEMINI_MAX_RETRIES", "4")))
        backoff_s = [2, 5, 12, 25]
        resp = None
        for attempt in range(max_attempts):
            _gemini_pace.wait(min_interval)
            try:
                resp = _call_once(cfg)
                break
            except Exception as e:
                if not _is_retryable(e) or attempt == max_attempts - 1:
                    raise
                time.sleep(_retry_after(e) or backoff_s[min(attempt, len(backoff_s) - 1)])

        finish = getattr(resp.candidates[0], "finish_reason", None) if resp.candidates else None
        text = resp.text
        if not text or (finish and str(finish).endswith("MAX_TOKENS")):
            raise RuntimeError(
                f"Gemini response was truncated or empty (finish_reason={finish}, "
                f"max_output_tokens={ceiling}, thinking_level={level or 'unset'}). "
                "Raise GEMINI_MIN_OUTPUT_TOKENS, or lower GEMINI_THINKING_LEVEL.")
        data = json.loads(text)
        # response_mime_type guarantees valid JSON syntax, not the schema's SHAPE — unlike
        # Anthropic/OpenAI below, this path has no server-side structured-output constraint
        # (deliberately: response_schema typing varies across genai versions). Observed live,
        # gemini-flash-lite-latest, on the "objects" extractor: it wrapped the object in a
        # single-element list. Every schema in this app is a top-level object, so unwrapping
        # a one-item list is safe here and turns a 500 into a normal extraction.
        if isinstance(data, list) and len(data) == 1 and isinstance(data[0], dict):
            data = data[0]
        return data

    # ------------------------------------------------------------- OpenAI (+ any OpenAI-compatible gateway)
    def _openai_json(self, system: str, prompt: str, schema: dict, max_tokens: int) -> dict:
        from openai import OpenAI  # lazy
        base_url = os.environ.get("OPENAI_BASE_URL") or None  # OpenRouter / Together / Ollama / vLLM / ...
        client = OpenAI(base_url=base_url)  # resolves OPENAI_API_KEY
        messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
        # Strict json_schema is best; fall back to json_object for gateways/models that
        # don't support it (set OPENAI_JSON_MODE=object).
        if os.environ.get("OPENAI_JSON_MODE", "").lower() == "object":
            messages[1]["content"] += "\n\nReturn ONLY valid JSON matching this JSON Schema:\n" + json.dumps(schema)
            response_format = {"type": "json_object"}
        else:
            response_format = {"type": "json_schema",
                               "json_schema": {"name": "extraction", "schema": _strictify(schema),
                                               "strict": True}}
        resp = client.chat.completions.create(
            model=self._model(), max_tokens=max_tokens,
            response_format=response_format, messages=messages)
        return json.loads(resp.choices[0].message.content)


# ---------------------------------------------------------------- helpers

def _strictify(schema: dict) -> dict:
    """Add additionalProperties:false to every object (required by strict modes)."""
    import copy
    s = copy.deepcopy(schema)

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "object" and "additionalProperties" not in node:
                node["additionalProperties"] = False
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(s)
    return s


def _validate(data: dict, schema: dict) -> None:
    import jsonschema
    jsonschema.validate(data, schema)
