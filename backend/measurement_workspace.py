"""Details of Measurement workspace helpers: persisted signature overrides.

Order-derived defaults (agency from the order's contractor, WBSEDCL engineer
office from the order's Supply/CCC and division) are auto-fetched on every
request.  Only the operator's changed signature fields and the optional middle
signature block toggle are stored as a sparse JSON ``Setting`` per order,
mirroring the other bill workspaces.
"""

from __future__ import annotations

import json

SETTING_PREFIX = "measurement_ws_"

DEFAULT_LEFT_CAPTION = "(Signature of Agency accepting Measurement)"
DEFAULT_LEFT_ORG = "M/S I. S. ENTERPRISE"
DEFAULT_RIGHT_CAPTION = "(Signature of Engineer undertaking Measurement)"
DEFAULT_RIGHT_DESIGNATION = "A.E. & S.M."
DEFAULT_RIGHT_ORG = "W.B.S.E.D.C.L."
DEFAULT_MIDDLE_CAPTION = "(Signature of S.A.E. / Divisional Manager)"
DEFAULT_MIDDLE_DESIGNATION = "S.A.E. / Divisional Manager"
DEFAULT_MIDDLE_ORG = "W.B.S.E.D.C.L."
BLOCK_IDS = ("left", "right", "middle")
TEXT_FIELDS = ("caption", "org", "name", "designation", "office")
BOOL_FIELDS = ("date_line",)


def _s(value):
    return "" if value is None else str(value).strip()


def _norm_field(field, value):
    if field in BOOL_FIELDS:
        return bool(value)
    return _s(value)


def _norm_block(raw, base=None):
    raw = raw if isinstance(raw, dict) else {}
    base = base if isinstance(base, dict) else {}
    out = {}
    for key in TEXT_FIELDS + BOOL_FIELDS:
        value = raw[key] if key in raw else base.get(key, False if key in BOOL_FIELDS else "")
        out[key] = _norm_field(key, value)
    return out


def normalize_document(doc, base=None):
    doc = doc if isinstance(doc, dict) else {}
    base = base if isinstance(base, dict) else {}
    show = bool(doc.get("show_middle")) if "show_middle" in doc else bool(base.get("show_middle"))
    base_sigs = base.get("signatures") if isinstance(base.get("signatures"), dict) else {}
    doc_sigs = doc.get("signatures") if isinstance(doc.get("signatures"), dict) else {}
    signatures = {}
    for bid in BLOCK_IDS:
        signatures[bid] = _norm_block(doc_sigs.get(bid), base_sigs.get(bid))
    return {"show_middle": show, "signatures": signatures}


def apply_overrides(auto, overrides):
    auto_doc = normalize_document(auto)
    overrides = overrides if isinstance(overrides, dict) else {}
    if not overrides:
        return auto_doc
    return normalize_document(overrides, auto_doc)


def build_overrides_from_body(body, auto, existing=None):
    """Store only fields that differ from the order-derived defaults."""
    body = body if isinstance(body, dict) else {}
    if body.get("reset_all"):
        return {}
    auto_doc = normalize_document(auto)
    effective = normalize_document(body, auto_doc)
    out = {}
    if effective["show_middle"] != auto_doc["show_middle"]:
        out["show_middle"] = effective["show_middle"]
    sig_overrides = {}
    for bid in BLOCK_IDS:
        auto_block = auto_doc["signatures"][bid]
        eff_block = effective["signatures"][bid]
        diff = {}
        for field in TEXT_FIELDS + BOOL_FIELDS:
            if eff_block.get(field) != auto_block.get(field):
                diff[field] = eff_block[field]
        if diff:
            sig_overrides[bid] = diff
    if sig_overrides:
        out["signatures"] = sig_overrides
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
