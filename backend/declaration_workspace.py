"""Declaration workspace helpers: persisted overrides for the Supervisor Declaration.

Order-derived fields (Memo No./Date, P.O. No./Date, recipient division/office and
engaged-against contractor) are always auto-fetched from the work order.  Only the
supervisor's own details and optional recipient/reference overrides are stored as
a JSON ``Setting`` per order, mirroring the SMB / Abstract workspaces.
"""

from __future__ import annotations

import json

SETTING_PREFIX = "declaration_ws_"

ORDER_FIELDS = (
    "recipient_designation",
    "recipient_division",
    "recipient_location",
    "memo_no",
    "memo_date",
    "po_no",
    "po_date",
    "engaged_against",
)
SUPERVISOR_FIELDS = ("supervisor_name", "scc_no", "address", "licence_valid")
ALL_FIELDS = ORDER_FIELDS + SUPERVISOR_FIELDS

FIELD_DEFAULTS = {
    "recipient_designation": "The Divisional Manager",
    "engaged_against": "I. S. Enterprise",
    "supervisor_name": "",
    "scc_no": "",
    "address": "",
    "licence_valid": "",
}


def _s(value):
    return "" if value is None else str(value).strip()


def normalize_overrides(raw):
    out = {}
    if not isinstance(raw, dict):
        return out
    for key in ALL_FIELDS:
        if key in raw:
            out[key] = _s(raw.get(key))
    return out


def build_overrides_from_body(body, auto, existing=None):
    body = body or {}
    existing = normalize_overrides(existing or {})
    if body.get("reset_all"):
        return {}

    auto = auto or {}
    out = dict(existing)
    for key in ALL_FIELDS:
        if key not in body:
            continue
        value = _s(body.get(key))
        if key in SUPERVISOR_FIELDS:
            out[key] = value
        else:
            # Order-derived fields only store a real override that differs from auto.
            if value and value != _s(auto.get(key)):
                out[key] = value
            else:
                out.pop(key, None)
    return {k: v for k, v in out.items() if k in ALL_FIELDS}


def apply_overrides(auto, overrides):
    auto = auto or {}
    overrides = normalize_overrides(overrides or {})
    effective = {}
    for key in ALL_FIELDS:
        auto_val = _s(auto.get(key))
        over_val = _s(overrides.get(key))
        effective[key] = over_val or auto_val or FIELD_DEFAULTS.get(key, "")
    return effective


def load_overrides(Setting, order_id):
    row = Setting.query.filter_by(key=f"{SETTING_PREFIX}{order_id}").first()
    if not row or not row.value:
        return {}
    try:
        data = json.loads(row.value)
    except (TypeError, ValueError):
        return {}
    return normalize_overrides(data) if isinstance(data, dict) else {}


def save_overrides(session, Setting, order_id, overrides):
    key = f"{SETTING_PREFIX}{order_id}"
    row = session.query(Setting).filter_by(key=key).first()
    text = json.dumps(normalize_overrides(overrides), ensure_ascii=False)
    if row is None:
        row = Setting(key=key, value=text)
        session.add(row)
    else:
        row.value = text
    session.commit()
    return overrides or {}
