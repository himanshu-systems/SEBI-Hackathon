"""Is a running IPO Setu really working? Uses it once the way a company would, and nothing but Python itself.

    python scripts/smoke.py http://127.0.0.1:8471 [http://127.0.0.1:3471]

Everything it creates is erased again. Exit 0: every step worked.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTE = "Lease deed. The monthly rent of the factory at Plot 14, Ambad is Rs. 2,40,000 and rises by 5% every year."
failed: list[str] = []


def call(base: str, path: str, body=None, method: str = "", key: str = "", raw: bool = False):
    data = body if isinstance(body, bytes) else None if body is None else json.dumps(body).encode()
    headers = {"X-Workspace": key} if key else {}
    if data is not None:
        headers["Content-Type"] = "application/octet-stream" if isinstance(body, bytes) else "application/json"
    req = urllib.request.Request(base.rstrip("/") + path, data=data, headers=headers, method=method or ("GET" if body is None else "POST"))
    with urllib.request.urlopen(req, timeout=120) as r:
        got = r.read()
    return got if raw else json.loads(got or b"null")


def step(name: str, fn) -> object:
    t = time.time()
    try:
        out = fn()
        print(f"  ok     {name}  ({time.time() - t:.1f} s)")
        return out
    except urllib.error.HTTPError as e:
        why = f"HTTP {e.code}: {e.read()[:300]!r}"
    except Exception as e:
        why = f"{type(e).__name__}: {e}"
    print(f"  FAILED {name}: {why}")
    failed.append(name)
    return None


def need(what, why: str):
    if not what:
        raise AssertionError(why)
    return what


def main(api: str, site: str = "") -> int:
    issuer = json.loads((ROOT / "data" / "demo-norspin.json").read_text("utf-8"))

    def answers():
        for _ in range(60):
            try:
                return call(api, "/api/ai/status")
            except OSError:
                time.sleep(1)
        raise TimeoutError("no answer for a minute")

    def reads():
        s = call(api, "/api/library/status")
        need(s["ocr"]["available"], "scans cannot be read: Tesseract is missing")
        missing = {"en", "hi", "gu", "mr", "bn", "ta", "te", "kn", "ml", "pa"} - set(s["ocr"]["languages"])
        need(not missing, f"scans in these languages cannot be read: {sorted(missing)}")
        return need(s["meaning"]["state"] == "ready", f"no search by meaning: {s['meaning']}")

    def law():
        got = call(api, "/api/law/search", {"question": "How long is the minimum promoters' contribution locked in?"})
        return need("238" in json.dumps(got["lanes"]["law"][:3]), "regulation 238 was not found")

    def documents():
        for kind in ("prospectus", "dap"):
            need(call(api, f"/api/generate/{kind}", issuer, raw=True)[:2] == b"PK", f"{kind} is not a Word file")
        return True

    def private():
        key = call(api, "/api/workspace", {}, "POST")["key"]
        try:
            doc = call(api, "/api/documents?name=lease.txt", NOTE.encode(), key=key)["document"]["id"]
            for _ in range(60):
                d = call(api, f"/api/documents/{doc}", key=key)
                if d["state"] in ("ready", "failed"):
                    break
                time.sleep(0.5)
            need(d["state"] == "ready", f"the file was not read: {d}")
            got = call(api, "/api/ask", {"question": "What is the monthly rent of the factory?", "where": "documents"}, key=key)
            need("2,40,000" in json.dumps(got, ensure_ascii=False), "the answer was not found in the file")
        finally:
            call(api, "/api/workspace", method="DELETE", key=key)
        return True

    print(api)
    step("answers", answers)
    step("can read scans in ten languages and search by meaning", reads)
    step("finds the law", law)
    step("checks a company", lambda: need(call(api, "/api/validate", issuer)["findings"], "no findings"))
    step("writes both documents", documents)
    step("reads a private file, answers from it and erases it", private)
    if site:
        print(site)
        for page in ("/", "/dashboard", "/studio", "/findings", "/documents", "/assets", "/preview"):
            step(f"page {page}", lambda page=page: need(b"IPO Setu" in call(site, page, raw=True), "the page is empty"))
    print("\nAll good." if not failed else f"\n{len(failed)} failed: {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
