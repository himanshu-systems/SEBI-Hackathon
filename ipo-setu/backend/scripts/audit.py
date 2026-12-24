"""Do the Python libraries we install have published security holes? Exit 1 if there is one to act on.

    python scripts/audit.py             needs pip-audit (pipx run pip-audit, or installed)

A hole that cannot reach us and has no fixed version yet may be listed below, with the reason. The day a fixed
version comes out this fails again, so that no exception outlives its reason.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

PINNED = Path(__file__).resolve().parents[1] / "constraints.txt"
ACCEPTED = {
    "CVE-2026-137940": "Pillow: ImageMath crashes when it divides by -1. Nothing here uses ImageMath, and ruff.toml forbids it.",
}


def main() -> int:
    tool = ["pip-audit"] if shutil.which("pip-audit") else ["pipx", "run", "pip-audit"]
    run = subprocess.run([*tool, "-r", str(PINNED), "--no-deps", "--disable-pip", "-f", "json"], capture_output=True, text=True, check=False)
    try:
        found = [(d, v) for d in json.loads(run.stdout)["dependencies"] for v in d.get("vulns", [])]
    except (ValueError, KeyError):
        print(run.stdout[-1000:], run.stderr[-2000:], "\npip-audit did not work, so nothing was checked.")
        return 2
    bad = 0
    for d, v in found:
        names = {v["id"], *v.get("aliases", [])}
        reason = next((ACCEPTED[n] for n in names if n in ACCEPTED), "")
        fixed = ", ".join(v.get("fix_versions") or [])
        what = f"{d['name']} {d['version']}: {', '.join(sorted(names))}"
        if reason and not fixed:
            print(f"::notice::{what}. Accepted: {reason}")
            continue
        bad += 1
        print(f"::error::{what}. " + (f"Fixed in {fixed}: raise the version in constraints.txt." if fixed else "No fixed version yet.")
              + (" It was accepted while there was no fix; now take it off the list." if reason else ""))
        print("    " + " ".join(v.get("description", "").split())[:400])
    print(f"{len(found)} published, {bad} to act on.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
