"""MCS workspace helpers: persisted review overrides for the Material Consumption Statement.

The official MCS is derived from order materials, store receipts and store returns.
This module stores only user edits (as a JSON ``Setting`` per order) so the form keeps
tracking the order data unless an operator deliberately overrides a field or a cell.
"""

from __future__ import annotations

import copy
import json
from datetime import date, datetime

SETTING_PREFIX = "mcs_ws_"

# Header fields editable in the workspace.  key -> (label, source, multiline)
HEADER_FIELDS = [
    ("memo_number", "Memo No.", "Work order memo number", False),
    ("memo_date", "Dated", "Work order memo date", False),
    ("po_number", "PO No.", "Work order PO number", False),
    ("po_date", "PO Dated", "Work order PO date", False),
    ("project_id", "Project ID", "Work order project ID", False),
    ("order_number", "Order No.", "Work order number", False),
    ("computer_no", "Computer No.", "Order serial / computer number", False),
    ("req_no", "Req No.", "Order requisition number", False),
    ("rev_no", "REV No.", "Order revision / reservation number", False),
    ("subject", "Subject (SUB)", "Work order description", True),
]

HEADER_KEYS = [k for k, _l, _s, _m in HEADER_FIELDS]
DATE_FIELDS = {"memo_date", "po_date"}
TABLE_A_EDITABLE = ("description", "unit", "eo_qty", "sin_quantities", "total", "consumption", "balance")
TABLE_B_EDITABLE = ("description", "unit", "eo_qty", "quantities", "balance")


def _norm_str(value):
    return "" if value is None else str(value).strip()


def _num(value, default=None):
    if value in (None, ""):
        return default
    if isinstance(value, bool):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _num_equal(a, b):
    if a in (None, "") and b in (None, ""):
        return True
    if a in (None, "") or b in (None, ""):
        # Compare display forms so "Nil" / 0 stay distinct only when intended.
        return _norm_str(a) == _norm_str(b)
    na, nb = _num(a), _num(b)
    if na is not None and nb is not None:
        return abs(na - nb) < 1e-9
    return _norm_str(a) == _norm_str(b)


def _coerce_date(value):
    """Return a clean python date or None for malformed legacy values."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        dt = value.date()
    elif isinstance(value, date):
        dt = value
    else:
        text = str(value).strip()
        text = text.replace("/", "-").replace(".", "-")
        dt = None
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d-%m-%y"):
            try:
                dt = datetime.strptime(text, fmt).date()
                break
            except ValueError:
                continue
        if dt is None:
            return None
    if not (1900 <= dt.year <= 2100):
        return None
    return dt


def dot_date(value, two_digit=False):
    dt = _coerce_date(value)
    if dt is None:
        return ""
    return dt.strftime("%d.%m.%y" if two_digit else "%d.%m.%Y")


def normalize_date_input(value):
    return dot_date(value)


def _normalize_field_value(key, value):
    if key in DATE_FIELDS:
        return normalize_date_input(value)
    if key == "subject":
        return _norm_str(value)
    return _norm_str(value)


def normalize_row_a(raw, base=None):
    raw = raw or {}
    base = base or {}
    out = {}
    for key in ("description", "unit"):
        if key in raw:
            out[key] = _norm_str(raw[key])
    for key in ("eo_qty", "total", "consumption", "balance"):
        if key in raw:
            out[key] = raw[key]
    if "sin_quantities" in raw:
        values = raw.get("sin_quantities")
        if isinstance(values, dict):
            base_list = list(base.get("sin_quantities") or [])
            merged = list(base_list)
            for idx, val in values.items():
                try:
                    pos = int(idx)
                except (TypeError, ValueError):
                    continue
                if 0 <= pos < len(merged):
                    merged[pos] = val
            out["sin_quantities"] = merged
        elif isinstance(values, list):
            out["sin_quantities"] = list(values)
        else:
            out["sin_quantities"] = list(base.get("sin_quantities") or [])
    # If the frontend did not send quantities that are unchanged, keep base.
    if "sin_quantities" not in out and "sin_quantities" in base:
        out["sin_quantities"] = list(base.get("sin_quantities") or [])
    return out


def normalize_row_b(raw, base=None):
    raw = raw or {}
    base = base or {}
    out = {}
    for key in ("description", "unit"):
        if key in raw:
            out[key] = _norm_str(raw[key])
    for key in ("eo_qty", "balance"):
        if key in raw:
            out[key] = raw[key]
    if "quantities" in raw:
        values = raw.get("quantities")
        base_list = list(base.get("quantities") or [])
        if isinstance(values, dict):
            merged = list(base_list)
            for idx, val in values.items():
                try:
                    pos = int(idx)
                except (TypeError, ValueError):
                    continue
                if 0 <= pos < len(merged):
                    merged[pos] = val
            out["quantities"] = merged
        elif isinstance(values, list):
            out["quantities"] = list(values)
        else:
            out["quantities"] = base_list
    elif "quantities" in base:
        out["quantities"] = list(base.get("quantities") or [])
    return out


def _row_diff(raw, base, editable, list_key=None):
    """Return only changed editable fields of a row compared with auto."""
    changed = {}
    for key in editable:
        if key == list_key:
            continue
        if key not in raw:
            continue
        incoming = _norm_str(raw[key]) if key in ("description", "unit") else raw[key]
        auto_val = base.get(key)
        if key in ("description", "unit"):
            if incoming != _norm_str(auto_val):
                changed[key] = incoming
        elif not _num_equal(incoming, auto_val):
            changed[key] = incoming
    if list_key and list_key in raw:
        vals = raw.get(list_key) or []
        auto_vals = base.get(list_key) or []
        if isinstance(vals, list):
            if len(vals) != len(auto_vals):
                changed[list_key] = list(vals)
            else:
                diffs = {}
                for idx, (inv, av) in enumerate(zip(vals, auto_vals)):
                    if not _num_equal(inv, av):
                        diffs[str(idx)] = inv
                if diffs:
                    changed[list_key] = diffs
    return changed


def apply_overrides(payload, overrides):
    """Return a copy of the auto payload with saved edits applied."""
    out = copy.deepcopy(payload or {})
    overrides = overrides or {}
    fields = overrides.get("fields") or {}
    for key in HEADER_KEYS:
        if key in fields:
            out[key] = _normalize_field_value(key, fields[key])
    rows_by_id = overrides.get("rows") or {}
    for row in out.get("rows") or []:
        edit = rows_by_id.get(str(row.get("id")))
        if not edit:
            continue
        for key in ("description", "unit"):
            if key in edit:
                row[key] = _norm_str(edit[key])
        for key in ("eo_qty", "total", "consumption", "balance"):
            if key in edit:
                row[key] = edit[key]
        sin_edit = edit.get("sin_quantities")
        if isinstance(sin_edit, dict):
            for idx, val in sin_edit.items():
                try:
                    pos = int(idx)
                except (TypeError, ValueError):
                    continue
                if 0 <= pos < len(row.get("sin_quantities") or []):
                    row["sin_quantities"][pos] = val
        elif isinstance(sin_edit, list):
            row["sin_quantities"] = list(sin_edit)
    table_b = out.get("table_b") or {}
    b_rows_by_key = overrides.get("b_rows") or {}
    for row in table_b.get("rows") or []:
        edit = b_rows_by_key.get(str(row.get("key")))
        if not edit:
            continue
        for key in ("description", "unit"):
            if key in edit:
                row[key] = _norm_str(edit[key])
        for key in ("eo_qty", "balance"):
            if key in edit:
                row[key] = edit[key]
        qty_edit = edit.get("quantities")
        if isinstance(qty_edit, dict):
            for idx, val in qty_edit.items():
                try:
                    pos = int(idx)
                except (TypeError, ValueError):
                    continue
                if 0 <= pos < len(row.get("quantities") or []):
                    row["quantities"][pos] = val
        elif isinstance(qty_edit, list):
            row["quantities"] = list(qty_edit)
    return out


def build_overrides_from_body(body, auto, existing=None):
    """Compute the persisted override document from a workspace PUT body."""
    body = body or {}
    existing = existing or {}
    if body.get("reset_all"):
        return {}
    reset_fields = {str(k) for k in (body.get("reset_fields") or [])}

    fields = {}
    # Start from existing saved field overrides (minus explicit resets).
    for key, value in (existing.get("fields") or {}).items():
        if key in HEADER_KEYS and key not in reset_fields:
            fields[key] = value
    incoming_fields = body.get("fields")
    if isinstance(incoming_fields, dict):
        for key in HEADER_KEYS:
            if key in reset_fields:
                fields.pop(key, None)
                continue
            if key not in incoming_fields:
                continue
            value = _normalize_field_value(key, incoming_fields.get(key))
            auto_val = _normalize_field_value(key, auto.get(key))
            if value == auto_val:
                fields.pop(key, None)
            else:
                fields[key] = value

    out = {}
    if fields:
        out["fields"] = fields

    # Table A rows (accept both rows_a and rows as input key)
    rows_a_body = body.get("rows_a") if "rows_a" in body else body.get("rows")
    if isinstance(rows_a_body, dict):
        row_overrides = {}
        auto_rows = {str(r.get("id")): r for r in (auto.get("rows") or [])}
        for rid, raw in rows_a_body.items():
            base_row = auto_rows.get(str(rid))
            if not base_row:
                continue
            raw = raw or {}
            norm = normalize_row_a(raw, base_row)
            diff = _row_diff(norm, base_row, TABLE_A_EDITABLE, list_key="sin_quantities")
            if diff:
                row_overrides[str(rid)] = diff
        if row_overrides:
            out["rows"] = row_overrides
    elif existing.get("rows"):
        out["rows"] = existing["rows"]

    # Table B rows
    rows_b_body = body.get("rows_b") if "rows_b" in body else body.get("rows")
    if isinstance(rows_b_body, dict):
        b_overrides = {}
        auto_rows = {str(r.get("key")): r for r in ((auto.get("table_b") or {}).get("rows") or [])}
        for key, raw in rows_b_body.items():
            base_row = auto_rows.get(str(key))
            if not base_row:
                continue
            raw = raw or {}
            norm = normalize_row_b(raw, base_row)
            diff = _row_diff(norm, base_row, TABLE_B_EDITABLE, list_key="quantities")
            if diff:
                b_overrides[str(key)] = diff
        if b_overrides:
            out["b_rows"] = b_overrides
    elif existing.get("b_rows"):
        out["b_rows"] = existing["b_rows"]

    return out


def load_overrides(Setting, order_id):
    row = Setting.query.filter_by(key=f"{SETTING_PREFIX}{order_id}").first()
    if not row or not row.value:
        return {}
    try:
        data = json.loads(row.value)
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_overrides(session, Setting, order_id, overrides):
    key = f"{SETTING_PREFIX}{order_id}"
    row = session.query(Setting).filter_by(key=key).first()
    text = json.dumps(overrides or {}, ensure_ascii=False)
    if row is None:
        row = Setting(key=key, value=text)
        session.add(row)
    else:
        row.value = text
    session.commit()
    return overrides or {}
