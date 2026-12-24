"""Pages as people really send them: turned, crooked, scanned, photographed. What they truly say is known."""
from __future__ import annotations

import io
import json
import math
import random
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
