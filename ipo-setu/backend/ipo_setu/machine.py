"""What this server may use. Inside a container the system reports the whole machine, not the share it was given:
a small plan on a large host would start thirty threads on one processor, or load a model it has no memory for."""
from __future__ import annotations

import functools
import math
import os
from pathlib import Path

_GROUP = Path("/sys/fs/cgroup")


def _numbers(name: str) -> list[str]:
    try:
        return (_GROUP / name).read_text().split()
    except OSError:
        return []


@functools.lru_cache(maxsize=1)
def processors() -> int:
    n = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
    quota, period = (_numbers("cpu.max") + ["max", "1"])[:2]
    if not quota.isdigit():                                 # an older container host
        quota, period = (_numbers("cpu/cpu.cfs_quota_us") or ["max"])[0], (_numbers("cpu/cpu.cfs_period_us") or ["1"])[0]
    if quota.isdigit() and int(period):
        n = min(n, math.ceil(int(quota) / int(period)))
    return max(1, n)


@functools.lru_cache(maxsize=1)
def memory_mb() -> int | None:
    limits = [int(v[0]) for v in (_numbers("memory.max"), _numbers("memory/memory.limit_in_bytes")) if v and v[0].isdigit()]
    try:
        limits.append(os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE"))
    except (AttributeError, ValueError, OSError):           # Windows
        pass
    return min(limits) // 2**20 if limits else None


def helpers(each_mb: int, most: int = 4) -> int:
    """How many pieces of work, each needing this much memory, can go on at once and leave a processor free."""
    n = min(most, processors() - 1)
    if memory_mb():
        n = min(n, (memory_mb() - 350) // each_mb)
    return max(1, n)
