"""Build the print-ready Accountant User Manual PDF for the Payroll System.

Documentation-only generator. It reads no payroll data and changes no payroll
logic; it renders a static A4 portrait manual styled with the portal's shared
print theme. Run from the repository root:

    python3 backend/generate_payroll_manual.py

Output:
    frontend/public/M_S_I_S_Enterprise_Payroll_User_Manual.pdf
"""

from __future__ import annotations

import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Flowable,
    Frame,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import print_theme as pt  # noqa: E402

FONT_DIR = BACKEND_DIR / "fonts"
BODY = "InvUnicode"
BOLD = "InvUnicodeBold"

OUTPUT_PATH = ROOT_DIR / "frontend" / "public" / "M_S_I_S_Enterprise_Payroll_User_Manual.pdf"

PAGE_W, PAGE_H = A4
MARGIN_L = 46
MARGIN_R = 46
MARGIN_T = 70
MARGIN_B = 62
CONTENT_W = PAGE_W - MARGIN_L - MARGIN_R

TEAL = pt.TEAL
TEAL_SOFT = pt.TEAL_SOFT
ALT = pt.ALT
GRID = pt.GRID
INK = pt.INK
MUTED = pt.MUTED
HEAD = pt.HEAD
TOTAL_TINT = pt.TOTAL_TINT
FOOT_MUTED = pt.FOOT_MUTED

WHITE = colors.white


def register_fonts():
    pdfmetrics.registerFont(TTFont(BODY, str(FONT_DIR / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont(BOLD, str(FONT_DIR / "DejaVuSans-Bold.ttf")))
    pdfmetrics.registerFontFamily(BODY, normal=BODY, bold=BOLD, italic=BODY, boldItalic=BOLD)
    pdfmetrics.registerFontFamily(BOLD, normal=BOLD, bold=BOLD, italic=BOLD, boldItalic=BOLD)


# ---------------------------------------------------------------------------
# Styles
# ---------------------------------------------------------------------------
def build_styles():
    return {
        "body": ParagraphStyle(
            "Body", fontName=BODY, fontSize=9.4, leading=14.0, textColor=INK,
            alignment=TA_LEFT, spaceAfter=5,
        ),
        "body_tight": ParagraphStyle(
            "BodyTight", fontName=BODY, fontSize=9.4, leading=13.6, textColor=INK,
            alignment=TA_LEFT, spaceAfter=2,
        ),
        "lead": ParagraphStyle(
            "Lead", fontName=BODY, fontSize=10.2, leading=15.2, textColor=INK,
            spaceAfter=7,
        ),
        "h1": ParagraphStyle(
            "H1", fontName=BOLD, fontSize=17, leading=21, textColor=TEAL,
            spaceBefore=0, spaceAfter=8, keepWithNext=1,
        ),
        "h2": ParagraphStyle(
            "H2", fontName=BOLD, fontSize=11.6, leading=15, textColor=INK,
            spaceBefore=11, spaceAfter=4, keepWithNext=1,
        ),
        "h3": ParagraphStyle(
            "H3", fontName=BOLD, fontSize=9.8, leading=13, textColor=TEAL,
            spaceBefore=7, spaceAfter=2, keepWithNext=1,
        ),
        "bullet": ParagraphStyle(
            "Bullet", fontName=BODY, fontSize=9.3, leading=13.4, textColor=INK,
            leftIndent=14, bulletIndent=4, spaceAfter=2.5,
        ),
        "numbered": ParagraphStyle(
            "Numbered", fontName=BODY, fontSize=9.3, leading=13.4, textColor=INK,
            leftIndent=18, bulletIndent=4, spaceAfter=2.5,
        ),
        "small": ParagraphStyle(
            "Small", fontName=BODY, fontSize=8.2, leading=11.4, textColor=MUTED,
            spaceAfter=3,
        ),
        "tbl": ParagraphStyle(
            "Tbl", fontName=BODY, fontSize=8.2, leading=10.8, textColor=INK,
        ),
        "tbl_b": ParagraphStyle(
            "TblB", fontName=BOLD, fontSize=8.2, leading=10.8, textColor=INK,
        ),
        "tbl_head": ParagraphStyle(
            "TblHead", fontName=BOLD, fontSize=8.0, leading=10.2, textColor=WHITE,
        ),
        "tbl_num": ParagraphStyle(
            "TblNum", fontName=BODY, fontSize=8.2, leading=10.8, textColor=INK, alignment=2,
        ),
        "tbl_num_b": ParagraphStyle(
            "TblNumB", fontName=BOLD, fontSize=8.2, leading=10.8, textColor=INK, alignment=2,
        ),
        "tbl_tiny": ParagraphStyle(
            "TblTiny", fontName=BODY, fontSize=7.3, leading=9.4, textColor=INK,
        ),
        "tbl_tiny_b": ParagraphStyle(
            "TblTinyB", fontName=BOLD, fontSize=7.3, leading=9.4, textColor=INK,
        ),
        "tbl_tiny_num": ParagraphStyle(
            "TblTinyNum", fontName=BODY, fontSize=7.3, leading=9.4, textColor=INK, alignment=2,
        ),
        "callout": ParagraphStyle(
            "Callout", fontName=BODY, fontSize=9.0, leading=13.0, textColor=INK,
        ),
        "callout_label": ParagraphStyle(
            "CalloutLabel", fontName=BOLD, fontSize=7.6, leading=9.4, textColor=TEAL,
        ),
        "formula": ParagraphStyle(
            "Formula", fontName=BOLD, fontSize=9.6, leading=15.0, textColor=INK,
        ),
        "formula_note": ParagraphStyle(
            "FormulaNote", fontName=BODY, fontSize=8.4, leading=11.6, textColor=MUTED,
        ),
        "flow_title": ParagraphStyle(
            "FlowTitle", fontName=BOLD, fontSize=9.6, leading=12.4, textColor=WHITE,
        ),
        "flow_sub": ParagraphStyle(
            "FlowSub", fontName=BODY, fontSize=8.2, leading=10.8, textColor=TEAL_SOFT,
        ),
        "check": ParagraphStyle(
            "Check", fontName=BODY, fontSize=9.4, leading=14.2, textColor=INK,
        ),
        "faq_q": ParagraphStyle(
            "FaqQ", fontName=BOLD, fontSize=9.6, leading=13.2, textColor=TEAL,
            spaceBefore=7, spaceAfter=2, keepWithNext=1,
        ),
        "faq_a": ParagraphStyle(
            "FaqA", fontName=BODY, fontSize=9.3, leading=13.4, textColor=INK,
            leftIndent=10, spaceAfter=3,
        ),
        "toc0": ParagraphStyle(
            "TOC0", fontName=BOLD, fontSize=10.3, leading=14.4, textColor=INK,
            leftIndent=0, firstLineIndent=0, spaceBefore=4,
        ),
        "toc1": ParagraphStyle(
            "TOC1", fontName=BODY, fontSize=8.8, leading=11.8, textColor=MUTED,
            leftIndent=22, firstLineIndent=0,
        ),
    }


# ---------------------------------------------------------------------------
# Canvas: deferred page footer / header so "Page X of Y" is exact
# ---------------------------------------------------------------------------
class ManualCanvas(pdfcanvas.Canvas):
    def __init__(self, filename, **kwargs):
        pdfcanvas.Canvas.__init__(self, filename, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        # Pages are painted at save() time so "Page X of Y" can show the real
        # total, but the document's page counter must still advance as each
        # page is laid out so bookmarks and TOC links bind to the right page.
        self._saved_page_states.append(dict(self.__dict__))
        self._doc.pageCounter += 1
        self._startPage()

    def save(self):
        if getattr(self, "_code", None):
            self._saved_page_states.append(dict(self.__dict__))
        states = list(self._saved_page_states)
        total = len(states)
        # Replay from the first page so Canvas.showPage registers them as
        # Page1..PageN in the same order the destinations expect.
        self._doc.pageCounter = 1
        for state in states:
            self.__dict__.update(state)
            self._draw_chrome(total)
            pdfcanvas.Canvas.showPage(self)
        pdfcanvas.Canvas.save(self)

    def _draw_chrome(self, total):
        page_n = getattr(self, "_pageNumber", 1)
        if page_n == 1:
            return
        self.saveState()
        # Header on content pages
        self.setStrokeColor(GRID)
        self.setLineWidth(0.6)
        self.line(MARGIN_L, PAGE_H - 46, PAGE_W - MARGIN_R, PAGE_H - 46)
        self.setFillColor(TEAL)
        self.setFont(BOLD, 7.8)
        self.drawString(MARGIN_L, PAGE_H - 40, "M/S I. S. Enterprise — Payroll System")
        self.setFillColor(MUTED)
        self.setFont(BODY, 7.8)
        self.drawRightString(PAGE_W - MARGIN_R, PAGE_H - 40, "Accountant User Manual")

        # Footer
        self.setStrokeColor(GRID)
        self.setLineWidth(0.6)
        self.line(MARGIN_L, 40, PAGE_W - MARGIN_R, 40)
        self.setFillColor(FOOT_MUTED)
        self.setFont(BODY, 7.4)
        self.drawString(MARGIN_L, 28, "M/S I. S. Enterprise · Payroll System — Accountant User Manual")
        self.drawRightString(PAGE_W - MARGIN_R, 28, f"Page {page_n} of {total}")
        self.restoreState()


# ---------------------------------------------------------------------------
# Flowables
# ---------------------------------------------------------------------------
class Callout(Flowable):
    """Tinted callout box with an accent left bar and label."""

    def __init__(self, kind, content, width=CONTENT_W, styles=None):
        Flowable.__init__(self)
        self.kind = kind
        self.content = content
        self.width = width
        self.styles = styles or build_styles()
        self._para = Paragraph(content, self.styles["callout"])
        self._label = {"tip": "TIP", "important": "IMPORTANT", "watch": "WATCH OUT"}.get(kind, kind.upper())

    def _pad(self):
        return 8

    def wrap(self, availWidth, availHeight):
        inner_w = self.width - 26
        w, h = self._para.wrap(inner_w, availHeight)
        self._text_h = h
        self.height = h + 24
        return self.width, self.height

    def draw(self):
        c = self.canv
        fill = TEAL_SOFT if self.kind == "tip" else (ALT if self.kind == "important" else WHITE)
        border = TEAL if self.kind in ("tip", "important") else INK
        c.saveState()
        c.setFillColor(fill)
        c.setStrokeColor(border)
        c.setLineWidth(0.7)
        c.roundRect(0, 0, self.width, self.height, 4, stroke=1, fill=1)
        # accent bar
        c.setFillColor(TEAL if self.kind != "watch" else INK)
        c.rect(0, 0, 4, self.height, stroke=0, fill=1)
        # label
        c.setFillColor(TEAL if self.kind != "watch" else INK)
        c.setFont(BOLD, 7.6)
        c.drawString(15, self.height - 13, self._label)
        self._para.drawOn(c, 15, self.height - 20 - self._text_h)
        c.restoreState()


class CheckItem(Flowable):
    """Checklist row with a drawn empty square and wrapped text."""

    def __init__(self, number, title, detail=None, width=CONTENT_W, styles=None):
        Flowable.__init__(self)
        self.number = number
        self.title = title
        self.detail = detail
        self.width = width
        self.styles = styles or build_styles()
        self._title = Paragraph(f"<b>{number}. {title}</b>", self.styles["check"])
        self._detail = Paragraph(detail, self.styles["body_tight"]) if detail else None

    def wrap(self, availWidth, availHeight):
        text_w = self.width - 30
        _, h1 = self._title.wrap(text_w, availHeight)
        h2 = 0
        if self._detail:
            _, h2 = self._detail.wrap(text_w, availHeight)
        self._h1, self._h2 = h1, h2
        self.height = h1 + h2 + 9
        return self.width, self.height

    def draw(self):
        c = self.canv
        c.saveState()
        c.setStrokeColor(TEAL)
        c.setLineWidth(0.9)
        c.rect(3, self.height - 13, 10, 10, stroke=1, fill=0)
        self._title.drawOn(c, 24, self.height - self._h1 - 1)
        if self._detail:
            self._detail.drawOn(c, 24, self.height - self._h1 - self._h2 - 4)
        c.setStrokeColor(GRID)
        c.setLineWidth(0.5)
        c.line(0, 0, self.width, 0)
        c.restoreState()


class FlowBox(Flowable):
    """A horizontal chain of rounded boxes joined by arrows (step diagram)."""

    def __init__(self, steps, width=CONTENT_W):
        Flowable.__init__(self)
        self.steps = steps
        self.width = width
        self.box_h = 62
        self.gap = 16
        self.height = self.box_h + 4

    def wrap(self, availWidth, availHeight):
        return self.width, self.height

    def _lines(self, value):
        if isinstance(value, (tuple, list)):
            raw = []
            for part in value:
                raw.extend(str(part).split("\n"))
            return [line.strip() for line in raw if line.strip()]
        return [line.strip() for line in str(value).split("\n") if line.strip()]

    def draw(self):
        c = self.canv
        n = len(self.steps)
        box_w = (self.width - self.gap * (n - 1)) / n
        y = 2
        for i, (title, sub) in enumerate(self.steps):
            x = i * (box_w + self.gap)
            c.saveState()
            c.setFillColor(TEAL if i % 2 == 0 else TEAL_SOFT)
            c.setStrokeColor(TEAL)
            c.setLineWidth(0.8)
            c.roundRect(x, y, box_w, self.box_h, 5, stroke=1, fill=1)
            label_color = WHITE if i % 2 == 0 else TEAL
            sub_color = TEAL_SOFT if i % 2 == 0 else MUTED
            c.setFillColor(label_color)
            c.setFont(BOLD, 8.3)
            c.drawCentredString(x + box_w / 2, y + self.box_h - 20, title)
            lines = self._lines(sub)[:2]
            if lines:
                max_w = box_w - 10
                font_size = 7.2
                widest = max(pdfmetrics.stringWidth(line, BODY, font_size) for line in lines)
                if widest > max_w:
                    font_size = max(5.4, font_size * max_w / widest)
                c.setFillColor(sub_color)
                c.setFont(BODY, font_size)
                for line_i, line in enumerate(lines):
                    c.drawCentredString(x + box_w / 2, y + self.box_h - 35 - line_i * 10, line)
            if i < n - 1:
                ax = x + box_w + 3
                ay = y + self.box_h / 2
                c.setStrokeColor(TEAL)
                c.setFillColor(TEAL)
                c.setLineWidth(1.0)
                c.line(ax, ay, ax + self.gap - 7, ay)
                p = c.beginPath()
                p.moveTo(ax + self.gap - 7, ay + 3)
                p.lineTo(ax + self.gap - 1, ay)
                p.lineTo(ax + self.gap - 7, ay - 3)
                p.close()
                c.drawPath(p, stroke=0, fill=1)
            c.restoreState()


def money_fmt(value):
    """Format an integer rupee figure with Indian grouping."""
    value = int(round(value))
    neg = value < 0
    digits = str(abs(value))
    if len(digits) > 3:
        last3 = digits[-3:]
        rest = digits[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        digits = ",".join(groups) + "," + last3
    return ("-" if neg else "") + "₹" + digits


# ---------------------------------------------------------------------------
# Story helpers
# ---------------------------------------------------------------------------
def make_styles():
    return build_styles()


S = make_styles()


def P(text, style="body"):
    return Paragraph(text, S[style])


_heading_counter = {"n": 0}


def _heading(text, style, level):
    _heading_counter["n"] += 1
    para = Paragraph(text, style)
    para._toc_key = f"h-{level}-{_heading_counter['n']}"
    return para


def H1(number, title):
    return _heading(f"{number}. {title}", S["h1"], 1)


def H2(title):
    return _heading(title, S["h2"], 2)


def H3(title):
    return Paragraph(title, S["h3"])


def bullets(items, style="bullet"):
    out = []
    for item in items:
        out.append(Paragraph(item, S[style], bulletText="•"))
    return out


def numbered(items):
    out = []
    for i, item in enumerate(items, start=1):
        out.append(Paragraph(item, S["numbered"], bulletText=f"{i}."))
    return out


def table(headers, rows, widths, align_right=None, font_size="tbl", header_bg=TEAL,
          zebra=True, bold_rows=None, totals_row=False, valign="TOP"):
    """Build a clean teal table. cells may be strings or flowables."""
    align_right = set(align_right or [])
    cell_style = S["tbl_num"] if font_size == "tbl" else S["tbl_tiny_num"]
    body_style = S["tbl"] if font_size == "tbl" else S["tbl_tiny"]
    body_b = S["tbl_b"] if font_size == "tbl" else S["tbl_tiny_b"]
    head_style = S["tbl_head"]

    data = [[Paragraph(h, head_style) for h in headers]]
    for r_i, row in enumerate(rows):
        rendered = []
        for c_i, cell in enumerate(row):
            if isinstance(cell, Flowable):
                rendered.append(cell)
                continue
            text = "" if cell is None else str(cell)
            if totals_row and r_i == len(rows) - 1:
                st = cell_style if c_i in align_right else body_b
            elif bold_rows and r_i in bold_rows:
                st = cell_style if c_i in align_right else body_b
            else:
                st = cell_style if c_i in align_right else body_style
            rendered.append(Paragraph(text, st))
        data.append(rendered)

    cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("VALIGN", (0, 0), (-1, -1), valign),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3.6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.6),
        ("LINEBELOW", (0, 0), (-1, 0), 0.7, TEAL),
        ("GRID", (0, 0), (-1, -1), 0.35, GRID),
    ]
    if zebra:
        for i in range(1, len(data)):
            if totals_row and i == len(data) - 1:
                cmds.append(("BACKGROUND", (0, i), (-1, i), TOTAL_TINT))
                cmds.append(("LINEABOVE", (0, i), (-1, i), 0.8, TEAL))
                cmds.append(("LINEBELOW", (0, i), (-1, i), 0.8, TEAL))
            elif i % 2 == 0:
                cmds.append(("BACKGROUND", (0, i), (-1, i), ALT))
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle(cmds))
    return t


def info_table(rows, widths=(150, CONTENT_W - 150)):
    data = []
    for k, v in rows:
        data.append([Paragraph(k, S["tbl_b"]), Paragraph(v, S["tbl"])])
    t = Table(data, colWidths=list(widths))
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (0, -1), TEAL_SOFT),
        ("BOX", (0, 0), (-1, -1), 0.5, GRID),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, GRID),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def formula_box(lines, note=None):
    """Highlighted formula box."""
    inner = []
    for line in lines:
        inner.append(Paragraph(line, S["formula"]))
    if note:
        inner.append(Spacer(1, 4))
        inner.append(Paragraph(note, S["formula_note"]))
    t = Table([[inner]], colWidths=[CONTENT_W])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), TEAL_SOFT),
        ("BOX", (0, 0), (-1, -1), 0.8, TEAL),
        ("LINEBEFORE", (0, 0), (0, -1), 3.5, TEAL),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
    ]))
    return KeepTogether([t])


def callout(kind, text):
    return KeepTogether([Callout(kind, text, styles=S), Spacer(1, 6)])


def gap(h=6):
    return Spacer(1, h)


# ---------------------------------------------------------------------------
# Doc template with TOC / bookmarks
# ---------------------------------------------------------------------------
class ManualDocTemplate(BaseDocTemplate):
    def __init__(self, filename, **kwargs):
        BaseDocTemplate.__init__(self, filename, pagesize=A4, **kwargs)
        content_frame = Frame(
            MARGIN_L, MARGIN_B, CONTENT_W, PAGE_H - MARGIN_T - MARGIN_B,
            id="content", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0,
        )
        cover_frame = Frame(
            MARGIN_L, MARGIN_B, CONTENT_W, PAGE_H - MARGIN_T - MARGIN_B,
            id="cover", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0,
        )
        self.addPageTemplates([
            PageTemplate(id="Cover", frames=[cover_frame], onPage=draw_cover),
            PageTemplate(id="Content", frames=[content_frame]),
        ])

    def afterFlowable(self, flowable):
        if not isinstance(flowable, Paragraph):
            return
        name = flowable.style.name
        text = flowable.getPlainText()
        if name == "H1":
            key = getattr(flowable, "_toc_key", None)
            if not key:
                return
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(text, key, level=0, closed=False)
            self.notify("TOCEntry", (0, text, self.page, key))
        elif name == "H2":
            key = getattr(flowable, "_toc_key", None)
            if not key:
                return
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(text, key, level=1, closed=True)
            self.notify("TOCEntry", (1, text, self.page, key))


# ---------------------------------------------------------------------------
# Cover page painted on the canvas
# ---------------------------------------------------------------------------
def draw_cover(canvas, doc):
    c = canvas
    c.saveState()

    # Top teal band
    band_h = 250
    c.setFillColor(TEAL)
    c.rect(0, PAGE_H - band_h, PAGE_W, band_h, stroke=0, fill=1)
    # soft mint accent strip at band edge
    c.setFillColor(TEAL_SOFT)
    c.rect(0, PAGE_H - band_h - 6, PAGE_W, 6, stroke=0, fill=1)

    # Brand monogram
    c.setFillColor(TEAL_SOFT)
    c.setFont(BOLD, 11)
    c.drawString(MARGIN_L, PAGE_H - 62, "PAYROLL SYSTEM")

    c.setStrokeColor(TEAL_SOFT)
    c.setLineWidth(0.7)
    c.line(MARGIN_L, PAGE_H - 74, MARGIN_L + 56, PAGE_H - 74)

    # Company name
    c.setFillColor(WHITE)
    c.setFont(BOLD, 25)
    c.drawString(MARGIN_L, PAGE_H - 118, "M/S I. S. Enterprise")

    # Subtitle
    c.setFillColor(TEAL_SOFT)
    c.setFont(BODY, 15)
    c.drawString(MARGIN_L, PAGE_H - 148, "Payroll System — Accountant User Manual")

    # Small line
    c.setFont(BODY, 9.6)
    c.setFillColor(TEAL_SOFT)
    c.drawString(MARGIN_L, PAGE_H - 178, "Staff List · Daily Attendance · Payroll · Reports")

    # Bottom metadata block
    c.setFillColor(INK)
    c.setFont(BOLD, 12.5)
    c.drawString(MARGIN_L, 330, "A practical guide for the accounts team")

    lines = [
        "This manual explains — in plain English — how to keep staff and rates,",
        "mark daily attendance and overtime, run monthly payroll, record payments,",
        "print payslips and download Excel and PDF reports.",
        "",
        "Every screen, button and calculation described here is the one used in",
        "the live portal today.",
    ]
    c.setFillColor(MUTED)
    c.setFont(BODY, 9.8)
    y = 304
    for line in lines:
        c.drawString(MARGIN_L, y, line)
        y -= 15

    # Version card
    card_x, card_y, card_w, card_h = MARGIN_L, 130, CONTENT_W, 74
    c.setFillColor(TEAL_SOFT)
    c.setStrokeColor(GRID)
    c.setLineWidth(0.6)
    c.roundRect(card_x, card_y, card_w, card_h, 5, stroke=1, fill=1)
    c.setFillColor(TEAL)
    c.setFont(BOLD, 8.2)
    c.drawString(card_x + 14, card_y + card_h - 20, "VERSION")
    c.drawString(card_x + 150, card_y + card_h - 20, "PREPARED")
    c.drawString(card_x + 300, card_y + card_h - 20, "APPLIES TO")
    c.setFillColor(INK)
    c.setFont(BOLD, 10)
    c.drawString(card_x + 14, card_y + card_h - 38, "Version 1.0")
    c.drawString(card_x + 150, card_y + card_h - 38, "December 2026")
    c.drawString(card_x + 300, card_y + card_h - 38, "M/S I. S. Enterprise")
    c.setFillColor(MUTED)
    c.setFont(BODY, 8.2)
    c.drawString(card_x + 14, card_y + 14, "Documentation only — salaries, advances and payroll records are not changed by this manual.")

    # Footer note on cover
    c.setStrokeColor(GRID)
    c.setLineWidth(0.5)
    c.line(MARGIN_L, 84, PAGE_W - MARGIN_R, 84)
    c.setFillColor(FOOT_MUTED)
    c.setFont(BODY, 7.6)
    c.drawString(MARGIN_L, 68, "M/S I. S. Enterprise · Payroll System — Accountant User Manual")
    c.drawRightString(PAGE_W - MARGIN_R, 68, "Version 1.0 · December 2026")

    c.restoreState()


# ---------------------------------------------------------------------------
# Content builders
# ---------------------------------------------------------------------------
def cover_and_toc():
    story = []
    story.append(NextPageTemplate("Content"))
    story.append(PageBreak())

    # TOC heading
    story.append(Paragraph("Contents", S["h1"]))
    story.append(Paragraph(
        "Use this page as your map. Each chapter is written as a short, step-by-step walkthrough "
        "with the exact button names you will see on screen.",
        S["body"],
    ))
    story.append(gap(8))

    toc = TableOfContents(
        levelStyles=[S["toc0"], S["toc1"]],
        dotsMinLevel=0,
        rightColumnWidth=40,
        tableStyle=TableStyle([
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ]),
    )
    story.append(toc)
    story.append(PageBreak())
    return story, toc


def chapter_1():
    story = [H1(1, "Quick Overview — How the Payroll System Works")]
    story.append(Paragraph(
        "The payroll system connects four everyday job areas: keeping staff details, marking daily "
        "attendance (or entering work quantity), running payroll, and producing records for filing. "
        "Work flows through the screens in this order:",
        S["lead"],
    ))
    story.append(FlowBox([
        ("Staff List", ("Rates, categories,\nadvances")),
        ("Attendance", ("Present, Absent,\nhours, OT")),
        ("Payroll", ("Earnings, advances,\nnet payable")),
        ("Payments", ("Cash / UPI / Bank,\npayslips")),
        ("Reports", ("Excel & PDF\nregisters")),
    ]))
    story.append(gap(10))
    story.append(Paragraph(
        "In plain terms: the Staff List tells the system who works for you and how they are paid. "
        "Daily Attendance records the days and hours they actually worked. Quantity work for "
        "piece-rate workers is captured through assignments. Payroll then adds everything up, "
        "recovers advances and records deductions. Finally you pay workers and export the month's "
        "records as Excel and PDF files.",
        S["body"],
    ))
    story.append(gap(4))

    story.append(H2("Where to Find Everything"))
    where_rows = [
        ["Staff List", "Staffs ▸ Staff List", "Add or edit workers, set salary type and rates, view open advances, open a worker profile.", "When someone joins, leaves or a rate changes"],
        ["Daily Attendance", "Staffs ▸ Daily Attendance", "Mark Present / Absent / Not Marked, enter hours worked and approve overtime day by day.", "Every working day"],
        ["Payroll", "Staffs ▸ Payroll", "Review the month's salary sheet, adjust advances and deductions, record payments, print payslips and finalize the month.", "At month-end (and when paying)"],
        ["Reports", "Reports", "Download payroll registers, advance reports and other operational reports in Excel or PDF.", "Monthly, quarterly and yearly"],
    ]
    story.append(table(
        ["Screen", "Where it is", "What you do there", "How often"],
        where_rows,
        [62, 102, 218, CONTENT_W - 62 - 102 - 218],
        font_size="tbl",
    ))
    story.append(gap(8))

    story.append(H2("The one rule to remember about months"))
    story.append(Paragraph(
        "On the <b>Payroll</b> screen, a period covering one full calendar month opens in "
        "<b>Payroll Run Mode</b>. This is the only mode where you can adjust, pay and finalize. "
        "A quarter, financial year or custom range spanning more than one month opens in "
        "<b>Consolidated Report Mode</b> — a read-only roll-up for viewing and exporting only.",
        S["body"],
    ))
    story.append(callout(
        "tip",
        "If the <b>Finalize / Lock Month</b> and <b>Pay Salary</b> buttons are greyed out, check the "
        "mode badge at the top of Payroll. It should read <b>Payroll Run Mode</b>; if it says "
        "<b>Consolidated Report Mode</b>, switch to a single month to make edits.",
    ))
    story.append(H2("The monthly rhythm"))
    story.extend(numbered([
        "Keep staff and rates up to date in <b>Staff List</b>.",
        "Mark attendance (or enter work quantity) throughout the month.",
        "Record any advances given to workers.",
        "Review and adjust the salary sheet in <b>Payroll</b>.",
        "Record payments and print payslips.",
        "Export the month's Excel and PDF reports for your records.",
        "Finalize the month to lock attendance and payroll.",
    ]))
    story.append(CondPageBreak(170))
    return story


def chapter_2():
    story = [H1(2, "Managing Staff & Rates")]
    story.append(Paragraph(
        "Open <b>Staffs ▸ Staff List</b>. This page is headed <b>Labour Management</b> and shows "
        "every worker, their category, salary type, current rate, this month's attendance marks, "
        "joining date and whether they are Active or Inactive.",
        S["lead"],
    ))
    story.append(Paragraph(
        "At the top you can see the totals for all labourers, the active workforce and the total "
        "open advances across everyone. The tabs <b>All labourers</b>, <b>Active</b> and "
        "<b>Inactive</b> filter the list, and the search box finds a worker by name, ID, mobile "
        "number or category.",
        S["body"],
    ))

    story.append(H2("Adding a new worker"))
    story.append(Paragraph("Click <b>Add labourer</b> and fill in the form:", S["body"]))
    story.extend(bullets([
        "<b>Full name</b> and <b>Mobile number</b>, with an optional photo.",
        "<b>Category / specialization</b> — Skilled, Unskilled, Supervisor or Other.",
        "<b>Salary type</b> — Daily Wage, Monthly Salary or Other. A matching rate field appears "
        "for the type you choose.",
        "<b>Overtime rate / day (₹)</b> — leave it blank to use the standard ₹50 per hour. "
        "Enter an amount up to 200 to use it as the hourly overtime rate; an amount above 200 "
        "is treated as a full-day rate and divided by 8 to get the hourly rate.",
        "<b>Joining date</b>, <b>Address</b>, <b>Remarks</b>, and the <b>Active labourer</b> tick box.",
    ]))
    story.append(Paragraph(
        "The worker ID (for example LAB-0001) is created automatically when you save. You do not "
        "need to type it.",
        S["small"],
    ))

    story.append(H2("The three salary types"))
    type_rows = [
        ["Daily Wage", "Present days × daily wage", "Attendance matters. Only days marked Present are paid. Overtime can apply."],
        ["Monthly Salary", "Full monthly salary, once for the month", "Fixed amount; never reduced for absences or Not Marked days. Not pro-rated. Overtime can apply."],
        ["Other", "Assignment quantity × rate", "Paid from assignment work, not attendance. No daily wage or monthly salary. No overtime."],
    ]
    story.append(table(
        ["Salary type", "How the base amount is worked out", "What it means for you"],
        type_rows,
        [88, 170, CONTENT_W - 88 - 170],
    ))
    story.append(gap(8))
    story.append(callout(
        "important",
        "<b>Monthly Salary is always the full agreed monthly amount.</b> It is not reduced because "
        "a worker was absent or a day was left Not Marked, and choosing the month in Payroll pays "
        "it once for that whole month. If selecting a quarter, a fixed monthly worker is counted "
        "once for each active month in the range.",
    ))
    story.append(Paragraph(
        "For a Monthly Salary worker, the form also shows a <b>Leave / attendance policy</b> field "
        "with two choices, <b>Fixed monthly (do not multiply by attendance)</b> and "
        "<b>Pro-rata by payable days</b>. Keep the default Fixed monthly. Monthly salary is "
        "always calculated as the full agreed monthly amount, and the payslip always describes it "
        "as a fixed monthly salary that is not pro-rated.",
        S["body"],
    ))

    story.append(H2("Changing a rate without disturbing past months"))
    story.append(Paragraph(
        "When you edit a worker, the <b>Rate effective from</b> date controls when the new rate "
        "starts. Earlier months keep the previous rate. To give a raise, open the worker, change "
        "the wage or salary and set the effective date to the day the new rate begins. The payslip "
        "and payroll for earlier months still use the old rate.",
        S["body"],
    ))
    story.append(Paragraph(
        "Every worker's rate history is stored, so a rate change does not rewrite earlier "
        "settlements. Always use the effective date rather than editing a past month.",
        S["body"],
    ))

    story.append(H2("Active, Inactive and deleting"))
    story.append(Paragraph(
        "Tick <b>Active labourer</b> for people who are currently working. Active workers appear "
        "in Daily Attendance so you can mark them each day. Untick it to mark someone Inactive "
        "when they leave; they disappear from day-to-day marking but remain in history and reports. "
        "If a worker has work history the system cannot delete them — mark them Inactive instead. "
        "The delete option is only for records with no history at all.",
        S["body"],
    ))

    story.append(H2("Viewing and managing advances"))
    story.append(Paragraph(
        "Advances are cash paid to a worker before salary. They are <b>not</b> extra salary: they "
        "are shown separately and recovered from later salary. To record or view advances:",
        S["body"],
    ))
    story.extend(numbered([
        "In <b>Staff List</b>, click the wallet icon on the worker's row (Record advance) — this "
        "opens their profile on the <b>Pay &amp; Advances</b> tab and starts a new advance form. "
        "You can also open the worker's profile and click <b>Record Advance</b>.",
        "Enter the <b>Advance date</b> and <b>Advance amount (₹)</b>.",
        "Choose the <b>Payment method</b> — Cash, Bank Transfer, UPI or Other. For Bank Transfer "
        "or UPI a <b>Transaction / reference number</b> is required.",
        "Add <b>Purpose / remarks</b> and optionally attach a receipt or supporting document.",
        "Click <b>Save Advance</b>. The advance gets its own ID, for example ADV-0001.",
    ]))
    story.append(gap(4))
    story.append(Paragraph(
        "The profile's <b>Pay &amp; Advances</b> tab lists each advance with its Amount, Adjusted "
        "amount, Remaining amount, payment method and status. Use the eye icon to open full "
        "details, including the recovery history and any attachments. The filters let you narrow "
        "by date or status.",
        S["body"],
    ))
    adv_rows = [
        ["Pending", "The advance has not yet been recovered from salary."],
        ["Partially Adjusted", "Some of the advance has been recovered from salary."],
        ["Fully Adjusted", "The whole advance has been recovered."],
        ["Reversed", "The advance was reversed and is no longer outstanding."],
    ]
    story.append(table(["Advance status", "What it means"], adv_rows, [120, CONTENT_W - 120]))
    story.append(gap(8))
    story.append(callout(
        "tip",
        "Record an advance with its actual date. If salary has already been paid for this month, "
        "the advance simply stays outstanding and is recovered from the next salary.",
    ))
    story.append(CondPageBreak(170))
    return story


def chapter_3():
    story = [H1(3, "Daily Attendance & Overtime")]
    story.append(Paragraph(
        "Open <b>Staffs ▸ Daily Attendance</b>. This screen records who worked on a given date, "
        "how many hours they worked, and whether any overtime is approved for payroll.",
        S["lead"],
    ))

    story.append(H2("Choosing the day and marking attendance"))
    story.append(Paragraph(
        "Pick the day with the <b>Work date</b> box at the top right. Each active worker appears "
        "in a row with three attendance buttons: <b>Present</b>, <b>Absent</b> and "
        "<b>Not Marked</b>. Clicking a button saves that worker's mark straight away — there is "
        "no separate save step for a single row. The page confirms with a brief message such as "
        "\"Present saved\".",
        S["body"],
    ))
    story.append(Paragraph(
        "When you click <b>Present</b>, the hours box normally fills with <b>8</b>. Change it to "
        "the actual hours worked if needed (for example 10 hours for a long day). Hours can be "
        "entered in steps of 0.25, from 0 to 24. Clicking <b>Absent</b> clears the hours, and "
        "<b>Absent</b> is not payable.",
        S["body"],
    ))
    story.append(Paragraph(
        "The four summary cards at the top show, for the selected day and current filters: "
        "<b>Present</b>, <b>Absent</b> (marked Not payable), <b>Not Marked</b> (neither present "
        "nor absent) and <b>Approved OT</b> in hours.",
        S["body"],
    ))

    story.append(H2("The exact overtime rule"))
    story.append(table(
        ["Item", "Rule"],
        [
            ["Overtime hours", "Hours worked above 8 hours in a day. For example, 10 hours worked = 2 overtime hours."],
            ["Overtime pay rate", "₹50 per hour by default. If a different overtime rate is set on the worker's profile, that rate is used: up to ₹200 it is the hourly rate, above ₹200 it is treated as a full-day rate and divided by 8."],
            ["When it is paid", "Only after the <b>Approve OT</b> box is ticked for that worker and day. Unapproved overtime is shown as Pending and is not included in payroll."],
            ["Who is eligible", "Present days only, for Daily Wage and Monthly Salary workers. An Other (Qty × rate) worker is not paid overtime."],
        ],
        [100, CONTENT_W - 100],
    ))
    story.append(gap(8))
    story.append(Paragraph(
        "In the attendance table, the <b>OT</b> column shows the overtime hours for a Present day. "
        "The <b>Approve OT</b> column lets you tick approved overtime; if no overtime exists it "
        "shows No OT. You can also open a worker's edit dialog to see the computed Overtime hours "
        "and OT pay and to tick <b>Approve overtime for payroll</b>.",
        S["body"],
    ))
    story.append(callout(
        "watch",
        "Approving overtime does not create pay by itself. The <b>Approve OT</b> box must be ticked "
        "for each day's overtime, and the worker must be marked <b>Present</b> with hours above 8. "
        "If the month is finalized, you must reopen it in Payroll before you can change attendance.",
    ))

    story.append(H2("Bulk actions for a whole day"))
    story.append(table(
        ["Button", "What it does"],
        [
            ["Mark Present", "Starts a selection mode. Tick the workers you want (or use <b>Select All</b>), then click <b>Confirm Mark Present</b>. Present days default to 8 hours. If a selected worker was already Absent, the page warns you before changing the mark."],
            ["Mark absent", "Marks every worker currently shown in the filtered list as Absent for the selected day."],
            ["Clear", "Resets every worker currently shown in the filtered list to Not Marked."],
            ["Save attendance", "Saves all the marks shown in the current filtered list for the selected day in one go."],
        ],
        [100, CONTENT_W - 100],
    ))
    story.append(gap(8))

    story.append(H2("Not Marked is not the same as Absent"))
    story.append(Paragraph(
        "A day left <b>Not Marked</b> is neither Present nor Absent. For a Daily Wage worker it "
        "is not paid. Payroll shows a warning listing how many days are still Not Marked, and a "
        "present day with no working hours is also flagged. Marking a day <b>Absent</b> is a "
        "deliberate statement that the worker did not work; leaving it Not Marked means the record "
        "is simply incomplete. Before closing the month, clear every Not Marked day.",
        S["body"],
    ))
    story.append(Paragraph(
        "For a fixed Monthly Salary worker, absences and Not Marked days do not reduce the full "
        "monthly salary; the warning still appears so that your attendance record is complete.",
        S["body"],
    ))
    story.append(callout(
        "tip",
        "The filters on this screen (search, category, salary type and <b>Active only</b>) change "
        "which workers the bulk buttons act on. Check the filter before using <b>Mark absent</b> "
        "or <b>Clear</b>.",
    ))
    story.append(Paragraph(
        "If attendance is locked, the page shows the message: \"This month is finalized and locked. "
        "Reopen the payroll month in Payroll to edit attendance.\"",
        S["small"],
    ))
    story.append(CondPageBreak(170))
    return story


def chapter_4():
    story = [H1(4, "Using the Payroll Screen")]
    story.append(Paragraph(
        "Open <b>Staffs ▸ Payroll</b>. This is where the month's salary sheet is built from "
        "attendance and work quantity, where advances and deductions are adjusted, where payments "
        "and payslips are handled, and where the month is finalized.",
        S["lead"],
    ))

    story.append(H2("Step 1 — Choose the period"))
    story.append(Paragraph(
        "The <b>Payroll Period</b> card at the top has preset buttons: <b>This Month</b>, "
        "<b>Last Month</b>, <b>This Quarter</b>, <b>This FY (Apr–Mar)</b>, <b>Last FY</b>, "
        "<b>Custom Range</b> and <b>Pick Month</b>. Pick Month opens a month chooser where you "
        "select any single payroll month and click <b>Apply month</b>.",
        S["body"],
    ))
    story.append(table(
        ["Period", "Mode", "What you can do"],
        [
            ["One full calendar month", "Payroll Run Mode", "Everything: adjust, pay, bulk pay, print payslips and finalize. The month can be opened for editing."],
            ["More than one month (quarter, financial year, custom range)", "Consolidated Report Mode", "View and export only. Pay, Adjust and Finalize are disabled; Excel and PDF export stay enabled."],
            ["A finalized single month", "Finalized / Locked", "View and export. Reopen Month returns it to draft for corrections."],
        ],
        [150, 105, CONTENT_W - 255],
    ))
    story.append(gap(8))
    story.append(Paragraph(
        "The badge on the right of the card shows which mode is active. Under the presets you can "
        "also filter the sheet by labourer, salary type, payment status and a search box, then "
        "click <b>Apply filters</b> or <b>Reset filters</b>.",
        S["body"],
    ))
    story.append(callout(
        "important",
        "The financial year preset runs April to March. If the Pay or Adjust buttons are disabled, "
        "you are almost certainly viewing a multi-month range; switch to a single month.",
    ))

    story.append(H2("Step 2 — Read the KPI bar"))
    story.append(Paragraph(
        "The KPI bar summarises the current sheet. Click <b>More KPIs</b> to reveal the extra "
        "figures. If there are warnings (such as Not Marked days), a yellow warning banner appears "
        "below the bar.",
        S["body"],
    ))
    kpi_rows = [
        ["Gross Earnings", "Total base earnings plus overtime pay and other additions, with the number of labourers included."],
        ["Adv. Recovered", "Total advance recovered from this month's salary. The line underneath shows the total advances given during the period."],
        ["Net Payable", "Take-home salary after advance recovery and other deductions."],
        ["Already Paid", "Total salary payments recorded so far for the period."],
        ["Balance Payable", "The amount still unpaid — the figure to clear before closing the month."],
    ]
    story.append(table(["KPI", "What it tells you"], kpi_rows, [100, CONTENT_W - 100]))
    story.append(gap(4))
    story.append(Paragraph(
        "<b>More KPIs</b> adds: OT Pay, Other Additions, Other Deductions and Not Marked Days.",
        S["small"],
    ))

    story.append(H2("Step 3 — Switch between the two views"))
    story.append(Paragraph(
        "<b>Excel Sheet Preview</b> (the default) looks like a spreadsheet with the columns laid "
        "out left to right. The worker's name and ID stay locked on the left while Net Payable, "
        "Already Paid, Balance Payable and payment status stay locked on the right. You can use "
        "<b>Full-Screen Sheet</b> to expand it (press Escape to exit), search with the sheet search "
        "box, and click the quick filter chips: <b>Balance Due Only</b>, <b>Monthly Salary</b>, "
        "<b>Daily Wage</b>, <b>Qty × Rate</b>, <b>Has Open Advance</b>, <b>Unpaid</b>, "
        "<b>Partially Paid</b> and <b>Paid</b>. The sheet header shows how many rows are shown out "
        "of the total, for example \"Sheet: 4 of 15 rows\".",
        S["body"],
    ))
    story.append(Paragraph(
        "<b>Smart View</b> shows the same information in a simpler table with the key columns and "
        "row action buttons. Both views show the totals footer and let you open a worker's salary "
        "details.",
        S["body"],
    ))
    story.append(Paragraph(
        "The main columns are: Labourer, Type, Present / Qty, OT hrs, Base, OT pay, Additions, "
        "Gross, Adv given, Adv deducted, Deductions, Net, Paid, Balance and Payment status. "
        "Hover over the column labels and figures to confirm what each one means.",
        S["body"],
    ))

    story.append(H2("Step 4 — Inspect a worker without losing your place"))
    story.append(Paragraph(
        "In Excel Sheet Preview, click a row to expand it. A detail panel opens underneath the "
        "worker with three tabs:",
        S["body"],
    ))
    story.extend(bullets([
        "<b>Attendance Log</b> (or <b>Qty Log</b> for an Other worker) — date, status, hours, "
        "overtime, approval and notes; or the assignment quantity × rate rows.",
        "<b>Advance Ledger</b> — opening advance, advances given, advance deducted and closing "
        "advance, with each advance and recovery entry listed.",
        "<b>Payment History</b> — each salary payment with date, method, reference and amount.",
    ]))
    story.append(Paragraph(
        "A <b>Payslip</b> button in the expanded panel opens the printable salary slip. The row's "
        "menu (three dots) offers <b>View / Salary Slip</b>, <b>Payslip (PDF / Print)</b>, "
        "<b>Adjust / Deductions</b>, <b>Overtime details</b> (when the worker has overtime), and "
        "<b>Pay Salary</b> or <b>View / Pay</b>.",
        S["body"],
    ))
    story.append(CondPageBreak(170))
    return story


def chapter_5():
    story = [H1(5, "Exact Salary Calculations (With Worked Examples)")]
    story.append(Paragraph(
        "This chapter shows the exact formulas the payroll sheet uses and works through three "
        "realistic examples. All rupee amounts are rounded to paise.",
        S["lead"],
    ))

    story.append(H2("The formulas in one place"))
    story.append(formula_box([
        "Gross = Base + OT Pay + Additions",
        "Advance Deducted = min(Requested, Opening Advance, Gross − Other Deductions)",
        "Net Payable = max(0, Gross − Advance Deducted − Other Deductions)",
        "Balance Payable = max(0, Net Payable − Already Paid)",
        "Closing Advance = Opening Advance + Adv Given − Adv Deducted",
    ], note=(
        "<b>Adv Given</b> is cash paid to the worker during the month. It is NOT a salary expense "
        "and is never added to Gross. It only increases the advance balance, which is recovered "
        "later. <b>Adv Deducted</b> is the part recovered from this month's salary. If the advance "
        "is larger than the salary, Net Payable is ₹0 and the rest carries forward to next month."
    )))

    story.append(H2("How each salary type gets its base amount"))
    base_rows = [
        ["Daily Wage", "Daily wage × Present days", "Only Present days count. Overtime is added as OT Pay."],
        ["Monthly Salary", "Full monthly salary", "Paid once for the full month. Absent and Not Marked days do not reduce it. Overtime is added as OT Pay."],
        ["Other (Qty × rate)", "Unpaid assignment quantity × rate", "Comes from assignment work, not attendance. Already-paid work is not counted again. No overtime."],
    ]
    story.append(table(
        ["Salary type", "Base amount", "Notes"],
        base_rows,
        [88, 165, CONTENT_W - 88 - 165],
    ))
    story.append(gap(8))
    story.append(Paragraph(
        "<b>OT Pay</b> = approved overtime hours × ₹50 per hour (unless a different overtime rate "
        "is set for the worker; an amount up to ₹200 is used per hour, above ₹200 it is treated "
        "as a day rate and divided by 8). Overtime is hours worked above 8 in a day and is paid "
        "only after approval.",
        S["body"],
    ))

    story.append(H2("Example 1 — Daily Wage worker with overtime, advance and part payment"))
    story.append(Paragraph(
        "<b>Ramesh</b> is on a daily wage of ₹950. This month he was marked Present for 26 days "
        "and had 2 approved overtime hours on two days (4 overtime hours in total). He has an "
        "opening advance of ₹5,000, an authorised other deduction of ₹300, and has already been "
        "paid ₹5,000 part-way through the month.",
        S["body"],
    ))
    story.append(table(
        ["Step", "Calculation", "Amount"],
        [
            ["Base earnings", "₹950 × 26 Present days", money_fmt(24700)],
            ["Add: OT Pay", "4 OT hours × ₹50", money_fmt(200)],
            ["Add: Other additions", "None", money_fmt(0)],
            ["Gross", "24,700 + 200 + 0", money_fmt(24900)],
            ["Less: Advance deducted", "min(5,000 requested, 5,000 outstanding, 24,900 − 300)", money_fmt(5000)],
            ["Less: Other deductions", "Authorised deduction", money_fmt(300)],
            ["Net Payable", "24,900 − 5,000 − 300", money_fmt(19600)],
            ["Already Paid", "Part payment already recorded", money_fmt(5000)],
            ["Balance Payable", "19,600 − 5,000", money_fmt(14600)],
        ],
        [105, CONTENT_W - 105 - 80, 80],
        align_right=[2],
        totals_row=True,
    ))
    story.append(gap(4))
    story.append(Paragraph(
        "Closing advance = Opening 5,000 + Adv Given 0 − Adv Deducted 5,000 = ₹0. The advance is "
        "fully recovered this month.",
        S["small"],
    ))

    story.append(H2("Example 2 — Fixed Monthly Salary worker"))
    story.append(Paragraph(
        "<b>Suresh</b> has a fixed monthly salary of ₹33,000. This month he was Present for 24 "
        "days, Absent for 2 days and has 2 Not Marked days. He has 6 approved overtime hours and "
        "an authorised other deduction of ₹200. He has no advance.",
        S["body"],
    ))
    story.append(table(
        ["Step", "Calculation", "Amount"],
        [
            ["Base earnings", "Full fixed monthly salary (not pro-rated)", money_fmt(33000)],
            ["Add: OT Pay", "6 OT hours × ₹50", money_fmt(300)],
            ["Add: Other additions", "None", money_fmt(0)],
            ["Gross", "33,000 + 300 + 0", money_fmt(33300)],
            ["Less: Advance deducted", "No advance", money_fmt(0)],
            ["Less: Other deductions", "Authorised deduction", money_fmt(200)],
            ["Net Payable", "33,300 − 0 − 200", money_fmt(33100)],
            ["Already Paid", "Nothing paid yet", money_fmt(0)],
            ["Balance Payable", "33,100 − 0", money_fmt(33100)],
        ],
        [105, CONTENT_W - 105 - 80, 80],
        align_right=[2],
        totals_row=True,
    ))
    story.append(gap(4))
    story.append(callout(
        "important",
        "Notice that the 2 Absent days and 2 Not Marked days did not reduce Suresh's salary. That "
        "is because his salary type is Monthly Salary, which is always paid as the full monthly "
        "amount. The Not Marked days still appear in the Payroll warning banner so you can clean "
        "up attendance before finalizing.",
    ))

    story.append(H2("Example 3 — Other (Qty × rate) worker and the ₹0 case"))
    story.append(Paragraph(
        "<b>Ashok</b> is an Other worker paid by work quantity. He has two unpaid assignments this "
        "period: 120 sqm × ₹45 and 80 m × ₹25. He also has a previously recorded part payment of "
        "₹1,400 against that work.",
        S["body"],
    ))
    story.append(table(
        ["Step", "Calculation", "Amount"],
        [
            ["Assignment 1", "120 sqm × ₹45", money_fmt(5400)],
            ["Assignment 2", "80 m × ₹25", money_fmt(2000)],
            ["Total assignment work", "5,400 + 2,000", money_fmt(7400)],
            ["Less: Already paid against work", "Part payment recorded earlier", money_fmt(1400)],
            ["Base earnings", "Remaining unpaid assignment work", money_fmt(6000)],
            ["Add: OT Pay", "Other workers do not get overtime", money_fmt(0)],
            ["Add: Other additions", "None", money_fmt(0)],
            ["Gross", "6,000 + 0 + 0", money_fmt(6000)],
            ["Net Payable", "No advance, no other deduction", money_fmt(6000)],
        ],
        [105, CONTENT_W - 105 - 80, 80],
        align_right=[2],
        totals_row=True,
    ))
    story.append(gap(6))
    story.append(Paragraph(
        "<b>Why some Other workers show ₹0:</b> if an Other worker has no unpaid assignment work "
        "for the period, their base earnings are ₹0, so their Net Payable is ₹0. Being marked "
        "Present in Daily Attendance does not add anything for an Other worker, because their pay "
        "comes from quantity × rate. Work that has already been paid is not counted again. On the "
        "Payroll screen a ₹0 worker shows <b>View / Adjust</b> instead of <b>Pay Salary</b>, "
        "because there is nothing payable.",
        S["body"],
    ))
    story.append(callout(
        "tip",
        "If an advance is larger than the month's salary, the Advance Deducted is capped so that "
        "Net Payable never goes below zero. The unrecovered part stays as the opening advance next "
        "month. The Pay Salary button stays disabled until Net Payable is above zero.",
    ))
    story.append(CondPageBreak(170))
    return story


def chapter_6():
    story = [H1(6, "Payments, Bulk Pay, Payslips & Finalizing")]
    story.append(Paragraph(
        "All payment and finalizing actions are available only in <b>Payroll Run Mode</b> — that "
        "is, a single month that has not been finalized. If the month is finalized, reopen it "
        "first; if you are viewing a multi-month range, switch to a single month.",
        S["lead"],
    ))

    story.append(H2("Adjusting additions, deductions and advance recovery"))
    story.append(Paragraph(
        "Click the pencil (Adjust) icon on a worker's row, or choose <b>Adjust / Deductions</b> "
        "from the row menu. The adjustment dialog shows:",
        S["body"],
    ))
    story.extend(bullets([
        "<b>Approved overtime hours</b> — read-only, taken from approved attendance. Change "
        "overtime on Daily Attendance, not here.",
        "<b>Other additions (₹)</b> with an <b>Addition notes</b> field — extra authorised "
        "earnings added to gross. These are not advances.",
        "<b>Adjusted this month (₹)</b> — the amount of advance to recover from this month. It "
        "cannot exceed the outstanding advance or the remaining net.",
        "<b>Other authorized deductions (₹)</b> with a <b>Other deduction notes</b> field — "
        "authorised deductions. Net cannot go negative.",
        "<b>Notes</b> — any note you want to keep on the line.",
    ]))
    story.append(Paragraph("Click <b>Save line</b> to apply the changes.", S["body"]))
    story.append(gap(2))
    story.append(callout(
        "important",
        "Whether an advance is deducted automatically depends on the portal's advance recovery "
        "setting. By default it is set to \"Do not deduct automatically\", so the advance is not "
        "taken unless you enter or adjust the amount on the line. You can always use the "
        "<b>Adjust Advance</b> button in the payment dialog to fill in the suggested recovery.",
    ))

    story.append(H2("Recording a single salary payment"))
    story.append(Paragraph(
        "Click <b>Pay Salary</b> on the worker's row (or <b>View / Adjust</b> when nothing is "
        "payable). The payment dialog shows the worker's details, any warnings, and the full "
        "salary breakdown: Base, Other Earnings, Gross Salary, Previous Advance, Adjusted This "
        "Month, Remaining Advance, Other Deductions, Net Payable, Already paid and Balance "
        "payable.",
        S["body"],
    ))
    story.extend(numbered([
        "Check the breakdown and adjust <b>Other earnings (₹)</b> or <b>Other deductions (₹)</b> "
        "if needed. Use <b>Adjust Advance</b> to recover the suggested advance amount.",
        "Enter the <b>Amount to pay (₹)</b>. It defaults to the full remaining balance; a smaller "
        "partial amount is allowed. The amount cannot exceed the Balance Payable.",
        "Choose the <b>Payment date</b> and <b>Payment method</b> — Cash, Bank Transfer, UPI or "
        "Other. For Bank Transfer and UPI, a <b>Transaction / reference number</b> is required.",
        "Add optional <b>Remarks</b>.",
        "Click <b>Pay Salary</b>, check the confirmation message (it shows the amount, method, "
        "date and the remaining balance after payment), then click <b>Confirm</b> to record it.",
    ]))
    story.append(gap(4))
    story.append(Paragraph(
        "The page confirms with \"Full salary payment recorded\" or \"Partial salary payment "
        "recorded\". The <b>Already Paid</b> and <b>Balance Payable</b> figures update, and the "
        "payment appears in the worker's Payment History.",
        S["body"],
    ))

    story.append(H2("Paying several workers together (Bulk Pay)"))
    story.append(Paragraph(
        "Bulk Pay pays the full remaining balance for each selected worker in one go. It is "
        "available in Payroll Run Mode only.",
        S["body"],
    ))
    story.extend(numbered([
        "In Excel Sheet Preview, tick the checkboxes of the workers you want to pay. Only rows "
        "with an amount still payable can be selected. The selection bar shows the number "
        "selected and the total payout.",
        "Click <b>Bulk Pay Selected (N)</b> (or the button in the selection bar).",
        "In the Bulk Pay dialog, check the list of selected workers with their Net Payable, "
        "Already Paid and Balance Payable.",
        "Choose the <b>Payment date</b>, <b>Payment mode</b> (Cash, UPI or Bank) and enter the "
        "<b>Transaction / reference number</b> (required for Bank and UPI). Add an optional "
        "shared <b>Reference / note</b>.",
        "Click <b>Review payout</b>, check the confirmation, then click "
        "<b>Confirm ₹… payout</b>.",
    ]))
    story.append(gap(4))
    story.append(Paragraph(
        "Each selected worker is paid their full remaining balance. Payments are recorded one "
        "worker at a time; if one fails, the dialog shows which payments could not be recorded so "
        "you can review and retry. To record a partial amount or an advance, use that worker's "
        "individual Pay Salary dialog instead.",
        S["body"],
    ))

    story.append(H2("Payslips"))
    story.append(Paragraph(
        "Open a payslip from the row menu (<b>View / Salary Slip</b> or <b>Payslip (PDF / Print)</b>), "
        "the row's salary-slip icon in Smart View, or the <b>Payslip</b> button in the expanded "
        "row. The salary slip shows:",
        S["body"],
    ))
    story.extend(bullets([
        "Slip number of the form SS-YYYYMM-0001 and the salary period.",
        "Labourer details — name, Labour ID, category and salary type.",
        "Base earnings, with the calculation basis (daily wage × payable days, fixed monthly "
        "salary, or assignment quantity × rate).",
        "Attendance summary or assignment work table, and approved overtime.",
        "Earnings, advances and deductions, including the advance and recovery history.",
        "Net salary payable, payments recorded and the worker's signature line.",
    ]))
    story.append(Paragraph(
        "Click <b>Print Salary Slip</b> to open the print view, then choose your printer or "
        "<b>Save as PDF</b> in the browser print dialog.",
        S["body"],
    ))

    story.append(H2("Finalizing and locking the month"))
    story.append(Paragraph(
        "When all attendance is complete, overtime is approved, adjustments are checked and "
        "payments are recorded, click <b>Finalize / Lock Month</b>. A confirmation dialog explains "
        "that finalizing locks attendance and payroll for the month, that unmarked days are not "
        "paid, and that you can reopen later if corrections are needed. Click "
        "<b>Finalize / Lock Month</b> in the dialog to confirm.",
        S["body"],
    ))
    story.append(table(
        ["What finalizing does", "What you should know"],
        [
            ["Locks attendance and payroll for the month", "Attendance edits are blocked while the month is finalized, so totals cannot shift silently."],
            ["Records the month's advance recoveries", "The advances shown as Adjusted This Month are applied against the advances."],
            ["Shows Finalized / Locked", "The mode badge changes and a banner appears explaining that reopening is required to edit."],
            ["Still shows Not Marked / unapproved OT warnings", "Before you finalize, clear Not Marked days and approve eligible overtime. Unmarked days are not paid and unapproved overtime is not paid."],
        ],
        [170, CONTENT_W - 170],
    ))
    story.append(gap(8))
    story.append(Paragraph(
        "<b>To correct a finalized month:</b> click <b>Reopen Month</b> and confirm. Reopening "
        "returns the month to draft and reverses the salary advance recoveries recorded at "
        "finalization; recorded salary payments stay intact. When you finalize again, the advance "
        "recoveries are applied again.",
        S["body"],
    ))
    story.append(callout(
        "watch",
        "Record all payments and check the Balance Payable figure is ₹0 before finalizing. "
        "Reopening a month is allowed, but it changes a closed record, so keep a note of why a "
        "month was reopened if you do so.",
    ))
    story.append(CondPageBreak(170))
    return story


def chapter_7():
    story = [H1(7, "Monthly, Quarterly & Yearly Reports (Excel & PDF)")]
    story.append(Paragraph(
        "Payroll can be exported as an Excel workbook or PDF from the Payroll screen, and the "
        "Reports page offers further payroll-related reports. This chapter explains what each "
        "download contains.",
        S["lead"],
    ))

    story.append(H2("On the Payroll screen"))
    story.append(Paragraph(
        "The header of Payroll has three buttons: <b>Refresh</b>, <b>Export to Excel</b> and "
        "<b>PDF</b>.",
        S["body"],
    ))
    story.extend(bullets([
        "<b>Export to Excel</b> downloads the payroll workbook for the current period and "
        "filters. The filename is <b>Consolidated_Payroll_Register_&lt;from&gt;_to_&lt;to&gt;.xlsx</b>.",
        "<b>PDF</b> downloads the single-month payroll statement for the selected month when a "
        "single month is open (with one row per worker and columns for attendance, earnings, "
        "advances, deductions, net, paid and remaining). For a multi-month range it downloads the "
        "Consolidated Payroll Register PDF.",
    ]))

    story.append(H2("The 4-sheet Excel workbook"))
    story.append(Paragraph(
        "The Excel export is a four-sheet workbook with teal headers. These are the exact sheet "
        "names you will see:",
        S["body"],
    ))
    sheet_rows = [
        ["Summary", "One row per worker for the whole period, with live formulas for Gross (= Base + OT Pay + Additions), Closing Adv (= Opening Adv + Adv Given − Adv Deducted), Net Payable (= MAX(0, Gross − Adv Deducted − Other Ded.)), Balance Payable (= MAX(0, Net − Already Paid)) and a TOTAL row using =SUM."],
        ["Monthly Breakdown", "Present for a period covering more than one month. Shows net payable and already paid for each month in the range, a total across the months, and a TOTAL row. Fixed monthly salary is applied once per active month."],
        ["Payment & Advance Ledger", "A chronological list of advances given, advance recoveries and salary payments with date, worker, entry type, amount, mode and reference/note, plus a =SUM total."],
        ["Attendance & Qty Log", "The daily attendance (status, hours, overtime hours, approval) and quantity × rate entries that back every rupee, with =SUM totals for hours, overtime, quantity and amount."],
    ]
    story.append(table(["Sheet", "What is in it"], sheet_rows, [100, CONTENT_W - 100]))
    story.append(gap(8))
    story.append(Paragraph(
        "The formulas are real Excel formulas, so if you change a figure in Excel the totals "
        "recalculate automatically. Always keep the downloaded workbook as your audit copy and "
        "re-download after changing anything in the portal.",
        S["body"],
    ))

    story.append(H2("The Consolidated Payroll Register PDF"))
    story.append(Paragraph(
        "The PDF is an A4 landscape register with a teal header, one row per worker and columns "
        "for Labour ID, Labourer, Category, Salary Type, Present / Qty, OT Hrs, Base, OT Pay, "
        "Additions, Gross, Opening Adv, Adv Given, Adv Deducted, Closing Adv, Other Ded., Net "
        "Payable, Already Paid, Balance Payable and Status. Totals appear at the bottom and the "
        "document carries the period, status and generated date, signature lines and "
        "\"Page X of Y\" footers.",
        S["body"],
    ))

    story.append(H2("Payroll reports on the Reports page"))
    story.append(Paragraph(
        "Open <b>Reports</b>. The <b>Report library</b> contains payroll-related reports. The two "
        "most useful for payroll are:",
        S["body"],
    ))
    rep_rows = [
        ["Consolidated Payroll Register", "The same 4-sheet workbook and A4 landscape PDF for any date range you choose in the filters.", "Monthly, quarterly or yearly register for your records and your CA."],
        ["Labour Advance Payments", "A list of each advance with Advance ID, Labour ID, Labourer, Date, Amount, Recovered, Outstanding, Payment Method, Reference, Status, Remarks, Settlement periods and Recorded by.", "Reconciling advances given, recovered and still outstanding."],
    ]
    story.append(table(["Report", "What it contains", "When to use it"], rep_rows, [110, CONTENT_W - 110 - 105, 105]))
    story.append(gap(8))
    story.extend(numbered([
        "In the <b>Report library</b>, click the report you want. The preview table and totals "
        "appear below.",
        "Set the filters — From date and To date, plus labourer, salary type or payment status as "
        "needed. For <b>Labour Advance Payments</b> you can also filter by Recovery status "
        "(Open, Partially Recovered, Fully Recovered, Reversed) and Payment method.",
        "Click <b>Export Excel</b> or <b>Export PDF</b> at the top (or the smaller Excel and PDF "
        "buttons on the preview card). Filters apply to both the preview and the exports.",
    ]))
    story.append(Paragraph(
        "The page confirms each download with a message such as \"Excel report downloaded\". You "
        "can also click <b>Print</b> to print the preview directly.",
        S["body"],
    ))
    story.append(callout(
        "tip",
        "Monthly: open the single month in Payroll, clear warnings, finalize, then download the "
        "Excel and PDF. Quarterly / yearly: use the quarter or financial year presets on Payroll "
        "in Consolidated Report Mode, or choose the date range in Reports ▸ Consolidated Payroll "
        "Register. Both download the same 4-sheet workbook and landscape PDF.",
    ))
    story.append(CondPageBreak(520))
    return story


def chapter_8():
    story = [H1(8, "Accountant's Monthly Closing Checklist")]
    story.append(Paragraph(
        "Print this page and tick each box as you close the month. Work from top to bottom; the "
        "final step locks the month.",
        S["lead"],
    ))
    story.append(gap(4))
    checklist = [
        ("1", "Update the Staff List",
         "Add new joiners, mark leavers Inactive, and set any rate changes with the correct "
         "<b>Rate effective from</b> date."),
        ("2", "Mark every day of attendance",
         "Open <b>Staffs ▸ Daily Attendance</b> and clear all <b>Not Marked</b> days. Every day "
         "should be Present or Absent, and every Present day should have hours worked."),
        ("3", "Review and approve overtime",
         "Tick <b>Approve OT</b> only for overtime that is genuinely approved. Unapproved overtime "
         "is not paid."),
        ("4", "Confirm work quantities for Qty × rate workers",
         "Check that all assignment quantity × rate entries are present and unpaid. Already-paid "
         "work is not counted again."),
        ("5", "Verify Advances Given and Advances Deducted",
         "Record any advances given this month with date, amount, method and reference. Check the "
         "advance deductions you intend to recover."),
        ("6", "Review the month in Payroll",
         "Open <b>Staffs ▸ Payroll</b> for the single month. Check the mode badge says "
         "<b>Payroll Run Mode</b>. Read the KPI bar and clear any warnings about Not Marked days "
         "or unapproved overtime."),
        ("7", "Check calculations and adjust exceptions",
         "Switch to <b>Excel Sheet Preview</b> and check Net Payable and Balance Payable. Use "
         "<b>Adjust / Deductions</b> for other additions and deductions, and check advances."),
        ("8", "Record payments",
         "Record salary payments for each worker — Cash, UPI or Bank Transfer — including the "
         "reference number for digital payments. Use <b>Bulk Pay Selected</b> for full-balance "
         "payments to several workers. Confirm Balance Payable is ₹0 for everyone paid."),
        ("9", "Export, print and finalize",
         "Download the Excel workbook and PDF register for your records, and print any payslips "
         "needed. Then click <b>Finalize / Lock Month</b> to lock attendance and payroll."),
    ]
    for number, title, detail in checklist:
        story.append(CheckItem(number, title, detail, styles=S))
    story.append(gap(10))
    story.append(callout(
        "watch",
        "If you need to correct a finalized month, click <b>Reopen Month</b>, make the correction, "
        "check the figures again and finalize once more. Reopening reverses the advance "
        "recoveries recorded at finalization; salary payments that were already recorded stay "
        "intact.",
    ))
    story.append(CondPageBreak(170))
    return story


def chapter_9():
    story = [H1(9, "Quick Troubleshooting & FAQ")]
    story.append(Paragraph(
        "Short answers to the questions that come up most often at month-end.",
        S["lead"],
    ))

    faqs = [
        ("Why does an Other (Qty × rate) worker show ₹0 even when marked Present?",
         "An Other worker is paid from assignment quantity × rate, not from daily attendance. "
         "Being marked Present adds nothing for this salary type. If there is no unpaid assignment "
         "work in the period, the base earnings are ₹0 and therefore Net Payable is ₹0. Check that "
         "the worker's quantity × rate work is entered and not already fully paid. When Net "
         "Payable is ₹0 the row shows <b>View / Adjust</b> instead of <b>Pay Salary</b>."),
        ("Why isn't Overtime showing in OT Pay?",
         "Overtime is only paid when all of these are true: the worker was marked <b>Present</b> "
         "with more than 8 hours worked; the overtime was approved by ticking <b>Approve OT</b> "
         "for that day; the worker is Daily Wage or Monthly Salary (Other workers do not get "
         "overtime); and the attendance is in the selected period. Payroll lists unapproved "
         "overtime as a warning and leaves it out of pay."),
        ("Why does a Monthly Salary worker get the full salary with only a few Present days?",
         "Monthly Salary is a fixed agreed monthly amount. It is paid once for the full month and "
         "is not pro-rated by present days, so absences and Not Marked days do not reduce it. "
         "Those days still appear in the warning banner so that the attendance record is complete "
         "before you finalize."),
        ("Why can't I click Pay or Adjust on a quarter or yearly range?",
         "A period covering more than one month opens in <b>Consolidated Report Mode</b>, which is "
         "read-only. It is meant for viewing and exporting a roll-up. Switch to a single month "
         "(use <b>Pick Month</b>, <b>This Month</b> or <b>Last Month</b>) to get "
         "<b>Payroll Run Mode</b>, where Pay, Adjust and Finalize are enabled. If a single month "
         "is finalized, you must click <b>Reopen Month</b> first."),
        ("What is the difference between Adv Given and Adv Deducted?",
         "<b>Adv Given</b> is cash paid to the worker during the month as an advance. It is not "
         "salary and is never added to Gross; it increases what the worker owes. <b>Adv Deducted</b> "
         "is the part of the outstanding advance recovered from this month's salary. The rest, if "
         "any, is carried forward as the opening advance next month."),
        ("How do I handle an advance given mid-month or an accidental overpayment?",
         "Record the advance with its actual date and payment details. If it is recorded before "
         "you finalize the month, it appears under Adv Given and can be recovered from this "
         "month's salary in the usual way. If salary has already been paid or the month is "
         "finalized, the advance stays outstanding and is recovered from next month's salary "
         "(reopen the month only if you need to correct the closed record). The system will not "
         "let a payment exceed the Balance Payable, and a recorded payment cannot be edited or "
         "deleted from the portal. If a worker has been paid too much by mistake, do not try to "
         "enter a negative payment; record the excess as an advance so it is recovered from "
         "future salary, and keep a note of why."),
        ("Why does the Pay Salary button say View / Adjust?",
         "The row has no payable balance — Net Payable may be ₹0 because there were no earnings or "
         "because an advance has absorbed the whole salary. Click the button to open the breakdown; "
         "it also lets you adjust the line. Nothing can be paid until Net Payable is greater than "
         "zero."),
        ("What happens to my payments and advances if I reopen a finalized month?",
         "Reopening returns the month to draft and reverses the advance recoveries that were "
         "recorded at finalization. Salary payments that were already recorded stay intact. When "
         "you finalize the month again, the advance recoveries are applied again."),
        ("Can I edit attendance after finalizing the month?",
         "No. Finalizing locks attendance and payroll for that month, and the Daily Attendance "
         "screen shows a locked message. Click <b>Reopen Month</b> in Payroll to edit attendance, "
         "then finalize again once the corrections are complete."),
        ("How do I give a worker a payslip?",
         "Open the worker's salary slip from the row menu or the <b>Payslip</b> button, click "
         "<b>Print Salary Slip</b>, then choose your printer or <b>Save as PDF</b> in the browser "
         "print dialog."),
    ]
    for q, a in faqs:
        story.append(Paragraph(q, S["faq_q"]))
        story.append(Paragraph(a, S["faq_a"]))
    story.append(gap(8))
    story.append(callout(
        "tip",
        "If a figure looks unexpected, open the worker's expanded row in Excel Sheet Preview first. "
        "The Attendance Log (or Qty Log), Advance Ledger and Payment History show exactly what "
        "makes up the figure.",
    ))
    return story


def how_to_use():
    story = [_heading("How to Use This Manual", S["h1"], 1)]
    story.append(Paragraph(
        "This guide is written for the person who runs payroll each month. You do not need any "
        "technical knowledge — every instruction uses the button and menu names you see on "
        "screen. Work through the chapters in order the first time, then keep the closing "
        "checklist in Chapter 8 beside you at month-end.",
        S["body"],
    ))
    boxes = [
        ["TIP", "A shortcut, a helpful reminder, or a better way to do something.", TEAL],
        ["IMPORTANT", "A rule or setting that changes what gets paid — read these carefully.", TEAL],
        ["WATCH OUT", "Something that can lock a month, change a closed record, or cause an error.", INK],
    ]
    story.append(gap(4))
    for label, text, colour in boxes:
        story.append(Callout("tip" if label == "TIP" else ("important" if label == "IMPORTANT" else "watch"), text, styles=S))
    story.append(gap(2))
    story.append(Paragraph(
        "In tables and examples, <b>bold</b> names are the exact labels on screen, and rupee "
        "amounts are written in Indian format (for example ₹1,24,500). Names of people in the "
        "worked examples are illustrative only.",
        S["small"],
    ))
    story.append(gap(8))
    story.append(H2("What this manual covers"))
    story.append(Paragraph(
        "The manual follows the monthly payroll cycle from start to finish. Chapter 1 gives the "
        "big picture and a map of every screen. Chapter 2 explains staff records, salary types, "
        "rates and advances. Chapter 3 covers day-to-day attendance, hours and overtime. "
        "Chapter 4 walks through the Payroll screen. Chapter 5 shows the exact formulas with "
        "three worked examples. Chapter 6 covers payments, bulk pay, payslips and finalizing. "
        "Chapter 7 explains the Excel and PDF reports. Chapter 8 is a one-page closing checklist "
        "you can print, and Chapter 9 answers the most common month-end questions.",
        S["body"],
    ))
    story.append(Paragraph(
        "The methods described here assume the standard settings shipped with the portal. If "
        "someone has changed the advance recovery setting or a worker's salary type, the figures "
        "on screen will follow those settings.",
        S["small"],
    ))
    story.append(gap(8))
    story.append(H2("Three habits that keep payroll clean"))
    story.extend(bullets([
        "<b>Mark attendance every working day.</b> A day left Not Marked is not paid for a Daily "
        "Wage worker, and it produces a warning in Payroll.",
        "<b>Record advances on the day they are paid.</b> Include the date, amount, payment method "
        "and reference, so the recovery is matched to the right month.",
        "<b>Finish the month in order.</b> Clear warnings, record all payments, check that Balance "
        "Payable is ₹0, export your reports, and only then click <b>Finalize / Lock Month</b>.",
    ]))
    return story


def glossary():
    story = [_heading("Plain-English Glossary", S["h1"], 1)]
    story.append(Paragraph(
        "Keep this page handy while you learn the screens. Each term is the wording used on the "
        "Payroll screen and in this manual.",
        S["lead"],
    ))
    terms = [
        ["Payable days", "The Present days counted for pay in the selected period. Only Present days are paid; Absent and Not Marked days are not."],
        ["OT / Overtime", "Hours worked above 8 in a Present day, paid only after <b>Approve OT</b> is ticked."],
        ["Gross Salary", "Base earnings plus OT Pay plus Other Additions. It is the salary before any recovery or deduction."],
        ["Advance (Adv Given)", "Cash paid to a worker before or between salaries. It is not salary and is never added to Gross."],
        ["Adv Deducted", "The part of an outstanding advance recovered from this month's salary."],
        ["Net Payable", "Take-home salary after advance recovery and other deductions. It can never be below ₹0."],
        ["Already Paid / Balance Payable", "What has been paid to the worker so far this period, and what is still left to pay."],
        ["Payroll Run Mode", "The editable mode for a single, unfinalized calendar month."],
        ["Consolidated Report Mode", "The read-only mode for a quarter, financial year or custom range."],
        ["Finalized / Locked", "The month is closed. Attendance and payroll cannot change until <b>Reopen Month</b>."],
    ]
    story.append(table(["Term", "What it means"], terms, [130, CONTENT_W - 130]))
    story.append(gap(10))
    story.append(H2("If something does not look right"))
    story.extend(numbered([
        "Open the worker's row in <b>Excel Sheet Preview</b> and read the <b>Attendance Log</b>, "
        "<b>Advance Ledger</b> and <b>Payment History</b> tabs. They show exactly what is included "
        "in the figure.",
        "Check the period at the top of the screen. A quarter or year shows the read-only "
        "<b>Consolidated Report Mode</b>; switch to a single month for pay work.",
        "Check whether the month is <b>Finalized / Locked</b>. If it is, click <b>Reopen Month</b> "
        "before changing anything.",
        "If the screen shows a warning, read it before recording a payment. Warnings explain why "
        "an amount was reduced or capped.",
        "For a change to portal settings (such as advance recovery or salary types), ask your "
        "portal administrator — those choices change how every month is calculated.",
    ]))
    return story


# ---------------------------------------------------------------------------
# Assemble and build
# ---------------------------------------------------------------------------
def build_manual(output_path=OUTPUT_PATH):
    register_fonts()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    doc = ManualDocTemplate(
        str(output_path),
        leftMargin=MARGIN_L,
        rightMargin=MARGIN_R,
        topMargin=MARGIN_T,
        bottomMargin=MARGIN_B,
        title="M/S I. S. Enterprise — Payroll System Accountant User Manual",
        author="M/S I. S. Enterprise",
        subject="Payroll System Accountant User Manual",
    )

    story = []
    story.append(NextPageTemplate("Content"))
    story.append(PageBreak())

    # Table of contents page (the TOC flowable must be in the story before content)
    story.append(Paragraph("Contents", S["h1"]))
    story.append(Paragraph(
        "Use this page as your map. Each chapter is a short, step-by-step walkthrough using the "
        "exact button names you see in the portal.",
        S["body"],
    ))
    story.append(gap(8))
    toc = TableOfContents(
        levelStyles=[S["toc0"], S["toc1"]],
        dotsMinLevel=0,
        rightColumnWidth=40,
        tableStyle=TableStyle([
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ]),
    )
    story.append(toc)
    story.append(PageBreak())
    story.extend(how_to_use())
    story.append(PageBreak())

    # Chapters
    story.extend(chapter_1())
    story.extend(chapter_2())
    story.extend(chapter_3())
    story.extend(chapter_4())
    story.extend(chapter_5())
    story.extend(chapter_6())
    story.extend(chapter_7())
    story.extend(chapter_8())
    story.extend(chapter_9())
    story.append(CondPageBreak(300))
    story.extend(glossary())

    doc.multiBuild(story, canvasmaker=lambda *a, **kw: ManualCanvas(*a, **kw))
    return output_path


if __name__ == "__main__":
    out = build_manual()
    print(f"Wrote {out}")
