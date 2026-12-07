"""Fill the admin-supplied MB Bill template PDF without altering its layout.

The original document (a scanned/typed "FINAL PAYMENT OF RUNNING ACCOUNT
BILL - C" form) is used as the base page(s). Only the dynamic values are
replaced:

* bill header fields (invoice no/date, PO, vendor code, division, contractor,
  work description, agreement/memo reference, commencement/completion dates)
* the item table (SL, unit, quantity, description, rate, up-to-date amount,
  remarks)
* the calculated totals (grand total, CGST, SGST, total bill value and the
  amount in words)

Every heading, logo, grid line, footnote and signature block of the original
file is preserved exactly because the template itself is never rebuilt - the
old dynamic text is removed in place and the new text is written at the same
anchors.
"""

import io

import pymupdf


FONT = "helv"
FONT_BOLD = "hebo"
FONT_SERIF = "tiro"

INK = (0, 0, 0)


# --------------------------------------------------------------------------- #
# small numeric / text helpers
# --------------------------------------------------------------------------- #
def _money(value):
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _money_parts(value):
    amount = _money(value)
    if amount is None:
        return "", ""
    text = f"{amount:,.2f}"
    rupees, paise = text.split(".")
    return rupees, paise


def _quantity(value):
    amount = _money(value)
    if amount is None:
        return ""
    if abs(amount - round(amount)) < 1e-9:
        number = int(round(amount))
        if 0 <= number < 10:
            return f"{number:02d}"
        return str(number)
    return f"{amount:.3f}"


def _text_width(text, font, size):
    return pymupdf.get_text_length(text, fontname=font, fontsize=size)


def _fit_size(text, font, size, max_width, minimum=4.0):
    if not text or not max_width or max_width <= 0:
        return size
    while size > minimum and _text_width(text, font, size) > max_width:
        size -= 0.25
    return size


def _draw(page, x, baseline_or_top, text, size=7.2, font=FONT, align="left",
          max_width=None, baseline=False):
    text = "" if text is None else str(text)
    if not text:
        return
    size = _fit_size(text, font, size, max_width)
    y = baseline_or_top if baseline else baseline_or_top + size * 0.82
    draw_x = x
    if align == "right":
        draw_x = x - _text_width(text, font, size)
    elif align == "center":
        draw_x = x - _text_width(text, font, size) / 2.0
    page.insert_text((draw_x, y), text, fontname=font, fontsize=size, color=INK)


def _wrap(text, font, size, max_width):
    words = str(text or "").split()
    if not words:
        return []
    lines, line = [], ""
    for word in words:
        candidate = (line + " " + word).strip()
        if not line or _text_width(candidate, font, size) <= max_width:
            line = candidate
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


# --------------------------------------------------------------------------- #
# template geometry detection
# --------------------------------------------------------------------------- #
def _words(page):
    return page.get_text("words")  # x0,y0,x1,y1,word,block,line,wordno


def _find_run(page, tokens, y_band=None, x_max=None):
    words = _words(page)
    count = len(tokens)
    for index in range(len(words) - count + 1):
        if all(words[index + offset][4] == tokens[offset] for offset in range(count)):
            group = words[index:index + count]
            y0 = min(word[1] for word in group)
            if y_band and not (y_band[0] <= y0 <= y_band[1]):
                continue
            x0 = min(word[0] for word in group)
            if x_max is not None and x0 > x_max:
                continue
            return pymupdf.Rect(
                x0, y0,
                max(word[2] for word in group),
                max(word[3] for word in group),
            )
    return None


def _cluster(values, tolerance=1.2):
    out = []
    for value in sorted(values):
        if out and abs(value - out[-1]) <= tolerance:
            continue
        out.append(value)
    return out


def _long_verticals(page, top, bottom):
    xs = []
    for drawing in page.get_drawings():
        for item in drawing["items"]:
            if item[0] == "l":
                a, b = item[1], item[2]
                if abs(a.x - b.x) <= 0.6:
                    y0, y1 = min(a.y, b.y), max(a.y, b.y)
                    if y0 <= top + 4 and y1 >= bottom - 4:
                        xs.append((a.x + b.x) / 2.0)
            elif item[0] == "re":
                rect = item[1]
                if rect.height >= (bottom - top) * 0.8:
                    xs.extend([rect.x0, rect.x1])
    xs = [x for x in _cluster(xs) if 8 < x < page.rect.width - 8]
    return xs


def _desc_separators(page, y_min, y_max):
    """Horizontal lines that only span the description column."""
    ys = []
    for drawing in page.get_drawings():
        for item in drawing["items"]:
            if item[0] == "l":
                a, b = item[1], item[2]
                if abs(a.y - b.y) <= 0.6:
                    x0, x1 = min(a.x, b.x), max(a.x, b.x)
                    if y_min <= a.y <= y_max and 90 < x0 < 200 and 280 < x1 < 360:
                        ys.append((a.y + b.y) / 2.0)
    return _cluster(ys)


def _full_width_lines(page, y_min, y_max):
    ys = []
    for drawing in page.get_drawings():
        for item in drawing["items"]:
            if item[0] == "l":
                a, b = item[1], item[2]
                if abs(a.y - b.y) <= 0.6:
                    x0, x1 = min(a.x, b.x), max(a.x, b.x)
                    if y_min <= a.y <= y_max and x0 < 60 and x1 > page.rect.width - 60:
                        ys.append((a.y + b.y) / 2.0)
    return _cluster(ys)


def _header_fields(page):
    """Return {name: {label, value_box, anchor_x, anchor_top, font, size}}."""
    fields = {}

    specs = [
        ("invoice_no", ["Invoice", "No:"], (48, 70), None, FONT, 8.0),
        ("invoice_date", ["Dt-"], (48, 70), None, FONT_BOLD, 8.0),
        ("po_number", ["PO", "No"], (48, 70), None, FONT_BOLD, 8.0),
        ("vendor_code", ["Vendor", "Code-"], (48, 70), None, FONT, 8.0),
        ("division", ["Division"], (140, 160), 200, FONT_BOLD, 7.5),
        ("sub_division", ["Sub-", "Division"], (140, 160), None, FONT, 7.5),
        ("voucher_no", ["Cash", "Book", "Voucher", "No"], (150, 170), None, FONT, 7.5),
        ("voucher_date", ["Date"], (150, 170), 330, FONT, 7.5),
        ("contractor", ["Name", "of", "Contractor", "or", "Supplier"], (165, 186), None, FONT_BOLD, 10.0),
        ("work", ["Name", "of", "work*"], (188, 210), None, FONT_BOLD, 7.7),
        ("serial", ["Serial", "No.", "of", "this", "bill"], (258, 276), None, FONT_BOLD, 7.5),
        ("last_bill", ["No.", "and", "date"], (270, 290), None, FONT, 7.5),
        ("agreement", ["Reference", "to", "agreement", "No."], (285, 305), None, FONT_SERIF, 7.5),
        ("commence", ["Date", "of", "written", "order", "to", "commence", "work"], (298, 320), None, FONT, 7.5),
        ("complete", ["Date", "of", "actual", "completion", "of", "work"], (312, 332), None, FONT, 7.5),
    ]

    # label rectangles, left to right, needed to bound value regions
    labels = {}
    for name, tokens, band, x_max, font, size in specs:
        rect = _find_run(page, tokens, band, x_max)
        if rect:
            labels[name] = rect

    order = ["invoice_no", "invoice_date", "po_number", "vendor_code"]
    right = page.rect.width - 16

    def next_label_x(current, candidates, default):
        for candidate in candidates:
            rect = labels.get(candidate)
            if rect and rect.x0 > current.x1 + 5:
                return rect.x0 - 3
        return default

    for name, tokens, band, x_max, font, size in specs:
        rect = labels.get(name)
        if not rect:
            continue
        if name == "invoice_no":
            x1 = next_label_x(rect, ["invoice_date"], rect.x1 + 100)
        elif name == "invoice_date":
            x1 = next_label_x(rect, ["po_number"], rect.x1 + 100)
        elif name == "po_number":
            x1 = next_label_x(rect, ["vendor_code"], rect.x1 + 90)
        elif name == "vendor_code":
            x1 = right
        elif name == "division":
            x1 = next_label_x(rect, ["sub_division"], 510)
        elif name == "sub_division":
            x1 = right
        elif name == "voucher_no":
            x1 = next_label_x(rect, ["voucher_date"], 335)
        elif name == "voucher_date":
            x1 = right
        elif name == "work":
            x1 = right
        else:
            x1 = right
        value_box = (rect.x1 + 2, rect.y0 - 2, x1, rect.y1 + 2)
        fields[name] = {
            "label": rect,
            "value_box": value_box,
            "anchor_x": rect.x1 + 6,
            "anchor_top": rect.y0,
            "font": font,
            "size": size,
        }

    if not all(k in fields for k in ("invoice_no", "invoice_date", "vendor_code", "contractor", "work")):
        return {}

    # Bound the work-description block: it must stop before the "1.Stock"
    # / "Purpose of supply" rows so those static labels are never touched.
    work_stop = _find_run(page, ["1.''Stock''"]) or _find_run(page, ["Purpose", "of", "supply"], (225, 260))
    if work_stop:
        work_info = fields["work"]
        x0, y0, x1, _ = work_info["value_box"]
        work_info["value_box"] = (x0, fields["work"]["label"].y0 - 12, x1, work_stop.y0 - 2)

    # capture original value anchors so new text lands exactly where the old did
    _capture_anchors(page, fields)
    return fields


def _capture_anchors(page, fields):
    words = _words(page)
    for name, info in fields.items():
        label = info["label"]
        left = label.x1 + 3
        right = info["value_box"][2]
        if name == "work":
            y0 = info["value_box"][1]
            y1 = info["value_box"][3]
        else:
            y0 = label.y0 - 8
            y1 = label.y1 + 8
        matches = [
            w for w in words
            if w[0] >= left - 1 and w[2] <= right + 3 and w[1] >= y0 and w[3] <= y1
        ]
        if not matches:
            continue
        matches.sort(key=lambda w: (round(w[1], 0), w[0]))
        info["anchor_x"] = min(w[0] for w in matches)
        info["anchor_top"] = min(w[1] for w in matches)
        bottom = max(w[3] for w in matches) + 2
        if name != "work":
            info["value_box"] = (left, min(w[1] for w in matches) - 2, right, bottom)


# --------------------------------------------------------------------------- #
# rendering
# --------------------------------------------------------------------------- #
def _redact(page, rects):
    for rect in rects:
        page.add_redact_annot(pymupdf.Rect(rect))
    if rects:
        page.apply_redactions(
            images=pymupdf.PDF_REDACT_IMAGE_NONE,
            graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
            text=pymupdf.PDF_REDACT_TEXT_REMOVE,
        )


def _draw_header(page, fields, payload):
    values = {
        "invoice_no": payload.get("invoice_no"),
        "invoice_date": payload.get("invoice_date"),
        "po_number": payload.get("po_number"),
        "vendor_code": payload.get("vendor_code"),
        "division": payload.get("division"),
        "sub_division": payload.get("sub_division"),
        "voucher_no": payload.get("voucher_no"),
        "voucher_date": payload.get("voucher_date"),
        "contractor": payload.get("contractor_name"),
        "serial": payload.get("bill_serial"),
        "last_bill": payload.get("last_bill_ref"),
        "agreement": payload.get("agreement_ref"),
        "commence": payload.get("commencement_date"),
        "complete": payload.get("completion_date"),
    }
    for name, info in fields.items():
        if name == "work":
            continue
        text = values.get(name)
        if text in (None, ""):
            continue
        x0, _, x1, _ = info["value_box"]
        _draw(page, info["anchor_x"], info["anchor_top"], text,
              info["size"], info["font"], max_width=x1 - info["anchor_x"])

    work = fields.get("work")
    if work:
        x0, _, x1, y1 = work["value_box"]
        lines = _wrap(payload.get("name_of_work"), FONT_BOLD, 7.7, x1 - work["anchor_x"])
        max_lines = max(1, int((y1 - work["anchor_top"]) / 9.5))
        for index, line in enumerate(lines[:max_lines]):
            _draw(page, work["anchor_x"], work["anchor_top"] + index * 9.5, line,
                  7.7, FONT_BOLD, max_width=x1 - work["anchor_x"])


def _draw_items(page, columns, rows, items):
    col = columns
    unit_x = col[0] + 3
    qty_center = (col[1] + col[2]) / 2.0
    desc_left = col[2] + 1.5
    rate_right = col[4] - 1.3
    rate_paise = col[4] + 2.6
    upto_right = col[6] - 1.2
    upto_paise = col[6] + 3.9
    since_right = col[8] - 1.1
    since_paise = col[8] + 6.2
    remarks_left = col[9] + 2
    remarks_width = col[10] - remarks_left - 2
    desc_width = col[3] - desc_left - 3

    for index, (top, bottom) in enumerate(rows):
        if index >= len(items):
            break
        item = items[index]
        height = bottom - top
        mid = (top + bottom) / 2.0
        unit = (item.get("unit") or "").strip()
        qty = _quantity(item.get("quantity"))
        serial = str(item.get("sl_no") or "").strip()
        description = (item.get("description") or "").strip()
        remarks = (item.get("remarks") or "").strip()

        _draw(page, unit_x, mid - 4, unit, 7.2, FONT)
        _draw(page, qty_center, mid - 4, qty, 7.2, FONT, align="center")

        desc_lines = _wrap(description, FONT, 7.2, desc_width) if description else []
        block = (1 if serial else 0) + max(1, len(desc_lines))
        block_h = block * 9.0
        start = mid - block_h / 2.0
        cursor = start
        if serial:
            _draw(page, desc_left, cursor, f"SL No - {serial}", 7.2, FONT)
            cursor += 9.0
        for line in desc_lines or [""]:
            _draw(page, desc_left, cursor, line, 7.2, FONT, max_width=desc_width)
            cursor += 9.0

        amount_top = mid - 4
        rate_rs, rate_paise_val = _money_parts(item.get("rate"))
        _draw(page, rate_right, amount_top, rate_rs, 7.2, FONT, align="right")
        _draw(page, rate_paise, amount_top, rate_paise_val, 7.2, FONT)
        upto_rs, upto_paise_val = _money_parts(item.get("amount"))
        _draw(page, upto_right, amount_top, upto_rs, 7.2, FONT, align="right")
        _draw(page, upto_paise, amount_top, upto_paise_val, 7.2, FONT)
        since = item.get("since", item.get("since_previous"))
        if since not in (None, ""):
            since_rs, since_paise_val = _money_parts(since)
            _draw(page, since_right, amount_top, since_rs, 7.2, FONT, align="right")
            _draw(page, since_paise, amount_top, since_paise_val, 7.2, FONT)
        if remarks:
            _draw(page, remarks_left, amount_top, remarks, 7.2, FONT, max_width=remarks_width)


def _draw_totals(page, columns, totals, payload):
    col = columns
    upto_right = col[6] - 1.2
    upto_paise = col[6] + 3.9
    grand, cgst, sgst, total, words = totals

    def cell(value, top, size):
        rs, paise = _money_parts(value)
        _draw(page, upto_right, top, rs, size, FONT_BOLD, align="right")
        _draw(page, upto_paise, top, paise, size, FONT_BOLD)

    cell(payload.get("work_total"), grand[0] + 2, 8.8)
    cell(payload.get("cgst_amount"), cgst[0] + 2, 7.2)
    cell(payload.get("sgst_amount"), sgst[0] + 2, 7.2)
    cell(payload.get("bill_total"), total[0] + 1, 8.8)
    _draw(page, col[0] + 101, words[0] + 3, payload.get("amount_in_words"), 7.7,
          FONT_SERIF, max_width=col[-1] - col[0] - 110)


def _geometry(page):
    scheduled = _find_run(page, ["Scheduled", "for", "the", "work"])
    band_top = scheduled.y1 + 1 if scheduled else 426.9
    seps = _desc_separators(page, band_top - 1, page.rect.height - 40)
    if len(seps) < 5:
        seps = [426.1, 451.0, 480.8, 512.8, 550.9, 579.5, 609.4, 639.2, 666.6,
                676.8, 687.1, 696.5, 706.8, 718.0, 738.8]
    item_edges = [band_top] + [value for value in seps if value > band_top]
    item_count = 8
    item_rows = [(item_edges[i], item_edges[i + 1]) for i in range(min(item_count, len(item_edges) - 1))]
    item_bottom = item_rows[-1][1] if item_rows else band_top
    # the grid leaves one blank spacer row between the last item and the
    # "Grand Total" band, so skip that first boundary.
    after = [value for value in seps if value > item_bottom + 0.5]
    fallback = [676.8, 687.1, 696.5, 706.8, 718.0, 738.8]
    edges = after[:6] if len(after) >= 6 else fallback
    totals = [(edges[i], edges[i + 1]) for i in range(5)]
    columns = _long_verticals(page, item_rows[0][0], item_bottom)
    if len(columns) < 9:
        columns = [17.8, 50.6, 117.4, 316.0, 352.5, 365.8, 419.2, 435.0, 476.1, 493.9, 577.2]
    return columns, item_rows, totals


def _draw_continuation(page, columns, start_y, bottom_y, items):
    if not items:
        return []
    row_height = 30.0
    capacity = max(0, int((bottom_y - start_y) // row_height))
    count = min(len(items), capacity)
    rows = []
    for index in range(count):
        top = start_y + index * row_height
        rows.append((top, top + row_height))
        if index < count - 1:
            page.draw_line((columns[0], top + row_height), (columns[-1], top + row_height),
                           color=INK, width=0.5)
    _draw_items(page, columns, rows, items[:count])
    return items[count:]


def build_mb_bill_from_template(payload, template_path):
    """Return a BytesIO with the original template filled in for ``payload``."""
    doc = pymupdf.open(str(template_path))
    if doc.page_count == 0:
        raise ValueError("MB Bill template has no pages")

    first = doc[0]
    fields = _header_fields(first)
    columns, item_rows, totals = _geometry(first)

    redactions = []
    if fields:
        for info in fields.values():
            redactions.append(info["value_box"])
    if item_rows:
        redactions.append((columns[0] - 2, item_rows[0][0] - 1, columns[-1] + 2, item_rows[-1][1] + 1))
    totals_top = totals[0][0]
    # only clear the numeric cells (rate/up-to-date/since columns); keep the
    # static "Grand Total-" / "Total Bill Value Rs:-" labels untouched.
    number_left = columns[5] + 2
    redactions.append((number_left, totals_top - 1, columns[-1] + 2, totals[-1][1] + 1))
    redactions.append((columns[0], totals[-1][0] - 1, columns[-1] + 2, totals[-1][1] + 1))
    _redact(first, redactions)

    if fields:
        _draw_header(first, fields, payload)

    items = list(payload.get("items") or [])
    _draw_items(first, columns, item_rows, items[:len(item_rows)])
    _draw_totals(first, columns, totals, payload)

    remaining = items[len(item_rows):]
    if remaining and doc.page_count > 1:
        page2 = doc[1]
        start = 224.0
        remaining = _draw_continuation(page2, columns, start, page2.rect.height - 60, remaining)
    if remaining and doc.page_count > 2:
        page3 = doc[2]
        _draw_continuation(page3, columns, 224.0, 585.0, remaining)

    buffer = io.BytesIO()
    doc.save(buffer, garbage=3, deflate=True)
    doc.close()
    buffer.seek(0)
    return buffer
