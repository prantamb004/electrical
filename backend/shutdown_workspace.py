"""Shutdown template (Safety Induction Form) defaults and normalization.

The form is fully editable in the portal and rendered as a single-page A4
portrait PDF in the shared teal/white print theme. No order is required:
``Verbal Instruction`` is the default reference and the operator can optionally
prefill work details from an existing work order in the browser.
"""

from __future__ import annotations

TEMPLATE_KEY = "shutdown"
DOWNLOAD_FILENAME = "Safety_Induction_Form.pdf"

TEXT_FIELDS = (
    "org_line",
    "org_subline",
    "office_line1",
    "office_line2",
    "form_title",
    "form_subtitle",
    "contractor_name",
    "address",
    "loi_no",
    "subject",
    "division_region",
    "feeder",
    "location",
    "date_of_works",
    "duration",
    "declaration_1",
    "workmen_count",
    "declaration_2",
    "contractor_sig_label",
    "verify_1",
    "verify_2",
    "verify_sig_label",
    "memo_no",
    "copy_forwarded_heading",
    "dm_sig_label",
)

DEFAULT_DOCUMENT = {
    "org_line": "WEST BENGAL STATE ELECTRICITY DISTRIBUTION COMPANY LIMITED",
    "org_subline": "A Government of West Bengal Enterprise",
    "office_line1": "Office of the DE & DM, Baduria Division, Near Baduria L.M.S High School",
    "office_line2": "Baduria, North 24 Parganas",
    "form_title": "SAFETY INDUCTION FORM",
    "form_subtitle": "(Safety induction for contractor and his supervisors)",
    "contractor_name": "M/S I.S ENTERPRISE",
    "address": "BASIRHAT, DHALTITHA, NORTH 24 PGS.",
    "loi_no": "Verbal Instruction",
    "subject": "Fixing of 01 nos. Pole Fittings and Stringing sagging 50sqmm under Baduria Division.",
    "division_region": "Baduria Division / N 24 PGNS Region.",
    "feeder": "Kalibari & Gopalpur 11KV Feeder.",
    "location": "",
    "date_of_works": "",
    "duration": "Approx. 5.00 Hrs",
    "declaration_1": (
        "I shall follow all safety precautions / instructions given to me and shall be "
        "responsible for the safety of my staff / employees / workmen."
    ),
    "workmen_count": "09",
    "declaration_2": (
        "I certify that safety appliances including safety gloves, discharge rods, helmet "
        "and belts have been issued to each of my workmen ({count} nos.), and the same are "
        "being used. All other necessary safety aids / appliances of prescribed standard "
        "will be used when required."
    ),
    "contractor_sig_label": "Signature of the Contractor with stamp.",
    "verify_1": "1. Necessary safety precautions have been explained.",
    "verify_2": (
        "2. Contractor has been advised that safety appliances including safety gloves, "
        "helmets and belts must be used by all his workers as also other aids / appliances "
        "when required."
    ),
    "verify_sig_label": "Signature of AE/CM/ACM/Sr.LM",
    "memo_no": "BSH/DM/Safety/T-39/---",
    "copy_forwarded_heading": "Copy forwarded for kind information and necessary action.",
    "recipients": [
        "Zonal Manager, Kolkata Zone.",
        "Addl. CE (Safety), Corp Safety Cell.",
    ],
    "dm_sig_label": "Signature of Divisional Manager",
}


def _text(value, fallback=""):
    if value is None:
        return fallback
    return str(value).replace("\r\n", "\n").replace("\r", "\n")


def normalize_document(raw):
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    for key in TEXT_FIELDS:
        if key in raw:
            out[key] = _text(raw.get(key))
        else:
            out[key] = DEFAULT_DOCUMENT[key]
    if "recipients" in raw:
        recipients = raw.get("recipients")
        if isinstance(recipients, (list, tuple)):
            out["recipients"] = [str(item).strip() for item in recipients if str(item).strip()]
        else:
            out["recipients"] = []
    else:
        out["recipients"] = list(DEFAULT_DOCUMENT["recipients"])
    for key in ("shutdown_date", "start_time", "end_time", "division"):
        out[key] = _text(raw.get(key)) if key in raw else ""
    if not out["shutdown_date"] and out.get("date_of_works"):
        out["shutdown_date"] = out["date_of_works"]
    return out
