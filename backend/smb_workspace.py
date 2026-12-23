"""SMB workspace helpers: persisted custom edits for the Standard Measurement Book.

The official SMB is derived from the work order, its measurement details and the
order's signatory fields.  This module stores only the operator's custom layout
overrides (title/header text, edited/default row labels & values, extra rows,
deleted rows and extra/deleted signature blocks) as a JSON ``Setting`` per order.
Measurement date / measured by and the two default signature blocks stay on the
work order itself so there is a single source of truth.
"""

from __future__ import annotations

import copy
import json

SETTING_PREFIX = "smb_ws_"

SMB_TEXT_DEFAULTS = {
    "kicker": "WBSEDCL  \u00b7  OFFICIAL MEASUREMENT RECORD",
    "title": "SMB (Standard Measurement Book)",
    "po_label": "REFERENCE PO NO.",
    "section_title": "CONTRACT DETAILS",
    "verification_title": "VERIFICATION & AUTHORIZED SIGNATURES",
}
SMB_TEXT_KEYS = tuple(SMB_TEXT_DEFAULTS.keys())
BASE_SIGNATURE_IDS = ("left", "right")


def _s(value):
    return "" if value is None else str(value).strip()


def _texts_source(body):
    if isinstance(body.get("fields"), dict):
        return body["fields"]
    return body


def apply_overrides(payload, overrides):
    """Return a copy of the auto payload with saved SMB overrides applied."""
    out = copy.deepcopy(payload or {})
    overrides = overrides or {}

    texts = overrides.get("texts") or {}
    for key in SMB_TEXT_KEYS:
        if key in texts:
            out[key] = texts[key]

    rows = [dict(r) for r in (out.get("rows") or [])]
    row_overrides = overrides.get("row_overrides") or {}
    removed_rows = set(str(x) for x in (overrides.get("removed_rows") or []))
    for row in rows:
        edit = row_overrides.get(str(row.get("id")))
        if not edit:
            continue
        for key in ("label", "value", "vendor_code"):
            if key in edit:
                row[key] = edit[key]
    if removed_rows:
        rows = [r for r in rows if str(r.get("id")) not in removed_rows]
    for raw in overrides.get("custom_rows") or []:
        custom = {
            "id": str(raw.get("id") or ""),
            "label": _s(raw.get("label")),
            "value": _s(raw.get("value")),
            "custom": True,
        }
        if custom["id"]:
            rows.append(custom)
    row_order = [str(x) for x in (overrides.get("row_order") or [])]
    if row_order:
        by_id = {str(r.get("id")): r for r in rows}
        placed = {rid for rid in row_order if rid in by_id}
        ordered = [by_id[rid] for rid in row_order if rid in by_id]
        ordered.extend(r for r in rows if str(r.get("id")) not in placed)
        rows = ordered
    out["rows"] = rows

    signatures = [dict(s) for s in (out.get("signatures") or [])]
    sig_overrides = overrides.get("signature_overrides") or {}
    for sig in signatures:
        edit = sig_overrides.get(str(sig.get("id")))
        if not edit:
            continue
        for key in ("designation", "office"):
            if key in edit:
                sig[key] = edit[key]
    removed_sigs = set(str(x) for x in (overrides.get("removed_signatures") or []))
    if removed_sigs:
        signatures = [s for s in signatures if str(s.get("id")) not in removed_sigs]
    for raw in overrides.get("custom_signatures") or []:
        custom = {
            "id": str(raw.get("id") or ""),
            "designation": _s(raw.get("designation")),
            "office": _s(raw.get("office")),
            "custom": True,
        }
        if custom["id"]:
            signatures.append(custom)
    out["signatures"] = signatures
    return out


def build_overrides_from_body(body, base, existing=None):
    """Compute the persisted override document from a full SMB editor PUT body."""
    body = body or {}
    existing = existing or {}
    if body.get("reset_all"):
        return {}

    base = base or {}
    out = {}

    # ---- document texts ----
    texts_in = _texts_source(body)
    has_texts = isinstance(body.get("fields"), dict) or any(k in body for k in SMB_TEXT_KEYS)
    if has_texts:
        texts = {}
        for key in SMB_TEXT_KEYS:
            if key not in texts_in:
                continue
            value = _s(texts_in.get(key))
            if value != _s(base.get(key)):
                texts[key] = value
        if texts:
            out["texts"] = texts
    elif existing.get("texts"):
        out["texts"] = existing["texts"]

    # ---- numbered rows ----
    if "rows" in body:
        base_rows = {str(r.get("id")): r for r in (base.get("rows") or [])}
        row_overrides = {}
        removed_rows = []
        custom_rows = []
        seen = set()
        for raw in body.get("rows") or []:
            if not isinstance(raw, dict):
                continue
            rid = _s(raw.get("id"))
            if not rid:
                continue
            seen.add(rid)
            label = _s(raw.get("label"))
            value = _s(raw.get("value"))
            if rid in base_rows:
                base_row = base_rows[rid]
                diff = {}
                if label != _s(base_row.get("label")):
                    diff["label"] = label
                if value != _s(base_row.get("value")):
                    diff["value"] = value
                if "vendor_code" in base_row or "vendor_code" in raw:
                    vc = _s(raw.get("vendor_code"))
                    if vc != _s(base_row.get("vendor_code")):
                        diff["vendor_code"] = vc
                if diff:
                    row_overrides[rid] = diff
            else:
                custom_rows.append({"id": rid, "label": label, "value": value})
        for rid in base_rows:
            if rid not in seen:
                removed_rows.append(rid)
        if row_overrides:
            out["row_overrides"] = row_overrides
        if removed_rows:
            out["removed_rows"] = removed_rows
        if custom_rows:
            out["custom_rows"] = custom_rows
        seen_order = [rid for rid in (str(x) for x in (raw.get("id") for raw in body.get("rows") or [] if isinstance(raw, dict))) if rid in seen]
        default_order = [rid for rid in base_rows if rid not in removed_rows] + [r["id"] for r in custom_rows]
        if seen_order and seen_order != default_order:
            out["row_order"] = seen_order
    else:
        for key in ("row_overrides", "removed_rows", "custom_rows", "row_order"):
            if existing.get(key):
                out[key] = existing[key]

    # ---- signature blocks ----
    if "signatures" in body:
        base_sigs = {str(s.get("id")): s for s in (base.get("signatures") or [])}
        sig_overrides = {}
        custom_sigs = []
        removed_sigs = []
        seen = set()
        for raw in body.get("signatures") or []:
            if not isinstance(raw, dict):
                continue
            sid = _s(raw.get("id"))
            if not sid:
                continue
            seen.add(sid)
            designation = _s(raw.get("designation"))
            office = _s(raw.get("office"))
            if sid in base_sigs:
                base_sig = base_sigs[sid]
                diff = {}
                if designation != _s(base_sig.get("designation")):
                    diff["designation"] = designation
                if office != _s(base_sig.get("office")):
                    diff["office"] = office
                if diff:
                    sig_overrides[sid] = diff
            else:
                custom_sigs.append({
                    "id": sid,
                    "designation": designation,
                    "office": office,
                })
        for sid in BASE_SIGNATURE_IDS:
            if sid not in seen:
                removed_sigs.append(sid)
        if sig_overrides:
            out["signature_overrides"] = sig_overrides
        if custom_sigs:
            out["custom_signatures"] = custom_sigs
        if removed_sigs:
            out["removed_signatures"] = removed_sigs
    else:
        for key in ("signature_overrides", "custom_signatures", "removed_signatures"):
            if existing.get(key):
                out[key] = existing[key]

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
