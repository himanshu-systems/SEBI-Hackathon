"""The server fits itself to the share of the machine it was given."""
import re
from pathlib import Path

import pytest

from ipo_setu import machine
from ipo_setu.knowledge import embedder


@pytest.fixture
def container(tmp_path, monkeypatch):
    def limits(memory_mb: int, cpu: str, old: bool = False):
        if old:
            (tmp_path / "memory").mkdir()
            (tmp_path / "cpu").mkdir()
            (tmp_path / "memory" / "memory.limit_in_bytes").write_text(f"{memory_mb * 2**20}\n")
            quota, period = cpu.split()
            (tmp_path / "cpu" / "cpu.cfs_quota_us").write_text(quota)
            (tmp_path / "cpu" / "cpu.cfs_period_us").write_text(period)
        else:
            (tmp_path / "memory.max").write_text(f"{memory_mb * 2**20}\n")
            (tmp_path / "cpu.max").write_text(cpu)
        machine.processors.cache_clear()
        machine.memory_mb.cache_clear()
    monkeypatch.setattr(machine, "_GROUP", tmp_path)
    yield limits
    machine.processors.cache_clear()
    machine.memory_mb.cache_clear()


@pytest.mark.parametrize("old", [False, True])
def test_a_small_plan_on_a_large_host(container, monkeypatch, old):
    monkeypatch.delenv("EMBEDDINGS", raising=False)
    container(512, "100000 100000", old)
    assert machine.processors() == 1 and machine.memory_mb() == 512 and machine.helpers(200) == 1
    assert embedder.mode() == "small" and embedder.get() is None
    assert "512 MB" in embedder.status()["detail"]
    monkeypatch.setenv("EMBEDDINGS", "on")
    assert embedder.mode() == "on"


def test_no_limit_means_the_machine_itself(container, monkeypatch, tmp_path):
    monkeypatch.delenv("EMBEDDINGS", raising=False)
    (tmp_path / "memory.max").write_text("max\n")
    (tmp_path / "cpu.max").write_text("max 100000\n")
    machine.processors.cache_clear()
    machine.memory_mb.cache_clear()
    assert machine.processors() >= 1 and machine.memory_mb() > 256
    assert 1 <= machine.helpers(200) <= 4


def test_files_are_kept_on_the_volume_if_there_is_one(monkeypatch, tmp_path):
    from ipo_setu.knowledge.store import Store
    from ipo_setu.policy import registry, watch
    for name in ("LIBRARY_DIR", "RAILWAY_VOLUME_MOUNT_PATH", "RAILWAY_ENVIRONMENT_ID"):
        monkeypatch.delenv(name, raising=False)
    assert machine.library_folder().parts[-2:] == ("data", "library") and not machine.storage_warning()
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_ID", "x")
    assert "no permanent storage" in machine.storage_warning()
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(tmp_path / "volume"))
    assert not machine.storage_warning() and machine.library_folder() == tmp_path / "volume" / "library"
    monkeypatch.setenv("LIBRARY_DIR", str(tmp_path / "mine"))
    assert {Store().where, registry._updates_path().parent, watch.folder().parent} == {tmp_path / "mine"}


def test_every_setting_that_is_offered_is_read():
    """A setting that nothing reads any more misleads whoever sets it."""
    here = Path(__file__).resolve().parents[1]
    code = "\n".join(p.read_text("utf-8") for p in [here / "api.py", *(here / "ipo_setu").rglob("*.py")])
    offered = set(re.findall(r"^([A-Z][A-Z_]+)=", (here.parents[1] / ".env.example").read_text("utf-8"), re.M))
    passed = set(re.findall(r'"\$\{([A-Z_]+):-', (here.parents[1] / "docker-compose.yml").read_text("utf-8")))
    assert offered == passed and len(offered) > 20
    assert {n for n in offered if f'"{n}"' not in code} == {"NEXT_PUBLIC_API_BASE"}         # that one is for the website


def test_what_must_exist_once_is_made_once_however_many_ask():
    """The first requests after a start come together: two libraries would mean two readers taking up the same file."""
    import threading
    import time
    made, start = [], threading.Barrier(16)

    @machine.once
    def reader():
        time.sleep(0.05)
        made.append(object())
        return made[-1]

    def ask():
        start.wait()
        got.append(reader())
    got = []
    threads = [threading.Thread(target=ask) for _ in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(got) == 16 and len(made) == 1 and set(got) == set(made)
    reader.cache_clear()
    assert reader() is not got[0] and len(made) == 2


def test_the_library_its_reader_and_the_reviews_exist_once():
    from ipo_setu.routes import common, review
    assert all(hasattr(f, "made") for f in (common.library, common.worker, review.reviews))


def test_a_server_that_stops_takes_its_background_work_along(client):
    """Left alone it would go on in the folder of the next one."""
    import threading

    from ipo_setu.routes import common
    (thread, closing), = common._housekeeping
    assert thread.is_alive() and not closing.is_set()
    client.__exit__(None, None, None)
    assert closing.is_set()
    thread.join(60)            # it may still be loading the law
    assert not thread.is_alive()
    assert not [t for t in threading.enumerate() if t.name == "library-reader" and t.is_alive() and t is getattr(common.worker(), "_thread", None)]
    client.__enter__()          # the fixture closes it once more
