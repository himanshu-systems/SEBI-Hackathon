"""Damaged, misnamed and hostile files, built here so that nothing dangerous is kept in the repository."""
from __future__ import annotations

import hashlib
import io
import re
import struct
import zipfile
import zlib

from conftest import make_pdf

SECRET = "/etc/passwd"
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
SAID = "The monthly rent of the Bhiwandi warehouse is Rs. 85,000."


def pdf(objects: list[bytes]) -> bytes:
    """A PDF from its objects, the first of which is the catalogue."""
    out, at = b"%PDF-1.6\n", []
    for n, body in enumerate(objects, 1):
        at.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (n, body)
    table = len(out)
    return out + b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % a for a in at) + \
        b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, table)


def _stream(body: bytes, extra: bytes = b"") -> bytes:
    return b"<< /Length %d %s >>\nstream\n%s\nendstream" % (len(body), extra, body)


_FONT = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
_TEXT = b"BT /F1 12 Tf 72 740 Td (" + SAID.encode() + b") Tj ET"


def _page(box: bytes = b"[0 0 595 842]", contents: bytes = b"4 0 R", more: bytes = b"") -> bytes:
    return b"<< /Type /Page /Parent 2 0 R /MediaBox %s /Contents %s /Resources << /Font << /F1 5 0 R >> >> %s >>" % (box, contents, more)


def _one_page(**kw) -> bytes:
    return pdf([b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>", _page(**kw), _stream(_TEXT), _FONT])


def locked_pdf(password: bytes = b"secret") -> bytes:
    """A PDF that asks for a password (standard security handler, 40-bit)."""
    pad = bytes.fromhex("28BF4E5E4E758A4164004E56FFFA01082E2E00B6D0683E802F0CA9FE6453697A")

    def rc4(key: bytes, data: bytes) -> bytes:
        s, j, out = list(range(256)), 0, bytearray()
        for i in range(256):
            j = (j + s[i] + key[i % len(key)]) % 256
            s[i], s[j] = s[j], s[i]
        i = j = 0
        for b in data:
            i = (i + 1) % 256
            j = (j + s[i]) % 256
            s[i], s[j] = s[j], s[i]
            out.append(b ^ s[(s[i] + s[j]) % 256])
        return bytes(out)
    me, ident = (password + pad)[:32], b"0123456789abcdef"
    owner = rc4(hashlib.md5(me, usedforsecurity=False).digest()[:5], me)
    key = hashlib.md5(me + owner + struct.pack("<i", -4) + ident, usedforsecurity=False).digest()[:5]
    user = rc4(key, pad)

    def sealed(n: int, data: bytes) -> bytes:
        return rc4(hashlib.md5(key + struct.pack("<I", n)[:3] + b"\0\0", usedforsecurity=False).digest()[:10], data)
    body = pdf([b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>", _page(), _stream(sealed(4, _TEXT)), _FONT,
                b"<< /Filter /Standard /V 1 /R 2 /O <%s> /U <%s> /P -4 >>" % (owner.hex().encode(), user.hex().encode())])
    return body.replace(b"/Root 1 0 R", b"/Root 1 0 R /Encrypt 6 0 R /ID [<%s> <%s>]" % (ident.hex().encode(), ident.hex().encode()))


def docx(document: str, **more: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" '
                   'ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" '
                   'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", document)
        for name, body in more.items():
            z.writestr(name, body)
    return out.getvalue()


def _doc(body: str, before: str = "") -> str:
    return f'<?xml version="1.0"?>{before}<w:document {W}><w:body>{body}</w:body></w:document>'


def _p(text: str) -> str:
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"


def _lies(data: bytes) -> bytes:
    """The archive says its document is 100 bytes long."""
    out, at = bytearray(data), 0
    for sig, where in ((b"PK\x01\x02", 24), (b"PK\x03\x04", 22)):
        at = 0
        while (at := bytes(out).find(sig, at)) >= 0:
            name_at = at + (46 if sig == b"PK\x01\x02" else 30)
            if bytes(out[name_at:name_at + 17]) == b"word/document.xml":
                out[at + where:at + where + 4] = struct.pack("<I", 100)
            at += 4
    return bytes(out)


def sheet(fill) -> bytes:
    import openpyxl
    book = openpyxl.Workbook()
    fill(book.active)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def picture(kind: str, mode: str = "RGB", size=(640, 480), **kw) -> bytes:
    from PIL import Image
    out = io.BytesIO()
    Image.new(mode, size, "white" if mode != "I;16" else 65535).save(out, kind, **kw)
    return out.getvalue()


def _huge_png(side: int) -> bytes:
    """A small file that says it is a picture of side × side pixels."""
    def chunk(name: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + name + body + struct.pack(">I", zlib.crc32(name + body))
    rows = zlib.compressobj(9)
    line = b"\0" + b"\xff" * ((side + 7) // 8)
    body = b"".join(rows.compress(line) for _ in range(side)) + rows.flush()
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 1, 0, 0, 0, 0)) + chunk(b"IDAT", body) + chunk(b"IEND", b"")


def _zip(name: str, mimetype: str = "") -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        if mimetype:
            z.writestr("mimetype", mimetype)
        z.writestr(name, "<x/>")
    return out.getvalue()


def private(text: str) -> bool:
    """Does it show something no user should see: a path, a line of code, a file of this machine?"""
    return bool(re.search(r"Traceback|/home/|/usr/|/tmp/|site-packages|\.py\b|root:x?:0", text))


_GOOD = make_pdf([SAID], ["Page two"])
_LAUGH = "".join(f'<!ENTITY a{i} "{f"&a{i - 1};" * 10}">' for i in range(1, 12))
_DEEP = "<w:tbl><w:tr><w:tc>" * 3000 + _p("deep") + "</w:tc></w:tr></w:tbl>" * 3000

#: name -> (how to build it, what must come of it): "read", or words the refusal must contain, or "" for either
FILES = {
    # PDF
    "cut-short.pdf": (lambda: _GOOD[:int(len(_GOOD) * 0.6)], ""),
    "only-a-header.pdf": (lambda: b"%PDF-1.7\n" + bytes(range(256)) * 40, "could not"),
    "no-pages.pdf": (lambda: pdf([b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Count 0 /Kids [] >>"]), "could not"),
    "pages-in-a-circle.pdf": (lambda: pdf([b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Count 5 /Kids [2 0 R 2 0 R] >>"]), ""),
    "says-a-hundred-million-pages.pdf": (lambda: pdf([b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Count 100000000 /Kids [3 0 R] >>",
                                                  _page(), _stream(_TEXT), _FONT]), ""),
    "page-of-no-size.pdf": (lambda: _one_page(box=b"[0 0 0 0]"), ""),
    "page-as-big-as-a-city.pdf": (lambda: _one_page(box=b"[0 0 900000000 900000000]"), ""),
    "page-with-negative-size.pdf": (lambda: _one_page(box=b"[595 842 0 0]"), "read"),
    "turned-page.pdf": (lambda: _one_page(more=b"/Rotate 90"), "read"),
    "contents-missing.pdf": (lambda: _one_page(contents=b"99 0 R"), ""),
    "inflates.pdf": (lambda: pdf([b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>", _page(),
                              _stream(zlib.compress(b" " * 150_000_000 + _TEXT, 9), b"/Filter /FlateDecode"), _FONT]), ""),
    "needs-a-password.pdf": (lambda: locked_pdf(), "password"),
    "pdf-called-word.docx": (lambda: _GOOD, "read"),
    "pdf-after-some-mail-headers.pdf": (lambda: b"X-Header: 1\r\n\r\n" + _GOOD, "read"),
    # Word
    "billion-laughs.docx": (lambda: docx(_doc(_p("&a11;"), f'<!DOCTYPE w [<!ENTITY a0 "ha">{_LAUGH}]>')), ""),
    "reads-the-server.docx": (lambda: docx(_doc(_p("&x;") + _p(SAID), f'<!DOCTYPE w [<!ENTITY x SYSTEM "file://{SECRET}">]>')), ""),
    "calls-home.docx": (lambda: docx(_doc(_p("&x;") + _p(SAID), '<!DOCTYPE w [<!ENTITY x SYSTEM "http://127.0.0.1:9/x">]>')), ""),
    "table-of-a-billion-columns.docx": (lambda: docx(_doc('<w:tbl><w:tr><w:tc><w:tcPr><w:gridSpan w:val="1000000000"/></w:tcPr>' + _p("Rent")
                                                      + "</w:tc><w:tc>" + _p("85,000") + "</w:tc></w:tr></w:tbl>")), "read"),
    "span-is-a-word.docx": (lambda: docx(_doc('<w:tbl><w:tr><w:tc><w:tcPr><w:gridSpan w:val="two"/></w:tcPr>' + _p("Rent 85,000") + "</w:tc></w:tr></w:tbl>")), "read"),
    "tables-inside-tables.docx": (lambda: docx(_doc(_DEEP)), "could not"),
    "wrong-xml.docx": (lambda: docx("<w:document"), "could not be opened"),
    "nothing-in-it.docx": (lambda: docx(_doc("")), "no readable"),
    "lies-about-its-size.docx": (lambda: _lies(docx(_doc(_p(SAID * 200)))), ""),
    # Excel
    "sixteen-thousand-columns.xlsx": (lambda: sheet(lambda s: [s.cell(1, 16384, "Rent"), s.cell(2, 16384, 85000)]), "read"),
    "a-million-empty-rows.xlsx": (lambda: sheet(lambda s: [s.cell(1, 1, "Rent"), s.cell(1_048_576, 1, 85000)]), "read"),
    "errors-in-cells.xlsx": (lambda: sheet(lambda s: [s.append(["Item", "Amount"]), s.append(["Rent", "#DIV/0!"]), s.append(["Power", "#REF!"])]), "read"),
    # text
    "one-long-line.txt": (lambda: b"rent 85,000 " * 700_000, "read"),
    "nothing-but-spaces.txt": (lambda: b" \n\t\r\n" * 2000, "no readable"),
    "zero-bytes-inside.csv": (lambda: b"Item,Amount\r\n" + b"x" * 600 + b"\r\nRe\x00nt,85000\r\n", ""),
    "two-byte.txt": (lambda: SAID.encode("utf-16"), "read"),
    "semicolons.csv": (lambda: "Item;Amount\nRent;85000\nPower;1200\n".encode(), "read"),
    "half-a-letter.txt": (lambda: "मासिक किराया 85,000 रुपये है।".encode()[:-5], "read"),
    "scripts.html": (lambda: b"<html><script>alert(1)</script><body onload=alert(2)><p>" + SAID.encode() + b"</p></body></html>", "read"),
    "never-closed.html": (lambda: b"<table><tr><td>" * 3000 + SAID.encode(), ""),
    # pictures
    "bomb.png": (lambda: _huge_png(30_000), "large"),
    "cut.jpg": (lambda: picture("JPEG")[:900], ""),
    "a-dot.png": (lambda: picture("PNG", size=(1, 1)), ""),
    "for-print.jpg": (lambda: picture("JPEG", "CMYK"), ""),
    "sixteen-bit.png": (lambda: picture("PNG", "I;16"), ""),
    "turned.jpg": (lambda: picture("JPEG", exif=b"Exif\0\0II*\0\x08\0\0\0\x01\0\x12\x01\x03\0\x01\0\0\0\x06\0\0\0\0\0\0\0"), ""),
    # things people really send
    "from-an-iphone.heic": (lambda: b"\0\0\0\x18ftypheic\0\0\0\0mif1heic" + b"\0" * 600, "JPEG"),
    "letter.rtf": (lambda: rb"{\rtf1\ansi\deff0 {\fonttbl{\f0 Arial;}}\f0\fs24 " + SAID.encode() + b"\\par}", "RTF"),
    "slides.pptx": (lambda: _zip("ppt/presentation.xml"), "PDF"),
    "from-libreoffice.odt": (lambda: _zip("content.xml", mimetype="application/vnd.oasis.opendocument.text"), "PDF"),
    "mail.msg": (lambda: b"\xd0\xcf\x11\xe0" + b"\0" * 600, "old-format"),
    "packed.rar": (lambda: b"Rar!\x1a\x07\x01\0" + b"\0" * 600, "not supported"),
}
