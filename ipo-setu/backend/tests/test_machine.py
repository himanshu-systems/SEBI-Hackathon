"""The server fits itself to the share of the machine it was given."""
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
