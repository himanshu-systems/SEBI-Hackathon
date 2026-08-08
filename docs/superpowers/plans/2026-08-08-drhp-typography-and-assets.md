# DRHP/DAP typography, logos & signatures — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the generated DRHP and DAP `.docx` output match the reference Norspin filing's typography (Calibri, correct sizes, correct colors, green banner fill), wire up the logo/QR/running-header and BRLM/RTA-logo infrastructure that currently exists but is dead or missing, and rewrite the Declaration chapter to the reference's real `Sd/-` signature convention — on both documents.

**Architecture:** No new modules. All typography constants and shared drawing primitives live in `ipo_setu/docgen/docx_helpers.py`, already imported by both `dap.py` and `prospectus.py`. Each of those two files keeps its own local wrapper functions (`_chapter`, `_section`, `_sub`, `_declaration_table`, etc.) that call the shared primitives — this duplication is deliberate, not accidental (see Global Constraint #2 below): it is what keeps `ipo_setu/docgen/preview.py`'s monkey-patch-based live preview correct.

**Tech Stack:** Python 3.12 (venv at `ipo-setu/backend/.venv`), python-docx, FastAPI, jsonschema.

## Global Constraints

- Reference material: `FinalDRHPandDraftAbridge/1. NorspinDRHP.pdf` and `FinalDRHPandDraftAbridge/2. Norspin_Draft_Abridged_Prospectus.pdf` (repo root). Full extracted typography spec and current-state audit: `docs/superpowers/specs/2026-08-08-drhp-typography-and-assets-design.md` — read it once before starting; individual tasks below don't re-derive it.
- Demo data for manual/generation testing: `ipo-setu/backend/data/demo-meridian.json` and `data/pragyawan.json`. Run generation scripts from `ipo-setu/backend/` with `source .venv/bin/activate` first.
- **Page geometry (US Letter, 0.55in margins) is explicitly UNCHANGED in this plan.** The reference is A4 with ~1in margins, but every `table()` call across `dap.py`/`prospectus.py` (~30+ call sites) hardcodes column widths in inches that sum to the current `CONTENT_W_IN`; migrating page size would require re-deriving every one of those width arrays or risk tables overflowing the new, narrower content width. This wasn't part of the approved design (which only committed to font/size/color/fill) and is large enough to deserve its own separate decision — do not fold it into this plan.
- **Hard rule — preview parity.** `ipo-setu/backend/ipo_setu/docgen/preview.py` makes `tests/preview_matches_docx.py` pass by monkey-patching drawing primitives *by name, on the calling module's namespace* (`setattr(prospectus, "para", recorder)`, not `setattr(docx_helpers, "para", recorder)` — except for `_fill_cell`/`merge_row`, which are patched directly on `docx_helpers`). Two consequences that matter for every task below:
  1. **Never call `doc.add_table(...)` / `doc.add_paragraph(...)` directly** in new code inside `dap.py` or `prospectus.py`. During preview, `doc` is a `_StubDoc` with no such methods and it will crash. Always go through `table()`, `title_bar()`, `add_group_row()`, `para()`, `footnote()` — the primitives preview already knows how to intercept.
  2. **If you add a keyword argument to a primitive's signature in `docx_helpers.py`** (e.g. `underline=` on `para()`), you must add the same keyword to that primitive's recorder function *inside* `preview.py`'s `render()` (or it will raise `TypeError: got an unexpected keyword argument` the moment preview renders a page that uses it). You do not need to make the recorder *do* anything with the new parameter — `tests/preview_matches_docx.py` only compares text content, never styling — it just must not reject the call.
  3. New functions that need to be shared between `dap.py` and `prospectus.py` (not just constants) must be **duplicated, one copy per file**, each calling that file's own imported `para`/`table`/`title_bar` names. A version centralized in `docx_helpers.py` that calls `docx_helpers.para(...)` internally would call the *unpatched* original even during preview (because `dap.py`/`prospectus.py` import `para` as a copy into their own namespace at import time; patching `docx_helpers.para` afterwards doesn't change what that copy points to). This is why `_addr`/`dap_addr`, `_intermediary_table`/`_intermediaries_table` etc. are already duplicated between the two files — same reason, whether or not it was written down before now.
- After every task that touches `docx_helpers.py`, `dap.py`, `prospectus.py`, or `preview.py`, run both:
  ```bash
  cd ipo-setu/backend && source .venv/bin/activate
  python generate.py data/demo-meridian.json
  python generate_prospectus.py data/demo-meridian.json
  python tests/preview_matches_docx.py
  ```
  All three must succeed (no exception, and `preview_matches_docx.py` must print `OK`) before moving to the next task.
- Task order: **Task 1 must land first** (everything else imports its new constants/parameters). **Task 13 must land last** (it diffs the finished output). Tasks 4, 7 and 8 all edit `prospectus.py`'s `_cover()`/`_intermediaries_table()` — do those three in sequence (4 → 7 → 8), not concurrently, to avoid clobbering each other's edits. Every other task (2, 3, 5, 6, 9, 10, 11, 12) touches disjoint functions/files and can run in any order relative to each other.

---

### Task 1: Typography, color and fill foundation

**Files:**
- Modify: `ipo-setu/backend/ipo_setu/docgen/docx_helpers.py`
- Modify: `ipo-setu/backend/ipo_setu/docgen/preview.py:76-95` (recorder signatures for `para`/`_fill_cell`)
- Test: manual generation + `tests/preview_matches_docx.py` (no new automated test file for this task — it's covered by the existing acceptance/preview tests plus the visual spot-check below)

**Interfaces:**
- Produces: `docx_helpers.FONT = "Calibri"`, `docx_helpers.BODY_PT = 11`, `docx_helpers.HEAD_PT = 11`, `docx_helpers.CHAPTER_TITLE_PT = 16`, `docx_helpers.COLOR_LINK` (an `RGBColor`), `docx_helpers.FILL_TABLE_HEADER = "92D050"`. `para(doc, text, *, size=BODY_PT, bold=False, italic=False, underline=False, align="justify", space_after=3, space_before=0)` — new `underline` kwarg. `_fill_cell(cell, text, *, bold=False, italic=False, underline=False, size=BODY_PT, align="left", color=None)` — new `underline` and `color` kwargs (`color` is an `RGBColor` or `None`). `table(...)` gains `header_shaded: bool = True`.
- Consumes: nothing new (this is the foundation task).

- [ ] **Step 1: Change the constants**

In `ipo-setu/backend/ipo_setu/docgen/docx_helpers.py`, replace:
```python
FONT = "Times New Roman"
BODY_PT = 9.5
SMALL_PT = 7.5
HEAD_PT = 10
BANNER_PT = 14
```
with:
```python
FONT = "Calibri"
BODY_PT = 11
SMALL_PT = 7.5
HEAD_PT = 11
BANNER_PT = 14
CHAPTER_TITLE_PT = 16
COLOR_LINK = RGBColor(0x05, 0x63, 0xC1)
FILL_TABLE_HEADER = "92D050"
```
(`RGBColor` is already imported at the top of the file, from `docx.shared`.)

Update the module docstring's first two lines, which currently describe the old spec:
```python
"""python-docx helpers: page geometry, dense legal-filing tables, footnote paragraphs,
shaded title bars, page-number footer. Styling matches the measured sample spec:
US Letter, Times New Roman, 9.5pt body, 7.5pt table footnotes, narrow margins."""
```
to:
```python
"""python-docx helpers: page geometry, dense legal-filing tables, footnote paragraphs,
shaded title bars, page-number footer. Typography matches the reference SEBI SME DRHP
(see docs/superpowers/specs/2026-08-08-drhp-typography-and-assets-design.md): Calibri,
11pt body, 16pt bold centered chapter titles, #92D050 green banner/table-header fill.
Page geometry (US Letter, narrow margins) is intentionally unchanged from the original
measured sample — see that spec's "Out of scope" section."""
```

- [ ] **Step 2: Add `underline` to `para()` and `color`+`underline` to `_fill_cell()`**

Replace:
```python
def para(doc, text: str, *, size: float = BODY_PT, bold: bool = False, italic: bool = False,
         align: str = "justify", space_after: float = 3, space_before: float = 0):
    p = doc.add_paragraph()
    p.alignment = {
        "left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT, "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
    }[align]
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.space_before = Pt(space_before)
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.italic = italic
    r.font.name = FONT
    return p
```
with:
```python
def para(doc, text: str, *, size: float = BODY_PT, bold: bool = False, italic: bool = False,
         underline: bool = False, align: str = "justify", space_after: float = 3,
         space_before: float = 0):
    p = doc.add_paragraph()
    p.alignment = {
        "left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT, "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
    }[align]
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.space_before = Pt(space_before)
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.italic = italic
    r.font.underline = underline
    r.font.name = FONT
    return p
```

Replace:
```python
def _fill_cell(cell, text: str, *, bold: bool = False, italic: bool = False,
               size: float = BODY_PT, align: str = "left"):
    _tight_cell(cell)
    p = cell.paragraphs[0]
    p.alignment = {
        "left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT, "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
    }[align]
    for j, line in enumerate(str(text).split("\n")):
        if j > 0:
            p.add_run().add_break()
        r = p.add_run(line)
        r.font.bold = bold
        r.font.italic = italic
        r.font.size = Pt(size)
        r.font.name = FONT
```
with:
```python
def _fill_cell(cell, text: str, *, bold: bool = False, italic: bool = False,
               underline: bool = False, size: float = BODY_PT, align: str = "left",
               color: RGBColor | None = None):
    _tight_cell(cell)
    p = cell.paragraphs[0]
    p.alignment = {
        "left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT, "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
    }[align]
    for j, line in enumerate(str(text).split("\n")):
        if j > 0:
            p.add_run().add_break()
        r = p.add_run(line)
        r.font.bold = bold
        r.font.italic = italic
        r.font.underline = underline
        r.font.size = Pt(size)
        r.font.name = FONT
        if color is not None:
            r.font.color.rgb = color
```

- [ ] **Step 3: Green fill on `title_bar()` and on `table()`'s header row**

Replace:
```python
def title_bar(doc, text: str, *, shaded: bool = True):
    """Full-width single-cell bold centered caps bar (section separators in header block)."""
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t)
    cell = t.cell(0, 0)
    cell.width = Inches(CONTENT_W_IN)
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text.upper())
    r.font.bold = True
    r.font.size = Pt(BODY_PT)
    r.font.name = FONT
    if shaded:
        _shade(cell, "D9D9D9")
    _tight_cell(cell)
    return t
```
with (only the shading line changes):
```python
def title_bar(doc, text: str, *, shaded: bool = True):
    """Full-width single-cell bold centered caps bar (section separators in header block).

    Shaded green (FILL_TABLE_HEADER) to match the reference, which uses one fill
    convention for every banner-like role — cover field-group headers, in-chapter
    section dividers and table headers are all the same green, never gray.
    """
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t)
    cell = t.cell(0, 0)
    cell.width = Inches(CONTENT_W_IN)
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text.upper())
    r.font.bold = True
    r.font.size = Pt(BODY_PT)
    r.font.name = FONT
    if shaded:
        _shade(cell, FILL_TABLE_HEADER)
    _tight_cell(cell)
    return t
```

Replace:
```python
def table(doc, headers: list[str], rows: list[list[str]], *,
          widths_in: list[float] | None = None, header_bold: bool = True,
          size: float = BODY_PT, align_cells: list[str] | None = None,
          header_center: bool = True):
    """Bordered dense data table. `rows` cells may be str or (str, dict-of-run-props)."""
    ncols = len(headers) if headers else len(rows[0])
    t = doc.add_table(rows=0, cols=ncols)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t)
    _fix_layout(t, widths_in, ncols)
    if headers:
        cells = t.add_row().cells
        for i, h in enumerate(headers):
            _fill_cell(cells[i], h, bold=header_bold, size=size,
                       align="center" if header_center else "left")
            if widths_in:
                cells[i].width = Inches(widths_in[i])
```
with:
```python
def table(doc, headers: list[str], rows: list[list[str]], *,
          widths_in: list[float] | None = None, header_bold: bool = True,
          size: float = BODY_PT, align_cells: list[str] | None = None,
          header_center: bool = True, header_shaded: bool = True):
    """Bordered dense data table. `rows` cells may be str or (str, dict-of-run-props).

    `header_shaded` defaults to True: the reference greens every table header row.
    """
    ncols = len(headers) if headers else len(rows[0])
    t = doc.add_table(rows=0, cols=ncols)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t)
    _fix_layout(t, widths_in, ncols)
    if headers:
        cells = t.add_row().cells
        for i, h in enumerate(headers):
            _fill_cell(cells[i], h, bold=header_bold, size=size,
                       align="center" if header_center else "left")
            if header_shaded:
                _shade(cells[i], FILL_TABLE_HEADER)
            if widths_in:
                cells[i].width = Inches(widths_in[i])
```
(the rest of `table()` — the body-rows loop — is unchanged; leave it exactly as-is).

- [ ] **Step 4: Wire the dead `BANNER_PT` constant into its two call sites**

`BANNER_PT = 14` is defined but never referenced; two places hardcode the literal `14` instead. Grep to find them:
```bash
grep -n "size=14" ipo-setu/backend/ipo_setu/docgen/dap.py ipo-setu/backend/ipo_setu/docgen/prospectus.py
```
This should show `dap.py:64` (`para(doc, idn.get("legalName", PLACEHOLDER).upper(), size=14, bold=True, ...)`) and `prospectus.py:267` (`para(doc, legal_name.upper(), size=14, bold=True, ...)`). In each, replace `size=14` with `size=BANNER_PT`. `BANNER_PT` is not currently imported into either file — add it to each file's `from .docx_helpers import (...)` line (it's already alphabetically near `BODY_PT`).

- [ ] **Step 5: Update `preview.py`'s `para`/`_fill_cell` recorders to accept the new kwargs**

Per Global Constraint #2. In `ipo-setu/backend/ipo_setu/docgen/preview.py`, replace:
```python
    def para(doc, text, *, size=H.BODY_PT, bold=False, italic=False,
             align="justify", space_after=3, space_before=0):
        blocks.append({"kind": "para", "text": text, "bold": bold, "italic": italic,
                       "align": align, "size": size})
        return None
```
with:
```python
    def para(doc, text, *, size=H.BODY_PT, bold=False, italic=False, underline=False,
             align="justify", space_after=3, space_before=0):
        blocks.append({"kind": "para", "text": text, "bold": bold, "italic": italic,
                       "align": align, "size": size})
        return None
```
and replace:
```python
    def _fill_cell(cell, text, *, bold=False, italic=False, size=H.BODY_PT, align="left"):
        cell.text = str(text)
        cell.bold = bold
```
with:
```python
    def _fill_cell(cell, text, *, bold=False, italic=False, underline=False,
                   size=H.BODY_PT, align="left", color=None):
        cell.text = str(text)
        cell.bold = bold
```
(the new kwargs are accepted and ignored — `tests/preview_matches_docx.py` only ever compares `cell.text`/paragraph text, never color or underline).

Also update the `table` recorder's signature to accept `header_shaded` the same way — replace:
```python
    def table(doc, headers, rows, *, widths_in=None, header_bold=True,
              size=H.BODY_PT, align_cells=None, header_center=True):
```
with:
```python
    def table(doc, headers, rows, *, widths_in=None, header_bold=True,
              size=H.BODY_PT, align_cells=None, header_center=True, header_shaded=True):
```
(no other change needed in that function body).

- [ ] **Step 6: Verify**

```bash
cd ipo-setu/backend && source .venv/bin/activate
python generate.py data/demo-meridian.json
python generate_prospectus.py data/demo-meridian.json
python tests/preview_matches_docx.py
python tests/coldstart_acceptance.py
```
All four must succeed. Then open `out/Meridian-Precision-Components-Limited-DAP.docx` (or convert a page to an image the way this plan's research did, with PyMuPDF) and confirm: body text is Calibri, table headers have a green fill, banner bars (e.g. "DETAILS OF THE ISSUE TO THE PUBLIC") are green not gray.

**Known risk to watch for (not to fix here):** several existing dense tables (e.g. the multi-period financial tables, the litigation matrix) use `size=BODY_PT - 1` or `BODY_PT - 0.5` for tightness; since `BODY_PT` just went from 9.5 to 11, those tables' effective font sizes went up too (8.5→10, 9→10.5), while their `widths_in` arrays were tuned for the old, smaller sizes. Watch for column overflow or wrapped headers in wide tables when you eyeball the output in Step 6 — if you see it, note it for Task 13 (the formatting sweep) rather than patching individual tables now; that task's whole job is finding exactly this class of issue systematically, once every table has actually changed.

- [ ] **Step 7: Commit**

```bash
git add ipo-setu/backend/ipo_setu/docgen/docx_helpers.py ipo-setu/backend/ipo_setu/docgen/preview.py ipo-setu/backend/ipo_setu/docgen/dap.py ipo-setu/backend/ipo_setu/docgen/prospectus.py
git commit -m "feat(docgen): Calibri typography, link color and green table/banner fill

Matches the reference SEBI DRHP: Calibri 11pt body (was Times New Roman
9.5pt), #92D050 green fill on every banner and table header (was gray/
unshaded). Adds underline/color params to para()/_fill_cell() for later
tasks (sub-headings, hyperlink styling) and keeps preview.py's recorders
signature-compatible so the live preview doesn't crash."
```

---

### Task 2: DRHP chapter/section-title and sub-heading unification

**Files:**
- Modify: `ipo-setu/backend/ipo_setu/docgen/prospectus.py:1-26` (imports), `:181-218` (`_section`, `_chapter`, `_sub`)

**Interfaces:**
- Consumes: `docx_helpers.CHAPTER_TITLE_PT` (Task 1), `para(..., underline=...)` (Task 1).
- Produces: no new public names — `_section()`, `_chapter()`, `_sub()` keep their existing signatures; only their internals change, so no other file needs updating.

- [ ] **Step 1: Update the import line**

`prospectus.py` currently imports `HEAD_PT` (used only by the old `_chapter()`) and `heading` (imported but never called — a pre-existing dead import, per the design's audit). Replace:
```python
from .docx_helpers import (BODY_PT, CONTENT_W_IN, HEAD_PT, SMALL_PT, add_group_row,
                           asset_frame, asset_image, footnote, heading, new_document,
                           page_break, para, qr_image, table, title_bar)
```
with:
```python
from .docx_helpers import (BODY_PT, CHAPTER_TITLE_PT, CONTENT_W_IN, SMALL_PT,
                           add_group_row, asset_frame, asset_image, footnote,
                           new_document, page_break, para, qr_image, table, title_bar)
```
(dropped `HEAD_PT` and `heading` — both become unused after Step 2; added `CHAPTER_TITLE_PT`).

- [ ] **Step 2: Merge `_section()` and `_chapter()` onto the same 16pt centered style**

The reference renders "SECTION III – INTRODUCTION" and the individual chapter title "THE ISSUE" (which follows it on the same page) at the identical 16pt bold centered style — there is no size difference between a "SECTION divider" and a "chapter title" in the reference, only in this codebase's current implementation (13pt vs 11pt uppercase). Replace:
```python
def _section(doc, text: str):
    page_break(doc)
    para(doc, text, size=13, bold=True, align="center", space_before=6, space_after=6)
```
with:
```python
def _section(doc, text: str):
    page_break(doc)
    para(doc, text, size=CHAPTER_TITLE_PT, bold=True, align="center", space_before=6, space_after=6)
```
Replace:
```python
def _chapter(doc, iss: Issuer, title: str, num: int | None = None):
    page_break(doc)
    n = CHAPTER_NUM.get(title, num)
    para(doc, f"{n}. {issue_title(iss, title).upper()}", size=HEAD_PT + 1, bold=True,
         align="left", space_before=2, space_after=6)
```
with:
```python
def _chapter(doc, iss: Issuer, title: str, num: int | None = None):
    page_break(doc)
    n = CHAPTER_NUM.get(title, num)
    para(doc, f"{n}. {issue_title(iss, title).upper()}", size=CHAPTER_TITLE_PT, bold=True,
         align="center", space_before=2, space_after=6)
```

- [ ] **Step 3: Underline `_sub()`**

Replace:
```python
def _sub(doc, text: str):
    para(doc, text, size=BODY_PT, bold=True, align="left", space_before=6, space_after=2)
```
with:
```python
def _sub(doc, text: str):
    para(doc, text, size=BODY_PT, bold=True, underline=True, align="left",
         space_before=6, space_after=2)
```

- [ ] **Step 4: Verify**

```bash
cd ipo-setu/backend && source .venv/bin/activate
python generate_prospectus.py data/demo-meridian.json
python tests/preview_matches_docx.py
```
Both must succeed (this task doesn't touch text content, only size/alignment/underline, so `preview_matches_docx.py`'s text-only comparison is unaffected — but run it anyway to be sure nothing else broke). Open the generated DRHP and confirm chapter titles and SECTION dividers are now the same visual size and both centered, and that in-chapter sub-headings (e.g. "Certain Conventions") are underlined.

- [ ] **Step 5: Commit**

```bash
git add ipo-setu/backend/ipo_setu/docgen/prospectus.py
git commit -m "feat(docgen): unify DRHP chapter titles and SECTION dividers at 16pt centered

The reference renders both roles identically; this codebase had them at
13pt and 11pt-uppercase respectively. Also underlines in-chapter
sub-headings to match, and drops two now-dead imports (HEAD_PT, heading)."
```

---

### Task 3: DAP heading scale and shared sub-heading helper

**Files:**
- Modify: `ipo-setu/backend/ipo_setu/docgen/dap.py:210-306` (`_s1_business`)

**Interfaces:**
- Consumes: `docx_helpers.HEAD_PT` (now 11, from Task 1), `docx_helpers.heading()` (unchanged signature), `para(..., underline=...)` (Task 1).
- Produces: `_sub(doc, text)` — new local function in `dap.py`, mirrors `prospectus.py`'s `_sub()` but is a separate copy per Global Constraint #2.

Per the corrected design spec: the DAP's own reference (the 12-page Norspin Abridged Prospectus) never uses anything larger than 11pt bold anywhere in the document — confirmed by direct extraction (its numbered items like "2. Summary of the Industry" on page 5 are 11pt bold, left-aligned, x-origin ≈39pt). `docx_helpers.heading()` already renders at `HEAD_PT`, which Task 1 already bumped from 10 to 11 and switched to Calibri — **no code change is needed in `dap.py` for the top-level numbered headings ("1. Summary of the primary business", etc.); they already pick up the new size automatically.** This task only needs to add the missing sub-heading level.

- [ ] **Step 1: Add a local `_sub()` to `dap.py`**

Add this function near the top of `dap.py`, right after `_xref()` (around line 57):
```python
def _sub(doc, text: str):
    para(doc, text, size=BODY_PT, bold=True, underline=True, align="left",
         space_before=4, space_after=2)
```
(`para` and `BODY_PT` are already imported into `dap.py`.)

- [ ] **Step 2: Replace the inline lettered-heading calls in `_s1_business` with `_sub()`**

Find every call of the shape `para(doc, "<text>", bold=True, align="left", space_before=4)` in `_s1_business`:
```bash
grep -n 'bold=True, align="left", space_before=4)' ipo-setu/backend/ipo_setu/docgen/dap.py
```
As of this plan, that's these seven (line numbers will shift slightly after Step 1's insertion — re-run the grep to confirm before editing):
```python
para(doc, "a. Business Overview – Products and Services", bold=True, align="left", space_before=4)
para(doc, "b. Industries Served and Typical Customers", bold=True, align="left", space_before=4)
para(doc, "c. Segment Reporting and Revenue Contribution", bold=True, align="left", space_before=4)
para(doc, "d. Key Geographies Served", bold=True, align="left", space_before=4)
para(doc, "e. Revenue Concentration Among Top 5 Customers", bold=True, align="left", space_before=4)
para(doc, "f. Key Manufacturing and Other Facilities", bold=True, align="left", space_before=4)
para(doc, "g. Business Strengths and Strategies", bold=True, align="left", space_before=4)
```
Replace each with `_sub(doc, "<same text>")`, e.g.:
```python
_sub(doc, "a. Business Overview – Products and Services")
```
Do **not** touch `para(doc, "Strengths:", bold=True, align="left")` or `para(doc, "Strategies:", bold=True, align="left", space_before=3)` a few lines below — those have a different `space_before` and are a level below these lettered items (labels inside the bullet lists), not the lettered items themselves.

- [ ] **Step 3: Verify**

```bash
cd ipo-setu/backend && source .venv/bin/activate
python generate.py data/demo-meridian.json
python tests/preview_matches_docx.py
```
(`preview_matches_docx.py` only exercises the DRHP path today, not the DAP — it will still pass since this task doesn't touch `prospectus.py` — but generation must succeed with no exception.) Open the generated DAP and confirm the lettered sub-items ("a. Business Overview…") are now bold **and underlined**, same visual weight as the DRHP's in-chapter sub-headings.

- [ ] **Step 4: Commit**

```bash
git add ipo-setu/backend/ipo_setu/docgen/dap.py
git commit -m "feat(docgen): DAP sub-heading helper, matching the DRHP's bold+underline

DAP's own top-level numbered headings already match the reference's 11pt
scale via the HEAD_PT bump in the typography-foundation commit — this
only adds the missing sub-heading level below them."
```

---

### Task 4: Hyperlink color on website/email fields

**Files:**
- Modify: `ipo-setu/backend/ipo_setu/docgen/dap.py:62-84` (`_header_block`), `:176-182` (`_intermediary_table`)
- Modify: `ipo-setu/backend/ipo_setu/docgen/prospectus.py:225-234` (`_intermediaries_table`), `:275-282` (part of `_cover`)

**Interfaces:**
- Consumes: `docx_helpers.COLOR_LINK` (Task 1), `_fill_cell(..., color=...)` (Task 1).

Scope decision (see the design spec's correction): the reference's blue `#0563C1` appears **only** on genuine hyperlinks — the company website and BRLM/RTA email addresses — never on internal cross-references. It does *not* consistently color every email in the reference (the compliance officer's own email renders black there, the BRLM's and RTA's render blue — almost certainly an artifact of how the source Word document was authored, not a deliberate rule). Rather than replicate that inconsistency, this task colors **every** website/email value the same way, consistently, which is more correct than what's in the reference today. It colors the whole cell text (e.g. "Email: x@y.com"), not just the address substring after the label — splitting a label and its value into separately-colored runs within one line is possible but not justified by the size of the visual gain here; if it looks wrong once you can see it rendered, that's exactly the kind of thing Task 13 (the formatting sweep) exists to catch.

- [ ] **Step 1: `dap.py` — `_header_block`'s own office/contact table**

Import `COLOR_LINK` — update:
```python
from .docx_helpers import (BODY_PT, CONTENT_W_IN, SMALL_PT, add_group_row,
                           footnote, heading, new_document, page_break, para,
                           qr_image, table, title_bar)
```
to:
```python
from .docx_helpers import (BODY_PT, COLOR_LINK, CONTENT_W_IN, SMALL_PT,
                           add_group_row, footnote, heading, new_document,
                           page_break, para, qr_image, table, title_bar)
```
In `_header_block`, the `emailtel` and `website` values are plain strings passed into `table(...)`'s `rows`. `table()`'s row cells accept either a bare value or a `(value, {props})` tuple (see `table()`'s body: `if isinstance(val, tuple): val, props = val`). Change:
```python
    emailtel = f"Email: {cp.get('email', idn.get('email', PLACEHOLDER))}\nTelephone: {cp.get('telephone', idn.get('telephone', PLACEHOLDER))}"
    website = idn.get("website", PLACEHOLDER)
```
Leave those two lines as-is (they build plain strings) — instead, change where they're placed into the `rows` list a few lines below. Currently:
```python
    if co:
        table(doc,
              ["REGISTERED OFFICE", "CORPORATE OFFICE", "CONTACT PERSON", "EMAIL AND TELEPHONE", "WEBSITE"],
              [[ro_text, _addr(co), contact, emailtel, website]],
              widths_in=[1.6, 1.6, 1.4, 1.7, 1.1], size=BODY_PT - 0.5)
    else:
        table(doc,
              ["REGISTERED AND CORPORATE OFFICE", "CONTACT PERSON", "EMAIL AND TELEPHONE", "WEBSITE"],
              [[ro_text, contact, emailtel, website]],
              widths_in=[2.4, 1.6, 2.0, 1.4], size=BODY_PT - 0.5)
```
Change the `emailtel` and `website` positions in both row lists to tuples carrying the color prop:
```python
    if co:
        table(doc,
              ["REGISTERED OFFICE", "CORPORATE OFFICE", "CONTACT PERSON", "EMAIL AND TELEPHONE", "WEBSITE"],
              [[ro_text, _addr(co), contact, (emailtel, {"color": COLOR_LINK}), (website, {"color": COLOR_LINK})]],
              widths_in=[1.6, 1.6, 1.4, 1.7, 1.1], size=BODY_PT - 0.5)
    else:
        table(doc,
              ["REGISTERED AND CORPORATE OFFICE", "CONTACT PERSON", "EMAIL AND TELEPHONE", "WEBSITE"],
              [[ro_text, contact, (emailtel, {"color": COLOR_LINK}), (website, {"color": COLOR_LINK})]],
              widths_in=[2.4, 1.6, 2.0, 1.4], size=BODY_PT - 0.5)
```
(This colors the whole "Email: ...\nTelephone: ..." cell blue, including the telephone line — accepted per the scope decision above; a future refinement could split it, not required here.)

- [ ] **Step 2: `dap.py` — `_intermediary_table`**

Current:
```python
def _intermediary_table(doc, items: list[dict]):
    rows = [[it.get("name", PLACEHOLDER) + (f"\n(formerly {it['formerName']})" if it.get("formerName") else ""),
             it.get("contactPerson", PLACEHOLDER),
             f"Email: {it.get('email', PLACEHOLDER)}\nTelephone: {it.get('telephone', PLACEHOLDER)}"]
            for it in items]
    table(doc, ["NAME", "CONTACT PERSON", "EMAIL AND TELEPHONE"], rows,
          widths_in=[3.0, 1.6, 2.8], size=BODY_PT - 0.5)
```
Change to:
```python
def _intermediary_table(doc, items: list[dict]):
    rows = [[it.get("name", PLACEHOLDER) + (f"\n(formerly {it['formerName']})" if it.get("formerName") else ""),
             it.get("contactPerson", PLACEHOLDER),
             (f"Email: {it.get('email', PLACEHOLDER)}\nTelephone: {it.get('telephone', PLACEHOLDER)}",
              {"color": COLOR_LINK})]
            for it in items]
    table(doc, ["NAME", "CONTACT PERSON", "EMAIL AND TELEPHONE"], rows,
          widths_in=[3.0, 1.6, 2.8], size=BODY_PT - 0.5)
```

- [ ] **Step 3: `prospectus.py` — `_intermediaries_table`**

Import `COLOR_LINK` alongside the other names already imported from `docx_helpers` (Task 2 already touched this import line — add `COLOR_LINK` to it).

Current:
```python
def _intermediaries_table(doc, items: list[dict], *, show_reg: bool = True):
    rows = []
    for it in (items or [{}]):
        contact = it.get("contactPerson", PLACEHOLDER)
        et = f"Email: {it.get('email', PLACEHOLDER)}\nTelephone: {it.get('telephone', PLACEHOLDER)}"
        reg = it.get("sebiRegistrationNo", PLACEHOLDER)
        rows.append([it.get("name", PLACEHOLDER), contact, et] + ([reg] if show_reg else []))
    headers = ["Name", "Contact Person", "Email and Telephone"] + (["SEBI Registration No."] if show_reg else [])
    widths = [2.4, 1.5, 2.3, 1.2] if show_reg else [3.0, 1.6, 2.8]
    table(doc, headers, rows, widths_in=widths, size=BODY_PT - 0.5)
```
Change the `et` line's usage — build the row with a tuple for that one cell:
```python
def _intermediaries_table(doc, items: list[dict], *, show_reg: bool = True):
    rows = []
    for it in (items or [{}]):
        contact = it.get("contactPerson", PLACEHOLDER)
        et = f"Email: {it.get('email', PLACEHOLDER)}\nTelephone: {it.get('telephone', PLACEHOLDER)}"
        reg = it.get("sebiRegistrationNo", PLACEHOLDER)
        rows.append([it.get("name", PLACEHOLDER), contact, (et, {"color": COLOR_LINK})]
                    + ([reg] if show_reg else []))
    headers = ["Name", "Contact Person", "Email and Telephone"] + (["SEBI Registration No."] if show_reg else [])
    widths = [2.4, 1.5, 2.3, 1.2] if show_reg else [3.0, 1.6, 2.8]
    table(doc, headers, rows, widths_in=widths, size=BODY_PT - 0.5)
```

- [ ] **Step 4: `prospectus.py` — `_cover`'s own office/contact table**

Current (around line 277-282):
```python
    ro = pbp.dap_addr(idn.get("registeredOffice") or {})
    cp = idn.get("complianceOfficer") or {}
    table(doc,
          ["REGISTERED OFFICE", "CONTACT PERSON", "EMAIL AND TELEPHONE", "WEBSITE"],
          [[ro, f"{cp.get('name', PLACEHOLDER)}\n{cp.get('designation', 'Company Secretary and Compliance Officer')}",
            f"Email: {cp.get('email', idn.get('email', PLACEHOLDER))}\nTelephone: {cp.get('telephone', idn.get('telephone', PLACEHOLDER))}",
            idn.get("website", PLACEHOLDER)]],
          widths_in=[2.4, 1.6, 2.0, 1.4], size=BODY_PT - 0.5)
```
Change to:
```python
    ro = pbp.dap_addr(idn.get("registeredOffice") or {})
    cp = idn.get("complianceOfficer") or {}
    table(doc,
          ["REGISTERED OFFICE", "CONTACT PERSON", "EMAIL AND TELEPHONE", "WEBSITE"],
          [[ro, f"{cp.get('name', PLACEHOLDER)}\n{cp.get('designation', 'Company Secretary and Compliance Officer')}",
            (f"Email: {cp.get('email', idn.get('email', PLACEHOLDER))}\nTelephone: {cp.get('telephone', idn.get('telephone', PLACEHOLDER))}",
             {"color": COLOR_LINK}),
            (idn.get("website", PLACEHOLDER), {"color": COLOR_LINK})]],
          widths_in=[2.4, 1.6, 2.0, 1.4], size=BODY_PT - 0.5)
```

- [ ] **Step 5: Verify**

```bash
cd ipo-setu/backend && source .venv/bin/activate
python generate.py data/demo-meridian.json
python generate_prospectus.py data/demo-meridian.json
python tests/preview_matches_docx.py
```
All three succeed. Open both documents and confirm website/email cells render in blue.

- [ ] **Step 6: Commit**

```bash
git add ipo-setu/backend/ipo_setu/docgen/dap.py ipo-setu/backend/ipo_setu/docgen/prospectus.py
git commit -m "feat(docgen): blue hyperlink color on website/email fields

Matches the reference's confirmed use of #0563C1 for real hyperlinks;
applied consistently to every website/email cell rather than replicating
the reference's own inconsistency (some of its emails are colored, some
aren't, seemingly by accident of authoring)."
```

---

### Task 5: Schema changes — remove dead `logoFile`, document `assets`, add CS membership number

**Files:**
- Modify: `schemas/issuer-data-model.schema.json`

**Interfaces:**
- Produces: `identity.complianceOfficer.membershipNumber` (new optional string field), a documented `assets` root property. Removes `identity.logoFile` and `$defs.intermediary.logoFile` (the latter removal also removes it from every intermediary that references that `$def`: `leadManagers[]`, `registrar`, `marketMaker`, `underwriters[]`, `bankers[]`, `legalCounsel`).

No `additionalProperties: false` exists anywhere in this schema (confirmed by inspection) and no demo data file sets `logoFile` (confirmed: `grep -rn "logoFile" ipo-setu/backend/data/` returns nothing) — so removing these fields cannot break existing data or add validation strictness anywhere.

- [ ] **Step 1: Remove `identity.logoFile`**

In `schemas/issuer-data-model.schema.json`, find (around line 27):
```json
        "logoFile": { "type": "string", "description": "Path/URL to company logo asset" },
```
Delete this line entirely (it sits between the `telephone` and `complianceOfficer` properties under `identity`).

- [ ] **Step 2: Add `membershipNumber` to `complianceOfficer`**

Immediately after (same area, around line 28):
```json
        "complianceOfficer": { "type": "object", "properties": { "name": { "type": "string" }, "designation": { "type": "string", "default": "Company Secretary and Compliance Officer" }, "email": { "type": "string" }, "telephone": { "type": "string" } } }
```
Change to:
```json
        "complianceOfficer": { "type": "object", "properties": { "name": { "type": "string" }, "designation": { "type": "string", "default": "Company Secretary and Compliance Officer" }, "email": { "type": "string" }, "telephone": { "type": "string" }, "membershipNumber": { "type": "string", "description": "ICSI membership number, printed under the CS's signature block in the Declaration chapter" } } }
```

- [ ] **Step 3: Remove `logoFile` from the shared `intermediary` `$def`**

Find (around line 587, inside `$defs.intermediary`):
```json
      "properties": { "name": { "type": "string" }, "formerName": { "type": "string" }, "contactPerson": { "type": "string" }, "email": { "type": "string" }, "telephone": { "type": "string" }, "website": { "type": "string" }, "sebiRegistrationNo": { "type": "string" }, "logoFile": { "type": "string" } }
```
Change to:
```json
      "properties": { "name": { "type": "string" }, "formerName": { "type": "string" }, "contactPerson": { "type": "string" }, "email": { "type": "string" }, "telephone": { "type": "string" }, "website": { "type": "string" }, "sebiRegistrationNo": { "type": "string" } }
```

- [ ] **Step 4: Document the `assets` mechanism as a real root property**

`assets` is currently read by `ipo_setu/assets.py` (`iss.d.get("assets")`) and `prospectus.py`'s `_asset_block()` but has no schema entry at all — it's an undocumented side channel. Add it as a root property. Find the schema's root `"properties": {` block (starts at line 8) and its closing — add a new top-level property alongside `identity`, `offer`, etc. (order doesn't matter to jsonschema; add it right after the `"industry"` property, before the closing brace of `"properties"`). Read the file around that closing brace first:
```bash
grep -n '"industry"' schemas/issuer-data-model.schema.json
```
Insert immediately after that property's closing `},`:
```json
    "assets": {
      "type": "object",
      "description": "Uploaded visual assets, keyed by catalogue id from ipo_setu/assets.py (e.g. 'logo.company', 'logo.brlm', 'code.qr'). Each value is either a single asset object or an array of them, for slots that expect more than one file (e.g. one photo per director).",
      "additionalProperties": {
        "oneOf": [
          { "type": "string", "description": "A data: URL or bare base64 payload" },
          { "type": "object", "properties": { "data": { "type": "string" }, "caption": { "type": "string" } }, "description": "data: URL/base64 payload plus an optional caption" },
          { "type": "array", "items": { "oneOf": [
            { "type": "string" },
            { "type": "object", "properties": { "data": { "type": "string" }, "caption": { "type": "string" } } }
          ] } }
        ]
      }
    },
```

- [ ] **Step 5: Verify**

```bash
cd ipo-setu/backend && source .venv/bin/activate
python3 -c "import json, jsonschema; jsonschema.Draft202012Validator.check_schema(json.load(open('../../schemas/issuer-data-model.schema.json')))"
python3 -c "
from ipo_setu.model import Issuer
Issuer.load('data/demo-meridian.json')
Issuer.load('data/pragyawan.json')
print('both demo files still validate')
"
```
Both must succeed with no exception.

- [ ] **Step 6: Commit**

```bash
git add schemas/issuer-data-model.schema.json
git commit -m "fix(schema): remove dead logoFile fields, document assets, add CS membership no.

logoFile (on identity and every intermediary) was declared but never
read by any code — the assets bag is the mechanism that actually works,
and is now documented instead of being a silent side channel. Adds
complianceOfficer.membershipNumber for the Declaration chapter rewrite."
```

---

### Task 6: Fix the `/api/assets` caching bug

**Files:**
- Modify: `ipo-setu/backend/api.py:125-137`

**Interfaces:** none — internal fix, same request/response shape.

The current code has a malformed docstring that accidentally swallows a `return cache.memo(...)` line as plain text (it's never executed), and defines a `_run()` function whose entire body is that docstring — `_run` is never called at all. The endpoint still works today only because its real logic sits *after* `_run`'s definition, directly in `assets()`'s own body, unmemoized.

- [ ] **Step 1: Replace the endpoint with the same `_run()`/`cache.memo` pattern its siblings use**

Current (`api.py:125-137`):
```python
@app.post("/api/assets")
def assets(payload: dict):
    def _run():
        """The visual assets a real SME DRHP carries, and who is supposed to supply each.
    return cache.memo("assets", payload, _run)

    Measured from the three reference filings: the images cluster in Industry Overview
    (138), Our Business (75), Management (36) and the cover block (22). The `source`
    field is the useful part — it separates what we generate from what only the company
    has, what belongs to an intermediary, and what arrives with the commissioned
    industry report. Body = full issuer JSON."""
    iss = _issuer(payload)
    return assets_mod.to_dict(iss)
```
Replace with:
```python
@app.post("/api/assets")
def assets(payload: dict):
    def _run():
        """The visual assets a real SME DRHP carries, and who is supposed to supply each.

        Measured from the three reference filings: the images cluster in Industry Overview
        (138), Our Business (75), Management (36) and the cover block (22). The `source`
        field is the useful part — it separates what we generate from what only the company
        has, what belongs to an intermediary, and what arrives with the commissioned
        industry report. Body = full issuer JSON."""
        iss = _issuer(payload)
        return assets_mod.to_dict(iss)
    return cache.memo("assets", payload, _run)
```
(Compare against `/api/evidence` a few lines above it in the same file — same shape, same fix.)

- [ ] **Step 2: Verify**

```bash
cd ipo-setu/backend && source .venv/bin/activate
python -m uvicorn api:app --port 8475 &
UVICORN_PID=$!
sleep 2
curl -s -X POST http://localhost:8475/api/assets -H "Content-Type: application/json" -d @data/demo-meridian.json | python3 -m json.tool | head -20
curl -s http://localhost:8475/api/cache/stats
kill "$UVICORN_PID"
```
The POST must return the same JSON shape as before (a `summary`/`sources`/`kinds`/`items` object — check against `assets_mod.to_dict`'s return shape in `ipo_setu/assets.py:323-339`), and `/api/cache/stats` should now show a hit on `"assets"` after calling it a second time with the same payload.

- [ ] **Step 3: Commit**

```bash
git add ipo-setu/backend/api.py
git commit -m "fix(api): /api/assets was never actually cached

The real docstring text had swallowed a \`return cache.memo(...)\` line,
and _run() (with the docstring as its only body) was defined but never
called — the endpoint worked by accident, via unmemoized code that ran
after _run's definition. Restructured to match every other endpoint's
_run()/cache.memo pattern (see /api/evidence just above it)."
```

---

### Task 7: Wire BRLM and RTA logos into the DRHP cover

**Files:**
- Modify: `ipo-setu/backend/ipo_setu/docgen/prospectus.py:225-234` (`_intermediaries_table`), call sites in `_cover` (`:320-323`)

**Interfaces:**
- Consumes: `_asset_block(doc, iss, asset_id, ...)` (already exists, `prospectus.py:153-178`), `assets.BY_ID["logo.brlm"]` / `["logo.registrar"]` (already exist in `ipo_setu/assets.py`, currently never called from anywhere).

`_asset_block` already does exactly the right thing for a missing asset — it renders the labelled placeholder frame via `asset_frame()`, naming who owes it — so wiring these two calls in is enough to get both the "real logo if supplied" and "clean placeholder if not" behavior for free; no new asset-handling logic is needed.

- [ ] **Step 1: Add a logo column to `_intermediaries_table`**

Current:
```python
def _intermediaries_table(doc, items: list[dict], *, show_reg: bool = True):
    rows = []
    for it in (items or [{}]):
        contact = it.get("contactPerson", PLACEHOLDER)
        et = f"Email: {it.get('email', PLACEHOLDER)}\nTelephone: {it.get('telephone', PLACEHOLDER)}"
        reg = it.get("sebiRegistrationNo", PLACEHOLDER)
        rows.append([it.get("name", PLACEHOLDER), contact, (et, {"color": COLOR_LINK})]
                    + ([reg] if show_reg else []))
    headers = ["Name", "Contact Person", "Email and Telephone"] + (["SEBI Registration No."] if show_reg else [])
    widths = [2.4, 1.5, 2.3, 1.2] if show_reg else [3.0, 1.6, 2.8]
    table(doc, headers, rows, widths_in=widths, size=BODY_PT - 0.5)
```
The reference's cover shows the logo *above* the name/contact table, inside its own bordered block (see the design spec's transcription of page 24 / page 1). Rather than adding a logo column to the dense contact table (which would force an awkward image-in-table-cell layout at a narrow column width), render the logo as its own block immediately before the table — matching how `_asset_block` is already used for `logo.company` on the cover (`_cover`, line 256: `_asset_block(doc, iss, "logo.company", width_in=1.6)` — same pattern, reused here). Add a new parameter to carry the asset id:
```python
def _intermediaries_table(doc, iss: Issuer, items: list[dict], *, show_reg: bool = True,
                          logo_asset_id: str | None = None):
    if logo_asset_id:
        _asset_block(doc, iss, logo_asset_id, width_in=1.4)
    rows = []
    for it in (items or [{}]):
        contact = it.get("contactPerson", PLACEHOLDER)
        et = f"Email: {it.get('email', PLACEHOLDER)}\nTelephone: {it.get('telephone', PLACEHOLDER)}"
        reg = it.get("sebiRegistrationNo", PLACEHOLDER)
        rows.append([it.get("name", PLACEHOLDER), contact, (et, {"color": COLOR_LINK})]
                    + ([reg] if show_reg else []))
    headers = ["Name", "Contact Person", "Email and Telephone"] + (["SEBI Registration No."] if show_reg else [])
    widths = [2.4, 1.5, 2.3, 1.2] if show_reg else [3.0, 1.6, 2.8]
    table(doc, headers, rows, widths_in=widths, size=BODY_PT - 0.5)
```
(Note the new `iss: Issuer` parameter — `_asset_block` needs it. This changes the function's call signature, so every call site must be updated — Step 2.)

- [ ] **Step 2: Update both call sites in `_cover`**

Current (`_cover`, around line 320-323):
```python
    title_bar(doc, f"{iss.lm_title}")
    _intermediaries_table(doc, iss.intermediaries.get("leadManagers") or [])
    title_bar(doc, f"REGISTRAR TO THE {iss.offer_word.upper()}")
    _intermediaries_table(doc, [iss.intermediaries.get("registrar") or {}])
```
Change to:
```python
    title_bar(doc, f"{iss.lm_title}")
    _intermediaries_table(doc, iss, iss.intermediaries.get("leadManagers") or [],
                          logo_asset_id="logo.brlm")
    title_bar(doc, f"REGISTRAR TO THE {iss.offer_word.upper()}")
    _intermediaries_table(doc, iss, [iss.intermediaries.get("registrar") or {}],
                          logo_asset_id="logo.registrar")
```

- [ ] **Step 3: Verify**

```bash
cd ipo-setu/backend && source .venv/bin/activate
python generate_prospectus.py data/demo-meridian.json
python tests/preview_matches_docx.py
```
`preview_matches_docx.py`'s `_swapped` patches already include `asset_frame`/`asset_image` (see `preview.py`'s `patches` dict) — since `_intermediaries_table` now calls `_asset_block`, which itself calls `asset_frame`/`asset_image`, no changes to `preview.py` are needed here. Both commands must succeed. Open the generated DRHP and confirm a placeholder frame reading "Lead Manager logo — To be supplied by: the appointed intermediary" now appears above the BRLM contact table (there's no real BRLM logo file in the demo data, so the placeholder path is what you'll see).

- [ ] **Step 4: Verify the *real image* path too, not just the placeholder**

The asset-upload round-trip (frontend → backend → `assets` bag) is out of scope for this plan (see the design spec), so prove the rendering path this task actually changed by injecting a test image directly into a copy of the demo JSON, bypassing the upload UI entirely:
```bash
cd ipo-setu/backend && source .venv/bin/activate
python3 -c "
import json
data = json.load(open('data/demo-meridian.json'))
tiny_png_b64 = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='
data.setdefault('assets', {})['logo.brlm'] = f'data:image/png;base64,{tiny_png_b64}'
data['assets']['logo.registrar'] = f'data:image/png;base64,{tiny_png_b64}'
json.dump(data, open('/tmp/demo-with-logos.json', 'w'))
"
python generate_prospectus.py /tmp/demo-with-logos.json /tmp/with-logos-DRHP.docx
python3 -c "
import zipfile
z = zipfile.ZipFile('/tmp/with-logos-DRHP.docx')
media = [n for n in z.namelist() if n.startswith('word/media/')]
print(f'{len(media)} embedded images:', media)
assert len(media) >= 2, 'expected the BRLM and RTA logo images to be embedded as real pictures'
print('OK — real images embed correctly, not just the placeholder path')
"
```
This must print `OK`. If it doesn't (e.g. the assert fails), the most likely cause is `_asset_block`'s `is_applicable`/`source` check in `ipo_setu/assets.py` treating `logo.brlm`/`logo.registrar` differently than `logo.company` — compare against how `logo.company` already works today before assuming the new wiring is at fault.

- [ ] **Step 5: Commit**

```bash
git add ipo-setu/backend/ipo_setu/docgen/prospectus.py
git commit -m "feat(docgen): render BRLM and RTA logos on the DRHP cover

logo.brlm and logo.registrar were registered in the asset catalogue
(ipo_setu/assets.py) and tracked by the evidence-collection UI, but no
docgen code ever actually rendered them — dead catalogue entries. Reuses
the existing _asset_block (real image if supplied, labelled placeholder
otherwise) already proven by logo.company on the same cover."
```

---

### Task 8: QR code on the DRHP cover

**Files:**
- Modify: `ipo-setu/backend/ipo_setu/docgen/prospectus.py:252-256` (top of `_cover`)

**Interfaces:**
- Consumes: `qr_image(doc, url, caption)` (already imported into `prospectus.py`, already implemented in `docx_helpers.py`, currently called only from `dap.py`).

- [ ] **Step 1: Call `qr_image` and embed it, the same way `dap.py`'s `_preamble` already does**

Current top of `_cover`:
```python
def _cover(doc, iss: Issuer):
    idn = iss.identity
    # Every reference filing opens with the issuer's mark; a cover without one reads
    # as a draft even when the text is complete.
    _asset_block(doc, iss, "logo.company", width_in=1.6)
    para(doc, iss.doc_name.upper(), size=12, bold=True, align="center", space_after=1)
```
Change to:
```python
def _cover(doc, iss: Issuer):
    idn = iss.identity
    buf = qr_image(doc, iss.offer.get("qrCodeUrl", ""),
                   "(Please scan this QR Code to view the Draft Red Herring Prospectus)")
    qr_p = doc.add_paragraph()
    qr_p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    qr_p.add_run().add_picture(buf, width=Inches(0.9))
    # Every reference filing opens with the issuer's mark; a cover without one reads
    # as a draft even when the text is complete.
    _asset_block(doc, iss, "logo.company", width_in=1.6)
    para(doc, iss.doc_name.upper(), size=12, bold=True, align="center", space_after=1)
```
This needs `WD_ALIGN_PARAGRAPH` imported into `prospectus.py` — check first:
```bash
grep -n "WD_ALIGN_PARAGRAPH" ipo-setu/backend/ipo_setu/docgen/prospectus.py
```
It is **not** currently imported there (only `dap.py` and `docx_helpers.py` import it). Add to the top of `prospectus.py`:
```python
from docx.enum.text import WD_ALIGN_PARAGRAPH
```
(alongside the existing `from docx.shared import Inches, Pt` line).

**Note on why this doesn't call `doc.add_paragraph()` unsafely (Global Constraint #1):** `_cover` is called only from `build_prospectus`, which is only ever invoked with a real `doc` from `new_document()` — during preview, `_cover` itself is never called with a real `_StubDoc`, because `preview.py` patches `qr_image` on the `prospectus` module (see its `patches` dict) to a recorder that just appends a note block and does nothing with `doc` — so the `doc.add_paragraph()`/`add_picture` calls immediately after it in real code are the concern. Check: does `preview.py`'s patched `_chapter`/`_section`/etc. ever reach `_cover`'s body at all? Yes — `_cover(doc, iss)` runs for real (unpatched) during preview, since `_cover` itself isn't one of the patched names; only the *primitives it calls* are patched. That means `doc.add_paragraph()` inside `_cover` **would** call the real method on whatever `doc` is — and during preview `doc` is `_StubDoc()`, which has no `add_paragraph`. **This step as drafted above will crash preview rendering.** Use `para()` instead, exactly like every other line in `_cover` does:
```python
def _cover(doc, iss: Issuer):
    idn = iss.identity
    buf = qr_image(doc, iss.offer.get("qrCodeUrl", ""),
                   "(Please scan this QR Code to view the Draft Red Herring Prospectus)")
    # qr_image already returns a ready PNG buffer; embedding still needs a real
    # add_picture call, which only exists on a real python-docx paragraph run, not
    # on anything preview.py can stub — so route through asset_image() instead,
    # which preview.py already patches (see its `patches` dict, "asset_image").
    from .docx_helpers import asset_image
    asset_image(doc, buf.getvalue(), width_in=0.9)
    # Every reference filing opens with the issuer's mark; a cover without one reads
    # as a draft even when the text is complete.
    _asset_block(doc, iss, "logo.company", width_in=1.6)
    para(doc, iss.doc_name.upper(), size=12, bold=True, align="center", space_after=1)
```
Check `asset_image`'s signature in `docx_helpers.py` (`def asset_image(doc, data, caption: str = "", *, width_in: float = 3.0)`) — it expects `data` as either a `data:` URL string or raw bytes, and decodes with `base64.b64decode(data.split(",", 1)[-1])` if given a string, or `bytes(data)` otherwise. `buf.getvalue()` (a `BytesIO`'s contents) is raw PNG bytes, which `bytes(data)` accepts directly — confirm this works in Step 2 below (`asset_image` is already imported into `prospectus.py` per Task 2's updated import line, no new import needed beyond the local one already shown for clarity).

- [ ] **Step 2: Verify**

```bash
cd ipo-setu/backend && source .venv/bin/activate
python generate_prospectus.py data/demo-meridian.json
python tests/preview_matches_docx.py
```
Both must succeed. Open the generated DRHP and confirm a QR code now renders at the top of the cover page, matching the DAP's existing one.

- [ ] **Step 3: Commit**

```bash
git add ipo-setu/backend/ipo_setu/docgen/prospectus.py
git commit -m "feat(docgen): QR code on the DRHP cover, matching the DAP

qr_image() was already imported into prospectus.py but never called —
the DRHP cover had no QR code at all, though the asset catalogue and
validation/rules.py both already expect one. Routes through
asset_image() (not a direct add_picture call) so it stays safe under
preview.py's doc stub."
```

---

### Task 9: Repeating page header with the company logo

**Files:**
- Modify: `ipo-setu/backend/ipo_setu/docgen/docx_helpers.py:1-44` (imports, `new_document`)
- Modify: `ipo-setu/backend/ipo_setu/docgen/dap.py:21-22` (`build_dap`'s call to `new_document()`)
- Modify: `ipo-setu/backend/ipo_setu/docgen/prospectus.py:30-31` (`build_prospectus`'s call to `new_document()`)
- Modify: `ipo-setu/backend/ipo_setu/docgen/preview.py:192-196` (`_StubDoc`)

**Interfaces:**
- Produces: `new_document(iss: "Issuer | None" = None) -> Document` — signature change, default keeps existing no-arg callers working. `_add_running_header(section, iss)` — new, `docx_helpers.py`-local.
- Consumes: `iss.d.get("assets")` (existing `Issuer` accessor, `model.py`), `iss.identity` (existing).

No functions in `dap.py`/`prospectus.py` themselves are patched for this — the change lives entirely inside `new_document()`, and `new_document` itself is *wholesale replaced* by preview.py's `_StubDoc` during preview (see `patches["new_document"] = _StubDoc`), so the running-header logic never executes under preview at all. The only preview-side fix needed is making `_StubDoc`'s constructor tolerate the new argument it will now be called with.

- [ ] **Step 1: Add the `TYPE_CHECKING` import and `_add_running_header`**

At the top of `docx_helpers.py`, add:
```python
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..model import Issuer
```
(place it with the other imports, before the constants block).

Add this new function after `_add_page_number_footer` (around line 63):
```python
def _add_running_header(section, iss: "Issuer | None") -> None:
    """Company logo, right-aligned, on every page after the cover.

    The cover carries its own larger centered logo as page content (see
    prospectus._cover / dap._header_block), so a running header there would only
    duplicate it — hence "different first page", with the first page's header left
    blank. Falls back to the company's legal name in text if no logo is registered
    yet, so the header is never empty once an issuer exists.
    """
    section.different_first_page_header_footer = True
    section.first_page_header.paragraphs[0].text = ""
    header_para = section.header.paragraphs[0]
    header_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    if iss is None:
        return
    files = (iss.d.get("assets") or {}).get("logo.company")
    src = None
    if isinstance(files, list) and files:
        first = files[0]
        src = first.get("data") if isinstance(first, dict) else first
    elif isinstance(files, dict):
        src = files.get("data")
    elif isinstance(files, str):
        src = files
    if src:
        try:
            import base64
            import io
            raw = base64.b64decode(src.split(",", 1)[-1]) if isinstance(src, str) else bytes(src)
            header_para.add_run().add_picture(io.BytesIO(raw), width=Inches(1.1))
            return
        except Exception:
            pass  # fall through to the text fallback below
    name = (iss.identity.get("legalName") or "").strip().upper()
    if name:
        run = header_para.add_run(name)
        run.font.name = FONT
        run.font.size = Pt(9)
        run.font.bold = True
```

- [ ] **Step 2: Thread `iss` through `new_document`**

Replace:
```python
def new_document() -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(PAGE_W_IN), Inches(PAGE_H_IN)
    sec.left_margin = sec.right_margin = Inches(MARGIN_IN)
    sec.top_margin, sec.bottom_margin = Inches(0.5), Inches(0.55)
    style = doc.styles["Normal"]
    style.font.name = FONT
    style.font.size = Pt(BODY_PT)
    style.paragraph_format.space_after = Pt(3)
    style.paragraph_format.space_before = Pt(0)
    # ensure east-asian fallback also uses the font
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs"):
        rfonts.set(qn(attr), FONT)
    _add_page_number_footer(sec)
    return doc
```
with:
```python
def new_document(iss: "Issuer | None" = None) -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(PAGE_W_IN), Inches(PAGE_H_IN)
    sec.left_margin = sec.right_margin = Inches(MARGIN_IN)
    sec.top_margin, sec.bottom_margin = Inches(0.5), Inches(0.55)
    style = doc.styles["Normal"]
    style.font.name = FONT
    style.font.size = Pt(BODY_PT)
    style.paragraph_format.space_after = Pt(3)
    style.paragraph_format.space_before = Pt(0)
    # ensure east-asian fallback also uses the font
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs"):
        rfonts.set(qn(attr), FONT)
    _add_page_number_footer(sec)
    _add_running_header(sec, iss)
    return doc
```

- [ ] **Step 3: Update both call sites**

In `dap.py`, `build_dap` currently starts:
```python
def build_dap(iss: Issuer, out_path: str, *, use_ai_narrative: bool = False) -> str:
    doc = new_document()
```
Change to `doc = new_document(iss)`.

In `prospectus.py`, `build_prospectus` currently starts:
```python
def build_prospectus(iss: Issuer, out_path: str, *, use_ai_narrative: bool = False) -> str:
    doc = new_document()
```
Change to `doc = new_document(iss)`.

- [ ] **Step 4: Fix `preview.py`'s `_StubDoc` to accept the new argument**

Current:
```python
class _StubDoc:
    """Stands in for the Document. Every helper that would touch it is patched, so
    the only method that survives to be called is save()."""
    def save(self, path):        # the caller ends with doc.save(out_path)
        return None
```
Change to:
```python
class _StubDoc:
    """Stands in for the Document. Every helper that would touch it is patched, so
    the only method that survives to be called is save()."""
    def __init__(self, iss=None):
        pass

    def save(self, path):        # the caller ends with doc.save(out_path)
        return None
```
(`patches["new_document"] = _StubDoc` means `new_document(iss)` becomes `_StubDoc(iss)` during preview — without this `__init__`, that call raises `TypeError: _StubDoc() takes no arguments`.)

- [ ] **Step 5: Verify**

```bash
cd ipo-setu/backend && source .venv/bin/activate
python generate.py data/demo-meridian.json
python generate_prospectus.py data/demo-meridian.json
python tests/preview_matches_docx.py
python tests/coldstart_acceptance.py
```
All four must succeed. Open both generated documents: page 1 (cover) should have **no** running header (it already has its own big logo as content); page 2 onward should show either the company logo or "MERIDIAN PRECISION COMPONENTS LIMITED" right-aligned at the top.

**Note:** setting `different_first_page_header_footer = True` also splits the *footer* into first-page vs. rest (it's one flag covering the pair) — this plan does not populate `section.first_page_footer`, so the cover page will now have no page-number footer either. This matches common real-world DRHP practice (cover pages usually don't carry a page number) but wasn't independently confirmed against the reference PDF's page 1 specifically. If Task 13's visual diff shows the reference *does* number its cover, add a `_add_page_number_footer`-equivalent call for `section.first_page_footer` there — don't guess now.

- [ ] **Step 6: Verify the *real logo* path too, not just the text fallback**

`demo-meridian.json` has no `assets.logo.company` entry, so Step 5 only proved the text-fallback branch. Prove the image branch the same way Task 7 did:
```bash
cd ipo-setu/backend && source .venv/bin/activate
python3 -c "
import json
data = json.load(open('data/demo-meridian.json'))
tiny_png_b64 = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='
data.setdefault('assets', {})['logo.company'] = f'data:image/png;base64,{tiny_png_b64}'
json.dump(data, open('/tmp/demo-with-logo.json', 'w'))
"
python generate.py /tmp/demo-with-logo.json /tmp/with-logo-DAP.docx
python3 -c "
import zipfile
z = zipfile.ZipFile('/tmp/with-logo-DAP.docx')
media = [n for n in z.namelist() if n.startswith('word/media/')]
print(f'{len(media)} embedded images:', media)
assert len(media) >= 1, 'expected the running-header logo to be embedded as a real picture'
print('OK — running header embeds a real logo when one is supplied')
"
```
This must print `OK`.

- [ ] **Step 7: Commit**

```bash
git add ipo-setu/backend/ipo_setu/docgen/docx_helpers.py ipo-setu/backend/ipo_setu/docgen/dap.py ipo-setu/backend/ipo_setu/docgen/prospectus.py ipo-setu/backend/ipo_setu/docgen/preview.py
git commit -m "feat(docgen): repeating page header with the company logo

No header mechanism existed at all before this — only a page-number
footer. The cover page suppresses it (different-first-page) since the
cover already carries its own larger logo as content. Falls back to the
company's legal name in text when no logo asset is registered yet."
```

---

### Task 10: Declaration chapter rewrite (DRHP) — the `Sd/-` convention

**Files:**
- Modify: `ipo-setu/backend/ipo_setu/docgen/prospectus.py:1-27` (imports), `:1548-1571` (`_ch_declaration`)

**Interfaces:**
- Produces: `_declaration_table(doc, iss)` — new, `prospectus.py`-local (will be duplicated in `dap.py` by Task 11, per Global Constraint #2 — that's expected, not an oversight).
- Consumes: `docx_helpers.FILL_TABLE_HEADER` is *not* needed directly here — shading comes for free through `title_bar()`, which Task 1 already made green.

- [ ] **Step 1: Add `import re` to `prospectus.py`**

Not currently imported. Add near the top, with the other standard-library-adjacent imports (there aren't any stdlib imports currently — add `import re` as the first line after `from __future__ import annotations`).

- [ ] **Step 2: Replace `_ch_declaration`**

Current (`prospectus.py:1548-1571`):
```python
def _ch_declaration(doc, iss: Issuer):
    _chapter(doc, iss, "Declaration", 33)
    for p in pbp.declaration(iss):
        para(doc, p)
    # A real filing repeats the declaration once per signatory, each with its own signature block,
    # rather than listing the signatories in a single table.
    city = (iss.identity.get("registeredOffice") or {}).get("city", PLACEHOLDER)
    signers = [(d.get("name", PLACEHOLDER), d.get("designation", PLACEHOLDER), d.get("din"))
               for d in (iss.people.get("directors") or [])]
    for k in (iss.people.get("kmp") or []):
        signers.append((k.get("name", PLACEHOLDER), k.get("designation", PLACEHOLDER), None))
    if not signers:
        para(doc, f"The signatories to this declaration are {PLACEHOLDER}.")
        return
    for nm, desig, din in signers:
        para(doc, "SIGNED BY THE DIRECTOR OF OUR COMPANY" if din
             else "SIGNED BY THE KEY MANAGERIAL PERSONNEL OF OUR COMPANY",
             bold=True, align="left", space_before=10, space_after=6)
        para(doc, "____________________________", align="left", space_after=1)
        para(doc, nm, bold=True, align="left", space_after=1)
        para(doc, desig, align="left", space_after=1)
        if din:
            para(doc, f"DIN: {din}", align="left", space_after=1)
        para(doc, f"Place: {city}    Date: {pbp._draft(iss)}", align="left", space_after=2)
```
Replace with:
```python
def _ch_declaration(doc, iss: Issuer):
    _chapter(doc, iss, "Declaration", 33)
    for p in pbp.declaration(iss):
        para(doc, p)
    _declaration_table(doc, iss)


#: Matches "Chief Financial Officer" or a bare "CFO" in a KMP's free-text designation.
#: people.kmp has no dedicated CFO flag (schema.json:340 — just {name, designation}),
#: so this is the only way to single one out for the reference's CFO+CS signature group.
_CFO_RE = re.compile(r"chief financial officer|\bcfo\b", re.IGNORECASE)


def _declaration_table(doc, iss: Issuer):
    """The reference's own signature convention: 'Sd/-', a blank line, the signatory's
    '(Name)', designation, and DIN or membership number — never a scanned signature
    image. Grouped exactly as the reference groups it: the Board of Directors in one
    bordered block, the CFO and Company Secretary in a second."""
    directors = [(d.get("name", PLACEHOLDER), d.get("designation", PLACEHOLDER), d.get("din"))
                 for d in (iss.people.get("directors") or [])]
    cfo = next((k for k in (iss.people.get("kmp") or [])
                if _CFO_RE.search(k.get("designation", ""))), None)
    cs = iss.identity.get("complianceOfficer") or {}
    if not directors and not cfo and not cs.get("name"):
        para(doc, f"The signatories to this declaration are {PLACEHOLDER}.")
        return

    def block(nm: str, desig: str, extra: str | None = None) -> str:
        lines = ["Sd/-", "____________________________", f"({nm})", desig]
        if extra:
            lines.append(extra)
        return "\n".join(lines)

    if directors:
        title_bar(doc, "Signed by the Board of Directors of our Company")
        pairs = [directors[i:i + 2] for i in range(0, len(directors), 2)]
        rows = []
        for pair in pairs:
            row = [block(nm, desig, f"DIN: {din}" if din else None) for nm, desig, din in pair]
            if len(pair) == 1:
                row.append("")
            rows.append(row)
        table(doc, [], rows, widths_in=[CONTENT_W_IN / 2, CONTENT_W_IN / 2])
        para(doc, "", space_after=4)

    if cfo or cs.get("name"):
        title_bar(doc, "Signed by the Chief Financial Officer and Company Secretary "
                       "& Compliance Officer of our Company")
        cfo_cell = (block(cfo.get("name", PLACEHOLDER), cfo.get("designation", "Chief Financial Officer"))
                    if cfo else "")
        cs_extra = f"Membership No. {cs['membershipNumber']}" if cs.get("membershipNumber") else None
        cs_cell = (block(cs.get("name", PLACEHOLDER),
                         cs.get("designation", "Company Secretary and Compliance Officer"), cs_extra)
                   if cs.get("name") else "")
        table(doc, [], [[cfo_cell, cs_cell]], widths_in=[CONTENT_W_IN / 2, CONTENT_W_IN / 2])
        para(doc, "", space_after=4)

    city = (iss.identity.get("registeredOffice") or {}).get("city", PLACEHOLDER)
    para(doc, f"Date: {pbp._draft(iss)}", bold=True, align="left", space_before=4, space_after=1)
    para(doc, f"Place: {city}", bold=True, align="left", space_after=2)
```

Why `table(doc, [], rows, ...)` (empty `headers`) rather than a `doc.add_table()` call or a merged header cell inside the table: `table()` is one of the primitives `preview.py` already patches by name on the `prospectus` module, so it's the only table-drawing entry point that stays safe under preview (Global Constraint #1). Passing `headers=[]` skips the header-row block in the real implementation entirely (`if headers:` is falsy) — you get exactly two rows of plain signature-block cells, with the green group banner supplied separately by `title_bar()` immediately above, which is the same "banner, then a table" idiom already used everywhere else in this file (e.g. `title_bar(doc, f"{iss.lm_title}")` followed by `_intermediaries_table(...)`).

- [ ] **Step 3: Verify**

```bash
cd ipo-setu/backend && source .venv/bin/activate
python generate_prospectus.py data/demo-meridian.json
python tests/preview_matches_docx.py
```
Both must succeed. Open the generated DRHP's Declaration chapter and confirm: a green "Signed by the Board of Directors of our Company" banner, a two-column table with `Sd/-` / blank line / `(Name)` / designation / `DIN: ...` per director, a second green banner for CFO/CS, and their equivalent blocks (the demo data may not have a KMP entry matching "Chief Financial Officer" — if so, that half of the CFO/CS row will render empty, which is correct: the code only renders what the data actually supports, same principle as everywhere else in this document).

- [ ] **Step 4: Commit**

```bash
git add ipo-setu/backend/ipo_setu/docgen/prospectus.py
git commit -m "feat(docgen): rewrite the DRHP Declaration chapter to the Sd/- convention

Matches the reference exactly: 'Sd/-' + blank line + '(Name)' + designation
+ DIN/membership number, in a bordered, green-bannered table grouped by
Board of Directors and CFO+Company Secretary — not the previous ungrouped,
unbordered plain-paragraph signature blocks."
```

---

### Task 11: Declaration chapter — add to the DAP (currently has none)

**Files:**
- Modify: `ipo-setu/backend/ipo_setu/docgen/dap.py:1-44` (imports, `build_dap`), add new functions after `_s12_litigation` (around line 670)

**Interfaces:**
- Consumes: `prospectus_bp.declaration(iss) -> list[str]` (pure text function, already exists, safe to import directly — see Global Constraint #2's distinction: text-returning functions have no monkey-patch entanglement, only docx-*writing* functions do).
- Produces: `_s13_declaration(doc, iss)`, `_declaration_table(doc, iss)` — new, `dap.py`-local (intentionally a separate copy from Task 10's `prospectus.py` version, calling `dap.py`'s own imported `para`/`table`/`title_bar`).

- [ ] **Step 1: Add `import re` and the cross-module text import**

Add `import re` as the first line after `from __future__ import annotations`.

Add to `dap.py`'s imports (it currently has `from . import prospectus_bp` — check first):
```bash
grep -n "prospectus_bp" ipo-setu/backend/ipo_setu/docgen/dap.py
```
It is not currently imported. Add, alongside the existing `from .. import boilerplate as bp` line:
```python
from .prospectus_bp import _draft, declaration as _declaration_text
```

- [ ] **Step 2: Add `_s13_declaration` and `_declaration_table`**

Add after `_s12_litigation` (before the `_closing` function, around line 670-672):
```python
_CFO_RE = re.compile(r"chief financial officer|\bcfo\b", re.IGNORECASE)


def _s13_declaration(doc, iss: Issuer):
    heading(doc, "13. Declaration")
    for p in _declaration_text(iss):
        para(doc, p)
    _declaration_table(doc, iss)


def _declaration_table(doc, iss: Issuer):
    """The reference's own signature convention: 'Sd/-', a blank line, the signatory's
    '(Name)', designation, and DIN or membership number — never a scanned signature
    image. This is a deliberate near-duplicate of prospectus.py's function of the same
    name, not an oversight: preview.py's live-preview test only ever monkey-patches
    para/table/title_bar on the module that calls them, so a version centralized in
    docx_helpers.py would silently bypass that patch. See this plan's Global
    Constraints and every other duplicated dap.py/prospectus.py pair (_addr/dap_addr,
    _intermediary_table/_intermediaries_table) for the same reason."""
    directors = [(d.get("name", PLACEHOLDER), d.get("designation", PLACEHOLDER), d.get("din"))
                 for d in (iss.people.get("directors") or [])]
    cfo = next((k for k in (iss.people.get("kmp") or [])
                if _CFO_RE.search(k.get("designation", ""))), None)
    cs = iss.identity.get("complianceOfficer") or {}
    if not directors and not cfo and not cs.get("name"):
        para(doc, f"The signatories to this declaration are {PLACEHOLDER}.")
        return

    def block(nm: str, desig: str, extra: str | None = None) -> str:
        lines = ["Sd/-", "____________________________", f"({nm})", desig]
        if extra:
            lines.append(extra)
        return "\n".join(lines)

    if directors:
        title_bar(doc, "Signed by the Board of Directors of our Company")
        pairs = [directors[i:i + 2] for i in range(0, len(directors), 2)]
        rows = []
        for pair in pairs:
            row = [block(nm, desig, f"DIN: {din}" if din else None) for nm, desig, din in pair]
            if len(pair) == 1:
                row.append("")
            rows.append(row)
        table(doc, [], rows, widths_in=[CONTENT_W_IN / 2, CONTENT_W_IN / 2])
        para(doc, "", space_after=4)

    if cfo or cs.get("name"):
        title_bar(doc, "Signed by the Chief Financial Officer and Company Secretary "
                       "& Compliance Officer of our Company")
        cfo_cell = (block(cfo.get("name", PLACEHOLDER), cfo.get("designation", "Chief Financial Officer"))
                    if cfo else "")
        cs_extra = f"Membership No. {cs['membershipNumber']}" if cs.get("membershipNumber") else None
        cs_cell = (block(cs.get("name", PLACEHOLDER),
                         cs.get("designation", "Company Secretary and Compliance Officer"), cs_extra)
                   if cs.get("name") else "")
        table(doc, [], [[cfo_cell, cs_cell]], widths_in=[CONTENT_W_IN / 2, CONTENT_W_IN / 2])
        para(doc, "", space_after=4)

    city = (iss.identity.get("registeredOffice") or {}).get("city", PLACEHOLDER)
    para(doc, f"Date: {_draft(iss)}", bold=True, align="left", space_before=4, space_after=1)
    para(doc, f"Place: {city}", bold=True, align="left", space_after=2)
```
(`_draft(iss)` — `fmt_date_long((iss.offer.get("documentDates") or {}).get("draftDate"))` — is a small pure helper in `prospectus_bp.py`, imported as `_draft` in Step 1 below alongside `declaration`. Safe to import directly for the same reason `declaration()` is: it returns a string, touches no docx primitive.)

- [ ] **Step 3: Call it from `build_dap`**

Current:
```python
def build_dap(iss: Issuer, out_path: str, *, use_ai_narrative: bool = False) -> str:
    doc = new_document(iss)
    narr = None
    if use_ai_narrative:
        from ..ai import narrative as narrative_mod
        narr = narrative_mod.draft(iss)
    _header_block(doc, iss)
    page_break(doc)
    _preamble(doc, iss)
    _s1_business(doc, iss, narr)
    _s2_industry(doc, iss)
    _s3_promoters(doc, iss)
    _s4_objects(doc, iss)
    _s5_shareholding(doc, iss)
    _s6_financials(doc, iss)
    _s7_kpis(doc, iss)
    _s8_risks(doc, iss, narr)
    _s9_waca(doc, iss)
    _s10_board(doc, iss)
    _s11_auditor(doc, iss)
    _s12_litigation(doc, iss)
    _closing(doc, iss)
    doc.save(out_path)
    return out_path
```
(the `new_document(iss)` line already reflects Task 9's change — if Task 9 hasn't landed yet when you do this task, it'll still read `new_document()`; either is fine, this task doesn't depend on Task 9). Add the new call right before `_closing`:
```python
    _s12_litigation(doc, iss)
    _s13_declaration(doc, iss)
    _closing(doc, iss)
```

- [ ] **Step 4: Verify**

```bash
cd ipo-setu/backend && source .venv/bin/activate
python generate.py data/demo-meridian.json
python tests/preview_matches_docx.py
python tests/coldstart_acceptance.py
```
All three must succeed (the DAP has no preview path yet — that's Task 12 — so `preview_matches_docx.py` is unaffected by this task; it still only exercises the DRHP). Open the generated DAP and confirm section 13 now renders the same `Sd/-` declaration table as the DRHP's.

- [ ] **Step 5: Commit**

```bash
git add ipo-setu/backend/ipo_setu/docgen/dap.py
git commit -m "feat(docgen): add a Declaration chapter to the DAP (previously had none)

Reuses prospectus_bp's declaration()/_draft() text helpers directly
(safe — they're pure functions, not docx primitives) but keeps its own
copy of the table-drawing _declaration_table, for the same preview-
patching reason every other dap.py/prospectus.py pair is duplicated."
```

---

### Task 12: DAP live-preview path

**Files:**
- Modify: `ipo-setu/backend/ipo_setu/docgen/preview.py` (add `render_dap`)
- Modify: `ipo-setu/backend/api.py` (add `/api/preview/dap`)
- Create: `ipo-setu/backend/tests/preview_matches_dap_docx.py`

**Interfaces:**
- Produces: `preview.render_dap(iss: Issuer, *, use_ai_narrative: bool = False) -> dict[str, Any]` (same return shape as `render()`: `{"blocks": [...], "chapters": [...]}`). `POST /api/preview/dap`.
- Consumes: `dap.build_dap` (existing), the same `_Table`/`_Cell`/`_Row`/`_swapped`/`_Sink` scaffolding already defined in `preview.py` (fully reusable — none of it is DRHP-specific).

`dap.py` imports a smaller primitive set than `prospectus.py` (no `_section`/`_chapter`/`asset_frame`/`asset_image` — the DAP has no asset blocks of its own, only the QR code), so `render_dap`'s patch dict is a subset of `render()`'s.

- [ ] **Step 1: Add `render_dap` to `preview.py`**

Add this function after `render()` (after its closing, around line 178), reusing the exact same recorder closures already defined inside `render()` isn't possible without refactoring (they're local to that function) — so this defines its own copies rather than risk changing the existing, test-critical `render()`:
```python
from . import dap as D


def render_dap(iss: Issuer, *, use_ai_narrative: bool = False) -> dict[str, Any]:
    """Same principle as render(), for the Draft Abridged Prospectus: run the real
    dap.build_dap against a recording sink instead of a .docx writer."""
    blocks: list[dict[str, Any]] = []
    tables: list[_Table] = []

    def para(doc, text, *, size=H.BODY_PT, bold=False, italic=False, underline=False,
             align="justify", space_after=3, space_before=0):
        blocks.append({"kind": "para", "text": text, "bold": bold, "italic": italic,
                       "align": align, "size": size})
        return None

    def footnote(doc, text, *, italic=False):
        blocks.append({"kind": "note", "text": text, "italic": italic})
        return None

    def heading(doc, text, *, size=H.HEAD_PT, space_before=8):
        blocks.append({"kind": "heading", "text": text, "size": size})
        return None

    def title_bar(doc, text, *, shaded=True):
        blocks.append({"kind": "bar", "text": str(text).upper()})
        t = _Table(1)
        tables.append(t)
        return t

    def table(doc, headers, rows, *, widths_in=None, header_bold=True,
              size=H.BODY_PT, align_cells=None, header_center=True, header_shaded=True):
        ncols = len(headers) if headers else (len(rows[0]) if rows else 1)
        t = _Table(ncols)
        t.headers = list(headers or [])
        for row in rows:
            r = t.add_row()
            for i, val in enumerate(row):
                if isinstance(val, tuple):
                    val = val[0]
                if i < len(r.cells):
                    r.cells[i].text = str(val)
        idx = len(blocks)
        blocks.append({"kind": "table", "headers": t.headers, "rows": []})
        tables.append(t)
        t._block_idx = idx                                  # type: ignore[attr-defined]
        return t

    def add_group_row(t, text, *, bold=True, size=H.BODY_PT):
        r = t.add_row()
        r.cells[0].text = text
        r.cells[0].bold = True
        return r.cells[0]

    def page_break(doc):
        blocks.append({"kind": "break"})

    def qr_image(doc, url, caption, *, size_in=1.1):
        blocks.append({"kind": "note", "text": caption, "italic": True})

    def _fill_cell(cell, text, *, bold=False, italic=False, underline=False,
                   size=H.BODY_PT, align="left", color=None):
        cell.text = str(text)
        cell.bold = bold

    patches = {
        "para": para, "footnote": footnote, "heading": heading, "title_bar": title_bar,
        "table": table, "add_group_row": add_group_row, "page_break": page_break,
        "qr_image": qr_image, "new_document": _StubDoc,
    }

    with _swapped(D, patches), _swapped(H, {"_fill_cell": _fill_cell}):
        D.build_dap(iss, _Sink(), use_ai_narrative=use_ai_narrative)

    for t in tables:
        i = getattr(t, "_block_idx", None)
        if i is not None:
            blocks[i] = t.as_block()

    return {"blocks": blocks, "chapters": []}
```
Note: `_swapped(H, {"_fill_cell": _fill_cell})` here does **not** include `merge_row` — check whether `dap.py` ever calls `merge_row` at all:
```bash
grep -n "merge_row" ipo-setu/backend/ipo_setu/docgen/dap.py
```
If that returns nothing, the omission above is correct as written. If it does show a call, add `"merge_row": merge_row` to that `_swapped(H, ...)` dict too, reusing `render()`'s existing `merge_row` recorder closure (copy its definition from `render()` into `render_dap()` the same way the others above were copied).

- [ ] **Step 2: Add the API endpoint**

In `api.py`, add after `preview_prospectus` (the last function in the file):
```python
@app.post("/api/preview/dap")
def preview_dap(payload: dict, ai: bool = False):
    """The Draft Abridged Prospectus as structured blocks, for on-screen reading.

    Same guarantee as /api/preview/prospectus: runs the real dap.build_dap against a
    recording sink, so this cannot drift from the file /api/generate/dap returns.
    tests/preview_matches_dap_docx.py asserts the two agree string for string.
    """
    iss = _issuer(payload)
    return preview_mod.render_dap(iss, use_ai_narrative=ai)
```

- [ ] **Step 3: Write the new test, mirroring `preview_matches_docx.py`**

Create `ipo-setu/backend/tests/preview_matches_dap_docx.py`:
```python
"""The DAP preview must say exactly what the DAP .docx says — same guarantee, same
method, as tests/preview_matches_docx.py, for the Draft Abridged Prospectus.

Run: python tests/preview_matches_dap_docx.py
"""
from __future__ import annotations

import glob
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import docx
from docx.table import Table
from docx.text.paragraph import Paragraph

from ipo_setu.docgen import preview
from ipo_setu.docgen.dap import build_dap
from ipo_setu.model import Issuer

from preview_matches_docx import docx_stream, preview_stream  # reuse, don't redefine


def main() -> int:
    fixture = glob.glob(
        str(Path(__file__).resolve().parents[1] / "**" / "demo-meridian.json"),
        recursive=True)[0]
    iss = Issuer(json.loads(Path(fixture).read_text(encoding="utf-8")))

    want = list(preview_stream(preview.render_dap(iss)["blocks"]))

    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "dap.docx")
        build_dap(iss, out)
        got = list(docx_stream(docx.Document(out)))

    if want == got:
        print(f"OK — DAP preview and .docx agree on all {len(got)} strings, in order")
        return 0

    print(f"MISMATCH — preview {len(want)} strings, docx {len(got)}")
    for i in range(min(len(want), len(got))):
        if want[i] != got[i]:
            print(f"  first divergence at {i}")
            print(f"    preview: {want[i][:160]!r}")
            print(f"    docx   : {got[i][:160]!r}")
            break
    else:
        longer, name = (want, "preview") if len(want) > len(got) else (got, "docx")
        print(f"  identical up to {min(len(want), len(got))}; "
              f"{name} has {abs(len(want) - len(got))} extra, first: "
              f"{longer[min(len(want), len(got))][:160]!r}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
```
This imports `docx_stream`/`preview_stream` directly from the existing test file rather than redefining them — both files must be run from `ipo-setu/backend/tests/` (or with that directory on `sys.path`) for the bare `from preview_matches_docx import ...` to resolve; the `sys.path.insert` line already added points at the *backend* directory, not `tests/`, so add one more line:
```python
sys.path.insert(0, str(Path(__file__).resolve().parent))
```
Add it right after the existing `sys.path.insert(0, str(Path(__file__).resolve().parents[1]))` line.

- [ ] **Step 4: Verify**

```bash
cd ipo-setu/backend && source .venv/bin/activate
python tests/preview_matches_dap_docx.py
python tests/preview_matches_docx.py
```
Both must print `OK`. If `preview_matches_dap_docx.py` reports a mismatch, the most likely cause is a primitive `dap.py` calls that isn't in `render_dap`'s `patches` dict yet (e.g. if Step 1's `merge_row` check above came back positive and wasn't added) — the mismatch message will show exactly where the two streams diverge, which block kind was involved.

- [ ] **Step 5: Commit**

```bash
git add ipo-setu/backend/ipo_setu/docgen/preview.py ipo-setu/backend/api.py ipo-setu/backend/tests/preview_matches_dap_docx.py
git commit -m "feat(preview): add a live-preview path for the DAP

Previously only the DRHP could be previewed before download (preview.py's
render() patches only the prospectus module). Adds render_dap() with its
own patch set sized to what dap.py actually uses, a matching /api/preview/dap
endpoint, and a preview_matches_dap_docx.py test proving the same
never-drifts guarantee the DRHP already had."
```

---

### Task 13: Formatting sweep — regenerate and diff against the reference

**Files:** none pre-determined — this task's job is to find concrete, small fixes across whichever files the diff below points to, and apply each one directly. Expect touches to `docx_helpers.py`, `dap.py`, and/or `prospectus.py`, wherever the diff actually points.

**Interfaces:** none new.

**Do this task last, only once every task above has landed.** Its job is the two things nothing above could verify by inspection alone: (1) find the specific "formatting issue" the user reported without a repro, by direct comparison rather than guessing, and (2) catch whatever the risks flagged along the way (Task 1's dense-table sizing, Task 3's unconfirmed DAP sub-item underline, Task 9's cover footer) actually turned out to do once rendered.

- [ ] **Step 1: Regenerate both documents from the demo data**

```bash
cd ipo-setu/backend && source .venv/bin/activate
python generate.py data/demo-meridian.json
python generate_prospectus.py data/demo-meridian.json
```

- [ ] **Step 2: Render both to page images, the same way this plan's research did**

python-docx can't rasterize its own output; the earlier research in this plan's spec converted PDF pages with PyMuPDF, but these outputs are `.docx`. Convert each to PDF first with LibreOffice if available, otherwise Word via `docx2pdf` (already a listed optional dependency in `requirements.txt`):
```bash
which soffice libreoffice 2>/dev/null
```
If LibreOffice is present:
```bash
soffice --headless --convert-to pdf out/Meridian-Precision-Components-Limited-DAP.docx --outdir out/
soffice --headless --convert-to pdf out/Meridian-Precision-Components-Limited-DRHP.docx --outdir out/
```
If neither LibreOffice nor Word is available in the execution environment, skip straight to Step 3 and do the comparison by opening the `.docx` files directly in whatever's available (LibreOffice Writer, Word, even Google Docs) side-by-side with the reference PDFs — the goal is a visual comparison, the exact tool doesn't matter.

Then, with PyMuPDF (`pip install pymupdf` inside the venv if not already present from this plan's own research phase), render matching pages from both the new output and the two reference PDFs to PNGs for a side-by-side look — reuse the exact approach from the spec's research (render page 1/cover, a chapter-heading page, a body page with a table, and the Declaration page from each).

- [ ] **Step 3: Diff systematically, not impressionistically**

Check each of the following concretely, comparing the new output against `FinalDRHPandDraftAbridge/1. NorspinDRHP.pdf` (DRHP) and `.../2. Norspin_Draft_Abridged_Prospectus.pdf` (DAP):
- Cover page: logo, QR code, colored field-group banners, BRLM/RTA block layout.
- A chapter-title page: 16pt centered (DRHP) / a numbered-heading page: 11pt left (DAP).
- A body page with a data table: green header row, column widths not overflowing or wrapping awkwardly (the risk flagged in Task 1, Step 6 — this is where to actually check it).
- A page with an in-chapter sub-heading: bold+underline (DRHP); a DAP page with a lettered sub-item ("a. Business Overview..."): bold+underline as implemented in Task 3 — decide here, with the DAP reference actually open, whether that underline belongs (Task 3 flagged this as unconfirmed) and remove it from `dap.py`'s `_sub()` if the reference doesn't do it.
- Page 2 onward: running header logo/company-name present; cover page: confirm whether the reference's page 1 carries a page number in its footer, and if it does, add `first_page_footer` handling to `_add_running_header` (Task 9 left this as an open question, not a guess).
- The Declaration chapter: table borders, green banners, `Sd/-` blocks, grouping — on both documents.
- Any page where text now runs noticeably tighter/looser against the margin than the reference, given every font size just changed.

- [ ] **Step 4: Fix what's found**

For each concrete discrepancy, make the smallest targeted change in the relevant file (`docx_helpers.py` for anything systemic, `dap.py`/`prospectus.py` for anything page- or chapter-specific), re-run:
```bash
python generate.py data/demo-meridian.json
python generate_prospectus.py data/demo-meridian.json
python tests/preview_matches_docx.py
python tests/preview_matches_dap_docx.py
python tests/coldstart_acceptance.py
```
after each fix, before moving to the next discrepancy.

- [ ] **Step 5: Commit**

Commit fixes from this task as you find them rather than batching everything into one commit — each fix is independently reviewable and this makes it possible to tell exactly which fix addressed which discrepancy:
```bash
git add -A
git commit -m "fix(docgen): <specific thing fixed, e.g. 'DAP sub-items are not underlined in the reference'>"
```
