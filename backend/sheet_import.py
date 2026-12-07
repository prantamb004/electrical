"""Google Sheets / Excel import for the WBSEDCL material rate lists.

Parses the actual Local Items and Central Items layouts:

    WBSEDCL - Schedule Cost Data ...        <- title row
    Local Purchase Items ...                <- subtitle row
    Sl. No., Material Code, ...             <- header
    M.S. 'V' BRACKET 11 KV,,,,              <- section header => category
    1, 0113020641, ..., NOS, "1,069.50"

Rows without a serial number and without a material code are treated as
section headings that set the category for the rows below them. Numbers may
contain Indian digit grouping (e.g. "1,05,864.84").
"""
import csv
import io
import re

import requests

SHEET_ID = "1msf2bVxKUcs17pwjAGb9edEEjU8SYrcl"
DEFAULT_CATEGORY = "Other"
SOURCE_LABEL = "Google Sheet"

SHEETS = {
    "local": {
        "gid": "1612982166",
        "label": "Local Items",
        "title": "WBSEDCL – Schedule Cost Data of Different Materials (Local Items)",
        "subtitle": "Local Purchase Items for Estimation Purpose Only – FY 2026-2027",
        "headers": ["Sl. No.", "Material Code", "Material Description", "Unit", "Cost (₹) Incl. GST"],
        "fields": ["sl_no", "material_code", "name", "unit", "rate"],
    },
    "central": {
        "gid": "468277580",
        "label": "Central Items",
        "title": "WBSEDCL – Schedule Cost Data of Different Materials (Central Items)",
        "subtitle": "Central Purchase Items for Estimation Purpose Only – FY 2026-2027",
        "headers": ["Sl. No.", "Material Code", "Description of Material", "Unit", "Applied GST", "Cost (₹) Incl. GST"],
        "fields": ["sl_no", "material_code", "name", "unit", "gst", "rate"],
    },
}

SHEET_GID = SHEETS["local"]["gid"]
CSV_URL = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv&gid={SHEET_GID}"

HEADER_ALIASES = {
    "sl": "sl_no",
    "sl no": "sl_no",
    "sl. no.": "sl_no",
    "s.no": "sl_no",
    "material code": "material_code",
    "code": "material_code",
    "material description": "name",
    "description of material": "name",
    "description": "name",
    "material": "name",
    "material name": "name",
    "unit": "unit",
    "uom": "unit",
    "cost": "rate",
    "applied gst": "gst",
    "gst": "gst",
}

_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def csv_url(list_kind="local"):
    meta = SHEETS.get(list_kind) or SHEETS["local"]
    return f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv&gid={meta['gid']}"


def normalize_header(value):
    return re.sub(r"\s+", " ", (value or "").strip().lower()).rstrip(":")


def map_header(value):
    key = normalize_header(value)
    if key in HEADER_ALIASES:
        return HEADER_ALIASES[key]
    if key.startswith("cost") or key.startswith("rate") or "price" in key:
        return "rate"
    if "gst" in key:
        return "gst"
    if "code" in key:
        return "material_code"
    if "desc" in key or "name" in key:
        return "name"
    if key.startswith("sl"):
        return "sl_no"
    return None


def parse_number(value):
    """Parse a currency/quantity cell, tolerating Indian digit grouping."""
    if value in (None, ""):
        return None
    text = str(value).strip().replace("\u20b9", "").replace("rs.", "").replace("Rs.", "")
    text = text.replace(",", "").replace(" ", "")
    match = _NUMBER.search(text)
    if not match:
        return None
    try:
        return round(float(match.group(0)), 2)
    except ValueError:
        return None


def dedupe_key(material_code, name, list_kind="local", row_kind="item"):
    kind = (list_kind or "local").strip().lower() or "local"
    if row_kind == "section":
        label = re.sub(r"\s+", " ", (name or "").strip().upper())
        return f"{kind}:section:{label}"
    code = (material_code or "").strip().upper()
    if code:
        return f"{kind}:code:{code}"
    return f"{kind}:name:" + re.sub(r"\s+", " ", (name or "").strip().upper())


def fetch_csv(url=None, timeout=25):
    """Download the sheet CSV. Raises RuntimeError with a clear message on denial."""
    url = url or CSV_URL
    try:
        res = requests.get(url, timeout=timeout, allow_redirects=True)
    except requests.RequestException as exc:
        raise RuntimeError(f"Could not reach Google Sheets: {exc}") from exc
    if res.status_code in (401, 403):
        raise RuntimeError(
            "Google Sheets denied access. Share the sheet for viewing or provide "
            "an authorised export URL."
        )
    if res.status_code == 404:
        raise RuntimeError("The spreadsheet or sheet tab (gid) could not be found.")
    if res.status_code != 200:
        raise RuntimeError(f"Google Sheets returned HTTP {res.status_code}.")
    text = res.text
    if "<html" in text[:400].lower():
        raise RuntimeError(
            "Google Sheets returned a sign-in page instead of data. "
            "The sheet must be accessible to the import service."
        )
    return text


def detect_list_kind(name="", rows=None, fallback="local"):
    key = (name or "").strip().lower()
    if "central" in key:
        return "central"
    if "local" in key:
        return "local"
    for row in (rows or [])[:12]:
        joined = " ".join(str(c or "").lower() for c in row)
        if "applied gst" in joined or "central purchase" in joined or "central items" in joined:
            return "central"
        if "local purchase" in joined or "local items" in joined:
            return "local"
    return fallback if fallback in SHEETS else "local"


def _cell(row, col):
    return str(row[col]).strip() if col is not None and col < len(row) and row[col] is not None else ""


def parse_rows(rows, list_kind="local"):
    """Return a parsed sheet dict from a list-of-lists grid."""
    kind = list_kind if list_kind in SHEETS else "local"
    defaults = SHEETS[kind]
    if not rows:
        return {
            "list_kind": kind,
            "title": defaults["title"],
            "subtitle": defaults["subtitle"],
            "headers": list(defaults["headers"]),
            "fields": list(defaults["fields"]),
            "records": [],
            "skipped": 0,
        }

    padded = []
    width = max((len(r) for r in rows), default=0)
    for row in rows:
        cells = [("" if c is None else str(c)).strip() for c in (row or [])]
        if len(cells) < width:
            cells = cells + [""] * (width - len(cells))
        padded.append(cells)

    header_index = None
    columns = {}
    for idx, row in enumerate(padded[:20]):
        mapped = {}
        for col, cell in enumerate(row):
            field = map_header(cell)
            if field and field not in mapped.values():
                mapped[col] = field
        if "name" in mapped.values() and ("material_code" in mapped.values() or "unit" in mapped.values()):
            header_index = idx
            columns = mapped
            break
    if header_index is None:
        raise RuntimeError(
            "Could not find a header row containing material description. "
            "The sheet layout has changed."
        )

    title = defaults["title"]
    subtitle = defaults["subtitle"]
    before = [r for r in padded[:header_index] if any((c or "").strip() for c in r)]
    if before:
        title = next((c for c in before[0] if (c or "").strip()), title)
        if len(before) > 1:
            subtitle = next((c for c in before[1] if (c or "").strip()), subtitle)

    raw_headers = [c for c in padded[header_index]]
    while raw_headers and not raw_headers[-1]:
        raw_headers.pop()
    headers = raw_headers or list(defaults["headers"])

    name_col = next(c for c, f in columns.items() if f == "name")
    code_col = next((c for c, f in columns.items() if f == "material_code"), None)
    unit_col = next((c for c, f in columns.items() if f == "unit"), None)
    rate_col = next((c for c, f in columns.items() if f == "rate"), None)
    sl_col = next((c for c, f in columns.items() if f == "sl_no"), None)
    gst_col = next((c for c, f in columns.items() if f == "gst"), None)

    records = []
    skipped = 0
    category = DEFAULT_CATEGORY
    sort_order = 0
    for row in padded[header_index + 1:]:
        if not any((c or "").strip() for c in row):
            continue
        name = _cell(row, name_col)
        code = _cell(row, code_col)
        sl_no = _cell(row, sl_col)
        unit = _cell(row, unit_col)
        rate_raw = _cell(row, rate_col)
        gst = _cell(row, gst_col)
        first_text = next((c.strip() for c in row if (c or "").strip()), "")

        is_heading = (
            not code
            and not unit
            and parse_number(rate_raw) is None
            and not re.fullmatch(r"\d+(?:\.0+)?", sl_no or "")
        )
        if is_heading:
            label = name or first_text or sl_no
            if not label:
                skipped += 1
                continue
            category = label
            records.append({
                "row_kind": "section",
                "sl_no": "",
                "material_code": "",
                "name": label,
                "category": label,
                "unit": "",
                "gst": "",
                "rate": 0.0,
                "sort_order": sort_order,
            })
            sort_order += 1
            continue

        if not name:
            skipped += 1
            continue

        records.append({
            "row_kind": "item",
            "sl_no": sl_no,
            "material_code": code,
            "name": name,
            "category": category,
            "unit": unit or "NOS",
            "gst": gst,
            "rate": parse_number(rate_raw) or 0.0,
            "sort_order": sort_order,
        })
        sort_order += 1

    fields = list(defaults["fields"])
    if gst_col is not None and "gst" not in fields:
        fields = ["sl_no", "material_code", "name", "unit", "gst", "rate"]
        if headers == list(SHEETS["local"]["headers"]):
            headers = list(SHEETS["central"]["headers"])

    return {
        "list_kind": kind,
        "title": title,
        "subtitle": subtitle,
        "headers": headers,
        "fields": fields,
        "records": records,
        "skipped": skipped,
    }


def parse_csv(text, list_kind="local"):
    """Return a parsed sheet dict from a CSV export."""
    reader = csv.reader(io.StringIO(text))
    return parse_rows(list(reader), list_kind=list_kind)


def fetch_and_parse(list_kind="local", url=None):
    kind = list_kind if list_kind in SHEETS else "local"
    text = fetch_csv(url or csv_url(kind))
    return parse_csv(text, list_kind=kind)


def fetch_and_parse_all():
    return [fetch_and_parse("local"), fetch_and_parse("central")]
