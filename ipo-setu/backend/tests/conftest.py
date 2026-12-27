"""Shared fixtures, and a guard against tests that prove nothing. Everything here runs with no API key and no network."""
import builtins
import inspect
import os
import sys
import textwrap
import threading
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
for key in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "LLM_PROVIDER"):
    os.environ.pop(key, None)
os.environ.update(EMBEDDINGS="off", LAW_WATCH="off")        # nor with the search model somebody has downloaded: its rankings would differ

# ------------------------------------------------------------------ a test must have checked something

_checked: set[str] = set()


def _all(things) -> bool:
    things = list(things)
    assert things, "all() of nothing is true, so this proves nothing"
    return builtins.all(things)


def pytest_collection_modifyitems(items):
    for item in items:
        item.module.all = _all
        if "filed" in item.fixturenames:                       # one worker reads the large filing, not every one
            item.add_marker(pytest.mark.xdist_group("filing"))


def pytest_assertion_pass(item):
    _checked.add(item.nodeid)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    if report.skipped and os.environ.get("NO_SKIPS"):          # on GitHub everything needed is there, so a skip is a hole
        report.outcome, report.longrepr = "failed", f"skipped, and here nothing may be: {report.longrepr}"
    elif report.passed and call.when == "call" and item.nodeid not in _checked and "pytest.raises(" not in inspect.getsource(item.function):
        report.outcome, report.longrepr = "failed", "this test passed without checking anything"
    return report


@pytest.fixture(autouse=True)
def readers_go_home():
    """A file that is still being read when its test ends would take part in the next one."""
    yield
    for thread in threading.enumerate():
        if thread.name == "library-reader" and (loop := getattr(thread, "_target", None)):
            loop.__self__.stop(60)


DEMO = BACKEND.parents[1] / "demo files"
SOURCES = BACKEND.parents[1] / "norspin-drhp-test" / "uploads"


@pytest.fixture(scope="session")
def filing() -> Path:
    """A real 504-page SME draft prospectus."""
    path = DEMO / "1. NorspinDRHP.pdf"
    if not path.exists():
        pytest.skip("the demo filing is not in this checkout")
    return path


def reading_of(path: Path, name: str = "", category: str = "", created: int = 0) -> dict:
    """What the rules read from a file, as the library keeps it."""
    from ipo_setu.intake import reading
    from ipo_setu.knowledge.readers import open_document
    with open_document(path, name or path.name) as r:
        return {"doc": path.stem, "name": path.name, "category": category, "created": created, **reading.read(r.pages())}


@pytest.fixture(scope="session")
def filed(filing) -> dict:
    """Every fact of the 504-page filing."""
    return reading_of(filing)


@pytest.fixture(scope="session")
def sources() -> list[dict]:
    """The six small documents the demo draft was written from."""
    files = sorted(SOURCES.glob("*.pdf"))
    if len(files) < 6:
        pytest.skip("the six source documents are not in this checkout")
    return [reading_of(f, created=i) for i, f in enumerate(files)]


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
def broken(tmp_path, monkeypatch):
    """Makes the second process misbehave the way a C library does, without touching the code that ships."""
    def plant(code: str):
        (tmp_path / "plant").mkdir(exist_ok=True)
        (tmp_path / "plant" / "sitecustomize.py").write_text(
            "import os, signal, sys, time\n"
            "if 'ipo_setu.knowledge.apart' in sys.orig_argv:\n"
            f"    sys.path.insert(0, {str(BACKEND)!r})\n"
            "    from ipo_setu.knowledge import readers\n"
            "    real = readers.PdfReader.page\n"
            "    crash = lambda: os.kill(os.getpid(), signal.SIGKILL)\n" + textwrap.indent(textwrap.dedent(code), "    "))
        monkeypatch.setenv("PYTHONPATH", str(tmp_path / "plant"))
    return plant


@pytest.fixture
def client(tmp_path, monkeypatch):
    """The real server, with its own empty library and no contact with the outside."""
    monkeypatch.setenv("LIBRARY_DIR", str(tmp_path / "library"))
    monkeypatch.setenv("LAW_WATCH", "off")
    from fastapi.testclient import TestClient

    import api
    from ipo_setu import cache
    from ipo_setu.routes import common, review

    def fresh():
        for f in (common.library, common.worker, review.reviews):
            f.cache_clear()
        common._calls.clear()
        cache.clear()
    fresh()
    with TestClient(api.app) as c:
        yield c
    fresh()


@pytest.fixture
def server(client):
    """The same server on a real port, for what only real connections show: slow senders, dropped lines, many at once."""
    import threading
    import time

    import httpx
    import uvicorn

    import api
    s = uvicorn.Server(uvicorn.Config(api.app, host="127.0.0.1", port=0, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=s.run, daemon=True)
    thread.start()
    end = time.monotonic() + 10
    while not s.started and time.monotonic() < end:
        time.sleep(0.01)
    port = s.servers[0].sockets[0].getsockname()[1]
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=30) as c:
        yield c
    s.should_exit = True
    thread.join(10)
