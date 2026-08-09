"""IPO Setu — hackathon deck (modern redesign). 14 slides, 16:9.
Dark 'impact' slides for key moments + light content slides, metric tiles, soft-shadow
cards, chips. All figures verified (SEBI ICDR Reg 246 DAP, 2025 SME reforms, 2024 market).
Run: python build_deck.py  ->  IPO-Setu.pptx
"""
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn

# ---- palette ----
NAVY = RGBColor(0x0B, 0x13, 0x28)      # dark background
NAVY2 = RGBColor(0x15, 0x20, 0x3C)     # panel on dark
LIGHT = RGBColor(0xF5, 0xF8, 0xFD)     # light background
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
INK = RGBColor(0x0C, 0x16, 0x2C)       # text on light
SLATE = RGBColor(0x3C, 0x4A, 0x63)
MUTED = RGBColor(0x74, 0x83, 0x9C)
MUTED_D = RGBColor(0x94, 0xA3, 0xC4)   # muted on dark
BLUE = RGBColor(0x2B, 0x5C, 0xE6)      # primary accent
BLUE_D = RGBColor(0x5B, 0x8D, 0xF5)    # accent on dark
BLUE_BG = RGBColor(0xEA, 0xF0, 0xFE)
GREEN = RGBColor(0x15, 0x9E, 0x5B)
GREEN_BG = RGBColor(0xE7, 0xF6, 0xEC)
RED = RGBColor(0xD8, 0x3A, 0x3A)
RED_BG = RGBColor(0xFC, 0xEA, 0xE8)
AMBER = RGBColor(0xC8, 0x7A, 0x0E)
LINE = RGBColor(0xE1, 0xE8, 0xF2)
LINE_D = RGBColor(0x27, 0x34, 0x52)
FONT = "Segoe UI"
FONT_SB = "Segoe UI Semibold"
FONT_L = "Segoe UI Light"
MONO = "Consolas"
W, H = 13.333, 7.5

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(W), Inches(H)
BLANK = prs.slide_layouts[6]


def slide(dark=False, notes=""):
    s = prs.slides.add_slide(BLANK)
    r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(W), Inches(H))
    r.fill.solid(); r.fill.fore_color.rgb = NAVY if dark else LIGHT
    r.line.fill.background(); r.shadow.inherit = False
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s


def _shadow(shape, alpha=82000, blur=0.11, dist=0.05):
    spPr = shape._element.spPr
    for el in spPr.findall(qn('a:effectLst')):
        spPr.remove(el)
    eff = spPr.makeelement(qn('a:effectLst'), {})
    sh = eff.makeelement(qn('a:outerShdw'), {
        'blurRad': str(int(blur * 914400)), 'dist': str(int(dist * 914400)),
        'dir': '5400000', 'rotWithShape': '0'})
    clr = sh.makeelement(qn('a:srgbClr'), {'val': '1A2A4A'})
    clr.append(clr.makeelement(qn('a:alpha'), {'val': str(alpha)}))
    sh.append(clr); eff.append(sh); spPr.append(eff)


def box(s, x, y, w, h, fill=None, line=None, lw=1.0, shape=MSO_SHAPE.RECTANGLE, shadow=False):
    sp = s.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill is None:
        sp.fill.background()
    else:
        sp.fill.solid(); sp.fill.fore_color.rgb = fill
    if line is None:
        sp.line.fill.background()
    else:
        sp.line.color.rgb = line; sp.line.width = Pt(lw)
    sp.shadow.inherit = False
    if shadow:
        _shadow(sp)
    # round corner radius tweak for rounded rects
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        try:
            sp.adjustments[0] = 0.08
        except Exception:
            pass
    return sp


def txt(s, x, y, w, h, lines, size=18, color=INK, bold=False, align=PP_ALIGN.LEFT,
        anchor=MSO_ANCHOR.TOP, leading=1.06, space_after=6, font=FONT):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame; tf.word_wrap = True; tf.vertical_anchor = anchor
    tf.margin_left = 0; tf.margin_right = 0; tf.margin_top = 0; tf.margin_bottom = 0
    for i, ln in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align; p.space_after = Pt(space_after); p.space_before = Pt(0)
        p.line_spacing = leading
        segs = ln if isinstance(ln, list) else [ln]
        for seg in segs:
            ov = seg[1] if isinstance(seg, tuple) else {}
            t = seg[0] if isinstance(seg, tuple) else seg
            r = p.add_run(); r.text = t
            f = r.font
            f.name = ov.get("font", font); f.size = Pt(ov.get("size", size))
            f.bold = ov.get("bold", bold); f.color.rgb = ov.get("color", color)
    return tb


def kicker(s, text, x=0.95, y=0.62, dark=False):
    box(s, x, y + 0.02, 0.32, 0.11, fill=(BLUE_D if dark else BLUE))
    txt(s, x + 0.45, y - 0.06, 9, 0.4,
        [[(text.upper(), {"size": 12.5, "bold": True, "color": (BLUE_D if dark else BLUE)})]],
        font=FONT_SB)


def title(s, text, x=0.95, y=1.02, size=32, dark=False, w=11.5):
    txt(s, x, y, w, 1.5, [[(text, {"size": size, "bold": True, "color": (WHITE if dark else INK)})]],
        font=FONT_SB, leading=1.02)


def footer(s, n, dark=False):
    c = MUTED_D if dark else MUTED
    txt(s, 0.95, 7.12, 9, 0.3, [[("IPO Setu   ·   SEBI Securities Market TechSprint 2026", {"size": 9, "color": c})]])
    txt(s, 11.5, 7.12, 0.9, 0.3, [[(f"{n:02d} / 14", {"size": 9, "color": c, "bold": True})]], align=PP_ALIGN.RIGHT)


def header(s, k, t, n, dark=False, size=32):
    kicker(s, k, dark=dark)
    title(s, t, dark=dark, size=size)
    footer(s, n, dark=dark)


def bullets(s, items, top=2.55, size=18.5, gap=0.82, dark=False, x=0.95, w=11.0):
    y = top
    col = RGBColor(0xC7, 0xD2, 0xE6) if dark else SLATE
    for it in items:
        box(s, x + 0.02, y + 0.12, 0.13, 0.13, fill=(BLUE_D if dark else BLUE), shape=MSO_SHAPE.OVAL)
        segs = it if isinstance(it, list) else [(it, {})]
        line = [[(t, {"size": ov.get("size", size), "color": ov.get("color", col),
                      "bold": ov.get("bold", False), "font": ov.get("font", FONT)})]
                for t, ov in [(x[0], x[1]) if isinstance(x, tuple) else (x, {}) for x in segs]]
        para = [seg[0] for seg in line]
        txt(s, x + 0.42, y, w, 0.8, [para], leading=1.06)
        y += gap


def metric(s, x, y, w, value, label, dark=False, vcolor=None, vsize=30):
    vcolor = vcolor or (BLUE_D if dark else BLUE)
    txt(s, x, y, w, 0.7, [[(value, {"size": vsize, "bold": True, "color": vcolor})]], font=FONT_SB)
    txt(s, x, y + vsize / 58.0 + 0.16, w, 0.5,
        [[(label, {"size": 11.5, "color": (MUTED_D if dark else MUTED)})]], leading=1.05)


def chip(s, x, y, text, w=None, fill=None, tcolor=None, dark=False):
    w = w or (0.24 + len(text) * 0.105)
    fill = fill or (NAVY2 if dark else WHITE)
    tcolor = tcolor or (RGBColor(0xC7, 0xD2, 0xE6) if dark else SLATE)
    c = box(s, x, y, w, 0.42, fill=fill, line=(LINE_D if dark else LINE), lw=1.0, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    txt(s, x, y + 0.085, w, 0.3, [[(text, {"size": 11.5, "color": tcolor, "bold": True})]], align=PP_ALIGN.CENTER, font=FONT_SB)
    return x + w + 0.18


# ==================================================================== 1 · COVER (dark)
s = slide(True, "Good morning. We're Himanshu and Tirth, and our project is IPO Setu — the bridge from an SME to a "
          "listed company. Preparing an SME IPO offer document is the most expensive, opaque step before a company "
          "reaches the public market, and we built the bridge across it. In nine minutes: the problem, our approach, "
          "a live proof on a real filing, and why it's defensible.")
box(s, 0, 0, 0.16, H, fill=BLUE)
box(s, 9.7, -1.5, 6, 6, fill=NAVY2, shape=MSO_SHAPE.OVAL)          # subtle geometric accent
box(s, 10.9, 4.2, 4, 5, fill=RGBColor(0x11, 0x1B, 0x33), shape=MSO_SHAPE.OVAL)
txt(s, 0.95, 0.75, 8, 0.4, [[("SEBI SECURITIES MARKET TECHSPRINT 2026  ·  PROBLEM STATEMENT 4",
                             {"size": 12, "bold": True, "color": BLUE_D})]], font=FONT_SB)
txt(s, 0.92, 2.35, 11, 1.7, [[("IPO Setu", {"size": 66, "bold": True, "color": WHITE})]], font=FONT_SB)
txt(s, 0.95, 3.75, 11, 0.7, [[("AI-assisted SME IPO offer-document studio.", {"size": 23, "color": BLUE_D})]])
txt(s, 0.95, 4.5, 11, 0.6, [[("The bridge from an SME to a listed company —", {"size": 16, "color": MUTED_D}),
                            (" a disclosure-ready draft in an afternoon, not months.", {"size": 16, "color": RGBColor(0xC7,0xD2,0xE6)})]])
box(s, 0.98, 5.85, 3.0, 0.03, fill=LINE_D)
txt(s, 0.95, 6.1, 11, 0.5, [[("Himanshu Chavda", {"size": 14, "bold": True, "color": WHITE}),
                            ("     ·     Tirth Nandha", {"size": 14, "color": MUTED_D})]], font=FONT_SB)

# ==================================================================== 2 · PROBLEM (dark)
s = slide(True, "Here's the tension. The SME IPO market is booming — 243 SME IPOs listed in 2024, raising around "
          "eighty-seven hundred crore, at an average issue size of about thirty-six crore. Demand is real and growing. "
          "But the document that gates every one of those listings — the offer document — is still assembled by hand, "
          "over months, at a cost that runs into crores. The paperwork has not scaled with the market.")
kicker(s, "The Problem", dark=True)
title(s, "The market is booming — the paperwork isn't", dark=True, size=31)
box(s, 0.95, 2.5, 11.45, 1.55, fill=NAVY2, line=LINE_D, lw=1.0, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
metric(s, 1.4, 2.78, 3.3, "243", "SME IPOs listed in 2024", dark=True)
metric(s, 5.5, 2.78, 3.5, "₹8,700 cr", "raised across BSE SME + NSE Emerge", dark=True)
metric(s, 9.5, 2.78, 2.6, "~₹36 cr", "average issue size", dark=True)
txt(s, 0.95, 4.45, 11.4, 0.5, [[("Yet every one of those drafts is still assembled the old way:", {"size": 15, "color": RGBColor(0xC7,0xD2,0xE6)})]])
bullets(s, [
    "Months of manual drafting and due diligence",
    "Costs run into crores before a first draft exists",
    "Numbers drift across versions; exchanges return filings",
], top=5.0, gap=0.62, dark=True, size=16.5)
footer(s, 2, dark=True)

# ==================================================================== 3 · WHY IT FAILS (light)
s = slide(False, "Why is it so slow and expensive? Not because the judgment is hard — because the assembly is. The "
          "offer document is built by hand in Word, across dozens of contributor versions. Revenue appears in a dozen "
          "places and drifts between them; cross-references break; and exchanges bounce filings back for fixable "
          "defects. On top of that the rulebook keeps moving — SEBI's 2025 SME reforms, and the brand-new 2026 "
          "abridged-prospectus mandate. Incumbent Word templates literally predate the current regime. This is an "
          "assembly problem — and assembly is exactly what software should own.")
header(s, "Why It Fails", "The bottleneck is assembly, not judgment", 3, size=31)
cards = [
    ("Manual, in Word", "Dozens of versions; the same number retyped everywhere"),
    ("Numbers drift", "Revenue in a dozen places — they stop agreeing"),
    ("Filings bounce", "Exchanges return drafts for fixable, mechanical defects"),
    ("Rules keep moving", "2025 SME reforms + 2026 Reg 246 — templates predate them"),
]
cw, ch, gap = 5.55, 1.42, 0.35
for i, (t, d) in enumerate(cards):
    cx = 0.95 + (i % 2) * (cw + gap)
    cy = 2.7 + (i // 2) * (ch + gap)
    box(s, cx, cy, cw, ch, fill=WHITE, line=LINE, lw=1.0, shape=MSO_SHAPE.ROUNDED_RECTANGLE, shadow=True)
    box(s, cx, cy + 0.28, 0.09, ch - 0.56, fill=BLUE)
    txt(s, cx + 0.35, cy + 0.26, cw - 0.6, 0.5, [[(t, {"size": 17, "bold": True, "color": INK})]], font=FONT_SB)
    txt(s, cx + 0.35, cy + 0.74, cw - 0.6, 0.6, [[(d, {"size": 13, "color": SLATE})]], leading=1.08)
footer(s, 3)

# ==================================================================== 4 · OPPORTUNITY (light)
s = slide(False, "So here's the opportunity, and the timing is unusually good. First, the market: 243 SME IPOs in a "
          "single year, more than twenty a month — a large, repeatable, growing volume of documents. Second, the "
          "regulation: SEBI's 2026 ICDR amendment introduced a brand-new, standardized ten-to-fifteen-page Draft "
          "Abridged Prospectus under Regulation 246, effective this March. It's a greenfield format no incumbent "
          "template was built for. Software should assemble; the banker should judge; and the same engine can later "
          "help exchanges screen incoming drafts.")
header(s, "The Opportunity", "A repeatable market meets a brand-new mandate", 4, size=31)
# left: market; right: regulation
box(s, 0.95, 2.7, 5.55, 3.35, fill=WHITE, line=LINE, lw=1.0, shape=MSO_SHAPE.ROUNDED_RECTANGLE, shadow=True)
txt(s, 1.3, 2.98, 5, 0.4, [[("REPEATABLE VOLUME", {"size": 12, "bold": True, "color": BLUE})]], font=FONT_SB)
metric(s, 1.3, 3.45, 4.5, "20+ / month", "SME IPOs in 2024 — each needs an offer document", vsize=28)
bullets(s, [
    "50–70% cut in early drafting cost and time",
    "One tool used across many issues",
], top=4.55, gap=0.62, size=15, x=1.15, w=4.6)
box(s, 6.85, 2.7, 5.55, 3.35, fill=NAVY, shape=MSO_SHAPE.ROUNDED_RECTANGLE, shadow=True)
txt(s, 7.2, 2.98, 5, 0.4, [[("GREENFIELD REGULATION", {"size": 12, "bold": True, "color": BLUE_D})]], font=FONT_SB)
metric(s, 7.2, 3.45, 4.8, "Reg 246 · Mar 2026", "standardized 10–15 page Draft Abridged Prospectus", dark=True, vsize=24)
bullets(s, [
    "Mandatory alongside every SME draft offer document",
    "No incumbent Word template was built for it",
], top=4.55, gap=0.62, size=15, x=7.05, dark=True, w=4.6)
footer(s, 4)

# ==================================================================== 5 · APPROACH (dark) — thesis
s = slide(True, "This is the heart of it. Our approach in one line: one canonical data model — validated, drafted, "
          "generated, and certified. The promoter uploads what they already have; we extract it into a single Issuer "
          "Data Model, where every number is entered once and rendered everywhere. A regulation-as-code engine "
          "validates it with citations. An AI layer drafts the narrative with a hard guarantee of no invented numbers. "
          "We generate the abridged and the full offer document. And the merchant banker reviews and certifies. Four "
          "moving parts, one source of truth.")
kicker(s, "Our Approach", dark=True)
title(s, "One data model — validated, drafted, generated, certified", dark=True, size=28)
steps = [
    ("Extract", "Upload records → one Issuer Data Model, entered once", "01"),
    ("Validate", "Regulation-as-code — every check cites its rule", "02"),
    ("Draft & Generate", "AI narrative + the DAP and full DRHP", "03"),
    ("Certify", "The merchant banker reviews and signs off", "04"),
]
cw, gap = 2.72, 0.24
for i, (t, d, n) in enumerate(steps):
    cx = 0.95 + i * (cw + gap)
    box(s, cx, 2.9, cw, 2.55, fill=NAVY2, line=LINE_D, lw=1.0, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    txt(s, cx + 0.28, 3.15, cw - 0.5, 0.6, [[(n, {"size": 26, "bold": True, "color": BLUE_D})]], font=FONT_SB)
    txt(s, cx + 0.28, 3.95, cw - 0.5, 0.5, [[(t, {"size": 17, "bold": True, "color": WHITE})]], font=FONT_SB)
    txt(s, cx + 0.28, 4.4, cw - 0.55, 1.0, [[(d, {"size": 12.5, "color": MUTED_D})]], leading=1.12)
txt(s, 0.95, 5.75, 11.4, 0.5, [[("One number, entered once, rendered everywhere — ", {"size": 14, "color": MUTED_D}),
                               ("consistency by construction.", {"size": 14, "bold": True, "color": WHITE})]])
footer(s, 5, dark=True)

# ==================================================================== 6 · WORKFLOW (light)
s = slide(False, "Concretely, the product is an eight-step guided wizard. Issuer — company and offer basics. "
          "Worklist — what's still needed, in plain language. Financials — restated figures. Documents — upload "
          "and the AI extracts with provenance. Diligence — a rules engine produces a red-amber-green dashboard, "
          "every flag citing its regulation. AI Draft — the narrative, under a numeric-audit guarantee. Generate — "
          "the abridged and full documents as editable Word. Review — the banker signs off each chapter. Every "
          "step is auditable.")
header(s, "System Workflow", "Eight steps — guided and fully auditable", 6, size=31)
steps = [("1", "Issuer", "company + offer"), ("2", "Worklist", "what's missing"),
         ("3", "Financials", "restated figures"), ("4", "Documents", "extract + tie out"),
         ("5", "Diligence", "cited findings"), ("6", "AI Draft", "audited prose"),
         ("7", "Generate", "DAP + DRHP"), ("8", "Review", "banker certifies")]
bw, gap = 1.28, 0.17
y0 = 3.35
for i, (n, t, cap) in enumerate(steps):
    cx = 0.95 + i * (bw + gap)
    hot = i in (3, 5)
    box(s, cx, y0, bw, 1.5, fill=(BLUE if hot else WHITE), line=(None if hot else LINE),
        lw=1.0, shape=MSO_SHAPE.ROUNDED_RECTANGLE, shadow=not hot)
    col = WHITE if hot else INK
    sub = RGBColor(0xCF, 0xDD, 0xF9) if hot else MUTED
    box(s, cx + bw / 2 - 0.22, y0 + 0.2, 0.44, 0.44, fill=(WHITE if hot else BLUE_BG), shape=MSO_SHAPE.OVAL)
    txt(s, cx + bw / 2 - 0.22, y0 + 0.27, 0.44, 0.3, [[(n, {"size": 14, "bold": True, "color": BLUE})]], align=PP_ALIGN.CENTER, font=FONT_SB)
    txt(s, cx - 0.06, y0 + 0.78, bw + 0.12, 0.4, [[(t, {"size": 12.5, "bold": True, "color": col})]], align=PP_ALIGN.CENTER, font=FONT_SB)
    txt(s, cx - 0.1, y0 + 1.14, bw + 0.2, 0.3, [[(cap, {"size": 8.5, "color": sub})]], align=PP_ALIGN.CENTER)
    if i < 7:
        txt(s, cx + bw - 0.04, y0 + 0.5, gap + 0.08, 0.5, [[("›", {"size": 17, "bold": True, "color": BLUE})]], align=PP_ALIGN.CENTER, font=FONT_SB)
txt(s, 0.95, 5.35, 11.4, 0.5, [[("Revenue entered once flows to all eight steps — consistency by construction, not proofreading.",
                               {"size": 13.5, "color": MUTED})]])
footer(s, 6)

# ==================================================================== 7 · ARCHITECTURE (light)
s = slide(False, "Architecturally, everything hangs off one source of truth — the Issuer Data Model, a versioned, "
          "schema-validated JSON. Why not just ask an LLM to write the whole document? Because revenue appears in a "
          "dozen places; render them all from one field and they can never disagree. The rules engine is fully "
          "deterministic — no LLM in the loop — so compliance is reproducible and auditable. The AI touches only "
          "narrative prose, under audit. It's a FastAPI backend and a Next.js front end, and swapping the rulebook "
          "extends it to mainboard or rights issues.")
header(s, "Architecture", "One source of truth — consistency by construction", 7, size=31)
cx, cy = 5.35, 3.5
box(s, cx, cy, 2.65, 1.2, fill=BLUE, shape=MSO_SHAPE.ROUNDED_RECTANGLE, shadow=True)
txt(s, cx, cy + 0.24, 2.65, 0.8, [[("Issuer Data Model", {"size": 15, "bold": True, "color": WHITE})],
                                  [("one number, entered once", {"size": 10, "color": RGBColor(0xCF,0xDD,0xF9)})]],
    align=PP_ALIGN.CENTER, space_after=2, font=FONT_SB)
around = [(0.95, 2.85, "Extraction", "AI + provenance"), (9.75, 2.85, "Validation", "59 cited rules"),
          (0.95, 4.3, "Generation", "DAP + 36-ch DRHP"), (9.75, 4.3, "Review", "Schedule V + audit trail")]
for x, y, t, cap in around:
    box(s, x, y, 2.6, 1.1, fill=WHITE, line=LINE, lw=1.0, shape=MSO_SHAPE.ROUNDED_RECTANGLE, shadow=True)
    box(s, x, y + 0.22, 0.08, 0.66, fill=BLUE)
    txt(s, x + 0.28, y + 0.2, 2.3, 0.4, [[(t, {"size": 14, "bold": True, "color": INK})]], font=FONT_SB)
    txt(s, x + 0.28, y + 0.6, 2.3, 0.4, [[(cap, {"size": 10.5, "color": MUTED})]])
box(s, 3.55, 5.9, 6.25, 0.6, fill=NAVY, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
txt(s, 3.55, 6.02, 6.25, 0.4, [[("FastAPI backend    ·    Next.js wizard    ·    rules-as-data",
                               {"size": 12.5, "bold": True, "color": WHITE})]], align=PP_ALIGN.CENTER, font=FONT_SB)
footer(s, 7)

# ==================================================================== 8 · THE GUARANTEE (dark)
s = slide(True, "This is the slide that matters most to a regulator. An LLM that writes 'we hold a thirty-eight "
          "percent market share' from thin air is worse than useless. So we make it impossible by construction. The "
          "model is never allowed to type a digit — every figure is a token bound to a source field, which we "
          "substitute ourselves. Then a deterministic audit re-scans the finished prose and flags anything that "
          "doesn't trace to the data. Green, traced, clickable to source. Red, a planted fake, caught. We prove it "
          "live with an adversarial toggle. This is the accuracy bar.")
kicker(s, "The Guarantee", dark=True)
title(s, "Zero hallucinated numbers — by construction", dark=True, size=30)
box(s, 0.95, 2.75, 5.55, 2.05, fill=RGBColor(0x0F, 0x24, 0x1B), line=GREEN, lw=1.25, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
txt(s, 1.25, 2.98, 5, 0.4, [[("✓  TRACED TO SOURCE", {"size": 12.5, "bold": True, "color": RGBColor(0x4A,0xD8,0x8E)})]], font=FONT_SB)
txt(s, 1.25, 3.5, 5, 1.0, [[("“…revenue of ₹1,423.56 million…”", {"size": 16, "color": WHITE})]], leading=1.1)
txt(s, 1.25, 4.3, 5, 0.4, [[("↳ financials.periods[FY26].revenueFromOperations", {"size": 10.5, "color": RGBColor(0x4A,0xD8,0x8E), "font": MONO})]])
box(s, 6.85, 2.75, 5.55, 2.05, fill=RGBColor(0x2A, 0x12, 0x12), line=RED, lw=1.25, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
txt(s, 7.15, 2.98, 5, 0.4, [[("⚠  UNSOURCED — FLAGGED", {"size": 12.5, "bold": True, "color": RGBColor(0xFF,0x8B,0x82)})]], font=FONT_SB)
txt(s, 7.15, 3.5, 5, 1.0, [[("“…an estimated 38% market share…”", {"size": 16, "color": WHITE})]], leading=1.1)
txt(s, 7.15, 4.3, 5, 0.4, [[("↳ no source field — the model invented it", {"size": 10.5, "color": RGBColor(0xFF,0x8B,0x82), "font": MONO})]])
txt(s, 0.95, 5.15, 11.5, 0.9,
    [[("The model may never type a digit — every figure is a token bound to a source field; a deterministic",
       {"size": 13.5, "color": RGBColor(0xC7,0xD2,0xE6)})],
     [("numeric audit flags anything invented. Proven live via the adversarial test — no API key required.",
       {"size": 13.5, "color": RGBColor(0xC7,0xD2,0xE6)})]], leading=1.2, space_after=2)
footer(s, 8, dark=True)

# ==================================================================== 9 · BUILT (light)
s = slide(False, "A word on what's actually built — this is not a mock-up. The front end is Next.js; the backend is "
          "Python and FastAPI, with python-docx producing filing-grade Word output. The AI is provider-agnostic — "
          "Anthropic, Gemini, OpenAI, or any OpenAI-compatible endpoint, even a local model — and it runs with no key "
          "at all via a deterministic mock. Fifty-nine citation-backed rules across eighteen sectors; a "
          "thirty-six-chapter full prospectus; Docker, a Playwright browser test that drives the whole flow, and a "
          "schema-validated data model. It's all on GitHub.")
header(s, "Built, Not Mocked", "A working system, end to end", 9, size=31)
# metric row
mrow = [("59", "citation-backed validation rules"), ("36", "chapters in the full DRHP"),
        ("8", "step wizard, browser-tested"), ("0", "API key needed (mock fallback)")]
for i, (v, l) in enumerate(mrow):
    x = 0.95 + i * 2.95
    box(s, x, 2.7, 2.75, 1.35, fill=WHITE, line=LINE, lw=1.0, shape=MSO_SHAPE.ROUNDED_RECTANGLE, shadow=True)
    txt(s, x, 2.88, 2.75, 0.6, [[(v, {"size": 30, "bold": True, "color": BLUE})]], align=PP_ALIGN.CENTER, font=FONT_SB)
    txt(s, x + 0.2, 3.55, 2.35, 0.5, [[(l, {"size": 11, "color": MUTED})]], align=PP_ALIGN.CENTER, leading=1.05)
txt(s, 0.95, 4.55, 6, 0.4, [[("STACK", {"size": 12, "bold": True, "color": BLUE})]], font=FONT_SB)
x = 0.95
for t in ["Next.js", "FastAPI", "python-docx", "provider-agnostic AI", "JSON-Schema", "Docker", "Playwright e2e"]:
    x = chip(s, x, 5.0, t)
txt(s, 0.95, 5.75, 11.4, 0.4, [[("AI provider-agnostic: ", {"size": 12.5, "color": SLATE, "bold": True}),
                               ("Anthropic · Gemini · OpenAI · any OpenAI-compatible / local endpoint (OpenRouter, Ollama).",
                                {"size": 12.5, "color": SLATE})]], font=FONT_SB)
footer(s, 9)

# ==================================================================== 10 · PROOF (light)
s = slide(False, "Here's the proof. We didn't test on a toy — we took a real, live BSE SME filing, Norspin "
          "International Limited, five hundred and four filed pages, and rebuilt it from scratch inside the app. "
          "The structure matches exactly — thirty-six generated chapters against the filing's thirty-three, same "
          "Schedule VI order. Every figure we spot-checked lands correctly. The new mandatory Abridged Prospectus "
          "reaches ninety-two percent word-parity with the filed version. Full validation returned CONDITIONALLY "
          "READY — zero RED findings. The full DRHP is honestly about seven percent of the filing by word count, "
          "because what we generate is structure, computed figures and audited narrative — not the hundreds of "
          "pages of legal prose a real filing carries. That's the honest number, and it's still the strongest "
          "proof point we have.")
header(s, "Proof", "Tested against a real, live SME filing", 10, size=31)
bullets(s, [
    [("Norspin International Limited", {"bold": True, "color": INK}), (" — a real, live BSE SME filing, rebuilt by the tool", {})],
    [("Structure matches exactly", {"bold": True, "color": INK}), (" — 36 chapters vs. the filing's 33; every figure checked correct", {})],
    [("Verdict: ", {}), ("CONDITIONALLY READY", {"bold": True, "color": GREEN}), ("  ·  0 RED findings", {})],
], top=2.7, gap=0.72, size=16.5, w=7.2)
box(s, 8.75, 2.62, 3.6, 3.0, fill=NAVY, shape=MSO_SHAPE.ROUNDED_RECTANGLE, shadow=True)
txt(s, 9.1, 2.9, 3, 0.4, [[("ON THE REAL FILING", {"size": 11, "bold": True, "color": BLUE_D})]], font=FONT_SB)
for i, (v, l) in enumerate([("36", "chapters generated (filing: 33)"), ("92%", "Abridged Prospectus word-parity"), ("0", "RED findings")]):
    yy = 3.35 + i * 0.75
    txt(s, 9.1, yy, 1.2, 0.5, [[(v, {"size": 22, "bold": True, "color": (GREEN if i == 2 else WHITE)})]], font=FONT_SB)
    txt(s, 10.15, yy + 0.12, 2.1, 0.4, [[(l, {"size": 12, "color": MUTED_D})]])
footer(s, 10)

# ==================================================================== 11 · BUSINESS (light)
s = slide(False, "The business case. For the customer, months become days and early drafting cost drops fifty to "
          "seventy percent. We sell it as B2B SaaS — a subscription for merchant-banking firms who prepare many offer "
          "documents, plus a per-document fee, and a self-serve tier for SMEs to produce a hand-off-ready first draft. "
          "Strategically it broadens the SME listing pipeline, which is SEBI's own stated goal, and it scales by "
          "swapping the rulebook — to mainboard IPOs, rights issues, and eventually exchange-side screening.")
header(s, "Business Impact", "Months to days. 50–70% lower drafting cost.", 11, size=31)
cols = [("WHO PAYS", ["Merchant banks — subscription per seat", "SMEs — self-serve, per-document"]),
        ("WHY IT STICKS", ["First-mover on the Reg 246 format", "Rules-as-data — always current"]),
        ("HOW IT SCALES", ["Swap the rulebook: mainboard, rights", "Exchange-side screening (Sandbox)"])]
for i, (hd, items) in enumerate(cols):
    x = 0.95 + i * 3.9
    box(s, x, 2.7, 3.65, 3.1, fill=WHITE, line=LINE, lw=1.0, shape=MSO_SHAPE.ROUNDED_RECTANGLE, shadow=True)
    txt(s, x + 0.32, 2.98, 3, 0.4, [[(hd, {"size": 12, "bold": True, "color": BLUE})]], font=FONT_SB)
    box(s, x + 0.32, 3.42, 0.5, 0.03, fill=LINE)
    yy = 3.7
    for it in items:
        box(s, x + 0.34, yy + 0.11, 0.12, 0.12, fill=BLUE, shape=MSO_SHAPE.OVAL)
        txt(s, x + 0.62, yy, 2.85, 0.7, [[(it, {"size": 13.5, "color": SLATE})]], leading=1.1)
        yy += 0.85
footer(s, 11)

# ==================================================================== 12 · TRADEOFFS (light)
s = slide(False, "Let me be honest about our choices, because a judge will ask. We deliberately do not "
          "disintermediate — the tool prepares, the banker still certifies, preserving the accountability chain the "
          "problem statement protects. We chose a deterministic rules engine over LLM judgment for compliance, because "
          "a regulator needs reproducibility, not a black box. Today we handle text-layer PDFs, not scanned images — "
          "OCR is next. And because the rules are data, not code, they update the day a regulation changes.")
header(s, "Honest Tradeoffs", "Deliberate, defensible choices", 12, size=31)
rows = [("We accelerate — the banker still certifies", "Preserves the accountability chain SEBI protects"),
        ("Deterministic rules, not LLM judgment", "Compliance must be reproducible, not a black box"),
        ("Text-layer PDFs today; OCR next", "We're explicit about the current boundary"),
        ("Rules-as-data, not code", "A regulation change is a data edit, not a redeploy")]
yy = 2.7
for a, b in rows:
    box(s, 0.95, yy, 11.45, 0.78, fill=WHITE, line=LINE, lw=1.0, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    txt(s, 1.25, yy + 0.19, 5.4, 0.5, [[(a, {"size": 15, "bold": True, "color": INK})]], font=FONT_SB)
    txt(s, 6.85, yy + 0.21, 5.3, 0.5, [[(b, {"size": 13, "color": SLATE})]])
    yy += 0.92
footer(s, 12)

# ==================================================================== 13 · ROADMAP (light)
s = slide(False, "Where this goes. Near term: more issuer archetypes — fixed-price and mainboard — and deeper "
          "auto-extraction with OCR, so uploading is truly zero-typing. Then we sharpen the ruleset against real "
          "exchange observation letters, the defects exchanges actually return — the strongest training signal. And "
          "the endgame: the same engine, pointed the other way, does exchange-side automated screening of incoming "
          "drafts — a perfect fit for the SEBI Innovation Sandbox. IPO Setu becomes an operating system for filings.")
header(s, "Roadmap", "From SME IPOs to a filing operating system", 13, size=31)
phases = [("NOW", "Working end-to-end", "DAP + 36-ch DRHP, cited validation, provenance audit, reviewer workspace"),
          ("NEXT", "Zero-typing intake", "OCR + deeper auto-extraction; fixed-price & mainboard archetypes"),
          ("THEN", "Regulator-grade rules", "Tune against real exchange observation letters"),
          ("VISION", "Exchange-side screening", "Same engine screens incoming drafts — SEBI Innovation Sandbox")]
y0 = 3.0
box(s, 1.35, y0 + 0.16, 10.6, 0.03, fill=LINE)
for i, (tag, t, d) in enumerate(phases):
    x = 0.95 + i * 2.98
    box(s, x + 1.1, y0, 0.28, 0.28, fill=(BLUE if i == 0 else WHITE), line=BLUE, lw=1.5, shape=MSO_SHAPE.OVAL)
    txt(s, x, y0 + 0.5, 2.7, 0.3, [[(tag, {"size": 11.5, "bold": True, "color": BLUE})]], font=FONT_SB)
    txt(s, x, y0 + 0.85, 2.7, 0.5, [[(t, {"size": 15, "bold": True, "color": INK})]], font=FONT_SB, leading=1.05)
    txt(s, x, y0 + 1.5, 2.72, 1.3, [[(d, {"size": 12, "color": SLATE})]], leading=1.12)
footer(s, 13)

# ==================================================================== 14 · CLOSE (dark)
s = slide(True, "To close. IPO Setu is the bridge from an SME to a listed company. It prepares the offer document in "
          "an afternoon instead of months; it's accurate and cited, so the output doubles as a compliance work-paper; "
          "every number is provenance-guaranteed; and it preserves the merchant banker's certification. We're the "
          "first tool native to the 2026 Reg 246 regime, it's built and working end-to-end, and it's all on GitHub. "
          "Thank you — we'd love your questions.")
box(s, 0, 0, 0.16, H, fill=BLUE)
box(s, 9.9, -1.5, 6, 6, fill=NAVY2, shape=MSO_SHAPE.OVAL)
kicker(s, "The Ask", dark=True)
title(s, "IPO Setu — the bridge from SME to listed", dark=True, size=34)
bullets(s, [
    "Prepares the document — preserves certification",
    "Accurate, cited, provenance-guaranteed by construction",
    "First-mover on the March-2026 Reg 246 offer-document regime",
], top=2.85, gap=0.66, dark=True, size=16.5)
box(s, 0.95, 5.35, 11.45, 1.15, fill=NAVY2, line=LINE_D, lw=1.0, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
txt(s, 1.3, 5.6, 10.5, 0.4, [[("github.com/himanshu-systems/SEBI-Hackathon", {"size": 16, "bold": True, "color": BLUE_D, "font": MONO})]], font=FONT_SB)
txt(s, 1.3, 6.02, 10.5, 0.3, [[("Himanshu Chavda   ·   Tirth Nandha", {"size": 12.5, "color": MUTED_D})]])
footer(s, 14, dark=True)

prs.save("IPO-Setu.pptx")
print("saved IPO-Setu.pptx · slides:", len(prs.slides._sldIdLst))
