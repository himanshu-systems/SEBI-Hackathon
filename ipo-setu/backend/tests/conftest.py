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
