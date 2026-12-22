"""Work-order document extraction.

Digital PDFs are read with pdfplumber (text + tables). Scanned PDFs and images
fall back to Tesseract OCR. Field mapping is label-driven: values are only
returned when a matching label is found. Nothing is invented.
"""
from __future__ import annotations

import hashlib
import io
import re
from datetime import date

from sheet_import import parse_number

FIELD_ALIASES = {
    "plant": ["plant", "plant name", "generating station", "power station", "station"],
    "store_name": ["store", "store name", "store / godown", "godown", "store/godown", "issuing store"],
    "division": ["division", "divn", "div.", "divn.", "distribution division", "circle / division"],
    "contractor_name": ["contractor", "contractor name", "vendor", "vendor name", "agency", "firm name"],
    "order_number": [
        "work order no", "work order number", "wo no", "w.o. no", "w.o. number",
        "order no", "order number", "wo number", "work order",
    ],
    "memo_number": ["memo no", "memo number", "office memo", "office memo no", "memo"],
    "memo_date": ["memo date", "memo dated", "date of memo"],
    "loi_number": ["loi no", "loi number", "l.o.i. no", "l.o.i no", "letter of intent no", "letter of intent number"],
    "loi_date": ["loi date", "l.o.i. date", "letter of intent date"],
    "asset_id": ["asset id", "asset no", "asset number", "assft id"],
    "note_sheet_no": ["note sheet no", "note sheet number", "notesheet no", "note sheet"],
    "note_sheet_date": ["note sheet date", "notesheet date"],
    "bill_sent_company_memo": ["bill sent company memo", "bill sent co memo", "bill sent company memo no"],
    "bill_sent_memo_no": ["bill sent memo no", "bill sent & memo no", "bill sent and memo no"],
    "division_memo_no": ["division memo no", "division memo number"],
    "mb_no": ["mb no", "m.b. no", "m b no", "mb number"],
    "br_no": ["br no", "b.r. no", "br number"],
    "po_number": ["po no", "po number", "purchase order", "p.o. no", "p.o. number", "purchase order no"],
    "order_date": ["order date", "wo date", "w.o. date", "date of order", "work order date", "dated"],
    "po_date": ["po date", "p.o. date", "purchase order date"],
    "due_date": [
        "date of commencement", "commencement date", "commencement",
        "date of start", "work commencement",
    ],
    "completion_date": [
        "due date", "completion date", "date of completion", "last date",
        "target date", "scheduled completion",
    ],
    "project_id": [
        "project id", "project no", "project number", "proj id",
        "project id and order number", "project id & order number",
    ],
    "wbs_number": [
        "wbs", "wbs no", "wbs number", "wbs element",
        "e office", "e-office", "e office number", "e-office number", "eoffice number",
    ],
    "network_number": ["network", "network no", "network number"],
    "reservation_number": ["reservation", "reservation no", "reservation number", "res no"],
    "req_no": ["req no", "req. no", "req number", "requisition no", "requisition number", "indent no"],
    "serial_number": ["document serial", "serial number", "doc sl no"],
    "reference_number": [
        "reference", "ref no", "reference no", "reference number", "our ref",
        "contractor registration", "contractor registration no", "contractor registration number",
    ],
    "description": [
        "work description", "contract description", "nature of work", "scope of work",
        "description of work", "job description", "particulars of work", "name of work",
    ],
    "labour_value": [
        "labour value", "labour cost", "labour amount", "labour charges",
        "total labour", "labour total", "labour component",
    ],
    "scheme_value": [
        "scheme value", "scheme cost", "scheme amount", "scheme total",
        "total scheme", "scheme component",
    ],
    "tax_amount": ["total tax", "tax amount", "gst amount", "total gst", "cgst + sgst"],
    "document_total": [
        "grand total", "net amount", "invoice total", "order total",
        "total value", "total amount of order", "net payable",
    ],
    "client_name": ["client", "client name", "department", "department name", "utility", "issued by"],
    "project_name": ["project", "project name", "scheme", "scheme name", "name of scheme"],
    "work_location": ["location", "work location", "site", "site location", "place of work"],
}

COLUMN_ALIASES = {
    "serial_no": [
        "sl", "sl no", "sl. no.", "sl.no", "s.no", "s no", "sr no", "sr.", "srno",
        "item no", "sno", "slno", "si no", "si. no.",
    ],
    "material_code": [
        "material code", "item code", "item code number", "item code no", "mat code",
        "mat. code", "code", "sap code", "material no", "material number", "item no.", "part no",
        "gl code", "gl", "g.l. code", "glcode",
    ],
    "description": [
        "material / service description", "material/service description",
        "description of services", "service description", "particular", "particulars",
        "description of item", "item", "activity", "description",
    ],
    "material_description": [
        "description of material", "material description", "item description",
        "technical description", "specification", "specifications", "detailed description",
    ],
    "hsn_sac": ["hsn", "sac", "hsn/sac", "hsn code", "sac code", "hsn sac"],
    "unit": ["unit", "unit name", "uom", "unit of measurement", "u/m", "um"],
    "total_quantity": [
        "total quantity", "total qty", "tot qty", "tot. qty", "total qty.",
        "total qnty", "tot qnty", "total qnty.",
    ],
    "quantity": ["qty", "quantity", "qty.", "nos", "no of unit", "qnty", "qnty."],
    "unit_rate": ["unit rate", "rate", "rate (rs)", "rate rs", "unit price", "rate in rs", "rate (inr)"],
    "basic_amount": ["basic amount", "basic", "taxable amount", "amount before tax", "value"],
    "cgst": ["cgst", "c.gst", "cgst (rs)", "cgst amount"],
    "sgst": ["sgst", "s.gst", "sgst (rs)", "sgst amount"],
    "igst": ["igst", "i.gst", "igst (rs)", "igst amount"],
    "other_charges": ["other charges", "freight", "packing", "packing & forwarding", "misc charges"],
    "total_amount": ["total", "total amount", "net amount", "amount (rs)", "amount", "line total"],
    "consumption": ["consumption", "consumed", "consumed quantity", "consumed qty", "consumed qnty"],
    "approved_quantity": ["approved quantity", "approved qty", "approved qnty", "approved"],
    "asset_ids": ["asset id", "asset ids", "asset id(s)", "asset ids (s)", "asset"],
    "net_quantity": ["net quantity", "net qty"],
    "req_no": ["req no", "req. no", "req number", "requisition no", "requisition number"],
    "project_id": ["project id", "project id and order number"],
    "order_no": ["order no", "order number", "wo no", "work order no"],
    "network_number": ["network no", "network number", "network"],
    "po_number": ["po no", "po number", "p.o. no", "purchase order no"],
    "reservation_number": ["reservation no", "reservation number", "reservation"],
    "remarks": ["remarks", "remark", "notes", "note"],
}

SKIP_TABLE_HINTS = (
    "terms and conditions", "terms & conditions", "warranty", "guarantee clause",
    "signature of", "for and on behalf", "authorized signatory", "note:",
)

MONEY_FIELDS = {
    "labour_value", "scheme_value", "tax_amount", "document_total",
    "unit_rate", "basic_amount", "cgst", "sgst", "igst", "other_charges", "total_amount", "quantity",
    "total_quantity", "consumption", "approved_quantity",
}

DATE_FIELDS = {"order_date", "po_date", "due_date", "completion_date", "memo_date", "loi_date", "note_sheet_date"}

_LABEL_SPLIT = re.compile(r"\s*[:|\-]\s+")
_MULTI_SPACE = re.compile(r"[ \t]+")
_DATE_PATTERNS = [
    (re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b"), "dmy"),
    (re.compile(r"\b(\d{4})[./-](\d{1,2})[./-](\d{1,2})\b"), "ymd"),
    (re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{2})\b"), "dmy2"),
]


def file_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize(value) -> str:
    text = "" if value is None else str(value)
    text = text.replace("\u00a0", " ").replace("\u20b9", "Rs ")
    text = re.sub(r"[\u2013\u2014]", "-", text)
    return _MULTI_SPACE.sub(" ", text).strip()


def normalize_key(value) -> str:
    text = normalize(value).lower()
    text = re.sub(r"[^a-z0-9/&. ]+", " ", text)
    return _MULTI_SPACE.sub(" ", text).strip(" .:")


def parse_date_value(value):
    text = normalize(value)
    if not text:
        return None
    for rx, kind in _DATE_PATTERNS:
        m = rx.search(text)
        if not m:
            continue
        a, b, c = m.group(1), m.group(2), m.group(3)
        try:
            if kind == "dmy":
                d = date(int(c), int(b), int(a))
            elif kind == "ymd":
                d = date(int(a), int(b), int(c))
            else:
                year = 2000 + int(c) if int(c) < 70 else 1900 + int(c)
                d = date(year, int(b), int(a))
            return d.isoformat()
        except ValueError:
            continue
    return None


def match_alias(text, alias_map):
    key = normalize_key(text)
    if not key:
        return None
    exact = []
    partial = []
    for field, aliases in alias_map.items():
        for alias in aliases:
            alias_key = normalize_key(alias)
            if not alias_key:
                continue
            if key == alias_key:
                exact.append((len(alias_key), field))
            elif key.startswith(alias_key + " ") or key.endswith(" " + alias_key) or f" {alias_key} " in f" {key} ":
                partial.append((len(alias_key), field))
            elif alias_key in key and abs(len(key) - len(alias_key)) <= 8 and len(alias_key) >= 4:
                partial.append((len(alias_key), field))
    if exact:
        exact.sort(reverse=True)
        return exact[0][1]
    if partial:
        partial.sort(reverse=True)
        return partial[0][1]
    return None


def confidence_for(label, field, aliases):
    key = normalize_key(label)
    exact = any(key == normalize_key(a) for a in aliases.get(field, []))
    return "high" if exact else "medium"


def empty_order_fields():
    keys = [
        "plant", "store_name", "division", "contractor_name", "order_number",
        "memo_number", "memo_date", "po_number", "order_date", "po_date", "due_date", "completion_date",
        "project_id", "wbs_number", "network_number", "reservation_number",
        "serial_number", "reference_number", "req_no", "description", "labour_value",
        "scheme_value", "tax_amount", "document_total", "client_name",
        "project_name", "work_location", "asset_id", "loi_number", "loi_date",
        "note_sheet_no", "note_sheet_date", "bill_sent_company_memo", "bill_sent_memo_no",
        "division_memo_no", "mb_no", "br_no",
    ]
    return {k: {"value": None, "confidence": "missing", "source_label": "", "raw": ""} for k in keys}


def set_field(fields, field, value, label, confidence="medium"):
    if field not in fields:
        return
    current = fields[field]
    if current["value"] not in (None, "") and current["confidence"] == "high" and confidence != "high":
        return
    if field in DATE_FIELDS:
        parsed = parse_date_value(value)
        if not parsed:
            return
        fields[field] = {"value": parsed, "confidence": confidence, "source_label": normalize(label), "raw": normalize(value)}
        return
    if field in MONEY_FIELDS:
        parsed = parse_number(value)
        if parsed is None:
            return
        fields[field] = {"value": parsed, "confidence": confidence, "source_label": normalize(label), "raw": normalize(value)}
        return
    text = normalize(value)
    if not text or text.lower() in {"na", "n/a", "-", "--"}:
        return
    if current["value"] and len(str(current["value"])) >= len(text) and current["confidence"] != "missing":
        return
    fields[field] = {"value": text, "confidence": confidence, "source_label": normalize(label), "raw": text}


def extract_label_values(text, fields):
    if not text:
        return
    lines = [normalize(ln) for ln in text.splitlines() if normalize(ln)]
    for line in lines:
        parts = _LABEL_SPLIT.split(line, maxsplit=1)
        if len(parts) != 2:
            continue
        field = match_alias(parts[0], FIELD_ALIASES)
        if field:
            set_field(fields, field, parts[1], parts[0], confidence_for(parts[0], field, FIELD_ALIASES))

    joined = "\n".join(lines)
    for field, aliases in FIELD_ALIASES.items():
        if fields[field]["value"] not in (None, ""):
            continue
        for alias in aliases:
            rx = re.compile(
                rf"(?:^|\n|\s)({re.escape(alias)})\s*[:\-]\s*(.+?)(?=\n|$)",
                re.IGNORECASE,
            )
            m = rx.search(joined)
            if m:
                set_field(fields, field, m.group(2), m.group(1), "medium")
                break


def looks_like_terms(rows):
    blob = " ".join(normalize(c) for row in (rows or [])[:4] for c in row).lower()
    return any(h in blob for h in SKIP_TABLE_HINTS)


def header_map(row):
    mapping = {}
    used = set()
    for idx, cell in enumerate(row or []):
        field = match_alias(cell, COLUMN_ALIASES)
        if field and field not in used:
            mapping[idx] = field
            used.add(field)
    return mapping


def is_header_row(row):
    mapping = header_map(row)
    return len(mapping) >= 2 and any(f in {"description", "material_description", "material_code", "quantity"} for f in mapping.values())


def row_blank(row):
    return all(not normalize(c) for c in (row or []))


def parse_table_rows(rows, table_index=0, page_number=1):
    if not rows or looks_like_terms(rows):
        return [], None
    header_idx = None
    mapping = {}
    for i, row in enumerate(rows[:6]):
        if is_header_row(row):
            header_idx = i
            mapping = header_map(row)
            break
    if header_idx is None:
        return [], None
    items = []
    for offset, row in enumerate(rows[header_idx + 1:]):
        if row_blank(row):
            continue
        first = normalize(row[0] if row else "")
        if match_alias(first, FIELD_ALIASES) and len([c for c in row if normalize(c)]) <= 2:
            continue
        if looks_like_terms([row]):
            break
        item = blank_material(table_index, len(items), page_number)
        raw_cells = [normalize(c) for c in row]
        for idx, field in mapping.items():
            if idx >= len(row):
                continue
            raw = normalize(row[idx])
            if not raw:
                continue
            if field in MONEY_FIELDS:
                item[field] = parse_number(raw)
            else:
                item[field] = raw
        if not item["description"] and not item["material_description"] and not item["material_code"]:
            continue
        finalize_material(item, raw_cells)
        items.append(item)
    header_labels = [normalize(c) for c in rows[header_idx]]
    return items, {"index": table_index, "page": page_number, "columns": header_labels, "mapping": mapping}


def blank_material(table_index, row_index, page_number):
    return {
        "table_index": table_index,
        "row_index": row_index,
        "page": page_number,
        "serial_no": "",
        "material_code": "",
        "description": "",
        "material_description": "",
        "hsn_sac": "",
        "unit": "",
        "quantity": None,
        "total_quantity": None,
        "unit_rate": None,
        "basic_amount": None,
        "cgst": None,
        "sgst": None,
        "igst": None,
        "other_charges": None,
        "total_amount": None,
        "calculated_total": None,
        "consumption": None,
        "approved_quantity": None,
        "asset_ids": "",
        "req_no": "",
        "project_id": "",
        "order_no": "",
        "network_number": "",
        "po_number": "",
        "reservation_number": "",
        "remarks": "",
        "confidence": "medium",
        "flags": [],
        "catalog_id": None,
        "catalog_name": "",
        "source": "Extracted",
        "raw_cells": [],
    }


def finalize_material(item, raw_cells=None):
    item["raw_cells"] = raw_cells or []
    flags = []
    qty = item.get("quantity")
    rate = item.get("unit_rate")
    basic = item.get("basic_amount")
    calc = None
    if qty is not None and rate is not None:
        calc = round(qty * rate, 2)
    elif basic is not None:
        calc = round(basic, 2)
    extras = 0.0
    tax_seen = False
    for key in ("cgst", "sgst", "igst", "other_charges"):
        if item.get(key) is not None:
            extras += item[key]
            tax_seen = tax_seen or key in ("cgst", "sgst", "igst")
    if calc is not None and tax_seen:
        calc = round(calc + extras, 2)
    elif calc is not None and item.get("other_charges") is not None and not tax_seen:
        calc = round(calc + (item.get("other_charges") or 0), 2)
    item["calculated_total"] = calc
    printed = item.get("total_amount")
    if calc is not None and printed is not None and abs(calc - printed) > 1:
        flags.append("total_mismatch")
    if not item.get("material_code"):
        flags.append("missing_code")
    if item.get("quantity") is None:
        flags.append("missing_qty")
    if item.get("unit_rate") is None and item.get("basic_amount") is None:
        flags.append("missing_rate")
    if not item.get("description") and not item.get("material_description"):
        flags.append("no_description")
        item["confidence"] = "low"
    elif flags:
        item["confidence"] = "medium"
    else:
        item["confidence"] = "high"
    item["flags"] = flags
    return item


def kv_from_table(rows, fields):
    if not rows:
        return
    for row in rows:
        cells = [normalize(c) for c in row if normalize(c)]
        if len(cells) < 2:
            continue
        if len(cells) == 2:
            field = match_alias(cells[0], FIELD_ALIASES)
            if field:
                set_field(fields, field, cells[1], cells[0], confidence_for(cells[0], field, FIELD_ALIASES))
        elif len(cells) >= 4:
            for i in range(0, len(cells) - 1, 2):
                field = match_alias(cells[i], FIELD_ALIASES)
                if field:
                    set_field(fields, field, cells[i + 1], cells[i], confidence_for(cells[i], field, FIELD_ALIASES))


def ocr_image(image):
    try:
        import pytesseract
    except ImportError:
        return ""
    try:
        return pytesseract.image_to_string(image, lang="eng") or ""
    except Exception:
        return ""


def render_pdf_pages(data, dpi=200):
    try:
        from pdf2image import convert_from_bytes
        return convert_from_bytes(data, dpi=dpi)
    except Exception:
        return []


def extract_pdf(data):
    pages_text = []
    tables = []
    method = "pdf-text"
    try:
        import pdfplumber
    except ImportError:
        pdfplumber = None
    if pdfplumber:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for i, page in enumerate(pdf.pages, start=1):
                text = page.extract_text() or ""
                pages_text.append({"page": i, "text": text, "method": "pdf-text"})
                for table in (page.extract_tables() or []):
                    tables.append({"page": i, "rows": table})
            if not pages_text:
                pages_text = [{"page": 1, "text": "", "method": "pdf-text"}]
    sparse = (not pages_text) or (sum(len(p["text"].strip()) for p in pages_text) < 80)
    if sparse:
        images = render_pdf_pages(data)
        if images:
            method = "ocr"
            pages_text = []
            for i, img in enumerate(images, start=1):
                text = ocr_image(img)
                pages_text.append({"page": i, "text": text, "method": "ocr"})
        elif not pages_text:
            method = "failed"
    return pages_text, tables, method


def extract_image(data):
    try:
        from PIL import Image
    except ImportError:
        return [{"page": 1, "text": "", "method": "ocr"}], [], "failed"
    image = Image.open(io.BytesIO(data))
    if image.mode not in ("RGB", "L"):
        image = image.convert("RGB")
    text = ocr_image(image)
    return [{"page": 1, "text": text, "method": "ocr"}], [], "ocr"


SCHEDULE_UNITS = (
    "NOS", "NO", "PAA", "KG", "ROL", "MT", "SMM", "SQMM", "MTR", "RMT", "SET",
    "BOX", "BAG", "LTR", "KM", "CUM", "SQM", "LS", "JOB", "LOT", "M", "MTR.",
)
_UNIT_ALT = "|".join(sorted(SCHEDULE_UNITS, key=len, reverse=True))
_SCHEDULE_ROW = re.compile(
    rf"""^
    (?P<serial>\d{{1,4}})\s+
    (?:(?P<code>[0-9A-Z\-\/]*\d[0-9A-Z\-\/]*)\s+)?
    (?P<body>.+?)
    \s*(?P<unit>{_UNIT_ALT})
    \s+(?P<qty>\d+(?:\.\d+)?)
    \s+(?P<rate>[\d,]+\.?\d*)
    \s+(?P<amount>[\d,]+\.?\d*)
    \s*$""",
    re.IGNORECASE | re.VERBOSE,
)
_HEADER_RX = re.compile(
    r"(sl\.?\s*no|item\s*code(?:\s*number)?|material\s*code|description(?:\s*of\s*material)?|qty|quantity|unit(?:\s*name)?|rate|amount|hsn)",
    re.I,
)
_DESC_ROW = re.compile(
    rf"""^
    (?P<serial>\d{{1,4}})\s+
    (?P<code>[0-9A-Z\-\/]*\d[0-9A-Z\-\/]*)\s+
    (?P<body>.+?)
    (?:\s+(?P<unit>{_UNIT_ALT})\s+(?P<qty>\d+(?:\.\d+)?))?
    \s*$""",
    re.IGNORECASE | re.VERBOSE,
)


def split_two_descriptions(body):
    text = normalize(body)
    if not text:
        return "", ""
    m = re.search(r"\s{2,}", text)
    if m:
        left, right = text[:m.start()].strip(), text[m.end():].strip()
        if left and right and left.lower() != right.lower():
            return left, right
    return text, ""


def parse_schedule_line(line):
    m = _SCHEDULE_ROW.match(normalize(line).replace(",", ","))
    if not m:
        return None
    body = normalize(m.group("body"))
    desc, detail = split_two_descriptions(body)
    return [
        m.group("serial") or "",
        m.group("code") or "",
        desc,
        detail,
        (m.group("unit") or "").upper(),
        m.group("qty") or "",
        m.group("rate") or "",
        m.group("amount") or "",
    ]


def parse_description_line(line):
    m = _DESC_ROW.match(normalize(line))
    if not m:
        return None
    body = normalize(m.group("body"))
    if match_alias(body, COLUMN_ALIASES) and len(body.split()) <= 6:
        return None
    unit = (m.group("unit") or "").upper()
    qty = m.group("qty") or ""
    return [m.group("serial") or "", m.group("code") or "", body, unit, qty]


def reconstruct_tables_from_text(pages_text, kind="material_service"):
    """Best-effort table recovery from OCR/plain text when pdfplumber found none."""
    recovered = []
    schedule_header = [
        "Sl. No.", "Material Code", "Material / Service Description",
        "Description of Material", "Unit", "Qty", "Unit Rate", "Amount",
    ]
    desc_header = ["Sl. No.", "Material Code", "Description of Material", "Unit", "Qty"]
    prefer_desc = (kind or "") == "material_description"
    for page in pages_text:
        lines = [normalize(ln) for ln in (page.get("text") or "").splitlines() if normalize(ln)]
        start = None
        for i, line in enumerate(lines):
            if len(_HEADER_RX.findall(line)) >= 2:
                start = i
                break
        if start is None:
            continue
        schedule_rows = [schedule_header]
        desc_rows = [desc_header]
        for line in lines[start + 1:]:
            low = line.lower()
            if any(h in low for h in SKIP_TABLE_HINTS) or low.startswith("grand total"):
                break
            parsed = parse_schedule_line(line)
            if parsed:
                schedule_rows.append(parsed)
                continue
            dparsed = parse_description_line(line)
            if dparsed:
                desc_rows.append(dparsed)
        if prefer_desc and len(desc_rows) > 1:
            recovered.append({"page": page.get("page", 1), "rows": desc_rows})
        elif len(schedule_rows) > 1:
            recovered.append({"page": page.get("page", 1), "rows": schedule_rows})
        elif len(desc_rows) > 1:
            recovered.append({"page": page.get("page", 1), "rows": desc_rows})
    return recovered


def apply_extract_kind(materials, kind, warnings):
    kind = (kind or "material_service").strip() or "material_service"
    if kind == "material_description":
        kept = []
        for item in materials:
            detail = normalize(item.get("material_description"))
            service = normalize(item.get("description"))
            if not detail and service:
                item["material_description"] = service
                item["description"] = ""
            if not item.get("material_description") and not item.get("material_code"):
                continue
            flags = [f for f in (item.get("flags") or []) if f not in ("missing_qty", "missing_rate", "line_total_mismatch")]
            if not item.get("material_description"):
                flags.append("missing_description")
                item["confidence"] = "low"
            item["flags"] = flags
            kept.append(item)
        if not kept:
            warnings.append("No material descriptions could be identified. Add rows manually if the document contains them.")
        return kept
    for item in materials:
        if item.get("material_description") and not item.get("description"):
            item["description"] = item["material_description"]
            item["material_description"] = ""
    return materials


def merge_by_item_code(base_rows, extra_rows):
    """Attach descriptions onto material/service rows using a unique item code."""
    merged = [dict(r) for r in (base_rows or [])]
    unmatched = []
    by_code = {}
    for idx, row in enumerate(merged):
        code = normalize(row.get("material_code")).upper()
        if not code:
            continue
        by_code.setdefault(code, []).append(idx)
    for extra in extra_rows or []:
        code = normalize(extra.get("material_code")).upper()
        detail = extra.get("material_description") or extra.get("description") or ""
        if not code:
            row = dict(extra)
            row["flags"] = list(row.get("flags") or []) + ["unmatched_description"]
            row["confidence"] = "low"
            if not row.get("material_description"):
                row["material_description"] = detail
            unmatched.append(row)
            continue
        hits = by_code.get(code) or []
        if len(hits) == 1:
            target = merged[hits[0]]
            if detail and not normalize(target.get("material_description")):
                target["material_description"] = detail
            elif detail and normalize(target.get("material_description")) != normalize(detail):
                if normalize(detail) not in normalize(target.get("material_description")):
                    target["material_description"] = (target.get("material_description") or "").rstrip() + "\n" + detail
            target["flags"] = [f for f in (target.get("flags") or []) if f != "unmatched_description"]
        else:
            row = dict(extra)
            row["flags"] = list(row.get("flags") or []) + (["ambiguous_code"] if len(hits) > 1 else ["unmatched_description"])
            row["confidence"] = "low"
            if not row.get("material_description"):
                row["material_description"] = detail
            unmatched.append(row)
    return merged + unmatched


def is_excel_file(data: bytes, filename: str = "", mime_type: str = "") -> bool:
    name = (filename or "").lower()
    mime = (mime_type or "").lower()
    if name.endswith(".xlsx") or name.endswith(".xls"):
        return True
    if "spreadsheetml" in mime or "excel" in mime or mime.endswith("sheet"):
        return True
    if data[:2] == b"PK" and (name.endswith(".xlsx") or "spreadsheet" in mime):
        return True
    if data[:8].startswith(b"\xd0\xcf\x11\xe0"):
        return True
    return False


def extract_document(data: bytes, filename: str = "", mime_type: str = "",
                     kind: str = "material_service", sheet_name: str = None):
    name = (filename or "").lower()
    mime = (mime_type or "").lower()
    if is_excel_file(data, filename, mime_type):
        from excel_import import extract_workbook
        return extract_workbook(data, filename, mime_type, kind=kind, sheet_name=sheet_name)
    is_pdf = mime.endswith("pdf") or name.endswith(".pdf") or data[:4] == b"%PDF"
    warnings = []
    if is_pdf:
        if not data.startswith(b"%PDF"):
            warnings.append("File extension is PDF but the contents are not a valid PDF header.")
        pages_text, tables, method = extract_pdf(data)
    else:
        pages_text, tables, method = extract_image(data)

    if method == "failed":
        return {
            "method": method,
            "page_count": 0,
            "fields": empty_order_fields(),
            "materials": [],
            "tables": [],
            "warnings": warnings + ["Could not read the document. Install Tesseract OCR and Poppler, or upload a digital PDF."],
            "pages": [],
        }

    fields = empty_order_fields()
    full_text = "\n".join(p["text"] for p in pages_text)
    extract_label_values(full_text, fields)

    if not tables:
        tables = reconstruct_tables_from_text(pages_text, kind=kind)
        if tables:
            warnings.append("No digital tables were found; rows were reconstructed from document text.")

    materials = []
    table_meta = []
    for idx, table in enumerate(tables):
        rows = table.get("rows") or []
        kv_from_table(rows, fields)
        items, meta = parse_table_rows(rows, table_index=idx, page_number=table.get("page", 1))
        if meta:
            table_meta.append(meta)
        materials.extend(items)

    kind = (kind or "material_service").strip() or "material_service"
    materials = apply_extract_kind(materials, kind, warnings)
    if kind != "material_description" and not materials:
        warnings.append("No material or service table could be identified. Add rows manually if the document contains them.")
    missing = [k for k, v in fields.items() if v["value"] in (None, "")]
    if missing:
        warnings.append("Some order fields could not be read and were left blank.")

    printed_total = fields["document_total"]["value"]
    calc_sum = round(sum((m.get("total_amount") or m.get("calculated_total") or 0) for m in materials), 2)
    if kind != "material_description" and printed_total not in (None, "") and materials and abs((printed_total or 0) - calc_sum) > 1:
        warnings.append(
            f"Printed document total ({printed_total}) differs from the sum of line totals ({calc_sum})."
        )

    return {
        "method": method,
        "page_count": len(pages_text),
        "kind": kind,
        "fields": fields,
        "materials": materials,
        "tables": table_meta,
        "warnings": warnings,
        "pages": [{"page": p["page"], "method": p["method"], "text_preview": (p["text"] or "")[:1200]} for p in pages_text],
    }


def flatten_fields(fields):
    out = {}
    for key, info in (fields or {}).items():
        out[key] = info.get("value") if isinstance(info, dict) else info
    return out


def material_dedupe_key(row, file_digest=""):
    code = normalize(row.get("material_code")).upper()
    desc = normalize(row.get("description") or row.get("material_description")).upper()
    serial = normalize(row.get("serial_no"))
    qty = row.get("quantity")
    rate = row.get("unit_rate")
    if code:
        base = f"code:{code}"
    elif desc:
        base = f"name:{desc[:180]}"
    else:
        base = f"row:{serial}:{qty}:{rate}"
    return f"{file_digest}:{base}:{serial}:{qty}:{rate}"
