# IPO Setu — 5-Minute Demo Script

Condensed from `speaker_notes.md` (8–9 min) + `demo_flow.md` (2 min live demo) for a **hard 5-minute
slot**. Uses the **keyless mock** path (Meridian Precision Components) — no network dependency, no
API-quota risk on stage. All figures verified in `../FACTS.md`.

Read it out loud once with a timer before you present. Short sentences on purpose — talk *to* the
judges, don't read off the page.

---

## Pre-flight (do this before you walk up)

- [ ] Backend running: `cd ipo-setu/backend && uvicorn api:app --port 8471`
- [ ] Frontend running: `cd ipo-setu/frontend && npm run dev` → browser already open on `localhost:3471`
- [ ] Click through once in your head — know exactly where "Load demo issuer," "Draft with AI,"
      "⚠ Adversarial test," "Generate," and "Review" are on screen.
- [ ] Fallback ready: `ipo-setu/backend/out/` has pre-generated `.docx` files if anything freezes —
      switch to those without apologizing and keep talking.

---

## 0:00–0:35 — Hook + Problem *(35s)*

> "Hi, we're **[your name(s)]** — this is **IPO Setu**. *Setu* means *bridge* — we built the bridge
> from an SME to a listed company.
>
> Here's the problem. India listed **243 SME IPOs** last year, raising about **₹8,700 crore**. Demand
> is booming. But every one of those offer documents is still built by hand in Word, over **months**,
> at a cost running into **crores**. The paperwork hasn't scaled with the market. That's what we fixed."

---

## 0:35–1:05 — Approach *(30s)*

> "Our approach in one line: **one data model — checked, drafted, generated, certified.** The
> promoter uploads what they have; we extract it into a single record. A rules engine validates it
> against SEBI's ICDR regulations, citing every rule it applies. AI drafts the narrative — with a
> hard guarantee it can never invent a number. Then we generate the actual filing documents, and the
> merchant banker still certifies it.
>
> Let me show you, live."

**[Switch to the browser — localhost:3471]**

---

## 1:05–4:15 — Live demo *(3:10)*

**Issuer** — *10s*
**[CLICK] "Load demo issuer (Meridian Precision Components)"**
> "One data model — entered once."

**Diligence dashboard** — *25s*
**[CLICK]** jump to the Diligence step
> "This is regulation as code. Sixty checks — eligibility, offer structure, arithmetic ties,
> disclosures — and every single one **cites the exact regulation**. Red, amber, green. Right now:
> zero red."

**AI Draft + Adversarial test — the money shot** — *75s*
**[CLICK] "Draft with AI"**
> "The AI just wrote the Business Overview and the Risk Factors. Every figure on this page is
> green — watch." **[CLICK a green number → provenance panel opens]** "Clickable, and it traces
> straight back to the exact source field it came from. Banner says: **all figures traced to
> source.**
>
> Now watch this." **[CLICK "⚠ Adversarial test"]** "I'm telling it to plant fake numbers into the
> draft — a fabricated market share, a made-up backlog figure." **[numbers flip red]** "See that? It
> caught **exactly** the ones I planted. Turned them red. Banner flips to **hallucination flagged.**
> This is the accuracy bar a regulator needs — the tool catches its own AI lying to you, automatically,
> every time."

**Generate** — *30s*
**[CLICK] "Generate DAP" → "Generate full DRHP" → open it**
> "One click, two real documents — the new Draft Abridged Prospectus, and the full offer document,
> **thirty-six chapters**, in the exact SEBI filing format. And this — the Basis for Offer Price, the
> financial analysis — isn't a template. It's **computed live** from the financials you just saw."

**Review** — *30s*
**[CLICK]** the Review step
> "Last step — the merchant banker's workspace. They sign off each chapter, tick the compliance
> checklist, and this **Certify** button stays **locked** until every chapter is approved and there's
> zero red findings. We don't replace the banker. We make sure they're only certifying — not
> assembling."

---

## 4:15–4:50 — Proof *(35s)*

**[Back to slides if you have them up, or just talk]**
> "And this isn't a toy demo. We took a **real, live SME filing** — five hundred and four pages — and
> rebuilt it from scratch inside this app, using only public records. The structure matched exactly.
> Every number we checked was correct. And the new mandatory Abridged Prospectus reached **ninety-two
> percent** word-for-word match with the real filed document."

---

## 4:50–5:00 — Close *(10s)*

> "IPO Setu turns a **four-to-six-month process into an afternoon** — accurate, cited, and it never
> invents a number. Thank you — happy to take questions."

---

## If something breaks

Don't apologize, don't stall — say the line and move:
> "Let me show you the output we already generated" → open `ipo-setu/backend/out/` and open the
> `.docx` directly. The story doesn't change; only the click does.

## Numbers to have cold (all verified — `../FACTS.md`)

- **243** SME IPOs in 2024 · **~₹8,700 cr** raised · avg issue **~₹36 cr**
- **60** cited rules · **36**-chapter DRHP · **18** sectors
- Real-filing proof: **92%** word-parity on the Draft Abridged Prospectus, structure matched exactly
- Repo: github.com/himanshu-systems/SEBI-Hackathon
