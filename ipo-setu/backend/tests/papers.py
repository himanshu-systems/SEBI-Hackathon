"""Pages as people really send them: turned, crooked, scanned, photographed. What they truly say is known."""
from __future__ import annotations

import io
import json
import math
import random
import struct
from pathlib import Path

import hostile

SCANS = Path(__file__).parent / "data" / "scans"
ROWS = [("Particulars", "FY 2025", "FY 2024", "FY 2023"), ("Revenue from operations", "10,064.84", "6,070.89", "5,121.35"),
        ("Profit before tax", "1,436.93", "551.29", "168.17"), ("Profit after tax", "1,058.30", "387.92", "120.56"), ("Net worth", "2,038.07", "979.77", "471.10")]
TITLE = "RESTATED STATEMENT OF PROFIT AND LOSS (Rs. in lakhs)"


def _page(ops: list[bytes], turn: int = 0) -> bytes:
    body = b"BT /F1 11 Tf " + b" ".join(ops) + b" ET"
    return hostile.pdf([b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>", hostile._page(more=b"/Rotate %d" % turn),
                        hostile._stream(body), hostile._FONT])


def _put(x: float, y: float, text: str, degrees: float = 0, size: int = 11) -> bytes:
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return b"/F1 %d Tf %.6f %.6f %.6f %.6f %.3f %.3f Tm (%s) Tj" % (size, c, s, -s, c, x, y, text.replace("(", r"\(").replace(")", r"\)").encode())


def turned(print_runs: int, page_shown: int) -> bytes:
    """A statement whose lines run in this direction on the page, on a page shown turned by so much."""
    ops, w, h = [], 595, 842
    for i, row in enumerate([(TITLE,), *ROWS]):
        for j, t in enumerate(row):
            x, y = 60 + (j and 170 + j * 90), 60 + 24 * i           # as it is read: to the right and down
            at = {0: (x, h - y), 90: (y, x), 180: (w - x, y), 270: (w - y, h - x)}[print_runs]
            ops.append(_put(*at, t, print_runs))
    return _page(ops, page_shown)


def tilted(degrees: float, stamped: bool = False) -> bytes:
    """The text layer a scanner program leaves on a crooked sheet; ``stamped`` adds a watermark and a note up the margin."""
    ops, c, s = [], math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    for i, row in enumerate(ROWS):
        for j, t in enumerate(row):
            u, v = 60 + (j and 170 + j * 90), -(60 + 24 * i)
            ops.append(_put(u * c - v * s, 800 + u * s + v * c, t, degrees))
    if stamped:
        ops += [_put(120, 640, "DRAFT CONFIDENTIAL", 35, 48), _put(20, 300, "Scanned at the registered office", 90, 9)]
    return _page(ops)


def office(image, dpi: int, seed: int):
    """What an office scanner makes of a clean page: blurred, speckled and compressed."""
    import numpy as np
    from PIL import Image, ImageFilter
    image = image.convert("L").filter(ImageFilter.GaussianBlur(0.6 if dpi < 200 else 0.9))
    noise = np.random.default_rng(seed).normal(128, 26, (image.height, image.width))        # Pillow's own cannot be repeated
    image = Image.blend(image, Image.fromarray(noise.clip(0, 255).astype(np.uint8)), 0.12)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=45)
    return Image.open(out).convert("RGB")


def scanned(path, pages, dpi: int, to: Path, turn: float | None = None, seed: int = 7) -> Path:
    """These pages of a PDF as a scan, each a little crooked, or all turned by so many degrees."""
    from ipo_setu.knowledge.pdftext import PdfFile
    rnd = random.Random(seed)
    with PdfFile(path) as pdf:
        images = []
        for n in pages:
            by = rnd.uniform(-0.6, 0.6) if turn is None else turn
            images.append(office(pdf.render(n, dpi / 72).convert("L").rotate(by, resample=3, expand=turn is not None, fillcolor=255), dpi, seed))
    images[0].save(to, "PDF", resolution=dpi, save_all=True, append_images=images[1:])
    return to


def printed_in(language: str) -> dict:
    """What the scan of this language says: lines of words with a figure in them, and the rows of a table."""
    return json.loads((SCANS / "printed.json").read_text(encoding="utf-8"))[language]


# ------------------------------------------------------------------ pages drawn line by line

_FACES = {"F1": "Helvetica", "F2": "Helvetica-Bold", "F3": "Times-Italic"}
_PRINTED = {"F4": 400, "F5": 700}           # as "Microsoft: Print To PDF" writes them: only the font file knows which one is bold


def words(x: float, y: float, text: str, size: float = 11, face: str = "F1", apart: float = 0) -> bytes:
    """Words at a place, with letters set apart by so much. "Bidder~shall" is printed as two words with no space between them
    in the text, only a gap of 0.13 of the size, as in a line that was pressed together."""
    said = b" -130 ".join(b"(" + p.replace("(", r"\(").replace(")", r"\)").encode("cp1252") + b")" for p in text.split("~"))
    return b"BT /%s %.2f Tf %.2f Tc %.2f %.2f Td [%s] TJ ET" % (face.encode(), size, apart, x, y, said)


def rule(x0: float, y0: float, x1: float, y1: float) -> bytes:
    return b"%.2f %.2f %.2f %.2f re f" % (x0, y0, max(x1 - x0, 0.5), max(y1 - y0, 0.5))


def ruled(xs: list[float], ys: list[float], one_shape: bool = False) -> bytes:
    """The borders of a table; Windows prints several of them as one shape."""
    bars = [rule(xs[0], y, xs[-1], y) for y in ys] + [rule(x, min(ys), x, max(ys)) for x in xs]
    return b"\n".join(b[:-2] for b in bars) + b" f" if one_shape else b"\n".join(bars)


def _printed(weight: int, at: int) -> list[bytes]:
    """A font with a nonsense thickness: what the PDF says of it, and its file, the smallest one that can be opened."""
    tables = {b"OS/2": struct.pack(">HhHHH", 4, 500, weight, 5, 0) + b"\0" * 86,
              b"head": struct.pack(">IIIIHH", 0x10000, 0, 0, 0x5F0F3CF5, 0, 1000) + b"\0" * 24 + struct.pack(">HHhhh", 0, 8, 2, 0, 0),
              b"hhea": struct.pack(">IhhhH", 0x10000, 900, -200, 0, 500) + b"\0" * 22 + struct.pack(">H", 1),
              b"hmtx": struct.pack(">Hh", 500, 0), b"loca": b"\0" * 4, b"maxp": struct.pack(">IH", 0x10000, 1) + b"\0" * 26}
    file, body = struct.pack(">IHHHH", 0x10000, len(tables), 64, 2, 32), b""
    for tag, table in tables.items():
        file += tag + struct.pack(">III", 0, 12 + 16 * len(tables) + len(body), len(table))
        body += table + b"\0" * (-len(table) % 4)
    file += body
    name = b"/CIDFont+F%d" % weight
    return [b"<< /Type /Font /Subtype /TrueType /BaseFont %s /Encoding /WinAnsiEncoding /FirstChar 32 /LastChar 126 /Widths [%s] /FontDescriptor %d 0 R >>"
            % (name, b"500 " * 95, at + 1),
            b"<< /Type /FontDescriptor /FontName %s /Flags 32 /FontBBox [-600 -300 2000 1000] /ItalicAngle 0 /Ascent 900 /Descent -200 "
            b"/CapHeight 700 /StemV 1015 /FontFile2 %d 0 R >>" % (name, at + 2), hostile._stream(file, b"/Length1 %d" % len(file))]


def drawn(*pages: list[bytes]) -> bytes:
    """A PDF of such pages."""
    fonts = {f: n for n, f in enumerate(_FACES, 3)} | {f: 3 + len(_FACES) + 3 * i for i, f in enumerate(_PRINTED)}
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b""] + [b"<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding >>" % f.encode() for f in _FACES.values()]
    for weight in _PRINTED.values():
        objects += _printed(weight, len(objects) + 1)
    use = b" ".join(b"/%s %d 0 R" % (f.encode(), n) for f, n in fonts.items())
    kids = []
    for ops in pages:
        objects.append(hostile._stream(b"\n".join(ops)))
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents %d 0 R /Resources << /Font << %s >> >> >>" % (len(objects), use))
        kids.append(b"%d 0 R" % len(objects))
    objects[1] = b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(kids), b" ".join(kids))
    return hostile.pdf(objects)
