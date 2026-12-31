"""Render the normalized MB Bill grid to a print-faithful PDF or a filled XLSX.

Both outputs consume the grid produced by :func:`mb_grid.build_grid`, so the
on-screen workspace, the Excel download and the PDF all share the same source
of truth (uploaded template workbook: merges, widths, row heights, styles,
static labels and images).
"""

from __future__ import annotations

import copy
import io

import openpyxl
import pymupdf

from mb_grid import (
    GRID_COLS,
    TEMPLATE_SHEET,
    TEMPLATE_SHEET as SHEET_NAME,
    build_grid as build_grid_payload,
    parse_template,
)

PAGE_W = 595.92
PAGE_H = 842.88
MARGIN_X = 18.0  # 0.25in
MARGIN_TOP = 54.0  # 0.75in
MARGIN_BOTTOM = 54.0

YELLOW_PAPER = (0.996, 0.969, 0.804)  # form paper tint
WHITE_PAPER = (1.0, 1.0, 1.0)

# Font mapping: the PDF base-14 fonts do not include Arial; Helvetica is
# metrically compatible with Arial for this form.
FONT_MAP = {
    "arial": ("helv", "hebo"),
    "helvetica": ("helv", "hebo"),
    "cambria": ("tiro", "tibo"),
    "georgia": ("tiro", "tibo"),
    "roboto": ("helv", "hebo"),
    "baumans": ("helv", "hebo"),
}

BORDER_WIDTH = {
    "hair": 0.35,
    "thin": 0.55,
    "dotted": 0.55,
    "medium": 1.15,
    "thick": 1.8,
    "double": 1.5,
}


# --------------------------------------------------------------------------- #
# Geometry
# --------------------------------------------------------------------------- #
def _col_points(width_chars):
    """Excel character width to points (7px per char at 96 DPI)."""
    return (float(width_chars) * 7.0 + 5.0) * 0.75


def _grid_geometry(grid, scale):
    xs = [MARGIN_X * 0.0]
    acc = 0.0
    for w in grid["cols"]:
        acc += _col_points(w)
        xs.append(acc)
    ys = [0.0]
    for row in grid["rows"]:
        h = row.get("h") or 15.0
        ys.append(ys[-1] + (0.0 if row.get("hidden") else float(h)))
    return xs, ys, acc, ys[-1]


def _page_layout(grid, page_index):
    """Compute the print origin/scale for a page band."""
    band = grid["bands"][page_index]
    xs_raw, ys_raw, total_w, _ = _grid_geometry(grid, 1.0)
    content_w = PAGE_W - 2 * MARGIN_X
    content_h = PAGE_H - MARGIN_TOP - MARGIN_BOTTOM
    # Scale: FitToPage with fitToWidth=1, fitToHeight=0.  The template was
    # authored in Excel across one page wide; the visible row band for a page
    # defines the available height.  Fit both dimensions but never exceed the
    # original width scale (0.489) so columns stay proportional.
    width_scale = content_w / total_w
    band_top_row = band["start"]
    band_bottom_row = band["end"]
    band_h = ys_raw[band_bottom_row] - ys_raw[band_top_row - 1]
    height_scale = content_h / band_h if band_h > 0 else width_scale
    scale = min(width_scale, height_scale)
    offset_x = MARGIN_X + (content_w - total_w * scale) / 2.0
    return {
        "scale": scale,
        "origin_x": offset_x,
        "origin_y": MARGIN_TOP,
        "ys_offset": ys_raw[band_top_row - 1],
        "xs": xs_raw,
        "ys": ys_raw,
        "band": band,
    }


def _cell_rect(layout, r, c, r2=None, c2=None):
    r2 = r if r2 is None else r2
    c2 = c if c2 is None else c2
    xs, ys, s = layout["xs"], layout["ys"], layout["scale"]
    x0 = layout["origin_x"] + xs[c - 1] * s
    x1 = layout["origin_x"] + xs[c2] * s
    y0 = layout["origin_y"] + (ys[r - 1] - layout["ys_offset"]) * s
    y1 = layout["origin_y"] + (ys[r2] - layout["ys_offset"]) * s
    return x0, y0, x1, y1


# --------------------------------------------------------------------------- #
# PDF rendering
# --------------------------------------------------------------------------- #
def _rgb(values, default=(0, 0, 0)):
    if not values:
        return default
    try:
        r, g, b = values[:3]
    except (TypeError, ValueError):
        return default
    return (r / 255.0, g / 255.0, b / 255.0)


def _draw_rect_border(page, rect, style, color=(0, 0, 0)):
    x0, y0, x1, y1 = rect
    kind = style[0] if isinstance(style, (list, tuple)) else style
    bcolor = _rgb(style[1], (0, 0, 0)) if isinstance(style, (list, tuple)) and len(style) > 1 else color
    width = BORDER_WIDTH.get(kind, 0.55)
    if kind == "dotted":
        for x in _dash_points(x0, x1):
            page.draw_line((x, y0), (x, y1), color=bcolor, width=width)
        for x in _dash_points(x0, x1):
            page.draw_line((x, y0), (x, y1), color=bcolor, width=width)
        return
    page.draw_rect(pymupdf.Rect(x0, y0, x1, y1), color=bcolor, width=width, fill=None)


def _dash_points(a, b, step=2.6):
    out = []
    x = a
    while x < b:
        out.append(x)
        x += step
    return out


def _draw_dotted_line(page, p0, p1, color, width):
    shape = page.new_shape()
    shape.draw_line(pymupdf.Point(*p0), pymupdf.Point(*p1))
    shape.finish(color=color, width=width, dashes="[1 1.6] 0")
    shape.commit()


def _batch_stroke(page, doc, segs, color, width, dotted=False):
    """Append all border strokes in one raw PDF content stream.

    PyMuPDF's Shape API connects disjoint segments when batched, while
    committing one Shape per segment is slow.  Writing the stroke operators
    directly keeps every line independent and the export fast.
    """
    if not segs:
        return
    contents = page.get_contents()
    if not contents:
        page.insert_text((0, 0), " ")
        contents = page.get_contents()
    xref = contents[-1]
    base = doc.xref_stream(xref)
    r, g, b = color
    dash = "[1 1.6] 0 d" if dotted else "[] 0 d"
    page_h = page.rect.height
    # Raw PDF operators use a bottom-left origin; PyMuPDF layout coordinates
    # are top-left, so flip Y for each endpoint.
    ops = [
        f"{p0[0]:.2f} {page_h - p0[1]:.2f} m {p1[0]:.2f} {page_h - p1[1]:.2f} l"
        for p0, p1 in segs
    ]
    chunk = (f"q {r:.4f} {g:.4f} {b:.4f} RG {dash} {width:.2f} w\n"
             + "\n".join(ops) + "\nS Q\n").encode("ascii")
    doc.update_stream(xref, base + b"\n" + chunk)


def _render_pdf_page(doc, grid, band_index, paper_rgb):
    layout = _page_layout(grid, band_index)
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    page.draw_rect(pymupdf.Rect(0, 0, PAGE_W, PAGE_H), color=None, fill=paper_rgb, overlay=False)
    band = layout["band"]
    first_row, last_row = band["start"], band["end"]
    scale = layout["scale"]

    xs = layout["xs"]
    rows = grid["rows"]

    # --- images on this page ---
    for img in grid["images"]:
        row = img["row"]
        if row < first_row or row > last_row:
            continue
        col = img["col"]
        if col > GRID_COLS:
            continue
        col_off_pt = (img.get("colOff", 0) or 0) / 12700.0
        row_off_pt = (img.get("rowOff", 0) or 0) / 12700.0
        x0 = layout["origin_x"] + (xs[col - 1] + col_off_pt) * scale
        y0 = layout["origin_y"] + (layout["ys"][row - 1] - layout["ys_offset"] + row_off_pt) * scale
        w_pt = ((img.get("extW") or img["w"] * 9525) / 12700.0) * scale
        h_pt = ((img.get("extH") or img["h"] * 9525) / 12700.0) * scale
        try:
            page.insert_image(pymupdf.Rect(x0, y0, x0 + w_pt, y0 + h_pt), stream=img["data"], keep_proportion=False)
        except Exception:  # noqa: BLE001 - skip malformed image, never fail the bill
            continue

    # --- cell fills / text ---
    merges = {(m[0], m[1]): m for m in grid["merges"]}
    drawn_grid = set()
    pending = {}

    for r in range(first_row, last_row + 1):
        if rows[r - 1].get("hidden"):
            continue
        for c in range(1, GRID_COLS + 1):
            key = f"{r},{c}"
            rec = grid["cells"].get(key)
            if not rec:
                continue
            style = rec.get("s") or {}
            r2, c2 = r, c
            merge = merges.get((r, c))
            if merge:
                r2, c2 = merge[2], merge[3]
            rect = _cell_rect(layout, r, c, min(r2, last_row), c2)
            x0, y0, x1, y1 = rect
            if style.get("fill"):
                rgb = _rgb(style["fill"], (1, 1, 1))
                if rgb != (1, 1, 1):
                    page.draw_rect(pymupdf.Rect(x0, y0, x1, y1), color=None, fill=rgb, overlay=True)
            value = rec.get("v")
            if value not in (None, ""):
                neighbor_width = 0.0
                if c2 == c and not (style.get("border") or {}).get("right"):
                    for nc in range(c + 1, GRID_COLS + 1):
                        nrec = grid["cells"].get(f"{r},{nc}") or {}
                        nstyle = nrec.get("s") or {}
                        if nrec.get("v") not in (None, ""):
                            break
                        if (nstyle.get("border") or {}).get("left"):
                            break
                        neighbor_width += _col_points(grid["cols"][nc - 1]) * scale
                _draw_text(page, style, value, rect, scale, neighbor_width=neighbor_width)
            # borders (batched into one vector path per page for speed)
            for side_name, pt0, pt1 in (
                ("left", (x0, y0), (x0, y1)),
                ("right", (x1, y0), (x1, y1)),
                ("top", (x0, y0), (x1, y0)),
                ("bottom", (x0, y1), (x1, y1)),
            ):
                side = (style.get("border") or {}).get(side_name)
                if not side:
                    continue
                kind = side[0]
                color = _rgb(side[1], (0, 0, 0))
                width = BORDER_WIDTH.get(kind, 0.55)
                # Avoid double-striking the same physical line.
                seg = (round(pt0[0], 1), round(pt0[1], 1), round(pt1[0], 1), round(pt1[1], 1))
                tag = (side_name, seg, round(width, 2))
                if tag in drawn_grid:
                    continue
                drawn_grid.add(tag)
                batch = "dotted" if kind == "dotted" else "solid"
                key = (batch, round(width, 2), color)
                pending.setdefault(key, []).append((pt0, pt1))

    for (batch, width, color), segs in pending.items():
        _batch_stroke(page, doc, segs, color, width, dotted=(batch == "dotted"))

    return page


def _font_names(style):
    family = str(style.get("font") or "Arial").strip().lower()
    regular, bold = FONT_MAP.get(family, ("helv", "hebo"))
    return (bold if style.get("bold") else regular), regular


def _wrap_text(text, font, size, max_width):
    text = str(text)
    if not text:
        return []
    words = text.split(" ")
    lines = []
    line = ""
    for word in words:
        candidate = f"{line} {word}".strip()
        if not line or pymupdf.get_text_length(candidate, fontname=font, fontsize=size) <= max_width:
            line = candidate
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def _format_numeric(value, fmt):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return str(value)
    fmt_text = fmt or "General"
    if "#,##0" in fmt_text or "0" in fmt_text:
        if "0.00" in fmt_text:
            return f"{value:,.2f}"
        if "0.0" in fmt_text:
            return f"{value:,.1f}"
        return f"{value:,.0f}"
    if fmt_text == "General" and float(value).is_integer():
        return str(int(value))
    return str(value)


def _draw_text(page, style, value, rect, scale, neighbor_width=0.0):
    x0, y0, x1, y1 = rect
    pad = 0.8
    pad_right = float(style.get("pad_right", pad) or pad)
    base_size = float(style.get("size") or 10.0)
    size = base_size * scale * 0.98
    font, regular = _font_names(style)
    if value in (None, ""):
        return
    text = _format_numeric(value, style.get("fmt"))
    if text.endswith(".0") and style.get("fmt", "").lower() in ("general", ""):
        text = text[:-2]
    max_width = max(1.0, (x1 - x0) - 2 * pad)
    # Excel lets unwrapped text overflow into adjacent empty cells.  Allow that
    # for left-aligned cells (e.g. the "Vendor Code-" label) so labels are not
    # crushed to unreadable sizes; bordered table cells keep their width.
    if neighbor_width and not style.get("wrap") and style.get("h") in (None, "left"):
        max_width += neighbor_width
    min_size = 2.6

    h_align = style.get("h")
    v_align = style.get("v") or "bottom" if style.get("v") is None else style.get("v")
    wrap = style.get("wrap")

    lines = []

    def fits(t, sz):
        return pymupdf.get_text_length(t, fontname=font, fontsize=sz) <= max_width

    row_h = y1 - y0
    if wrap:
        cur = size
        while cur > min_size:
            lines = _wrap_text(text, font, cur, max_width)
            if all(fits(ln, cur) for ln in lines) and len(lines) * cur * 1.12 <= row_h + cur * 0.6:
                break
            cur -= 0.25
        size = cur
    else:
        if not fits(text, size):
            # Shrink gently, but not below a readable floor (~4.6pt) so tiny
            # labels do not turn to dust; allow multi-line wrap if still wide.
            floor = max(min_size, min(size, 4.6))
            cur = size
            while cur > floor and not fits(text, cur):
                cur -= 0.25
            size = cur
            if fits(text, size):
                lines = [text]
            else:
                lines = _wrap_text(text, font, max(size, 5.0), max_width)
                size = max(size, 5.0)
        else:
            lines = [text]

    line_h = size * 1.12
    total_h = line_h * len(lines)
    # Use the font's real ascender/descender so centred text is measured by its
    # actual ink box and never lands on (or crosses) a cell border.
    face = pymupdf.Font(fontname=font)
    asc = face.ascender
    desc = -face.descender
    ink_h = (len(lines) - 1) * line_h + (asc + desc) * size
    if v_align == "top":
        first_baseline = y0 + pad + asc * size
    elif v_align == "center":
        top = y0 + (y1 - y0 - ink_h) / 2.0
        first_baseline = top + asc * size
    else:  # bottom
        first_baseline = y1 - pad - ink_h + asc * size

    baseline = first_baseline
    for line in lines:
        width = pymupdf.get_text_length(line, fontname=font, fontsize=size)
        if h_align == "center":
            tx = x0 + (x1 - x0 - width) / 2.0
        elif h_align == "right":
            tx = x1 - max(pad, pad_right) - width
        else:
            tx = x0 + pad
        page.insert_text((tx, baseline), line, fontname=font, fontsize=size, color=(0, 0, 0))
        baseline += line_h


def build_pdf(grid, paper="yellow"):
    """Return a BytesIO PDF rendering of the filled grid."""
    doc = pymupdf.open()
    paper_rgb = YELLOW_PAPER if paper == "yellow" else WHITE_PAPER
    for idx in range(len(grid["bands"])):
        _render_pdf_page(doc, grid, idx, paper_rgb)
    buf = io.BytesIO()
    doc.save(buf, garbage=3, deflate=True)
    doc.close()
    buf.seek(0)
    return buf


# --------------------------------------------------------------------------- #
# Excel export
# --------------------------------------------------------------------------- #
def build_xlsx(grid):
    """Return a BytesIO XLSX of the filled grid (single MB Bill sheet)."""
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    wb = Workbook()
    new_ws = wb.active
    new_ws.title = "MB Bill"
    for idx, width in enumerate(grid["cols"], start=1):
        new_ws.column_dimensions[get_column_letter(idx)].width = width
    for idx, row in enumerate(grid["rows"], start=1):
        dim = new_ws.row_dimensions[idx]
        dim.height = row.get("h") or 15.0
        if row.get("hidden"):
            dim.hidden = True

    def side(entry):
        if not entry:
            return Side()
        kind, rgb = entry[0], entry[1]
        color = "".join(f"{int(v):02X}" for v in (rgb or [0, 0, 0]))
        style = "dotted" if kind == "dotted" else ("medium" if kind == "medium" else ("thick" if kind == "thick" else "thin"))
        return Side(style=style, color=color)

    for key, rec in grid["cells"].items():
        r, c = (int(x) for x in key.split(","))
        cell = new_ws.cell(r, c)
        style = rec.get("s") or {}
        cell.value = rec.get("v")
        cell.font = Font(
            name=style.get("font") or "Arial",
            size=float(style.get("size") or 10.0),
            bold=bool(style.get("bold")),
            italic=bool(style.get("italic")),
            underline="single" if style.get("underline") else None,
            color=("".join(f"{int(v):02X}" for v in style["color"]) if style.get("color") else None),
        )
        align_kwargs = {}
        if style.get("h"):
            align_kwargs["horizontal"] = style["h"]
        if style.get("v"):
            align_kwargs["vertical"] = style["v"]
        if style.get("wrap"):
            align_kwargs["wrap_text"] = True
        cell.alignment = Alignment(**align_kwargs)
        if style.get("fmt"):
            cell.number_format = style["fmt"]
        if style.get("fill"):
            rgb = style["fill"]
            cell.fill = PatternFill("solid", fgColor="".join(f"{int(v):02X}" for v in rgb))
        borders = style.get("border") or {}
        cell.border = Border(
            left=side(borders.get("left")),
            right=side(borders.get("right")),
            top=side(borders.get("top")),
            bottom=side(borders.get("bottom")),
        )

    for r1, c1, r2, c2 in grid["merges"]:
        try:
            new_ws.merge_cells(start_row=r1, start_column=c1, end_row=r2, end_column=c2)
        except Exception:  # noqa: BLE001 - overlapping merges are skipped
            continue

    # Images: re-anchor onto the new sheet.
    from openpyxl.drawing.image import Image as XLImage
    for img in grid["images"]:
        try:
            from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
            from openpyxl.drawing.xdr import XDRPositiveSize2D
            xl_img = XLImage(io.BytesIO(img["data"]))
            xl_img.width = img["w"]
            xl_img.height = img["h"]
            # Preserve the template's exact sub-cell offsets and extent (EMUs).
            marker = AnchorMarker(
                col=img["col"] - 1, colOff=img.get("colOff", 0) or 0,
                row=img["row"] - 1, rowOff=img.get("rowOff", 0) or 0,
            )
            ext = XDRPositiveSize2D(
                img.get("extW") or img["w"] * 9525,
                img.get("extH") or img["h"] * 9525,
            )
            xl_img.anchor = OneCellAnchor(_from=marker, ext=ext)
            new_ws.add_image(xl_img)
        except Exception:  # noqa: BLE001
            continue

    new_ws.page_setup.orientation = "portrait"
    new_ws.page_setup.paperSize = new_ws.PAPERSIZE_A4
    new_ws.sheet_properties.pageSetUpPr.fitToPage = True
    new_ws.page_setup.fitToWidth = 1
    new_ws.page_setup.fitToHeight = 0
    new_ws.page_margins.left = 0.25
    new_ws.page_margins.right = 0.25
    new_ws.page_margins.top = 0.75
    new_ws.page_margins.bottom = 0.75
    new_ws.print_area = f"A1:{get_column_letter(GRID_COLS)}{len(grid['rows'])}"

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
