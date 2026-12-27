"""One interface over every kind of file an issuer hands over.

``open_document(path)`` returns a ``Reader`` whose ``pages()`` yields one ``Page`` at a time, so
a 2,000-page filing costs the memory of a single page. Each page says *how* it was read —
text layer, OCR, spreadsheet rows — and anything that could not be read says why.
"""
from __future__ import annotations

import csv
import logging
import re
import zipfile
from dataclasses import dataclass, field
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable, Iterator

from . import ocr, plain
from .grid import Grid, GridCell
from .pdftext import PdfError, PdfFile, PdfPage
from .textnorm import cells_of, clean, is_legacy_font, language, undrawn, unreadable

log = logging.getLogger(__name__)

ROWS_PER_PAGE = 60
CHARS_PER_PAGE = 3200
MAX_UNZIPPED = 600 * 1024 * 1024        # a .docx/.xlsx that inflates past this is refused
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp"}


class UnreadableFile(ValueError):
    """The file cannot be read at all. The message is for the person who uploaded it."""


@dataclass
class Block:
    kind: str                   # heading | para | row
    text: str
    bold: bool = False


@dataclass
class Page:
    number: int
    label: str                  # "page 12", "Sheet1 rows 1-60"
    blocks: list[Block] = field(default_factory=list)
    method: str = "text"        # text | ocr | table | unread
    language: str = "en"
    confidence: float | None = None
    problem: str | None = None  # why it is unread, or a warning worth showing
    #: Kept only for pages with a table: from top to bottom, ``[y, [[left, right, text], ...]]`` for each printed
    #: line and ``[y, {"rows", "cols", "cells"}]`` for each table whose cells are known. See ``intake.tables``.
    layout: list | None = None
    #: On a scan: figures whose digits are not certain, with the other ways they were read.
    unsure: dict[str, list[str]] | None = None

    @property
    def text(self) -> str:
        return "\n".join(b.text for b in self.blocks)


class Reader:
    kind = "document"
    count: int | None = None        # pages, when known in advance

    def pages(self, start: int = 1) -> Iterator[Page]:
        raise NotImplementedError

    def close(self) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def sniff(path: Path, name: str) -> str:
    """The real type, from the bytes. An extension is a claim, not evidence."""
    ext = Path(name).suffix.lower()
    with open(path, "rb") as f:
        head = f.read(4096)
    if not head:
        raise UnreadableFile("This file is empty.")
    if b"%PDF-" in head[:1024]:
        return "pdf"
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(path) as z:
                names = set(z.namelist())
                if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                    raise UnreadableFile("This file expands to an unreasonable size and was refused.")
        except zipfile.BadZipFile:
            raise UnreadableFile("This Office file is damaged or only partly downloaded.") from None
        if "word/document.xml" in names:
            return "docx"
        if "xl/workbook.xml" in names:
            return "xlsx"
        if names & {"ppt/presentation.xml", "content.xml", "Index/Document.iwa"}:       # PowerPoint, LibreOffice, Apple
            raise UnreadableFile("Slides and files of this office program cannot be read. Save it as PDF and upload that.")
        raise UnreadableFile("This archive is not a Word or Excel file. Upload the documents inside it separately.")
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        raise UnreadableFile("This is an old-format Office file (.doc or .xls). Save it as .docx, .xlsx or PDF "
                             "and upload it again.")
    if head[:8] == b"\x89PNG\r\n\x1a\n" or head[:3] == b"\xff\xd8\xff" or head[:4] in (b"II*\x00", b"MM\x00*") \
            or head[:2] == b"BM" or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"):
        return "image"
    if head[4:8] == b"ftyp" and head[8:12] in (b"heic", b"heix", b"hevc", b"mif1", b"msf1", b"avif"):
        raise UnreadableFile("This is an iPhone photo (HEIC). Save or send it as JPEG and upload that.")
    if head.lstrip().startswith(b"{\\rtf"):
        raise UnreadableFile("This is an RTF file. Open it in Word, save it as .docx or PDF, and upload that.")
    if b"\x00" in head[:512] and not head.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise UnreadableFile("This file type is not supported. Use PDF, Word, Excel, CSV, HTML, text or a photo.")
    lower = head.lower()
    if ext in (".html", ".htm") or b"<html" in lower or b"<!doctype html" in lower:
        return "html"
    if ext in (".csv", ".tsv"):
        return "csv"
    return "text"


def open_document(path: str | Path, name: str | None = None, *, password: str | None = None,
                  languages: list[str] | None = None, leave: set[int] = frozenset(), say=lambda word, number: None,
                  scans: bool = True) -> Reader:
    """``leave`` and ``say``: see ``jobs.read``. Without ``scans`` a page that is a picture is left out, and says so."""
    path = Path(path)
    kind = sniff(path, name or path.name)
    if kind == "pdf":
        try:
            return PdfReader(path, password, languages, leave, say, scans)
        except PdfError as e:
            raise UnreadableFile(str(e)) from None
    if kind == "docx":
        return DocxReader(path)
    if kind == "xlsx":
        return XlsxReader(path)
    if kind == "csv":
        return CsvReader(path)
    if kind == "html":
        return HtmlReader(path)
    if kind == "image":
        return ImageReader(path, languages)
    return TextReader(path)


# ------------------------------------------------------------------ PDF

DAMAGED = "this page is damaged and could not be read. Upload it separately as a picture, or type in what it says"


class PdfReader(Reader):
    kind = "pdf"

    def __init__(self, path: Path, password: str | None = None, languages: list[str] | None = None, leave: set[int] = frozenset(),
                 say=lambda word, number: None, scans: bool = True):
        self._scans = scans
        self._pdf = PdfFile(path, password)
        self.count = self._pdf.count
        self._languages = languages
        self._furniture = self._running_lines(leave, say)

    def close(self) -> None:
        self._pdf.close()

    def _running_lines(self, leave: set[int], say) -> set[str]:
        """Headers and footers: lines repeated at the edge of many pages. Digits are masked, so
        a running page number does not make every footer look unique."""
        if self.count < 6:
            return set()
        step = max(1, self.count // 24)
        seen: dict[str, int] = {}
        sampled = 0
        for n in range(1, self.count + 1, step):
            if n in leave:
                continue
            say("start", n)
            try:
                pg = self._pdf.page(n)
            except Exception as e:              # ``page`` says so when its turn comes
                log.info("page %s cannot be opened: %s", n, e)
                continue
            finally:
                say("done", n)
            sampled += 1
            edge = [l for l in pg.lines if l.y < pg.height * 0.09 or l.y > pg.height * 0.92]
            for k in {_mask(l.text) for l in edge}:
                seen[k] = seen.get(k, 0) + 1
        return {k for k, c in seen.items() if k and c >= max(3, sampled * 0.4)}

    def pages(self, start: int = 1) -> Iterator[Page]:
        for n in range(start, self.count + 1):
            yield self.page(n)

    def page(self, n: int) -> Page:
        page = Page(n, f"page {n}")
        try:
            pg = self._pdf.page(n, tables=True)
        except Exception as e:
            log.warning("page %s cannot be opened: %s", n, e)
            page.method, page.problem = "unread", DAMAGED
            return page
        text = pg.text
        why = None
        if any(is_legacy_font(f) for f in pg.fonts):
            why = "the page uses a pre-Unicode Indian font"
        why = why or unreadable(text)
        scanned = len(text.strip()) < 40 and pg.images
        if not why and not scanned:
            page.blocks = self._blocks(pg)
            page.layout = _layout(((i.top, i) if isinstance(i, Grid) else (i.y, i.cells) for i in pg.items), page.blocks)
            page.language = language(text)
            if not page.blocks:
                page.problem = "blank page"
            return page
        reason = why or "the page is a scanned image"
        if not self._scans:
            page.method, page.problem = "unread", reason
            return page
        if not ocr.available():
            page.method, page.problem = "unread", f"{reason}, and no OCR engine is installed"
            return page
        try:
            got, self._languages = ocr.read_scan(self._pdf.render(n, 300 / 72 if pg.width < 900 else 2.0, grey=True), self._languages)
        except Exception as e:
            page.method, page.problem = "unread", f"{reason}, and OCR failed: {str(e)[:120]}"
            return page
        _take_scan(page, got)
        if not page.blocks:
            page.problem = f"{reason}, and OCR found no text on it"
        elif got.confidence < 70:
            page.problem = f"{reason}; read by OCR with low confidence ({got.confidence:.0f}%). Check it by eye."
        return page

    def _blocks(self, pg: PdfPage) -> list[Block]:
        sizes: dict[float, int] = {}
        for l in pg.lines:
            sizes[round(l.size)] = sizes.get(round(l.size), 0) + len(l.text)
        body = max(sizes, key=sizes.get) if sizes else 10
        spacing = sorted(b.y - a.y for a, b in zip(pg.lines, pg.lines[1:]))
        normal = min(spacing[len(spacing) // 2], 2 * max(body, 6)) if spacing else 12
        out: list[Block] = []
        prev = heads = None                     # the line before, and the row of column heads that may go on below it
        for l in pg.items:
            if isinstance(l, Grid):
                if not any(g.holds(l) for g in pg.grids):
                    out += _grid_blocks(l, [g for g in pg.grids if l.holds(g)])
                prev = heads = None
                continue
            t = clean(l.text)
            edge = l.y < pg.height * 0.09 or l.y > pg.height * 0.92
            if not t or t in ("st", "nd", "rd", "th") or (edge and (_mask(t) in self._furniture or t.isdigit())):
                continue
            if heads and l.bold and len(l.cells) == 1 and l.y - prev.y < 1.4 * normal and (at := _under(heads, l)):
                cells = cells_of(out[-1].text)
                if at < len(cells):
                    cells[at] += " " + t
                    out[-1].text = " | ".join(cells)
                    prev = l
                    continue
            heads = l if l.bold and len(l.cells) >= 2 else None
            if len(l.cells) >= 2 or _column_heads(t):
                out.append(Block("row", t, l.bold))
            elif _is_heading(t, l.bold, l.size, body):
                if out and out[-1].kind == "heading" and prev and l.y - prev.y < 1.6 * normal \
                        and len(out[-1].text) + len(t) < 420 and not _ITEM.match(t):
                    out[-1].text += " " + t
                else:
                    out.append(Block("heading", t, True))
            elif out and out[-1].kind == "para" and prev is not None and _continues(out[-1].text, t, l, prev, normal):
                out[-1].text += ("" if out[-1].text.endswith("-") else " ") + t
            else:
                out.append(Block("para", t, l.bold))
            prev = l
        return out


def _under(heads, line) -> int:
    """Which of the column heads a line goes on with: the one it stands under, but never the first, which may be a title."""
    wide = line.x1 - line.x0
    return next((i for i, (x0, x1, _) in enumerate(heads.cells) if i and min(x1, line.x1) - max(x0, line.x0) > 0.5 * wide), 0)


def _grid_blocks(g: Grid, inner: Iterable[Grid] = ()) -> list[Block]:
    """A ruled table as text: one block a row, however many lines the row was printed on. The rows of tables that stand
    in one of its cells come after the row of that cell."""
    out = []
    rows = g.said() if not inner else sorted((r for t in (g, *inner) for r in ((t.ys[at], *said) for at, *said in t.said())), key=lambda r: r[0])
    for _, cells, bold in rows:
        text = " | ".join(cells)
        alone = len(cells) == 1 and not _numeric(text)
        out.append(Block("row" if not alone else "heading" if _is_heading(text, bold, 0, 0) else "para", text, bold))
    return out


def _layout(items, blocks: list[Block]) -> list | None:
    """Where everything stands, kept only for pages with a table on them."""
    if sum(b.kind == "row" for b in blocks) < 2:
        return None
    return [[round(y, 1), i.as_dict() if isinstance(i, Grid) else [[round(a, 1), round(b, 1), clean(t)] for a, b, t in i]] for y, i in items]


def _take_scan(page: Page, got: ocr.OcrText) -> None:
    page.method, page.confidence, page.language = "ocr", round(got.confidence, 1), language(got.text)
    for i in got.items:
        if isinstance(i, Grid):
            page.blocks += _grid_blocks(i)
        elif t := clean(" | ".join(c[2] for c in i[1])):
            page.blocks.append(Block("row" if len(i[1]) > 1 else "para", t))
    page.layout = _layout(((i.top, i) if isinstance(i, Grid) else i for i in got.items), page.blocks)
    page.unsure = got.unsure or None
    if got.coarse:
        page.problem = "The scan is too coarse for its figures to be relied on. Scan it again at 200 dpi or more."
    elif got.unsure:
        some = ", ".join(list(got.unsure)[:4])
        page.problem = f"{len(got.unsure)} figure{'s are' if len(got.unsure) > 1 else ' is'} unclear on this scan: {some}. Check {'them' if len(got.unsure) > 1 else 'it'} by eye."


def _mask(t: str) -> str:
    return re.sub(r"\d+", "#", t.strip().lower())


def _column_heads(t: str) -> bool:
    """"For FY ended on For FY ended on" is a row of column headings printed too close together
    to show as separate cells, not a section heading."""
    w = t.lower().split()
    return 6 <= len(w) <= 40 and len(set(w)) / len(w) < 0.62


_ITEM = re.compile(r"^(?:\(?(?:\d{1,3}|[a-z]{1,2}|[ivx]{1,5}|[A-Z])[.)]\s|[•●▪➢✓]|Provided\b|Explanation\b)")
_ENDS = tuple(".:;?!।")


def _continues(before: str, t: str, line, prev, normal: float) -> bool:
    if _ITEM.match(t) or line.bold != prev.bold:
        return False
    if line.y - prev.y > 1.55 * normal:
        return False
    return not before.endswith(_ENDS) or line.x0 <= prev.x0 + 1 and prev.x1 > line.x0 + 200 and t[:1].islower()


_DATE = re.compile(r"(?:dated?:? *)?(?:[A-Z][a-z]{2,8}\.? \d{1,2}(?:st|nd|rd|th)?,? \d{4}|\d{1,2}(?:st|nd|rd|th)? [A-Z][a-z]{2,8}\.?,? \d{4})", re.I)


def _is_heading(t: str, bold: bool, size: float, body: float) -> bool:
    if len(t) > 140 or len(t) < 3 or t[-1] in ",;" or not any(c.isalpha() for c in t) or _DATE.fullmatch(t):
        return False
    letters = [c for c in t if c.isalpha()]
    latin = [c for c in letters if c.isascii()]
    caps = len(latin) > 3 and sum(c.isupper() for c in latin) / len(letters) > 0.85
    if size >= body + 1.5 and len(t) < 110:
        return True
    if bold and not t.endswith(".") and len(t) < 110:
        return True
    return caps and len(t) > 6 and not t.endswith(".") and len(t) < 110


def _titled(t: str) -> bool:
    """A line that stands alone in a plain text and is written like a title: "The Patents Act, 1970"."""
    words = re.findall(r"[^\W\d_][\w’'-]*", t)
    return 2 <= len(words) <= 14 and len(t) <= 100 and t[-1] not in ".:;,?!।" and not re.search(r"[|:@₹]|\d{5}", t) \
        and words[0][0].isupper() and all(w[0].isupper() for w in words if len(w) > 3)


# ------------------------------------------------------------------ Word

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_SKIP = {_W + "del", _W + "moveFrom", _W + "instrText", "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"}


class DocxReader(Reader):
    """Read from the XML, not through ``paragraph.text``: that leaves out insertions still marked as
    tracked changes, text boxes, form fields and tables inside tables."""
    kind = "docx"

    def __init__(self, path: Path):
        import docx
        try:
            self._doc = docx.Document(str(path))
        except Exception:
            raise UnreadableFile("This Word file could not be opened. It may be damaged or encrypted.") from None

    def pages(self, start: int = 1) -> Iterator[Page]:
        """Word files store no page numbers, only the breaks Word last rendered. Those are used
        when present; otherwise pages are cut by length and labelled as parts."""
        body = self._doc.element.body
        rendered = body.find(f".//{_W}lastRenderedPageBreak") is not None
        word = "page" if rendered else "part"
        n, page, size = 1, Page(1, f"{word} 1", layout=[]), 0
        for t in self._letterhead():
            _add(page, Block("para", t))
        for el in _parts(body):
            if el.tag == _W + "p":
                t, breaks = _p_text(el), 0
                if rendered:
                    breaks = sum(1 for _ in el.iter(_W + "lastRenderedPageBreak"))
                elif any(b.get(_W + "type") == "page" for b in el.iter(_W + "br")):
                    breaks = 1
                if (breaks or (not rendered and size > CHARS_PER_PAGE)) and page.blocks:
                    if n >= start:
                        yield _finish(page)
                    n += max(1, breaks)
                    page, size = Page(n, f"{word} {n}", layout=[]), 0
                if t:
                    _add(page, self._paragraph(el, t))
                    size += len(t)
                continue
            for g, breaks in _word_grids(el):
                big = not rendered and size > 2 * CHARS_PER_PAGE
                if (breaks or big) and page.blocks:
                    if n >= start:
                        yield _finish(page)
                    n += max(1, breaks)
                    page, size = Page(n, f"{word} {n}", layout=[]), 0
                page.blocks += _grid_blocks(g)
                page.layout.append([float(len(page.blocks)), g.as_dict()])
                size += sum(len(c.text) for c in g.cells)
        for t in self._footnotes():
            _add(page, Block("para", t))
        if page.blocks and n >= start:
            yield _finish(page)

    def _paragraph(self, el, t: str) -> Block:
        from docx.text.paragraph import Paragraph
        p = Paragraph(el, self._doc)
        style = (p.style.name or "").lower() if p.style is not None else ""
        bold = bool(p.runs) and all(r.bold for r in p.runs if r.text.strip())
        head = style.startswith(("heading", "title")) or bold and _is_heading(t, bold, 0, 0)
        return Block("heading" if head else "para", t, bold)

    def _letterhead(self) -> list[str]:
        """Section 12 of the Companies Act puts the name, CIN and registered office on every letterhead."""
        seen: list[str] = []
        for s in self._doc.sections[:1]:
            for part in (s.first_page_header, s.header, s.first_page_footer, s.footer):
                if part.is_linked_to_previous:
                    continue
                for p in part._element.iter(_W + "p"):
                    t = _p_text(p)
                    if len(t) > 3 and not re.fullmatch(r"(?:page\s*)?[\d\s/|of-]+", t, re.I) and t not in seen:
                        seen.append(t)
        return seen

    def _footnotes(self) -> list[str]:
        from lxml import etree
        for rel in self._doc.part.rels.values():
            if rel.reltype.endswith("/footnotes") and not rel.is_external:
                try:
                    root = etree.fromstring(rel.target_part.blob, etree.XMLParser(resolve_entities=False, no_network=True))
                except etree.XMLSyntaxError:
                    return []
                notes = ((f.get(_W + "id"), " ".join(filter(None, map(_p_text, f.iter(_W + "p"))))) for f in root.iter(_W + "footnote"))
                return [f"Footnote {i}: {t}" for i, t in notes if t]
        return []


def _add(page: Page, b: Block) -> None:
    page.blocks.append(b)
    page.layout.append([float(len(page.blocks)), [[0.0, 900.0 if len(b.text) > 60 else 90.0, b.text]]])


def _parts(el) -> Iterator:
    """Paragraphs and tables in reading order, also inside content controls and tracked insertions."""
    for child in el.iterchildren():
        if child.tag in (_W + "p", _W + "tbl"):
            yield child
        elif child.tag in (_W + "sdt", _W + "sdtContent", _W + "ins", _W + "customXml", _W + "smartTag", _W + "moveTo"):
            yield from _parts(child)


def _p_text(p) -> str:
    out: list[str] = []

    def walk(el) -> None:
        for c in el.iterchildren():
            if c.tag in _SKIP or not isinstance(c.tag, str):
                continue
            if c.tag == _W + "t":
                out.append(c.text or "")
            elif c.tag == _W + "noBreakHyphen":
                out.append("-")
            elif c.tag in (_W + "tab", _W + "br", _W + "cr"):
                out.append(" ")
            else:
                walk(c)
    walk(p)
    return clean("".join(out)).replace("\n", " ")


def _word_grids(tbl) -> Iterator[tuple[Grid, int]]:
    """A Word table, merged cells in their columns, cut where a page ends or after 60 rows."""
    rows: list[list[GridCell]] = []
    above: dict[int, GridCell] = {}                 # cells still running down from an earlier row
    turned = 0
    for tr in _rows_of(tbl):
        breaks = sum(1 for _ in tr.iter(_W + "lastRenderedPageBreak"))
        if rows and (breaks or len(rows) >= ROWS_PER_PAGE):
            yield _word_grid(rows), turned
            rows, above, turned = [], {}, breaks
        r, col, row = len(rows), 0, []
        pr = tr.find(_W + "trPr")
        skip = pr.find(_W + "gridBefore") if pr is not None else None
        col += _columns(skip, 0)
        for tc in (c for el in tr.iterchildren() for c in ([el] if el.tag == _W + "tc" else el.iter(_W + "tc") if el.tag == _W + "sdt" else [])):
            pr = tc.find(_W + "tcPr")
            span = pr.find(_W + "gridSpan") if pr is not None else None
            down = pr.find(_W + "vMerge") if pr is not None else None
            wide = max(1, _columns(span, 1))
            if down is not None and down.get(_W + "val") != "restart" and col in above:
                above[col].row_end = r + 1
            else:
                ps = [q for q in tc.iter(_W + "p") if _p_text(q)]
                bold = bool(ps) and all(q.find(f".//{_W}rPr/{_W}b") is not None for q in ps)
                cell = GridCell(r, col, r + 1, col + wide, " ".join(map(_p_text, ps)), bold)
                row.append(cell)
                above[col] = cell
            col += wide
        rows.append(row)
    if rows:
        yield _word_grid(rows), turned


def _columns(el, otherwise: int) -> int:
    """How many columns a cell covers. Word allows a table 63; a file can claim a billion, or a word."""
    said = el.get(_W + "val", "") if el is not None else ""
    return min(int(said), 63) if said.isdecimal() else otherwise


def _rows_of(tbl) -> Iterator:
    for el in tbl.iterchildren():
        if el.tag == _W + "tr":
            yield el
        elif el.tag in (_W + "sdt", _W + "sdtContent", _W + "ins"):
            yield from _rows_of(el)


def _word_grid(rows: list[list[GridCell]]) -> Grid:
    cells = [c for r in rows for c in r]
    return Grid(0.0, 0.0, len(rows), max((c.col_end for c in cells), default=1), cells)


def _finish(page: Page) -> Page:
    if page.layout and not any(isinstance(i, dict) for _, i in page.layout):
        page.layout = None
    page.language = language(page.text)
    return page


# ------------------------------------------------------------------ spreadsheets

class _RowReader(Reader):
    def _paged(self, sheet: str, rows, start: int, n0: int = 1) -> Iterator[Page]:
        """Rows in blocks of ROWS_PER_PAGE. The header row is repeated on each block so a row
        read on its own still says what its columns are."""
        header: list[str] | None = None
        block: list[list[str]] = []
        n, first, last = n0, 0, 0

        def done() -> Page:
            page = Page(n, f"{sheet} rows {first}-{last}", method="table")
            keep = None
            if (width := max(map(len, block))) > 60:            # a sheet may have 16,384 columns, most of them empty
                keep = [j for j in range(width) if any(j < len(r) and r[j] for r in block)]
            for r in block:
                cells = r if keep is None else [r[j] if j < len(r) else "" for j in keep]
                page.blocks.append(Block("row", " | ".join(cells), r is header))
            return _finish(page)
        try:
            for i, row in enumerate(rows, 1):
                cells = [_cell(v) for v in row]
                while cells and not cells[-1]:
                    cells.pop()
                if not any(cells):
                    continue
                if header is None and sum(bool(c) for c in cells) >= 2 and not any(_numeric(c) for c in cells):
                    header = cells
                if not block:
                    first = i
                    if header and cells is not header:
                        block.append(header)
                block.append(cells)
                last = i
                if len(block) >= ROWS_PER_PAGE:
                    if n >= start:
                        yield done()
                    block, n = [], n + 1
        except (UnreadableFile, GeneratorExit):
            raise
        except Exception as e:                      # one damaged sheet: the rest of the file is still read
            log.warning("sheet %s stops at row %s: %s", sheet, last, e)
            if block and n >= start:
                yield done()
                n += 1
            block = []
            if n >= start:
                yield Page(n, f"{sheet} from row {last + 1}", method="unread",
                           problem="this sheet is damaged from here on. Save the file again in Excel, or export the sheet as CSV, and upload that")
            n += 1
        if block:
            if n >= start:
                yield done()
            n += 1
        self._next = n


class XlsxReader(_RowReader):
    kind = "xlsx"

    def __init__(self, path: Path):
        import openpyxl
        self._file = open(path, "rb")       # a handle, because openpyxl refuses names without .xlsx
        try:
            self._wb = openpyxl.load_workbook(self._file, read_only=True, data_only=True)
        except Exception:
            self._file.close()
            raise UnreadableFile("This Excel file could not be opened. It may be damaged or password-protected.") \
                from None

    def close(self) -> None:
        self._wb.close()
        self._file.close()

    def sheets(self):
        for ws in self._wb.worksheets:
            yield ws.title, ws.iter_rows(values_only=True)

    def pages(self, start: int = 1) -> Iterator[Page]:
        n = 1
        for title, rows in self.sheets():
            self._next = n
            yield from self._paged(title, rows, start, n)
            n = self._next


class CsvReader(_RowReader):
    kind = "csv"

    def __init__(self, path: Path):
        self._path = path
        self._encoding = detect_encoding(path)

    def sheets(self):
        with open(self._path, encoding=self._encoding, errors="replace", newline="") as f:
            sample = f.read(8192)
            f.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            except csv.Error:
                dialect = csv.excel
            yield "rows", csv.reader(f, dialect)

    def pages(self, start: int = 1) -> Iterator[Page]:
        for _, rows in self.sheets():
            for pg in self._paged("", rows, start):
                pg.label = pg.label.strip()
                yield pg


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, float):
        if v != v or v in (float("inf"), float("-inf")):
            return ""
        return f"{Decimal(f'{v:.15g}'):f}"          # the 15 digits a spreadsheet keeps, never as 1.2e+08
    if hasattr(v, "strftime"):
        return v.strftime("%d %b %Y") if getattr(v, "hour", 0) == 0 else v.strftime("%d %b %Y %H:%M")
    return clean(str(v)).replace("\n", " ").replace(" | ", " / ")


def _numeric(c: str) -> bool:
    return bool(re.fullmatch(r"[₹(\-]?\s*[\d,]+(?:\.\d+)?%?\)?", c.strip()))


# ------------------------------------------------------------------ text, HTML, images

def detect_encoding(path: Path) -> str:
    """UTF-8 first: it is almost impossible for another encoding to be valid UTF-8 by accident."""
    with open(path, "rb") as f:
        raw = f.read(1 << 20)
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    try:
        raw.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError as e:
        if e.start >= len(raw) - 4:         # only the cut at 1 MiB split a character
            return "utf-8"
    return "cp1252"


class TextReader(Reader):
    kind = "text"

    def __init__(self, path: Path):
        self._path = path
        self._encoding = detect_encoding(path)

    def _groups(self) -> Iterator[list[str]]:
        """Lines that stand together. An empty line ends a group, except inside a table."""
        with open(self._path, encoding=self._encoding, errors="replace") as f:
            group, gap = [], False
            for line in f:
                if not line.strip():
                    gap = bool(group)
                    continue
                line = undrawn(line)
                if not line.strip():
                    continue
                if group and (gap and not plain.together(group[-1], line) or len(group) >= 400):
                    yield group
                    group = []
                group.append(line)
                gap = False
            if group:
                yield group

    def _parts(self) -> Iterator[tuple[Block, list | dict | None]]:
        """Each block, and where its cells stand when it is a line of a table."""
        for group in self._groups():
            placed = plain.columns(group)
            if placed is None:
                yield from ((b, None) for b in self._prose(group))
                continue
            for item in placed:
                if isinstance(item, dict):
                    for i in range(item["rows"]):
                        row = [c for c in item["cells"] if c[0] == i]
                        if row:
                            yield Block("row", " | ".join(c[4] for c in row)), {"cols": item["cols"], "row": row}
                elif item:
                    yield Block("row" if len(item) > 1 else "para", " | ".join(c[2].replace(" | ", " / ") for c in item)), item

    def _prose(self, lines: list[str]) -> Iterator[Block]:
        buf: list[str] = []
        texts = [t for t in map(clean, lines) if t]
        if texts and not texts[0].startswith(("#", "|")) and (_is_heading(texts[0], False, 0, 1) or len(texts) == 1 and _titled(texts[0])):
            yield Block("heading", texts.pop(0), True)
        for t in texts:
            head = re.match(r"^#{1,6}\s+(.*)$", t)
            if buf and (head or t.startswith(("|", "- ", "* ")) or _ITEM.match(t) or sum(map(len, buf)) > 2400):
                yield Block("para", " ".join(buf))
                buf = []
            if head:
                yield Block("heading", head.group(1).strip(" #*"), True)
            elif t.startswith("|"):
                cells = [c.strip(" *`") for c in t.strip("|").split("|")]
                if not all(set(c) <= set("-: ") for c in cells):
                    yield Block("row", " | ".join(cells))
            else:
                buf.append(t)
        if buf:
            yield Block("para", " ".join(buf))

    def pages(self, start: int = 1) -> Iterator[Page]:
        n, page, size, places = 1, Page(1, "part 1"), 0, []
        for b, place in self._parts():
            if size and size + len(b.text) > CHARS_PER_PAGE:
                if n >= start:
                    yield _placed(page, places)
                n += 1
                page, size, places = Page(n, f"part {n}"), 0, []
            page.blocks.append(b)
            places.append(place)
            size += len(b.text)
        if page.blocks and n >= start:
            yield _placed(page, places)


def _placed(page: Page, places: list) -> Page:
    """The page with its layout, when some of its lines are lines of a table."""
    _finish(page)
    if sum(p is not None and b.kind == "row" for b, p in zip(page.blocks, places)) >= 2:
        out: list = []
        for i, (b, p) in enumerate(zip(page.blocks, places)):
            if isinstance(p, dict):
                if not (out and isinstance(out[-1][1], dict)):
                    out.append([12.0 * i, {"rows": 0, "cols": 0, "cells": []}])
                g = out[-1][1]
                g["cells"] += [[g["rows"], c[1], g["rows"] + 1, c[3], c[4]] for c in p["row"]]
                g["rows"], g["cols"] = g["rows"] + 1, max(g["cols"], p["cols"])
            else:
                out.append([12.0 * i, p or [[0.0, min(6.0 * len(b.text), 990.0), b.text]]])
        page.layout = out
    return page


class HtmlReader(TextReader):
    kind = "html"

    def _parts(self) -> Iterator[tuple[Block, None]]:
        p = _Html()
        with open(self._path, encoding=self._encoding, errors="replace") as f:
            for chunk in iter(lambda: f.read(65536), ""):
                p.feed(chunk)
        p.flush()
        yield from ((b, None) for b in p.blocks)


class _Html(HTMLParser):
    SKIP = {"script", "style", "noscript", "nav", "svg", "head"}
    BREAK = {"p", "div", "br", "li", "section", "article", "table", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks: list[Block] = []
        self._buf: list[str] = []
        self._cells: list[str] | None = None
        self._skip = 0
        self._head = False

    def flush(self) -> None:
        t = clean("".join(self._buf)).replace("\n", " ").strip()
        self._buf = []
        if t:
            self.blocks.append(Block("heading" if self._head else "para", t, self._head))

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag == "tr":
            self.flush()
            self._cells = []
        elif tag in ("td", "th") and self._cells is not None:
            self._buf = []
        elif tag in self.BREAK and self._cells is None:
            self.flush()
            self._head = tag[0] == "h" and tag[1:].isdigit()

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self._skip = max(0, self._skip - 1)
        elif tag in ("td", "th") and self._cells is not None:
            self._cells.append(clean("".join(self._buf)).replace("\n", " "))
            self._buf = []
        elif tag == "tr" and self._cells is not None:
            if any(self._cells):
                self.blocks.append(Block("row", " | ".join(self._cells)))
            self._cells = None
        elif tag in self.BREAK and self._cells is None:
            self.flush()
            self._head = False

    def handle_data(self, data):
        if not self._skip:
            self._buf.append(data)


class ImageReader(Reader):
    """A photo, or a scan saved as an image. A TIFF from an office scanner holds a page per frame."""
    kind = "image"

    def __init__(self, path: Path, languages: list[str] | None = None):
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = 120_000_000
        self._path, self._languages = path, languages
        try:
            with Image.open(path) as im:
                self.count = getattr(im, "n_frames", 1)
        except Image.DecompressionBombError:
            raise UnreadableFile("This picture is far too large to read. Scan or photograph the page again at 300 dpi.") from None
        except Exception as e:
            raise UnreadableFile(f"This image cannot be opened ({type(e).__name__}).") from None

    def pages(self, start: int = 1) -> Iterator[Page]:
        for n in range(start, self.count + 1):
            yield self._page(n)

    def _page(self, n: int) -> Page:
        from PIL import Image, ImageOps
        page = Page(n, "photo" if self.count == 1 else f"p. {n}", method="ocr")
        if not ocr.available():
            page.method, page.problem = "unread", "this is a photo, and no OCR engine is installed"
            return page
        try:
            with Image.open(self._path) as im:
                im.seek(n - 1)
                im = ImageOps.exif_transpose(im)                    # phones store rotation as metadata
                if im.has_transparency_data:                        # see-through reads as black on black
                    im = im.convert("RGBA")
                    im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
                im = im.convert("L")
                if max(im.size) < 1500:
                    k = 1500 / max(im.size)
                    im = im.resize((int(im.width * k), int(im.height * k)))
                got, self._languages = ocr.read_scan(im, self._languages)
        except Exception as e:
            page.method, page.problem = "unread", f"the photo could not be read: {str(e)[:120]}"
            return page
        _take_scan(page, got)
        if not page.blocks:
            page.problem = "OCR found no text in this photo"
        elif got.confidence < 70:
            page.problem = f"read by OCR with low confidence ({got.confidence:.0f}%). Check it by eye."
        return page


