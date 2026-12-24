"""The four older checks, each a program of its own: a promoter starting from nothing, the Laxyo company, and the
preview saying word for word what the Word files say."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent


@pytest.mark.parametrize("script", ["coldstart_acceptance", "laxyo_verification", "preview_matches_docx", "preview_matches_dap_docx"])
def test_script(script, tmp_path):
    run = subprocess.run([sys.executable, str(TESTS / f"{script}.py")], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8",
                         env={**os.environ, "PYTHONPATH": str(TESTS.parent), "PYTHONIOENCODING": "utf-8"}, timeout=300, check=False)
    assert run.returncode == 0, run.stdout[-3000:] + run.stderr[-3000:]


def test_the_two_copies_of_the_data_model_are_the_same():
    """backend/schemas exists for a deployment that only gets the backend folder."""
    backend = TESTS.parent
    ours, root = backend / "schemas" / "issuer-data-model.schema.json", backend.parents[1] / "schemas" / "issuer-data-model.schema.json"
    if not root.exists():
        pytest.skip("only the backend folder is here")
    assert ours.read_bytes() == root.read_bytes(), "copy schemas/issuer-data-model.schema.json to ipo-setu/backend/schemas/"
