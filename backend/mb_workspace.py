"""MB Bill Excel workspace helpers: payload enrichment, saved overrides, recompute.

The workspace lets a user review and edit the auto-filled Excel form fields
before saving.  Only user edits are persisted (as a JSON ``Setting`` per order)
so the form always re-derives from the order unless the user has overridden a
field.  Manual edits to item quantities/rates and GST percentages recompute
the grand total, tax lines, total bill value and amount in words.
"""

from __future__ import annotations

import json
from datetime import date, datetime

from reports import amount_in_words_inr

SETTING_PREFIX = "mb_bill_ws_"
GST_RATE = 0.18

# Field metadata used by the review badge: key -> (label, source hint)
AUTO_FIELD_SOURCES = {
    "invoice_no": "Order invoice / next tax invoice number",
    "invoice_date": "Bill date",
    "po_number": "Order PO number",
    "vendor_code": "Company client vendor code",
    "division": "Work order division",
    "sub_division": "Work order sub-division / supply",
    "contractor_name": "Work order contractor name",
    "name_of_work": "Invoice subject / order description",
    "bill_serial": "Serial number of this bill",
    "memo_line": "Memo / agreement reference line",
    "commencement_date": "Order commencement date",
    "completion_date": "Order completion date",
    "voucher_no": "Cash book voucher number",
    "voucher_date": "Cash book voucher date",
    "purpose_of_supply": "Purpose of supply",
    "remarks": "Order remarks",
}

GST_PERCENTS = (0.0, 5.0, 12.0, 18.0, 28.0)


def _num(value, default=None):
    if value in (None, ""):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _round2(value):
    return round(float(value or 0) + 1e-9, 2)


def normalize_items(items):
    result = []
    for idx, raw in enumerate(items or [], start=1):
        item = dict(raw or {})
        qty = _num(item.get("quantity"))
        rate = _num(item.get("rate"))
        amount = item.get("amount")
        if qty is not None and rate is not None:
            amount = _round2(qty * rate)
        else:
            amount = _num(amount, 0.0)
            if amount is not None:
                amount = _round2(amount)
        result.append({
            "sl_no": str(item.get("sl_no") or idx),
            "gl_code": str(item.get("gl_code") or ""),
            "unit": str(item.get("unit") or "").strip(),
            "quantity": qty,
            "description": str(item.get("description") or "").strip(),
            "rate": rate,
            "amount": amount,
            "since_previous": item.get("since_previous"),
            "remarks": str(item.get("remarks") or "").strip(),
        })
    return result


def recompute(payload):
    """Recompute totals/words from item rows and GST percentages in place."""
    items = normalize_items(payload.get("items"))
    payload["items"] = items
    work_total = _round2(sum((it.get("amount") or 0) for it in items))
    cgst_percent = _num(payload.get("cgst_percent"))
    sgst_percent = _num(payload.get("sgst_percent"))
    if cgst_percent is None:
        existing = _num(payload.get("cgst_amount"))
        if existing not in (None, 0) and work_total:
            cgst_percent = round(existing / work_total * 100.0, 4)
        else:
            cgst_percent = 0.0
    if sgst_percent is None:
        existing = _num(payload.get("sgst_amount"))
        if existing not in (None, 0) and work_total:
            sgst_percent = round(existing / work_total * 100.0, 4)
        else:
            sgst_percent = 0.0
    cgst_amount = _round2(work_total * cgst_percent / 100.0) if cgst_percent else 0.0
    sgst_amount = _round2(work_total * sgst_percent / 100.0) if sgst_percent else 0.0
    igst_percent = _num(payload.get("igst_percent"), 0.0) or 0.0
    igst_amount = _round2(work_total * igst_percent / 100.0) if igst_percent else 0.0
    bill_total = _round2(work_total + cgst_amount + sgst_amount + igst_amount)
    payload.update({
        "work_total": work_total,
        "cgst_percent": cgst_percent,
        "sgst_percent": sgst_percent,
        "cgst_amount": cgst_amount if cgst_amount or cgst_percent else None,
        "sgst_amount": sgst_amount if sgst_amount or sgst_percent else None,
        "igst_percent": igst_percent,
        "igst_amount": igst_amount or None,
        "bill_total": bill_total,
        "amount_in_words": amount_in_words_inr(bill_total),
    })
    return payload


def _clean_override_value(value):
    if value is None:
        return None
    if isinstance(value, str):
        return value.strip()
    return value


def apply_overrides(payload, overrides):
    """Merge saved/manual overrides onto an auto-fetched payload."""
    overrides = overrides or {}
    fields = overrides.get("fields") or {}
    for key in AUTO_FIELD_SOURCES:
        if key in fields:
            value = _clean_override_value(fields[key])
            if value not in (None, ""):
                payload[key] = value
    if "items" in overrides and overrides["items"]:
        base_items = payload.get("items") or []
        edited = []
        for idx, raw in enumerate(overrides["items"]):
            row = dict(base_items[idx]) if idx < len(base_items) else {}
            for key in ("unit", "quantity", "description", "rate", "amount", "remarks", "sl_no"):
                if key in raw:
                    row[key] = raw[key]
            edited.append(row)
        # Any base rows beyond the override list are kept unchanged.
        if len(overrides["items"]) < len(base_items):
            edited.extend(base_items[len(overrides["items"]):])
        payload["items"] = edited
    for key in ("cgst_percent", "sgst_percent", "igst_percent"):
        if key in overrides and overrides[key] not in (None, ""):
            payload[key] = _num(overrides[key], payload.get(key))
    if "cell_overrides" in overrides and isinstance(overrides["cell_overrides"], dict):
        payload["cell_overrides"] = overrides["cell_overrides"]
    return recompute(payload)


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


def _dot_date(value):
    if value in (None, ""):
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%d.%m.%Y")
    return str(value)


def resolve_header_fields(order, payload, helpers):
    """Fill derived/fallback header fields that require app helpers."""
    resolved = dict(payload)
    today = date.today()
    if not resolved.get("invoice_no"):
        try:
            number, _, _, _ = helpers["preview_invoice_number"](today)
            resolved["invoice_no"] = number
        except Exception:  # noqa: BLE001
            resolved["invoice_no"] = ""
    if not resolved.get("invoice_date"):
        resolved["invoice_date"] = today.strftime("%d.%m.%Y")
    resolved["invoice_date_iso"] = today.isoformat()
    # Sub-division defaults to the supply/site unit name.
    if not resolved.get("sub_division"):
        site = ""
        for unit in (order.supply, order.substation):
            if unit and getattr(unit, "name", ""):
                site = unit.name.strip()
                break
        if not site:
            site = (order.division.name if order.division else "") or ""
        resolved["sub_division"] = site
    # Memo / agreement line shown under Reference to agreement No.
    memo_no = (order.memo_number or order.reference_number or order.loi_number or "").strip()
    memo_dt = _dot_date(order.memo_date or order.loi_date)
    resolved["memo_number"] = memo_no
    resolved["memo_date_text"] = memo_dt
    if not resolved.get("memo_line"):
        resolved["memo_line"] = (
            f"Memo No- {memo_no}" + (f"         Dt- {memo_dt}" if memo_dt else "")
            if memo_no else ""
        )
    # Invoice/bill serial: prefer issued invoice number; otherwise keep
    # existing bill serial, else "1st and Final Bill" style slot.
    resolved["purpose_of_supply"] = resolved.get("purpose_of_supply") or ""
    resolved["voucher_no"] = resolved.get("voucher_no") or ""
    resolved["voucher_date"] = resolved.get("voucher_date") or ""
    resolved["order_number"] = order.order_number or ""
    resolved["order_date"] = order.order_date.isoformat() if order.order_date else ""
    resolved["po_date"] = _dot_date(order.po_date)
    return resolved


def blank_fields(payload):
    """List header keys still empty that an operator may want to review."""
    keys = ("sub_division", "voucher_no", "voucher_date", "invoice_no", "invoice_date", "bill_serial")
    return [k for k in keys if not str(payload.get(k) or "").strip()]


def normalize_overrides(overrides, auto):
    """Keep only the keys that constitute real user overrides."""
    overrides = dict(overrides or {})
    for key in ("items", "cell_overrides", "fields", "cgst_percent", "sgst_percent", "igst_percent"):
        if key not in overrides:
            continue
        value = overrides[key]
        if value in (None, "", {}, []):
            overrides.pop(key, None)
    fields = overrides.get("fields")
    if isinstance(fields, dict):
        cleaned = {}
        for key, value in fields.items():
            if key not in AUTO_FIELD_SOURCES:
                continue
            if value in (None, ""):
                continue
            if str(value).strip() == str(auto.get(key) or "").strip():
                continue
            cleaned[key] = value
        if cleaned:
            overrides["fields"] = cleaned
        else:
            overrides.pop("fields", None)
    return overrides


def build_overrides_from_body(o, body, Setting, helpers, payload_builder):
    """Build the persisted override document from a PUT/export request body.

    The body carries the currently displayed ``fields``, ``items``, GST
    percents and optional ``reset_fields`` / ``reset_items`` flags.  Values
    matching the auto-fetched payload are dropped so the form keeps tracking
    the order until the operator actually changes something.
    """
    body = body or {}
    base = payload_builder(o)
    auto = resolve_header_fields(o, recompute(dict(base)), helpers)
    existing = load_overrides(Setting, o.id)
    reset_fields = set(body.get("reset_fields") or [])
    reset_items = bool(body.get("reset_items"))
    reset_all = bool(body.get("reset_all"))

    if reset_all:
        return {}

    fields = {}
    if not reset_all:
        # Start from previously saved field overrides, minus reset requests.
        for key, value in (existing.get("fields") or {}).items():
            if key not in reset_fields:
                fields[key] = value
        incoming_fields = body.get("fields")
        if isinstance(incoming_fields, dict):
            for key, value in incoming_fields.items():
                if key not in AUTO_FIELD_SOURCES:
                    continue
                if key in reset_fields:
                    continue
                if value in (None, ""):
                    fields.pop(key, None)
                    continue
                if str(value).strip() == str(auto.get(key) or "").strip():
                    fields.pop(key, None)
                    continue
                fields[key] = value
    out = {}
    if fields:
        out["fields"] = fields

    # Items
    incoming_items = body.get("items")
    if reset_items:
        saved_items = None
    elif isinstance(incoming_items, list):
        auto_items = base.get("items") or []
        edited = []
        changed = False
        for idx, raw in enumerate(incoming_items):
            raw = raw or {}
            auto_row = auto_items[idx] if idx < len(auto_items) else {}
            row = {}
            for key in ("unit", "quantity", "description", "rate", "amount", "remarks", "sl_no"):
                if key in raw:
                    row[key] = raw[key]
                    auto_val = auto_row.get(key)
                    if key in ("quantity", "rate", "amount"):
                        try:
                            if auto_val not in (None, "") and abs(float(raw[key]) - float(auto_val)) > 1e-9:
                                changed = True
                        except (TypeError, ValueError):
                            changed = True
                    elif str(raw[key] or "").strip() != str(auto_val or "").strip():
                        changed = True
            edited.append(row)
        # Preserve any auto-fetched item rows the request did not mention so a
        # partial update never drops lines.
        for extra_row in auto_items[len(incoming_items):]:
            edited.append(dict(extra_row))
            changed = True
        if changed:
            saved_items = edited
        else:
            saved_items = None
    else:
        saved_items = existing.get("items")
    if saved_items:
        out["items"] = saved_items

    for key in ("cgst_percent", "sgst_percent", "igst_percent"):
        incoming = body.get(key)
        auto_val = auto.get(key)
        if incoming in (None, ""):
            if existing.get(key) is not None and not reset_all:
                out[key] = existing[key]
            continue
        try:
            same = auto_val not in (None, "") and abs(float(incoming) - float(auto_val)) < 1e-6
        except (TypeError, ValueError):
            same = False
        if not same:
            out[key] = incoming
    if isinstance(body.get("cell_overrides"), dict) and body["cell_overrides"]:
        out["cell_overrides"] = body["cell_overrides"]
    elif isinstance(existing.get("cell_overrides"), dict) and existing["cell_overrides"]:
        out["cell_overrides"] = existing["cell_overrides"]
    return out
