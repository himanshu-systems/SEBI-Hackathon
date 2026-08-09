# IPO Setu — Adversarial Gap Audit against SEBI Problem Statement 4

**Date:** 12 July 2026 · **Method:** cold-start experiment (no ready-made data) + code inspection
**Reproduce:** `python tests/coldstart_acceptance.py` from `ipo-setu/backend`

---

## Why this audit exists

Every prior test generated documents from a **complete, hand-authored JSON** (`demo-meridian.json`,
`pragyawan.json`). That proves the *printer* works. It does **not** prove that a first-time SME promoter,
starting from nothing, can get a draft — which is what PS4 actually asks for.

So this audit runs the opposite test: invent a company that does not exist, give it only what a real
promoter plausibly has on **day one**, and see where the system breaks.

**Test subject — "Shakti Fasteners Limited"** (fictional, Aurangabad, high-tensile fasteners):
name, CIN, incorporation date, registered office, contact details, 2 promoter names, an intention
("~₹30 crore fresh issue, NSE Emerge, book-built, face value ₹10"), and headline 3-year financials
(revenue, PAT, net worth, borrowings, share capital).
**Deliberately withheld** — because a day-one promoter does not have them: merchant banker, registrar,
industry report, KPIs, WACA, cash flows, weighted-average shares, litigation schedule, risk factors.

---

## Verdict

> **IPO Setu is not vapourware — but today it solves the merchant banker's problem (fast, accurate,
> auditable document assembly from structured data), not the promoter's problem (capturing particulars
> without specialist knowledge).**
>
> The back half of PS4 is built to a high standard. The front half — the capture layer, which is
> literally requirement #1 — is essentially unbuilt outside the demo company.

---

## 1. What genuinely works (verified on sparse data)

| Capability | Result on the cold-start company | PS4 requirement |
|---|---|---|
| Draft generation from incomplete data | ✅ **DAP generated — 46,305 bytes, 96 `[●]` placeholders** | #2 substantially complete draft |
| Gap / inconsistency flagging | ✅ **9 RED · 7 AMBER · 12 GREEN · 1 INFO → "NOT FILING-READY"** | #5 flag gaps |
| Accuracy & completeness checks | ✅ 59 citation-backed rules; arithmetic ties | #7 checks |
| Intermediary certification preserved | ✅ Schedule V checklist + audit trail + certification gate | #8 preserve intermediaries |
| Format fidelity | ✅ real BSE SME filing (Norspin Intl.) — structure matches exactly, DAP at 92% word-parity | #2 |
| No AI-invented numbers | ✅ token substitution + deterministic numeric audit | #7 |

**The gap report is genuinely useful** — actual messages produced for Shakti Fasteners:

```
[RED] Missing/insufficient: Industry summary (§2).
[RED] Missing/insufficient: KPI disclosures (§7).
[RED] Missing/insufficient: Exactly 10 top risk factors (§8).
[RED] Missing/insufficient: Period WACA table (§9).
[RED] Missing/insufficient: QR code target URL (preamble).
[RED] Declarations not provided for: debarredBySebi, wilfulDefaulter,
      fugitiveEconomicOffender, insolvencyProceedings, bifrReferred.
```

That is a real, actionable to-do list for a promoter. This part of the thesis holds.

---

## 2. What is broken — the promoter-facing half

### 2.1 🔴 The promoter cannot enter their own company (critical)

```
Issuer Data Model:        ~210 leaf fields
Editable in the wizard:      6
                          ─────
                          2.9 %
```

The six: `identity.legalName`, `identity.cin`, `offer.platform`, `offer.mechanism`,
`offer.components.freshIssue.amountMn`, `offer.faceValue`.

Worse — `issuer` state is populated **only** by `api.demo()` (`frontend/app/page.tsx:77`). There is
**no "start a new company" path**. To use the tool you must load the fictional Meridian issuer and edit
six fields; **every other disclosure is silently inherited from a company that does not exist** —
promoters, directors, cap table, objects, litigation, industry, KPIs, risk factors.

> PS4: *"a solution that allows SME issuers to **capture their business, financial, and legal
> particulars**"* — today, it does not.

### 2.2 🔴 The schema demands exactly the intermediary-dependent data PS4 wants removed

All 10 top-level groups are `required`. Cold-start blockers, in the order they were hit:

| # | Blocker | Why a day-one promoter can't satisfy it |
|---|---|---|
| 1 | `intermediaries` **required** (`leadManagers`, `registrar`) | Merchant banker & registrar **not yet appointed** |
| 2 | `people.directors` **minItems: 3** | SMEs appoint independent directors **at** IPO time |
| 3 | `people.kmp` required | CS / CFO typically appointed **for** the IPO |
| 4 | `legal.litigation` required | Requires legal counsel review |
| 5 | `industry.reportSource` required | A commissioned F&S/D&B report — **costs lakhs** |
| 6 | `business.strengths` / `strategies` **minItems: 3** | Reasonable, but blocks rather than warns |

> PS4: *"**lowering dependence on intermediaries at the early drafting stage**"* — the schema enforces
> that dependence at the door.

### 2.3 🔴 The full DRHP crashes on incomplete data

```
DRHP: CRASHED -> KeyError: 'authorizedCapitalMn'
  at docgen/prospectus.py (Capital Structure chapter)
     f"{fmt_shares(int(cap['authorizedCapitalMn'] * 1e6 / fv_num))} ..."
```
Only the DAP survives a sparse issuer. The generator assumes optional fields exist.

### 2.4 🟠 Extraction covers 2 of 12 groups

`ai/extract.py` exposes only `extract_financials` and `extract_identity`. **No extraction path** for
capital structure, directors/KMP, objects, litigation, industry, or risk factors. "Upload, don't type"
is true for financials; for everything else it is "hand-edit JSON."

### 2.5 🟡 Validation message bug

The Reg 229 operating-profit finding prints placeholders instead of values:
`"...achieved in only 0 of the 3 preceding financial years (FY2026: ₹ [●] mn, FY2025: ₹ [●] mn...)"`

---

## 3. Requirements traceability

| # | PS4 requirement | Status | Evidence |
|---|---|---|---|
| 1 | Capture business/financial/legal particulars | 🔴 **GAP** | 2.9% of model editable; demo-only bootstrap |
| 2 | Generate substantially complete draft | ✅ **SOLVED** | DAP from sparse data; 36-ch DRHP; tested against a real SME filing |
| 3 | Significantly reduce preparation time | 🟠 **PARTIAL** | True *once data exists*; data entry is the unsolved bottleneck |
| 4 | Lower intermediary dependence at early drafting | 🔴 **GAP** | Schema *requires* lead manager, registrar, industry report |
| 5 | Flag gaps and inconsistencies | ✅ **SOLVED** | 9 RED/7 AMBER with actionable messages |
| 6 | Simple enough for a first-time issuer | 🔴 **GAP** | Real usage path is editing a 210-field JSON by hand |
| 7 | Checks for accuracy and completeness | ✅ **SOLVED** | 59 cited rules, arithmetic ties, numeric audit |
| 8 | Preserve intermediary review & certification | ✅ **SOLVED** | Schedule V workspace, audit trail, certification gate |

**Score: 4 solved · 1 partial · 3 gaps** — and the three gaps are the promoter-facing ones.

---

## 4. What to change

### P0 — converts this from "a good document engine" into an answer to PS4

1. **Build the real intake wizard.**
   Forms covering the promoter-supplyable groups (identity, offer, business, financials, cap table,
   promoters/directors, objects), plus a **"Start a new company"** path beside "Load demo".
   *This is the single highest-value change in the whole project.*

2. **Make the schema draft-stage-friendly.**
   Demote `intermediaries`, `industry`, `legal`, `people.kmp` from `required` to optional; relax
   `minItems` gates. Missing data should render `[●]` **and raise a GAP finding** — never block entry.
   This encodes the PS4 philosophy directly in the data model.

3. **Fix the DRHP crash** on incomplete data — defensive `.get()` across `prospectus.py`.

### P1

4. **Completeness meter** — *"62% complete · next: 10 risk factors, industry summary"* — the
   promoter-facing view of the gap report.
5. **Extend extraction** — cap table from the shareholder register; directors from MOA / DIR-12.
6. **Fix the `[●]` message bug** in the operating-profit rule.

### P2
7. OCR for scanned uploads; more issuer archetypes (fixed-price, mainboard).

---

## 5. How we assure it (going forward)

The honest assurance is not "the demo renders." It is this acceptance test:

> **`tests/coldstart_acceptance.py`** — builds a company that does not exist, from day-one data only,
> and asserts that a draft **and** a gap report come out without a crash.

It tests the *promoter journey*, not the printer. It currently **fails on the DRHP** and **passes on the
DAP** — which is exactly the honest status of the project today. Every P0 fix above should move a line
in this test from red to green.
