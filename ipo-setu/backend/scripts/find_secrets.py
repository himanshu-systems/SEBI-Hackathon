"""Look for API keys and private keys in every line ever committed. Exit 1 if there is one.

    python scripts/find_secrets.py

A key that was committed once stays in the history after it is deleted: it has to be revoked with the
provider. Only the first characters are printed.
"""
from __future__ import annotations

import re
import subprocess
import sys

KEYS = {
    "Anthropic": r"sk-ant-[A-Za-z0-9_-]{24,}", "OpenAI": r"sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{40,}", "OpenRouter": r"sk-or-v1-[0-9a-f]{40,}", "Google": r"AIza[0-9A-Za-z_-]{35}",
    "GitHub": r"(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{60,})", "AWS": r"(?:AKIA|ASIA)[0-9A-Z]{16}", "Slack": r"xox[abprs]-[A-Za-z0-9-]{20,}", "Groq": r"gsk_[A-Za-z0-9]{40,}",
    "Hugging Face": r"hf_[A-Za-z0-9]{34,}", "Railway or Netlify": r"(?:nfp_[A-Za-z0-9]{36,})", "a private key": r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----",
    "a password in an address": r"[a-z][a-z0-9+]{2,12}://[^/\s:@\"'`<{$]{1,40}:(?!\$|\{|<|x{3}|\*{3}|pass(?:word)?\b)[^/\s:@\"'`<{$]{6,}@[\w.-]+"}
_ANY = re.compile("|".join(f"(?P<k{i}>{rx})" for i, rx in enumerate(KEYS.values())))


def history():
    """(commit, file, line) for every line ever added."""
    run = subprocess.Popen(["git", "log", "--all", "-p", "-U0", "--no-color", "--no-ext-diff", "--format=commit %h"], stdout=subprocess.PIPE)
    commit = path = ""
    for raw in run.stdout:
        line = raw.decode("utf-8", "replace").rstrip("\n")
        if line.startswith("commit "):
            commit = line[7:]
        elif line.startswith("+++ "):
            path = line[6:]
        elif line.startswith("+"):
            yield commit, path, line[1:]
    if run.wait():
        raise SystemExit("git log failed")


def main() -> int:
    found: dict[str, list[str]] = {}
    for commit, path, line in history():
        if len(line) > 20000:                       # a minified file or data: look at it in pieces
            pieces = [line[i:i + 20200] for i in range(0, len(line), 20000)]
        else:
            pieces = [line]
        for piece in pieces:
            for m in _ANY.finditer(piece):
                name = list(KEYS)[int(m.lastgroup[1:])]
                found.setdefault(f"{name}: {m.group(0)[:10]}… ({len(m.group(0))} characters)", []).append(f"{path} in {commit}")
    for what, where in found.items():
        print(f"{what}\n    " + "\n    ".join(sorted(set(where))[:6]))
    print("No keys found." if not found else f"\n{len(found)} found. Revoke each with its provider: deleting the line does not take it out of the history.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
