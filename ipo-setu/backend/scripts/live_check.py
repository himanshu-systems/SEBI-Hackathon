"""One round with the real AI: does the key work, does the model still answer in the form we ask for, and do its
answers get through our own checks? Everything else is tested without a key, so this is short: about eight requests.

    ANTHROPIC_API_KEY=… python scripts/live_check.py        (or GEMINI_API_KEY, OPENAI_API_KEY)

Without a key it says so and ends well. It ends with 1 when something is wrong.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

from ipo_setu.ai import narrative  # noqa: E402
from ipo_setu.ai.llm import LLM, LLMError  # noqa: E402
from ipo_setu.knowledge.answer import answer  # noqa: E402
from ipo_setu.model import Issuer  # noqa: E402

_CAPITAL = {"type": "object", "required": ["city", "year"], "properties": {"city": {"type": "string"}, "year": {"type": "integer"}}}


def check(llm) -> list[str]:
    """What is wrong, in words. Empty when all is well."""
    wrong = []

    def step(name: str, do) -> None:
        began = time.perf_counter()
        try:
            said, bad = do()
        except LLMError as e:
            said, bad = "", str(e)
        print(f"{'NOT OK' if bad else 'ok':7}{name}: {bad or said} ({time.perf_counter() - began:.0f} s)", flush=True)
        if bad:
            wrong.append(f"{name}: {bad}")

    def plain():
        got = llm.complete("Answer from general knowledge.", "In which city is SEBI's head office, and in which year was the SEBI Act passed?", _CAPITAL, effort="low")
        return str(got), "" if "mumbai" in got["city"].lower() and got["year"] == 1992 else f"it answered {got}"

    def asked(question: str, language: str, figure: str):
        def do():
            a = answer(question, llm=llm)
            told = (a["written"] or {}).get("sentences", [])
            text = " ".join(s["text"] for s in told)
            bad = a["writtenProblem"] or ("" if told else "nothing it wrote got through the checks") or ("" if figure in text else f"{figure} is not in: {text[:200]}")
            bad = bad or ("" if a["written"]["language"] == language else f"it answered in {a['written']['language']}")
            return f"{len(told)} sentences, {len(a['written']['dropped']) if a['written'] else 0} left out", bad
        return do

    def drafted():
        iss = Issuer(json.loads((HERE / "data" / "demo-meridian.json").read_text("utf-8")))
        d = narrative.draft(iss, llm)
        out, bad = [], []
        for s in d["sections"]:
            kept, left = sum(len(p["raw"].split(". ")) for p in s["paragraphs"]), len(s["leftOut"])
            out.append(f"{s['section']} {kept} sentences, {left} left out")
            if not s["generatedBy"]["live"]:
                bad.append(f"{s['section']}: {s['generatedBy'].get('degradedReason')}")
            elif left > kept or not s["audit"]["clean"]:
                bad.append(f"{s['section']}: {left} of {left + kept} sentences left out, {s['audit']['verdict']}. {'; '.join(x['why'] for x in s['leftOut'][:4])}")
        return "; ".join(out), "; ".join(bad)

    step("A plain question", plain)
    step("A question about the law", asked("What is the maximum amount for general corporate purposes?", "en", "15"))
    step("The same in Hindi", asked("सामान्य कॉर्पोरेट उद्देश्य की अधिकतम सीमा कितनी है?", "hi", "15"))
    step("The three texts of a prospectus", drafted)
    return wrong


def main() -> int:
    llm = LLM()
    if not llm.live:
        print(f"Not checked: {llm.problem or 'no AI key is set'}")
        return 1 if llm.problem else 0
    print(f"{llm.provider}, {llm.info()['model']}")
    return 1 if check(llm) else 0


if __name__ == "__main__":
    sys.exit(main())
