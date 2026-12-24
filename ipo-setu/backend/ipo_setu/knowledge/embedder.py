"""Meaning vectors, computed on this machine.

An issuer's draft accounts are unpublished price-sensitive information. Sending every page to
a hosted embedding service would put it in a third party's logs, so the model runs here: a
118 MB multilingual model (multilingual-e5-small, MIT licence) on the CPU through ONNX Runtime.
About 5 ms a question and 30-60 passages a second on four cores.

The model file is not in the repository. It is fetched once, from a pinned revision, and
refused unless its SHA-256 matches. Without it everything still works on keywords, the
glossary and the topic index, and ``status()`` says so.

    python -m ipo_setu.knowledge.embedder            download now (the Docker build does this)
"""
from __future__ import annotations

import hashlib
import logging
import os
import sys
import threading
import time
import urllib.request
from pathlib import Path

import numpy as np

from .. import machine

log = logging.getLogger(__name__)

MODEL = "multilingual-e5-small"
DIM = 384
_MAX_TOKENS = 512
_ROOM_MB = 1200             # the model takes about 480 MB, the server and reading a file the rest
_HF = "https://huggingface.co/"
# (file, url, sha256). The ONNX build uses 7-bit weights, so it is exact on CPUs without VNNI too.
FILES = [
    ("model.onnx", _HF + "Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/"
                         "onnx/model_quantized.onnx",
     "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193"),
    ("tokenizer.json", _HF + "intfloat/multilingual-e5-small/resolve/"
                             "614241f622f53c4eeff9890bdc4f31cfecc418b3/tokenizer.json",
     "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39"),
]
#: Which model a vector came from. Vectors of two models cannot be compared, however alike they look, so it is kept
#: beside every stored set and a set made by another one is not used.
MADE_BY = f"{MODEL} {FILES[0][2][:12]}"


def folder() -> Path:
    return Path(os.environ.get("EMBEDDING_MODEL_DIR") or
                Path(__file__).resolve().parents[2] / "data" / "models" / MODEL)


class Embedder:
    def __init__(self, where: Path):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        opts = ort.SessionOptions()
        # leave a core for serving requests while a large file is being indexed
        opts.intra_op_num_threads = int(os.environ.get("EMBEDDING_THREADS") or max(1, machine.processors() - 1))
        opts.inter_op_num_threads = 1
        self._session = ort.InferenceSession(str(where / "model.onnx"), opts, providers=["CPUExecutionProvider"])
        self._inputs = {i.name for i in self._session.get_inputs()}
        tok = Tokenizer.from_file(str(where / "tokenizer.json"))
        self._tok = tok.compile() if hasattr(tok, "compile") else tok      # tokenizers 1.x / 0.x
        self._cache: dict[str, np.ndarray] = {}

    def _ids(self, text: str) -> list[int]:
        ids = self._tok.encode(text).ids
        return ids if len(ids) <= _MAX_TOKENS else ids[:_MAX_TOKENS - 1] + ids[-1:]

    def _run(self, batch: list[list[int]]) -> np.ndarray:
        width = max(map(len, batch))
        ids = np.ones((len(batch), width), dtype=np.int64)
        mask = np.zeros_like(ids)
        for r, row in enumerate(batch):
            ids[r, :len(row)] = row
            mask[r, :len(row)] = 1
        feed = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self._inputs:
            feed["token_type_ids"] = np.zeros_like(ids)
        hidden = self._session.run(None, feed)[0]
        vec = (hidden * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
        return (vec / np.linalg.norm(vec, axis=1, keepdims=True)).astype(np.float32)

    def passages(self, texts: list[str], batch: int = 16, progress=None) -> np.ndarray:
        rows = [self._ids("passage: " + t) for t in texts]
        order = sorted(range(len(rows)), key=lambda i: len(rows[i]))        # similar lengths pad less
        out = np.zeros((len(rows), DIM), dtype=np.float32)
        for b in range(0, len(order), batch):
            ix = order[b:b + batch]
            out[ix] = self._run([rows[i] for i in ix])
            if progress:
                progress(min(b + batch, len(order)), len(order))
        return out

    def query(self, text: str) -> np.ndarray:
        got = self._cache.get(text)
        if got is None:
            got = self._run([self._ids("query: " + text)])[0]
            if len(self._cache) > 512:
                self._cache.clear()
            self._cache[text] = got
        return got


# ------------------------------------------------------------------ int8 storage

def pack(vectors: np.ndarray) -> np.ndarray:
    """Unit vectors to int8: a quarter of the memory; ranking changes by less than 0.2%."""
    return np.clip(np.rint(vectors * 127), -127, 127).astype(np.int8)


# ------------------------------------------------------------------ loading

_lock = threading.Lock()
_state: dict = {"embedder": None, "tried": 0.0, "error": None, "busy": False}


def mode() -> str:
    """auto: use the model, downloading it once if absent, unless the server is too small. on: also then.
    local: use only if present. off."""
    said = (os.environ.get("EMBEDDINGS") or "auto").strip().lower()
    return "small" if said == "auto" and (machine.memory_mb() or _ROOM_MB) < _ROOM_MB else said


def present() -> bool:
    return all((folder() / name).exists() for name, _, _ in FILES)


def _intact() -> bool:
    return all(_sha(folder() / name) == want for name, _, want in FILES)


def get(wait: bool = False) -> Embedder | None:
    """The embedder, or None while it is unavailable. Never blocks on a download unless asked."""
    if _state["embedder"] is not None:
        return _state["embedder"]
    if mode() in ("off", "small"):
        return None
    if not present():
        if mode() == "local":
            return None
        if wait:
            fetch()
        else:
            _fetch_in_background()
            return None
    with _lock:
        if _state["embedder"] is None and _state["error"] is None:
            try:
                if not _intact():
                    raise ValueError(f"the model files in {folder()} are damaged or belong to another model")
                _state["embedder"] = Embedder(folder())
            except Exception as e:                                  # damaged file, wrong CPU, missing package
                _state["error"] = f"{type(e).__name__}: {str(e)[:160]}"
                log.warning("meaning search unavailable: %s", _state["error"])
    return _state["embedder"]


def status() -> dict:
    if _state["embedder"] is not None:
        return {"state": "ready", "model": MODEL, "runs": "on this server"}
    if mode() == "off":
        return {"state": "off", "detail": "Turned off with EMBEDDINGS=off. Search uses keywords and the topic index."}
    if mode() == "small":
        return {"state": "off", "detail": f"This server has {machine.memory_mb()} MB of memory and the language model needs {_ROOM_MB}. "
                                          "Search uses keywords and the topic index. EMBEDDINGS=on uses the model anyway."}
    if _state["busy"]:
        return {"state": "downloading", "detail": "Fetching the language model once. Keyword search works meanwhile."}
    if _state["error"]:
        return {"state": "unavailable", "detail": _state["error"]}
    if present():
        return {"state": "ready", "model": MODEL, "runs": "on this server"}
    return {"state": "missing", "detail": "The language model is not on this server. Search uses keywords and the "
                                          "topic index."}


def _fetch_in_background() -> None:
    with _lock:
        if _state["busy"] or time.time() - _state["tried"] < 600:
            return
        _state.update(busy=True, tried=time.time())

    def work():
        try:
            fetch()
        except Exception as e:
            log.warning("could not download the language model: %s", e)
        finally:
            _state["busy"] = False
    threading.Thread(target=work, name="model-download", daemon=True).start()


def fetch(say=None) -> Path:
    where = folder()
    where.mkdir(parents=True, exist_ok=True)
    for name, url, want in FILES:
        path = where / name
        if path.exists() and _sha(path) == want:
            continue
        if say:
            say(f"downloading {name}")
        part = path.with_suffix(path.suffix + f".{os.getpid()}.part")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; model-download/1.0)"})
            with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as f:
                for block in iter(lambda: r.read(1 << 20), b""):
                    f.write(block)
            if _sha(part) != want:
                raise RuntimeError(f"{name} does not match its expected checksum; it was not installed")
            os.replace(part, path)
        finally:
            part.unlink(missing_ok=True)
    return where


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


if __name__ == "__main__":
    try:
        print("ready:", fetch(print))
    except Exception as e:
        print(f"could not fetch the model: {e}", file=sys.stderr)
        raise SystemExit(1)
