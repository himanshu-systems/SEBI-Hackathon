# Anticipated Judge Questions (with sharp answers)

Critic mode — the questions a SEBI official, a technical judge, and a VC will actually ask.

## Compliance & accuracy
**Q: How do you guarantee the numbers are correct, not just "traced"?**
Two layers. (1) The document is rendered from one Issuer Data Model — every derived metric (EPS, NAV, RoNW,
EBITDA) is *recomputed* from base data, so it can't silently disagree across sections. (2) The AI never types a
digit — figures are tokens substituted from source fields — and a deterministic numeric audit flags any number
that isn't in the data. Correctness of the *inputs* remains the auditor's job; we guarantee no *drift* and no
*invention*.

**Q: An LLM can still hallucinate. What if it invents "38%"?**
Then the audit catches it — deterministically, no key required. We demo this live with the adversarial toggle: it
flags the exact fabricated figure in red and blocks the "clean" verdict. The guarantee is structural, not a prompt.

**Q: Does this replace the merchant banker / SEBI's oversight?**
No — by design. The tool prepares and checks; the banker reviews, signs off chapter-by-chapter against the ICDR
Schedule V due-diligence checklist, and certifies with an immutable audit trail. We preserve exactly the
accountability chain the problem statement protects.

**Q: Regulations change. How do you stay current?**
Rules are *data*, not code — the 2025 SME reforms and NSE's 2026 FCFE revision are encoded as rule records with
citations. Updating a threshold is a data change, not a redeploy.

## Technical
**Q: Why a data model instead of prompting an LLM to write the whole document?**
Because revenue appears in a dozen places. Render them from one field and they're consistent by construction;
let an LLM write them and they drift — and you've re-created the manual problem, plus hallucination risk.

**Q: Scalability / latency / cost?**
Generation is deterministic python-docx — milliseconds, no model cost. The LLM is used only for extraction and
narrative (bounded calls), and it's provider-agnostic, so you pick the cost/latency point — including a local
model. Validation is pure Python. It scales horizontally behind FastAPI.

**Q: Failure modes?**
LLM refusal/timeout → falls back to the deterministic mock, pipeline still completes. A failing validation rule
becomes an AMBER finding, never a silent skip. Missing data renders as `[●]`, exactly like a real draft.

**Q: Security & data residency?**
Issuer data is sensitive. It stays in your data model / your infra; the AI layer can run entirely on a local or
self-hosted OpenAI-compatible endpoint, so no issuer financials need leave the premises.

## Business
**Q: Who pays, and how much?**
Merchant banks (subscription + per-document) who amortise across many IPOs, and SMEs (self-serve tier) for a
hand-off-ready first draft. Value anchor: SME issue costs run from ~₹50 lakh to a few crore (merchant-banker fee
alone ~₹25–30 lakh); we target a 50–70% cut in early drafting cost and time.

**Q: Isn't the SME IPO market small?**
It's large and growing — 243 SME IPOs in 2024 raising ~₹8,700 cr (>20/month) — and the wedge generalises: same
engine, different rulebook — mainboard IPOs, rights issues (which got the same 2026 Draft Abridged Prospectus
mandate), migration filings, and exchange-side screening.

**Q: What's the moat?**
First tool native to the March-2026 Reg 246 format; a regulation-as-code corpus with citations that compounds;
and the zero-hallucinated-numbers guarantee built to a regulator's bar. Incumbents are Word templates.

## "Show me"
**Q: Is any of this real?**
Yes — end-to-end, verified in a headless browser with zero runtime errors, and tested against a *real*,
live BSE SME filing — Norspin International Limited, 504 filed pages. The structure matches exactly (36
generated chapters vs. the filing's 33); every spot-checked figure is correct; the mandatory Draft Abridged
Prospectus reaches 92% word-parity. Repo: github.com/himanshu-systems/SEBI-Hackathon.

**Q: So could I read your generated Risk Factors chapter and it'd match the real filing's?**
No, and we won't claim it does. The full DRHP is a computed, audited *skeleton* — about 7% of the filed
document by word count. What's real is the structure, every number, and the audited narrative sections; what
we don't generate is the hundreds of pages of legal prose and the commissioned industry report a real filing
carries — that's the banker's and the industry analyst's job, not ours. We'd rather say the honest number than
a round one that falls apart the moment a judge opens the file.
