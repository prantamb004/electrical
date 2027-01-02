"""Workspace helpers for the letter-style bill documents.

Covers Handover Letter, Guarantee Certificate, Labour Declaration and
Completion Report.  Order-derived fields are auto-fetched from the work order;
operator edits are persisted as a sparse JSON ``Setting`` per order, mirroring
the other bill workspaces.
"""

from __future__ import annotations

import json

DASH = "\u2013"

RECIPIENT_FIELDS = (
    "recipient_designation",
    "recipient_division",
    "recipient_location",
    "through_line",
)
REFERENCE_FIELDS = ("memo_no", "memo_date", "po_no", "po_date")
SIGNATORY_FIELDS = ("signatory_name",)
DATE_FIELDS = ("memo_date", "po_date", "commencement_date", "completion_date")
SCHEDULE_FIELDS = ("commencement_date", "completion_date")

_ONES = (
    "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
    "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
    "Seventeen", "Eighteen", "Nineteen",
)
_TENS = (
    "", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety",
)


def number_words(value):
    """Return an English number word for small non-negative integers."""
    try:
        number = int(float(str(value).strip()))
    except (TypeError, ValueError):
        number = 0
    if number <= 0:
        return "Zero"
    if number < 20:
        return _ONES[number]
    if number < 100:
        tens, ones = divmod(number, 10)
        return _TENS[tens] + (f" {_ONES[ones]}" if ones else "")
    return str(number)


def count_words(value):
    """Format a labour count as ``Eight (08)``."""
    try:
        number = int(float(str(value).strip()))
    except (TypeError, ValueError):
        number = 8
    if number <= 0:
        number = 0
    word = number_words(number)
    if number > 99:
        return str(number)
    return f"{word} ({number:02d})"


def _s(value):
    return "" if value is None else str(value).strip()


def _sentence(text, fallback="the work"):
    text = " ".join(str(text or "").split()).rstrip(".")
    if not text:
        return fallback
    if text[:1].isupper() and (len(text) < 2 or text[1:2].islower()):
        return text[0].lower() + text[1:]
    return text


def _text(value):
    if value is None:
        return ""
    return str(value).replace("\r\n", "\n").replace("\r", "\n")


def _to_iso_date(value):
    text = _s(value)
    if not text:
        return ""
    if len(text) >= 10 and text[4:5] == "-" and text[:4].isdigit():
        return text[:10]
    for sep in ("-", "/", "."):
        parts = text.split(sep)
        if len(parts) == 3 and all(p.isdigit() for p in parts):
            day, month, year = parts
            if len(year) == 4:
                return f"{year}-{int(month):02d}-{int(day):02d}"
    return text


def _to_dot_date(value):
    iso = _to_iso_date(value)
    if len(iso) == 10 and iso[4:5] == "-" and iso[:4].isdigit():
        year, month, day = iso.split("-")
        return f"{day}-{month}-{year}"
    return _s(value)


def _norm_field(field, value):
    text = _s(value)
    if field in DATE_FIELDS:
        return _to_iso_date(text)
    if field == "max_labourers":
        if not text:
            return ""
        try:
            return str(max(0, int(float(text))))
        except (TypeError, ValueError):
            return text
    if field == "page_mode":
        return text if text in ("both", "page1", "page2") else "both"
    return text


def _default_content_guarantee(effective):
    po_no = _s(effective.get("po_no")) or DASH
    division = _s(effective.get("recipient_division")) or DASH
    period = _s(effective.get("guarantee_period")) or "twelve (12) months"
    return {
        "subject": "Guarantee Certificate",
        "salutation": "Dear Sir,",
        "guarantee_period": "twelve (12) months",
        "body_1": (
            "This is to certify that we hereby provide a guarantee for the work executed "
            f"against the above-mentioned P.O. No. {po_no} under {division} for a period of "
            f"{period} from the date of completion of the work."
        ),
        "body_2": (
            "We undertake that any defects arising during the guarantee period shall be "
            "rectified by us at our own cost and arrangement, without any additional "
            "financial liability to WBSEDCL."
        ),
        "body_3": "This is submitted for your kind information and necessary action.",
        "closing_line": "Thanking you.",
        "sign_off": "Yours faithfully,",
    }


def _default_content_labour(effective):
    division = _s(effective.get("recipient_division")) or DASH
    words = count_words(_s(effective.get("max_labourers")) or "8")
    return {
        "subject": "Labour Declaration",
        "salutation": "Dear Sir,",
        "max_labourers": "8",
        "declaration_body": (
            "We hereby solemnly declare that, for execution of the work under the "
            "above-mentioned P.O. No. and corresponding Work Order under "
            f"{division}, our firm has engaged a maximum of {words} labourers only. "
            "At no point during the execution of the said work did the number of "
            f"laborers engaged exceed {words}."
        ),
        "submission_line": (
            "This declaration is hereby submitted for your kind information and "
            "necessary action, please."
        ),
        "closing_line": "Thanking you,",
        "sign_off": "Yours faithfully,",
    }


def _default_content_completion(effective):
    work = _sentence(effective.get("work_name"))
    division = _s(effective.get("recipient_division"))
    under = f" under {division}" if division else ""
    return {
        "subject": f"Completion Report for {work}",
        "salutation": "Dear Sir,",
        "body_1": (
            "With reference to the above-mentioned Memo and Purchase Order, the work"
            f"{under} has been completed as per the terms and conditions of the work "
            "order and to the entire satisfaction of the department."
        ),
        "body_2": (
            "We therefore submit this Completion Report for your kind information, "
            "verification and necessary action."
        ),
        "closing_line": "Thanking you",
        "sign_off": "Yours Faithfully,",
    }


def _default_content_handover(effective):
    work = _sentence(effective.get("work_name"))
    division = _s(effective.get("recipient_division"))
    under = f" under {division}" if division else ""
    return {
        "page_mode": "both",
        "p1_subject": f"Completion Report for {work}",
        "p1_salutation": "Dear Sir,",
        "p1_body_1": (
            f"This is to certify that the work{under} has been completed as per the "
            "terms and conditions of the work order and to the entire satisfaction "
            "of the department."
        ),
        "p1_body_2": "The completed work is hereby reported for your kind information and record.",
        "p1_closing_line": "Thanking you,",
        "p1_sign_off": "Yours Faithfully,",
        "p2_subject": f"Completion & Handover Report for {work}",
        "p2_salutation": "Dear Sir,",
        "p2_body_1": (
            f"This is to report that the work{under} has been completed and is ready "
            "for handover."
        ),
        "p2_body_2": (
            "The work has been executed as per the approved specifications and completed "
            "to the entire satisfaction of the department. We request you to kindly take "
            "the completed work on record and arrange for formal handover."
        ),
        "p2_body_3": "This report is submitted for your kind information and necessary action.",
        "p2_closing_line": "Thanking you,",
        "p2_sign_off": "Yours Faithfully,",
    }


DOC_SPECS = {
    "guarantee": {
        "prefix": "guarantee_ws_",
        "order_fields": RECIPIENT_FIELDS + REFERENCE_FIELDS + SIGNATORY_FIELDS,
        "content_fields": (
            "subject", "salutation", "guarantee_period", "body_1", "body_2",
            "body_3", "closing_line", "sign_off",
        ),
        "defaults": {
            "recipient_designation": "The Divisional Manager",
            "signatory_name": "M/S I. S. Enterprise",
        },
        "default_content": _default_content_guarantee,
    },
    "labour": {
        "prefix": "labour_decl_ws_",
        "order_fields": RECIPIENT_FIELDS + REFERENCE_FIELDS + SIGNATORY_FIELDS,
        "content_fields": (
            "subject", "salutation", "max_labourers", "declaration_body",
            "submission_line", "closing_line", "sign_off",
        ),
        "defaults": {
            "recipient_designation": "The Divisional Manager",
            "max_labourers": "8",
            "signatory_name": "M/S I. S. Enterprise",
        },
        "default_content": _default_content_labour,
    },
    "completion": {
        "prefix": "completion_report_ws_",
        "order_fields": (
            RECIPIENT_FIELDS + REFERENCE_FIELDS + SCHEDULE_FIELDS
            + ("work_name",) + SIGNATORY_FIELDS
        ),
        "content_fields": (
            "subject", "salutation", "body_1", "body_2", "closing_line", "sign_off",
        ),
        "defaults": {
            "recipient_designation": "The DE (TECH)",
            "signatory_name": "M/S I. S. Enterprise",
        },
        "default_content": _default_content_completion,
    },
    "handover": {
        "prefix": "handover_ws_",
        "order_fields": (
            RECIPIENT_FIELDS + REFERENCE_FIELDS + SCHEDULE_FIELDS
            + ("work_name", "p1_designation", "p1_division", "p1_location")
            + SIGNATORY_FIELDS
        ),
        "content_fields": (
            "page_mode",
            "p1_subject", "p1_salutation", "p1_body_1", "p1_body_2",
            "p1_closing_line", "p1_sign_off",
            "p2_subject", "p2_salutation", "p2_body_1", "p2_body_2", "p2_body_3",
            "p2_closing_line", "p2_sign_off",
        ),
        "defaults": {
            "recipient_designation": "The Divisional Manager",
            "p1_designation": "The Client",
            "signatory_name": "M/S I. S. Enterprise",
        },
        "default_content": _default_content_handover,
    },
}


def spec(doc):
    if doc not in DOC_SPECS:
        raise KeyError(f"Unknown letter document: {doc}")
    return DOC_SPECS[doc]


def all_fields(doc):
    cfg = spec(doc)
    return cfg["order_fields"] + cfg["content_fields"]


def normalize_overrides(doc, raw):
    cfg = spec(doc)
    fields = all_fields(doc)
    out = {}
    if not isinstance(raw, dict):
        return out
    for key in fields:
        if key not in raw:
            continue
        if key in cfg["content_fields"] and key not in ("page_mode", "max_labourers"):
            out[key] = _text(raw.get(key))
        else:
            out[key] = _norm_field(key, raw.get(key))
    return out


def effective_base(doc, auto, overrides):
    cfg = spec(doc)
    auto = auto or {}
    overrides = overrides or {}
    defaults = cfg["defaults"]
    effective = {}
    for key in cfg["order_fields"]:
        auto_val = _norm_field(key, auto.get(key))
        over_val = _norm_field(key, overrides.get(key))
        if key in DATE_FIELDS:
            effective[key] = _to_dot_date(over_val or auto_val) if (over_val or auto_val) else ""
        else:
            effective[key] = over_val or auto_val or defaults.get(key, "")
    return effective


def default_content(doc, effective):
    cfg = spec(doc)
    return cfg["default_content"](effective or {})


def apply_overrides(doc, auto, overrides):
    cfg = spec(doc)
    overrides = normalize_overrides(doc, overrides or {})
    base = effective_base(doc, auto, overrides)
    default_input = dict(base)
    if "max_labourers" in overrides:
        default_input["max_labourers"] = overrides["max_labourers"]
    defaults = default_content(doc, default_input)
    effective = dict(base)
    for key in cfg["content_fields"]:
        if key in overrides:
            effective[key] = overrides[key]
        else:
            effective[key] = defaults.get(key, "")
    return effective


def build_overrides_from_body(doc, body, auto, existing=None):
    cfg = spec(doc)
    body = body or {}
    if body.get("reset_all"):
        return {}
    auto = auto or {}
    out = normalize_overrides(doc, existing or {})
    for key in cfg["order_fields"]:
        if key not in body:
            continue
        value = _norm_field(key, body.get(key))
        if value and value != _norm_field(key, auto.get(key)):
            out[key] = value
        else:
            out.pop(key, None)
    for key in DATE_FIELDS:
        if key in out:
            out[key] = _to_iso_date(out[key])
    base = effective_base(doc, auto, out)
    default_input = dict(base)
    if "max_labourers" in body:
        default_input["max_labourers"] = _norm_field("max_labourers", body.get("max_labourers")) or "8"
    elif out.get("max_labourers"):
        default_input["max_labourers"] = out["max_labourers"]
    defaults = default_content(doc, default_input)
    for key in cfg["content_fields"]:
        if key not in body:
            continue
        if key in ("page_mode", "max_labourers"):
            value = _norm_field(key, body.get(key))
        else:
            value = _text(body.get(key))
        if value == defaults.get(key, ""):
            out.pop(key, None)
        else:
            out[key] = value
    return {k: v for k, v in out.items() if k in all_fields(doc)}


def load_overrides(doc, Setting, order_id):
    row = Setting.query.filter_by(key=f"{spec(doc)['prefix']}{order_id}").first()
    if not row or not row.value:
        return {}
    try:
        data = json.loads(row.value)
    except (TypeError, ValueError):
        return {}
    return normalize_overrides(doc, data) if isinstance(data, dict) else {}


def save_overrides(doc, session, Setting, order_id, overrides):
    key = f"{spec(doc)['prefix']}{order_id}"
    row = session.query(Setting).filter_by(key=key).first()
    text = json.dumps(normalize_overrides(doc, overrides), ensure_ascii=False)
    if row is None:
        row = Setting(key=key, value=text)
        session.add(row)
    else:
        row.value = text
    session.commit()
    return overrides or {}
