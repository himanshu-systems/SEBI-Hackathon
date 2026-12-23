"""What leaves the server, and what happens when a provider misbehaves.

A local server speaks each provider's wire format, so the real SDKs build the real requests.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from ipo_setu import privacy
from ipo_setu.ai import llm as L

SCHEMA = {"type": "object", "required": ["name"], "properties": {
    "name": {"type": "string"}, "pan": {"type": "string"}, "basis": {"enum": ["standalone", "consolidated"]},
    "note": {"type": ["string", "null"]}}}
AADHAAR = "2341 2341 2346"


class Stub:
    """Replies in order from ``replies``; each is (text, stop_reason)."""

    def __init__(self):
        self.asked, self.replies = [], []
        stub = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                stub.asked.append(body)
                text, stop = stub.replies.pop(0)
                if "chat/completions" in self.path:
                    message = {"role": "assistant", "content": None if stop == "refusal" else text}
                    if stop == "refusal":
                        message["refusal"] = text
                    out = json.dumps({"id": "x", "object": "chat.completion", "created": 1, "model": "m", "choices": [
                        {"index": 0, "finish_reason": "stop" if stop == "refusal" else stop, "message": message}]})
                    kind = "application/json"
                else:
                    ev = lambda t, d: f"event: {t}\ndata: {json.dumps({'type': t, **d})}\n\n"
                    out = (ev("message_start", {"message": {"id": "m", "type": "message", "role": "assistant", "model": "m",
                               "content": [], "stop_reason": None, "stop_sequence": None,
                               "usage": {"input_tokens": 1, "output_tokens": 1}}})
                           + ev("content_block_start", {"index": 0, "content_block": {"type": "text", "text": ""}})
                           + ev("content_block_delta", {"index": 0, "delta": {"type": "text_delta", "text": text}})
                           + ev("content_block_stop", {"index": 0})
                           + ev("message_delta", {"delta": {"stop_reason": stop, "stop_sequence": None},
                                                  "usage": {"output_tokens": 5}})
                           + ev("message_stop", {}))
                    kind = "text/event-stream"
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.end_headers()
                self.wfile.write(out.encode())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"


@pytest.fixture
def stub(monkeypatch):
    s = Stub()
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(k, raising=False)
    yield s
    s.server.shutdown()


def client(stub, monkeypatch, provider):
    pytest.importorskip(provider)
    monkeypatch.setenv(f"{provider.upper()}_API_KEY", "test")
    monkeypatch.setenv(f"{provider.upper()}_BASE_URL", stub.url if provider == "anthropic" else stub.url + "/v1")
    return L.LLM()


BOTH = pytest.mark.parametrize("provider,done,cut", [("anthropic", "end_turn", "max_tokens"), ("openai", "stop", "length")])


@BOTH
def test_identifiers_never_leave_but_come_back(stub, monkeypatch, provider, done, cut):
    stub.replies = [('{"name": "Asha", "pan": "[PAN-1]"}', done)]
    got = client(stub, monkeypatch, provider).complete("s", f"Asha, PAN ABCPE1234F, Aadhaar {AADHAAR}", SCHEMA)
    sent = json.dumps(stub.asked[0])
    assert "ABCPE1234F" not in sent and "2341" not in sent and "[PAN-1]" in sent
    assert got == {"name": "Asha", "pan": "ABCPE1234F"}


@BOTH
def test_a_cut_off_reply_is_asked_for_again_with_more_room(stub, monkeypatch, provider, done, cut):
    stub.replies = [('{"name": "As', cut), ('{"name": "Asha"}', done)]
    assert client(stub, monkeypatch, provider).complete("s", "p", SCHEMA) == {"name": "Asha"}
    room = [a.get("max_tokens") or a.get("max_completion_tokens") for a in stub.asked]
    assert room[1] > room[0]


@BOTH
def test_refusal_and_garbage_are_reported_not_hidden(stub, monkeypatch, provider, done, cut):
    c = client(stub, monkeypatch, provider)
    stub.replies = [("no", "refusal"), ('{"wrong": 1}', done), ("not json", done)]
    for word in ("Refused", "required form", "not valid JSON"):
        assert c.complete_json("s", "p", SCHEMA, mock_fn=lambda *a: {"name": "fallback"}) == {"name": "fallback"}
        info = c.call_info()
        assert info["live"] is False and word in info["degradedReason"]


def test_openai_strict_schema_lists_every_property_and_nulls_are_dropped(stub, monkeypatch):
    stub.replies = [('{"name": "A", "pan": null, "basis": null, "note": null}', "stop")]
    assert client(stub, monkeypatch, "openai").complete("s", "p", SCHEMA) == {"name": "A", "note": None}
    sent = stub.asked[0]["response_format"]["json_schema"]["schema"]
    assert sorted(sent["required"]) == sorted(SCHEMA["properties"]) and sent["additionalProperties"] is False
    assert sent["properties"]["pan"]["type"] == ["string", "null"] and None in sent["properties"]["basis"]["enum"]


def test_anthropic_request_has_no_retired_options(stub, monkeypatch):
    stub.replies = [('{"name": "A"}', "end_turn")]
    client(stub, monkeypatch, "anthropic").complete("s", "p", SCHEMA)
    sent = stub.asked[0]
    assert not {"temperature", "top_p", "top_k", "tool_choice"} & set(sent)
    assert sent["thinking"] == {"type": "adaptive"} and sent["output_config"]["format"]["type"] == "json_schema"
    assert sent["max_tokens"] >= 16000


def test_a_key_without_its_package_is_reported(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(L, "_installed", lambda name: False)
    c = L.LLM()
    assert c.info()["live"] is False and "not installed" in c.info()["problem"]
    assert c.complete_json("s", "p", SCHEMA, mock_fn=lambda *a: {"name": "x"}) == {"name": "x"} and c.last_call_degraded


@pytest.mark.parametrize("text,gone", [
    (f"Aadhaar: {AADHAAR}", "2341"), ("आधार २३४१ २३४१ २३४६", "२३४१"), ("PAN of the promoter ABCPE1234F.", "ABCPE1234F"),
    ("Account No. 50100234567891 with HDFC", "50100234567891"), ("Passport No: M1234567", "M1234567"),
    ("Mobile +91-98765 43210", "43210")])
def test_masking(text, gone):
    out, table = privacy.mask(text)
    assert gone not in out and privacy.unmask(out, table) == text


@pytest.mark.parametrize("text", [
    "CIN U18209HR2018PLC073551, company PAN AAGCN0245B, GSTIN 06AAGCN0245B1ZA", "DIN 08113591",
    "Revenue ₹ 10,064.84 lakhs, 9876543210.50 and 1,23,45,67,890", "Order 2341 2341 2347 dated 31.03.2025"])
def test_public_identifiers_and_figures_are_left_alone(text):
    assert privacy.mask(text) == (text, {})
