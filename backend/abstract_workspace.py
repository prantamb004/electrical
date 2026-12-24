"""Abstract workspace helpers: persisted signature-block overrides for the bill Abstract.

The default Abstract signature block is derived from the work order itself
(``smb_right_designation`` / office of the order's CCC site).  Only the
operator's custom layout — caption text, edited signature blocks, extra
signature blocks and deleted blocks — is stored as a JSON ``Setting`` per
order, matching the SMB workspace pattern so there is a single source of truth.
"""

from __future__ import annotations

import copy
import json

SETTING_PREFIX = "abstract_ws_"

CAPTION_DEFAULT = "(Signature of the bill certifying authority)"
DESIGNATION_DEFAULT = "A.E. & S.M."
BASE_SIG_ID = "right"
SIG_FIELDS = ("caption", "designation", "office")


def _s(value):
    return "" if value is None else str(value).strip()


def clean_office(text):
    """Normalise an office line: single line, no duplicated WBSEDCL token."""
    raw = str(text or "").replace("W.B.S.E.D.C.L.", "WBSEDCL").replace("W.B.S.E.D.C.L", "WBSEDCL")
    tokens = " ".join(raw.split()).split(" ")
    out = []
    seen_org = False
    for tok in tokens:
        if not tok:
            continue
        if tok.upper() == "WBSEDCL":
            if seen_org:
                continue
            seen_org = True
        out.append(tok)
    return " ".join(out).strip()


def base_state(designation, office, caption=CAPTION_DEFAULT):
    design = _s(designation) or DESIGNATION_DEFAULT
    office_line = clean_office(office)
    cap = _s(caption) or CAPTION_DEFAULT
    return {
        "caption": cap,
        "signatures": [
            {"id": BASE_SIG_ID, "caption": cap, "designation": design, "office": office_line},
        ],
    }


def apply_overrides(base, overrides):
    """Return a copy of the default state with saved Abstract overrides applied."""
    out = copy.deepcopy(base or {})
    overrides = overrides or {}

    signatures = [dict(s) for s in (out.get("signatures") or [])]
    sig_overrides = overrides.get("signature_overrides") or {}
    for sig in signatures:
        edit = sig_overrides.get(str(sig.get("id")))
        if not edit:
            continue
        if "caption" in edit:
            sig["caption"] = _s(edit.get("caption")) or CAPTION_DEFAULT
        if "designation" in edit:
            sig["designation"] = _s(edit.get("designation"))
        if "office" in edit:
            sig["office"] = clean_office(edit.get("office"))

    removed = set(str(x) for x in (overrides.get("removed_signatures") or []))
    if removed:
        signatures = [s for s in signatures if str(s.get("id")) not in removed]
    for raw in overrides.get("custom_signatures") or []:
        custom = {
            "id": str(raw.get("id") or ""),
            "caption": _s(raw.get("caption")),
            "designation": _s(raw.get("designation")),
            "office": clean_office(raw.get("office")),
            "custom": True,
        }
        if custom["id"]:
            signatures.append(custom)
    order = [str(x) for x in (overrides.get("signature_order") or [])]
    if order:
        by_id = {str(s.get("id")): s for s in signatures}
        placed = {rid for rid in order if rid in by_id}
        ordered = [by_id[rid] for rid in order if rid in by_id]
        ordered.extend(s for s in signatures if str(s.get("id")) not in placed)
        signatures = ordered
    out["signatures"] = signatures

    caption = _s(overrides.get("caption"))
    if caption:
        out["caption"] = caption
    return out


def build_overrides_from_body(body, base, existing=None):
    """Compute the persisted override document from a full Abstract editor PUT body."""
    body = body or {}
    existing = existing or {}
    if body.get("reset_all"):
        return {}

    base = base or {}
    base_sigs = {str(s.get("id")): s for s in (base.get("signatures") or [])}
    base_cap = _s(base.get("caption")) or CAPTION_DEFAULT
    body_caption = _s(body.get("caption")) if "caption" in body else None
    out = {}

    if "signatures" in body:
        sig_overrides = {}
        removed = []
        custom = []
        order = []
        seen = set()
        for raw in body.get("signatures") or []:
            if not isinstance(raw, dict):
                continue
            sid = _s(raw.get("id"))
            if not sid or sid in seen:
                continue
            seen.add(sid)
            order.append(sid)
            caption = _s(raw.get("caption"))
            if sid == BASE_SIG_ID:
                caption = caption or body_caption or base_cap
                if body_caption:
                    caption = body_caption
            designation = _s(raw.get("designation"))
            office = clean_office(raw.get("office"))
            if sid in base_sigs:
                base_sig = base_sigs[sid]
                diff = {}
                if caption != (_s(base_sig.get("caption")) or base_cap):
                    diff["caption"] = caption
                if designation != _s(base_sig.get("designation")):
                    diff["designation"] = designation
                if office != _s(base_sig.get("office")):
                    diff["office"] = office
                if diff:
                    sig_overrides[sid] = diff
            else:
                custom.append({
                    "id": sid,
                    "caption": caption,
                    "designation": designation,
                    "office": office,
                })
        for sid in base_sigs:
            if sid not in seen:
                removed.append(sid)
        default_order = [sid for sid in base_sigs if sid not in removed] + [s["id"] for s in custom]
        if sig_overrides:
            out["signature_overrides"] = sig_overrides
        if removed:
            out["removed_signatures"] = removed
        if custom:
            out["custom_signatures"] = custom
        if order and order != default_order:
            out["signature_order"] = order
    else:
        for key in ("signature_overrides", "removed_signatures", "custom_signatures", "signature_order"):
            if existing.get(key):
                out[key] = existing[key]
        if body_caption and body_caption != base_cap:
            sig_over = dict(out.get("signature_overrides") or {})
            base_sig = base_sigs.get(BASE_SIG_ID) or {}
            entry = dict(sig_over.get(BASE_SIG_ID) or {})
            if body_caption == (_s(base_sig.get("caption")) or base_cap):
                entry.pop("caption", None)
            else:
                entry["caption"] = body_caption
            if entry:
                sig_over[BASE_SIG_ID] = entry
            else:
                sig_over.pop(BASE_SIG_ID, None)
            if sig_over:
                out["signature_overrides"] = sig_over
            else:
                out.pop("signature_overrides", None)

    if body_caption:
        out["caption"] = body_caption
    elif out.get("caption"):
        out.pop("caption", None)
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
