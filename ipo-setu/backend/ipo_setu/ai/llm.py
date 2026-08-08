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
  OPENAI_API_KEY              + optional OPENAI_MODEL       (default gpt-4o)
                             + optional OPENAI_BASE_URL

Use ANY model: the "openai" provider speaks the OpenAI-compatible API, so pointing
OPENAI_BASE_URL at any compatible gateway lets you run essentially any model without
new code — e.g. OpenRouter (https://openrouter.ai/api/v1), Together, Groq, Fireworks,
or a local server (Ollama http://localhost:11434/v1, LM Studio, vLLM). Set
OPENAI_MODEL to that gateway's model id and OPENAI_API_KEY to its key. If the model
does not support strict json_schema output, set OPENAI_JSON_MODE=object to fall back
to json_object mode with the schema embedded in the prompt.
"""
from __future__ import annotations

import json
import os

_ANTHROPIC_DEFAULT = "claude-opus-4-8"   # per claude-api skill; set ANTHROPIC_MODEL=claude-fable-5 for max reasoning
_GEMINI_DEFAULT = "gemini-flash-latest"  # moving alias: survives model retirements. Pin
                                        # GEMINI_MODEL=gemini-3.6-flash for reproducible output.
_OPENAI_DEFAULT = "gpt-4o"


class LLMUnavailable(RuntimeError):
    """Raised by the mock provider when a real completion is required but no key is set."""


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

        try:
            resp = client.models.generate_content(model=self._model(), contents=full, config=cfg)
        except Exception:
            if "thinking_config" not in cfg:
                raise
            cfg.pop("thinking_config")  # older/2.x models don't accept thinking_level
            resp = client.models.generate_content(model=self._model(), contents=full, config=cfg)

        finish = getattr(resp.candidates[0], "finish_reason", None) if resp.candidates else None
        text = resp.text
        if not text or (finish and str(finish).endswith("MAX_TOKENS")):
            raise RuntimeError(
                f"Gemini response was truncated or empty (finish_reason={finish}, "
                f"max_output_tokens={ceiling}, thinking_level={level or 'unset'}). "
                "Raise GEMINI_MIN_OUTPUT_TOKENS, or lower GEMINI_THINKING_LEVEL.")
        return json.loads(text)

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
