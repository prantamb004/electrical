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
    return {
        "s": {k: (dict(v) if isinstance(v, dict) else v) for k, v in src.get("s", {}).items()},
        **({"v": src["v"]} if "v" in src else {}),
    }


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


def _merge_width(grid, row, col):
    for r1, c1, r2, c2 in grid["merges"]:
        if r1 == row and c1 == col:
            return sum(grid["cols"][c - 1] for c in range(c1, c2 + 1))
    return grid["cols"][col - 1]


def _row_visible(grid, row):
    if row < 1 or row > len(grid["rows"]):
        return False
    return not grid["rows"][row - 1].get("hidden")


def _shift_rows(grid, start, amount):
    """Insert ``amount`` blank rows at ``start`` shifting cells, merges, images."""
    if amount <= 0:
        return
    rows = grid["rows"]
    for _ in range(amount):
        rows.insert(start - 1, {"h": 16.5, "hidden": False})

    def shift_val(v):
        return v + amount if v >= start else v

    for rng in grid["merges"]:
        rng[0] = shift_val(rng[0])
        rng[2] = shift_val(rng[2])
    new_cells = {}
    for key, rec in grid["cells"].items():
        r, c = (int(x) for x in key.split(","))
        if r >= start:
            r += amount
        new_cells[f"{r},{c}"] = rec
    grid["cells"] = new_cells
    for img in grid["images"]:
        if img["row"] >= start:
            img["row"] += amount
    for band in grid["bands"]:
        if band["start"] >= start:
            band["start"] += amount
        if band["end"] >= start:
            band["end"] += amount


def _copy_row_styles(grid, src_row, dst_row, cols=range(1, GRID_COLS + 1)):
    for c in cols:
        rec = grid["cells"].get(f"{src_row},{c}")
        if rec:
            grid["cells"][f"{dst_row},{c}"] = _clone_record(rec)
        else:
            grid["cells"].pop(f"{dst_row},{c}", None)


def _slot_merges_for(grid, slot_row):
    """Return the standard column merges present on a template slot's rows.

    Slots vary slightly in the source workbook (some omit the remarks Z:AB
    merge or the SL-number merge); copying the actual slot footprint keeps
    inserted overflow lines visually identical to the template.
    """
    result = []
    for target in (slot_row, slot_row + 1):
        for m in grid["merges"]:
            if m[0] == target and m[2] == target:
                result.append((target - slot_row, m[1], m[3]))
    return result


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


def _clear_item_slots(grid, slots):
    """Remove sample row values from the template's item slots/cells.

    The uploaded template carries a sample 8-item schedule; when real items
    are written, every blank slot after them must not keep stale sample text
    (quantity, description, rate, amounts).
    """
    seen = set()
    for sl_row in slots:
        for row in (sl_row, sl_row + 1):
            for col in SLOT_COLS.values():
                key = (row, col)
                if key in seen:
                    continue
                seen.add(key)
                rec = grid["cells"].get(f"{row},{col}")
                if rec is not None:
                    rec.pop("v", None)


def _expand_items(grid, items):
    """Ensure every item has its own (SL row, value row) slot in the grid.

    Extra slots are inserted below the last template slot (row 57) by cloning
    the row styles and the standard row-pair merges of that slot.
    """
    base_slots = list(SLOT_ROWS)
    deficit = len(items) - len(base_slots)
    if deficit <= 0:
        _clear_item_slots(grid, base_slots)
        return base_slots
    last_slot = base_slots[-1]
    # Use a full canonical slot (row 39/40) as the merge template; the last
    # template slot omits the remarks Z:AB merge, which inserted lines need.
    slot_merges = _slot_merges_for(grid, 39)
    if not slot_merges:
        slot_merges = [(0, 1, 2), (0, 3, 6), (0, 7, 16), (0, 17, 18), (0, 20, 21),
                       (1, 1, 2), (1, 3, 6), (1, 7, 16), (1, 17, 18), (1, 20, 21)]
    insert_at = last_slot + 2  # row right after the last value row
    extra = deficit * 2
    _shift_rows(grid, insert_at, extra)
    existing = {(m[0], m[1], m[2], m[3]) for m in grid["merges"]}
    slots = list(base_slots)
    cursor = insert_at
    for _ in range(deficit):
        sl_row, val_row = cursor, cursor + 1
        _copy_row_styles(grid, last_slot, sl_row)
        _copy_row_styles(grid, last_slot + 1, val_row)
        grid["rows"][sl_row - 1]["h"] = grid["rows"][last_slot - 1]["h"]
        grid["rows"][val_row - 1]["h"] = grid["rows"][last_slot]["h"]
        for rel_row, c1, c2 in slot_merges:
            entry = (sl_row + rel_row, c1, sl_row + rel_row, c2)
            if entry not in existing:
                grid["merges"].append(list(entry))
                existing.add(entry)
        slots.append(sl_row)
        cursor += 2
    grid["merges"].sort(key=lambda m: (m[0], m[1]))
    _clear_item_slots(grid, slots)
    return slots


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
    slots = _expand_items(grid, items)

    for idx, item in enumerate(items):
        sl_row = slots[idx]
        val_row = sl_row + 1
        qty = item.get("quantity")
        rate = item.get("rate")
        amount = item.get("amount")
        if qty not in (None, "") and rate not in (None, ""):
            try:
                amount = round(float(qty) * float(rate), 2)
            except (TypeError, ValueError):
                pass
        desc = (item.get("description") or "").strip()
        # Collapse repeated source whitespace for tidy display.
        desc = " ".join(desc.split())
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

    # Totals: locate totals block after any inserted rows.
    totals_row = TOTALS_ROW + (len(slots) - len(SLOT_ROWS)) * 2
    # Clear sample values in the totals block before writing real amounts.
    for row in range(totals_row, totals_row + 5):
        for col in (7, 20, 22):
            rec = grid["cells"].get(f"{row},{col}")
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
    _apply_totals(grid, totals_row, work_total, cgst_amount, sgst_amount, bill_total, words,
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
