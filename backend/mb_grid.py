"""Serialize the original MB Bill Excel template into a normalized JSON grid.

The uploaded workbook (``mb_bill_template.xlsx``) is the authoritative layout
source.  This module converts the visible sheet ``page 1,2,3`` into a compact
JSON structure that the backend PDF builder and the frontend grid renderer can
both consume: column widths, row heights, merged ranges, cell styles and static
values.  Sheet metadata outside the printable form (stray calculation block,
Sheet1/Sheet2, duplicate ``Page - 4``) is ignored.
"""

from __future__ import annotations

import copy
from pathlib import Path

import openpyxl
from openpyxl.utils import column_index_from_string, get_column_letter

TEMPLATE_SHEET = "page 1,2,3"
GRID_COLS = 28  # columns A..AB
GRID_ROWS = 287

_PARSING_EDGES = {}
_PARSING_MERGES = []

DEFAULT_COL_WIDTH = 12.63
DEFAULT_ROW_HEIGHT = 15.0

# Row bands forming the four printable A4 sections.
PAGE_BANDS = [
    ("page1", 1, 73),
    ("page2", 74, 152),
    ("page3", 155, 222),
    ("page4", 225, 287),
]
PAGE_GAP_ROWS = (223, 224)


def template_path():
    return Path(__file__).resolve().parent / "templates" / "mb_bill_template.xlsx"


_TEMPLATE_CACHE = None


def template_grid():
    """Return a deep copy of the parsed template grid (cached)."""
    global _TEMPLATE_CACHE
    if _TEMPLATE_CACHE is None:
        _TEMPLATE_CACHE = parse_template()
    return copy.deepcopy(_TEMPLATE_CACHE)


def _color_tuple(color):
    if color is None:
        return None
    if getattr(color, "type", None) == "rgb":
        rgb = (color.rgb or "").upper()
        if len(rgb) == 8:
            rgb = rgb[2:]
        if len(rgb) == 6:
            return [int(rgb[0:2], 16), int(rgb[2:4], 16), int(rgb[4:6], 16)]
    return None


def _border_side(side):
    if side is None:
        return None
    style = getattr(side, "style", None)
    if not style:
        return None
    return [style, _color_tuple(side.color) or [0, 0, 0]]


def _style_dict(cell, row=None, col=None, grid=None):
    font = cell.font
    align = cell.alignment
    border = cell.border
    style = {
        "font": font.name or "Arial",
        "size": round(float(font.sz or 10), 2),
        "bold": bool(font.bold),
    }
    if font.italic:
        style["italic"] = True
    if font.underline:
        style["underline"] = True
    fcolor = _color_tuple(font.color)
    if fcolor and fcolor != [0, 0, 0]:
        style["color"] = fcolor
    h = align.horizontal
    v = align.vertical
    if h:
        style["h"] = h
    if v:
        style["v"] = v
    if align.wrap_text:
        style["wrap"] = True
    fmt = cell.number_format or "General"
    if fmt and fmt != "General":
        style["fmt"] = fmt
    sides = {}
    for name in ("left", "right", "top", "bottom"):
        side = _border_side(getattr(border, name))
        if side:
            sides[name] = side
    # Merged cells: carry the border of the merged range's edge cells so the
    # renderer draws the full-range rectangle, not just the anchor cell.
    rng = None
    if grid is not None and row and col:
        rng = _merge_at(grid, row, col)
    if rng is None and row and col and _PARSING_MERGES:
        for r1, c1, r2, c2 in _PARSING_MERGES:
            if r1 == row and c1 == col:
                rng = (r1, c1, r2, c2)
                break
    if rng is not None and grid is not None and grid.get("_edges") is not None:
        edge = grid["_edges"].get((rng[0], rng[1]))
        if edge:
            for name, value in edge.items():
                if name not in sides:
                    sides[name] = value
    elif rng is not None and _PARSING_EDGES:
        edge = _PARSING_EDGES.get((rng[0], rng[1]))
        if edge:
            for name, value in edge.items():
                if name not in sides:
                    sides[name] = value
    if sides:
        style["border"] = sides
    fill = cell.fill
    if fill is not None and getattr(fill, "fill_type", None) == "solid":
        fg = _color_tuple(getattr(fill, "fgColor", None))
        if fg:
            style["fill"] = fg
    return style


def _cell_value(cell):
    value = cell.value
    if value is None:
        return None
    if isinstance(value, str):
        return value if value.strip() != "" else None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if float(value).is_integer():
            return int(value)
        return value
    return str(value)


def parse_template(path=None):
    """Return the normalized template grid dict."""
    path = Path(path or template_path())
    wb = openpyxl.load_workbook(path, data_only=False)
    ws = wb[TEMPLATE_SHEET]

    widths = []
    for idx in range(1, GRID_COLS + 1):
        letter = get_column_letter(idx)
        width = DEFAULT_COL_WIDTH
        # openpyxl maps a multi-column <col min=.. max=..> definition only
        # under the first column's key, so look up any dimension covering idx.
        for dim in ws.column_dimensions.values():
            if dim.min and dim.max and dim.min <= idx <= dim.max and dim.width:
                width = round(float(dim.width), 4)
                break
        else:
            dim = ws.column_dimensions.get(letter)
            if dim is not None and dim.width:
                width = round(float(dim.width), 4)
        widths.append(width)

    rows = []
    for r in range(1, GRID_ROWS + 1):
        dim = ws.row_dimensions.get(r)
        height = DEFAULT_ROW_HEIGHT
        hidden = False
        if dim is not None:
            if dim.height:
                height = round(float(dim.height), 4)
            hidden = bool(dim.hidden)
        rows.append({"h": height, "hidden": hidden})

    merges = []
    merge_lookup = {}
    for rng in ws.merged_cells.ranges:
        if rng.min_row > GRID_ROWS or rng.min_col > GRID_COLS:
            continue
        max_col = min(rng.max_col, GRID_COLS)
        max_row = min(rng.max_row, GRID_ROWS)
        entry = [rng.min_row, rng.min_col, max_row, max_col]
        merges.append(entry)
        for rr in range(entry[0], entry[2] + 1):
            for cc in range(entry[1], entry[3] + 1):
                if rr != entry[0] or cc != entry[1]:
                    merge_lookup[(rr, cc)] = (entry[0], entry[1])
    merges.sort(key=lambda x: (x[0], x[1]))
    _PARSING_MERGES[:] = [tuple(m) for m in merges]

    # Edge borders for merged ranges come from the range's perimeter cells.
    edges = {}
    for r1, c1, r2, c2 in merges:
        entry = {}
        for side_name, (rr, cc) in (
            ("left", (r1, c1)),
            ("right", (r1, c2)),
            ("top", (r1, c1)),
            ("bottom", (r2, c1)),
        ):
            side_obj = getattr(ws.cell(rr, cc).border, side_name, None)
            side = _border_side(side_obj)
            if side:
                entry[side_name] = side
        if entry:
            edges[(r1, c1)] = entry

    _PARSING_EDGES.clear()
    _PARSING_EDGES.update(edges)
    _PARSING_MERGES[:] = [tuple(m) for m in merges]
    cells = {}
    for r in range(1, GRID_ROWS + 1):
        for c in range(1, GRID_COLS + 1):
            if (r, c) in merge_lookup:
                continue
            cell = ws.cell(r, c)
            value = _cell_value(cell)
            style = _style_dict(cell, r, c)
            has_style = style not in ({"font": "Arial", "size": 10.0, "bold": False},)
            if value is None and not has_style:
                continue
            record = {"s": style}
            if value is not None:
                record["v"] = value
            cells[f"{r},{c}"] = record

    _PARSING_EDGES.clear()
    _PARSING_MERGES.clear()
    images = _parse_images(ws)

    return {
        "sheet": TEMPLATE_SHEET,
        "cols": widths,
        "rows": rows,
        "merges": merges,
        "cells": cells,
        "images": images,
        "bands": [{"name": n, "start": a, "end": b} for n, a, b in PAGE_BANDS],
    }


def _parse_images(ws):
    images = []
    for idx, img in enumerate(ws._images):
        anchor = img.anchor
        frm = getattr(anchor, "_from", None)
        if frm is None:
            continue
        col = int(getattr(frm, "col", 0))
        row = int(getattr(frm, "row", 0))
        col_off = int(getattr(frm, "colOff", 0) or 0)
        row_off = int(getattr(frm, "rowOff", 0) or 0)
        data = img._data()
        ext_w = ext_h = 0
        ext = getattr(anchor, "ext", None)
        if ext is not None:
            ext_w = int(getattr(ext, "cx", 0) or 0)
            ext_h = int(getattr(ext, "cy", 0) or 0)
        if not ext_w or not ext_h:
            ext_w = int(img.width) * 9525
            ext_h = int(img.height) * 9525
        images.append({
            "id": idx,
            "row": row + 1,
            "col": col + 1,
            "colOff": col_off,
            "rowOff": row_off,
            "extW": ext_w,
            "extH": ext_h,
            "w": int(img.width),
            "h": int(img.height),
            "format": (img.format or "png").lower(),
            "data": data,
        })
    return images


if __name__ == "__main__":  # pragma: no cover - manual inspection helper
    import json
    grid = parse_template()
    slim = {k: v for k, v in grid.items() if k not in ("cells", "images")}
    slim["cell_count"] = len(grid["cells"])
    slim["image_count"] = len(grid["images"])
    print(json.dumps(slim, indent=2))


# --------------------------------------------------------------------------- #
# Sheet generation: turn a template grid + MB payload into a filled grid
# --------------------------------------------------------------------------- #
HEADER_FIELDS = {
    "invoice_no": ("1,1", "Invoice No: {}"),
    "invoice_date": ("1,10", "{}"),
    "po_number": ("1,18", "{}"),
    "vendor_code": ("1,25", "{}"),
    "division": ("9,3", "{}"),
    "sub_division": ("9,18", "{}"),
    "contractor_name": ("11,11", "{}"),
    "name_of_work": ("12,8", "{}"),
    "bill_serial": ("17,9", "{}"),
    "commencement_date": ("20,14", "{}"),
    "completion_date": ("21,14", "{}"),
}

# Row-pair item slots (SL row).  Items fill these slots in order; overflow rows
# are inserted below the anchor slot and the page job shifts down.
SLOT_ROWS = [33, 39, 42, 45, 48, 51, 54, 57]

# Page bands and the row where the totals block starts in the template.
TOTALS_ROW = 60
WORDS_ROW = 64

# Uniform item-row geometry (grid units, 1 unit = 1/72in worth of row height).
# Every line item occupies an SL row plus a value row of the same height so the
# schedule keeps an even rhythm regardless of description length.  Descriptions
# that wrap to extra lines stretch only their own pair.
ITEM_SL_HEIGHT = 18.75
ITEM_VALUE_HEIGHT = 21.0
ITEM_ROW_GAP = 0.0
ITEM_FONT_SIZE = 13.0
ITEM_V_PAD = 3.0

# Source row that closes the outer table frame (copied as-is on overflow).
CLOSING_ROW_SRC = 68

# Description column span used for wrap estimation.
DESCRIPTION_COLS = (7, 16)

SLOT_COLS = {
    "sl": 7,
    "unit": 1,
    "quantity": 3,
    "description": 7,
    "rate": 17,
    "rate_paise": 19,
    "amount": 20,
    "amount_paise": 22,
    "remarks": 26,
}


def _clone_record(src):
    return copy.deepcopy(src)


def _set_cell(grid, row, col, value, style=None):
    key = f"{row},{col}"
    if value is None or (isinstance(value, str) and value == ""):
        existing = grid["cells"].get(key)
        if existing is not None and style is None:
            existing.pop("v", None)
        return
    if style is not None:
        grid["cells"][key] = {"s": style, "v": value}
    else:
        rec = grid["cells"].setdefault(key, {"s": {"font": "Arial", "size": 10.0, "bold": False}})
        rec["v"] = value


def _grid_cell_value(grid, row, col):
    rec = grid["cells"].get(f"{row},{col}")
    return rec.get("v") if rec else None


def _row_visible(grid, row):
    if row < 1 or row > len(grid["rows"]):
        return False
    return not grid["rows"][row - 1].get("hidden")


def _merge_at(grid, row, col):
    for rng in grid["merges"]:
        if rng[0] == row and rng[1] == col:
            return rng
    return None


def _split_amount(value):
    """Return (rupees_text, paise_text) for an amount column pair."""
    if value in (None, ""):
        return "", ""
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return "", ""
    total = int(round(amount * 100))
    sign = -1 if total < 0 else 1
    rupees, paise = divmod(abs(total), 100)
    return sign * rupees, f"{paise:02d}"


def _format_qty(value):
    if value in (None, ""):
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if abs(number - round(number)) < 1e-9:
        n = int(round(number))
        return f"{n:02d}" if 0 <= n < 10 else str(n)
    return f"{number:.3f}"


# --------------------------------------------------------------------------- #
# Canonical item layout + pagination
# --------------------------------------------------------------------------- #
# Column merges for an item pair (SL row relative offset, first col, last col).
# Every item pair uses the exact same footprint so page 1 and the continuation
# band render identical borders regardless of the template's per-slot quirks.
ITEM_PAIR_MERGES = (
    (0, 1, 2), (0, 3, 6), (0, 7, 16), (0, 17, 18), (0, 20, 21), (0, 23, 24), (0, 26, 28),
    (1, 1, 2), (1, 3, 6), (1, 7, 16), (1, 17, 18), (1, 20, 21), (1, 23, 24), (1, 26, 28),
)

def _slot_pair_height(desc_lines, scale=1.0):
    """Height of one SL/value pair, growing with wrapped description lines."""
    base_sl = ITEM_SL_HEIGHT * scale
    lines = max(1, int(desc_lines or 1))
    return base_sl, ITEM_VALUE_HEIGHT * scale * lines


def _canonical_pair_style(grid, role_row, font_size=None):
    """Build canonical cell styles for an item SL row or value row.

    All item pairs share the same style so spacing and borders stay uniform.
    Missing cells are cloned from canonical template rows (39/40).  Template
    sample values are stripped so blank/padded slots never leak sample data.
    """
    role = 0 if role_row == "sl" else 1
    template_row = 39 + role
    size = float(font_size if font_size is not None else ITEM_FONT_SIZE)
    styles = {}
    for col in range(1, GRID_COLS + 1):
        rec = grid["cells"].get(f"{template_row},{col}")
        if rec:
            cloned = _clone_record(rec)
            cloned.pop("v", None)
            cloned.setdefault("s", {})
            styles[col] = cloned
        else:
            styles[col] = {
                "s": {"font": "Arial", "size": size, "bold": False},
            }
    # Ensure vertical padding is explicit and equal on every text cell.
    for col in (1, 3, 7, 17, 19, 20, 22, 23, 26):
        style = styles[col]["s"]
        style["size"] = size
        style.setdefault("v", "center")
        if col == 7:
            style["h"] = "left"
            style["v"] = "center"
            style["wrap"] = True
        if col in (1,):
            style["h"] = "center"
            style["v"] = "center"
        if col == 3:
            style["h"] = "center"
            style["v"] = "center"
        if col == 19 or col == 22:
            style["h"] = "center"
            style["v"] = "center"
        if col == 20 and role == 1:
            style["h"] = "right"
            style["v"] = "center"
        if col == 17 and role == 1:
            style["h"] = "right"
            style["v"] = "center"
        if col == 20 and role == 0:
            style["v"] = "center"
        if col == 17 and role == 0:
            style["v"] = "center"
    for rec in styles.values():
        rec.setdefault("s", {})["size"] = size
    return styles


def _apply_canonical_pair(grid, sl_row, desc_lines=1, sl_style=None, val_style=None, scale=1.0):
    """Write the canonical styles + merges for one item pair at ``sl_row``."""
    sl_style = sl_style or _canonical_pair_style(grid, "sl")
    val_style = val_style or _canonical_pair_style(grid, "value")
    # Clear any content/style left in these rows from template sample data.
    for row in (sl_row, sl_row + 1):
        for col in range(1, GRID_COLS + 1):
            grid["cells"].pop(f"{row},{col}", None)
    for col, rec in sl_style.items():
        grid["cells"][f"{sl_row},{col}"] = _clone_record(rec)
    for col, rec in val_style.items():
        grid["cells"][f"{sl_row + 1},{col}"] = _clone_record(rec)
    # Value row: bottom separator under the description cell.
    desc_rec = grid["cells"][f"{sl_row + 1},7"]
    desc_rec["s"].setdefault("border", {})["bottom"] = ["thin", [0, 0, 0]]
    # Remove stale merges touching either row, then add the standard set.
    grid["merges"] = [
        m for m in grid["merges"]
        if not (m[0] in (sl_row, sl_row + 1) or m[2] in (sl_row, sl_row + 1))
    ]
    for rel, c1, c2 in ITEM_PAIR_MERGES:
        grid["merges"].append([sl_row + rel, c1, sl_row + rel, c2])
    grid["merges"].sort(key=lambda m: (m[0], m[1]))
    sl_h, val_h = _slot_pair_height(desc_lines, scale)
    grid["rows"][sl_row - 1]["h"] = sl_h
    grid["rows"][sl_row - 1]["hidden"] = False
    grid["rows"][sl_row]["h"] = val_h
    grid["rows"][sl_row]["hidden"] = False


def _estimate_description_lines(desc, col_widths=None):
    """Estimate wrapped line count for a description cell (grid units).

    Uses the rendered description-column width in PDF points at the sheet's
    native scale and the same greedy word wrap as the PDF renderer so the row
    growth matches the actual render.  Conservative so rows never clip.
    """
    text = " ".join(str(desc or "").split())
    if not text:
        return 1
    widths = col_widths or _COL_WIDTHS_FOR_WRAP
    desc_pt = sum(
        (float(widths[c - 1]) * 7.0 + 5.0) * 0.75
        for c in range(DESCRIPTION_COLS[0], DESCRIPTION_COLS[1] + 1)
    )
    max_w = max(20.0, desc_pt - 4.0)
    size = ITEM_FONT_SIZE * 0.98
    try:
        import pymupdf

        def text_width(s):
            return pymupdf.get_text_length(s, fontname="helv", fontsize=size)

        lines = 0
        line = ""
        for word in text.split(" "):
            candidate = f"{line} {word}".strip()
            if not line or text_width(candidate) <= max_w:
                line = candidate
            else:
                lines += 1
                line = word
        if line:
            lines += 1
        return max(1, lines)
    except Exception:  # noqa: BLE001 - fall back to character estimate
        return max(1, int(len(text) // 45) + 1)


# Filled with the template description column widths on each build.
_COL_WIDTHS_FOR_WRAP = [12.63] * GRID_COLS


def _band_height(grid, start, end):
    return sum(
        float(grid["rows"][r - 1].get("h") or 0.0)
        for r in range(start, end + 1)
        if not grid["rows"][r - 1].get("hidden")
    )


# Printable geometry shared with the PDF renderer.
PAGE_W_PT = 595.92
PAGE_H_PT = 842.88
MARGIN_X_PT = 18.0
MARGIN_TOP_PT = 54.0
MARGIN_BOTTOM_PT = 54.0

# Template totals block rows (Grand Total .. Amount in Words) + table bottom.
TOTALS_BLOCK_SRC = (60, 61, 62, 63, 64, 68)

PAGE1_BODY_FIRST_ROW = 33
PAGE1_BODY_LAST_ROW = 68
PAGE1_TOTALS_FIRST_ROW = 60
PAGE1_FOOTER_FIRST_ROW = 69
PAGE1_FOOTER_LAST_ROW = 73
PAGE2_HEADER_FIRST_ROW = 74
PAGE2_HEADER_LAST_ROW = 83
PAGE2_BODY_FIRST_ROW = 84
PAGE2_BODY_LAST_ROW = 152
TOTALS_BLOCK_HEIGHT = 6  # totals rows + table bottom
# Column right edges carrying the vertical dividers of the item table.
CONTINUATION_DIVIDER_COLS = (2, 6, 16, 18, 19, 21, 22, 24, 25)


def _col_points_total(grid):
    return sum((float(w) * 7.0 + 5.0) * 0.75 for w in grid["cols"])


def _page_budget_units(grid):
    width_scale = (PAGE_W_PT - 2 * MARGIN_X_PT) / _col_points_total(grid)
    content_h = PAGE_H_PT - MARGIN_TOP_PT - MARGIN_BOTTOM_PT
    return content_h / width_scale


def _pair_height(desc_lines):
    return sum(_slot_pair_height(desc_lines))


def _plan_pagination(grid, items, desc_lines):
    """Plan item placement across pages without shrinking fonts or rows.

    Page 1 keeps the totals block when everything fits; otherwise page 1 fills
    to its safe bottom and the totals move to the continuation page.
    """
    budget = _page_budget_units(grid)
    pair_heights = [_pair_height(d) for d in desc_lines]
    len_items = len(items)

    header1_h = _band_height(grid, 1, PAGE1_BODY_FIRST_ROW - 1)
    footer1_h = _band_height(grid, PAGE1_FOOTER_FIRST_ROW, PAGE1_FOOTER_LAST_ROW)
    totals_h = sum(
        float(grid["rows"][r - 1].get("h") or 0.0)
        for r in TOTALS_BLOCK_SRC
    )

    rows_1_fit = (PAGE1_TOTALS_FIRST_ROW - PAGE1_BODY_FIRST_ROW) // 2
    fit_budget = budget - header1_h - footer1_h - totals_h

    page1 = []
    used = 0.0
    idx = 0
    while idx < len_items and len(page1) < rows_1_fit:
        if used + pair_heights[idx] > fit_budget:
            break
        page1.append(idx)
        used += pair_heights[idx]
        idx += 1

    if idx >= len_items:
        blank = _pair_height(1)
        while len(page1) < rows_1_fit and used + blank <= fit_budget:
            page1.append(None)
            used += blank
        return {
            "page1": page1,
            "page2": [],
            "overflow": False,
            "totals_page": 1,
            "page1_totals_row": PAGE1_TOTALS_FIRST_ROW,
            "page2_totals_row": None,
            "desc_lines": desc_lines,
            "unplaced": 0,
        }

    rows_1_overflow = (PAGE1_BODY_LAST_ROW - PAGE1_BODY_FIRST_ROW) // 2
    overflow_budget = budget - header1_h - footer1_h
    page1 = []
    used = 0.0
    idx = 0
    while idx < len_items and len(page1) < rows_1_overflow:
        if used + pair_heights[idx] > overflow_budget:
            break
        page1.append(idx)
        used += pair_heights[idx]
        idx += 1

    header2_h = _band_height(grid, PAGE2_HEADER_FIRST_ROW, PAGE2_HEADER_LAST_ROW)
    page2_budget = budget - header2_h - totals_h
    rows_2 = (PAGE2_BODY_LAST_ROW - PAGE2_BODY_FIRST_ROW + 1 - TOTALS_BLOCK_HEIGHT) // 2
    page2 = []
    used = 0.0
    while idx < len_items and len(page2) < rows_2:
        if used + pair_heights[idx] > page2_budget:
            break
        page2.append(idx)
        used += pair_heights[idx]
        idx += 1

    page2_end_row = PAGE2_BODY_FIRST_ROW + len(page2) * 2
    return {
        "page1": page1,
        "page2": page2,
        "overflow": True,
        "totals_page": 2,
        "page1_totals_row": None,
        "page2_totals_row": page2_end_row,
        "desc_lines": desc_lines,
        "unplaced": len_items - idx,
    }


def _capture_rows(grid, src_rows):
    cells = []
    for sr in src_rows:
        cells.append({
            c: _clone_record(rec)
            for c in range(1, GRID_COLS + 1)
            if (rec := grid["cells"].get(f"{sr},{c}")) is not None
        })
    heights = [grid["rows"][sr - 1].get("h") for sr in src_rows]
    mapping = {sr: i for i, sr in enumerate(src_rows)}
    merges = [
        [mapping[m[0]], m[1], mapping[m[2]], m[3]]
        for m in grid["merges"]
        if m[0] in mapping and m[2] in mapping
    ]
    return {"cells": cells, "heights": heights, "merges": merges}


def _stamp_rows(grid, captured, dst_start):
    count = len(captured["cells"])
    dst_end = dst_start + count - 1
    grid["cells"] = {
        key: rec for key, rec in grid["cells"].items()
        if not (dst_start <= int(key.split(",")[0]) <= dst_end)
    }
    grid["merges"] = [
        m for m in grid["merges"]
        if not (m[2] >= dst_start and m[0] <= dst_end)
    ]
    for i, cells in enumerate(captured["cells"]):
        dr = dst_start + i
        for c, rec in cells.items():
            grid["cells"][f"{dr},{c}"] = _clone_record(rec)
        grid["rows"][dr - 1]["h"] = captured["heights"][i] or 15.0
        grid["rows"][dr - 1]["hidden"] = False
    for m in captured["merges"]:
        grid["merges"].append([dst_start + m[0], m[1], dst_start + m[2], m[3]])
    grid["merges"].sort(key=lambda m: (m[0], m[1]))


def _clear_region(grid, start, end):
    for r in range(start, end + 1):
        for c in range(1, GRID_COLS + 1):
            grid["cells"].pop(f"{r},{c}", None)
        grid["rows"][r - 1]["hidden"] = True
    grid["merges"] = [
        m for m in grid["merges"]
        if not (m[2] >= start and m[0] <= end)
    ]


def _continuation_frame_units(grid):
    """Full printable height of a continuation page (to the bottom margin)."""
    return _page_budget_units(grid)


def _extend_continuation_frame(grid, content_last_row, closing_row):
    """Extend page-2 column dividers + bottom border to the bottom margin.

    Page 2 has no certificate/signature block below it, so when the overflow
    content ends above the standard bottom margin the remaining rows are opened
    as blank frame rows.  All item-column dividers then run uninterrupted down
    to a closing bottom border at the full-page bottom position matching the
    bottom margin of pages 1, 3 and 4.
    """
    current = sum(
        float(grid["rows"][r - 1].get("h") or 15.0)
        for r in range(PAGE2_HEADER_FIRST_ROW, content_last_row + 1)
        if not grid["rows"][r - 1].get("hidden")
    )
    remaining = _continuation_frame_units(grid) - current
    if remaining <= 4.0:
        return content_last_row
    row = content_last_row + 1
    while remaining > 0.01 and row <= PAGE2_BODY_LAST_ROW:
        height = float(grid["rows"][row - 1].get("h") or 15.0) or 15.0
        closing_here = height >= remaining - 0.01
        if closing_here:
            grid["rows"][row - 1]["h"] = remaining
        else:
            grid["rows"][row - 1]["h"] = height
        grid["rows"][row - 1]["hidden"] = False
        if closing_here:
            _stamp_rows(grid, closing_row, row)
            grid["rows"][row - 1]["h"] = remaining
            return row
        for col in CONTINUATION_DIVIDER_COLS:
            grid["cells"][f"{row},{col}"] = {
                "s": {"border": {"right": ["medium", [0, 0, 0]]}}
            }
        remaining -= height
        row += 1
    return content_last_row


def _add_page2_outer_edges(grid, first_row, last_row):
    """Close the page-2 table with outer left/right vertical borders."""
    seen = set()
    for r in range(first_row, last_row + 1):
        if grid["rows"][r - 1].get("hidden"):
            continue
        for col, side in ((1, "left"), (GRID_COLS, "right")):
            anchor_row, anchor_col = r, col
            for m in grid["merges"]:
                if m[0] <= r <= m[2] and m[1] <= col <= m[3]:
                    anchor_row, anchor_col = m[0], m[1]
                    break
            key = (anchor_row, anchor_col, side)
            if key in seen:
                continue
            seen.add(key)
            cell_key = f"{anchor_row},{anchor_col}"
            rec = grid["cells"].get(cell_key)
            if rec is None:
                rec = {"s": {"font": "Arial", "size": 10.0, "bold": False}}
                grid["cells"][cell_key] = rec
            rec.setdefault("s", {}).setdefault("border", {})[side] = ["medium", [0, 0, 0]]


def _write_item(grid, item, idx, sl_row):
    val_row = sl_row + 1
    qty = item.get("quantity")
    rate = item.get("rate")
    amount = item.get("amount")
    if qty not in (None, "") and rate not in (None, ""):
        try:
            amount = round(float(qty) * float(rate), 2)
        except (TypeError, ValueError):
            pass
    desc = " ".join((item.get("description") or "").split())
    _set_cell(grid, sl_row, SLOT_COLS["sl"], f"SL No - {idx + 1:02d}")
    _set_cell(grid, val_row, SLOT_COLS["unit"], (item.get("unit") or "").strip() or None)
    if qty not in (None, ""):
        _set_cell(grid, val_row, SLOT_COLS["quantity"], _format_qty(qty))
    _set_cell(grid, val_row, SLOT_COLS["description"], desc or None)
    rate_rs, rate_p = _split_amount(rate)
    _set_cell(grid, val_row, SLOT_COLS["rate"], rate_rs or None)
    _set_cell(grid, val_row, SLOT_COLS["rate_paise"], rate_p or None)
    amt_rs, amt_p = _split_amount(amount)
    _set_cell(grid, val_row, SLOT_COLS["amount"], amt_rs or None)
    _set_cell(grid, val_row, SLOT_COLS["amount_paise"], amt_p or None)
    remarks = (item.get("remarks") or "").strip()
    if remarks:
        _set_cell(grid, val_row, SLOT_COLS["remarks"], remarks)


def _remarks_row(grid):
    """First blank row below the printer's imprint on the last page."""
    for r in range(1, len(grid["rows"]) + 1):
        canons = grid["cells"].get(f"{r},1", {})
        value = str(canons.get("v") or "")
        if "APARNA PRINTERS" in value.upper():
            return min(r + 1, len(grid["rows"]))
    return len(grid["rows"])


def build_grid(payload, overrides=None):
    """Return a filled copy of the template grid for an MB Bill payload."""
    grid = template_grid()
    overrides = overrides or {}
    data = dict(payload)
    for key in ("invoice_no", "invoice_date", "po_number", "vendor_code", "division",
                "sub_division", "contractor_name", "name_of_work", "bill_serial",
                "commencement_date", "completion_date", "voucher_no",
                "voucher_date", "purpose_of_supply", "remarks"):
        if key in overrides and overrides[key] not in (None, ""):
            data[key] = overrides[key]

    # Normalize the bill invoice number/date when order data lacks them.
    if not data.get("invoice_no") and payload.get("resolved_invoice_no"):
        data["invoice_no"] = payload["resolved_invoice_no"]
    if not data.get("invoice_date") and payload.get("resolved_invoice_date"):
        data["invoice_date"] = payload["resolved_invoice_date"]

    items = [dict(it) for it in (overrides.get("items") or payload.get("items") or [])]

    # Capture reusable blocks before mutating the grid.
    sl_style = _canonical_pair_style(grid, "sl")
    val_style = _canonical_pair_style(grid, "value")
    totals_block = _capture_rows(grid, TOTALS_BLOCK_SRC)
    closing_row = _capture_rows(grid, [CLOSING_ROW_SRC])

    desc_lines = [_estimate_description_lines(it.get("description"), grid["cols"]) for it in items]
    plan = _plan_pagination(grid, items, desc_lines)
    page1 = plan["page1"]
    page2 = plan["page2"]
    overflow = plan["overflow"]

    # Rebuild page 1 item body: each pair occupies a canonical two-row slot.
    body_start = PAGE1_BODY_FIRST_ROW
    body_end = PAGE1_BODY_LAST_ROW if overflow else PAGE1_TOTALS_FIRST_ROW - 1
    _clear_region(grid, body_start, body_end)
    row = body_start
    for slot in page1:
        _apply_canonical_pair(
            grid, row, desc_lines[slot] if slot is not None else 1,
            sl_style=sl_style, val_style=val_style,
        )
        if slot is not None:
            _write_item(grid, items[slot], slot, row)
        row += 2

    if overflow:
        # Close the page-1 table frame directly after the last item pair.
        if row <= PAGE1_BODY_LAST_ROW:
            _stamp_rows(grid, closing_row, row)
            row += 1
        _clear_region(grid, row, PAGE1_BODY_LAST_ROW)
        # Reset the continuation body (rows 84..152) then lay out its items.
        _clear_region(grid, PAGE2_BODY_FIRST_ROW, PAGE2_BODY_LAST_ROW)
        row = PAGE2_BODY_FIRST_ROW
        for slot in page2:
            _apply_canonical_pair(
                grid, row, desc_lines[slot] if slot is not None else 1,
                sl_style=sl_style, val_style=val_style,
            )
            _write_item(grid, items[slot], slot, row)
            row += 2
        totals_row = row
        _stamp_rows(grid, totals_block, totals_row)
        totals_row_out = totals_row
        content_last_row = totals_row + len(TOTALS_BLOCK_SRC) - 1
        page2_last_row = _extend_continuation_frame(grid, content_last_row, closing_row)
        _add_page2_outer_edges(grid, PAGE2_HEADER_FIRST_ROW + 2, page2_last_row)
    else:
        totals_row_out = PAGE1_TOTALS_FIRST_ROW

    # Clear sample values in the active totals block before writing amounts.
    for r in range(totals_row_out, totals_row_out + 5):
        for col in (7, 20, 22):
            rec = grid["cells"].get(f"{r},{col}")
            if rec is not None:
                rec.pop("v", None)
    work_total = data.get("work_total")
    cgst_amount = data.get("cgst_amount")
    sgst_amount = data.get("sgst_amount")
    bill_total = data.get("bill_total")
    if overrides.get("work_total") not in (None, ""):
        work_total = overrides["work_total"]
    if overrides.get("cgst_amount") not in (None, ""):
        cgst_amount = overrides["cgst_amount"]
    if overrides.get("sgst_amount") not in (None, ""):
        sgst_amount = overrides["sgst_amount"]
    if overrides.get("bill_total") not in (None, ""):
        bill_total = overrides["bill_total"]
    if overrides.get("amount_in_words"):
        words = overrides["amount_in_words"]
    else:
        words = data.get("amount_in_words") or payload.get("amount_in_words") or ""
    _apply_totals(grid, totals_row_out, work_total, cgst_amount, sgst_amount, bill_total, words,
                  data.get("cgst_percent"), data.get("sgst_percent"))

    # Header fields.
    for key, (pos, fmt) in HEADER_FIELDS.items():
        row_s, col_s = pos.split(",")
        row, col = int(row_s), int(col_s)
        value = data.get(key)
        if value in (None, ""):
            _set_cell(grid, row, col, None)
            continue
        _set_cell(grid, row, col, fmt.format(value) if "{}" in fmt and key != "name_of_work" else value)

    # Visit lines from order data when available.
    memo_line = data.get("memo_line")
    if not memo_line:
        memo_no = (data.get("memo_number") or "").strip()
        memo_dt = data.get("memo_date_text") or ""
        if memo_no:
            memo_line = f"Memo No- {memo_no}" + (f"         Dt- {memo_dt}" if memo_dt else "")
    _set_cell(grid, 19, 10, memo_line or None)
    _set_cell(grid, 15, 9, data.get("purpose_of_supply") or None)
    _set_cell(grid, 10, 9, data.get("voucher_no") or None)
    _set_cell(grid, 10, 19, data.get("voucher_date") or None)
    remarks_row = _remarks_row(grid)
    _set_cell(grid, remarks_row, 1, data.get("remarks") or None)

    # Arbitrary final cell overrides (coordinates refer to the expanded grid).
    cell_overrides = overrides.get("cell_overrides") or {}
    for key, value in cell_overrides.items():
        try:
            r_s, c_s = str(key).split(",")
            row, col = int(r_s), int(c_s)
        except (TypeError, ValueError):
            continue
        if 1 <= row <= len(grid["rows"]) and 1 <= col <= GRID_COLS:
            _set_cell(grid, row, col, value)
    item_rows = {}
    base = PAGE1_BODY_FIRST_ROW
    for pos, slot in enumerate(page1):
        if slot is not None:
            item_rows[slot] = base + pos * 2
    base = PAGE2_BODY_FIRST_ROW
    for pos, slot in enumerate(page2):
        if slot is not None:
            item_rows[slot] = base + pos * 2
    grid["pagination"] = {
        "overflow": overflow,
        "page1_count": len([s for s in page1 if s is not None]),
        "page2_count": len(page2),
        "unplaced": plan["unplaced"],
        "page1_totals_row": totals_row_out if not overflow else None,
        "page2_totals_row": totals_row_out if overflow else None,
        "item_rows": [item_rows.get(i) for i in range(len(items))],
        "totals_row": totals_row_out,
    }
    return grid


def _apply_totals(grid, totals_row, work_total, cgst_amount, sgst_amount, bill_total, words,
                  cgst_percent=None, sgst_percent=None):
    _set_split(grid, totals_row, 20, 22, work_total)
    _set_split(grid, totals_row + 1, 20, 22, cgst_amount)
    _set_split(grid, totals_row + 2, 20, 22, sgst_amount)
    _set_split(grid, totals_row + 3, 20, 22, bill_total)
    if cgst_percent not in (None, ""):
        _set_cell(grid, totals_row + 1, 7, f"     Add:- CGST @ {_pct(cgst_percent)}% -")
    if sgst_percent not in (None, ""):
        _set_cell(grid, totals_row + 2, 7, f"       SGST @ {_pct(sgst_percent)}% -")
    _set_cell(grid, totals_row, 7, "Grand Total-")
    _set_cell(grid, totals_row + 3, 7, "       Total Bill Value Rs:-")
    _set_cell(grid, totals_row + 4, 7, words)
    for offset in range(4):
        rec = grid["cells"].get(f"{totals_row + offset},7")
        if rec is not None:
            rec.setdefault("s", {})["pad_right"] = 4.0
    _strip_totals_inner_lines(grid, totals_row)


def _strip_totals_inner_lines(grid, totals_row):
    """Drop horizontal rules inside the totals block, keeping verticals.

    Only the top edge of the Grand Total row and the closing frame below the
    amount-in-words row stay; the label and amount columns keep their vertical
    dividers.
    """
    for offset in range(5):
        row = totals_row + offset
        for col in range(7, 23):
            rec = grid["cells"].get(f"{row},{col}")
            if not rec:
                continue
            style = rec.get("s")
            if not isinstance(style, dict):
                continue
            border = style.get("border")
            if not isinstance(border, dict):
                continue
            if offset > 0:
                border.pop("top", None)
            border.pop("bottom", None)
            if not border:
                style.pop("border", None)


def _pct(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    return f"{number:g}"


def _set_split(grid, row, rupee_col, paise_col, value):
    rs, ps = _split_amount(value)
    _set_cell(grid, row, rupee_col, rs or None)
    _set_cell(grid, row, paise_col, ps or None)
