"""Shared fixtures. Everything here runs with no API key and no network."""
import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
for key in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "LLM_PROVIDER"):
    os.environ.pop(key, None)

DEMO = BACKEND.parents[1] / "demo files"


@pytest.fixture(scope="session")
def filing() -> Path:
    """A real 504-page SME draft prospectus."""
    path = DEMO / "1. NorspinDRHP.pdf"
    if not path.exists():
        pytest.skip("the demo filing is not in this checkout")
    return path


@pytest.fixture
def library(tmp_path):
    from ipo_setu.knowledge.jobs import Worker
    from ipo_setu.knowledge.store import Store
    store = Store(tmp_path / "library")
    worker = Worker(store)

    class Library:
        def __init__(self):
            self.store, self.worker = store, worker

        def open(self):
            key = store.open_workspace()
            return key, store.workspace(key)

        def put(self, wid, name, data, wait=60):
            """Upload bytes or a file, and wait until it has been read."""
            path = tmp_path / f"upload-{os.urandom(4).hex()}"
            path.write_bytes(data.read_bytes() if isinstance(data, Path) else data)
            doc, _ = store.add(wid, name, path)
            worker.submit(doc["id"])
            assert worker.wait(wait), "the file was not read in time"
            return store.document(wid, doc["id"])

    return Library()


def make_pdf(*pages: list[str]) -> bytes:
    """A small PDF with a real text layer: one list of lines per page."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for lines in pages:
        body = "BT /F1 12 Tf 72 740 Td 18 TL " + " ".join(
            "(" + l.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)") + ") Tj T*" for l in lines) + " ET"
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(body), body.encode("latin-1")))
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents %d 0 R "
                       b"/Resources << /Font << /F1 3 0 R >> >> >>" % len(objects))
        kids.append(b"%d 0 R" % len(objects))
    objects[1] = b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(kids), b" ".join(kids))
    out, at = b"%PDF-1.4\n", []
    for n, body in enumerate(objects, 1):
        at.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (n, body)
    table = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % a for a in at)
    return out + b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, table)


@pytest.fixture
def client(tmp_path, monkeypatch):
    """The real server, with its own empty library and no contact with the outside."""
    monkeypatch.setenv("LIBRARY_DIR", str(tmp_path / "library"))
    monkeypatch.setenv("LAW_WATCH", "off")
    from fastapi.testclient import TestClient

    import api
    from ipo_setu import cache
    from ipo_setu.knowledge import law
    from ipo_setu.routes import common, review

    def fresh():
        for f in (common.library, common.worker, review.reviews, law.library):
            f.cache_clear()
        common._calls.clear()
        cache.clear()
    fresh()
    with TestClient(api.app) as c:
        yield c
    fresh()
