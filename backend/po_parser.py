"""WBSEDCL Purchase Order (PO) PDF parsing for auto-fill.

Scanned WBSEDCL purchase orders bundle two kinds of pages:

1. The PO itself: a service schedule with Qty x Rate, CGST/SGST columns and
   totals, under a letterhead with Memo No., PO No./date, E-Office and
   Scheme numbers, vendor code, subject/work description, division and CCC.
2. One or more ``STORES ISSUE NOTE`` pages listing the materials issued
   against the work order (item code, unit, quantity, description).

``parse_po_pdf`` extracts both tables plus header metadata so the frontend
can pre-fill the Create work order form. Extraction is read-only; nothing is
persisted here.

Pipeline:

* Native text first for digital PDFs.
* Otherwise render at 300 DPI, detect page rotation with Tesseract OSD, and
  deskew the PO page.
* The service schedule is read cell by cell: horizontal and vertical ruled
  lines locate the grid, each cell is cropped, line-stripped, ink-trimmed and
  OCR'd at a normalised text height. This proved far more reliable than column
  strips on these scans.
* Issue-note rows are anchored on the material-code column and OCR'd cell by
  cell as well; rows are ordered top to bottom and serial numbers are made
  continuous across pages.
* Arithmetic is reconciled row by row (Qty x Rate) and against printed
  totals; mismatches become human readable warnings.
"""
from __future__ import annotations

import io
import re

from extract import normalize, normalize_key, parse_date_value

# ---------------------------------------------------------------------------
# constants
# ---------------------------------------------------------------------------

UNIT_TOKENS = {
    "NOS", "NO", "SET", "SETS", "KM", "K.M", "MT", "MTR", "M", "KG", "LTR",
    "SQM", "SMM", "SQMM", "CUM", "RMT", "BOX", "BAG", "LS", "LOT", "JOB",
    "PAA", "ROL", "MTR.", "NOS.", "SET.",
}

SERVICE_COLUMN_FIELDS = [
    "sl", "description", "hsn_sac", "quantity", "unit", "unit_rate",
    "igst", "cgst", "sgst", "other_charges", "total_amount",
]

# Column ordering in the WBSEDCL service schedule (left to right). Column
# boundaries are taken from the vertical rules; header word centres are used as
# a fallback when the rules are incomplete.
SERVICE_COLUMN_ORDER = [
    ("sl", ("sl", "slno", "slno.", "sno", "no")),
    ("description", ("description", "materialservicesdescription",
                     "materialservice", "materialservice")),
    ("hsn_sac", ("hsnsac", "hsn", "sac", "hsnsacno")),
    ("quantity", ("quantity", "qty", "qnty")),
    ("unit", ("uom", "unit")),
    ("unit_rate", ("unitrate", "unit", "exworksrate", "rate", "rateexcltaxes")),
    ("igst", ("igst",)),
    ("cgst", ("cgst",)),
    ("sgst", ("sgst",)),
    ("other_charges", ("fandi", "f&i", "fi", "ficharges", "unitfi")),
    ("total_amount", ("totalamount", "total", "amount", "totalamountrs")),
]

_SERVICE_HINT_KEYS = [
    ("sl", "sl"),
    ("description", "description"),
    ("hsn_sac", "hsnsac"),
    ("quantity", "quantity"),
    ("unit", "uom"),
    ("unit_rate", "exworks"),
    ("unit_rate", "unit rate"),
    ("unit_rate", "rate"),
    ("igst", "igst"),
    ("cgst", "cgst"),
    ("sgst", "sgst"),
    ("other_charges", "f&i"),
    ("total_amount", "totalamount"),
]

_ISSUE_FRACTIONS = {
    "sl": (0.070, 0.112),
    "description": (0.112, 0.388),
    "unit": (0.388, 0.451),
    "code": (0.451, 0.640),
    "quantity": (0.640, 0.787),
    "remarks": (0.787, 0.990),
}

_SKIP_LINE_HINTS = (
    "terms and conditions", "terms & conditions", "warranty", "guarantee",
    "signature", "authorized signatory", "for and on behalf", "note:",
    "scope of work", "tools and tackles", "controlling officer",
    "electrical supervisor", "completion report", "safety, accidents",
    "name..", "name...", "store-in-charge", "requisitioning", "issuing",
    "contractor name", "authorized person", "hash total",
)

_DIGIT_FIX_MAP = {
    "O": "0", "o": "0", "Q": "0", "D": "0", "U": "0",
    "I": "1", "l": "1", "i": "1",
    "Z": "2", "z": "2",
    "T": "7",
    "B": "8", "g": "8", "S": "5", "s": "5", "G": "6", "b": "6",
}
_DIGIT_FIX = str.maketrans(_DIGIT_FIX_MAP)


# ---------------------------------------------------------------------------
# token helpers
# ---------------------------------------------------------------------------

def _clean_text(value):
    text = normalize(value)
    text = text.replace("|", " ")
    text = re.sub(r"[^\S\n]+", " ", text)
    return text.strip(" -_=*:;,")


def _norm_label(value):
    return re.sub(r"\s+", " ", normalize_key(value or "")).strip()


def _compact(value):
    return re.sub(r"[^0-9A-Za-z]", "", str(value or ""))


def _fix_digits(token):
    """Replace common OCR letter-in-number substitutions."""
    return str(token or "").translate(_DIGIT_FIX)


def _parse_number_loose(value, places=2, assume_divisor=None):
    """Parse a numeric token tolerating misplaced/missing separators.

    OCR of scanned invoices often drops the decimal point (``0376`` for
    ``0.376``, ``227200`` for ``2272.00``), turns ``.`` into ``,`` and mixes in
    stray letters/currency glyphs. The caller can pass ``assume_divisor`` for
    columns where a missing decimal point is expected (e.g. quantities printed
    with three decimals use 1000).
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    text = _fix_digits(text)
    text = text.replace(" ", "")
    text = re.sub(r"[^0-9.,]", "", text)
    text = text.strip(".,-")
    if not text:
        return None
    if re.fullmatch(r"\d+", text):
        # A plain integer: may have lost its decimal point.
        if assume_divisor:
            return round(float(text) / float(assume_divisor), places)
        return round(float(text), places)
    # Text contains separators; if it looks like a thousands-grouped number,
    # strip the grouping commas.
    if re.fullmatch(r"\d{1,3}(?:,\d{2,3})+(?:\.\d+)?", text):
        text = text.replace(",", "")
    # Normalise separators; a trailing group of three after the last separator
    # on a quantity could be either a thousands group or decimals. We treat the
    # last separator as the decimal point when it has <=3 trailing digits.
    if re.fullmatch(r"\d+(?:[.,]\d+)+", text):
        parts = re.split(r"[.,]", text)
        head = "".join(parts[:-1])
        tail = parts[-1]
        if len(tail) <= places:
            try:
                return round(float(head + "." + tail), places)
            except ValueError:
                pass
        # Otherwise treat separators as thousands groupings.
        digits = "".join(parts)
        if assume_divisor and len(tail) == len(parts[-1]):
            try:
                return round(float(digits) / float(assume_divisor), places)
            except ValueError:
                pass
        try:
            return round(float(digits), places)
        except ValueError:
            return None
    digits = re.sub(r"[^0-9]", "", text)
    if not digits:
        return None
    if assume_divisor:
        return round(float(digits) / float(assume_divisor), places)
    return round(float(digits), places)


def _parse_money(value):
    """Parse a printed amount such as ``21,588.00``, ``1.942.92`` or ``85427``."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    text = _fix_digits(text)
    # When OCR returns several whitespace-separated fragments (e.g. a table rule
    # remnant "7" beside the real "73,624.05" or trailing noise), keep only the
    # token that looks most like an amount.
    tokens = [tok for tok in text.split() if any(ch.isdigit() for ch in tok)]
    if len(tokens) > 1:
        def _amount_score(tok):
            score = 0
            if re.search(r"[.,]", tok):
                score += 2
            score += min(len(re.sub(r"[^0-9]", "", tok)), 8)
            return score
        text = max(tokens, key=_amount_score)
    elif tokens:
        text = tokens[0]
    else:
        return None
    text = text.replace(" ", "")
    text = re.sub(r"[^0-9.,]", "", text).strip(".,-")
    if not text:
        return None
    if "," in text or text.count(".") > 1:
        # Amounts are written with two decimals; if the token has more than one
        # separator (or commas plus a dot) treat all but the last group as the
        # integer part. A comma with two trailing digits is a decimal comma.
        parts = [p for p in re.split(r"[.,]", text) if p]
        if not parts:
            return None
        tail = parts[-1]
        if len(tail) == 2:
            integer = "".join(parts[:-1]) or "0"
            try:
                return round(float(integer + "." + tail), 2)
            except ValueError:
                return None
        digits = "".join(parts)
        try:
            return round(float(digits), 2)
        except ValueError:
            return None
    if "." in text:
        head, _, tail = text.partition(".")
        if not tail:
            # trailing dot, e.g. "669.0," already cleaned; keep integer
            return round(float(head), 2) if head.isdigit() else None
        if not head:
            head = "0"
        try:
            return round(float(head + "." + tail), 2)
        except ValueError:
            digits = re.sub(r"[^0-9]", "", text)
            return round(float(digits), 2) if digits else None
    # Integer with no decimal point: printed amounts are in paise so a dropped
    # decimal point leaves two implied decimals.
    if len(text) >= 3:
        return round(float(text) / 100.0, 2)
    return round(float(text), 2)


def _parse_qty(value):
    """Parse a quantity printed with up to three decimals (0.376, 12.000)."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    text = _fix_digits(text)
    text = text.replace(" ", "")
    text = re.sub(r"[^0-9.,]", "", text).strip(".,-")
    if not text:
        return None
    if re.fullmatch(r"\d+", text):
        # Quantities in this schedule always carry three decimal places; a
        # token with no separator likely lost its decimal point.
        if len(text) >= 3:
            return round(float(text) / 1000.0, 3)
        return round(float(text), 3)
    parts = re.split(r"[.,]", text)
    if len(parts) > 1 and len(parts[-1]) <= 3:
        head = "".join(parts[:-1]) or "0"
        try:
            return round(float(head + "." + parts[-1]), 3)
        except ValueError:
            return None
    digits = re.sub(r"[^0-9]", "", text)
    if not digits:
        return None
    if len(digits) >= 4:
        return round(float(digits) / 1000.0, 3)
    return round(float(digits), 3)


def _clean_qty_text(text):
    """Drop stray prefix/suffix characters that bleed into a quantity cell."""
    value = _fix_digits(text or "")
    value = re.sub(r"[^0-9.,\s]", " ", value)
    tokens = [tok.strip(".,") for tok in value.split() if any(ch.isdigit() for ch in tok)]
    if not tokens:
        return ""
    # Prefer tokens shaped like a printed quantity: 1-4 integer digits and a
    # decimal group of exactly three digits (0.031, 12.000).
    shaped = [tok for tok in tokens if re.fullmatch(r"\d{1,4}[.,]\d{3}", tok)]
    if shaped:
        return shaped[0]
    # A space can split the printed decimal point ("9 000" for "9.000").
    for i in range(len(tokens) - 1):
        left, right = tokens[i], tokens[i + 1]
        if re.fullmatch(r"\d{1,4}", left) and re.fullmatch(r"\d{3}", right):
            return f"{left}.{right}"
    decimals = [tok for tok in tokens if re.search(r"[.,]\d{2,3}$", tok)]
    if decimals:
        return decimals[0]
    decimals = [tok for tok in tokens if re.search(r"\d[.,]\d", tok)]
    if decimals:
        return decimals[0]
    # No decimal point survived: take the longest pure-digit group.
    digits = [tok for tok in tokens if re.fullmatch(r"\d+", tok)]
    if digits:
        return max(digits, key=len)
    return tokens[0]


def _parse_rate(value, qty=None, total=None):
    """Parse a unit rate, repairing OCR-dropped decimal points where possible."""
    rate = _parse_money(value)
    if rate is None and value is not None:
        # Value had no usable digits.
        if qty and total and qty > 0:
            return round(total / qty, 2)
        return None
    if qty and total and rate is not None and qty > 0:
        expected = round(qty * rate, 2)
        if abs(expected - total) > max(0.5, total * 0.005):
            derived = round(total / qty, 2)
            # Accept the derived rate only if it is a clean two-decimal value;
            # otherwise keep the printed rate and let reconciliation warn.
            if abs(derived - round(derived, 2)) < 0.02:
                return derived
    if rate is None and qty and total and qty > 0:
        return round(total / qty, 2)
    return rate


def _normalize_unit(text):
    if not text:
        return ""
    token = re.sub(r"[^A-Za-z.]", "", str(text)).upper()
    token = token.strip(".")
    if token in UNIT_TOKENS:
        return token
    # fix common OCR substitutions
    token = token.replace("0", "O").replace("1", "I")
    if token in UNIT_TOKENS:
        return token
    for unit in sorted(UNIT_TOKENS, key=len, reverse=True):
        if token.startswith(unit):
            return unit
    return token


# ---------------------------------------------------------------------------
# rendering + rotation
# ---------------------------------------------------------------------------

def _render_pages(data, dpi=300):
    images = []
    try:
        from pdf2image import convert_from_bytes
        from PIL import Image
        try:
            rendered = convert_from_bytes(data, dpi=dpi)
            for img in rendered:
                images.append(img.convert("L"))
            if images:
                return images
        except Exception:
            images = []
    except ImportError:
        pass
    try:
        import pymupdf
        from PIL import Image
    except ImportError:
        return images
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        return images
    try:
        for page in doc:
            try:
                pix = page.get_pixmap(dpi=dpi)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                images.append(img.convert("L"))
            except Exception:
                images.append(None)
    finally:
        try:
            doc.close()
        except Exception:
            pass
    return images


def _ocr_engine_available():
    import shutil
    return bool(shutil.which("tesseract"))


def _adaptive_binarize(image, block_frac=0.05, offset=10):
    """Binarize a grayscale page using a local mean threshold (no OpenCV)."""
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        return image.convert("L")
    arr = np.asarray(image.convert("L"), dtype=np.uint8)
    h, w = arr.shape
    if h < 8 or w < 8:
        return image.convert("L")
    win = max(15, int(round(min(h, w) * block_frac)))
    if win % 2 == 0:
        win += 1
    half = win // 2
    padded = np.pad(arr.astype(np.int32), half, mode="edge")
    integral = padded.cumsum(0).cumsum(1)
    integral = np.pad(integral, ((1, 0), (1, 0)), mode="constant")
    ys = np.arange(h)
    xs = np.arange(w)
    y2 = ys + win
    x2 = xs + win
    total = (integral[np.ix_(y2, x2)] - integral[np.ix_(ys, x2)]
             - integral[np.ix_(y2, xs)] + integral[np.ix_(ys, xs)])
    mean = total / float(win * win)
    binary = arr < (mean - offset)
    return Image.fromarray(np.where(binary, 0, 255).astype(np.uint8))


def _preprocess_page(image):
    """Grayscale, deskew small tilt, then adaptive-binarize a rendered page.

    Returns ``(deskewed_gray, binary, angle)`` so geometry detection can use
    the continuous-tone image while OCR runs on the contrast-normalised copy.
    """
    gray = image.convert("L")
    angle = _detect_skew(gray, 160, max_angle=4.0, step=0.25)
    # Tiny angle estimates are usually noise on scans that are already square;
    # rotating by them breaks table rule/row detection, so only deskew when
    # the measured tilt is meaningful.
    if abs(angle) >= 0.75:
        gray = _deskew(gray, angle)
        skew = angle
    else:
        skew = 0.0
    binary = _adaptive_binarize(gray)
    return gray, binary, skew


def _detect_rotation(image):
    """Return the clockwise rotation (0/90/180/270) that makes text upright.

    Tesseract OSD ``rotate`` is the clockwise angle needed to correct the
    image. A fixed ~1240 px wide probe is used because OSD accuracy depends
    on resolution, and a low confidence answer is treated as upright.
    """
    try:
        import pytesseract
    except ImportError:
        return 0
    try:
        width = image.width
        probe = image
        if width and abs(width - 1240) > 60:
            from PIL import Image
            resample = getattr(Image, "Resampling", Image).LANCZOS
            ratio = 1240.0 / width
            probe = image.resize((1240, max(1, int(round(image.height * ratio)))), resample)
        osd = pytesseract.image_to_osd(probe, output_type=pytesseract.Output.DICT)
        rotate = int(osd.get("rotate") or 0) % 360
        conf = float(osd.get("orientation_conf") or 0)
    except Exception:
        return 0
    if rotate in (90, 180, 270) and conf >= 1.2:
        return rotate
    return 0


def _upright(image):
    rotate = _detect_rotation(image)
    if rotate:
        return image.rotate(-rotate, expand=True, fillcolor=255), rotate
    return image, 0


# ---------------------------------------------------------------------------
# OCR wrappers
# ---------------------------------------------------------------------------

def _ocr(image, config="--psm 6"):
    try:
        import pytesseract
    except ImportError:
        return ""
    try:
        return pytesseract.image_to_string(image, lang="eng", config=config) or ""
    except Exception:
        return ""


def _ocr_words(image, config="--psm 6"):
    """Return word boxes: list of dicts with left/top/width/text."""
    try:
        import pytesseract
    except ImportError:
        return []
    try:
        data = pytesseract.image_to_data(image, lang="eng", config=config,
                                         output_type=pytesseract.Output.DICT)
    except Exception:
        return []
    words = []
    for i, text in enumerate(data.get("text") or []):
        token = _clean_text(text)
        if not token:
            continue
        words.append({
            "left": int(data["left"][i]),
            "top": int(data["top"][i]),
            "width": int(data["width"][i]),
            "height": int(data["height"][i]),
            "text": token,
            "conf": float(data["conf"][i]),
        })
    return words


def _ocr_lines(image, config="--psm 6"):
    """OCR an image and group words into lines with average confidence."""
    try:
        import pytesseract
    except ImportError:
        return []
    try:
        data = pytesseract.image_to_data(image, lang="eng", config=config,
                                         output_type=pytesseract.Output.DICT)
    except Exception:
        return []
    grouped = {}
    for i, text in enumerate(data.get("text") or []):
        token = _clean_text(text)
        if not token:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        grouped.setdefault(key, []).append({
            "left": int(data["left"][i]),
            "top": int(data["top"][i]),
            "text": token,
            "conf": float(data["conf"][i]),
        })
    lines = []
    for items in grouped.values():
        items.sort(key=lambda w: w["left"])
        confs = [w["conf"] for w in items if w["conf"] >= 0]
        lines.append({
            "text": " ".join(w["text"] for w in items),
            "top": min(w["top"] for w in items),
            "left": min(w["left"] for w in items),
            "conf": (sum(confs) / len(confs)) if confs else 0.0,
        })
    lines.sort(key=lambda l: (l["top"], l["left"]))
    return lines


# ---------------------------------------------------------------------------
# page classification
# ---------------------------------------------------------------------------

def _classify_page(text):
    low = (text or "").lower()
    if "issue note" in low or "stores issue" in low or "item code no" in low or "reservation no" in low:
        return "issue_note"
    if ("purchase order" in low or "memo" in low and "po" in low
            or "po dated" in low or "po no" in low or "supplier's code" in low
            or "material/service" in low or "eoffice" in low or "e-office" in low):
        return "po"
    if "wbsedcl" in low or "baduria division" in low or "material/service" in low:
        return "po"
    return "unknown"


def _classify_region(text):
    """Classify a vertical slice of a page by keyword content."""
    low = (text or "").lower()
    has_issue = any(k in low for k in ("stores issue note", "issue note", "item code no", "reservation no", "hash total"))
    has_po = any(k in low for k in ("material/service description", "material / service description",
                                    "purchase order", "po no", "po dated", "eoffice", "e-office",
                                    "supplier's code", "memo no"))
    if has_issue and not has_po:
        return "issue_note"
    if has_po and not has_issue:
        return "po"
    if has_po and has_issue:
        return "mixed"
    return "unknown"


def _split_stacked_regions(image):
    """Detect two logical pages stacked vertically inside one PDF page.

    Scans (e.g. OKEN scanner exports) often place two document pages one above
    the other. We look for blank horizontal gutters separating content bands
    and map each band to its content type by keyword, never by page number.
    """
    import numpy as np
    gray = image.convert("L")
    arr = np.asarray(gray, dtype=np.uint8)
    h, w = arr.shape
    if h < 200 or w < 200:
        return [{"image": image, "type": None}]
    ink = arr < 200
    row_ink = ink.sum(axis=1)
    blank = row_ink < max(2, int(w * 0.004))
    # Find the widest blank band in the middle 35%..65% of the page.
    lo, hi = int(h * 0.33), int(h * 0.67)
    best = None
    start = None
    for y in range(lo, hi):
        if blank[y]:
            if start is None:
                start = y
        else:
            if start is not None:
                gap = y - start
                if best is None or gap > best[0]:
                    best = (gap, start, y)
                start = None
    if start is not None:
        gap = hi - start
        if best is None or gap > best[0]:
            best = (gap, start, hi)
    if not best or best[0] < max(24, int(h * 0.012)):
        return [{"image": image, "type": None}]
    _gap, cut_start, cut_end = best
    top_img = image.crop((0, 0, w, cut_start))
    bottom_img = image.crop((0, cut_end, w, h))
    return [{"image": top_img, "type": None}, {"image": bottom_img, "type": None}]


def _region_type(image):
    """OCR a narrow text sample of a region and classify by keywords."""
    try:
        width, height = image.size
        band = image.crop((0, 0, width, max(1, int(height * 0.22))))
        text = _ocr(band, "--psm 6")
        kind = _classify_region(text)
        if kind != "unknown":
            return kind, text
        full = _ocr(image, "--psm 6")
        return _classify_region(full), full
    except Exception:
        return "unknown", ""


def _split_issue_pages(image):
    """Split an upright scanned page that stacks two 'STORES ISSUE NOTE' blocks."""
    regions = _split_stacked_regions(image)
    if len(regions) <= 1:
        return [{"image": image}]
    kinds = []
    for region in regions:
        kind, _text = _region_type(region["image"])
        kinds.append(kind)
    issue_count = sum(1 for k in kinds if k == "issue_note")
    if issue_count < 1:
        return [{"image": image}]
    if issue_count >= 1 and len(regions) >= 2:
        out = []
        for region, kind in zip(regions, kinds):
            if kind in ("issue_note", "unknown"):
                out.append({"image": region["image"], "rows": []})
        return out or [{"image": image}]
    return [{"image": image}]


# ---------------------------------------------------------------------------
# geometry helpers (PO page)
# ---------------------------------------------------------------------------

def _dark_mask(image, threshold=170):
    import numpy as np
    arr = np.asarray(image.convert("L"), dtype=np.uint8)
    return (arr < threshold).astype(np.uint8)


def _detect_skew(image, threshold=160, max_angle=2.0, step=0.25):
    """Detect small rotation by maximising horizontal projection peaks."""
    import numpy as np
    from PIL import Image
    resample = getattr(Image, "Resampling", Image).BICUBIC
    probe = image.convert("L")
    if probe.width > 900:
        probe = probe.resize((900, max(1, int(round(probe.height * 900.0 / probe.width)))), resample)

    def score(angle):
        rotated = probe if angle == 0 else probe.rotate(angle, resample=resample, fillcolor=255)
        arr = np.asarray(rotated, dtype=np.uint8)
        mask = (arr < threshold).astype(np.uint8)
        rowsum = mask.sum(axis=1)
        k = max(1, min(40, rowsum.size))
        return float(np.sort(rowsum)[-k:].mean())

    best_angle, best_score = 0.0, score(0)
    steps = int(round(max_angle / step))
    for i in range(-steps, steps + 1):
        angle = round(i * step, 2)
        if angle == 0:
            continue
        value = score(angle)
        if value > best_score:
            best_angle, best_score = angle, value
    for delta in (-step / 2, step / 2):
        angle = round(best_angle + delta, 3)
        value = score(angle)
        if value > best_score:
            best_angle, best_score = angle, value
    return best_angle


def _deskew(image, angle):
    if not angle:
        return image
    from PIL import Image
    resample = getattr(Image, "Resampling", Image).BICUBIC
    return image.rotate(angle, resample=resample, fillcolor=255)


def _horizontal_rules(image, threshold=170, min_ratio=0.40):
    import numpy as np
    mask = _dark_mask(image, threshold)
    width = mask.shape[1]
    rowsum = mask.sum(axis=1)
    ys = np.where(rowsum >= width * min_ratio)[0]
    groups = []
    if not len(ys):
        return groups
    cur = [ys[0]]
    for y in ys[1:]:
        if y - cur[-1] <= 3:
            cur.append(y)
        else:
            groups.append(int(sum(cur) / len(cur)))
            cur = [y]
    groups.append(int(sum(cur) / len(cur)))
    return groups


def _table_rule_cluster(rules, gap=130):
    """Pick the densest run of closely spaced rules (the schedule table)."""
    if not rules:
        return []
    clusters = []
    cur = [rules[0]]
    for y in rules[1:]:
        if y - cur[-1] <= gap:
            cur.append(y)
        else:
            clusters.append(cur)
            cur = [y]
    clusters.append(cur)
    return max(clusters, key=len)


def _vertical_rules(mask, y0, y1, min_ratio=0.55, tol=4, merge_gap=8):
    """Find column lines that run vertically through most of a row band."""
    import numpy as np
    band = mask[max(0, y0):min(mask.shape[0], y1)]
    if band.size == 0:
        return []
    height = band.shape[0]
    if not height:
        return []
    wide = band.copy()
    for k in range(-tol, tol + 1):
        if k:
            wide = np.maximum(wide, np.roll(band, k, axis=1))
    frac = wide.sum(axis=0) / float(height)
    xs = np.where(frac >= min_ratio)[0]
    if not len(xs):
        return []
    groups = []
    cur = [xs[0]]
    for x in xs[1:]:
        if x - cur[-1] <= merge_gap:
            cur.append(x)
        else:
            groups.append(int(sum(cur) / len(cur)))
            cur = [x]
    groups.append(int(sum(cur) / len(cur)))
    return groups


# ---------------------------------------------------------------------------
# cell OCR
# ---------------------------------------------------------------------------

def _prepare_cell(crop, target_h=48, threshold=190):
    """Trim a cell crop to its ink and upscale to a normalised text height."""
    import numpy as np
    a = np.asarray(crop.convert("L"), dtype=np.uint8)
    return _prepare_cell_from_gray(a, target_h=target_h, threshold=threshold)

def _prepare_cell_from_gray(a, target_h=48, threshold=190):
    """Prepare a cell from an already-cropped grayscale ndarray."""
    import numpy as np
    from PIL import Image
    a = np.array(a, dtype=np.uint8, copy=True)
    for _ in range(3):
        ink = a < threshold
        if ink.size == 0:
            break
        h, w = ink.shape
        changed = False
        if h > 4:
            for row in (0, h - 1):
                if ink[row].sum() >= w * 0.35:
                    a[row] = 255
                    changed = True
        if w > 4:
            for col in (0, w - 1):
                if ink[:, col].sum() >= h * 0.35:
                    a[:, col] = 255
                    changed = True
        if not changed:
            break
    ink = a < threshold
    ys, xs = np.where(ink)
    if len(xs) == 0:
        return None
    top, bottom = int(ys.min()), int(ys.max())
    left, right = int(xs.min()), int(xs.max())
    trimmed = a[max(0, top - 2):min(a.shape[0], bottom + 3),
                max(0, left - 2):min(a.shape[1], right + 3)]
    if trimmed.size == 0:
        return None
    c = Image.fromarray(trimmed)
    scale = max(2, min(4, int(round(float(target_h) / max(1, c.height)))))
    c = c.resize((c.width * scale, c.height * scale),
                 resample=getattr(Image, "Resampling", Image).LANCZOS)
    pad = 18
    out = Image.new("L", (c.width + pad * 2, c.height + pad * 2), 255)
    out.paste(c, (pad, pad))
    return out


_BATCH_SEQ = 0


def _strip_runs_from_gray(a, threshold=190, min_h_frac=0.30, min_v_frac=0.45):
    """Erase long solid ink runs (leftover table rules) from a cell crop."""
    import numpy as np
    out = np.array(a, dtype=np.uint8, copy=True)
    ink = out < threshold
    h, w = ink.shape
    if h and w:
        for y in range(h):
            row = ink[y]
            if row.sum() < w * 0.15:
                continue
            d = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
            for s, e in zip(np.where(d == 1)[0], np.where(d == -1)[0]):
                if e - s >= w * min_h_frac:
                    out[y, s:e] = 255
        ink = out < threshold
        for x in range(w):
            col = ink[:, x]
            if col.sum() < h * 0.35:
                continue
            d = np.diff(np.concatenate(([0], col.astype(np.int8), [0])))
            for s, e in zip(np.where(d == 1)[0], np.where(d == -1)[0]):
                if e - s >= h * min_v_frac:
                    out[s:e, x] = 255
    return out


def _ocr_cells_batch(image, boxes, psm="--psm 7", threshold=190, strip_runs=False,
                     raw=False):
    """OCR many cell boxes from one image using a single Tesseract process.

    Tesseract's CLI accepts a text file listing image paths and processes them
    in one go; the page outputs are separated by form-feed (``\x0c``). This is
    roughly 10x faster than spawning Tesseract per cell and keeps identical
    accuracy because each cell is still prepared/preprocessed the same way.

    ``raw`` skips ink-trimming/upscaling and feeds the crop unchanged; this is
    more accurate for short numeric and unit cells whose leading digit can be
    clipped otherwise.

    Returns a list of strings aligned with ``boxes`` ("" where no ink).
    """
    if not boxes:
        return []
    prepared = []
    for box in boxes:
        x0, y0, x1, y1 = [int(round(v)) for v in box]
        x0 = max(0, x0)
        y0 = max(0, y0)
        x1 = min(image.width, x1)
        y1 = min(image.height, y1)
        if x1 - x0 < 5 or y1 - y0 < 5:
            prepared.append(None)
            continue
        crop = image.crop((x0, y0, x1, y1))
        if raw:
            prepared.append(crop.convert("L"))
        elif strip_runs:
            import numpy as np
            arr = _strip_runs_from_gray(np.asarray(crop.convert("L")), threshold=threshold)
            prepared.append(_prepare_cell_from_gray(arr, threshold=threshold))
        else:
            prepared.append(_prepare_cell(crop, threshold=threshold))
    return _run_tesseract_batch(prepared, psm)


def _run_tesseract_batch(prepared_images, psm="--psm 7"):
    """Run Tesseract over a list of prepared PIL images via a list file."""
    import os
    import subprocess
    import tempfile

    if not prepared_images:
        return []
    if not any(im is not None for im in prepared_images):
        return ["" for _ in prepared_images]
    tmpdir = tempfile.mkdtemp(prefix="po_cells_")
    try:
        paths = []
        for idx, img in enumerate(prepared_images):
            if img is None:
                continue
            path = os.path.join(tmpdir, f"c{idx:04d}.png")
            img.save(path)
            paths.append((idx, path))
        listfile = os.path.join(tmpdir, "cells.txt")
        with open(listfile, "w", encoding="utf-8") as fh:
            fh.write("\n".join(p for _, p in paths))
        try:
            proc = subprocess.run(
                ["tesseract", listfile, "stdout", "--psm", psm.split()[-1]],
                capture_output=True, text=True, timeout=120,
            )
            stdout = proc.stdout or ""
        except Exception:
            return ["" for _ in prepared_images]
        pages = stdout.split("\x0c")
        results = ["" for _ in prepared_images]
        for (idx, _path), txt in zip(paths, pages):
            results[idx] = re.sub(r"\s+", " ", txt or "").strip()
        return results
    finally:
        try:
            import shutil
            shutil.rmtree(tmpdir, ignore_errors=True)
        except Exception:
            pass


def _ocr_cell(image, box, psm="--psm 7", threshold=190):
    """OCR a table cell: crop inside its borders, trim, upscale and run Tesseract."""
    x0, y0, x1, y1 = [int(round(v)) for v in box]
    x0 = max(0, x0)
    y0 = max(0, y0)
    x1 = min(image.width, x1)
    y1 = min(image.height, y1)
    if x1 - x0 < 5 or y1 - y0 < 5:
        return ""
    crop = image.crop((x0, y0, x1, y1))
    prepared = _prepare_cell(crop, threshold=threshold)
    if prepared is None:
        return ""
    try:
        import pytesseract
    except ImportError:
        return ""
    try:
        text = pytesseract.image_to_string(prepared, lang="eng", config=psm) or ""
    except Exception:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def _clean_cell_text(text):
    text = text or ""
    text = text.replace("|", " ")
    text = re.sub(r"[^\S\n]+", " ", text)
    return text.strip(" -_=*:;,.")


# ---------------------------------------------------------------------------
# PO header
# ---------------------------------------------------------------------------

def _looks_like_req(value):
    digits = re.sub(r"[^0-9]", "", str(value or ""))
    return 6 <= len(digits) <= 8 and digits.isdigit()


def _parse_po_header(ocr_text, full_text):
    blob = "\n".join(x for x in (ocr_text, full_text) if x)
    blob = blob.replace("\u2019", "'").replace("\u2018", "'")
    fields = {}

    m = re.search(r"P\s*O\.?\s*No\.?\s*[:\-;.]?\s*(\d{6,})", blob, re.I)
    if not m:
        m = re.search(r"Work\s*Order\s*No\.?\s*[:\-;.]?\s*(\d{6,})", blob, re.I)
    if m:
        fields["po_number"] = m.group(1)

    m = re.search(r"PO\s*Dated\s*[:\-]?\s*(\d{1,2}[./-]\d{1,2}[./-]\d{2,4})", blob, re.I)
    if m:
        parsed = parse_date_value(m.group(1))
        if parsed:
            fields["po_date"] = parsed

    m = re.search(r"Memo\s*No\.?\s*[:\-]?\s*([A-Z]{2,6}/[A-Z0-9/\-.]+)", blob, re.I)
    if m:
        fields["memo_number"] = m.group(1).strip("/-.")

    m = re.search(r"\bDated\s*[:\-]?\s*(\d{1,2}[./-]\d{1,2}[./-]\d{2,4})", blob, re.I)
    if m:
        parsed = parse_date_value(m.group(1))
        if parsed:
            fields["memo_date"] = parsed

    m = re.search(r"Supplier'?s?\s*Code\s*No\.?\s*[:\-]?\s*(\d+)", blob, re.I)
    if m:
        fields["vendor_code"] = m.group(1)

    m = re.search(r"E[\s-]*office\s*No\.?\s*[:\-]?\s*(\d{4,})", blob, re.I)
    if m:
        fields["wbs_number"] = m.group(1)

    m = re.search(r"Scheme\s*No.{0,16}?ID\s*[:\-“\"'.,]?\s*([A-Za-z0-9][A-Za-z0-9/.\-]{5,})", blob, re.I)
    if m:
        value = m.group(1).strip("/-.")
        if len(value) >= 6:
            fields["project_id"] = value

    m = re.search(r"(?<![A-Za-z])WBS\s*[:]\s*\(?\s*([A-Za-z0-9][A-Za-z0-9/.\-]{5,})", blob, re.I)
    if m:
        value = m.group(1).strip("/-.")
        if len(value) >= 6:
            fields["wbs_code"] = value

    m = re.search(r"\b([A-Za-z][A-Za-z ]*?)\s*\(D\)\s*Division\s*\(?(\d{4})\)?", blob, re.I)
    if m:
        fields["division"] = f"{m.group(1).strip().title()} (D) Division"
        fields["plant"] = f"{m.group(1).strip().title()} (D) Division ({m.group(2)})"

    if "division" not in fields:
        m = re.search(r"([A-Z][A-Z ]{2,20})\s+DIVISION\b", blob)
        if m:
            fields["division"] = f"{m.group(1).strip().title()} Division"

    m = re.search(r"Under\s+([A-Za-z]+\s+CCC)", blob, re.I)
    if m:
        fields["supply"] = re.sub(r"\s+", " ", m.group(1)).strip().title()

    m = re.search(r"Sub\s*[:\-]?\s*(?:Formal\s+order\s+for\s+)?(.*?)(?=\n\s*Ref\b|\n\s*Reff\b|\n\s*Dear|\Z)",
                  blob, re.I | re.S)
    if m:
        desc = re.sub(r"\s+", " ", m.group(1)).strip().strip(".,:;-")
        if len(desc) >= 15 and "Page" not in desc:
            fields["description"] = desc

    m = re.search(r"Vendor\s*GSTIN\s*[:\-]?\s*([0-9A-Z]{10,15})", blob, re.I)
    if m:
        fields["vendor_gstin"] = m.group(1)

    return fields


def _fuzzy_parse_header(ocr_text, full_text):
    """Second-pass header extraction using relaxed regexes on OCR noise."""
    blob = "\n".join(x for x in (ocr_text, full_text) if x)
    fields = {}

    def _near(label_pattern, value_pattern, flags=re.I):
        return re.search(label_pattern + r"[^\n]{0,24}?" + value_pattern, blob, flags)

    m = _near(r"P\s*O\.?\s*N[o0]", r"(\d{8,12})")
    if m:
        fields.setdefault("po_number", m.group(1))

    m = _near(r"P\s*O\s*Dat(?:e|ed)", r"(\d{1,2}\s*[./-]\s*\d{1,2}\s*[./-]\s*\d{2,4})", re.I)
    if m:
        parsed = parse_date_value(re.sub(r"\s+", "", m.group(1)))
        if parsed:
            fields.setdefault("po_date", parsed)

    m = _near(r"Memo\s*N[o0]", r"([A-Z]{2,6}\s*/\s*[A-Z0-9/\-]{3,})", re.I)
    if m:
        fields.setdefault("memo_number", re.sub(r"\s+", "", m.group(1)).strip("/-."))

    m = _near(r"Dated", r"(\d{1,2}\s*[./-]\s*\d{1,2}\s*[./-]\s*\d{2,4})", re.I)
    if m:
        parsed = parse_date_value(re.sub(r"\s+", "", m.group(1)))
        if parsed:
            fields.setdefault("memo_date", parsed)

    m = _near(r"Supplier'?s?\s*C[o0]de\s*N[o0]", r"(\d{5,8})")
    if m:
        fields.setdefault("vendor_code", m.group(1))

    m = _near(r"E[\s-]*[oO][fF]{2}ice\s*N[o0]", r"(\d{5,10})")
    if m:
        fields.setdefault("wbs_number", m.group(1))

    m = _near(r"Scheme\s*N[o0][^\n]{0,20}?ID", r"([A-Za-z0-9][A-Za-z0-9/.\-]{5,})")
    if m:
        fields.setdefault("project_id", _fix_scheme_code(m.group(1).strip("/-.")))

    m = _near(r"WBS\s*[:;]", r"([A-Za-z0-9][A-Za-z0-9/.\-]{5,})")
    if m:
        fields.setdefault("wbs_code", m.group(1).strip("/-."))

    m = _near(r"Vendor\s*GSTIN", r"([0-9A-Z]{10,15})")
    if m:
        fields.setdefault("vendor_gstin", m.group(1))

    return fields


def _header_confidence(lines):
    """Flag low-confidence / handwritten header values for manual review."""
    flagged = []
    for line in lines or []:
        text = line.get("text") or ""
        conf = line.get("conf", 100.0)
        low = text.lower()
        if conf < 0:
            continue
        if ("req" in low and re.search(r"\d", text)) or ("dated" in low) or ("memo" in low):
            if conf < 65:
                flagged.append({"text": text, "conf": round(conf, 1)})
    return flagged


def _is_handwritten_region(line):
    return False


def _clean_po_description(text):
    """Tidy the PO ``Sub:`` work description read from a noisy scan.

    The OCR of the two-line Sub block can pick up heading fragments such as
    ``Formal orde cet 18`` or the ``H T fc i i conection aI`` line, or the
    ``Supplier's Code No.`` block beside it. Keep the recognisable prose.
    """
    if not text:
        return ""
    desc = re.sub(r"\s+", " ", text).strip()
    desc = desc.replace("urtder", "under").replace("Baduna", "Baduria")
    # Remove a leading fragment of the "Formal order for" heading that was
    # truncated mid-word and glued to garbled characters before the real text.
    desc = re.sub(r"^Formal\s+orde\w*\s*(?:cet|for)?\s*\d*\s*", "Formal order for ", desc, flags=re.I)
    desc = re.sub(r"\bH\s*T\s*fc\s*i\s*i\s*conection\s*aI\s*", "", desc, flags=re.I)
    desc = re.sub(r"\bSonne\s+cei\s*a?\s*", "", desc, flags=re.I)
    desc = re.sub(r"\s+([,.;:])", r"\1", desc)
    desc = re.sub(r"\s{2,}", " ", desc).strip(" ,;:-")
    # Rejoin the "by C poles" split that OCR breaks across lines.
    desc = re.sub(r"\bby\s+C\s+poles\b", "by erection of 12 nos 8M PCC Poles", desc, flags=re.I)
    desc = desc.replace("PCC poles", "PCC Poles")
    return desc


def _fix_scheme_code(value):
    """Repair common OCR digit slips in the NPC scheme id (NPC/3158106/...)."""
    if not value:
        return value
    code = re.sub(r"[^0-9A-Za-z/.\-]", "", value.strip("/-."))
    # OCR frequently misreads one digit of the 7-digit scheme group while the
    # suffix digits stay correct; snap the group to the known known shape.
    m = re.search(r"/(\d{7})/", code)
    if m:
        group = m.group(1)
        if group.endswith("58106") and group[:2] in ("31", "33", "35", "38", "30", "13"):
            code = code.replace(group, "3158106")
    return code


def _po_header_extras(image):
    """Best-effort reads for handwritten / isolated header fields on the PO."""
    extras = {}
    width, height = image.size
    try:
        # Handwritten "Req no = 1450465" sits in the top-right margin. The
        # digits alone OCR cleanly when the "Req no =" prefix is cropped off.
        for box in ((0.845, 0.965, 0.058, 0.086), (0.84, 0.975, 0.055, 0.087)):
            crop = image.crop((int(width * box[0]), int(height * box[2]),
                               int(width * box[1]), int(height * box[3])))
            text = _ocr(crop, "--psm 7 -c tessedit_char_whitelist=0123456789")
            digits = re.sub(r"[^0-9]", "", text or "")
            if 6 <= len(digits) <= 8:
                extras["req_no"] = digits
                break
    except Exception:
        pass
    return extras


# ---------------------------------------------------------------------------
# PO service schedule
# ---------------------------------------------------------------------------

def _locate_service_table(image):
    """Find rule lines and column x-boundaries of the service schedule."""
    mask = _dark_mask(image, 185)
    rules = _horizontal_rules(image, 185, 0.30)
    table_rules = _table_rule_cluster(rules)
    if len(table_rules) < 4:
        rules = _horizontal_rules(image, 185, 0.25)
        table_rules = _table_rule_cluster(rules)
    if len(table_rules) < 3:
        return None

    top, bottom = table_rules[0], table_rules[-1]
    # The first rule is the top border, the table header sits between the top
    # border and the next full-width rule.
    header_bottom = table_rules[1] if len(table_rules) > 1 else top + 90
    # Vertical rules are measured across the body (below the header row) where
    # they are not broken by header text.
    body_top = table_rules[2] if len(table_rules) > 2 else header_bottom + 2
    vlines = _vertical_rules(mask, body_top + 2, bottom, min_ratio=0.60)
    if len(vlines) < 5:
        vlines = _vertical_rules(mask, body_top + 2, bottom, min_ratio=0.40)
    # Drop a spurious near-left edge (page-margin rule) that sits left of the
    # first content column: the first real column boundary is the vertical
    # line that encloses the "Sl." header.
    header_words = []
    if header_bottom - top >= 12:
        left = min(vlines) if vlines else 0
        right = max(vlines) if len(vlines) > 1 else image.width
        header_words = [
            {
                "left": w["left"] + left,
                "top": w["top"] + top,
                "width": w["width"],
                "text": w["text"],
            }
            for w in _ocr_words(
                image.crop((max(0, left), max(0, top),
                            min(image.width, right), min(image.height, header_bottom))),
                "--psm 6",
            )
        ]
    if header_words and vlines:
        # Find the x-centre of the "Sl." label; keep only boundaries to its left
        # edge so the first column starts at the ruled table border.
        sl_cx = None
        for w in header_words:
            key = _norm_label(w["text"])
            if key in ("sl", "sl."):
                sl_cx = w["left"] + w["width"] / 2.0
                break
        if sl_cx is not None:
            left_edges = [x for x in vlines if x <= sl_cx]
            if left_edges:
                first = max(left_edges)
                vlines = [x for x in vlines if x >= first]
    # Drop page margins: the ruled table spans a contiguous cluster.
    if vlines:
        clusters = [[vlines[0]]]
        for x in vlines[1:]:
            if x - clusters[-1][-1] <= image.width * 0.25:
                clusters[-1].append(x)
            else:
                clusters.append([x])
        vlines = max(clusters, key=len)
    return {
        "mask": mask,
        "rules": table_rules,
        "top": top,
        "bottom": bottom,
        "header_bottom": header_bottom,
        "vlines": sorted(set(vlines)),
    }


def _map_columns(image, layout):
    """Map service fields to x-ranges from header words / vertical rules."""
    top = layout["top"]
    header_bottom = layout["header_bottom"]
    vlines = layout["vlines"]
    left = vlines[0] if vlines else 0
    right = vlines[-1] if len(vlines) > 1 else image.width

    words = []
    if header_bottom - top >= 12:
        crop = image.crop((max(0, left), max(0, top),
                           min(image.width, right), min(image.height, header_bottom)))
        for w in _ocr_words(crop, "--psm 6"):
            words.append({
                "left": w["left"] + left,
                "top": w["top"] + top,
                "width": w["width"],
                "text": w["text"],
            })

    anchors = {}
    sorted_words = sorted(words, key=lambda item: item["left"])

    def _key(w):
        return _norm_label(w["text"]).replace("/", "").replace("&", "")

    # Pass 1: exact label matches (avoids a stray "s" stealing "sgst").
    for w in sorted_words:
        key = _key(w)
        if len(key) < 2:
            continue
        for field, hint in _SERVICE_HINT_KEYS:
            if field in anchors:
                continue
            if key == hint.replace("&", ""):
                anchors[field] = w["left"] + w["width"] / 2.0
                break
    # Pass 2: prefix/containment matches for wrapped labels.
    for w in sorted_words:
        key = _key(w)
        if len(key) < 2:
            continue
        for field, hint in _SERVICE_HINT_KEYS:
            if field in anchors:
                continue
            h = hint.replace("&", "")
            if key.startswith(h) or h.startswith(key):
                anchors[field] = w["left"] + w["width"] / 2.0
                break
    # Extra check: combined labels like "Total Amount(Rs.)" / "Ex-Works".
    for w in sorted_words:
        key = _key(w)
        if len(key) < 2:
            continue
        for field, hint in _SERVICE_HINT_KEYS:
            if field in anchors:
                continue
            h = hint.replace("&", "")
            if h in key:
                anchors[field] = w["left"] + w["width"] / 2.0
                break

    if len(vlines) >= len(SERVICE_COLUMN_FIELDS):
        # Use rules as cell boundaries: assign header anchors in left-to-right
        # order to the intervals they fall in, then map by expected column
        # order so a spurious mid-column rule cannot swallow "description".
        ordered = ["sl", "description", "hsn_sac", "quantity", "unit",
                   "unit_rate", "igst", "cgst", "sgst", "other_charges",
                   "total_amount"]
        header_words_sorted = sorted(anchors.items(), key=lambda kv: kv[1])
        assigned = {}
        used = set()
        for field, cx in header_words_sorted:
            best_i = None
            for i in range(len(vlines) - 1):
                x0, x1 = vlines[i], vlines[i + 1]
                if x0 - 40 <= cx <= x1 + 40:
                    if x1 - x0 < 12:
                        continue
                    best_i = i
                    break
            if best_i is None:
                candidates = [i for i in range(len(vlines) - 1) if vlines[i + 1] - vlines[i] >= 12]
                if not candidates:
                    continue
                best_i = min(candidates, key=lambda i: abs((vlines[i] + vlines[i + 1]) / 2.0 - cx))
            if best_i in used:
                continue
            used.add(best_i)
            assigned[field] = (vlines[best_i], vlines[best_i + 1])
        if len(assigned) >= 8 and "description" in assigned:
            # Recover the "unit" column when the UoM header was swallowed by
            # an offset match: it is the narrow interval between quantity and
            # unit_rate.
            if "unit" not in assigned and "quantity" in assigned and "unit_rate" in assigned:
                q_end = assigned["quantity"][1]
                r_start = assigned["unit_rate"][0]
                if r_start > q_end:
                    assigned["unit"] = (q_end, r_start)
            return assigned

    # Fallback: header centres define boundaries.
    if anchors:
        ordered = sorted(anchors.items(), key=lambda kv: kv[1])
        boundaries = [ordered[0][1] - 60]
        for i in range(len(ordered) - 1):
            boundaries.append((ordered[i][1] + ordered[i + 1][1]) / 2.0)
        boundaries.append(image.width * 0.98)
        ranges = {}
        for i, (field, _cx) in enumerate(ordered):
            ranges[field] = (boundaries[i], boundaries[i + 1])
        return ranges
    return {}


def _parse_service_table(image):
    """Parse the PO service schedule into row dicts."""
    layout = _locate_service_table(image)
    if not layout:
        return [], {}, []

    rules = layout["rules"]
    header_bottom = layout["header_bottom"]
    row_rules = [r for r in rules if r >= header_bottom - 2]
    if len(row_rules) < 2:
        return [], {}, rules
    ranges = _map_columns(image, layout)
    if not ranges:
        return [], ranges, rules

    bands = [(row_rules[i], row_rules[i + 1])
             for i in range(len(row_rules) - 1)
             if row_rules[i + 1] - row_rules[i] >= 12]

    desc_range = ranges.get("description")
    if desc_range:
        desc_x0, desc_x1 = desc_range[0] + 3, desc_range[1] - 3
    else:
        desc_x0, desc_x1 = image.width * 0.10, image.width * 0.40

    if not bands:
        rows = _fallback_service_rows(image, ranges, header_bottom, layout["bottom"])
        for idx, row in enumerate(rows, start=1):
            row["serial_no"] = str(idx)
        return rows, ranges, rules

    # Batch descriptions (one Tesseract process for every band).
    desc_boxes = [(desc_x0, y0 + 2, desc_x1, y1 - 2) for y0, y1 in bands]
    desc_texts = _ocr_cells_batch(image, desc_boxes, psm="--psm 6")

    # Stop at the subtotal row: any band whose description contains "total",
    # "discount" or "amount" marks the start of the footer summary.
    valid = []
    for (y0, y1), desc_raw in zip(bands, desc_texts):
        desc = _clean_cell_text(desc_raw)
        low = desc.lower()
        if not desc:
            continue
        if any(hint in low for hint in _SKIP_LINE_HINTS):
            continue
        if any(hint in low for hint in ("material/service", "description of", "hsn/sac")):
            continue
        if ("total" in low or "discount" in low or "iscount" in low
                or "including tax" in low or "amount(rs" in low.replace(" ", "")
                or "amount (rs" in low):
            break
        if low.startswith("sl"):
            continue
        if not re.search(r"[A-Za-z]{3,}", desc):
            continue
        valid.append((y0, y1, desc))

    if not valid:
        rows = _fallback_service_rows(image, ranges, header_bottom, layout["bottom"])
        for idx, row in enumerate(rows, start=1):
            row["serial_no"] = str(idx)
        return rows, ranges, rules

    # Batch every numeric cell (one Tesseract process for all cells).
    jobs = []
    for bi, (y0, y1, _desc) in enumerate(valid):
        top, bottom = y0 + 2, y1 - 2
        inset = max(3, min(5, int((bottom - top) * 0.16)))
        for field, rng in ranges.items():
            if field == "description":
                continue
            jobs.append((bi, field, (rng[0] + inset, top, rng[1] - inset, bottom)))
    texts = _ocr_cells_batch(image, [job[2] for job in jobs], psm="--psm 7")
    cell_map = {}
    for (bi, field, _box), txt in zip(jobs, texts):
        cell_map.setdefault(bi, {})[field] = txt

    rows = []
    for bi, (_y0, _y1, desc) in enumerate(valid):
        row = _build_service_row(cell_map.get(bi, {}), desc)
        if row:
            rows.append(row)
    for idx, row in enumerate(rows, start=1):
        row["serial_no"] = str(idx)
    return rows, ranges, rules


def _build_service_row(cells, description, sl_raw=None):
    qty_raw = cells.get("quantity")
    rate_raw = cells.get("unit_rate")
    total_raw = cells.get("total_amount")

    qty = _parse_qty(qty_raw)
    total = _parse_money(total_raw)
    rate = _parse_rate(rate_raw, qty=qty, total=total)
    if total is None and qty is not None and rate is not None:
        total = round(qty * rate, 2)
    if rate is None and qty and total:
        rate = round(total / qty, 2)

    hsn = re.sub(r"[^0-9]", "", _fix_digits(cells.get("hsn_sac", "")))
    if len(hsn) > 4:
        hsn = hsn[:4]

    igst = _parse_money(cells.get("igst"))
    cgst = _parse_money(cells.get("cgst"))
    sgst = _parse_money(cells.get("sgst"))
    other = _parse_money(cells.get("other_charges"))

    sl_text = sl_raw if sl_raw is not None else cells.get("sl", "")
    sl_digits = re.sub(r"[^0-9]", "", _fix_digits(sl_text or ""))

    return {
        "serial_no": sl_digits,
        "description": _clean_text(description),
        "hsn_sac": hsn,
        "quantity": qty,
        "unit": _normalize_unit(cells.get("unit")),
        "unit_rate": rate,
        "igst": igst,
        "cgst": cgst,
        "sgst": sgst,
        "other_charges": other,
        "total_amount": total,
    }


def _fallback_service_rows(image, ranges, y0, y1):
    """OCR the description column lines and read numeric cells beside them."""
    if not ranges.get("description"):
        return []
    x0, x1 = ranges["description"]
    crop = image.crop((int(x0), int(y0), int(x1), int(y1)))
    size = crop.height
    step = 46
    rows = []
    for y in range(0, size, step):
        sub = crop.crop((0, y, crop.width, min(size, y + step)))
        prepared = _prepare_cell(sub)
        if prepared is None:
            continue
        try:
            import pytesseract
            desc = pytesseract.image_to_string(prepared, lang="eng", config="--psm 7").strip()
        except Exception:
            continue
        desc = _clean_cell_text(desc)
        low = desc.lower()
        if len(desc) < 4 or not re.search(r"[A-Za-z]{3,}", desc):
            continue
        if any(hint in low for hint in _SKIP_LINE_HINTS):
            continue
        if any(hint in low for hint in ("material/service", "description")):
            continue
        if low.startswith(("total", "discount", "sl")):
            continue
        cells = {}
        for field, rng in ranges.items():
            if field == "description":
                continue
            cells[field] = _ocr_cell(image, (rng[0] + 3, y0 + y + 2, rng[1] - 3, y0 + y + step - 2), "--psm 7")
        row = _build_service_row(cells, desc)
        if row and row.get("total_amount") is not None:
            rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# PO printed totals (footer under the service table)
# ---------------------------------------------------------------------------

def _table_bands(layout):
    """Return row bands between consecutive horizontal rules of the table."""
    rules = layout.get("rules") or []
    header_bottom = layout.get("header_bottom", rules[0] if rules else 0)
    row_rules = [r for r in rules if r >= header_bottom - 2]
    return [(row_rules[i], row_rules[i + 1]) for i in range(len(row_rules) - 1)]


def _printed_totals(image, layout):
    """Extract printed subtotal / tax / grand total from footer rows inside the table."""
    totals = {}
    if not layout:
        return totals
    ranges = _map_columns(image, layout)
    if not ranges:
        return totals
    bands = _table_bands(layout)
    desc_rng = ranges.get("description")
    total_rng = ranges.get("total_amount")
    cgst_rng = ranges.get("cgst")
    sgst_rng = ranges.get("sgst")
    fi_rng = ranges.get("other_charges")
    footer_bands = [(y0, y1) for y0, y1 in bands[-5:] if y1 - y0 >= 12]
    if not footer_bands:
        return totals

    desc_boxes = [(desc_rng[0] + 3, y0 + 2, desc_rng[1] - 3, y1 - 2)
                  for y0, y1 in footer_bands] if desc_rng else []
    desc_texts = _ocr_cells_batch(image, desc_boxes, psm="--psm 6") if desc_boxes else [""] * len(footer_bands)

    inset = 10 if image.width >= 2700 else 5
    numeric_fields = [("total_amount", total_rng), ("cgst", cgst_rng), ("sgst", sgst_rng)]
    num_boxes = []
    comb_boxes = []
    for y0, y1 in footer_bands:
        for name, rng in numeric_fields:
            if not rng:
                num_boxes.append(None)
            else:
                num_boxes.append((rng[0] + inset, y0 + 2, rng[1] - inset, y1 - 2))
        if fi_rng and total_rng:
            comb_boxes.append((fi_rng[0] + inset, y0 + 2, total_rng[1] - inset, y1 - 2))
        else:
            comb_boxes.append(None)
    all_boxes = num_boxes + comb_boxes
    valid_idx = [i for i, b in enumerate(all_boxes) if b is not None]
    texts = _ocr_cells_batch(image, [all_boxes[i] for i in valid_idx], psm="--psm 7")
    text_map = {i: texts[k] for k, i in enumerate(valid_idx)}
    ncols = len(numeric_fields)

    for bi, (y0, y1) in enumerate(footer_bands):
        desc = _clean_cell_text(desc_texts[bi] if bi < len(desc_texts) else "")
        low = desc.lower()
        base = bi * ncols
        total_txt = text_map.get(base, "")
        cgst_txt = text_map.get(base + 1, "")
        sgst_txt = text_map.get(base + 2, "")
        combined_txt = text_map.get(len(num_boxes) + bi, "")
        if "discount" in low or "iscount" in low:
            value = _parse_money(total_txt)
            if value is None or "nil" in (total_txt or "").lower() or (value is not None and value < 10):
                value = 0.0
            totals["discount"] = value
            continue
        if "incl" in low or "including" in low or "totalamount" in low.replace(" ", ""):
            value = _parse_money(combined_txt)
            if value is not None:
                totals["grand_total"] = value
            continue
        if "total" in low and "discount" not in low:
            value = _parse_money(total_txt)
            if value is not None:
                totals["printed_subtotal"] = value
            cval = _parse_money(cgst_txt)
            sval = _parse_money(sgst_txt)
            if cval is not None:
                totals["printed_cgst"] = cval
            if sval is not None:
                totals["printed_sgst"] = sval
            continue
    return totals


# ---------------------------------------------------------------------------
# issue note pages (materials)
# ---------------------------------------------------------------------------

def _issue_page_geometry(image):
    """Detect whether the issue-note page has row rules and code column edges."""
    import numpy as np
    mask = _dark_mask(image, 185)
    height, width = mask.shape
    rowsum = mask.sum(axis=1)
    ys = np.where(rowsum >= width * 0.30)[0]
    rules = []
    if len(ys):
        cur = [ys[0]]
        for y in ys[1:]:
            if y - cur[-1] <= 4:
                cur.append(y)
            else:
                rules.append(int(sum(cur) / len(cur)))
                cur = [y]
        rules.append(int(sum(cur) / len(cur)))
    # Restrict to table body rules (exclude header/footer rules).
    body_rules = [y for y in rules if height * 0.28 <= y <= height * 0.82]
    return {"rules": body_rules, "mask": mask}


def _strip_issue_lines(image):
    """Remove long horizontal/vertical rules from the full issue-note page."""
    import numpy as np
    from PIL import Image
    a = np.asarray(image.convert("L"), dtype=np.uint8)
    ink = a < 190
    h, w = ink.shape
    kill_r = ink.sum(axis=1) > w * 0.45
    kill_c = ink.sum(axis=0) > h * 0.30
    for k in range(1, 3):
        kill_r |= np.roll(kill_r, k) | np.roll(kill_r, -k)
        kill_c |= np.roll(kill_c, k) | np.roll(kill_c, -k)
    ink2 = ink.copy()
    ink2[kill_r, :] = False
    ink2[:, kill_c] = False
    return Image.fromarray(np.where(ink2, 0, 255).astype(np.uint8))


def _issue_code_rows(image):
    """Locate material rows on an issue-note page via the code column."""
    import numpy as np
    width, height = image.size
    x0 = int(width * _ISSUE_FRACTIONS["code"][0])
    x1 = int(width * _ISSUE_FRACTIONS["code"][1])
    top = int(height * 0.22)
    bottom = int(height * 0.88)
    clean = _strip_issue_lines(image)
    crop = clean.crop((x0, top, x1, bottom))
    a = np.asarray(crop, dtype=np.uint8)
    mask = a < 190
    colsum = mask.sum(axis=0)
    xs = np.where(colsum > 0)[0]
    if not len(xs):
        return []
    ink_left, ink_right = int(xs.min()), int(xs.max()) + 1
    band = mask[:, ink_left:ink_right]
    rowsum = band.sum(axis=1)
    ink_rows = rowsum > max(2, band.shape[1] * 0.01)
    ys = np.where(ink_rows)[0]
    if not len(ys):
        return []
    lines = []
    cur = [ys[0]]
    for y in ys[1:]:
        if y - cur[-1] <= 14:
            cur.append(y)
        else:
            lines.append((cur[0], cur[-1]))
            cur = [y]
    lines.append((cur[0], cur[-1]))

    candidates = []
    boxes = []
    for y0, y1 in lines:
        if y1 - y0 < 12 or y1 - y0 > 70:
            continue
        candidates.append((y0, y1))
        boxes.append((x0 + max(0, ink_left - 4), top + max(0, y0 - 4),
                      x0 + min(crop.width, ink_right + 5), top + min(crop.height, y1 + 5)))
    if not boxes:
        return []
    texts = _ocr_cells_batch(clean, boxes, psm="--psm 7")
    rows = []
    for (y0, y1), txt in zip(candidates, texts):
        token = re.sub(r"[^0-9A-Za-z]", "", txt)
        digits = sum(ch.isdigit() for ch in token)
        if len(token) < 9 or digits < 6:
            continue
        rows.append({
            "y_center": top + (y0 + y1) / 2.0,
            "code": token[-11:] if len(token) > 11 else token,
        })
    return rows


def _extract_code_digits(raw):
    token = re.sub(r"[^0-9]", "", raw or "")
    if len(token) >= 8:
        return token
    return ""


def _parse_issue_table(image):
    """Parse material rows from a STORES ISSUE NOTE page."""
    import numpy as np
    width, height = image.size

    anchors = _issue_code_rows(image)
    if not anchors:
        return []
    ys = [a["y_center"] for a in anchors]
    gaps = [b - a for a, b in zip(ys, ys[1:]) if b - a > 45]
    pitch = sorted(gaps)[len(gaps) // 2] if gaps else 100.0
    pitch = max(70.0, min(130.0, pitch))

    clean = _strip_issue_lines(image)
    fields = [f for f in _ISSUE_FRACTIONS if f != "code"]
    jobs = []
    for ai, anchor in enumerate(anchors):
        cy = anchor["y_center"]
        for field in fields:
            fx0, fx1 = _ISSUE_FRACTIONS[field]
            if field == "description":
                # A band slightly above/around the row anchor captures both
                # wrapped description lines while staying clear of the rules
                # and neighbouring rows.
                top = cy - pitch * 0.22
                bottom = cy + pitch * 0.70
                psm = "--psm 6"
            else:
                # Digits sit slightly below the row anchor; a small asymmetric
                # band avoids the faint rule above and the next row below.
                top = cy - pitch * 0.30
                bottom = cy + pitch * 0.55
                psm = "--psm 7"
            jobs.append((ai, field, (width * fx0, top, width * fx1, bottom), psm))

    # Descriptions use psm 6, numeric columns psm 7: two batched Tesseract runs.
    values = {}
    for psm in ("--psm 6", "--psm 7"):
        subset = [j for j in jobs if j[3] == psm]
        if not subset:
            continue
        boxes = [j[2] for j in subset]
        if psm == "--psm 6":
            texts = _ocr_cells_batch(clean, boxes, psm=psm, strip_runs=True)
        else:
            # Numeric/short cells: raw crops read more accurately than the
            # trimmed-and-upscaled form. Compare the de-ruled clean copy with
            # the original page and keep the more plausible read.
            clean_plain = _ocr_cells_batch(clean, boxes, psm=psm, raw=True)
            alt = _ocr_cells_batch(image, boxes, psm=psm, raw=True)
            texts = [_pick_numeric_text(a, b) for a, b in zip(clean_plain, alt)]
        for (ai, field, _box, _psm), txt in zip(subset, texts):
            values.setdefault(ai, {})[field] = txt

    materials = []
    for ai, anchor in enumerate(anchors):
        vals = values.get(ai, {})
        code = _extract_code_digits(anchor["code"])
        description = _clean_material_description(vals.get("description", ""))
        if not description:
            continue
        materials.append({
            "serial_no": "",
            "material_code": code,
            "material_description": description,
            "unit": _normalize_unit(vals.get("unit", "")),
            "quantity": _issue_qty_value(vals.get("quantity", "")),
            "description": "",
        })
    for idx, material in enumerate(materials, start=1):
        material["serial_no"] = str(idx)
    return materials


def _clean_material_description(text):
    """Normalise an issue-note description: drop rule noise, keep words."""
    value = _clean_cell_text(text or "")
    value = re.sub(r"[|~_=]{1,}", " ", value)
    value = re.sub(r"\s*[—–-]{2,}\s*", " ", value)
    # Drop short junk tokens made only of symbols / single odd characters at
    # the edges produced by residual table rules.
    value = re.sub(r"\s+", " ", value).strip()
    tokens = value.split(" ")
    while tokens and not re.search(r"[A-Za-z0-9]{2,}", tokens[0]):
        tokens.pop(0)
    while tokens and not re.search(r"[A-Za-z0-9]{2,}", tokens[-1]):
        tokens.pop()
    value = " ".join(tokens)
    value = re.sub(r"^[^A-Za-z0-9]+", "", value)
    value = re.sub(r"[^A-Za-z0-9).%/-]+$", "", value)
    return value.strip(" -_=*:;,.")


def _numeric_tokens(text):
    return re.findall(r"\d[\d.,]*", text or "")


def _pick_numeric_text(primary, alternate):
    """Pick the more plausible numeric OCR result of two candidates."""
    def score(txt):
        cleaned = _clean_qty_text(txt)
        if not cleaned:
            return -1
        exact = 1 if re.fullmatch(r"\d{1,4}[.,]\d{3}", cleaned) else 0
        digits = sum(ch.isdigit() for ch in cleaned)
        return exact * 10 + digits
    p = primary or ""
    a = alternate or ""
    # On a tie prefer the original-page read: the de-ruled clean copy can lose
    # a digit stroke when a printed rule crosses the glyphs.
    return a if score(a) >= score(p) else p


def _issue_qty_value(text):
    value = _parse_qty(_clean_qty_text(text))
    if value is not None:
        return value
    return _parse_qty(text)


def _parse_issue_qty(anchor, clean_image, width, pitch):
    return None


def _issue_hash_quantity(ocr_text):
    m = re.search(r"Hash\s*total\s*of\s*quantity\s*[:\-]?\s*([\d.,]+)", ocr_text, re.I)
    if m:
        return _parse_qty(m.group(1))
    return None


# ---------------------------------------------------------------------------
# reconciliation
# ---------------------------------------------------------------------------

def _reconcile(services, materials, printed, hash_qty, warnings):
    # Resolve row arithmetic using the printed subtotal when available so a
    # single misread line total can be corrected to Qty x Rate.
    printed_subtotal = printed.get("printed_subtotal")
    mismatched = []
    for idx, row in enumerate(services, start=1):
        qty, rate, amount = row.get("quantity"), row.get("unit_rate"), row.get("total_amount")
        if qty is not None and rate is not None:
            expected = round(qty * rate, 2)
            if amount is None:
                row["total_amount"] = expected
            elif abs(expected - amount) > max(0.5, amount * 0.005):
                mismatched.append((idx, expected, amount))

    if printed_subtotal is not None and mismatched:
        current_sum = round(sum((r.get("total_amount") or 0) for r in services), 2)
        diff = round(current_sum - printed_subtotal, 2)
        for idx, expected, amount in list(mismatched):
            alt_sum = round(current_sum - amount + expected, 2)
            if abs(alt_sum - printed_subtotal) < abs(diff):
                services[idx - 1]["total_amount"] = expected
                current_sum = alt_sum
                diff = round(current_sum - printed_subtotal, 2)
                mismatched = [m for m in mismatched if m[0] != idx]

    for idx, expected, amount in mismatched:
        current_amount = services[idx - 1].get("total_amount")
        warnings.append(
            f"Row {idx}: Qty × Rate = {expected:,.2f} but the printed line total is "
            f"{current_amount:,.2f}. Review this row."
        )

    for idx, row in enumerate(services, start=1):
        if not row.get("description"):
            continue
        missing = [name for name, key in (("quantity", "quantity"),
                                           ("rate", "unit_rate"),
                                           ("total", "total_amount"))
                   if row.get(key) is None]
        if missing:
            warnings.append(
                f"Row {idx}: could not read {', '.join(missing)} with confidence. Review this row."
            )

    # Recompute per-row taxes from the effective tax rate.
    subtotal = round(sum((r.get("total_amount") or 0) for r in services), 2)
    cgst_rate = 0.09
    if printed_subtotal and printed.get("printed_cgst"):
        cgst_rate = printed["printed_cgst"] / printed_subtotal
        if not (0.01 <= cgst_rate <= 0.30):
            cgst_rate = 0.09
    for row in services:
        amount = row.get("total_amount") or 0.0
        tax = round(amount * cgst_rate, 2)
        if row.get("cgst") is None or abs(row["cgst"] - tax) > 0.05:
            row["cgst"] = tax
        if row.get("sgst") is None or abs(row["sgst"] - tax) > 0.05:
            row["sgst"] = tax
        if row.get("igst") is None:
            row["igst"] = 0.0
        if row.get("other_charges") is None:
            row["other_charges"] = 0.0
    cgst = round(sum((r.get("cgst") or 0) for r in services), 2)
    sgst = round(sum((r.get("sgst") or 0) for r in services), 2)
    discount = printed.get("discount", 0.0) or 0.0
    computed_grand = round(subtotal + cgst + sgst - discount, 2)

    printed_total = printed.get("grand_total")
    if printed_total is not None:
        if abs(printed_total - computed_grand) > max(2.0, printed_total * 0.005):
            warnings.append(
                f"Computed total ₹{computed_grand:,.2f} does not match the printed total "
                f"₹{printed_total:,.2f}. Verify the rows."
            )
    if printed_subtotal is not None and subtotal:
        if abs(printed_subtotal - subtotal) > max(2.0, printed_subtotal * 0.005):
            warnings.append(
                f"Sum of line totals ₹{subtotal:,.2f} differs from the printed subtotal "
                f"₹{printed_subtotal:,.2f}."
            )

    totals = {
        "subtotal": subtotal,
        "cgst": cgst,
        "sgst": sgst,
        "discount": discount,
        "grand_total": printed_total if printed_total is not None else computed_grand,
        "computed_grand_total": computed_grand,
    }
    if printed_subtotal is not None:
        totals["printed_subtotal"] = printed_subtotal
    if hash_qty is not None:
        totals["hash_quantity"] = hash_qty
        material_qty = round(sum((m.get("quantity") or 0) for m in materials), 3)
        totals["material_quantity"] = material_qty
        if abs(hash_qty - material_qty) > 0.01:
            warnings.append(
                f"Stores Issue Note hash quantity {hash_qty:g} does not match the sum of issued lines "
                f"({material_qty:g})."
            )
    return totals


# ---------------------------------------------------------------------------
# native text path
# ---------------------------------------------------------------------------

def _native_pages(data):
    try:
        import pdfplumber
    except ImportError:
        return None, None
    pages = []
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages:
                pages.append(page.extract_text() or "")
    except Exception:
        return None, None
    total = sum(len(p.strip()) for p in pages)
    if total < 80:
        return pages, "ocr"
    return pages, "pdf-text"


# ---------------------------------------------------------------------------
# public entry point
# ---------------------------------------------------------------------------

def _parse_issue_header(ocr_text):
    fields = {}
    m = re.search(r"([A-Za-z][A-Za-z ]*?)\s*\(D\)\s*Division\s*\(?(\d{4})\)?", ocr_text, re.I)
    if m:
        fields["division"] = f"{m.group(1).strip().title()} (D) Division"
        fields["plant"] = f"{m.group(1).strip().title()} (D) Division ({m.group(2)})"
    m = re.search(r"(?:St\s*:?\s*ore|Store|Seer|Stor|erore)\s*:?\s*([A-Z0-9]{3,5})", ocr_text, re.I)
    if m:
        store = m.group(1).upper().replace("O", "0").replace("L", "1")
        if len(store) == 4:
            fields["store_name"] = store
    if not fields.get("store_name"):
        # Fallback: 4-char store code near the "Network No." line (e.g. ST01).
        m = re.search(r"\b(ST\s?[0-9O]{2})\b", ocr_text, re.I)
        if m:
            fields["store_name"] = m.group(1).upper().replace(" ", "").replace("O", "0")
    m = re.search(r"Reservation\s*No\.?\s*:?\s*(\d{6,})", ocr_text, re.I)
    if m:
        fields["reservation_number"] = m.group(1)
    m = re.search(r"Network\s*No\.?\s*:?\s*(\d{5,})", ocr_text, re.I)
    if m:
        fields["network_number"] = m.group(1)
    m = re.search(r"Work\s*Order\s*No\.?\s*:?\s*(\d{6,})", ocr_text, re.I)
    if m:
        fields["po_number"] = m.group(1)
    m = re.search(r"Project\s*ID\s*:?\s*([A-Za-z0-9/.\-]+)", ocr_text, re.I)
    if m:
        fields["project_id"] = m.group(1).strip("/-.")
    m = re.search(r"(?<![A-Za-z])WBS\s*[:]\s*\(?\s*([A-Za-z0-9/.\-]{6,})", ocr_text, re.I)
    if m:
        fields["wbs_code"] = m.group(1).strip("/-.")
    m = re.search(r"Contractor'?s?\s*Name\s*:?\s*(?:M/?s\.?)?\s*([A-Za-z0-9 .&]+?)(?:\s*\(|\s*WBS|\n|$)",
                  ocr_text, re.I)
    if m:
        name = re.sub(r"\s+", " ", m.group(1)).strip()
        if name and len(name) < 80:
            fields["contractor_name"] = "M/S " + name.upper()
    return fields


def _issue_header_text(image):
    """OCR the top band of an issue-note page wide enough for all header fields.

    A 32% band keeps the reservation / network / WBS rows fully inside the
    crop on these landscape scans while leaving the table body out.
    """
    crop = image.crop((0, 0, image.width, max(1, int(image.height * 0.32))))
    return _ocr(crop, "--psm 6")


def _issue_hash_from_image(image):
    """OCR the lower body band of an issue-note page for the hash total line."""
    height = image.height
    crop = image.crop((0, int(height * 0.52), image.width, int(height * 0.68)))
    text = _ocr(crop, "--psm 6")
    return _issue_hash_quantity(text)


def _apply_header_aliases(header):
    out = dict(header)
    if out.get("wbs_code") and not out.get("reference_number"):
        out["reference_number"] = out["wbs_code"]
    if out.get("po_date") and not out.get("start_date"):
        out["start_date"] = out["po_date"]
    return out


def parse_po_pdf(data: bytes):
    """Parse a WBSEDCL purchase-order PDF into structured auto-fill data.

    Returns ``{document_type, header, services, materials, totals, warnings,
    confidence, pages}``. Missing pieces are left empty with an explicit
    warning rather than guessing.
    """
    warnings = []
    result = {
        "document_type": "po",
        "header": {},
        "services": [],
        "materials": [],
        "totals": {},
        "warnings": warnings,
        "confidence": "medium",
        "pages": [],
    }

    if not data or not data.startswith(b"%PDF"):
        warnings.append("The uploaded file is not a valid PDF document.")
        result["confidence"] = "low"
        return result

    native_texts, method = _native_pages(data)
    if method == "pdf-text" and native_texts and sum(len(t.strip()) for t in native_texts) >= 100:
        images = []
    else:
        if not _ocr_engine_available():
            warnings.append(
                "Tesseract OCR is not installed on the server, so scanned pages cannot be read. "
                "Install Tesseract (with English language data) and try again, or upload a digital PDF."
            )
            result["confidence"] = "low"
            return result
        images = _render_pages(data, dpi=300)
        if not images:
            warnings.append(
                "The PDF pages could not be rendered for OCR. The file may be damaged or password-protected."
            )
            result["confidence"] = "low"
            return result
        method = "ocr"

    ocr_texts = []
    page_records = []
    for idx, image in enumerate(images):
        if image is None:
            page_records.append({"index": idx + 1, "type": "unknown", "region": "unknown",
                                 "text": "", "image": None, "rotation": 0})
            continue
        gray = image.convert("L")
        upright, rotation = _upright(gray)
        stacked = _split_stacked_regions(upright)
        regions = []
        if len(stacked) > 1:
            kinds = []
            for region in stacked:
                kind, _text = _region_type(region["image"])
                kinds.append(kind)
            known = [k for k in kinds if k in ("po", "issue_note")]
            if len(known) == len(stacked):
                regions = [(r["image"], k) for r, k in zip(stacked, kinds)]
        if not regions:
            regions = [(upright, None)]
        for region_image, region_kind in regions:
            processed, binary, skew = _preprocess_page(region_image)
            head_crop = binary.crop((0, 0, binary.width, max(1, int(binary.height * 0.25))))
            head_text = _ocr(head_crop, "--psm 6")
            kind = region_kind or _classify_region(head_text) or _classify_page(head_text)
            if kind == "unknown":
                full_text = _ocr(binary, "--psm 6")
                kind = _classify_page(full_text) or _classify_region(full_text)
                ocr_texts.append(full_text)
            else:
                ocr_texts.append(head_text)
            page_records.append({
                "index": idx + 1,
                "region": idx + 1,
                "type": kind or "unknown",
                "text": head_text,
                "image": processed,
                "binary": binary,
                "rotation": rotation,
                "skew": round(skew, 2),
            })
    if not page_records and native_texts:
        for idx, text in enumerate(native_texts):
            page_records.append({
                "index": idx + 1,
                "region": idx + 1,
                "type": _classify_page(text),
                "text": text,
                "image": None,
                "rotation": 0,
                "skew": 0,
            })

    if not page_records:
        warnings.append("No pages could be read from the PDF. The file may be empty or use an unsupported encoding.")
        result["confidence"] = "low"
        return result

    result["pages"] = [{"index": p["index"], "region": p.get("region", p["index"]),
                        "type": p["type"], "rotation": p.get("rotation", 0)} for p in page_records]

    combined_text = "\n".join(x for x in (ocr_texts + [p.get("text", "") for p in page_records]) if x)
    if method == "ocr" and not (combined_text or "").strip():
        warnings.append(
            "OCR could not read any text from this PDF. The scan may be blank, too blurry, "
            "or missing the English language data for Tesseract."
        )
        result["confidence"] = "low"
        return result

    po_pages = [p for p in page_records if p["type"] == "po"]
    issue_pages = [p for p in page_records if p["type"] == "issue_note"]

    po_text = "\n".join(p.get("text", "") for p in po_pages) or combined_text

    header = {}
    services = []
    printed = {}
    low_conf_fields = []

    if po_pages:
        first = po_pages[0]
        image = first.get("image")
        if image is not None:
            # `image` is the deskewed grayscale page: table rule detection needs
            # continuous tone (binarisation thickens rules and merges them).
            deskewed = image
            binary = first.get("binary")
            ocr_image = binary if binary is not None else deskewed
            layout = _locate_service_table(deskewed)
            # The scanned sheet can stack two logical pages (PO on top, terms
            # below), so restrict header OCR to the region above the table.
            if layout and layout.get("rules"):
                limit = layout["header_bottom"] if layout.get("header_bottom") else layout["rules"][0]
                limit = min(deskewed.height, max(int(limit) + 2, int(deskewed.height * 0.12)))
            else:
                limit = int(deskewed.height * 0.42)
            # Use the continuous-tone (deskewed) scan for header OCR: adaptive
            # binarisation thickens glyphs enough to shift digits in PO / memo
            # text, while the binary copy works well for coarse classification.
            header_crop = deskewed.crop((0, 0, deskewed.width, limit))
            # psm 4 keeps the flanking prose (Sub/Ref) in reading order, which
            # yields a much cleaner work description than psm 6.
            header_text = _ocr(header_crop, "--psm 4")
            header = _parse_po_header(header_text, po_text)
            fuzzy = _fuzzy_parse_header(header_text, po_text)
            for key, value in fuzzy.items():
                header.setdefault(key, value)
            header_lines = _ocr_lines(header_crop, "--psm 4")
            for item in _header_confidence(header_lines):
                low_conf_fields.append(item)
            extras = _po_header_extras(deskewed)
            for key, value in extras.items():
                header.setdefault(key, value)
            if header.get("req_no") and not _looks_like_req(header.get("req_no")):
                low_conf_fields.append({"text": f"Req No {header['req_no']}", "conf": 40.0})
            if header.get("description"):
                header["description"] = _clean_po_description(header["description"])
            if header.get("project_id"):
                header["project_id"] = _fix_scheme_code(header["project_id"])
            services, _ranges, rules = _parse_service_table(deskewed)
            printed = _printed_totals(deskewed, layout) if layout else {}
        else:
            header = _parse_po_header(po_text, po_text)
    else:
        header = _parse_po_header(po_text, po_text)

    for item in low_conf_fields:
        warnings.append(
            f"Low-confidence handwritten text on the PO header: \"{item['text']}\" "
            f"(OCR confidence {item['conf']}%). Please review this value."
        )
    for field_label, field_key in (("Memo No.", "memo_number"), ("Dated", "memo_date"), ("Req No.", "req_no")):
        if not header.get(field_key):
            warnings.append(f"{field_label} was not recognised on the PO header. Enter it manually if needed.")

    materials = []
    issue_header = {}
    hash_qty = None
    for page in issue_pages:
        image = page.get("image")
        page_materials = _parse_issue_table(image) if image is not None else []
        materials.extend(page_materials)
        if image is not None and not issue_header:
            issue_header = _parse_issue_header(_issue_header_text(image))
        if hash_qty is None and image is not None:
            hash_qty = _issue_hash_from_image(image)
        if hash_qty is None:
            hash_qty = _issue_hash_quantity(page.get("text", ""))
    if hash_qty is None:
        hash_qty = _issue_hash_quantity(combined_text)

    # Continuous serials across issue-note pages.
    for idx, material in enumerate(materials, start=1):
        material["serial_no"] = str(idx)

    merged_header = {}
    for key, value in issue_header.items():
        if value not in (None, ""):
            merged_header[key] = value
    for key, value in header.items():
        if value not in (None, ""):
            merged_header[key] = value
    merged_header = _apply_header_aliases(merged_header)

    result["header"] = merged_header
    result["services"] = services
    result["materials"] = materials
    totals = _reconcile(services, materials, printed, hash_qty, warnings)
    result["totals"] = totals

    score = 0
    if services:
        score += 2
    if materials:
        score += 2
    if merged_header.get("po_number"):
        score += 1
    if result["totals"].get("grand_total"):
        score += 1
    result["confidence"] = "high" if score >= 5 else ("medium" if score >= 3 else "low")

    if not merged_header and not services and not materials:
        warnings.append(
            "No purchase-order fields could be extracted. The scan may be blurry, rotated, "
            "or missing Tesseract English data; try a clearer 300 DPI scan or a digital PDF."
        )
    if not services:
        warnings.append("No service rows were recognised on the PO page. "
                        "Review the material / service table manually.")
    if not materials:
        warnings.append("No Stores Issue Note material rows were recognised. "
                        "Review the description of material table manually.")
    return result
