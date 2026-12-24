"""Certificate workspace helpers: persisted overrides for the Completion Certificate.

Order-derived content (completion date, SIRN receipts, SRN returns, office line)
is auto-fetched from the work order.  Operator edits — header labels, clause
texts, added/removed clauses, SIRN/SRN rows and signature blocks — are stored
as a JSON ``Setting`` per order, mirroring the SMB / Abstract / Declaration
workspaces.
"""

from __future__ import annotations

import json

SETTING_PREFIX = "certificate_ws_"

DEFAULT_EYEBROW = "WBSEDCL \u00b7 WORK COMPLETION & BILLING CERTIFICATE"
DEFAULT_TITLE = "CERTIFICATE"
DEFAULT_BADGE_LABEL = "OFFICE / CCC"
DEFAULT_SUBHEAD = "Certified that"
DEFAULT_LEFT_CAPTION = "(Signature of the bill certifying authority)"
DEFAULT_RIGHT_CAPTION = "(Signature of the Controlling Officer)"

SCALAR_FIELDS = (
    "eyebrow",
    "title",
    "badge_label",
    "badge_value",
    "subhead",
    "completion_date",
)
CLAUSE_KINDS = ("text", "completion", "sirn", "srn")


def _s(value):
    return "" if value is None else str(value).strip()


def _norm_clauses(items):
    out = []
    for raw in items or []:
        if not isinstance(raw, dict):
            continue
        cid = _s(raw.get("id"))
        kind = _s(raw.get("kind")) or "text"
        if kind not in CLAUSE_KINDS:
            kind = "text"
        out.append({"id": cid, "kind": kind, "text": _s(raw.get("text"))})
    return out


def _norm_notes(items):
    out = []
    for raw in items or []:
        if not isinstance(raw, dict):
            continue
        out.append({
            "number": _s(raw.get("number")),
            "date": _s(raw.get("date")),
        })
    return out


def _norm_signatures(items):
    out = []
    for raw in items or []:
        if not isinstance(raw, dict):
            continue
        sid = _s(raw.get("id"))
        if not sid:
            continue
        out.append({
            "id": sid,
            "caption": _s(raw.get("caption")),
            "designation": _s(raw.get("designation")),
            "office": " ".join(_s(raw.get("office")).split()),
        })
    return out


def normalize_document(doc):
    doc = doc if isinstance(doc, dict) else {}
    out = {}
    for key in SCALAR_FIELDS:
        out[key] = _s(doc.get(key))
    out["clauses"] = _norm_clauses(doc.get("clauses"))
    out["sins"] = _norm_notes(doc.get("sins"))
    out["srns"] = _norm_notes(doc.get("srns"))
    out["signatures"] = _norm_signatures(doc.get("signatures"))
    return out


def apply_overrides(auto, overrides):
    auto_doc = normalize_document(auto)
    overrides = overrides if isinstance(overrides, dict) else {}
    out = dict(auto_doc)
    for key in SCALAR_FIELDS:
        if key in overrides:
            out[key] = _s(overrides.get(key))
    if "clauses" in overrides:
        out["clauses"] = _norm_clauses(overrides.get("clauses"))
    if "sins" in overrides:
        out["sins"] = _norm_notes(overrides.get("sins"))
    if "srns" in overrides:
        out["srns"] = _norm_notes(overrides.get("srns"))
    if "signatures" in overrides:
        out["signatures"] = _norm_signatures(overrides.get("signatures"))
    return out


def build_overrides_from_body(body, auto, existing=None):
    body = body if isinstance(body, dict) else {}
    if body.get("reset_all"):
        return {}
    auto_doc = normalize_document(auto)
    existing = existing if isinstance(existing, dict) else {}
    out = dict(existing)

    for key in SCALAR_FIELDS:
        if key not in body:
            continue
        value = _s(body.get(key))
        if value == auto_doc.get(key):
            out.pop(key, None)
        else:
            out[key] = value

    if "clauses" in body:
        clauses = _norm_clauses(body.get("clauses"))
        if clauses == auto_doc.get("clauses"):
            out.pop("clauses", None)
        else:
            out["clauses"] = clauses

    for key, norm in (("sins", _norm_notes), ("srns", _norm_notes), ("signatures", _norm_signatures)):
        if key not in body:
            continue
        items = norm(body.get(key))
        if items == auto_doc.get(key):
            out.pop(key, None)
        else:
            out[key] = items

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
