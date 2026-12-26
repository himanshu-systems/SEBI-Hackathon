"""python-docx helpers: page geometry, dense legal-filing tables, footnote paragraphs,
shaded title bars, page-number footer. Typography matches the reference SEBI SME DRHP
(see docs/superpowers/specs/2026-08-08-drhp-typography-and-assets-design.md): Calibri,
11pt body, 16pt bold centered chapter titles, #92D050 green banner/table-header fill.
Page geometry (US Letter, narrow margins) is intentionally unchanged from the original
measured sample — see that spec's "Out of scope" section."""
from __future__ import annotations

import functools
import logging
import re
from typing import TYPE_CHECKING

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

log = logging.getLogger(__name__)

if TYPE_CHECKING:
    from ..model import Issuer

FONT = "Calibri"
BODY_PT = 11
SMALL_PT = 7.5
HEAD_PT = 11
BANNER_PT = 14
CHAPTER_TITLE_PT = 16
COLOR_LINK = RGBColor(0x05, 0x63, 0xC1)
FILL_TABLE_HEADER = "92D050"
PAGE_W_IN, PAGE_H_IN = 8.5, 11.0
MARGIN_IN = 0.55
CONTENT_W_IN = PAGE_W_IN - 2 * MARGIN_IN


def recordable(fn):
    """Hand the call to the document itself when it only keeps a record (docgen.preview.Record).

    The preview and the .docx then come from the same calls in the same chapter functions, and what
    differs is the object passed in. Nothing shared is changed, so requests cannot disturb each other.
    """
    name = "on_" + fn.__name__.lstrip("_")

    @functools.wraps(fn)
    def call(target, *args, **kw):
        own = getattr(target, name, None)
        return own(*args, **kw) if own else fn(target, *args, **kw)
    return call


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
        except Exception as e:                  # an unreadable logo: the name is printed instead
            log.warning("the company's logo could not be used: %s", e)
    name = (iss.identity.get("legalName") or "").strip().upper()
    if name:
        run = header_para.add_run(name)
        run.font.name = FONT
        run.font.size = Pt(9)
        run.font.bold = True


def _add_page_number_footer(section) -> None:
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _field(p, " PAGE ", "1", 9)


@recordable
def para(doc, text: str, *, size: float = BODY_PT, bold: bool = False, italic: bool = False,
         underline: bool = False, align: str = "justify", space_after: float = 3,
         space_before: float = 0, level: int | None = None, mark: str = ""):
    """`level` puts the paragraph in Word's navigation pane; `mark` lets a page number point at it."""
    p = doc.add_paragraph()
    p.alignment = {
        "left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT, "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
    }[align]
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.space_before = Pt(space_before)
    done = 0
    for m in _ON_PAGE.finditer(text):
        target = getattr(doc, "chapter_marks", {}).get(m.group(1).split(" – ")[0])
        if target:                              # a page of this same document: let Word fill it in
            _run(p, text[done:m.start(2)], size, bold, italic, underline)
            _field(p, f" PAGEREF {target} \\h ", m.group(2), size)
            done = m.end(2)
    _run(p, text[done:], size, bold, italic, underline)
    if level is not None:
        el = OxmlElement("w:outlineLvl")
        el.set(qn("w:val"), str(level))
        p._p.get_or_add_pPr().append(el)
    if mark:
        _bookmark(p, mark)
    return p


#: “Risk Factors” on page [●]
_ON_PAGE = re.compile(r"“([^”]+)”,? on page (\[●\])")


def _run(p, text: str, size: float, bold: bool, italic: bool, underline: bool) -> None:
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.italic = italic
    r.font.underline = underline
    r.font.name = FONT


def _bookmark(p, name: str) -> None:
    number = str(len(p._p.getroottree().getroot().findall(".//" + qn("w:bookmarkStart"))) + 1)
    start, end = OxmlElement("w:bookmarkStart"), OxmlElement("w:bookmarkEnd")
    start.set(qn("w:id"), number)
    start.set(qn("w:name"), name)
    end.set(qn("w:id"), number)
    p._p.insert(1 if p._p.pPr is not None else 0, start)
    p._p.append(end)


def _field(p, instruction: str, shown: str, size: float):
    """A field Word works out when it opens the file. `shown` stands there until it does."""
    for kind, text in (("begin", ""), ("instr", instruction), ("separate", ""), ("shown", shown), ("end", "")):
        r = p.add_run(text if kind == "shown" else "")
        r.font.size, r.font.name = Pt(size), FONT
        if kind == "shown":
            continue
        el = OxmlElement("w:instrText" if kind == "instr" else "w:fldChar")
        if kind == "instr":
            el.set(qn("xml:space"), "preserve")
            el.text = text
        else:
            el.set(qn("w:fldCharType"), kind)
        r._r.append(el)


@recordable
def page_number_of(cell, mark: str, *, size: float = BODY_PT):
    """The page a marked paragraph is on."""
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _tight_cell(cell)
    _field(p, f" PAGEREF {mark} \\h ", "[\u25cf]", size)


def fill_in_fields_on_opening(doc) -> None:
    """Page numbers are known only once the document is laid out, so ask Word to work them out."""
    settings = doc.settings.element
    el = OxmlElement("w:updateFields")
    el.set(qn("w:val"), "true")
    later = [qn(f"w:{t}") for t in ("hdrShapeDefaults", "footnotePr", "endnotePr", "compat", "docVars", "rsids", "themeFontLang",
                                    "clrSchemeMapping", "doNotIncludeSubdocsInStats", "shapeDefaults", "decimalSymbol", "listSeparator")]
    before = next((c for c in settings if c.tag in later), None)
    settings.append(el) if before is None else before.addprevious(el)


@recordable
def footnote(doc, text: str, *, italic: bool = False):
    return para(doc, text, size=SMALL_PT, italic=italic, align="justify", space_after=1)


def draft_note(doc, section: dict):
    """What somebody who reads the document has to know about a text: that nobody has accepted it yet, or that a check
    objects to a part of it. An accepted text without objections needs no note."""
    a, by, left = section["audit"], section["generatedBy"], len(section["leftOut"])
    if not by.get("accepted"):
        footnote(doc, f"[Draft written by {'an AI' if by.get('live') else 'the program'} from the Company's data. Read and accept it before filing. "
                      f"{a['sourced']} figure{'s' * (a['sourced'] != 1)} in it come{'s' * (a['sourced'] == 1)} from that data"
                      + (f"; {left} sentence{'s' * (left != 1)} that failed a check {'was' if left == 1 else 'were'} left out" if left else "") + ".]", italic=True)
    elif not a["clean"]:
        footnote(doc, f"[Check before filing: {a['verdict'][0].lower()}{a['verdict'][1:]}.]", italic=True)
    for x in section["toConfirm"][:8]:
        footnote(doc, f"[Check before filing: “{x['text'][:160]}{'…' * (len(x['text']) > 160)}”: {x['why']}.]", italic=True)


@recordable
def heading(doc, text: str, *, size: float = HEAD_PT, space_before: float = 8):
    return para(doc, text, size=size, bold=True, align="left", space_before=space_before, space_after=4)


@recordable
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


@recordable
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
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            props = {}
            if isinstance(val, tuple):
                val, props = val
            al = (align_cells[i] if align_cells else "left")
            _fill_cell(cells[i], str(val), size=size, align=al, **props)
            if widths_in:
                cells[i].width = Inches(widths_in[i])
    return t


@recordable
def merge_row(t, row_idx: int, text: str, *, bold: bool = True, size: float = BODY_PT,
              align: str = "left"):
    """Merge an entire existing row and set text (group separator rows like 'Promoters')."""
    row = t.rows[row_idx]
    merged = row.cells[0]
    for c in row.cells[1:]:
        merged = merged.merge(c)
    merged.text = ""
    _fill_cell(merged, text, bold=bold, size=size, align=align)
    return merged


@recordable
def add_group_row(t, text: str, *, bold: bool = True, size: float = BODY_PT):
    cells = t.add_row().cells
    merged = cells[0]
    for c in cells[1:]:
        merged = merged.merge(c)
    _fill_cell(merged, text, bold=bold, size=size, align="left")
    return merged


@recordable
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


def _tight_cell(cell):
    for p in cell.paragraphs:
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.space_before = Pt(1)


def _shade(cell, hex_color: str):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), hex_color)
    cell._tc.get_or_add_tcPr().append(shd)


def _set_table_borders(t, sz: int = 4):
    tbl_pr = t._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:color"), "000000")
        borders.append(el)
    tbl_pr.append(borders)


def _fix_layout(t, widths_in: list[float] | None, ncols: int):
    if not widths_in:
        return
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    t._tbl.tblPr.append(layout)
    grid = t._tbl.tblGrid
    for col in list(grid.findall(qn("w:gridCol"))):
        grid.remove(col)
    for w in widths_in:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(int(Inches(w).twips)))
        grid.append(col)


@recordable
def page_break(doc):
    from docx.enum.text import WD_BREAK
    p = doc.add_paragraph()
    p.add_run().add_break(WD_BREAK.PAGE)


@functools.lru_cache(maxsize=256)
def _qr_png(url: str) -> bytes:
    import io
    import qrcode
    buf = io.BytesIO()
    qrcode.make(url).save(buf, format="PNG")
    return buf.getvalue()


@recordable
def qr_beside(doc, url: str, caption: str, text: str):
    """QR code and its caption on the left, a paragraph on the right."""
    import io
    t = doc.add_table(rows=1, cols=2)
    _set_table_borders(t)
    left, right = t.rows[0].cells
    left.width, right.width = Inches(1.7), Inches(CONTENT_W_IN - 1.7)
    left.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    left.paragraphs[0].add_run().add_picture(io.BytesIO(_qr_png(url)), width=Inches(1.15))
    cap = left.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = cap.add_run(caption)
    r.font.size = Pt(SMALL_PT + 0.5)
    r.font.name = FONT
    _fill_cell(right, text, size=BODY_PT, align="justify")


@recordable
def asset_frame(doc, label: str, owner: str, *, height_in: float = 1.5):
    """A labelled frame standing in for an image that has not been supplied.

    The visual equivalent of [●]: an absent photograph is a hole in the filing, and a
    hole that is drawn and named is reviewable where a silently omitted one is not.
    Never fabricates or substitutes an image.
    """
    t_ = doc.add_table(rows=1, cols=1)
    t_.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t_)
    cell = t_.cell(0, 0)
    cell.width = Inches(CONTENT_W_IN)
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f"[\u25cf]  {label}")
    r.font.bold = True
    r.font.size = Pt(BODY_PT)
    r.font.name = FONT
    p2 = cell.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r2 = p2.add_run(f"To be supplied by: {owner}")
    r2.font.size = Pt(SMALL_PT)
    r2.font.italic = True
    r2.font.name = FONT
    _shade(cell, "F2F2F2")
    return t_


@recordable
def asset_image(doc, data, caption: str = "", *, width_in: float = 3.0):
    """Insert a supplied image. `data` is a data: URL or raw bytes.

    A file that cannot be decoded or read falls back to a frame rather than aborting
    the build: one unreadable photograph must not cost the issuer the whole document.
    """
    import base64
    import io

    try:
        if isinstance(data, str):
            raw = base64.b64decode(data.split(",", 1)[-1])
        else:
            raw = bytes(data)
        stream = io.BytesIO(raw)
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(stream, width=Inches(width_in))
    except Exception:
        return asset_frame(doc, caption or "Image could not be read", "the issuer")
    if caption:
        cp = doc.add_paragraph()
        cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cr = cp.add_run(caption)
        cr.font.size = Pt(SMALL_PT)
        cr.font.italic = True
        cr.font.name = FONT
    return None
