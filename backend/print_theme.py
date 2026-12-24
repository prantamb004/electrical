"""Shared ink-friendly print palette for non-MB bill documents.

Single source of truth for the official teal/white document suite
(Abstract, Certificate, Declaration, Details of Measurement, MCS, SMB,
Tax Invoice and generic reports). The MB Bill keeps its own legacy theme.
"""
from reportlab.lib import colors

TEAL = colors.HexColor("#0F3D34")
TEAL_SOFT = colors.HexColor("#E6F0EE")
ALT = colors.HexColor("#F6FAF9")
GRID = colors.HexColor("#C9D6D2")
INK = colors.HexColor("#12211F")
MUTED = colors.HexColor("#4A5D59")
PAGE = colors.white

RULE = colors.HexColor("#1F2937")
HAIR = colors.HexColor("#9CA3AF")
HEAD = colors.HexColor("#F2F4F3")
TOTAL_TINT = colors.HexColor("#F7F8F8")

FOOT_MUTED = colors.HexColor("#555555")

BODY_FONT = "Times-Roman"
BOLD_FONT = "Times-Bold"
ITALIC_FONT = "Times-Italic"


def active_fonts():
    """Return (body_font, bold_font) preferring the bundled Unicode font."""
    try:
        from reportlab.pdfbase import pdfmetrics
        names = set(pdfmetrics.getRegisteredFontNames())
    except Exception:
        names = set()
    if "InvUnicode" in names and "InvUnicodeBold" in names:
        return "InvUnicode", "InvUnicodeBold"
    if "InvUnicode" in names:
        return "InvUnicode", "InvUnicode"
    return "Helvetica", "Helvetica-Bold"
