"""Parse work-order Excel workbooks into material / service or description rows."""
from __future__ import annotations

import io
from datetime import date, datetime

from extract import (
    COLUMN_ALIASES,
    MONEY_FIELDS,
    apply_extract_kind,
    blank_material,
    empty_order_fields,
    finalize_material,
    header_map,
    is_header_row,
    looks_like_terms,
    match_alias,
    normalize,
    parse_number,
    row_blank,
)

XLS_MAGIC = b"\xd0\xcf\x11\xe0"
MAX_ROWS = 5000
HEADER_SCAN = 25


def cell_text(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        return "Y" if value else "N"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if abs(value - int(value)) < 1e-9 and abs(value) < 1e12:
            return str(int(value))
        return str(value)
    return normalize(value)


def compact_grid(rows):
    if not rows:
        return []
    max_col = 0
    last_row = -1
    for i, row in enumerate(rows):
        used = False
        for j, cell in enumerate(row or []):
            if normalize(cell):
                used = True
                if j + 1 > max_col:
                    max_col = j + 1
        if used:
            last_row = i
    if last_row < 0 or max_col == 0:
        return []
    out = []
    for row in rows[: last_row + 1]:
        cells = list(row or [])
        if len(cells) < max_col:
            cells = cells + [""] * (max_col - len(cells))
        else:
            cells = cells[:max_col]
        out.append([c if c is not None else "" for c in cells])
    return out


def grid_from_sheet(raw_rows, meta):
    trimmed = compact_grid(raw_rows)
    if not trimmed:
        return {"headers": [], "rows": [], "header_row": 1, "mapping": {}}
    header_idx = 0
    if meta and meta.get("header_row"):
        header_idx = max(0, min(int(meta["header_row"]) - 1, len(trimmed) - 1))
    seen = {}
    headers = []
    for i, cell in enumerate(trimmed[header_idx]):
        label = normalize(cell) or f"Column {i + 1}"
        if label in seen:
            seen[label] += 1
            label = f"{label} ({seen[label]})"
        else:
            seen[label] = 1
        headers.append(label)
    data = [[("" if c is None else str(c)) for c in row] for row in trimmed[header_idx + 1:]]
    mapping = (meta or {}).get("mapping") or {}
    mapping = {str(k): v for k, v in mapping.items()}
    return {
        "headers": headers,
        "rows": data,
        "header_row": header_idx + 1,
        "mapping": mapping,
    }


def score_sheet(name, mapping, row_count, kind):
    score = len(mapping) * 10 + min(row_count, 200)
    key = normalize(name).lower()
    if kind == "material_description":
        if any(w in key for w in ("desc", "specification", "detail")):
            score += 40
        if "material_description" in mapping.values():
            score += 20
    else:
        if any(w in key for w in ("boq", "schedule", "service", "material", "item")):
            score += 30
        if "quantity" in mapping.values() or "unit_rate" in mapping.values():
            score += 15
    if "material_code" in mapping.values():
        score += 12
    return score


def parse_sheet_rows(rows, table_index=0, sheet_name=""):
    if not rows or looks_like_terms(rows[:8]):
        return [], None
    header_idx = None
    mapping = {}
    scan = min(HEADER_SCAN, len(rows))
    for i, row in enumerate(rows[:scan]):
        if is_header_row(row):
            header_idx = i
            mapping = header_map(row)
            break
    if header_idx is None:
        return [], None
    items = []
    for row in rows[header_idx + 1:]:
        if len(items) >= MAX_ROWS:
            break
        if row_blank(row):
            continue
        first = normalize(row[0] if row else "")
        if match_alias(first, COLUMN_ALIASES) and len([c for c in row if normalize(c)]) <= 2:
            continue
        if looks_like_terms([row]):
            break
        item = blank_material(table_index, len(items), 1)
        raw_cells = [normalize(c) for c in row]
        for idx, field in mapping.items():
            if idx >= len(row):
                continue
            raw = normalize(row[idx])
            if not raw:
                continue
            if field in MONEY_FIELDS:
                item[field] = parse_number(raw)
            else:
                item[field] = raw
        if not item["description"] and not item["material_description"] and not item["material_code"]:
            continue
        item["source"] = "Excel"
        finalize_material(item, raw_cells)
        items.append(item)
    header_labels = [normalize(c) for c in rows[header_idx]]
    return items, {
        "index": table_index,
        "page": 1,
        "sheet": sheet_name,
        "columns": header_labels,
        "mapping": {str(k): v for k, v in mapping.items()},
        "header_row": header_idx + 1,
    }


def load_xlsx(data):
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    sheets = []
    try:
        for ws in wb.worksheets:
            rows = []
            for row in ws.iter_rows(values_only=True):
                rows.append([cell_text(c) for c in row])
                if len(rows) > MAX_ROWS + HEADER_SCAN:
                    break
            sheets.append({"name": ws.title, "rows": rows})
    finally:
        wb.close()
    return sheets


def load_xls(data):
    try:
        import xlrd
    except ImportError as exc:
        raise RuntimeError(
            "Excel .xls support is not installed. Save the file as .xlsx or install xlrd."
        ) from exc
    book = xlrd.open_workbook(file_contents=data)
    sheets = []
    for ws in book.sheets():
        rows = []
        for r in range(ws.nrows):
            cells = []
            for c in range(ws.ncols):
                cell = ws.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        dt = datetime(*xlrd.xldate_as_tuple(cell.value, book.datemode))
                        cells.append(cell_text(dt))
                    except Exception:
                        cells.append(cell_text(cell.value))
                elif cell.ctype == xlrd.XL_CELL_BOOLEAN:
                    cells.append("Y" if cell.value else "N")
                elif cell.ctype == xlrd.XL_CELL_EMPTY:
                    cells.append("")
                else:
                    cells.append(cell_text(cell.value))
            rows.append(cells)
            if len(rows) > MAX_ROWS + HEADER_SCAN:
                break
        sheets.append({"name": ws.name, "rows": rows})
    return sheets


def load_sheets(data, filename="", mime_type=""):
    name = (filename or "").lower()
    mime = (mime_type or "").lower()
    if data[:2] == b"PK" or name.endswith(".xlsx") or "spreadsheetml" in mime:
        return load_xlsx(data), "excel"
    if data[:8].startswith(XLS_MAGIC) or (name.endswith(".xls") and not name.endswith(".xlsx")):
        return load_xls(data), "excel-xls"
    raise RuntimeError("Upload an Excel workbook (.xlsx or .xls).")


def pick_sheet(candidates, kind, requested=None):
    if requested:
        for item in candidates:
            if item["name"] == requested:
                return item
        raise RuntimeError(f"Worksheet “{requested}” was not found in the workbook.")
    if not candidates:
        return None
    ranked = sorted(candidates, key=lambda s: s["score"], reverse=True)
    return ranked[0]


def extract_workbook(data: bytes, filename: str = "", mime_type: str = "",
                     kind: str = "material_service", sheet_name: str = None):
    warnings = []
    kind = (kind or "material_service").strip() or "material_service"
    try:
        sheets, method = load_sheets(data, filename, mime_type)
    except RuntimeError as exc:
        return {
            "method": "failed",
            "page_count": 0,
            "kind": kind,
            "fields": empty_order_fields(),
            "materials": [],
            "tables": [],
            "warnings": [str(exc)],
            "pages": [],
            "sheets": [],
            "sheet": "",
            "grid": {"headers": [], "rows": [], "header_row": 1, "mapping": {}},
            "sheet_grids": {},
        }
    except Exception as exc:
        return {
            "method": "failed",
            "page_count": 0,
            "kind": kind,
            "fields": empty_order_fields(),
            "materials": [],
            "tables": [],
            "warnings": [f"Could not read the Excel file: {exc}"],
            "pages": [],
            "sheets": [],
            "sheet": "",
            "grid": {"headers": [], "rows": [], "header_row": 1, "mapping": {}},
            "sheet_grids": {},
        }

    candidates = []
    for idx, sheet in enumerate(sheets):
        items, meta = parse_sheet_rows(sheet["rows"], table_index=idx, sheet_name=sheet["name"])
        mapping = (meta or {}).get("mapping") or {}
        grid = grid_from_sheet(sheet["rows"], meta)
        candidates.append({
            "name": sheet["name"],
            "index": idx,
            "rows": len(items),
            "columns": list(mapping.values()) if mapping else [],
            "items": items,
            "meta": meta,
            "grid": grid,
            "score": score_sheet(sheet["name"], mapping, len(items), kind),
        })

    sheet_list = [{"name": s["name"], "rows": s["rows"], "columns": s["columns"]} for s in candidates]
    try:
        chosen = pick_sheet(candidates, kind, requested=sheet_name)
    except RuntimeError as exc:
        return {
            "method": "failed",
            "page_count": len(sheets),
            "kind": kind,
            "fields": empty_order_fields(),
            "materials": [],
            "tables": [],
            "warnings": [str(exc)],
            "pages": [],
            "sheets": sheet_list,
            "sheet": "",
            "grid": {"headers": [], "rows": [], "header_row": 1, "mapping": {}},
            "sheet_grids": {s["name"]: s["grid"] for s in candidates},
        }

    materials = []
    table_meta = []
    if chosen:
        materials = list(chosen["items"])
        if chosen["meta"]:
            table_meta.append(chosen["meta"])
        others = [s for s in candidates if s["name"] != chosen["name"] and s["rows"]]
        if others and not sheet_name:
            names = ", ".join(s["name"] for s in others[:4])
            warnings.append(f"Using worksheet “{chosen['name']}”. Other sheets with rows: {names}.")

    materials = apply_extract_kind(materials, kind, warnings)
    if kind != "material_description" and not materials:
        warnings.append("No material or service table could be identified. Check the header row or pick another worksheet.")
    if kind == "material_description" and not materials:
        warnings.append("No material descriptions could be identified. Check the header row or pick another worksheet.")

    empty_grid = {"headers": [], "rows": [], "header_row": 1, "mapping": {}}
    return {
        "method": method,
        "page_count": len(sheets),
        "kind": kind,
        "fields": empty_order_fields(),
        "materials": materials,
        "tables": table_meta,
        "warnings": warnings,
        "pages": [],
        "sheets": sheet_list,
        "sheet": chosen["name"] if chosen else "",
        "grid": chosen["grid"] if chosen else empty_grid,
        "sheet_grids": {s["name"]: s["grid"] for s in candidates},
    }
