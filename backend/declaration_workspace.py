"""Declaration workspace helpers: persisted overrides for the Supervisor Declaration.

Order-derived fields (Memo No./Date, P.O. No./Date, recipient division/office and
engaged-against contractor) are always auto-fetched from the work order.  The
supervisor's own details, optional recipient/reference overrides and optional
custom declaration wording (salutation, body, closing line) are stored as a
JSON ``Setting`` per order, mirroring the SMB / Abstract workspaces.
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
CONTENT_FIELDS = ("salutation", "declaration_body", "closing_line")
BASE_FIELDS = ORDER_FIELDS + SUPERVISOR_FIELDS
ALL_FIELDS = BASE_FIELDS + CONTENT_FIELDS

DEFAULT_SALUTATION = "Dear Sir,"
DEFAULT_CLOSING = "This is for your kind information and taking necessary action, please."
DASH = "\u2013"
DECLARATION_BODY_TEMPLATE = (
    "I, {supervisor_name}, engaged against {engaged_against} "
    "(holding supervisor licence S.C.C. No. {scc_no} Valid Up To {licence_valid}), "
    "hereby declare that the work as per the above-mentioned P.O. No. {po_no} "
    "under {recipient_division} has been executed under my direct supervision "
    "in accordance with W.B.S.E.D.C.L. norms and completed as per I.E. rules."
)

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


def _text(value):
    if value is None:
        return ""
    return str(value).replace("\r\n", "\n").replace("\r", "\n")


def default_content(effective):
    """Compute the auto-generated declaration wording from the effective fields."""
    effective = effective or {}

    def pick(key):
        value = _s(effective.get(key))
        if value:
            return value
        fallback = FIELD_DEFAULTS.get(key, "")
        return fallback or DASH

    body = DECLARATION_BODY_TEMPLATE.format(
        supervisor_name=pick("supervisor_name"),
        engaged_against=pick("engaged_against"),
        scc_no=pick("scc_no"),
        licence_valid=pick("licence_valid"),
        po_no=pick("po_no"),
        recipient_division=pick("recipient_division"),
    )
    return {
        "salutation": DEFAULT_SALUTATION,
        "declaration_body": body,
        "closing_line": DEFAULT_CLOSING,
    }


def normalize_overrides(raw):
    out = {}
    if not isinstance(raw, dict):
        return out
    for key in ALL_FIELDS:
        if key not in raw:
            continue
        if key in CONTENT_FIELDS:
            out[key] = _text(raw.get(key))
        else:
            out[key] = _s(raw.get(key))
    return out


def _effective_base(auto, overrides):
    auto = auto or {}
    overrides = overrides or {}
    effective = {}
    for key in BASE_FIELDS:
        auto_val = _s(auto.get(key))
        over_val = _s(overrides.get(key))
        effective[key] = over_val or auto_val or FIELD_DEFAULTS.get(key, "")
    return effective


def build_overrides_from_body(body, auto, existing=None):
    body = body or {}
    existing = normalize_overrides(existing or {})
    if body.get("reset_all"):
        return {}

    auto = auto or {}
    out = dict(existing)
    for key in BASE_FIELDS:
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

    defaults = default_content(_effective_base(auto, out))
    for key in CONTENT_FIELDS:
        if key not in body:
            continue
        value = _text(body.get(key))
        if value == defaults[key]:
            out.pop(key, None)
        else:
            out[key] = value

    return {k: v for k, v in out.items() if k in ALL_FIELDS}


def apply_overrides(auto, overrides):
    auto = auto or {}
    overrides = normalize_overrides(overrides or {})
    effective = _effective_base(auto, overrides)
    defaults = default_content(effective)
    for key in CONTENT_FIELDS:
        if key in overrides:
            effective[key] = overrides[key]
        else:
            effective[key] = defaults[key]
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
