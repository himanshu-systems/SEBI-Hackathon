"""IPO Setu — 4-slide jury deck.  Direct python-pptx build.
Dark-navy 16:9 slides, all figures sourced from FACTS.md.

Run:  python build_jury_deck.py
Out:  Jury-Deck-IPO-Setu.pptx
"""
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn

# ── palette ──────────────────────────────────────────────────────────────────
BG       = RGBColor(0x0A, 0x11, 0x22)
CARD     = RGBColor(0x12, 0x1B, 0x36)
CARD_HL  = RGBColor(0x0E, 0x17, 0x30)
BORDER   = RGBColor(0x26, 0x32, 0x57)
WHITE    = RGBColor(0xFF, 0xFF, 0xFF)
BODY     = RGBColor(0x9A, 0xA7, 0xCC)
MUTED    = RGBColor(0x5B, 0x67, 0x90)
ACCENT   = RGBColor(0x8A, 0xB0, 0xFF)
BLUE     = RGBColor(0x3D, 0x6F, 0xF0)
GREEN    = RGBColor(0x22, 0xC5, 0x5E)
RED      = RGBColor(0xF1, 0x49, 0x5B)
GREEN_BG = RGBColor(0x12, 0x33, 0x21)
RED_BG   = RGBColor(0x3A, 0x16, 0x20)
PURPLE   = RGBColor(0xA7, 0x8B, 0xFA)
PURPLE_BG = RGBColor(0x1E, 0x17, 0x30)
SKY      = RGBColor(0x38, 0xBD, 0xF8)
SKY_BG   = RGBColor(0x18, 0x20, 0x30)

FONT     = "Segoe UI"
MONO     = "Consolas"

W, H = 13.333, 7.5  # 16:9 inches

prs = Presentation()
prs.slide_width  = Inches(W)
prs.slide_height = Inches(H)
BLANK = prs.slide_layouts[6]


# ── helpers ──────────────────────────────────────────────────────────────────
def _emu(inches):
    return Inches(inches)

def slide_bg(notes=""):
    s = prs.slides.add_slide(BLANK)
    bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(W), Inches(H))
    bg.fill.solid(); bg.fill.fore_color.rgb = BG
    bg.line.fill.background(); bg.shadow.inherit = False
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s

def rounded_rect(s, x, y, w, h, fill=CARD, border_color=BORDER, border_width=1.0, radius=0.12):
    sp = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,
                             _emu(x), _emu(y), _emu(w), _emu(h))
    sp.fill.solid(); sp.fill.fore_color.rgb = fill
    sp.line.color.rgb = border_color; sp.line.width = Pt(border_width)
    sp.shadow.inherit = False
    # adjust corner radius
    prstGeom = sp._element.spPr.prstGeom
    avLst = prstGeom.find(qn('a:avLst'))
    if avLst is not None:
        for gd in avLst.findall(qn('a:gd')):
            avLst.remove(gd)
        gd = avLst.makeelement(qn('a:gd'), {'name': 'adj', 'fmla': f'val {int(radius * 100000 / max(w, h))}'})
        avLst.append(gd)
    return sp

def pill(s, x, y, w, h, fill=CARD, border_color=BORDER, border_width=1.0):
    sp = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,
                             _emu(x), _emu(y), _emu(w), _emu(h))
    sp.fill.solid(); sp.fill.fore_color.rgb = fill
    sp.line.color.rgb = border_color; sp.line.width = Pt(border_width)
    sp.shadow.inherit = False
    return sp

def label(s, x, y, w, h, text, font_name=FONT, font_size=12, bold=False,
          color=WHITE, align=PP_ALIGN.LEFT, italic=False, spacing=0):
    tb = s.shapes.add_textbox(_emu(x), _emu(y), _emu(w), _emu(h))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run()
    r.text = text
    r.font.name = font_name
    r.font.size = Pt(font_size)
    r.font.bold = bold
    r.font.italic = italic
    r.font.color.rgb = color
    if spacing:
        r.font._element.attrib[qn('a:spc')] = str(int(spacing * 100))
    return tb

def multiline(s, x, y, w, h, lines, font_name=FONT, font_size=13, color=BODY, line_spacing=1.2):
    """lines: list of (text, optional_overrides_dict)"""
    tb = s.shapes.add_textbox(_emu(x), _emu(y), _emu(w), _emu(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, item in enumerate(lines):
        if isinstance(item, str):
            txt, overrides = item, {}
        else:
            txt, overrides = item
        if i == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        p.space_after = Pt(overrides.get('space_after', 2))
        p.line_spacing = Pt(int(font_size * line_spacing))
        r = p.add_run()
        r.text = txt
        r.font.name = overrides.get('font_name', font_name)
        r.font.size = Pt(overrides.get('font_size', font_size))
        r.font.bold = overrides.get('bold', False)
        r.font.italic = overrides.get('italic', False)
        r.font.color.rgb = overrides.get('color', color)
    return tb

def thin_line(s, x, y, w, color=BORDER, width=1.0):
    ln = s.shapes.add_shape(MSO_SHAPE.RECTANGLE,
                             _emu(x), _emu(y), _emu(w), Pt(width))
    ln.fill.solid(); ln.fill.fore_color.rgb = color
    ln.line.fill.background(); ln.shadow.inherit = False
    return ln

def accent_bar(s, x, y, w=0.22, h=0.03):
    bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE,
                              _emu(x), _emu(y), _emu(w), _emu(h))
    bar.fill.solid(); bar.fill.fore_color.rgb = BLUE
    bar.line.fill.background(); bar.shadow.inherit = False
    return bar

def section_tag(s, x, y, text):
    accent_bar(s, x, y)
    label(s, x + 0.26, y - 0.02, 4, 0.22, text,
          font_name=MONO, font_size=11, bold=True, color=ACCENT, spacing=1.5)

def footer(s, left_text, page_num, center="github.com/himanshu-systems/SEBI-Hackathon"):
    thin_line(s, 0.5, 6.80, 12.33, color=BORDER, width=1)
    label(s, 0.5, 6.88, 4, 0.25, left_text,
          font_name=MONO, font_size=10, color=MUTED)
    label(s, 4.5, 6.88, 4.33, 0.25, center,
          font_name=MONO, font_size=10, color=ACCENT, align=PP_ALIGN.CENTER)
    label(s, 10.5, 6.88, 2.33, 0.25, page_num,
          font_name=MONO, font_size=10, color=MUTED, align=PP_ALIGN.RIGHT)


# ═══════════════════════════════════════════════════════════════════════════════
#  SLIDE 1 — COVER
# ═══════════════════════════════════════════════════════════════════════════════
s1 = slide_bg(notes="Cover slide. 243 SME IPOs in 2024 (₹8,700cr). SEBI Reg 246 effective 21 March 2026. IPO Setu is the first tool built natively for the DAP regime.")

thin_line(s1, 0.5, 2.03, 12.33)

# Header
accent_bar(s1, 0.5, 0.47)
label(s1, 0.78, 0.43, 8, 0.22, "SEBI SECURITIES MARKET TECHSPRINT 2026 · PROBLEM STATEMENT 4",
      font_name=MONO, font_size=11, bold=True, color=ACCENT, spacing=1.5)
label(s1, 0.5, 1.12, 8, 0.75, "IPO Setu",
      font_size=54, bold=True, color=WHITE)
label(s1, 0.5, 1.58, 8, 0.3, "AI-Assisted SME IPO Offer Document Studio",
      font_size=18, color=BODY)
label(s1, 0.5, 1.80, 8, 0.22, "The bridge from an SME to a listed company.",
      font_size=14, italic=True, color=ACCENT)

# THE PROBLEM column
section_tag(s1, 0.5, 2.28, "THE PROBLEM")
multiline(s1, 0.5, 2.56, 4.2, 0.55, [
    ("Booming demand.", {'bold': True, 'color': WHITE, 'font_size': 20}),
    ("Paperwork that hasn't scaled.", {'bold': True, 'color': WHITE, 'font_size': 20}),
])

# Metric tiles
for i, (val, sub) in enumerate([("243", "SME IPOs · 2024"), ("₹8,700cr", "RAISED IN 2024"), (">20/mo", "ISSUE PACE")]):
    bx = 0.5 + i * 1.5
    rounded_rect(s1, bx, 3.3, 1.35, 0.8)
    label(s1, bx + 0.12, 3.6, 1.1, 0.3, val, font_name=MONO, font_size=19, bold=True, color=WHITE)
    label(s1, bx + 0.12, 3.88, 1.1, 0.18, sub, font_name=MONO, font_size=9, color=BODY)

multiline(s1, 0.5, 4.3, 4.6, 0.8, [
    "Every offer document is still hand-assembled —",
    "months of drafting, costs into crores, and",
    "numbers that drift across dozens of Word files.",
], font_size=12.5, color=BODY)
label(s1, 0.5, 5.0, 5, 0.2, "The regulatory framework changed 3× in 18 months.",
      font_size=13, bold=True, color=ACCENT)

# THE OPPORTUNITY column
section_tag(s1, 5.2, 2.28, "THE OPPORTUNITY")
multiline(s1, 5.2, 2.56, 7.5, 0.55, [
    ("A brand-new mandate.", {'bold': True, 'color': WHITE, 'font_size': 20}),
    ("No incumbent template exists.", {'bold': True, 'color': WHITE, 'font_size': 20}),
])

# Regulation card
rounded_rect(s1, 5.2, 3.3, 7.63, 1.25, border_color=BORDER)
label(s1, 5.5, 3.5, 5, 0.25, "SEBI ICDR Regulation 246",
      font_size=16, bold=True, color=WHITE)
label(s1, 5.5, 3.76, 5, 0.2, "EFFECTIVE 21 MARCH 2026",
      font_name=MONO, font_size=10, bold=True, color=ACCENT, spacing=1)
multiline(s1, 5.5, 3.98, 7, 0.5, [
    "Draft Abridged Prospectus is now mandatory —",
    "standardized 10–15 pages, filed with the draft offer document.",
], font_size=12.5, color=BODY)

# Emphasis strip
rounded_rect(s1, 5.2, 4.72, 7.63, 0.6, fill=CARD_HL, border_color=BLUE, border_width=1.5)
multiline(s1, 5.5, 4.78, 7, 0.5, [
    ("IPO Setu is the first tool built", {'bold': True, 'color': WHITE, 'font_size': 14}),
    ("natively for the March-2026 DAP regime.", {'bold': True, 'color': WHITE, 'font_size': 14}),
])

footer(s1, "Himanshu Chavda · Tirth Nandha · Dhrupal Nandha", "01 / 04")


# ═══════════════════════════════════════════════════════════════════════════════
#  SLIDE 2 — APPROACH
# ═══════════════════════════════════════════════════════════════════════════════
s2 = slide_bg(notes="Approach: Upload → Validate → AI Draft → Generate → Certify. Zero hallucinated numbers by construction — fact-token substitution + deterministic numeric audit.")

thin_line(s2, 0.5, 1.2, 12.33)

accent_bar(s2, 0.5, 0.47)
label(s2, 0.78, 0.43, 4, 0.22, "OUR APPROACH",
      font_name=MONO, font_size=11, bold=True, color=ACCENT, spacing=1.5)
label(s2, 0.5, 0.88, 12, 0.4, "One data model — checked, drafted, generated, certified.",
      font_size=26, bold=True, color=WHITE)

# Workflow section
section_tag(s2, 0.5, 1.4, "HOW IT WORKS — EIGHT AUDITABLE STEPS, CONDENSED")

# Workflow nodes
steps = [
    ("Upload", "PDF / DOCX RECORDS", False),
    ("Validate", "60 CITED RULES", False),
    ("AI Draft", "ZERO INVENTED #s", True),
    ("Generate", "DAP + FULL DRHP", False),
    ("Certify", "BANKER SIGN-OFF", False),
]
node_w = 1.55
gap = 0.42
start_x = 0.7
for i, (title, sub, highlight) in enumerate(steps):
    nx = start_x + i * (node_w + gap)
    bcolor = BLUE if highlight else BORDER
    bwidth = 1.5 if highlight else 1.0
    rounded_rect(s2, nx, 1.85, node_w, 1.0, border_color=bcolor, border_width=bwidth)
    label(s2, nx, 2.22, node_w, 0.25, title,
          font_size=13, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
    label(s2, nx, 2.45, node_w, 0.2, sub,
          font_name=MONO, font_size=8.5, color=ACCENT if highlight else BODY, align=PP_ALIGN.CENTER)

    # Arrow between nodes
    if i < len(steps) - 1:
        ax = nx + node_w + 0.05
        arrow = s2.shapes.add_shape(MSO_SHAPE.ISOSCELES_TRIANGLE,
                                     _emu(ax), _emu(2.27), _emu(0.15), _emu(0.15))
        arrow.fill.solid(); arrow.fill.fore_color.rgb = BLUE
        arrow.line.fill.background(); arrow.shadow.inherit = False
        arrow.rotation = 90

# Guarantee section
section_tag(s2, 0.5, 3.1, "THE GUARANTEE")
label(s2, 0.5, 3.38, 10, 0.3, "Zero hallucinated numbers — by construction.",
      font_size=20, bold=True, color=WHITE)
multiline(s2, 0.5, 3.68, 12, 0.3, [
    ("Every figure in the AI-drafted narrative is a token bound to a source field. The model may never type a digit — proven live with an adversarial test.",
     {'font_size': 12.5}),
], font_size=12.5, color=BODY)

# ✅ Traced card
rounded_rect(s2, 0.5, 4.1, 5.95, 1.55, border_color=GREEN, border_width=1.5)
pill(s2, 0.68, 4.28, 1.4, 0.24, fill=GREEN_BG, border_color=GREEN)
label(s2, 0.78, 4.28, 1.2, 0.24, "✓ TRACED TO SOURCE",
      font_name=MONO, font_size=9.5, bold=True, color=GREEN, align=PP_ALIGN.LEFT)
label(s2, 0.68, 4.72, 3, 0.2, "REVENUE — RESTATED FY24",
      font_name=MONO, font_size=9.5, color=BODY)
label(s2, 0.68, 5.0, 3, 0.35, "₹412.6 Cr",
      font_name=MONO, font_size=26, bold=True, color=WHITE)
label(s2, 0.68, 5.35, 4, 0.2, "← financials.restated[2].revenue",
      font_name=MONO, font_size=10, color=MUTED)

# ✗ Flagged card
rounded_rect(s2, 6.75, 4.1, 5.95, 1.55, border_color=RED, border_width=1.5)
pill(s2, 6.93, 4.28, 1.7, 0.24, fill=RED_BG, border_color=RED)
label(s2, 7.05, 4.28, 1.5, 0.24, "✗ UNSOURCED — FLAGGED",
      font_name=MONO, font_size=9.5, bold=True, color=RED, align=PP_ALIGN.LEFT)
label(s2, 6.93, 4.72, 3, 0.2, "CLAIMED IN DRAFT TEXT",
      font_name=MONO, font_size=9.5, color=BODY)
label(s2, 6.93, 5.0, 4, 0.35, '"38% margin"',
      font_name=MONO, font_size=26, bold=True, color=WHITE)
label(s2, 6.93, 5.35, 5, 0.2, "Not in source data — caught before a human reads it.",
      font_name=MONO, font_size=10, color=RED)

footer(s2, "IPO Setu — SEBI TechSprint 2026", "02 / 04")


# ═══════════════════════════════════════════════════════════════════════════════
#  SLIDE 3 — PROOF
# ═══════════════════════════════════════════════════════════════════════════════
s3 = slide_bg(notes="Proof: 36 chapters generated, 92% DAP word-parity, 0 unsourced figures, 60 cited rules across 18 sectors. Validated against Norspin Intl. (504-page filed DRHP).")

thin_line(s3, 0.5, 1.2, 12.33)

accent_bar(s3, 0.5, 0.47)
label(s3, 0.78, 0.43, 4, 0.22, "PROOF",
      font_name=MONO, font_size=11, bold=True, color=ACCENT, spacing=1.5)
label(s3, 0.5, 0.88, 12, 0.4, "Tested end-to-end against a real, live BSE SME filing.",
      font_size=26, bold=True, color=WHITE)

# Stats row
section_tag(s3, 0.5, 1.4, "THE NUMBERS")
stats = [
    ("36", ["CHAPTERS GENERATED", "VS. 33 IN THE FILING"], BORDER, ACCENT),
    ("92%", ["DAP WORD-PARITY", "WITH THE FILED DOCUMENT"], BORDER, ACCENT),
    ("0", ["UNSOURCED FIGURES", "IN THE AI NARRATIVE"], GREEN, GREEN),
    ("60", ["CITED RULES", "ACROSS 18 SECTORS"], BORDER, ACCENT),
]
stat_w = 2.83
stat_gap = 0.22
for i, (val, subs, bcolor, icon_color) in enumerate(stats):
    sx = 0.5 + i * (stat_w + stat_gap)
    rounded_rect(s3, sx, 1.7, stat_w, 1.1, border_color=bcolor, border_width=1.5 if bcolor == GREEN else 1.0)
    label(s3, sx + 0.15, 2.0, 2, 0.4, val,
          font_name=MONO, font_size=36, bold=True, color=WHITE)
    for j, sub_line in enumerate(subs):
        label(s3, sx + 0.15, 2.42 + j * 0.15, 2.5, 0.15, sub_line,
              font_name=MONO, font_size=9, color=BODY)

# Norspin callout
rounded_rect(s3, 0.5, 3.08, 12.33, 1.2, border_color=BLUE, border_width=1.5)
label(s3, 1.1, 3.25, 6, 0.25, "Validated against a real, live BSE SME filing",
      font_size=15, bold=True, color=WHITE)
label(s3, 1.1, 3.5, 6, 0.2, "Norspin International Limited — 504-page filed DRHP",
      font_name=MONO, font_size=11, color=ACCENT)
multiline(s3, 1.1, 3.72, 7, 0.5, [
    "Structure matches exactly — every spot-checked figure is correct",
    "(revenue, PAT, net worth, CIN, share count).",
], font_size=12, color=BODY)

# 36 vs 33 mini comparison
label(s3, 9.2, 3.3, 1, 0.4, "36",
      font_name=MONO, font_size=26, bold=True, color=GREEN, align=PP_ALIGN.CENTER)
label(s3, 9.2, 3.62, 1, 0.15, "GENERATED",
      font_name=MONO, font_size=8, color=BODY, align=PP_ALIGN.CENTER)
label(s3, 10.0, 3.4, 0.5, 0.25, "vs",
      font_name=MONO, font_size=12, color=MUTED, align=PP_ALIGN.CENTER)
label(s3, 10.4, 3.3, 1, 0.4, "33",
      font_name=MONO, font_size=26, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
label(s3, 10.4, 3.62, 1, 0.15, "FILED",
      font_name=MONO, font_size=8, color=BODY, align=PP_ALIGN.CENTER)

# Tech strip
section_tag(s3, 0.5, 4.55, "BUILT, NOT MOCKED")
techs = [
    ("Next.js", False), ("FastAPI", False), ("Python", False),
    ("Docker", False), ("Playwright e2e", False), ("Any AI model", True),
]
pill_w = 1.6
pill_gap = 0.28
for i, (tech_name, is_accent) in enumerate(techs):
    px = 0.5 + i * (pill_w + pill_gap)
    bcolor = BLUE if is_accent else BORDER
    pfill = CARD_HL if is_accent else CARD
    pill(s3, px, 4.9, pill_w, 0.38, fill=pfill, border_color=bcolor)
    tcolor = ACCENT if is_accent else WHITE
    label(s3, px, 4.93, pill_w, 0.32, tech_name,
          font_size=11.5, bold=True, color=tcolor, align=PP_ALIGN.CENTER)

footer(s3, "IPO Setu — SEBI TechSprint 2026", "03 / 04")


# ═══════════════════════════════════════════════════════════════════════════════
#  SLIDE 4 — VISION & ASK
# ═══════════════════════════════════════════════════════════════════════════════
s4 = slide_bg(notes="Vision: first-mover on DAP, B2B SaaS for merchant banks, extend to mainboard IPOs / rights issues, SEBI Innovation Sandbox screening use case.")

thin_line(s4, 0.5, 1.2, 12.33)

accent_bar(s4, 0.5, 0.47)
label(s4, 0.78, 0.43, 4, 0.22, "VISION & ASK",
      font_name=MONO, font_size=11, bold=True, color=ACCENT, spacing=1.5)
label(s4, 0.5, 0.88, 12, 0.4, "From hackathon prototype to market-ready platform.",
      font_size=26, bold=True, color=WHITE)

# ── LEFT: Why Now ──
section_tag(s4, 0.5, 1.4, "WHY NOW")
rounded_rect(s4, 0.5, 1.7, 5.6, 1.15, border_color=BLUE, border_width=1.5)
label(s4, 1.0, 1.82, 4.8, 0.22, "First tool native to the March-2026 DAP regime",
      font_size=14.5, bold=True, color=WHITE)
multiline(s4, 1.0, 2.06, 4.8, 0.7, [
    "Regulation 246 is months old — no incumbent template exists.",
    "Rules-as-data keep it current to the week without code changes.",
    "The accuracy guarantee is built for a regulator's bar.",
], font_size=12, color=BODY, line_spacing=1.35)

# ── LEFT: Business Model ──
section_tag(s4, 0.5, 3.05, "BUSINESS MODEL")

# B2B SaaS card
rounded_rect(s4, 0.5, 3.32, 2.7, 0.95)
label(s4, 0.68, 3.52, 2.3, 0.25, "B2B SaaS",
      font_size=14, bold=True, color=WHITE)
multiline(s4, 0.68, 3.76, 2.3, 0.4, [
    "Annual seats for merchant",
    "banking firms + per-doc fee",
], font_size=11, color=BODY)

# SME Self-Serve card
rounded_rect(s4, 3.4, 3.32, 2.7, 0.95)
label(s4, 3.58, 3.52, 2.3, 0.25, "SME Self-Serve",
      font_size=14, bold=True, color=WHITE)
multiline(s4, 3.58, 3.76, 2.3, 0.4, [
    "Hand-off-ready first draft for",
    "the lead manager",
], font_size=11, color=BODY)

label(s4, 0.5, 4.42, 5.6, 0.2, "Target: 50–70% reduction in early-stage drafting cost & time.",
      font_size=12.5, bold=True, color=ACCENT)

# ── RIGHT: Roadmap ──
section_tag(s4, 6.4, 1.4, "ROADMAP — WHAT'S NEXT")

phases = [
    ("COMPLETED", GREEN, GREEN_BG, "Full SME IPO pipeline",
     "DAP + 36-chapter DRHP · 60 rules · zero-hallucination AI · reviewer workspace\nValidated end-to-end against a real BSE SME filing (Norspin Intl.)"),
    ("FINALS", PURPLE, PURPLE_BG, "Depth & polish",
     "More issuer archetypes · OCR for scanned uploads · sharpen rules vs. exchange letters"),
    ("SCALE", SKY, SKY_BG, "Mainboard IPOs + rights issues",
     "Same DAP mandate (Reg 25/59C) · swap the rulebook, not the engine"),
    ("SANDBOX", ACCENT, CARD, "SEBI Innovation Sandbox",
     "The engine that helps issuers draft can help exchanges screen incoming DRHPs"),
]

phase_y = 1.7
for phase_tag, tag_color, tag_bg, title, desc in phases:
    is_first = phase_tag == "COMPLETED"
    is_last = phase_tag == "SANDBOX"
    bcolor = GREEN if is_first else (BLUE if is_last else BORDER)
    bw = 1.5 if (is_first or is_last) else 1.0
    pfill = CARD_HL if is_last else CARD
    lines = desc.split('\n')
    card_h = 0.65 + len(lines) * 0.18 if len(lines) > 1 else 0.72
    rounded_rect(s4, 6.4, phase_y, 6.43, card_h, fill=pfill, border_color=bcolor, border_width=bw)

    # Tag pill
    tag_w = len(phase_tag) * 0.1 + 0.3
    pill(s4, 6.58, phase_y + 0.12, tag_w, 0.22, fill=tag_bg, border_color=tag_color)
    label(s4, 6.68, phase_y + 0.12, tag_w - 0.1, 0.22, phase_tag,
          font_name=MONO, font_size=9, bold=True, color=tag_color)

    # Title next to pill
    label(s4, 6.58 + tag_w + 0.15, phase_y + 0.12, 4, 0.22, title,
          font_size=12.5, bold=True, color=WHITE)

    # Description
    for li, line in enumerate(lines):
        label(s4, 6.58, phase_y + 0.42 + li * 0.17, 6, 0.17, line,
              font_size=11, color=BODY)

    phase_y += card_h + 0.12

# ── Closing statement ──
rounded_rect(s4, 0.5, 5.85, 12.33, 0.75, fill=CARD_HL, border_color=BLUE, border_width=1.5)
label(s4, 0.5, 5.95, 12.33, 0.3, "IPO Setu — the bridge from an SME to a listed company.",
      font_size=20, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
label(s4, 0.5, 6.26, 12.33, 0.25, "Built, validated, and ready for the September finals.",
      font_size=13, color=ACCENT, align=PP_ALIGN.CENTER)

footer(s4, "Himanshu Chavda · Tirth Nandha · Dhrupal Nandha", "04 / 04")


# ── Save ─────────────────────────────────────────────────────────────────────
out = "Jury-Deck-IPO-Setu.pptx"
prs.save(out)
print(f"\n[OK]  Saved  {out}  ({len(prs.slides)} slides, 16:9)")
