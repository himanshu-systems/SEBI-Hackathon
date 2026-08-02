# IPO Setu — Design System

**Status:** v1 specification · Author: design engineering · For: SME IPO offer-document studio

---

## 1. Thesis

Enterprise software usually asks to be trusted. This product can **demonstrate** trustworthiness
instead, because the engine underneath already does: every figure traces to a source field, missing
data renders `[●]` rather than being invented, and all 57 validation rules cite the regulation they
enforce.

So the design principle is not *look serious*. It is:

> **Be auditable, visibly.**

Three rules follow, and they override aesthetic preference wherever they conflict with it.

**R1 — Provenance is a primitive.** A number whose source is known must never look identical to one
whose source is not. This is a visual distinction, not a tooltip.

**R2 — Absence is rendered.** `[●]` is a designed mark with its own treatment. *Empty*, *zero* and
*unknown* are three different states and must never collapse into one another. A blank cell where a
figure should be is how a filing becomes a misstatement.

**R3 — Colour never carries meaning alone.** Every severity carries a word. WCAG AA is the floor;
the operative reason is that a colour-blind reviewer must not read RED as GREEN.

### Signature elements

Three components make the product recognisable rather than generic:

- **Citation line** — a monospace regulation reference sitting under any claim the system makes.
- **Provenance chip** — a number you can interrogate: click it, see the field it came from.
- **The `[●]` mark** — the filing convention itself, adopted as a UI token.

---

## 2. Typography

Self-hosted via `next/font` — no CDN request, works offline, no CSP exposure.

| Role | Face | Why |
|---|---|---|
| UI | **Inter** | True tabular figures, wide weight range, holds up at 12–13px where the dense tables live |
| Identifiers | **JetBrains Mono** | Rule IDs, citations, UDINs, field paths. These *are* identifiers and should read as such |
| Document prose | **Source Serif 4** | Only inside the document preview. A DRHP is a printed legal instrument; its preview should not read as UI chrome |

### Scale

A major third at display sizes, tightening toward 1.1 in dense UI. Optical letter-spacing tightens
as size grows — large type set at 0 tracking looks loose.

| Token | Size / Line | Weight | Tracking | Use |
|---|---|---|---|---|
| `display` | 56 / 60 | 600 | −0.03em | Landing hero, once per page |
| `h1` | 36 / 42 | 600 | −0.022em | Page title |
| `h2` | 26 / 32 | 600 | −0.018em | Section heading |
| `h3` | 19 / 26 | 600 | −0.011em | Card title |
| `body-lg` | 16 / 26 | 400 | 0 | Landing prose |
| `body` | 14 / 22 | 400 | 0 | Default UI text |
| `sm` | 13 / 20 | 400 | 0 | Dense UI, table cells |
| `caption` | 12 / 16 | 450 | 0 | Helper text, citations |
| `micro` | 11 / 14 | 600 | +0.06em | Uppercase eyebrow labels |

**Measure.** Prose caps at **68ch**. Beyond that the eye loses the line return.

**Figures.** `font-variant-numeric: tabular-nums` on every number — tables, counters, cells, audit
trail. A compliance table where `1,423.56` and `312.40` do not align down the column is materially
harder to audit. This is a correctness requirement, not a nicety.

**Rhythm.** All line-heights resolve to multiples of 4px so text sits on a shared baseline.

---

## 3. Colour

Two modes, identical semantics. Navy-charcoal primary; navy reads institutional where neutral grey
reads generic developer-tool.

### Light

```
canvas   #FFFFFF     ink      #0A1628   (deep navy — pure black is harsh on white)
surface  #FBFCFD     ink-2    #3C4A5C
raised   #F4F6F8     muted    #64748B
border   #E3E8EE     border-strong #C9D2DC
```

### Dark

```
canvas   #0A0E14     ink      #E9EEF4
surface  #111721     ink-2    #B9C4D2
raised   #18202C     muted    #8494A8
border   #232C3A     border-strong #35414F
```

### Semantic

Each ships with a **tint** (≈8% alpha, for fills) and an **edge** (≈32%, for borders). Every pairing
below meets AA against its own surface.

| Role | Light | Dark | Meaning in this product |
|---|---|---|---|
| accent | `#2563EB` | `#4C8DFF` | Action, focus, links |
| success | `#067647` | `#3DD68C` | Check passed |
| warning | `#B45309` | `#F0B429` | Confirm before filing |
| danger | `#B42318` | `#FF6B6E` | Blocking defect |
| needs | `#175CD3` | `#7BA7FF` | **Answer required** — deliberately distinct from danger |

> `needs` earns its own colour because the product's core stance is that missing data is a
> *question*, not a *failure*. Rendering it as danger would contradict the engine.

---

## 4. Spacing — 8pt

`4 · 8 · 12 · 16 · 24 · 32 · 48 · 64 · 96 · 128`

4 and 12 are the only permitted half-steps, reserved for dense UI (chips, table padding). Everything
else is a multiple of 8. Section rhythm on the landing page is 96–128; card interiors are 24–32.

**Radii:** `6` controls · `10` cards · `14` modals · `999` pills.

---

## 5. Grid

| Surface | Container | Columns | Notes |
|---|---|---|---|
| Landing | 1200 max | 12 / 24 gutter | Sections 96–128 apart |
| App shell | 1280 max | 240 sidebar + fluid | Sidebar collapses < 1024 |
| Workflow | fluid | 58 / 42 split | Preview left, editor right |
| Dense tables | full-bleed within card | — | Sticky header, horizontal scroll contained |

---

## 6. Elevation

Four levels. Dark mode leans on border contrast rather than shadow, because shadow is nearly
invisible on a dark canvas and faking it with glow reads cheap.

```
e0  flat, border only              — table rows, list items
e1  0 1px 2px rgba(10,22,40,.06)   — cards
e2  0 4px 12px rgba(10,22,40,.08)  — dropdowns, popovers
e3  0 16px 48px rgba(10,22,40,.16) — modals, command palette
```

---

## 7. Motion

| Duration | Use |
|---|---|
| 120ms | Hover, focus, colour |
| 180ms | Expand, collapse, tab change |
| 240ms | Overlay, drawer, modal |

Easing `cubic-bezier(.2, 0, 0, 1)` — fast out, settled in.

**Nothing that carries meaning animates.** A severity never fades in; it is simply correct or it is
not. Skeletons pulse; verdicts do not. `prefers-reduced-motion: reduce` disables everything, which
costs no information precisely because of that rule.

---

## 8. Components

Sizes are `sm | md | lg`; every interactive element has rest / hover / active / focus-visible /
disabled / loading defined.

**Primitives** — Button (primary, secondary, ghost, danger), Input, Select, Textarea, Checkbox,
Radio, Switch, Tri-state (yes / no / **not answered yet** — the third state is mandatory here),
Chip, Badge, Tooltip, Avatar.

**Composites** — Card, Stat tile, Table (sticky header, sort, filter, bulk select, row hover),
Accordion, Tabs, Breadcrumb, Pagination, Dialog, Drawer, Toast, Command palette (`⌘K`), Stepper,
Progress, File upload (drag, progress, replace, version), PDF preview, Empty state, Skeleton,
Error state, Success state.

**Product-specific** — these carry the thesis:

| Component | Behaviour |
|---|---|
| **Citation line** | Mono, `caption`, muted. Sits beneath any generated claim. Never truncated — a half-shown citation is worse than none |
| **Provenance chip** | Wraps a figure. Sourced → subtle success underline; unsourced → danger underline, always with a word |
| **`[●]` mark** | Distinct from empty. Carries a tooltip naming the field that would fill it |
| **Severity row** | Colour + word + rule ID + citation. Four signals; any one alone would be ambiguous |
| **Owner group** | Worklist grouping by who holds the item, with an internal/external distinction |
| **Evidence row** | Status, party, stage, and what it unblocks |

---

## 9. Interaction patterns

- **Always answer three questions on screen:** where am I, what is done, what is next. The stepper
  answers the first two; a single primary action answers the third. Exactly one primary per view.
- **Progressive disclosure.** Dense by default, expandable on demand. This is a professional tool —
  do not hide density behind wizards, but never force it either.
- **Autosave**, with an explicit "saved" state. No save buttons on long forms.
- **Optimistic UI** everywhere except anything that writes to the filing. Those wait for the server,
  because an optimistic success on a legal document is a lie.
- **Keyboard first.** `⌘K` palette, `/` search, `Esc` closes, arrows traverse tables, full tab order.
- **Errors** state what happened, why, and the next action. Never a bare code.

---

## 10. Responsive

Desktop-first — the primary user is a CS or CFO at a monitor — degrading deliberately.

| Breakpoint | Behaviour |
|---|---|
| ≥1440 | Full split-pane workflow, sidebar expanded |
| 1024–1439 | Sidebar collapses to icons; split becomes 60/40 |
| 768–1023 | Single column; preview moves behind a tab |
| <768 | Stacked; tables scroll horizontally inside their card, never the page; stepper becomes a compact progress bar |

The page body never scrolls horizontally. Wide content scrolls inside its own container.

---

## 11. Accessibility — WCAG 2.2 AA

- Contrast ≥ 4.5:1 body, ≥ 3:1 large text and UI boundaries. Every semantic pairing was chosen
  against this, not adjusted to it afterwards.
- Visible `:focus-visible` on every interactive element; never `outline: none` without a replacement.
- Colour is never the sole carrier of meaning (R3).
- Hit targets ≥ 44×44 on touch.
- Semantic landmarks, labelled controls, `aria-live` for validation results, `aria-describedby`
  linking inputs to their hints and errors.
- Respect `prefers-reduced-motion` and `prefers-contrast`.
- Fully operable by keyboard, verified by tabbing the whole flow — not by audit tooling alone.

---

## 12. Performance

Self-hosted variable fonts with `font-display: swap`; tokens as CSS custom properties so theme
switching costs no re-render; virtualised long tables; lazy-loaded PDF preview; skeletons that match
final layout so nothing reflows on load.

---

## Appendix — what this system deliberately rejects

Glassmorphism as a default surface; gradient text; decorative illustration; icon-only actions
without labels; more than one primary action per view; animated severity; and any colour outside the
palette. A tool that produces legal filings should look like it was built by people who read the
regulation, not by people who read a dribbble shot.
