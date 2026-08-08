# DRHP/DAP document generation: typography, logos & signatures

**Status:** Approved, not yet implemented
**Reference material:** `FinalDRHPandDraftAbridge/1. NorspinDRHP.pdf` (504 pages) and `FinalDRHPandDraftAbridge/2. Norspin_Draft_Abridged_Prospectus.pdf` (12 pages) — a real SEBI SME-IPO filing, provided by the user as the ground truth for visual/structural formatting.

## Context

IPO Setu generates two Word documents from an Issuer Data Model: a full Draft Red Herring
Prospectus (DRHP, via `ipo-setu/backend/ipo_setu/docgen/prospectus.py` +
`prospectus_bp.py`, invoked by `generate_prospectus.py`) and a Draft Abridged Prospectus
(DAP, via `docgen/dap.py`, invoked by `generate.py`). Both share low-level helpers in
`docgen/docx_helpers.py`.

The user reviewed generated output against the reference PDFs above and flagged three
problems:

1. Font, size and color don't match the reference.
2. Generated documents still show formatting issues (unspecified — to be found by diffing
   against the reference, not by a specific bug report).
3. Several sections need a logo/image or a signature and none is rendered.

This document specs the fix for all three, informed by:
- Direct extraction of the reference PDFs' typography via PyMuPDF (fonts, sizes, colors,
  fill colors, image placement — see "Reference specification" below).
- A full-file audit of `docgen/*.py` (typography) and of `model.py` / `assets.py` /
  `api.py` / the JSON schema (logo/image/signature infrastructure) — see "Current state"
  below.

## Reference specification (ground truth, extracted from the two PDFs)

| Element | Font | Size | Weight/style | Color | Fill | Alignment |
|---|---|---|---|---|---|---|
| Body paragraph | Calibri | 11pt | regular | `#000000` | — | justified |
| Emphasis / inline bold | Calibri | 11pt | bold | `#000000` | — | — |
| In-chapter sub-heading | Calibri | 11pt | bold + underline | `#000000` | — | left |
| DRHP chapter/SECTION-divider title | Calibri | 16pt | bold | `#000000` | — | centered |
| DAP top-level numbered heading (e.g. "2. Summary of the Industry") | Calibri | 11pt | bold, no underline | `#000000` | — | left |
| TOC title | Calibri | ~16pt | bold + underline | `#000000` | — | centered |
| TOC entries | Calibri | 11pt | bold for Section rows, regular for sub-entries | `#000000` | — | dot-leader to right-aligned page number |
| Footnote / fine print | Calibri | 7–9pt (contextual) | italic | `#000000` | — | — |
| Cover page fields | Calibri | 9pt | bold (labels) / regular (values) | `#000000` | — | — |
| Hyperlink (website URL, email address) | Calibri | matches surrounding text | regular | `#0563C1` | — | — |
| Table header bar | Calibri | 11pt | bold | `#000000` | `#92D050` (Word standard green) | — |
| Full-width section/group banner (e.g. cover field-group headers, in-chapter dividers) | Calibri | 11pt | bold | `#000000` | `#92D050` — same green, same convention as table headers | — |
| Page number (footer) | Calibri | ~9-11pt | bold | `#000000` | — | bottom-right |
| Company logo | — | — | — | — | — | top-right header, every interior page; also cover, larger, centered |

Note: the DRHP and DAP references use genuinely **different** heading scales, confirmed
by direct extraction of both PDFs — this is not an oversight to reconcile. The 504-page
DRHP has a formal SECTION/Chapter structure with 16pt centered titles throughout (e.g.
"SECTION III – INTRODUCTION" and "THE ISSUE" both render at 16pt on p.66 — confirming
that what our code currently treats as two different roles, a "SECTION divider" and a
"chapter title," are in the reference the *same* visual style). The 12-page DAP is a
compact summary whose top-level numbered items (confirmed on p.5: "2. Summary of the
Industry," left-aligned, x-origin ≈39pt) never exceed 11pt bold anywhere in the document.
Matching each document to its *own* reference means these must stay two distinct roles,
not be unified into one shared size.

Note: the reference uses **one** fill convention for every banner-like role — cover
field-group headers ("REGISTERED OFFICE" row), the BRLM/RTA contact-table header, the
bid/issue-period bar, and in-chapter section dividers ("BUSINESS AND/OR KEY INDUSTRY
RELATED LAWS AND REGULATIONS") are all the same green. There is no separate "gray banner"
role anywhere in the reference.

Page size is A4 (595×842pt); left/right text margins ≈72pt (1"); chapter titles begin
≈75pt from top.

**Images confirmed in the reference (real embedded raster images, not placeholders):**
- Cover: QR code (top-left), company wordmark logo (centered), BRLM logo, RTA logo (both
  inside a bordered 4-column table: LOGO / NAME / CONTACT PERSON / TEL & EMAIL).
- Every interior content page: company logo, top-right corner header (confirmed present
  on sampled pages throughout the document, e.g. page 24).

**Signatures are text, not images.** The reference's "DECLARATION" chapter (last chapter,
Section X) renders, inside a bordered table with a green header bar:

```
Signed by the Board of Directors of our Company        <- green header bar, spans both columns

Sd/-                                  Sd/-
_____________________________         _____________________________
(Manoj Saini)                         (Manoj)
Managing Director                     Executive Director
DIN: 08110165                         DIN: 07267810

[... more directors, 2 per row ...]

Signed by the Chief Financial Officer and Company       <- green header bar
Secretary & Compliance Officer of our Company

Sd/-                                  Sd/-
_____________________________         _____________________________
(Amit Singla)                         (Kajal Arora)
Chief Financial Officer               Company Secretary and Compliance Officer
                                       Membership No. A66720

Date: July 27, 2026
Place: Gurugram, Haryana
```

This is the standard Indian legal-drafting convention (signature to be affixed by hand on
the filed copy) — not a scanned-signature-image requirement. Confirmed by the user's
choice in brainstorming: build logo/image support generically (real image if supplied,
placeholder otherwise) and use this text convention for signatures, no image needed there.

## Current state (audit findings, with citations)

### Typography (`docgen/docx_helpers.py`, `dap.py`, `prospectus.py`, `prospectus_bp.py`, `preview.py`)

- **Font is Times New Roman everywhere**, not Calibri — module constant `FONT` at
  `docx_helpers.py:14`, applied to the `Normal` style (`:31`, `:36-42`) and then
  re-applied on every individual run by every helper (`para` `:78`, `title_bar` `:102`,
  `_fill_cell` `:175`, footer `:62`, `asset_frame` `:253/259`, `asset_image` caption
  `:290`).
- **No color is ever set.** `RGBColor` is imported (`:12`) but never instantiated — dead
  import. No hyperlinks exist anywhere (no `w:hyperlink` construction); cross-reference
  sentences like `_xref()` (`dap.py:56-57`) are plain black text.
- **No template is loaded** — the only `Document(...)` call is `Document()` with zero args
  (`docx_helpers.py:25`).
- **Shading is gray-only.** `_shade()` (`docx_helpers.py:184-188`) is used for `title_bar()`
  (`D9D9D9`) and `asset_frame()` (`F2F2F2`). Real data-table headers built by
  `table()`/`_fill_cell()` get bold text only, **no shading at all**.
- **Heading levels are implemented three ways, inconsistently:** DAP's `heading()` helper
  (`docx_helpers.py:86-87`) renders at 10pt; `prospectus.py`'s independent `_chapter()`
  (`:210-214`) renders its 33 numbered chapter titles at 11pt, upper-cased; and
  `prospectus.py`'s separate SECTION-divider style (`:181-183`) renders its 10
  "SECTION I/II/…" headings at 13pt. The reference shows the DRHP's chapter-title and
  SECTION-divider roles as one identical 16pt style (see "Reference specification"
  above) — so this is two DRHP-internal implementations to merge into one, plus DAP's
  separate (and, per the reference, correctly separate) smaller scale. `heading()` is
  imported into `prospectus.py` (line 24) but **never called** — dead import.
- **Sub-heading exists as three separate, unlinked code paths:** `prospectus.py`'s `_sub()`
  (`:217-218`), `dap.py`'s inline `para(bold=True, space_before=4)` calls (8 call sites),
  and assorted ad-hoc inline bold lead-ins (e.g. `prospectus.py:431,1836,1930`). All three
  render the same visual weight today but a fix to one won't propagate to the others.
- Dead `BANNER_PT = 14` constant (`docx_helpers.py:18`, never referenced); the two places
  that need that size hardcode the literal `14` instead (`dap.py:64`, `prospectus.py:267`).
  Similar unnamed literals: footer `Pt(9)` (`docx_helpers.py:61`), TOC/cover titles
  `size=12/13/14` (`prospectus.py:257,183,267`).
- QR caption in `dap.py:196-203` hardcodes the font name as a string literal instead of
  importing `FONT` — would be missed by a naive find-and-replace.
- `preview.py`'s block schema (`:76-150`) has no color/fill field, and its `render()`
  monkey-patches `prospectus.build_prospectus` only (`:170`) — the DAP has no live-preview
  path at all today.

### Logos, images, QR, signatures (`model.py`, `assets.py`, `api.py`, schema, `docgen/*`)

- **Two disconnected "logo" mechanisms exist.** The JSON schema declares
  `identity.logoFile`, `intermediaries.leadManagers[].logoFile`, and
  `intermediaries.registrar.logoFile` (`schemas/issuer-data-model.schema.json:27,587`) —
  **no Python code reads `logoFile`, anywhere.** The mechanism that actually works is a
  separate, code-only `assets` bag (`iss.d["assets"]`) plus a static 15-entry
  `CATALOGUE` in `assets.py:162-244` (`logo.company`, `logo.brlm`, `logo.registrar`,
  `code.qr`, and 11 others) — and `assets` has **no schema definition at all**.
- `assets.py` (340 lines) is an **audit/checklist register only** — it classifies each
  catalogue slot as supplied/partial/generated/outstanding/not_applicable
  (`assets.py:277-295`) but never stores or uploads anything itself.
- No backend file-upload endpoint exists (`api.py` has no `UploadFile`/multipart route);
  the frontend has a generic file input covering all 15 catalogue slots
  (`frontend/app/assets/page.tsx:261`) whose payload persistence wasn't traced further
  (out of scope here — see "Out of scope" below).
- `add_picture` (the real embed) is called in exactly two places: `asset_image()`
  (`docx_helpers.py:281`, used for `logo.company`, facility/product photos, org chart,
  etc. — but **never for `logo.brlm` or `logo.registrar`**, which are registered in the
  catalogue but have no call site — dead catalogue entries) and `dap.py:198` (QR code,
  DAP only).
- `qr_image()` (`docx_helpers.py:224-233`) builds the QR PNG but doesn't embed it itself,
  despite its docstring's claim. `prospectus.py` imports it (line 25) but **never calls
  it** — the DRHP cover has no QR code at all, though `assets.py:179-181` and
  `validation/rules.py:914` both expect one.
- **No repeating page header exists at all** — `new_document()` (`docx_helpers.py:24-44`)
  sets up only a page-number footer. The reference's "logo on every page" has no
  equivalent mechanism to extend; it must be built new.
- A Declaration chapter exists, but **only in the DRHP**
  (`prospectus.py:1548-1571 _ch_declaration`, text from `prospectus_bp.py:633-649`). It
  renders a blank signature line, bare name, designation, and DIN — but no `Sd/-`, no
  parentheses around the name, no membership number for the CS, generic "KMP" grouping
  instead of a CFO/CS-specific one, and no bordered/shaded table. **The DAP has no
  Declaration chapter at all.**
- The Company Secretary has a name (`identity.complianceOfficer.name`,
  `schema.json:28`) but **no membership-number field exists anywhere** in the schema.
- Directors have DIN (`schema.json:324`); KMP entries (`people.kmp[]`,
  `schema.json:340`) have only free-text `{name, designation}` — no field flags a KMP as
  specifically "the CFO."
- Minor bug found in passing: `/api/assets` (`api.py:125-137`) has a stray
  `return cache.memo(...)` that got absorbed into a docstring, so the endpoint works but
  isn't cached like its siblings.

## Design

### 1. Unified typography system

Add one module-level style table in `docx_helpers.py` (extending the existing constants,
not a new file) as the single source of truth for the values in the reference table
above: `FONT = "Calibri"`, `BODY_PT = 11`, `CHAPTER_TITLE_PT = 16`, the existing
`SMALL_PT`/footnote scale kept but rebased under Calibri, `COLOR_BODY = RGBColor(0,0,0)`,
`COLOR_LINK = RGBColor(0x05,0x63,0xC1)`, `FILL_TABLE_HEADER = "92D050"`.

Merge `prospectus.py`'s two internal chapter-heading implementations — `_chapter()`
(11pt, upper-cased) and the separate SECTION-divider style (13pt) — into one
`chapter_title()` helper in `docx_helpers.py`: 16pt bold centered, matching the
reference's single convention for both roles. **Do not** extend this to `dap.py`'s
`heading()`: per the confirmed DAP reference sizing (11pt bold, left-aligned, never
larger anywhere in that 12-page document), `heading()` gets its own distinct treatment —
bumped from its current 10pt to 11pt and switched to Calibri, but staying its own smaller,
left-aligned scale, not merged into `chapter_title()`. Both become named constants in the
same shared table so neither can drift back to a stray literal, without pretending the two
documents share one heading scale when the evidence says they don't.

Replace the three divergent sub-heading code paths (`_sub()` in `prospectus.py`, inline
`para(bold=True, ...)` in `dap.py`, ad-hoc inline bolds) with one shared `sub_heading()`
helper — 11pt bold+underline, matching the DRHP reference's in-chapter sub-heading
convention (e.g. "The Bharatiya Sakshya Adhiniyam, 2023" on p.272) — called everywhere a
sub-heading currently renders in `prospectus.py`. `dap.py`'s existing lettered/inline
sub-item bolds (e.g. "a. Business Overview – Products and Services") adopt the same
helper for consistency, since they play the same structural role one level below a
top-level heading; whether the DAP reference itself underlines this specific lettered
convention wasn't directly confirmed (the DAP reference's own text doesn't necessarily
contain the same lettered breakdown our data model imposes), so the formatting sweep
(part 4) will verify this specific detail against the DAP reference pages and drop the
underline there if it turns out not to match.

Wire `_shade(FILL_TABLE_HEADER)` into **both** `table()`/`_fill_cell()`'s
header-row path **and** `title_bar()` — the reference uses the same green for both roles
(see note above), so `title_bar()` moves from its current gray (`D9D9D9`) to the same
`92D050` used everywhere else. `asset_frame()`'s placeholder-photo shading
(`F2F2F2`, near-white) is left as-is: it has no reference equivalent (the reference is a
finished filing with every image present) and deliberately signals "not yet supplied" to
the preparer — making it look like finished content would defeat that purpose.

Add a `hyperlink_style()` run helper (Calibri, `COLOR_LINK`, underline) and apply it to
actual hyperlinks — website URLs and email addresses, e.g. in the cover/header contact
tables (`identity.website`, compliance-officer/intermediary emails) — matching exactly
where the reference uses blue (confirmed: `www.norspin.com`, `mbd@jawacapital.in`,
`investor.ipo@maashitla.com`, all `#0563C1`; nowhere else). **Correction from an earlier
draft of this spec:** internal cross-references like `_xref()`'s "For further details,
see 'X' on page Y" are *not* blue in the reference — re-checking the extracted data, the
quoted chapter name there renders bold black (e.g. `**"Material Contracts and Documents
for Inspection"** beginning on page 502`), the same as ordinary emphasis, with no color
at all. Applying link-blue to `_xref()` would have introduced a new mismatch rather than
fixed one. Bolding the quoted chapter name inside `_xref()`'s sentence to match exactly
would require splitting that paragraph into multiple runs for a small visual gain; it's
left for the formatting sweep (part 4) to fix if it turns out to matter, rather than
committed to here. Building real clickable Word hyperlink fields with accurate target
page numbers is separately out of scope: it would require the generator to know final
Word pagination, which nothing in this codebase computes today.

Fold in the small pre-existing bugs found during the audit as part of this pass, since
they're in the exact code being touched: remove the dead `BANNER_PT` constant or actually
use it (whichever reads cleaner at the call sites), replace the QR caption's hardcoded
font-name literal with the shared `FONT` constant, and express the footer/TOC/cover-title
sizes as named constants instead of magic numbers.

Extend `preview.py`'s block schema (`:76-150`) with color/fill fields so the browser-based
live preview reflects the new styling, and add a DAP preview path alongside the existing
DRHP-only one (`render()` currently monkey-patches only `prospectus.build_prospectus`).

### 2. Logos, QR, and a running header

**Consolidate on one mechanism.** The `assets` catalogue/bag is the one with working code
(status tracking, embed-with-placeholder-fallback, a generic upload widget already in the
frontend) — keep it as canonical. Remove the three dead `logoFile` fields from the JSON
schema (`identity.logoFile`, `leadManagers[].logoFile`, `registrar.logoFile`) since no
code reads them and leaving them in the schema is actively misleading. Add a proper
`assets` object definition to the schema (map of catalogue id → `{mimeType, data}` or
similar) so this mechanism is documented rather than a silent side channel.

Wire the two dead catalogue entries: `_intermediaries_table` (`prospectus.py:225-234`)
gets `logo.brlm` and `logo.registrar` rendered via `_asset_block` (real image if
supplied, the existing labelled placeholder frame otherwise) in a LOGO column alongside
the existing NAME/CONTACT/TEL columns — matching the reference's cover-page table layout.

Call the already-imported, already-built `qr_image()` from `prospectus.py`'s cover
builder (it's only ever called from `dap.py` today) so the DRHP cover gets a QR code the
same way the DAP already does.

Build a real repeating page header — new code, since none exists today — using
python-docx's `section.header`, with the company logo (from `assets["logo.company"]`)
right-aligned on every interior page, falling back to the company's legal name in text
when no logo is supplied yet. Applied to both the DRHP and the DAP.

Fix the `/api/assets` caching bug found during the audit (the swallowed
`return cache.memo(...)` in `api.py:125-137`) as a small drive-by fix in the same area.

### 3. Signatures / Declaration

Rewrite `_ch_declaration` (`prospectus.py:1548-1571`) to render a bordered "DECLARATION"
table matching the reference: a green header bar per group, "Signed by the Board of
Directors of our Company" (all `people.directors`, one cell per signatory: `Sd/-` / a
blank underscore line / `(Name)` / designation / `DIN: ...`) and "Signed by the Chief
Financial Officer and Company Secretary & Compliance Officer of our Company" (CFO
identified by matching `/chief financial officer|cfo/i` against a KMP's designation
string; CS sourced from `identity.complianceOfficer`, as today).

Add the equivalent Declaration chapter to `dap.py`, which has none today, reusing the same
new rendering helper so the two documents can't drift again the way the old
`heading()`/`_chapter()` split did.

Add one schema field: `identity.complianceOfficer.membershipNumber` (string), so the CS's
line can read "Membership No. ..." like the reference. This is additive and optional —
existing issuer JSON files remain valid without it (it just won't render that line).

### 4. Formatting sweep

After parts 1–3 land, regenerate both documents (DRHP from `data/demo-meridian.json`,
DAP the same), render every page to an image via the existing PyMuPDF-based analysis
approach used during this design's research, and diff structure/spacing/page-breaks/TOC
page-by-page against the two reference PDFs — fixing whatever concretely doesn't match.
This targets the user's "still see a formatting issue" report, which has no specific
repro; the fix is to find it by direct comparison rather than guessing. A few
representative before/after page renders will be shared rather than the full diff.

## Schema changes (summary)

- Remove: `identity.logoFile`, `intermediaries.leadManagers[].logoFile` (via the shared
  `intermediary` `$def`), `intermediaries.registrar.logoFile` — dead, unimplemented.
- Add: `assets` (object, id → `{mimeType, data}`) — documents the mechanism that already
  works in code today.
- Add: `identity.complianceOfficer.membershipNumber` (string, optional).

## Out of scope (explicit non-goals)

- Rebuilding the document on a Word template/theme (`.dotx`) with real named Word styles.
  The current architecture styles every run programmatically; centralizing the constants
  (part 1) fixes the actual reported problems without the larger risk/rework of a
  template-based rearchitecture. Worth revisiting later if Word-native styling
  (find/replace via Word's UI, etc.) becomes a real requirement.
- Real clickable internal Word hyperlinks with accurate target page numbers (see part 1).
- A backend multipart file-upload endpoint. The frontend's existing generic file input
  and however it currently gets images into the `assets` JSON bag is a separate concern
  from rendering; this design only guarantees that *if* an image is present in `assets`,
  it renders correctly (real image or placeholder) — it doesn't change how images get
  into `assets` in the first place.
- Sourcing or fabricating real logo/signature image files. Per the approved brainstorming
  decision, this design makes the pipeline "real-image-ready" (embed if supplied,
  placeholder if not); it does not supply actual Norspin/Meridian/BRLM/RTA artwork.

## Testing approach

- Since the asset-upload round-trip is out of scope (see above) and isn't confirmed
  working end-to-end today, verify logo/QR rendering by injecting a small test PNG
  directly into a **copy** of the demo issuer JSON's `assets` bag (bypassing the frontend
  upload UI entirely) for `logo.company`, `logo.brlm`, and `logo.registrar` — this tests
  the rendering path this design actually changes, independent of upload plumbing it
  doesn't. Also confirm the no-image case still falls back to the placeholder frame
  cleanly (delete the test entry and regenerate).
- Regenerate DRHP and DAP from both existing demo datasets
  (`data/demo-meridian.json`, `data/pragyawan.json`) after each part lands; confirm no
  exceptions and that `validate.py`'s existing checks still pass.
- Spot-check rendered output (PyMuPDF page-image render, same technique used in this
  design's research) against the reference PDF for: font/size/color on body, sub-heading,
  chapter-title, and table-header elements; green fill on table headers; logo presence in
  the running header and on the cover; QR code on the DRHP cover; the Declaration table's
  exact text convention (`Sd/-`, parentheses, DIN/membership line) on both documents.
- Existing test scripts (`tests/coldstart_acceptance.py`, `tests/preview_matches_docx.py`)
  must keep passing; extend `preview_matches_docx.py`'s coverage if it doesn't already
  compare the fields this design adds to the preview schema.
