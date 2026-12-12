import io
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.platypus import (HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)


OFFICIAL_INK = colors.black
OFFICIAL_RULE = colors.HexColor("#222222")
OFFICIAL_MUTED = colors.HexColor("#333333")
OFFICIAL_GRID = colors.HexColor("#2A2A2A")
OFFICIAL_HEAD_BG = colors.HexColor("#F2F2F2")
OFFICIAL_FONT = "Times-Roman"
OFFICIAL_BOLD = "Times-Bold"
OFFICIAL_ITALIC = "Times-Italic"


class OfficialCanvas(pdfcanvas.Canvas):
    def __init__(self, filename, footer_meta=None, **kwargs):
        pdfcanvas.Canvas.__init__(self, filename, **kwargs)
        self._saved_page_states = []
        self._footer_meta = footer_meta or {}

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        if getattr(self, "_code", None):
            self._saved_page_states.append(dict(self.__dict__))
        states = list(self._saved_page_states)
        total = len(states)
        for state in states:
            self.__dict__.update(state)
            self._draw_official_footer(total)
            pdfcanvas.Canvas.showPage(self)
        pdfcanvas.Canvas.save(self)

    def _draw_official_footer(self, total):
        meta = self._footer_meta or {}
        page_w, _page_h = self._pagesize
        left = float(meta.get("left") or 28)
        right = page_w - float(meta.get("right_m") or 28)
        y = 12
        self.saveState()
        self.setStrokeColor(OFFICIAL_RULE)
        self.setLineWidth(0.45)
        self.line(left, y + 10, right, y + 10)
        self.setFillColor(OFFICIAL_MUTED)
        self.setFont(OFFICIAL_FONT, 7.5)
        generated = meta.get("generated") or ""
        document = (meta.get("document") or "").strip()
        order = (meta.get("order") or "").strip()
        center_bits = [x for x in [document, f"Order No. {order}" if order else ""] if x]
        center = "   |   ".join(center_bits)
        page_n = getattr(self, "_pageNumber", 1)
        left_text = f"Generated: {generated}" if generated else ""
        right_text = f"Page {page_n} of {total}" if total else f"Page {page_n}"
        if left_text:
            self.drawString(left, y, left_text)
        if center:
            self.drawCentredString((left + right) / 2, y, center)
        self.drawRightString(right, y, right_text)
        self.restoreState()


def official_canvasmaker(footer_meta, pagesize=A4):
    def factory(filename, **kwargs):
        kwargs.setdefault("pagesize", pagesize)
        return OfficialCanvas(filename, footer_meta=footer_meta, **kwargs)
    return factory


def official_styles():
    styles = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "OfficialTitle", parent=styles["Heading1"], fontName=OFFICIAL_BOLD, fontSize=14,
            alignment=1, textColor=OFFICIAL_INK, spaceAfter=8, leading=18, spaceBefore=0,
        ),
        "subtitle": ParagraphStyle(
            "OfficialSub", parent=styles["Normal"], fontName=OFFICIAL_ITALIC, fontSize=8.5,
            alignment=1, textColor=OFFICIAL_INK, spaceAfter=6, leading=11,
        ),
        "party": ParagraphStyle(
            "OfficialParty", parent=styles["Normal"], fontName=OFFICIAL_BOLD, fontSize=11,
            alignment=1, textColor=OFFICIAL_INK, spaceBefore=1, spaceAfter=4, leading=14,
        ),
        "label": ParagraphStyle(
            "OfficialLabel", parent=styles["Normal"], fontName=OFFICIAL_BOLD, fontSize=9,
            leading=12, textColor=OFFICIAL_INK,
        ),
        "value": ParagraphStyle(
            "OfficialValue", parent=styles["Normal"], fontName=OFFICIAL_FONT, fontSize=9,
            leading=12, textColor=OFFICIAL_INK,
        ),
        "cell": ParagraphStyle(
            "OfficialCell", parent=styles["Normal"], fontName=OFFICIAL_FONT, fontSize=8,
            leading=10.5, textColor=OFFICIAL_INK,
        ),
        "cell_c": ParagraphStyle(
            "OfficialCellC", parent=styles["Normal"], fontName=OFFICIAL_FONT, fontSize=8,
            leading=10.5, alignment=1, textColor=OFFICIAL_INK,
        ),
        "cell_r": ParagraphStyle(
            "OfficialCellR", parent=styles["Normal"], fontName=OFFICIAL_FONT, fontSize=8,
            leading=10.5, alignment=2, textColor=OFFICIAL_INK,
        ),
        "head": ParagraphStyle(
            "OfficialHead", parent=styles["Normal"], fontName=OFFICIAL_BOLD, fontSize=8,
            leading=10.2, alignment=1, textColor=OFFICIAL_INK,
        ),
        "meta": ParagraphStyle(
            "OfficialMeta", parent=styles["Normal"], fontName=OFFICIAL_FONT, fontSize=8,
            leading=10.5, textColor=OFFICIAL_MUTED, spaceAfter=4,
        ),
        "sig": ParagraphStyle(
            "OfficialSig", parent=styles["Normal"], fontName=OFFICIAL_BOLD, fontSize=8.5,
            leading=11, alignment=1, textColor=OFFICIAL_INK,
        ),
        "sig_sub": ParagraphStyle(
            "OfficialSigSub", parent=styles["Normal"], fontName=OFFICIAL_FONT, fontSize=8,
            leading=10.5, alignment=1, textColor=OFFICIAL_INK,
        ),
        "empty": ParagraphStyle(
            "OfficialEmpty", parent=styles["Normal"], fontName=OFFICIAL_ITALIC, fontSize=9,
            alignment=1, textColor=OFFICIAL_MUTED, spaceBefore=6,
        ),
    }


def official_table_style(header_rows=1, font_size=8):
    return TableStyle([
        ("FONTNAME", (0, 0), (-1, header_rows - 1), OFFICIAL_BOLD),
        ("FONTNAME", (0, header_rows), (-1, -1), OFFICIAL_FONT),
        ("FONTSIZE", (0, 0), (-1, -1), font_size),
        ("BACKGROUND", (0, 0), (-1, header_rows - 1), OFFICIAL_HEAD_BG),
        ("TEXTCOLOR", (0, 0), (-1, -1), OFFICIAL_INK),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, header_rows - 1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, OFFICIAL_GRID),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, header_rows - 1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, header_rows - 1), 5),
        ("TOPPADDING", (0, header_rows), (-1, -1), 4),
        ("BOTTOMPADDING", (0, header_rows), (-1, -1), 4),
    ])


def payroll_qty_or_present(row):
    if (row.get("salary_type") or "daily") == "other":
        parts = []
        for item in row.get("quantity_totals") or []:
            qty = item.get("quantity")
            unit = (item.get("unit") or "").strip()
            if qty in (None, ""):
                continue
            parts.append(f"{qty} {unit}".strip())
        return ", ".join(parts) or "Qty x rate"
    if row.get("present_days") not in (None, ""):
        return row.get("present_days")
    return row.get("payable_days") or 0


def _sum_numeric(rows, idx):
    total = 0.0
    for row in rows:
        value = row[idx]
        if isinstance(value, (int, float)):
            total += value
    return round(total, 2)


def build_excel_report(title, headers, rows, meta):
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    header_fill = PatternFill("solid", fgColor="0F3D3E")
    header_font = Font(color="FFFFFF", bold=True, size=10)
    thin = Side(style="thin", color="D5DBDB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(len(headers), 1))
    title_cell = ws.cell(row=1, column=1, value=title)
    title_cell.font = Font(bold=True, size=15, color="0F3D3E")
    title_cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 26

    period = ""
    if meta.get("from") or meta.get("to"):
        period = f"Period: {meta.get('from') or 'All'} to {meta.get('to') or 'All'}"
    company = meta.get("company_name") or ""
    bits = [x for x in [company, period, f"Generated: {datetime.now().strftime('%d-%m-%Y %H:%M')}"] if x]
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max(len(headers), 1))
    meta_cell = ws.cell(row=2, column=1, value="   |   ".join(bits))
    meta_cell.font = Font(size=9, color="666666")

    start = 4
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=start, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws.row_dimensions[start].height = 30

    for r_idx, row in enumerate(rows, start=start + 1):
        for c_idx, value in enumerate(row, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=value)
            cell.border = border
            cell.font = Font(size=9)
            if isinstance(value, (int, float)):
                cell.number_format = "#,##0.00"
                cell.alignment = Alignment(horizontal="right")
            else:
                cell.alignment = Alignment(vertical="top", wrap_text=False)
        if r_idx % 2 == 0:
            for c_idx in range(1, len(headers) + 1):
                ws.cell(row=r_idx, column=c_idx).fill = PatternFill("solid", fgColor="F4F7F6")

    for idx, header in enumerate(headers, start=1):
        max_len = len(str(header))
        for row in rows:
            if idx - 1 < len(row):
                max_len = max(max_len, len(str(row[idx - 1])))
        ws.column_dimensions[get_column_letter(idx)].width = min(max(12, max_len + 2), 38)

    ws.freeze_panes = ws.cell(row=start + 1, column=1)

    summary = wb.create_sheet("Summary")
    summary["A1"] = title
    summary["A1"].font = Font(bold=True, size=14, color="0F3D3E")
    summary["A2"] = "Period"
    summary["B2"] = f"{meta.get('from') or 'All'} to {meta.get('to') or 'All'}"
    summary["A3"] = "Generated"
    summary["B3"] = datetime.now().strftime("%d-%m-%Y %H:%M")
    summary["A4"] = "Total rows"
    summary["B4"] = len(rows)
    summary.column_dimensions["A"].width = 22
    summary.column_dimensions["B"].width = 42

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


INR_FORMAT = '₹#,##0.00'
DATE_FORMAT = 'dd-mm-yyyy'
HEADER_FILL = PatternFill("solid", fgColor="0F3D3E")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=10)
TITLE_FONT = Font(bold=True, size=15, color="0F3D3E")
META_FONT = Font(size=9, color="666666")
THIN = Border(
    left=Side(style="thin", color="D5DBDB"),
    right=Side(style="thin", color="D5DBDB"),
    top=Side(style="thin", color="D5DBDB"),
    bottom=Side(style="thin", color="D5DBDB"),
)
ALT_FILL = PatternFill("solid", fgColor="F4F7F6")
TOTAL_FILL = PatternFill("solid", fgColor="E6F0EE")


def _fmt_date(value):
    if not value:
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%d-%m-%Y")
    text = str(value)
    if len(text) >= 10 and text[4] == "-":
        y, m, d = text[:10].split("-")
        return f"{d}-{m}-{y}"
    return text


def _write_header_block(ws, title, meta, col_count):
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(col_count, 1))
    title_cell = ws.cell(row=1, column=1, value=title)
    title_cell.font = TITLE_FONT
    title_cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 26
    company = meta.get("company_name") or ""
    period = f"Period: {meta.get('from') or 'All'} to {meta.get('to') or 'All'}"
    extra = meta.get("date_basis") or ""
    generated = meta.get("generated") or datetime.now().strftime("%d-%m-%Y %H:%M")
    assignment_type = meta.get("assignment_type") or "All Types"
    parts = [x for x in [company, period, f"Assignment type: {assignment_type}", f"Generated: {generated}"] if x]
    line = "   |   ".join(parts)
    if extra:
        line += f"   |   Date basis: {extra}"
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max(col_count, 1))
    meta_cell = ws.cell(row=2, column=1, value=line)
    meta_cell.font = META_FONT


def _write_table(ws, headers, rows, start=4, money_cols=None, date_cols=None, total_row=None):
    money_cols = set(money_cols or [])
    date_cols = set(date_cols or [])
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=start, column=col, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN
    ws.row_dimensions[start].height = 30
    for r_idx, row in enumerate(rows, start=start + 1):
        for c_idx, value in enumerate(row, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=value)
            cell.border = THIN
            cell.font = Font(size=9)
            if c_idx in money_cols and isinstance(value, (int, float)):
                cell.number_format = INR_FORMAT
                cell.alignment = Alignment(horizontal="right")
            elif isinstance(value, (int, float)):
                cell.number_format = "#,##0.00"
                cell.alignment = Alignment(horizontal="right")
            else:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
        if r_idx % 2 == 0:
            for c_idx in range(1, len(headers) + 1):
                ws.cell(row=r_idx, column=c_idx).fill = ALT_FILL
    last = start + len(rows)
    if total_row:
        last += 1
        for c_idx, value in enumerate(total_row, start=1):
            cell = ws.cell(row=last, column=c_idx, value=value)
            cell.border = THIN
            cell.font = Font(size=9, bold=True)
            cell.fill = TOTAL_FILL
            if c_idx in money_cols and isinstance(value, (int, float)):
                cell.number_format = INR_FORMAT
                cell.alignment = Alignment(horizontal="right")
    for idx, header in enumerate(headers, start=1):
        max_len = len(str(header))
        for row in rows:
            if idx - 1 < len(row):
                max_len = max(max_len, len(str(row[idx - 1] if row[idx - 1] is not None else "")))
        ws.column_dimensions[get_column_letter(idx)].width = min(max(14, max_len + 2), 42)
    ws.freeze_panes = ws.cell(row=start + 1, column=1)
    ws.auto_filter.ref = f"A{start}:{get_column_letter(len(headers))}{max(start, last)}"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{start}:{start}"


def build_assignment_workbook(summaries, labour_rows, material_rows, payment_rows, meta):
    wb = Workbook()

    summary_ws = wb.active
    summary_ws.title = "Assignment Summary"
    summary_headers = [
        "Assignment", "Type", "Work Date", "Report Date", "Order", "Division",
        "Supply / Substation", "Work", "Site", "Labourers", "Status",
        "Payment Status", "Est. Labour (INR)", "Payable (INR)", "Paid (INR)", "Balance (INR)",
    ]
    summary_data = []
    for item in summaries:
        labourers = ", ".join(l.get("full_name") or "" for l in (item.get("labourers") or []))
        summary_data.append([
            item.get("assignment_code") or "",
            item.get("assignment_type") or "",
            _fmt_date(item.get("work_date")),
            _fmt_date(item.get("report_date") or item.get("completed_at") or item.get("work_date")),
            item.get("order_number") or "Adhoc",
            item.get("division_name") or "",
            item.get("site_label") or "Not Applicable",
            item.get("project_description") or "",
            item.get("site_location") or "",
            labourers,
            item.get("status") or "",
            item.get("payment_status") or "Unpaid",
            round(item.get("estimated_labour_cost") or 0, 2),
            round(item.get("payable_amount") or 0, 2),
            round(item.get("paid_amount") or 0, 2),
            round(item.get("balance_due") or 0, 2),
        ])
    totals = [""] * 16
    totals[0] = f"Totals ({len(summaries)} assignments)"
    totals[12] = round(sum(r[12] for r in summary_data), 2)
    totals[13] = round(sum(r[13] for r in summary_data), 2)
    totals[14] = round(sum(r[14] for r in summary_data), 2)
    totals[15] = round(sum(r[15] for r in summary_data), 2)
    _write_header_block(summary_ws, "Assignment Report", meta, len(summary_headers))
    _write_table(summary_ws, summary_headers, summary_data, money_cols={13, 14, 15, 16}, total_row=totals)

    labour_ws = wb.create_sheet("Labour Details")
    labour_headers = [
        "Assignment", "Type", "Work Date", "Labour Code", "Labourer", "Category",
        "Salary Type", "Planned Days", "Actual Days", "Attendance", "Daily Rate (INR)", "Labour Cost (INR)",
    ]
    labour_data = []
    for row in labour_rows:
        labour_data.append([
            row.get("assignment_code") or "",
            row.get("assignment_type") or "",
            _fmt_date(row.get("work_date")),
            row.get("labour_code") or "",
            row.get("full_name") or "",
            row.get("category") or "",
            row.get("salary_type") or "",
            round(row.get("planned_days") or row.get("days") or 0, 2),
            round(row.get("actual_days") or 0, 2),
            row.get("attendance_status") or "",
            round(row.get("daily_rate") or 0, 2),
            round(row.get("line_cost") or 0, 2),
        ])
    labour_total = [""] * 12
    labour_total[0] = "Totals"
    labour_total[11] = round(sum(r[11] for r in labour_data), 2) if labour_data else 0
    _write_header_block(labour_ws, "Labour Details", meta, len(labour_headers))
    _write_table(labour_ws, labour_headers, labour_data, money_cols={11, 12}, total_row=labour_total if labour_data else None)

    material_ws = wb.create_sheet("Materials Details")
    material_headers = [
        "Assignment", "Material Code", "Material", "Category", "Unit",
        "Qty Required", "Est. Unit Price (INR)", "Est. Total (INR)",
        "Qty Used", "Actual Total (INR)", "Status",
    ]
    material_data = []
    for row in material_rows:
        material_data.append([
            row.get("assignment_code") or "",
            row.get("material_code") or "",
            row.get("name") or "",
            row.get("category") or "",
            row.get("unit") or "",
            round(row.get("qty_required") or 0, 2),
            round(row.get("estimated_unit_price") or 0, 2),
            round(row.get("estimated_total") or 0, 2),
            round(row.get("qty_used") or 0, 2),
            round(row.get("actual_total") or 0, 2),
            row.get("status") or "",
        ])
    material_total = [""] * 11
    material_total[0] = "Totals"
    material_total[7] = round(sum(r[7] for r in material_data), 2) if material_data else 0
    material_total[9] = round(sum(r[9] for r in material_data), 2) if material_data else 0
    _write_header_block(material_ws, "Materials Details", meta, len(material_headers))
    _write_table(material_ws, material_headers, material_data, money_cols={7, 8, 10}, total_row=material_total if material_data else None)

    payment_ws = wb.create_sheet("Payment Summary")
    payment_headers = [
        "Assignment", "Payment Date", "Amount (INR)", "Method", "Reference",
        "Remarks", "Recorded By", "Recorded At",
    ]
    payment_data = []
    for row in payment_rows:
        payment_data.append([
            row.get("assignment_code") or "",
            _fmt_date(row.get("payment_date")),
            round(row.get("amount") or 0, 2),
            row.get("method") or "",
            row.get("reference_number") or "",
            row.get("remarks") or "",
            row.get("created_by") or "",
            _fmt_date((row.get("created_at") or "")[:10]) if row.get("created_at") else "",
        ])
    payment_total = [""] * 8
    payment_total[0] = "Totals"
    payment_total[2] = round(sum(r[2] for r in payment_data), 2) if payment_data else 0
    _write_header_block(payment_ws, "Payment Summary", meta, len(payment_headers))
    _write_table(payment_ws, payment_headers, payment_data, money_cols={3}, total_row=payment_total if payment_data else None)

    overview = wb.create_sheet("Report Info", 0)
    overview["A1"] = "Assignment Report"
    overview["A1"].font = TITLE_FONT
    info = [
        ("Company", meta.get("company_name") or ""),
        ("Address", meta.get("company_address") or ""),
        ("GST", meta.get("gst_number") or ""),
        ("Assignment type", meta.get("assignment_type") or "All Types"),
        ("From date", meta.get("from") or "All"),
        ("To date", meta.get("to") or "All"),
        ("Date basis", meta.get("date_basis") or ""),
        ("Generated", meta.get("generated") or datetime.now().strftime("%d-%m-%Y %H:%M")),
        ("Matching assignments", meta.get("count") or len(summaries)),
        ("Estimated labour (INR)", meta.get("total_estimated_labour") or 0),
        ("Payable (INR)", meta.get("total_payable") or 0),
        ("Paid (INR)", meta.get("total_paid") or 0),
        ("Outstanding balance (INR)", meta.get("total_balance") or 0),
    ]
    for idx, (label, value) in enumerate(info, start=3):
        overview.cell(row=idx, column=1, value=label).font = Font(bold=True, size=10)
        cell = overview.cell(row=idx, column=2, value=value)
        if idx >= 12 and isinstance(value, (int, float)):
            cell.number_format = INR_FORMAT
    overview.column_dimensions["A"].width = 32
    overview.column_dimensions["B"].width = 48

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def build_pdf_report(title, headers, rows, meta):
    buf = io.BytesIO()
    pagesize = landscape(A4)
    generated_text = datetime.now().strftime("%d-%m-%Y %H:%M")
    doc = SimpleDocTemplate(
        buf, pagesize=pagesize,
        leftMargin=28, rightMargin=28, topMargin=24, bottomMargin=28,
        title=title,
    )
    styles = official_styles()
    cell_style = ParagraphStyle("ReportCell", parent=styles["cell"], fontSize=7, leading=9)
    head_style = ParagraphStyle("ReportHead", parent=styles["head"], fontSize=7.2, leading=9)

    company = meta.get("company_name") or ""
    contact = "  |  ".join(x for x in [
        meta.get("company_phone"),
        meta.get("company_email"),
        f"GSTIN {meta.get('gst_number')}" if meta.get("gst_number") else "",
    ] if x)
    elements = [Paragraph(_mcs_xml(title), styles["title"])]
    if company:
        elements.append(Paragraph(_mcs_xml(company), styles["party"]))
    if contact:
        elements.append(Paragraph(_mcs_xml(contact), styles["subtitle"]))
    period = ""
    if meta.get("from") or meta.get("to"):
        period = f"Period: {meta.get('from') or 'All'} to {meta.get('to') or 'All'}   |   "
    elements.append(Paragraph(
        _mcs_xml(f"{period}Records: {len(rows)}"), styles["meta"]))
    elements.append(HRFlowable(width="100%", thickness=0.6, color=OFFICIAL_RULE, spaceBefore=2, spaceAfter=8))

    if not headers:
        headers = ["No data"]
    data = [[Paragraph(_mcs_xml(h), head_style) for h in headers]]
    for row in rows[:400]:
        data.append([Paragraph(_mcs_xml(v if v is not None else ""), cell_style) for v in row])

    available = pagesize[0] - 56
    col_width = available / max(len(headers), 1)
    table = Table(data, colWidths=[col_width] * len(headers), repeatRows=1, splitByRow=1)
    table.setStyle(official_table_style(header_rows=1, font_size=7))
    table.setStyle(TableStyle([
        ("VALIGN", (0, 1), (-1, -1), "TOP"),
    ]))
    elements.append(table)
    if len(rows) > 400:
        elements.append(Spacer(1, 8))
        elements.append(Paragraph("Showing first 400 rows. Export to Excel for the full dataset.", styles["empty"]))

    footer_meta = {
        "generated": generated_text,
        "document": title,
        "order": meta.get("work_order") or meta.get("order_number") or "",
        "left": 28,
        "right_m": 28,
    }
    doc.build(elements, canvasmaker=official_canvasmaker(footer_meta, pagesize))
    buf.seek(0)
    return buf


def build_payroll_workbook(payload, meta):
    wb = Workbook()
    totals = payload.get("totals") or {}
    lines = payload.get("lines") or []
    advances = payload.get("advances") or []
    recoveries = payload.get("recoveries") or []
    overtime = payload.get("overtime") or []
    payments = payload.get("payments") or []
    outstanding = payload.get("outstanding") or []
    generated = meta.get("generated") or datetime.now().strftime("%d-%m-%Y %H:%M")
    month = payload.get("month") or meta.get("month") or ""

    overview = wb.active
    overview.title = "Payroll Summary"
    overview["A1"] = "Monthly Payroll Summary"
    overview["A1"].font = TITLE_FONT
    info = [
        ("Company", meta.get("company_name") or ""),
        ("Payroll month", month),
        ("Settlement status", payload.get("status") or "new"),
        ("Generated", generated),
        ("Labourers", totals.get("labourer_count") or len(lines)),
        ("Total Gross Earnings (INR)", totals.get("gross_amount") or 0),
        ("Total Overtime Pay (INR)", totals.get("overtime_amount") or 0),
        ("Total Advances Given (INR)", totals.get("period_advance_total") or 0),
        ("Total Previous Advance (INR)", totals.get("previous_advance") or totals.get("opening_advance") or 0),
        ("Total Adjusted This Month (INR)", totals.get("adjusted_this_month") or totals.get("advance_deduction") or 0),
        ("Total Remaining Advance (INR)", totals.get("remaining_advance") or totals.get("closing_advance") or 0),
        ("Total Other Additions (INR)", totals.get("other_additions") or totals.get("adjustment_amount") or 0),
        ("Total Other Deductions (INR)", totals.get("other_deductions") or 0),
        ("Total Net Payable (INR)", totals.get("net_payable") or 0),
        ("Total Amount Paid (INR)", totals.get("paid_amount") or 0),
        ("Outstanding Payable Balance (INR)", totals.get("remaining") or 0),
    ]
    for idx, (label, value) in enumerate(info, start=3):
        overview.cell(row=idx, column=1, value=label).font = Font(bold=True, size=10)
        cell = overview.cell(row=idx, column=2, value=value)
        if idx >= 8 and isinstance(value, (int, float)):
            cell.number_format = INR_FORMAT
    overview.column_dimensions["A"].width = 38
    overview.column_dimensions["B"].width = 42

    labour_ws = wb.create_sheet("Labour-Wise Salary")
    labour_headers = [
        "Labour ID", "Labourer", "Salary Type", "Present / Qty", "Absent", "Not Marked",
        "Base Earnings (INR)", "OT Hours", "OT Pay (INR)", "Other Additions (INR)", "Gross (INR)",
        "Previous Advance (INR)", "Advances Given (INR)", "Adjusted This Month (INR)", "Remaining Advance (INR)",
        "Other Deductions (INR)", "Net Payable (INR)", "Paid (INR)", "Balance (INR)",
        "Payment Status", "Warnings",
    ]
    labour_data = []
    for row in lines:
        other = (row.get("salary_type") or "daily") == "other"
        labour_data.append([
            row.get("labour_code") or "",
            row.get("labourer_name") or "",
            {"monthly": "Monthly Salary", "other": "Other"}.get(row.get("salary_type") or "daily", "Daily Wage"),
            payroll_qty_or_present(row),
            "" if other else (row.get("absent_days") or 0),
            "" if other else (row.get("unmarked_days") or 0),
            round(row.get("base_earnings") or 0, 2),
            "" if other else round(row.get("overtime_hours") or 0, 2),
            "" if other else round(row.get("overtime_amount") or 0, 2),
            round(row.get("other_additions") or row.get("adjustment_amount") or 0, 2),
            round(row.get("gross_amount") or 0, 2),
            round(row.get("previous_advance") or row.get("advance_outstanding") or row.get("opening_advance") or 0, 2),
            round(row.get("period_advance_total") or 0, 2),
            round(row.get("adjusted_this_month") or row.get("advance_deduction") or 0, 2),
            round(row.get("remaining_advance") or row.get("closing_advance") or 0, 2),
            round(row.get("other_deductions") or 0, 2),
            round(row.get("net_payable") or 0, 2),
            round(row.get("paid_amount") or 0, 2),
            round(row.get("remaining") or max(0.0, (row.get("net_payable") or 0) - (row.get("paid_amount") or 0)), 2),
            row.get("payment_status") or "Unpaid",
            " ".join(row.get("warnings") or []),
        ])
    labour_total = [""] * 21
    labour_total[0] = f"Totals ({len(labour_data)})"
    for col in (7, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19):
        labour_total[col - 1] = _sum_numeric(labour_data, col - 1) if labour_data else 0
    _write_header_block(labour_ws, "Labour-Wise Salary Details", {**meta, "from": month, "to": month}, len(labour_headers))
    _write_table(labour_ws, labour_headers, labour_data, money_cols={7, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19}, total_row=labour_total if labour_data else None)

    advance_ws = wb.create_sheet("Advances & Recoveries")
    advance_headers = [
        "Labour ID", "Labourer", "Advance ID", "Date", "Type", "Amount (INR)",
        "Payment Method", "Reference", "Linked Settlement", "Remarks",
    ]
    advance_data = []
    for row in advances:
        advance_data.append([
            row.get("labour_code") or "",
            row.get("labourer_name") or "",
            row.get("advance_code") or "",
            _fmt_date(row.get("advance_date")),
            "Advance given",
            round(row.get("amount") or 0, 2),
            row.get("payment_method") or "",
            row.get("reference_number") or "",
            "",
            row.get("notes") or "",
        ])
    for row in recoveries:
        advance_data.append([
            row.get("labour_code") or "",
            row.get("labourer_name") or "",
            row.get("advance_code") or "",
            _fmt_date((row.get("created_at") or "")[:10]),
            "Salary recovery",
            round(row.get("amount") or 0, 2),
            "",
            "",
            row.get("settlement_month") or month,
            "",
        ])
    advance_total = [""] * 10
    advance_total[0] = "Totals"
    advance_total[5] = round(sum(r[5] for r in advance_data), 2) if advance_data else 0
    _write_header_block(advance_ws, "Advance Transactions and Recoveries", {**meta, "from": month, "to": month}, len(advance_headers))
    _write_table(advance_ws, advance_headers, advance_data, money_cols={6}, total_row=advance_total if advance_data else None)

    ot_ws = wb.create_sheet("Overtime Details")
    ot_headers = [
        "Labour ID", "Labourer", "Salary Type", "Date", "Hours Worked",
        "OT Hours", "Hourly Rate (INR)", "OT Pay (INR)", "Status",
    ]
    ot_data = []
    for row in overtime:
        ot_data.append([
            row.get("labour_code") or "",
            row.get("labourer_name") or "",
            {"monthly": "Monthly Salary", "other": "Other"}.get(row.get("salary_type") or "daily", "Daily Wage"),
            _fmt_date(row.get("work_date")) if row.get("work_date") else "",
            round(row.get("hours_worked") or 0, 2),
            round(row.get("overtime_hours") or 0, 2),
            round(row.get("overtime_rate") or 0, 2),
            round(row.get("overtime_amount") or 0, 2),
            row.get("notes") or ("Approved" if row.get("overtime_approved") else "Approved overtime hours"),
        ])
    ot_total = [""] * 9
    ot_total[0] = "Totals"
    ot_total[7] = round(sum(r[7] for r in ot_data), 2) if ot_data else 0
    _write_header_block(ot_ws, "Overtime Details", {**meta, "from": month, "to": month}, len(ot_headers))
    _write_table(ot_ws, ot_headers, ot_data, money_cols={7, 8}, total_row=ot_total if ot_data else None)

    pay_ws = wb.create_sheet("Payment History")
    pay_headers = [
        "Labour ID", "Labourer", "Payment Date", "Amount (INR)", "Method",
        "Reference", "Remarks", "Recorded By",
    ]
    pay_data = []
    for row in payments:
        pay_data.append([
            row.get("labour_code") or "",
            row.get("labourer_name") or "",
            _fmt_date(row.get("payment_date")),
            round(row.get("amount") or 0, 2),
            row.get("method") or "",
            row.get("reference_number") or "",
            row.get("notes") or "",
            row.get("created_by") or "",
        ])
    pay_total = [""] * 8
    pay_total[0] = "Totals"
    pay_total[3] = round(sum(r[3] for r in pay_data), 2) if pay_data else 0
    _write_header_block(pay_ws, "Payment History", {**meta, "from": month, "to": month}, len(pay_headers))
    _write_table(pay_ws, pay_headers, pay_data, money_cols={4}, total_row=pay_total if pay_data else None)

    due_ws = wb.create_sheet("Outstanding Payables")
    due_headers = [
        "Labour ID", "Labourer", "Salary Type", "Net Payable (INR)", "Paid (INR)",
        "Balance (INR)", "Payment Status",
    ]
    due_data = []
    for row in outstanding:
        due_data.append([
            row.get("labour_code") or "",
            row.get("labourer_name") or "",
            {"monthly": "Monthly Salary", "other": "Other"}.get(row.get("salary_type") or "daily", "Daily Wage"),
            round(row.get("net_payable") or 0, 2),
            round(row.get("paid_amount") or 0, 2),
            round(row.get("remaining") or 0, 2),
            row.get("payment_status") or "Unpaid",
        ])
    due_total = [""] * 7
    due_total[0] = "Totals"
    due_total[3] = round(sum(r[3] for r in due_data), 2) if due_data else 0
    due_total[4] = round(sum(r[4] for r in due_data), 2) if due_data else 0
    due_total[5] = round(sum(r[5] for r in due_data), 2) if due_data else 0
    _write_header_block(due_ws, "Outstanding Payables", {**meta, "from": month, "to": month}, len(due_headers))
    _write_table(due_ws, due_headers, due_data, money_cols={4, 5, 6}, total_row=due_total if due_data else None)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def build_labour_wise_salary_workbook(payload, meta):
    wb = Workbook()
    ws = wb.active
    ws.title = "Labour-Wise Salary"
    lines = payload.get("lines") or []
    generated = meta.get("generated") or datetime.now().strftime("%d-%m-%Y %H:%M")
    from_value = meta.get("from") or payload.get("from_date") or ""
    to_value = meta.get("to") or payload.get("to_date") or ""
    headers = [
        "Labour ID", "Labourer", "Salary Type", "Present / Qty", "Absent", "Not Marked",
        "Base Earnings (INR)", "OT Hours", "OT Pay (INR)", "Other Additions (INR)", "Gross (INR)",
        "Previous Advance (INR)", "Advances Given (INR)", "Adjusted This Month (INR)", "Remaining Advance (INR)",
        "Other Deductions (INR)", "Net Payable (INR)", "Paid (INR)", "Balance (INR)",
        "Payment Status", "Warnings",
    ]
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    title_cell = ws.cell(row=1, column=1, value="Labour-Wise Salary Report")
    title_cell.font = TITLE_FONT
    title_cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 26
    company = meta.get("company_name") or ""
    period = f"Period: {_fmt_date(from_value)} to {_fmt_date(to_value)}"
    bits = [x for x in [company, period, f"Generated: {generated}"] if x]
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(headers))
    meta_cell = ws.cell(row=2, column=1, value="   |   ".join(bits))
    meta_cell.font = META_FONT
    rows = []
    for row in lines:
        other = (row.get("salary_type") or "daily") == "other"
        rows.append([
            row.get("labour_code") or "",
            row.get("labourer_name") or "",
            {"monthly": "Monthly Salary", "other": "Other"}.get(row.get("salary_type") or "daily", "Daily Wage"),
            payroll_qty_or_present(row),
            "" if other else (row.get("absent_days") or 0),
            "" if other else (row.get("unmarked_days") or 0),
            round(row.get("base_earnings") or 0, 2),
            "" if other else round(row.get("overtime_hours") or 0, 2),
            "" if other else round(row.get("overtime_amount") or 0, 2),
            round(row.get("other_additions") or row.get("adjustment_amount") or 0, 2),
            round(row.get("gross_amount") or 0, 2),
            round(row.get("previous_advance") or row.get("advance_outstanding") or row.get("opening_advance") or 0, 2),
            round(row.get("period_advance_total") or 0, 2),
            round(row.get("adjusted_this_month") or row.get("advance_deduction") or 0, 2),
            round(row.get("remaining_advance") or row.get("closing_advance") or 0, 2),
            round(row.get("other_deductions") or 0, 2),
            round(row.get("net_payable") or 0, 2),
            round(row.get("paid_amount") or 0, 2),
            round(row.get("remaining") or max(0.0, (row.get("net_payable") or 0) - (row.get("paid_amount") or 0)), 2),
            row.get("payment_status") or "Unpaid",
            " ".join(row.get("warnings") or []),
        ])
    total_row = None
    if rows:
        total_row = [""] * 21
        total_row[0] = f"Totals ({len(rows)})"
        for col in (7, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19):
            total_row[col - 1] = _sum_numeric(rows, col - 1)
    else:
        ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=len(headers))
        empty_cell = ws.cell(row=3, column=1, value="No payroll records for the selected period.")
        empty_cell.font = Font(size=10, color="666666", italic=True)
    _write_table(
        ws, headers, rows, start=4,
        money_cols={7, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19},
        total_row=total_row,
    )
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


SECTION_FILL = PatternFill("solid", fgColor="0F3D3E")
ACCENT_FILL = PatternFill("solid", fgColor="C4A35A")
LABEL_FILL = PatternFill("solid", fgColor="E8F1F0")
EMPTY_FILL = PatternFill("solid", fgColor="FBF7EE")
SECTION_FONT = Font(name="Calibri", color="FFFFFF", bold=True, size=11)
COVER_FONT = Font(name="Calibri", color="FFFFFF", bold=True, size=18)
COVER_SUB_FONT = Font(name="Calibri", color="F4E4C1", bold=True, size=12)
META_LINE_FONT = Font(name="Calibri", color="D7ECE8", size=10)
LABEL_FONT = Font(name="Calibri", bold=True, size=10, color="0F3D3E")
VALUE_FONT = Font(name="Calibri", size=10, color="1A1A1A")
NOTE_FONT = Font(name="Calibri", size=9, italic=True, color="5F6B6A")
DATA_FONT = Font(name="Calibri", size=9, color="1A1A1A")
QTY_FORMAT = "#,##0.00##"
PCT_FORMAT = '0"%"'
INT_FORMAT = "#,##0"
WO_HEADER_FONT = Font(name="Calibri", color="FFFFFF", bold=True, size=10)
WO_MED = Border(
    left=Side(style="medium", color="0F3D3E"),
    right=Side(style="medium", color="0F3D3E"),
    top=Side(style="medium", color="0F3D3E"),
    bottom=Side(style="medium", color="0F3D3E"),
)


DATETIME_FORMAT = 'dd-mm-yyyy hh:mm'


def _excel_date(value):
    if value in (None, "", "Not recorded", "N/A"):
        return None
    if isinstance(value, datetime):
        return datetime(value.year, value.month, value.day, value.hour, value.minute, value.second)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    text = str(value).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d-%m-%Y %H:%M", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _date_number_format(value):
    if isinstance(value, datetime) and (value.hour or value.minute or value.second):
        return DATETIME_FORMAT
    return DATE_FORMAT


def _display_value(value, empty="Not recorded"):
    if value in (None, ""):
        return empty
    return value


def _wo_print(ws, company, order_number, generated, title, header_row=5):
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.page_setup.paperSize = 9
    ws.page_setup.horizontalCentered = True
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.leftMargin = 0.45
    ws.page_setup.rightMargin = 0.45
    ws.page_setup.topMargin = 0.7
    ws.page_setup.bottomMargin = 0.55
    ws.oddHeader.left.text = company or ""
    ws.oddHeader.center.text = title or "Work Order Report"
    ws.oddHeader.right.text = order_number or ""
    ws.oddFooter.left.text = f"Generated {generated}"
    ws.oddFooter.center.text = "Confidential  |  Figures as recorded in the contractor portal"
    ws.oddFooter.right.text = "Page &P of &N"
    ws.print_title_rows = f"1:{header_row}"
    ws.sheet_view.showGridLines = False
    ws.sheet_view.zoomScale = 110
    ws.page_setup.scale = 70


def _apply_data_cell(cell, value, money=False, qty=False, percent=False, date_col=False):
    cell.border = THIN
    cell.font = DATA_FONT
    if isinstance(value, str) and value.startswith("="):
        cell.value = value
        if money:
            cell.number_format = INR_FORMAT
            cell.alignment = Alignment(horizontal="right", vertical="center")
        elif qty:
            cell.number_format = QTY_FORMAT
            cell.alignment = Alignment(horizontal="right", vertical="center")
        elif percent:
            cell.number_format = PCT_FORMAT
            cell.alignment = Alignment(horizontal="right", vertical="center")
        return
    if date_col:
        parsed = _excel_date(value)
        if parsed:
            cell.value = parsed
            cell.number_format = _date_number_format(parsed)
            cell.alignment = Alignment(horizontal="center", vertical="center")
            return
        cell.value = _display_value(value, "")
        cell.alignment = Alignment(horizontal="center", vertical="center")
        return
    if value in ("Not recorded", "N/A", "Not tracked", "Mixed", "Mixed compensation"):
        cell.value = value
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        cell.font = NOTE_FONT
        return
    cell.value = value
    if money and isinstance(value, (int, float)) and not isinstance(value, bool):
        cell.number_format = INR_FORMAT
        cell.alignment = Alignment(horizontal="right", vertical="center")
        return
    if percent and isinstance(value, (int, float)) and not isinstance(value, bool):
        cell.number_format = PCT_FORMAT
        cell.alignment = Alignment(horizontal="right", vertical="center")
        return
    if qty and isinstance(value, (int, float)) and not isinstance(value, bool):
        cell.number_format = QTY_FORMAT
        cell.alignment = Alignment(horizontal="right", vertical="center")
        return
    if isinstance(value, int) and not isinstance(value, bool):
        cell.number_format = INT_FORMAT
        cell.alignment = Alignment(horizontal="center", vertical="center")
        return
    if isinstance(value, float):
        cell.number_format = "#,##0.00"
        cell.alignment = Alignment(horizontal="right", vertical="center")
        return
    cell.alignment = Alignment(vertical="center", wrap_text=True)


def _write_wo_table(ws, headers, rows, start=4, money_cols=None, qty_cols=None,
                    date_cols=None, percent_cols=None, total_row=None, empty_message=None,
                    formula_total_cols=None, widths=None):
    money_cols = set(money_cols or [])
    qty_cols = set(qty_cols or [])
    date_cols = set(date_cols or [])
    percent_cols = set(percent_cols or [])
    col_count = max(len(headers), 1)
    last_col = get_column_letter(col_count)
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=start, column=col, value=header)
        cell.fill = HEADER_FILL
        cell.font = WO_HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN
    ws.row_dimensions[start].height = 32
    if not rows:
        ws.merge_cells(start_row=start + 1, start_column=1, end_row=start + 2, end_column=col_count)
        msg = ws.cell(row=start + 1, column=1, value=empty_message or "No records")
        msg.font = NOTE_FONT
        msg.fill = EMPTY_FILL
        msg.alignment = Alignment(vertical="center", horizontal="center", wrap_text=True)
        ws.row_dimensions[start + 1].height = 22
        ws.row_dimensions[start + 2].height = 22
        for col in range(1, col_count + 1):
            ws.cell(row=start + 1, column=col).fill = EMPTY_FILL
            ws.cell(row=start + 1, column=col).border = THIN
            ws.cell(row=start + 2, column=col).fill = EMPTY_FILL
            ws.cell(row=start + 2, column=col).border = THIN
        for idx, header in enumerate(headers, start=1):
            ws.column_dimensions[get_column_letter(idx)].width = (widths or {}).get(idx, min(max(14, len(str(header)) + 2), 36))
        ws.freeze_panes = ws.cell(row=start + 1, column=1)
        return {"header": start, "start": None, "end": None, "total": None}

    data_start = start + 1
    for r_idx, row in enumerate(rows, start=data_start):
        ws.row_dimensions[r_idx].height = 18
        for c_idx, value in enumerate(row, start=1):
            cell = ws.cell(row=r_idx, column=c_idx)
            _apply_data_cell(
                cell, value,
                money=c_idx in money_cols,
                qty=c_idx in qty_cols,
                percent=c_idx in percent_cols,
                date_col=c_idx in date_cols,
            )
        if (r_idx - data_start) % 2 == 1:
            for c_idx in range(1, col_count + 1):
                ws.cell(row=r_idx, column=c_idx).fill = ALT_FILL
    data_end = start + len(rows)
    last = data_end
    if formula_total_cols and rows:
        total_row = [""] * col_count
        total_row[0] = f"Totals ({len(rows)})"
        for col in formula_total_cols:
            letter = get_column_letter(col)
            total_row[col - 1] = f"=SUM({letter}{data_start}:{letter}{data_end})"
    if total_row:
        last = data_end + 1
        ws.row_dimensions[last].height = 20
        for c_idx, value in enumerate(total_row, start=1):
            cell = ws.cell(row=last, column=c_idx)
            _apply_data_cell(
                cell, value,
                money=c_idx in money_cols,
                qty=c_idx in qty_cols,
                percent=c_idx in percent_cols,
                date_col=False,
            )
            cell.font = Font(name="Calibri", size=9, bold=True, color="0F3D3E")
            cell.fill = TOTAL_FILL
    for idx, header in enumerate(headers, start=1):
        if widths and idx in widths:
            ws.column_dimensions[get_column_letter(idx)].width = widths[idx]
            continue
        max_len = len(str(header))
        for row in rows:
            if idx - 1 < len(row):
                raw = row[idx - 1]
                if not (isinstance(raw, str) and raw.startswith("=")):
                    max_len = max(max_len, min(len(str(raw if raw is not None else "")), 40))
        ws.column_dimensions[get_column_letter(idx)].width = min(max(12, max_len + 2), 42)
    ws.freeze_panes = ws.cell(row=data_start, column=1)
    ws.auto_filter.ref = f"A{start}:{last_col}{data_end}"
    ws.print_title_rows = f"1:{start}"
    return {"header": start, "start": data_start, "end": data_end, "total": last if total_row else None}


def _write_section_title(ws, row, title, col_count):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max(col_count, 1))
    for col in range(1, max(col_count, 1) + 1):
        cell = ws.cell(row=row, column=col)
        cell.fill = SECTION_FILL
        cell.border = THIN
    cell = ws.cell(row=row, column=1, value=title)
    cell.fill = SECTION_FILL
    cell.font = SECTION_FONT
    cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[row].height = 22
    return row + 1


def _write_kv_pairs(ws, pairs, start_row, label_col=1, value_col=2, value_span=1, money_keys=None):
    money_keys = set(money_keys or [])
    row = start_row
    for idx, (label, value) in enumerate(pairs):
        ws.row_dimensions[row].height = 18
        label_cell = ws.cell(row=row, column=label_col, value=label)
        label_cell.font = LABEL_FONT
        label_cell.fill = LABEL_FILL
        label_cell.border = THIN
        label_cell.alignment = Alignment(vertical="center", indent=1)
        if value_span > 1:
            ws.merge_cells(start_row=row, start_column=value_col, end_row=row, end_column=value_col + value_span - 1)
        value_cell = ws.cell(row=row, column=value_col)
        parsed = _excel_date(value)
        if label in money_keys and isinstance(value, (int, float)) and not isinstance(value, bool):
            value_cell.value = value
            value_cell.number_format = INR_FORMAT
            value_cell.font = VALUE_FONT
            value_cell.alignment = Alignment(vertical="center", horizontal="right")
        elif parsed:
            value_cell.value = parsed
            value_cell.number_format = _date_number_format(parsed)
            value_cell.font = VALUE_FONT
            value_cell.alignment = Alignment(vertical="center", horizontal="left")
        else:
            display = _display_value(value)
            value_cell.value = display
            missing = display in ("Not recorded", "N/A")
            value_cell.font = NOTE_FONT if missing else VALUE_FONT
            value_cell.alignment = Alignment(vertical="center", wrap_text=True)
        value_cell.border = THIN
        row_fill = ALT_FILL if idx % 2 == 1 else None
        if row_fill:
            value_cell.fill = row_fill
        for extra in range(1, value_span):
            extra_cell = ws.cell(row=row, column=value_col + extra)
            extra_cell.border = THIN
            if row_fill:
                extra_cell.fill = row_fill
        row += 1
    return row


def _sheet_title_block(ws, company, title, subtitle, col_count, address=""):
    for r in range(1, 4):
        for col in range(1, col_count + 1):
            ws.cell(row=r, column=col).fill = SECTION_FILL
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=col_count)
    c1 = ws.cell(row=1, column=1, value=company)
    c1.font = COVER_FONT
    c1.fill = SECTION_FILL
    c1.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 30
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=col_count)
    c2 = ws.cell(row=2, column=1, value=title)
    c2.font = COVER_SUB_FONT
    c2.fill = SECTION_FILL
    c2.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 20
    meta = subtitle
    if address:
        meta = f"{address}   |   {subtitle}"
    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=col_count)
    c3 = ws.cell(row=3, column=1, value=meta)
    c3.font = META_LINE_FONT
    c3.fill = SECTION_FILL
    c3.alignment = Alignment(horizontal="left", vertical="center", indent=1, wrap_text=True)
    ws.row_dimensions[3].height = 18
    for col in range(1, col_count + 1):
        cell = ws.cell(row=4, column=col)
        cell.fill = ACCENT_FILL
    ws.row_dimensions[4].height = 6
    return 6


def build_work_order_workbook(payload):
    company = payload.get("company") or {}
    order = payload.get("order") or {}
    summary = payload.get("summary") or {}
    generated = payload.get("generated") or datetime.now().strftime("%d-%m-%Y %H:%M")
    company_name = company.get("company_name") or "M/S I.S ENTERPRISE"
    company_address = company.get("company_address") or ""
    gst = company.get("gst_number") or ""
    order_number = order.get("order_number") or ""
    subtitle = f"Work Order {order_number}  |  Status: {order.get('status') or ''}  |  Generated: {generated}"
    if gst:
        subtitle = f"GST {gst}  |  {subtitle}"
    wb = Workbook()
    wb.properties.title = f"Work Order Report {order_number}"
    wb.properties.creator = company_name
    wb.properties.subject = "Work Order Execution & Material Statement"

    exec_ws = wb.active
    exec_ws.title = "Executive Summary"
    exec_cols = 6
    row = _sheet_title_block(
        exec_ws, company_name,
        "WORK ORDER EXECUTION & MATERIAL STATEMENT",
        subtitle, exec_cols, address=company_address,
    )
    identity_left = [
        ("Work Order Number", order.get("order_number")),
        ("Work Order Title", order.get("project_name")),
        ("Client / Department", order.get("client_name")),
        ("Division", order.get("division_name")),
        ("Supply / Substation", order.get("site_label")),
        ("Work Location", order.get("work_location")),
        ("Current Order Status", order.get("status")),
    ]
    identity_right = [
        ("Order Date", order.get("order_date")),
        ("Date of Commencement", order.get("due_date") or order.get("commencement_date")),
        ("Date of Completion", order.get("completion_date")),
        ("Start Date", order.get("start_date")),
        ("Expected Completion Date", order.get("expected_end_date")),
        ("Actual Completion Date", order.get("actual_completion_date") or "Not recorded"),
        ("Report Generated", generated),
        ("GST Number", gst or "Not recorded"),
        ("Company Phone", company.get("company_phone") or "Not recorded"),
    ]
    _write_kv_pairs(exec_ws, identity_left, row, 1, 2, value_span=1)
    _write_kv_pairs(exec_ws, identity_right, row, 4, 5, value_span=2)
    row = row + max(len(identity_left), len(identity_right)) + 1
    row = _write_section_title(exec_ws, row, "Financial and execution summary", exec_cols)
    metric_headers = ["Metric", "Value", "Notes"]
    metric_rows = summary.get("metrics") or []
    for col, header in enumerate(metric_headers, start=1):
        cell = exec_ws.cell(row=row, column=col, value=header)
        cell.fill = HEADER_FILL
        cell.font = WO_HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN
    exec_ws.merge_cells(start_row=row, start_column=3, end_row=row, end_column=exec_cols)
    exec_ws.row_dimensions[row].height = 22
    for idx, item in enumerate(metric_rows):
        r_idx = row + 1 + idx
        label, value, notes, kind = (list(item) + ["text"])[:4]
        label_cell = exec_ws.cell(row=r_idx, column=1, value=label)
        label_cell.font = Font(name="Calibri", size=9, bold=True, color="0F3D3E")
        label_cell.border = THIN
        label_cell.alignment = Alignment(vertical="center", indent=1)
        value_cell = exec_ws.cell(row=r_idx, column=2)
        value_cell.border = THIN
        value_cell.font = DATA_FONT
        if kind == "money" and isinstance(value, (int, float)):
            value_cell.value = value
            value_cell.number_format = INR_FORMAT
            value_cell.alignment = Alignment(horizontal="right", vertical="center")
        elif kind == "percent" and isinstance(value, (int, float)):
            value_cell.value = value
            value_cell.number_format = PCT_FORMAT
            value_cell.alignment = Alignment(horizontal="right", vertical="center")
        elif kind == "qty" and isinstance(value, (int, float)):
            value_cell.value = value
            value_cell.number_format = QTY_FORMAT
            value_cell.alignment = Alignment(horizontal="right", vertical="center")
        elif kind == "int" and isinstance(value, (int, float)):
            value_cell.value = int(value)
            value_cell.number_format = INT_FORMAT
            value_cell.alignment = Alignment(horizontal="right", vertical="center")
        else:
            value_cell.value = _display_value(value)
            if value in ("Not recorded", "N/A"):
                value_cell.font = NOTE_FONT
        exec_ws.merge_cells(start_row=r_idx, start_column=3, end_row=r_idx, end_column=exec_cols)
        note_cell = exec_ws.cell(row=r_idx, column=3, value=notes or "")
        note_cell.font = Font(name="Calibri", size=9, color="5F6B6A")
        note_cell.alignment = Alignment(wrap_text=True, vertical="center")
        note_cell.border = THIN
        for c_idx in range(4, exec_cols + 1):
            exec_ws.cell(row=r_idx, column=c_idx).border = THIN
        if idx % 2 == 1:
            for c_idx in range(1, exec_cols + 1):
                exec_ws.cell(row=r_idx, column=c_idx).fill = ALT_FILL
        ws_row = exec_ws.row_dimensions[r_idx]
        ws_row.height = 18
    notes_row = row + max(len(metric_rows), 1) + 2
    notes_row = _write_section_title(exec_ws, notes_row, "Report notes / important information", exec_cols)
    notes = payload.get("notes") or []
    exec_ws.merge_cells(start_row=notes_row, start_column=1, end_row=notes_row + 3, end_column=exec_cols)
    note_box = exec_ws.cell(row=notes_row, column=1, value=" ".join(notes))
    note_box.font = NOTE_FONT
    note_box.fill = EMPTY_FILL
    note_box.alignment = Alignment(wrap_text=True, vertical="top", indent=1)
    for extra_r in range(notes_row, notes_row + 4):
        for c_idx in range(1, exec_cols + 1):
            cell = exec_ws.cell(row=extra_r, column=c_idx)
            cell.fill = EMPTY_FILL
            cell.border = THIN
    exec_ws.row_dimensions[notes_row].height = 22
    exec_ws.column_dimensions["A"].width = 46
    exec_ws.column_dimensions["B"].width = 22
    exec_ws.column_dimensions["C"].width = 18
    exec_ws.column_dimensions["D"].width = 28
    exec_ws.column_dimensions["E"].width = 18
    exec_ws.column_dimensions["F"].width = 18
    _wo_print(exec_ws, company_name, order_number, generated, "Executive Summary")

    info_ws = wb.create_sheet("Order Information")
    info_cols = 4
    row = _sheet_title_block(info_ws, company_name, "Order Information", subtitle, info_cols, address=company_address)
    info_pairs = payload.get("order_fields") or []
    money_labels = set(payload.get("order_money_fields") or [])
    _write_kv_pairs(info_ws, info_pairs, row, 1, 2, value_span=3, money_keys=money_labels)
    info_ws.column_dimensions["A"].width = 32
    info_ws.column_dimensions["B"].width = 28
    info_ws.column_dimensions["C"].width = 22
    info_ws.column_dimensions["D"].width = 22
    _wo_print(info_ws, company_name, order_number, generated, "Order Information")

    mat_ws = wb.create_sheet("Description of Material")
    row = _sheet_title_block(mat_ws, company_name, "Description of Material", subtitle, 13, address=company_address)
    mat_headers = [
        "Sl. No.", "Material Code", "Material Description", "Unit", "Rate (INR)",
        "Ordered Quantity", "Total Quantity", "Amount (INR)", "Total Received Quantity",
        "Remaining to Receive", "Total Returned Quantity", "Net Retained Quantity", "Receipt Status",
    ]
    mat_rows = payload.get("materials") or []
    _write_wo_table(
        mat_ws, mat_headers, mat_rows, start=row,
        money_cols={5, 8}, qty_cols={6, 7, 9, 10, 11, 12},
        empty_message="No description of material recorded for this work order.",
        formula_total_cols={6, 7, 8, 9, 10, 11, 12} if mat_rows else None,
        widths={1: 12, 2: 18, 3: 42, 4: 12, 5: 16, 13: 20},
    )
    _wo_print(mat_ws, company_name, order_number, generated, "Description of Material")

    rec_ws = wb.create_sheet("Material Receipt History")
    row = _sheet_title_block(rec_ws, company_name, "Material Receipt History", subtitle, 12, address=company_address)
    rec_headers = [
        "Sl. No.", "SIN / Receipt Reference", "Receipt Date", "Work Order Number",
        "Material Code", "Material Description", "Unit", "Rate (INR)",
        "Received Quantity", "Receipt Amount (INR)", "Recorded By", "Remarks",
    ]
    rec_rows = payload.get("receipts") or []
    _write_wo_table(
        rec_ws, rec_headers, rec_rows, start=row,
        money_cols={8, 10}, qty_cols={9}, date_cols={3},
        empty_message="No material receipt transactions recorded for this work order.",
        formula_total_cols={9, 10} if rec_rows else None,
        widths={2: 22, 5: 18, 6: 42, 12: 28},
    )
    _wo_print(rec_ws, company_name, order_number, generated, "Material Receipt History")

    ret_ws = wb.create_sheet("Returned Material")
    row = _sheet_title_block(ret_ws, company_name, "Returned Material", subtitle, 13, address=company_address)
    ret_headers = [
        "Sl. No.", "Return Reference", "Return Date", "Work Order Number",
        "Material Code", "Material Description", "Unit", "Rate (INR)",
        "Returned Quantity", "Return Value (INR)", "Return Reason / Remarks",
        "Recorded By", "Stock Status",
    ]
    ret_rows = payload.get("returns") or []
    _write_wo_table(
        ret_ws, ret_headers, ret_rows, start=row,
        money_cols={8, 10}, qty_cols={9}, date_cols={3},
        empty_message="No returned material recorded",
        formula_total_cols={9, 10} if ret_rows else None,
        widths={2: 20, 5: 18, 6: 42, 11: 32},
    )
    _wo_print(ret_ws, company_name, order_number, generated, "Returned Material")

    asg_ws = wb.create_sheet("Assignments & Labour")
    row = _sheet_title_block(asg_ws, company_name, "Assignments & Labour Details", subtitle, 15, address=company_address)
    asg_headers = [
        "Sl. No.", "Assignment Number", "Work Date", "Work Description", "Division",
        "Assigned Labourers", "Labour Count", "Work Quantity", "Unit", "Rate",
        "Estimated Labour Cost (INR)", "Actual Labour Cost (INR)", "Payment Status",
        "Assignment Status", "Remarks",
    ]
    asg_rows = payload.get("assignments") or []
    _write_wo_table(
        asg_ws, asg_headers, asg_rows, start=row,
        money_cols={11, 12}, date_cols={3},
        empty_message="No assignments recorded for this work order.",
        formula_total_cols={11, 12} if asg_rows else None,
        widths={2: 18, 4: 36, 6: 36, 15: 28},
    )
    _wo_print(asg_ws, company_name, order_number, generated, "Assignments & Labour")

    am_ws = wb.create_sheet("Assignment Materials")
    row = _sheet_title_block(am_ws, company_name, "Assignment Materials / Material Consumption", subtitle, 14, address=company_address)
    am_headers = [
        "Sl. No.", "Assignment Reference", "Work Date", "Material Code", "Material Description",
        "Unit", "Allocated Quantity", "Issued Quantity", "Used / Consumed Quantity",
        "Returned Quantity", "Net Used Quantity", "Rate (INR)", "Actual Material Cost (INR)", "Remarks",
    ]
    am_rows = payload.get("assignment_materials") or []
    _write_wo_table(
        am_ws, am_headers, am_rows, start=row,
        money_cols={12, 13}, qty_cols={7, 8, 9, 11}, date_cols={3},
        empty_message="No assignment material consumption recorded for this work order.",
        formula_total_cols={7, 8, 9, 11, 13} if am_rows else None,
        widths={2: 18, 5: 36, 14: 28},
    )
    _wo_print(am_ws, company_name, order_number, generated, "Assignment Materials")

    exp_ws = wb.create_sheet("Expenses")
    row = _sheet_title_block(exp_ws, company_name, "Expenses", subtitle, 9, address=company_address)
    exp_headers = [
        "Sl. No.", "Expense Date", "Expense Reference", "Expense Category", "Description",
        "Amount (INR)", "Payment Method / Status", "Recorded By", "Remarks",
    ]
    exp_rows = payload.get("expenses") or []
    _write_wo_table(
        exp_ws, exp_headers, exp_rows, start=row,
        money_cols={6}, date_cols={2},
        empty_message="No expenses recorded for this work order.",
        formula_total_cols={6} if exp_rows else None,
        widths={3: 18, 5: 42, 9: 28},
    )
    _wo_print(exp_ws, company_name, order_number, generated, "Expenses")

    fin_ws = wb.create_sheet("Financial Statement")
    row = _sheet_title_block(fin_ws, company_name, "Financial Statement", subtitle, 10, address=company_address)
    finance = payload.get("finance") or {}
    sections = [
        ("A. Budget and allocation", finance.get("budget") or []),
        ("B. Estimated cost", finance.get("estimated") or []),
        ("C. Actual cost", finance.get("actual") or []),
        ("E. Budget utilisation", finance.get("utilisation") or []),
    ]
    for title, pairs in sections:
        row = _write_section_title(fin_ws, row, title, 10)
        money_labels = {label for label, value in pairs if isinstance(value, (int, float))}
        row = _write_kv_pairs(fin_ws, pairs, row, 1, 2, money_keys=money_labels) + 1
    row = _write_section_title(fin_ws, row, "D. Material reconciliation", 10)
    recon_headers = [
        "Material Code", "Description", "Ordered Qty", "Received Qty", "Remaining to Receive",
        "Returned Qty", "Net Retained Qty", "Consumption Qty", "Receipt Value (INR)", "Consumption Value (INR)",
    ]
    recon_rows = finance.get("reconciliation") or []
    _write_wo_table(
        fin_ws, recon_headers, recon_rows, start=row,
        money_cols={9, 10}, qty_cols={3, 4, 5, 6, 7},
        empty_message="No material lines recorded for reconciliation.",
        formula_total_cols={3, 4, 5, 6, 7, 9, 10} if recon_rows else None,
        widths={1: 18, 2: 42},
    )
    fin_ws.column_dimensions["A"].width = 42
    fin_ws.column_dimensions["B"].width = 28
    _wo_print(fin_ws, company_name, order_number, generated, "Financial Statement")

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def _num_or_blank(value):
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _mmr_header(ws, title, meta, col_count):
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(col_count, 1))
    title_cell = ws.cell(row=1, column=1, value=title)
    title_cell.font = TITLE_FONT
    title_cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 26
    company = meta.get("company_name") or ""
    generated = meta.get("generated") or datetime.now().strftime("%d-%m-%Y %H:%M")
    bits = [x for x in [
        company,
        f"Work Order: {meta.get('work_order') or 'All'}",
        f"Source: {meta.get('source_filter') or 'All'}",
        f"Generated: {generated}",
    ] if x]
    search = (meta.get("search") or "").strip()
    if search:
        bits.insert(2, f"Material: {search}")
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max(col_count, 1))
    meta_cell = ws.cell(row=2, column=1, value="   |   ".join(bits))
    meta_cell.font = META_FONT


def build_material_movement_workbook(groups, meta):
    wb = Workbook()
    lots = []
    for group in groups or []:
        lots.extend(group.get("lots") or [])

    summary_ws = wb.active
    summary_ws.title = "Summary"
    summary_headers = [
        "SL No", "Material Code", "Description", "Unit",
        "Order Material Qty", "Purchased Material Qty", "Stock Qty", "Total Available Qty",
    ]
    summary_data = []
    for idx, group in enumerate(groups or [], start=1):
        summary_data.append([
            idx,
            group.get("material_code") or "",
            group.get("name") or "",
            group.get("unit") or "",
            _num_or_blank(group.get("order_quantity")),
            _num_or_blank(group.get("purchased_quantity")),
            _num_or_blank(group.get("stock_quantity")),
            _num_or_blank(group.get("total_available")),
        ])
    summary_total = [""] * 8
    summary_total[0] = f"Totals ({len(summary_data)} materials)"
    summary_total[4] = round(sum((r[4] or 0) for r in summary_data), 4)
    summary_total[5] = round(sum((r[5] or 0) for r in summary_data), 4)
    summary_total[6] = round(sum((r[6] or 0) for r in summary_data), 4)
    summary_total[7] = round(sum((r[7] or 0) for r in summary_data), 4)
    _mmr_header(summary_ws, "Material Movement Report", meta, len(summary_headers))
    _write_table(
        summary_ws, summary_headers, summary_data,
        total_row=summary_total if summary_data else None,
    )

    order_ws = wb.create_sheet("Order Material")
    order_headers = [
        "Work Order", "Date", "Division", "Project", "Material Code", "Description", "Unit",
        "Approved Qty", "Received", "Returned", "Net", "Consumed", "Available", "Rate", "Amount",
    ]
    order_data = []
    for lot in lots:
        if lot.get("source_type") != "order":
            continue
        order_data.append([
            lot.get("order_number") or "",
            _fmt_date(lot.get("date")),
            lot.get("division_name") or "",
            lot.get("project_name") or lot.get("project") or "",
            lot.get("material_code") or "",
            lot.get("name") or "",
            lot.get("unit") or "",
            _num_or_blank(lot.get("approved_quantity")),
            _num_or_blank(lot.get("received")),
            _num_or_blank(lot.get("returned")),
            _num_or_blank(lot.get("net")),
            _num_or_blank(lot.get("consumed")),
            _num_or_blank(lot.get("available")),
            _num_or_blank(lot.get("rate")),
            _num_or_blank(lot.get("amount")),
        ])
    order_total = [""] * 15
    order_total[0] = "Totals"
    order_total[12] = round(sum((r[12] or 0) for r in order_data), 4)
    order_total[14] = round(sum((r[14] or 0) for r in order_data), 2)
    _mmr_header(order_ws, "Order Material Details", meta, len(order_headers))
    _write_table(
        order_ws, order_headers, order_data, money_cols={14, 15},
        total_row=order_total if order_data else None,
    )

    purchased_ws = wb.create_sheet("Purchased Material")
    purchased_headers = [
        "Purchased Invoice No", "Purchased Date", "Order Number", "Material Code", "Description",
        "Unit", "Purchased Qty", "Consumed", "Available", "Rate", "Amount", "Remarks",
    ]
    purchased_data = []
    for lot in lots:
        if lot.get("source_type") != "purchased":
            continue
        purchased_data.append([
            lot.get("purchase_number") or lot.get("source_label") or "",
            _fmt_date(lot.get("purchase_date") or lot.get("date")),
            lot.get("order_number") or "",
            lot.get("material_code") or "",
            lot.get("name") or "",
            lot.get("unit") or "",
            _num_or_blank(lot.get("quantity")),
            _num_or_blank(lot.get("consumed")),
            _num_or_blank(lot.get("available")),
            _num_or_blank(lot.get("rate")),
            _num_or_blank(lot.get("amount")),
            lot.get("remarks") or "",
        ])
    purchased_total = [""] * 12
    purchased_total[0] = "Totals"
    purchased_total[8] = round(sum((r[8] or 0) for r in purchased_data), 4)
    purchased_total[10] = round(sum((r[10] or 0) for r in purchased_data), 2)
    _mmr_header(purchased_ws, "Purchased Material Details", meta, len(purchased_headers))
    _write_table(
        purchased_ws, purchased_headers, purchased_data, money_cols={10, 11},
        total_row=purchased_total if purchased_data else None,
    )

    stock_ws = wb.create_sheet("Stock")
    stock_headers = [
        "Stock Date", "Material Code", "Description", "Unit", "Stock Qty", "Reserved",
        "Available", "Rate", "Stock Value", "Remarks", "Status",
    ]
    stock_data = []
    for lot in lots:
        if lot.get("source_type") != "stock":
            continue
        stock_data.append([
            _fmt_date(lot.get("date")),
            lot.get("material_code") or "",
            lot.get("name") or "",
            lot.get("unit") or "",
            _num_or_blank(lot.get("quantity")),
            _num_or_blank(lot.get("consumed")),
            _num_or_blank(lot.get("available")),
            _num_or_blank(lot.get("rate")),
            _num_or_blank(lot.get("amount")),
            lot.get("remarks") or lot.get("project") or "",
            lot.get("status") or "",
        ])
    stock_total = [""] * 11
    stock_total[0] = "Totals"
    stock_total[6] = round(sum((r[6] or 0) for r in stock_data), 4)
    stock_total[8] = round(sum((r[8] or 0) for r in stock_data), 2)
    _mmr_header(stock_ws, "Stock Details", meta, len(stock_headers))
    _write_table(
        stock_ws, stock_headers, stock_data, money_cols={8, 9},
        total_row=stock_total if stock_data else None,
    )

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def _mcs_xml(value):
    return (str(value or "")
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;"))


def _mcs_qty_text(value, blank_zero=False):
    if value in (None, ""):
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if abs(number) < 1e-9:
        return "" if blank_zero else "0"
    if abs(number - round(number)) < 1e-9:
        return str(int(round(number)))
    return f"{number:.4f}".rstrip("0").rstrip(".")


def _mcs_dot_date(value):
    if not value:
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%d.%m.%Y")
    text = str(value)
    if len(text) >= 10 and text[4] == "-":
        y, m, d = text[:10].split("-")
        return f"{d}.{m}.{y}"
    return text


def _mcs_party_line(party):
    text = (party or "").strip()
    if not text:
        return ""
    upper = text.upper()
    if upper.startswith("I.R.O"):
        return text
    if not (upper.startswith("M/S") or upper.startswith("M/S.")):
        text = f"M/S {text}"
    return f"i.r.o. {text}"


def _mcs_layout(sin_count):
    left_margin = 18
    right_margin = 18
    sl_w, unit_w, eo_w = 32, 38, 52
    total_w, cons_w, bal_w = 48, 62, 66
    min_desc = 170
    min_sin = 52 if sin_count <= 8 else (46 if sin_count <= 12 else 40)
    min_body = sl_w + min_desc + unit_w + eo_w + (min_sin * sin_count) + total_w + cons_w + bal_w
    a4w, a4h = landscape(A4)
    a3w, a3h = landscape(A3)
    if min_body + left_margin + right_margin <= a4w:
        pagesize = landscape(A4)
        usable = a4w - left_margin - right_margin
    elif min_body + left_margin + right_margin <= a3w:
        pagesize = landscape(A3)
        usable = a3w - left_margin - right_margin
    else:
        usable = min_body
        pagesize = (usable + left_margin + right_margin, a3h)
    extra = max(0, usable - min_body)
    desc_w = min_desc
    sin_w = min_sin
    if extra:
        if sin_count:
            desc_w = min_desc + extra * 0.62
            sin_w = min_sin + (extra * 0.38) / sin_count
        else:
            desc_w = min_desc + extra
    widths = [sl_w, desc_w, unit_w, eo_w] + [sin_w] * sin_count + [total_w, cons_w, bal_w]
    drift = usable - sum(widths)
    widths[1] += drift
    return pagesize, widths, left_margin, right_margin


def build_mcs_pdf(payload):
    sins = payload.get("sins") or []
    rows = payload.get("rows") or []
    generated = payload.get("generated") or datetime.now()
    generated_text = generated.strftime("%d-%m-%Y %H:%M") if hasattr(generated, "strftime") else str(generated)
    n_sins = len(sins)
    pagesize, col_widths, left_margin, right_margin = _mcs_layout(n_sins)
    page_w = pagesize[0] - left_margin - right_margin
    if n_sins <= 4:
        head_size, sin_size, cell_size = 8.2, 7.4, 8.2
    elif n_sins <= 8:
        head_size, sin_size, cell_size = 7.6, 6.8, 7.6
    else:
        head_size, sin_size, cell_size = 7.2, 6.4, 7.2

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=pagesize,
        leftMargin=left_margin, rightMargin=right_margin, topMargin=20, bottomMargin=30,
        title="MATERIAL CONSUMPTION STATEMENT",
    )
    base = official_styles()
    title_style = base["title"]
    party_style = base["party"]
    label_style = base["label"]
    value_style = base["value"]
    sub_style = ParagraphStyle("McsSub", parent=base["value"], fontSize=9, leading=12)
    head_style = ParagraphStyle(
        "McsHead", parent=base["head"], fontSize=head_size, leading=head_size + 2.4,
    )
    sin_head_style = ParagraphStyle(
        "McsSinHead", parent=base["head"], fontSize=sin_size, leading=sin_size + 2.4,
    )
    cell_style = ParagraphStyle(
        "McsCell", parent=base["cell"], fontSize=cell_size, leading=cell_size + 3,
    )
    unit_style = ParagraphStyle(
        "McsUnit", parent=base["cell_c"], fontSize=cell_size, leading=cell_size + 3,
    )
    sl_style = ParagraphStyle(
        "McsSl", parent=base["cell_c"], fontSize=cell_size, leading=cell_size + 3,
    )
    num_style = ParagraphStyle(
        "McsNum", parent=base["cell_r"], fontSize=cell_size, leading=cell_size + 3,
    )
    empty_style = base["empty"]

    def kv(label, value):
        return [
            Paragraph(_mcs_xml(label), label_style),
            Paragraph(_mcs_xml(value), value_style),
        ]

    project_id = (payload.get("project_id") or "").strip()
    order_number = (payload.get("order_number") or "").strip()
    if project_id and order_number and project_id != order_number:
        project_order = f"{project_id} / {order_number}"
    else:
        project_order = project_id or order_number
    meta_data = [
        kv("Memo No.", payload.get("memo_number")) + kv("Dated", _mcs_dot_date(payload.get("dated"))),
        kv("PO No.", payload.get("po_number")) + kv("Network No.", payload.get("network_number")),
        kv("Project ID & Order No.", project_order) + kv("Computer No.", payload.get("computer_no")),
        kv("Reservation No.", payload.get("reservation_number")) + kv("Req No.", payload.get("req_no")),
        [
            Paragraph("SUB", label_style),
            Paragraph(_mcs_xml(payload.get("subject")), sub_style),
            "",
            "",
        ],
    ]
    meta_table = Table(meta_data, colWidths=[page_w * 0.16, page_w * 0.42, page_w * 0.14, page_w * 0.28])
    meta_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("SPAN", (1, 4), (3, 4)),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("BOX", (0, 0), (-1, -1), 0.6, OFFICIAL_GRID),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, OFFICIAL_GRID),
        ("BACKGROUND", (0, 0), (0, -1), OFFICIAL_HEAD_BG),
        ("BACKGROUND", (2, 0), (2, 3), OFFICIAL_HEAD_BG),
    ]))

    header_top = [
        Paragraph("SL No.", head_style),
        Paragraph("Description", head_style),
        Paragraph("Unit", head_style),
        Paragraph("Qty as<br/>Per E.O.", head_style),
    ]
    if n_sins:
        header_top.append(Paragraph("Store Issue Note &amp; Date", head_style))
        header_top.extend([""] * (n_sins - 1))
        header_bottom = ["", "", "", ""]
        for sin in sins:
            number = sin.get("number") or ""
            dated = _mcs_dot_date(sin.get("date"))
            header_bottom.append(Paragraph(
                f"{_mcs_xml(number)}<br/>Dt-{dated}<br/>Receive Qty" if dated else f"{_mcs_xml(number)}<br/>Receive Qty",
                sin_head_style,
            ))
        header_top.extend([
            Paragraph("Total", head_style),
            Paragraph("Consumption", head_style),
            Paragraph("Balance /<br/>Return Qty", head_style),
        ])
        header_bottom.extend(["", "", ""])
        table_data = [header_top, header_bottom]
        header_rows = 2
    else:
        header_top.extend([
            Paragraph("Total", head_style),
            Paragraph("Consumption", head_style),
            Paragraph("Balance /<br/>Return Qty", head_style),
        ])
        table_data = [header_top]
        header_rows = 1

    for row in rows:
        cells = [
            Paragraph(str(row.get("sl_no") or ""), sl_style),
            Paragraph(_mcs_xml(row.get("description")), cell_style),
            Paragraph(_mcs_xml(row.get("unit")), unit_style),
            Paragraph(_mcs_qty_text(row.get("eo_qty")), num_style),
        ]
        for qty in (row.get("sin_quantities") or []):
            cells.append(Paragraph(_mcs_qty_text(qty, blank_zero=True), num_style))
        cells.extend([
            Paragraph(_mcs_qty_text(row.get("total")), num_style),
            Paragraph(_mcs_qty_text(row.get("consumption")), num_style),
            Paragraph(_mcs_qty_text(row.get("balance")), num_style),
        ])
        table_data.append(cells)

    if not rows:
        empty_cols = 7 + n_sins
        empty_row = [Paragraph("No Description of Material records for this work order.", empty_style)] + [""] * (empty_cols - 1)
        table_data.append(empty_row)

    table = Table(table_data, colWidths=col_widths, repeatRows=header_rows, splitByRow=1)
    last_three_start = 4 + n_sins
    style_cmds = [
        ("BACKGROUND", (0, 0), (-1, header_rows - 1), OFFICIAL_HEAD_BG),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, header_rows - 1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, OFFICIAL_GRID),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, header_rows - 1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, header_rows - 1), 5),
        ("TOPPADDING", (0, header_rows), (-1, -1), 4),
        ("BOTTOMPADDING", (0, header_rows), (-1, -1), 4),
        ("ALIGN", (0, header_rows), (0, -1), "CENTER"),
        ("ALIGN", (2, header_rows), (2, -1), "CENTER"),
        ("ALIGN", (3, header_rows), (-1, -1), "RIGHT"),
        ("ALIGN", (1, header_rows), (1, -1), "LEFT"),
    ]
    if n_sins:
        style_cmds.extend([
            ("SPAN", (0, 0), (0, 1)),
            ("SPAN", (1, 0), (1, 1)),
            ("SPAN", (2, 0), (2, 1)),
            ("SPAN", (3, 0), (3, 1)),
            ("SPAN", (4, 0), (3 + n_sins, 0)),
            ("SPAN", (last_three_start, 0), (last_three_start, 1)),
            ("SPAN", (last_three_start + 1, 0), (last_three_start + 1, 1)),
            ("SPAN", (last_three_start + 2, 0), (last_three_start + 2, 1)),
        ])
    if not rows:
        style_cmds.append(("SPAN", (0, header_rows), (-1, header_rows)))
    table.setStyle(TableStyle(style_cmds))

    elements = [
        Paragraph("MATERIAL CONSUMPTION STATEMENT", title_style),
    ]
    party_line = _mcs_party_line(payload.get("party"))
    if party_line:
        elements.append(Paragraph(_mcs_xml(party_line), party_style))
    elements.extend([
        HRFlowable(width="100%", thickness=0.7, color=OFFICIAL_RULE, spaceBefore=2, spaceAfter=8),
        meta_table,
        Spacer(1, 8),
        table,
    ])
    footer_meta = {
        "generated": generated_text,
        "document": "MATERIAL CONSUMPTION STATEMENT",
        "order": payload.get("order_number") or "",
        "left": left_margin,
        "right_m": right_margin,
    }
    doc.build(elements, canvasmaker=official_canvasmaker(footer_meta, pagesize))
    buf.seek(0)
    return buf


_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
         "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
         "Seventeen", "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _mb_qty_text(value):
    return _mcs_qty_text(value, blank_zero=False)


def _mb_chunk_words(n):
    n = int(n)
    if n <= 0:
        return ""
    if n < 20:
        return _ONES[n]
    if n < 100:
        return f"{_TENS[n // 10]} {_ONES[n % 10]}".strip()
    hundred = _ONES[n // 100]
    rest = _mb_chunk_words(n % 100)
    if rest:
        return f"{hundred} Hundred {rest}"
    return f"{hundred} Hundred"


def amount_in_words_inr(value):
    try:
        number = round(float(value or 0), 2)
    except (TypeError, ValueError):
        return ""
    if abs(number) < 0.005:
        return "Zero Rupees Only."
    sign = "Minus " if number < 0 else ""
    number = abs(number)
    paise = int(round(number * 100))
    rupees, paise = divmod(paise, 100)
    crore, rem = divmod(rupees, 10000000)
    lakh, rem = divmod(rem, 100000)
    thousand, rem = divmod(rem, 1000)
    hundred = rem
    parts = []
    if crore:
        parts.append(f"{_mb_chunk_words(crore)} Crore")
    if lakh:
        parts.append(f"{_mb_chunk_words(lakh)} Lakh")
    if thousand:
        parts.append(f"{_mb_chunk_words(thousand)} Thousand")
    if hundred:
        parts.append(_mb_chunk_words(hundred))
    rupee_words = " ".join(p for p in parts if p).replace("  ", " ").strip() or "Zero"
    if paise:
        return f"{sign}{rupee_words} Rupees and {_mb_chunk_words(paise)} Paise Only."
    return f"{sign}{rupee_words} Rupees Only."


def _indian_int(n):
    negative = n < 0
    s = str(int(abs(n)))
    if len(s) <= 3:
        out = s
    else:
        last3 = s[-3:]
        rest = s[:-3]
        groups = []
        while rest:
            groups.append(rest[-2:])
            rest = rest[:-2]
        out = ",".join(reversed(groups)) + "," + last3
    return f"-{out}" if negative else out


def _mb_rs_p(amount):
    if amount in (None, ""):
        return "", ""
    try:
        paise_total = int(round(float(amount) * 100))
    except (TypeError, ValueError):
        return "", ""
    negative = paise_total < 0
    paise_total = abs(paise_total)
    rupees, paise = divmod(paise_total, 100)
    rs = _indian_int(rupees)
    if negative:
        rs = f"-{rs}"
    return rs, f"{paise:02d}"


def _mb_wrap(text, font, size, width):
    raw = " ".join(str(text or "").split())
    if not raw:
        return [""]
    words = raw.split(" ")
    lines, current = [], ""
    for word in words:
        trial = word if not current else f"{current} {word}"
        if pdfmetrics.stringWidth(trial, font, size) <= width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def _mb_col_layout(page_width, left):
    usable = page_width - left * 2
    sl_w, unit_w, qty_w = 28, 38, 58
    rate_w, upto_w, since_w, rem_w = 58, 72, 72, 52
    desc_w = usable - (sl_w + unit_w + qty_w + rate_w + upto_w + since_w + rem_w)
    widths = [sl_w, unit_w, qty_w, desc_w, rate_w, upto_w, since_w, rem_w]
    xs = [left]
    for w in widths[:-1]:
        xs.append(xs[-1] + w)
    return widths, xs, usable


def _mb_draw_hline(c, x1, x2, y):
    c.setStrokeColor(colors.black)
    c.setLineWidth(0.5)
    c.line(x1, y, x2, y)


def _mb_draw_vlines(c, xs, right, y_top, y_bot):
    c.setStrokeColor(colors.black)
    c.setLineWidth(0.5)
    for x in xs + [right]:
        c.line(x, y_top, x, y_bot)


def _mb_text(c, x, y, text, font="Times-Roman", size=9, align="left"):
    c.setFont(font, size)
    c.setFillColor(colors.black)
    value = "" if text is None else str(text)
    if align == "right":
        c.drawRightString(x, y, value)
    elif align == "center":
        c.drawCentredString(x, y, value)
    else:
        c.drawString(x, y, value)


def build_mb_bill_pdf(payload):
    items = payload.get("items") or []
    generated = payload.get("generated") or datetime.now()
    generated_text = generated.strftime("%d-%m-%Y %H:%M") if hasattr(generated, "strftime") else str(generated)
    work_total = float(payload.get("work_total") or 0)
    cgst_pct = payload.get("cgst_percent")
    sgst_pct = payload.get("sgst_percent")
    cgst_amount = payload.get("cgst_amount")
    sgst_amount = payload.get("sgst_amount")
    bill_total = float(payload.get("bill_total") or 0)
    amount_words = payload.get("amount_in_words") or amount_in_words_inr(bill_total)

    buf = io.BytesIO()
    footer_meta = {
        "generated": generated_text,
        "document": "FINAL PAYMENT OF RUNNING ACCOUNT BILL - C",
        "order": payload.get("order_number") or payload.get("po_number") or "",
        "left": 28,
        "right_m": 28,
    }
    c = OfficialCanvas(buf, pagesize=A4, footer_meta=footer_meta)
    c.setTitle("FINAL PAYMENT OF RUNNING ACCOUNT BILL - C")
    page_w, page_h = A4
    left = 28
    right = page_w - 28
    top = page_h - 24
    bottom = 36
    widths, xs, usable = _mb_col_layout(page_w, left)
    page_no = {"n": 0}
    y_box_top = {"v": 0}

    def new_page():
        if page_no["n"]:
            c.showPage()
        page_no["n"] += 1
        c.setFillColor(OFFICIAL_INK)
        c.setStrokeColor(OFFICIAL_INK)
        return top

    def ensure_space(y, needed):
        if y - needed < bottom:
            _mb_draw_hline(c, left, right, y)
            _mb_draw_vlines(c, xs, right, y_box_top["v"], y)
            return new_page()
        return y

    def draw_form_header(y):
        c.setStrokeColor(colors.black)
        c.setLineWidth(0.8)
        c.rect(left, y - 16, usable, 18, stroke=1, fill=0)
        inv = payload.get("invoice_no") or ""
        inv_date = payload.get("invoice_date") or ""
        po_no = payload.get("po_number") or ""
        _mb_text(c, left + 4, y - 12, f"Invoice No: {inv}", "Times-Bold", 8)
        _mb_text(c, left + usable * 0.42, y - 12, f"Dt- {inv_date}", "Times-Roman", 8)
        _mb_text(c, right - 4, y - 12, f"PO No - {po_no}", "Times-Bold", 8, align="right")
        y -= 32
        _mb_text(c, left + usable / 2, y, "WEST BENGAL STATE ELECTRICITY DISTRIBUTION COMPANY LIMITED",
                 "Times-Bold", 11, align="center")
        y -= 13
        _mb_text(c, left + usable / 2, y, "(A Government of West Bengal Enterprise)",
                 "Times-Italic", 8, align="center")
        y -= 12
        note = "(Final payments must invariably be made on forms printed on yellow paper which should not be used for intermediate payments)"
        _mb_text(c, left + usable / 2, y, note, "Times-Italic", 6.5, align="center")
        y -= 16
        _mb_text(c, left + usable / 2, y, "FINAL PAYMENT OF RUNNING ACCOUNT BILL - C",
                 "Times-Bold", 12, align="center")
        y -= 12
        _mb_text(c, left + usable / 2, y,
                 "(For Contractor and suppliers - This form provides only payments for works or supplies actually measured)",
                 "Times-Italic", 7, align="center")
        y -= 14
        _mb_text(c, left, y, "FINAL BILL", "Times-Bold", 9)
        y -= 16
        work_lines = _mb_wrap(payload.get("name_of_work") or "", "Times-Roman", 8, usable - 96)
        agree_lines = _mb_wrap(payload.get("agreement_ref") or "", "Times-Roman", 8, usable - 160)
        work_h = max(10, 10 * min(len(work_lines), 6))
        agree_h = max(10, 10 * min(len(agree_lines), 2))
        box_h = 12 + 12 + 12 + 14 + work_h + 14 + 12 + agree_h + 14 + 10
        c.setLineWidth(0.6)
        c.rect(left, y - box_h, usable, box_h, stroke=1, fill=0)
        inner = y - 10
        vendor = payload.get("vendor_code") or ""
        _mb_text(c, left + 6, inner, "Division", "Times-Bold", 8)
        _mb_text(c, left + 70, inner, payload.get("division") or "", "Times-Roman", 8)
        _mb_text(c, left + usable * 0.55, inner, "Sub-Division", "Times-Bold", 8)
        _mb_text(c, left + usable * 0.70, inner, payload.get("sub_division") or "", "Times-Roman", 8)
        inner -= 12
        _mb_text(c, left + 6, inner, "Vendor Code", "Times-Bold", 8)
        _mb_text(c, left + 70, inner, vendor, "Times-Roman", 8)
        _mb_text(c, left + usable * 0.55, inner, "Cash Book Voucher No.", "Times-Bold", 8)
        _mb_text(c, left + usable * 0.78, inner, payload.get("voucher_no") or "", "Times-Roman", 8)
        inner -= 12
        _mb_text(c, left + usable * 0.55, inner, "Voucher Date", "Times-Bold", 8)
        _mb_text(c, left + usable * 0.78, inner, payload.get("voucher_date") or "", "Times-Roman", 8)
        inner -= 14
        _mb_text(c, left + 6, inner, "Name of Contractor or Supplier", "Times-Bold", 8)
        _mb_text(c, left + 160, inner, payload.get("contractor_name") or "", "Times-Roman", 9)
        inner -= 14
        _mb_text(c, left + 6, inner, "Name of work", "Times-Bold", 8)
        for i, line in enumerate(work_lines[:6]):
            _mb_text(c, left + 80, inner - i * 10, line, "Times-Roman", 8)
        inner -= work_h + 4
        _mb_text(c, left + 6, inner, "Purpose of supply", "Times-Bold", 8)
        purpose = payload.get("purpose_of_supply") or ""
        _mb_text(c, left + 100, inner, purpose, "Times-Roman", 8)
        _mb_text(c, left + 250, inner, "1. Stock     2. Purchase for issue     Direct to work", "Times-Roman", 7)
        inner -= 12
        _mb_text(c, left + 6, inner, "Serial No. of this bill", "Times-Bold", 8)
        _mb_text(c, left + 120, inner, payload.get("bill_serial") or "", "Times-Roman", 8)
        _mb_text(c, left + usable * 0.52, inner, "No. and date of last bill for this work", "Times-Bold", 8)
        _mb_text(c, left + usable * 0.86, inner, payload.get("last_bill_ref") or "", "Times-Roman", 8)
        inner -= 12
        _mb_text(c, left + 6, inner, "Reference to agreement No.", "Times-Bold", 8)
        for i, line in enumerate(agree_lines[:2]):
            _mb_text(c, left + 140, inner - i * 10, line, "Times-Roman", 8)
        inner -= agree_h + 2
        _mb_text(c, left + 6, inner, "Date of written order to commence work", "Times-Bold", 8)
        _mb_text(c, left + 200, inner, payload.get("commencement_date") or "", "Times-Roman", 8)
        _mb_text(c, left + usable * 0.58, inner, "Date of actual completion of work", "Times-Bold", 8)
        _mb_text(c, left + usable * 0.86, inner, payload.get("completion_date") or "", "Times-Roman", 8)
        y = y - box_h - 14
        _mb_text(c, left, y, "I - Account of work done or Supplies made", "Times-Bold", 10)
        return y - 10

    def draw_table_header(y, brought_forward=None):
        header_h = 46
        y = ensure_space(y, header_h + 18)
        top_y = y
        bot = y - header_h
        c.setFillColor(OFFICIAL_HEAD_BG)
        c.rect(left, bot, usable, header_h, stroke=0, fill=1)
        c.setFillColor(OFFICIAL_INK)
        _mb_draw_hline(c, left, right, top_y)
        _mb_draw_hline(c, left, right, bot)
        _mb_draw_vlines(c, xs, right, top_y, bot)
        labels = [
            ("1\nSL No.", xs[0] + widths[0] / 2, "center"),
            ("2\nUnit", xs[1] + widths[1] / 2, "center"),
            ("3\nQuantity executed /\nsupplied up-to-date", xs[2] + widths[2] / 2, "center"),
            ("4\nItems of work / supplies\n(Grouped under sub-heads)", xs[3] + 4, "left"),
            ("5\nRate", xs[4] + widths[4] / 2, "center"),
            ("6\nAmount\nUp-to-date", xs[5] + widths[5] / 2, "center"),
            ("7\nAmount\nSince previous bill", xs[6] + widths[6] / 2, "center"),
            ("8\nRemarks", xs[7] + widths[7] / 2, "center"),
        ]
        for text, x, align in labels:
            parts = text.split("\n")
            start = y - 12
            for part in parts:
                if align == "left":
                    _mb_text(c, x, start, part, "Times-Bold", 6.5)
                else:
                    _mb_text(c, x, start, part, "Times-Bold", 6.5, align="center")
                start -= 9
        y_box_top["v"] = top_y
        y = bot
        if brought_forward is not None:
            y = draw_total_row(y, "Brought forward", brought_forward, bold=True)
        return y

    def close_table(y):
        _mb_draw_hline(c, left, right, y)
        _mb_draw_vlines(c, xs, right, y_box_top["v"], y)
        return y

    def draw_item_row(y, item):
        desc = item.get("description") or ""
        code = item.get("gl_code") or ""
        desc_text = f"{code}  {desc}".strip() if code else desc
        desc_lines = _mb_wrap(desc_text, "Times-Roman", 8, widths[3] - 8)
        remark_lines = _mb_wrap(item.get("remarks") or "", "Times-Roman", 7.5, widths[7] - 6)
        line_count = max(len(desc_lines), len(remark_lines), 1)
        row_h = max(18, 12 + line_count * 10)
        if y - row_h < bottom + 22:
            rs, p = _mb_rs_p(item.get("_running_before"))
            y = draw_total_row(y, "Carried forward", item.get("_running_before"), bold=True)
            close_table(y)
            y = new_page()
            y = draw_table_header(y, brought_forward=item.get("_running_before"))
        top_y = y
        y -= row_h
        _mb_draw_hline(c, left, right, y)
        _mb_text(c, xs[0] + widths[0] / 2, top_y - 12, item.get("sl_no") or "", "Times-Roman", 8, "center")
        _mb_text(c, xs[1] + widths[1] / 2, top_y - 12, item.get("unit") or "", "Times-Roman", 8, "center")
        _mb_text(c, xs[2] + widths[2] - 4, top_y - 12, _mb_qty_text(item.get("quantity")), "Times-Roman", 8, "right")
        for i, line in enumerate(desc_lines):
            _mb_text(c, xs[3] + 4, top_y - 12 - i * 10, line, "Times-Roman", 8)
        rate = item.get("rate")
        rate_text = "" if rate in (None, "") else f"{float(rate):,.2f}"
        _mb_text(c, xs[4] + widths[4] - 4, top_y - 12, rate_text, "Times-Roman", 8, "right")
        rs, p = _mb_rs_p(item.get("amount"))
        amt = f"{rs}.{p}" if rs else ""
        _mb_text(c, xs[5] + widths[5] - 4, top_y - 12, amt, "Times-Roman", 8, "right")
        since = item.get("since_previous")
        if since not in (None, ""):
            srs, sp = _mb_rs_p(since)
            _mb_text(c, xs[6] + widths[6] - 4, top_y - 12, f"{srs}.{sp}", "Times-Roman", 8, "right")
        for i, line in enumerate(remark_lines[:line_count]):
            _mb_text(c, xs[7] + 3, top_y - 12 - i * 10, line, "Times-Roman", 7.5)
        return y

    def draw_total_row(y, label, amount, bold=False):
        row_h = 16
        if y - row_h < bottom:
            close_table(y)
            y = new_page()
            y = draw_table_header(y)
        top_y = y
        y -= row_h
        _mb_draw_hline(c, left, right, y)
        font = "Times-Bold" if bold else "Times-Roman"
        _mb_text(c, xs[3] + 4, top_y - 11, label, font, 8)
        rs, p = _mb_rs_p(amount)
        if rs:
            _mb_text(c, xs[5] + widths[5] - 4, top_y - 11, f"{rs}.{p}", font, 8, "right")
        return y

    y = new_page()
    y = draw_form_header(y)
    y = draw_table_header(y)
    running = 0.0
    for item in items:
        item = dict(item)
        item["_running_before"] = running
        amt = item.get("amount")
        if amt not in (None, ""):
            running = round(running + float(amt), 2)
        y = draw_item_row(y, item)

    y = draw_total_row(y, "Grand Total", work_total, bold=True)
    if cgst_pct not in (None, "") and float(cgst_pct or 0) > 0:
        pct = f"{float(cgst_pct):g}"
        y = draw_total_row(y, f"Add:- CGST @ {pct}%", cgst_amount, bold=False)
    if sgst_pct not in (None, "") and float(sgst_pct or 0) > 0:
        pct = f"{float(sgst_pct):g}"
        y = draw_total_row(y, f"SGST @ {pct}%", sgst_amount, bold=False)
    y = draw_total_row(y, "Total Bill Value Rs:-", bill_total, bold=True)
    words_h = 28
    if y - words_h < bottom:
        close_table(y)
        y = new_page()
        y = draw_table_header(y, brought_forward=bill_total)
    top_y = y
    y -= words_h
    _mb_draw_hline(c, left, right, y)
    word_lines = _mb_wrap(amount_words, "Times-Italic", 8, usable - 16)
    for i, line in enumerate(word_lines[:2]):
        _mb_text(c, left + 8, top_y - 12 - i * 10, line, "Times-Italic", 8)
    y = close_table(y)

    def section_gap(y, needed):
        if y - needed < bottom + 8:
            return new_page() - 8
        return y - 12

    y = section_gap(y, 70)
    _mb_text(c, left, y, "Total value of work done or supplies made to date", "Times-Roman", 8)
    _mb_text(c, left + usable * 0.62, y, "(A)", "Times-Bold", 8)
    rs, p = _mb_rs_p(work_total)
    _mb_text(c, right, y, f"{rs}.{p}" if rs else "", "Times-Bold", 8, "right")
    y -= 14
    _mb_text(c, left, y, "Deduct value of work or supplies shown on previous bill", "Times-Roman", 8)
    prev = payload.get("previous_bill_amount")
    if prev not in (None, ""):
        rs, p = _mb_rs_p(prev)
        _mb_text(c, right, y, f"{rs}.{p}", "Times-Roman", 8, "right")
    y -= 14
    _mb_text(c, left, y, "Net value of work or supplies since previous bill", "Times-Roman", 8)
    _mb_text(c, left + usable * 0.62, y, "(F)", "Times-Bold", 8)
    net_since = payload.get("net_since_previous")
    if net_since not in (None, ""):
        rs, p = _mb_rs_p(net_since)
        _mb_text(c, right, y, f"{rs}.{p}", "Times-Bold", 8, "right")
    y -= 14
    _mb_text(c, left, y, "Figure (F) in words", "Times-Roman", 8)
    if payload.get("net_since_words"):
        _mb_text(c, left + 110, y, payload.get("net_since_words"), "Times-Italic", 8)

    y = section_gap(y, 110)
    _mb_text(c, left, y, "II. Certificate and Signature", "Times-Bold", 10)
    y -= 16
    c.setLineWidth(0.5)
    c.rect(left, y - 88, usable, 92, stroke=1, fill=0)
    inner = y - 12
    _mb_text(c, left + 8, inner, "The Measurements were made by", "Times-Roman", 8)
    c.line(left + 160, inner - 1, left + 320, inner - 1)
    _mb_text(c, left + 328, inner, "on", "Times-Roman", 8)
    c.line(left + 344, inner - 1, left + 430, inner - 1)
    _mb_text(c, left + 438, inner, "and are recorded at page", "Times-Roman", 8)
    inner -= 16
    _mb_text(c, left + 8, inner, "of Measurement book No.", "Times-Roman", 8)
    c.line(left + 130, inner - 1, left + 250, inner - 1)
    _mb_text(c, left + 258, inner, "No advance payment has been made previously without detailed Measurement.", "Times-Roman", 7)
    inner -= 22
    _mb_text(c, left + 8, inner, "Prepared By", "Times-Bold", 8)
    c.line(left + 70, inner - 1, left + 200, inner - 1)
    _mb_text(c, left + 220, inner, "Checked By", "Times-Bold", 8)
    c.line(left + 278, inner - 1, left + 420, inner - 1)
    inner -= 20
    _mb_text(c, left + 8, inner, "Date of Signature of Officer preparing the bill", "Times-Roman", 8)
    c.line(left + 220, inner - 1, left + 340, inner - 1)
    _mb_text(c, left + 350, inner, "(Rank)", "Times-Roman", 8)
    c.line(left + 385, inner - 1, right - 8, inner - 1)
    inner -= 18
    _mb_text(c, left + 8, inner, "Signature of Contractor", "Times-Roman", 8)
    c.line(left + 120, inner - 1, left + 250, inner - 1)
    _mb_text(c, left + 260, inner, "Date of Signature of Officer authorising payment", "Times-Roman", 8)
    c.line(left + 470, inner - 1, right - 8, inner - 1)
    y = inner - 18

    y = section_gap(y, 240)
    _mb_text(c, left, y, "III - Memorandum of Payment", "Times-Bold", 10)
    y -= 8
    memo_top = y
    memo_h = 210
    if y - memo_h < bottom:
        y = new_page() - 4
        _mb_text(c, left, y, "III - Memorandum of Payment", "Times-Bold", 10)
        y -= 8
        memo_top = y
    c.setLineWidth(0.5)
    c.rect(left, memo_top - memo_h, usable, memo_h, stroke=1, fill=0)
    inner = memo_top - 14
    _mb_text(c, left + 8, inner, "1.", "Times-Bold", 8)
    _mb_text(c, left + 24, inner, "Total value of work actually measured, as per Account I Col. 5 Entry (A)", "Times-Roman", 8)
    rs, p = _mb_rs_p(work_total)
    _mb_text(c, right - 8, inner, f"{rs}.{p}" if rs else "", "Times-Bold", 8, "right")
    inner -= 16
    _mb_text(c, left + 8, inner, "2.", "Times-Bold", 8)
    _mb_text(c, left + 24, inner, "Deduct amount withheld :-", "Times-Roman", 8)
    inner -= 13
    _mb_text(c, left + 36, inner, "(a)  From previous bill, as per last Running Account Bill", "Times-Roman", 8)
    withheld_prev = payload.get("withheld_previous")
    if withheld_prev not in (None, ""):
        rs, p = _mb_rs_p(withheld_prev)
        _mb_text(c, right - 8, inner, f"{rs}.{p}", "Times-Roman", 8, "right")
    inner -= 13
    _mb_text(c, left + 36, inner, "(b)  From this Bill", "Times-Roman", 8)
    withheld_now = payload.get("withheld_current")
    if withheld_now not in (None, ""):
        rs, p = _mb_rs_p(withheld_now)
        _mb_text(c, right - 8, inner, f"{rs}.{p}", "Times-Roman", 8, "right")
    inner -= 14
    _mb_text(c, left + 8, inner, "3.", "Times-Bold", 8)
    _mb_text(c, left + 24, inner, 'Balance i.e. "Up-to-date" payments  (items 1 - 2)', "Times-Roman", 8)
    if payload.get("upto_date_payment") not in (None, ""):
        rs, p = _mb_rs_p(payload.get("upto_date_payment"))
        _mb_text(c, right - 8, inner, f"{rs}.{p}", "Times-Bold", 8, "right")
    inner -= 14
    _mb_text(c, left + 8, inner, "4.", "Times-Bold", 8)
    _mb_text(c, left + 24, inner, "Total amount of payments already made as per entry (K) of last Running Account Bill No.", "Times-Roman", 8)
    if payload.get("payments_already_made") not in (None, ""):
        rs, p = _mb_rs_p(payload.get("payments_already_made"))
        _mb_text(c, right - 8, inner, f"{rs}.{p}", "Times-Roman", 8, "right")
    inner -= 14
    _mb_text(c, left + 8, inner, "5.", "Times-Bold", 8)
    _mb_text(c, left + 24, inner, "Payments now to be made, as detailed below :-", "Times-Roman", 8)
    inner -= 13
    _mb_text(c, left + 36, inner, "(a)  By recovery of accounts creditable to this work", "Times-Roman", 8)
    inner -= 13
    _mb_text(c, left + 36, inner, "(b)  By recovery of accounts creditable to other works or heads of accounts", "Times-Roman", 8)
    inner -= 13
    _mb_text(c, left + 36, inner, "(c)  By Cheque", "Times-Roman", 8)
    inner -= 14
    _mb_text(c, left + 8, inner, "Net amount payable", "Times-Bold", 8)
    if payload.get("net_payable") not in (None, ""):
        rs, p = _mb_rs_p(payload.get("net_payable"))
        _mb_text(c, right - 8, inner, f"{rs}.{p}", "Times-Bold", 8, "right")
    inner -= 16
    _mb_text(c, left + 8, inner, "Pay (", "Times-Roman", 8)
    c.line(left + 36, inner - 1, left + 360, inner - 1)
    _mb_text(c, left + 364, inner, ")", "Times-Roman", 8)
    _mb_text(c, left + 380, inner, "By Cheque", "Times-Roman", 8)
    inner -= 16
    _mb_text(c, left + 8, inner, "Received $ (", "Times-Roman", 8)
    c.line(left + 70, inner - 1, left + 360, inner - 1)
    _mb_text(c, left + 364, inner, ") as per above memorandum on account of this work.", "Times-Roman", 8)
    inner -= 14
    _mb_text(c, left + 8, inner, "(Amount in words)", "Times-Italic", 7)
    if payload.get("net_payable_words"):
        _mb_text(c, left + 100, inner, payload.get("net_payable_words"), "Times-Italic", 8)
    y = memo_top - memo_h - 10

    y = section_gap(y, 90)
    c.setLineWidth(0.5)
    c.rect(left, y - 78, usable, 82, stroke=1, fill=0)
    inner = y - 14
    _mb_text(c, left + 8, inner, "Dated the", "Times-Roman", 8)
    c.line(left + 58, inner - 1, left + 160, inner - 1)
    _mb_text(c, left + 170, inner, "20", "Times-Roman", 8)
    _mb_text(c, right - 90, inner, "Official Stamp", "Times-Bold", 8)
    c.rect(right - 96, inner - 40, 80, 36, stroke=1, fill=0)
    inner -= 22
    _mb_text(c, left + 8, inner, "Witness", "Times-Bold", 8)
    c.line(left + 50, inner - 1, left + 220, inner - 1)
    _mb_text(c, left + 250, inner, "Contractor's Full Signature", "Times-Bold", 8)
    c.line(left + 380, inner - 1, right - 110, inner - 1)
    inner -= 20
    _mb_text(c, left + 8, inner, "Paid by me, vide cheque No.", "Times-Roman", 8)
    c.line(left + 140, inner - 1, left + 250, inner - 1)
    _mb_text(c, left + 258, inner, "Dated", "Times-Roman", 8)
    c.line(left + 290, inner - 1, left + 380, inner - 1)
    inner -= 16
    _mb_text(c, left + 8, inner, "Bank", "Times-Roman", 8)
    c.line(left + 36, inner - 1, left + 180, inner - 1)
    _mb_text(c, left + 190, inner, "Branch", "Times-Roman", 8)
    c.line(left + 228, inner - 1, left + 360, inner - 1)
    _mb_text(c, left + 370, inner, "Dated Initials of Disbursing Officer", "Times-Roman", 8)
    y = y - 92

    y = section_gap(y, 50)
    _mb_text(c, left, y, "IV - Remarks", "Times-Bold", 10)
    y -= 6
    c.setLineWidth(0.5)
    c.rect(left, y - 48, usable, 50, stroke=1, fill=0)
    _mb_text(c, left + 8, y - 12,
             "(This space is reserved for any remark which the Disbursing Officer or Divisional Officer may wish to record",
             "Times-Italic", 7)
    _mb_text(c, left + 8, y - 22, "in respect of the work, check of measurement or the state of contractor's account.)",
             "Times-Italic", 7)
    remarks = payload.get("remarks") or ""
    if remarks:
        for i, line in enumerate(_mb_wrap(remarks, "Times-Roman", 8, usable - 16)[:2]):
            _mb_text(c, left + 8, y - 36 - i * 10, line, "Times-Roman", 8)

    c.save()
    buf.seek(0)
    return buf


def _roman(n):
    n = int(n or 0)
    if n <= 0:
        return ""
    table = (
        (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
        (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
    )
    parts = []
    for value, symbol in table:
        while n >= value:
            parts.append(symbol)
            n -= value
    return "".join(parts)


def _bill_dot_date(value):
    return _mcs_dot_date(value)


def _bill_qty(value):
    return _mcs_qty_text(value, blank_zero=False)


def _bill_money(value):
    if value in (None, ""):
        return ""
    try:
        return f"{float(value):,.2f}"
    except (TypeError, ValueError):
        return ""


def _bill_footer_meta(title, generated_text, payload=None, left=28, right_m=28):
    payload = payload or {}
    return {
        "generated": generated_text,
        "document": title,
        "order": payload.get("order_number") or payload.get("po_number") or "",
        "left": left,
        "right_m": right_m,
    }


def build_smb_pdf(payload):
    generated = payload.get("generated") or datetime.now()
    generated_text = generated.strftime("%d-%m-%Y %H:%M") if hasattr(generated, "strftime") else str(generated)
    buf = io.BytesIO()
    page_w, page_h = A4
    c = OfficialCanvas(buf, pagesize=A4, footer_meta=_bill_footer_meta(
        "SMB (Standard Measurement Book)", generated_text, payload, left=48, right_m=48,
    ))
    c.setTitle("SMB (Standard Measurement Book)")
    left, right_m = 48, 48
    usable = page_w - left - right_m
    right = page_w - right_m
    y = page_h - 36
    title = "SMB (Standard Measurement Book)"
    _mb_text(c, left + usable / 2, y, title, "Times-Bold", 14, "center")
    tw = pdfmetrics.stringWidth(title, "Times-Bold", 14)
    c.setStrokeColor(OFFICIAL_RULE)
    c.setLineWidth(0.7)
    c.line(left + usable / 2 - tw / 2, y - 4, left + usable / 2 + tw / 2, y - 4)
    y -= 30
    heading = "CONTRACT DETAILS"
    _mb_text(c, left, y, heading, "Times-Bold", 11)
    c.line(left, y - 3, left + pdfmetrics.stringWidth(heading, "Times-Bold", 11), y - 3)
    y -= 22
    indent = left + 18
    wrap_w = usable - 18

    def field_block(num, label, value, extra=None, extra_right=None, value_bold=True):
        nonlocal y
        prefix = f"{num}) {label}: "
        prefix_w = pdfmetrics.stringWidth(prefix, "Times-Bold", 10)
        first_w = max(40, wrap_w - prefix_w)
        value_font = "Times-Bold" if value_bold else "Times-Roman"
        lines = _mb_wrap(value or "", value_font, 10, first_w)
        if not (value or "").strip():
            lines = [""]
        _mb_text(c, indent, y, prefix, "Times-Bold", 10)
        _mb_text(c, indent + prefix_w, y, lines[0], value_font, 10)
        y -= 14
        for line in lines[1:6]:
            _mb_text(c, indent + 22, y, line, value_font, 10)
            y -= 13
        if extra or extra_right:
            if extra:
                _mb_text(c, indent + 22, y, extra, "Times-Bold", 10)
            if extra_right:
                _mb_text(c, right, y, extra_right, "Times-Bold", 10, "right")
            y -= 14
        y -= 6

    field_block("1", "Name of the Work", payload.get("name_of_work") or "")
    field_block("2", "Reference OT & AA No./Project ID", payload.get("ot_ref") or "")
    po_number = payload.get("po_number") or ""
    po_date = payload.get("po_date") or ""
    po_value = po_number
    if po_number and po_date:
        po_value = f"{po_number} Dated- {po_date}"
    elif po_date:
        po_value = f"Dated- {po_date}"
    field_block("3", "Reference PO", po_value, value_bold=True)
    field_block("4", "Working Location", payload.get("work_location") or "")
    contractor = payload.get("contractor_name") or ""
    vendor = payload.get("vendor_code") or ""
    vendor_extra = f"Vendor Code – {vendor}" if vendor else None
    field_block("5", "Name of The Contractor /Vendor ID", contractor, extra_right=vendor_extra)
    field_block("6", "Date of Commencement of Work", payload.get("commencement_date") or "")
    field_block("7", "Date of Completion of Work", payload.get("completion_date") or "")
    field_block("8", "Date of Measurement", payload.get("measurement_date") or "")
    field_block("9", "Measurement Taken by", payload.get("measured_by") or "")

    y -= 36
    site_plain = (payload.get("office_site") or "").strip()
    site_dotted = (payload.get("office_site_dotted") or site_plain).strip()
    je_lines = ["JE-I"]
    ae_lines = ["A.E. & S.M."]
    if site_plain:
        je_lines.append(site_plain)
    if site_dotted:
        ae_lines.append(site_dotted)
    je_lines.append("WBSEDCL")
    ae_lines.append("W.B.S.E.D.C.L.")
    mid = left + usable / 2
    je_x = mid - 110
    ae_x = mid + 110
    c.setStrokeColor(OFFICIAL_RULE)
    c.setLineWidth(0.45)
    c.line(je_x - 70, y + 28, je_x + 70, y + 28)
    c.line(ae_x - 70, y + 28, ae_x + 70, y + 28)
    for i, line in enumerate(je_lines):
        font = "Times-Bold" if i == 0 else "Times-Roman"
        _mb_text(c, je_x, y - i * 13, line, font, 9, "center")
    for i, line in enumerate(ae_lines):
        font = "Times-Bold" if i == 0 else "Times-Roman"
        _mb_text(c, ae_x, y - i * 13, line, font, 9, "center")
    c.save()
    buf.seek(0)
    return buf


def build_abstract_pdf(payload):
    generated = payload.get("generated") or datetime.now()
    generated_text = generated.strftime("%d-%m-%Y %H:%M") if hasattr(generated, "strftime") else str(generated)
    items = payload.get("items") or []
    pagesize = landscape(A4)
    buf = io.BytesIO()
    base = official_styles()
    title_style = base["title"]
    cell = ParagraphStyle("AbsCell", parent=base["cell"], fontSize=7.2, leading=9.4)
    cell_c = ParagraphStyle("AbsCellC", parent=base["cell_c"], fontSize=7.2, leading=9.4)
    cell_r = ParagraphStyle("AbsCellR", parent=base["cell_r"], fontSize=7.2, leading=9.4)
    head = ParagraphStyle("AbsHead", parent=base["head"], fontSize=6.8, leading=8.6)
    total_lab = ParagraphStyle(
        "AbsTotL", parent=base["label"], fontSize=8, leading=10, alignment=2,
    )
    total_val = ParagraphStyle(
        "AbsTotV", parent=base["cell_r"], fontName=OFFICIAL_BOLD, fontSize=8, leading=10,
    )
    words_style = ParagraphStyle(
        "AbsWords", parent=base["sig"], fontSize=8.5, leading=11,
    )
    sig = base["sig"]
    sig_sub = base["sig_sub"]
    blank = Paragraph("", cell)
    header1 = [
        Paragraph("Item No. asper PO", head),
        Paragraph("Brief Description of Work Schedule", head),
        Paragraph("Quantity", head),
        blank, blank,
        Paragraph("Unit", head),
        Paragraph("Rate/Unit", head),
        Paragraph("Actual Rate/Unit (applied)", head),
        Paragraph("Reson for consideration of modified rate", head),
        Paragraph("Amount", head),
        blank, blank,
    ]
    header2 = [
        blank, blank,
        Paragraph("This Bill (a)", head),
        Paragraph("Cumulative prior to this bill (b)", head),
        Paragraph("Cumulative up to this bill ( C ) = ( a + b )", head),
        blank, blank, blank, blank,
        Paragraph("This Bill (d)", head),
        Paragraph("Cumulative prior to this bill (e)", head),
        Paragraph("Cumulative up to this bill (f=d+e)", head),
    ]
    data = [header1, header2]
    for item in items:
        data.append([
            Paragraph(str(item.get("item_no") or ""), cell_c),
            Paragraph(item.get("description") or "", cell),
            Paragraph(_bill_qty(item.get("this_qty")), cell_r),
            Paragraph(_bill_qty(item.get("prior_qty")), cell_r),
            Paragraph(_bill_qty(item.get("upto_qty")), cell_r),
            Paragraph(item.get("unit") or "", cell_c),
            Paragraph(_bill_money(item.get("rate")), cell_r),
            Paragraph(_bill_money(item.get("actual_rate")), cell_r),
            Paragraph(item.get("rate_reason") or "", cell),
            Paragraph(_bill_money(item.get("this_amount")), cell_r),
            Paragraph(_bill_money(item.get("prior_amount")), cell_r),
            Paragraph(_bill_money(item.get("upto_amount")), cell_r),
        ])
    def tax_label(kind, percent, amount):
        if amount in (None, ""):
            return None
        if percent not in (None, "") and float(percent or 0) > 0:
            return f"Add:-{kind} @{float(percent):g}%"
        return f"Add:-{kind}"
    totals = [
        ("Grand Total", payload.get("work_total"), True),
    ]
    cgst = tax_label("CGST", payload.get("cgst_percent"), payload.get("cgst_amount"))
    sgst = tax_label("SGST", payload.get("sgst_percent"), payload.get("sgst_amount"))
    if cgst:
        totals.append((cgst, payload.get("cgst_amount"), False))
    if sgst:
        totals.append((sgst, payload.get("sgst_amount"), False))
    totals.append(("Total Bill Value", payload.get("bill_total"), True))
    for label, amount, _bold in totals:
        data.append([
            blank, blank, blank, blank, blank, blank, blank, blank, blank,
            Paragraph(label, total_lab),
            blank,
            Paragraph(_bill_money(amount), total_val),
        ])
    page_w = pagesize[0] - 32
    widths = [page_w * x for x in (0.055, 0.20, 0.06, 0.07, 0.08, 0.045, 0.07, 0.075, 0.09, 0.08, 0.085, 0.09)]
    table = Table(data, colWidths=widths, repeatRows=2)
    last = len(data) - 1
    item_last = last - len(totals)
    style = [
        ("FONTNAME", (0, 0), (-1, 1), OFFICIAL_BOLD),
        ("GRID", (0, 0), (-1, item_last), 0.5, OFFICIAL_GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, 1), "CENTER"),
        ("BACKGROUND", (0, 0), (-1, 1), OFFICIAL_HEAD_BG),
        ("SPAN", (0, 0), (0, 1)),
        ("SPAN", (1, 0), (1, 1)),
        ("SPAN", (2, 0), (4, 0)),
        ("SPAN", (5, 0), (5, 1)),
        ("SPAN", (6, 0), (6, 1)),
        ("SPAN", (7, 0), (7, 1)),
        ("SPAN", (8, 0), (8, 1)),
        ("SPAN", (9, 0), (11, 0)),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("BOX", (9, item_last + 1), (11, last), 0.6, OFFICIAL_GRID),
        ("LINEBELOW", (9, item_last + 1), (11, last - 1), 0.45, OFFICIAL_GRID),
        ("LINEBEFORE", (9, item_last + 1), (9, last), 0.6, OFFICIAL_GRID),
        ("ALIGN", (9, item_last + 1), (10, last), "RIGHT"),
        ("ALIGN", (11, item_last + 1), (11, last), "RIGHT"),
    ]
    for i in range(len(totals)):
        row = item_last + 1 + i
        style.append(("SPAN", (9, row), (10, row)))
        if i == 0 or i == len(totals) - 1:
            style.append(("FONTNAME", (9, row), (11, row), "Times-Bold"))
    table.setStyle(TableStyle(style))
    words = (payload.get("amount_in_words") or "").strip().rstrip(".")
    if words.endswith(" Only"):
        words = words[:-5] + " only"
    if words and not words.startswith("("):
        words = f"({words}.)"
    words_table = Table(
        [[Paragraph(words, words_style)]],
        colWidths=[page_w * 0.62],
    )
    words_table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.6, OFFICIAL_GRID),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    office = payload.get("office_line") or ""
    office_html = office.replace("\n", "<br/>") if office else ""
    right_sig = [
        Paragraph("(Signature of the bill certifying authority)", sig_sub),
        Paragraph("A.E. & S.M.", sig),
        Paragraph(office_html, sig_sub) if office_html else Spacer(1, 1),
    ]
    foot = Table(
        [[words_table, right_sig]],
        colWidths=[page_w * 0.62, page_w * 0.38],
    )
    foot.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
    ]))
    story = [
        Paragraph("ABSTRACT", title_style),
        table,
        Spacer(1, 20),
        KeepTogether([foot]),
    ]
    doc = SimpleDocTemplate(
        buf, pagesize=pagesize,
        leftMargin=20, rightMargin=20, topMargin=22, bottomMargin=30,
        title="ABSTRACT",
    )
    doc.build(
        story,
        canvasmaker=official_canvasmaker(_bill_footer_meta("ABSTRACT", generated_text, payload, 20, 20), pagesize),
    )
    buf.seek(0)
    return buf


def build_certificate_pdf(payload):
    generated = payload.get("generated") or datetime.now()
    generated_text = generated.strftime("%d-%m-%Y %H:%M") if hasattr(generated, "strftime") else str(generated)
    buf = io.BytesIO()
    page_w, page_h = A4
    c = OfficialCanvas(buf, pagesize=A4, footer_meta=_bill_footer_meta(
        "CERTIFICATE", generated_text, payload, left=48, right_m=48,
    ))
    c.setTitle("CERTIFICATE")
    left, right_m = 48, 48
    usable = page_w - left - right_m
    right = page_w - right_m
    y = page_h - 36
    page_no = {"n": 1}

    def ensure(needed):
        nonlocal y
        if y - needed < 48:
            c.showPage()
            page_no["n"] += 1
            y = page_h - 36
            _mb_text(c, left + usable / 2, y, "CERTIFICATE (Continued)", "Times-Bold", 12, "center")
            y -= 22
        return y

    _mb_text(c, left + usable / 2, y, "CERTIFICATE", "Times-Bold", 14, "center")
    tw = pdfmetrics.stringWidth("CERTIFICATE", "Times-Bold", 14)
    c.setStrokeColor(OFFICIAL_RULE)
    c.setLineWidth(0.7)
    c.line(left + usable / 2 - tw / 2, y - 4, left + usable / 2 + tw / 2, y - 4)
    y -= 26
    _mb_text(c, left, y, "Certified that", "Times-Bold", 11)
    y -= 18
    statements = [
        "1. The work has been executed as per specification of DCL.",
        "2. The work has been completed with full satisfaction.",
        "3. The work shown in the measurement are completed in all respect, there is no objection to release the final bill.",
        "4. No materials has been stolen or damaged during working period.",
        "5. No other materials issued to the contractor except the materials shown in the MCS.",
        "6. The MCS by the contractor & statement has been checked and found correct.",
        "7. The contractor did not engage more than 8 no's labour for the execution of this work.",
    ]
    for text in statements:
        ensure(16)
        lines = _mb_wrap(text, "Times-Roman", 10, usable)
        for line in lines:
            _mb_text(c, left, y, line, "Times-Roman", 10)
            y -= 13
        y -= 2
    completion = payload.get("completion_date") or ""
    ensure(16)
    if completion:
        _mb_text(c, left, y, f"8. The work completed by the contractor on {completion}", "Times-Roman", 10)
    else:
        _mb_text(c, left, y, "8. The work completed by the contractor on", "Times-Roman", 10)
        c.line(left + 230, y - 1, left + 340, y - 1)
    y -= 18
    sins = payload.get("sins") or []
    ensure(20)
    _mb_text(c, left, y, "9. The materials received by the contractor from Divisional Store Vide SIRN no are given below-", "Times-Roman", 10)
    y -= 16
    if not sins:
        _mb_text(c, left + 18, y, "Nil", "Times-Italic", 10)
        y -= 14
    else:
        col_w = usable / 2
        rows = (len(sins) + 1) // 2
        for i in range(rows):
            ensure(14)
            left_item = sins[i]
            roman = _roman(i + 1)
            date_text = _bill_dot_date(left_item.get("date"))
            line = f"{roman})   {left_item.get('number') or ''} Date - {date_text}".strip()
            _mb_text(c, left + 18, y, line, "Times-Roman", 9)
            right_idx = i + rows
            if right_idx < len(sins):
                right_item = sins[right_idx]
                roman_r = _roman(right_idx + 1)
                date_r = _bill_dot_date(right_item.get("date"))
                line_r = f"{roman_r})   {right_item.get('number') or ''} Date - {date_r}".strip()
                _mb_text(c, left + col_w, y, line_r, "Times-Roman", 9)
            y -= 13
        y -= 4
    srns = payload.get("srns") or []
    ensure(28)
    _mb_text(c, left, y, "10. The contractor return the unused materials to divisional store vide SRN no are given below -", "Times-Roman", 10)
    y -= 16
    if not srns:
        _mb_text(c, left + 18, y, "Nil", "Times-Italic", 10)
        y -= 14
    else:
        for i, item in enumerate(srns):
            ensure(14)
            roman = _roman(i + 1)
            date_text = _bill_dot_date(item.get("date"))
            _mb_text(c, left + 18, y, f"{roman})   {item.get('number') or ''} Date - {date_text}", "Times-Roman", 9)
            y -= 13
        y -= 4
    ensure(16)
    drawn = payload.get("drawn_statement") or "The amount of this bill was not drawn before."
    _mb_text(c, left, y, f"11. {drawn}", "Times-Roman", 10)
    y -= 56
    ensure(90)
    c.setStrokeColor(OFFICIAL_RULE)
    c.setLineWidth(0.45)
    c.line(left, y + 22, left + 200, y + 22)
    c.line(right - 220, y + 22, right, y + 22)
    _mb_text(c, left + 100, y, "(Signature of the bill certifying authority)", "Times-Bold", 9, "center")
    office = payload.get("office_line") or ""
    if office:
        office_lines = [ln for ln in str(office).splitlines() if ln.strip()]
        for i, line in enumerate(office_lines[:3]):
            _mb_text(c, left + 100, y - 14 - i * 11, line, "Times-Roman", 8, "center")
    _mb_text(c, right - 110, y, "(Signature of the Controlling Officer)", "Times-Bold", 9, "center")
    c.save()
    buf.seek(0)
    return buf


def build_details_of_measurement_pdf(payload):
    generated = payload.get("generated") or datetime.now()
    generated_text = generated.strftime("%d-%m-%Y %H:%M") if hasattr(generated, "strftime") else str(generated)
    items = payload.get("items") or []
    buf = io.BytesIO()
    base = official_styles()
    title_style = base["title"]
    cell = base["cell"]
    cell_c = base["cell_c"]
    cell_r = base["cell_r"]
    head = base["head"]
    sig = base["sig"]
    sig_sub = base["sig_sub"]
    headers = [
        "Item No as per PO",
        "Brief Description of Work Schedule",
        "Unit",
        "Quantity as per Final PO",
        "Measured Quantity",
        "Remarks",
    ]
    data = [[Paragraph(h, head) for h in headers]]
    for item in items:
        data.append([
            Paragraph(str(item.get("item_no") or ""), cell_c),
            Paragraph(item.get("description") or "", cell),
            Paragraph(item.get("unit") or "", cell_c),
            Paragraph(_bill_qty(item.get("po_qty")), cell_r),
            Paragraph(_bill_qty(item.get("measured_qty")), cell_r),
            Paragraph(item.get("remarks") or "", cell),
        ])
    usable = A4[0] - 64
    widths = [usable * x for x in (0.12, 0.38, 0.08, 0.14, 0.14, 0.14)]
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(official_table_style(header_rows=1, font_size=8))
    contractor = payload.get("contractor_name") or ""
    office = payload.get("office_line") or ""
    left_sig = [
        Spacer(1, 36),
        Paragraph(contractor, sig) if contractor else Spacer(1, 12),
        Paragraph("(Signature of Agency accepting Measurement )", sig_sub),
    ]
    right_sig = [
        Spacer(1, 36),
        Paragraph("(Signature of Engineer undertaking Measurement)", sig_sub),
        Paragraph("A.E. & S.M.", sig),
        Paragraph(office.replace("\n", "<br/>"), sig_sub) if office else Spacer(1, 1),
    ]
    sig_table = Table(
        [[left_sig, right_sig]],
        colWidths=[usable / 2, usable / 2],
    )
    sig_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
    ]))
    story = [
        Paragraph("DETAILS OF MEASUREMENT", title_style),
        table,
        Spacer(1, 28),
        KeepTogether([sig_table]),
    ]
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=32, rightMargin=32, topMargin=24, bottomMargin=32,
        title="DETAILS OF MEASUREMENT",
    )
    doc.build(
        story,
        canvasmaker=official_canvasmaker(
            _bill_footer_meta("DETAILS OF MEASUREMENT", generated_text, payload, 32, 32), A4,
        ),
    )
    buf.seek(0)
    return buf


def _inv_money(value):
    if value in (None, ""):
        return ""
    try:
        number = round(float(value), 2)
    except (TypeError, ValueError):
        return ""
    negative = number < 0
    number = abs(number)
    paise = int(round(number * 100))
    rupees, paise = divmod(paise, 100)
    text = f"{_indian_int(rupees)}.{paise:02d}"
    return f"-{text}" if negative else text


def _inv_qty(value):
    if value in (None, ""):
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if abs(number - round(number)) < 1e-9:
        return str(int(round(number)))
    return f"{number:.4f}".rstrip("0").rstrip(".")


def _inv_rate_pct(value):
    if value in (None, ""):
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    if abs(number - round(number)) < 1e-9:
        return f"{int(round(number))}%"
    return f"{number:g}%"


def _inv_join(*parts, sep=", "):
    values = [str(p).strip() for p in parts if str(p or "").strip()]
    return sep.join(values)


def build_tax_invoice_pdf(payload):
    items = payload.get("items") or []
    generated = payload.get("generated") or datetime.now()
    generated_text = generated.strftime("%d-%m-%Y %H:%M") if hasattr(generated, "strftime") else str(generated)
    taxable = float(payload.get("taxable_amount") or 0)
    cgst_amount = float(payload.get("cgst_amount") or 0)
    sgst_amount = float(payload.get("sgst_amount") or 0)
    igst_amount = float(payload.get("igst_amount") or 0)
    grand_total = float(payload.get("grand_total") or 0)
    say_amount = payload.get("say_amount")
    if say_amount in (None, ""):
        say_amount = int(round(grand_total))
    else:
        say_amount = int(round(float(say_amount)))
    amount_words = payload.get("amount_in_words") or amount_in_words_inr(say_amount)

    buf = io.BytesIO()
    inv_title = f"GST Tax Invoice {payload.get('invoice_number') or ('DRAFT' if payload.get('draft') else '')}".strip()
    c = OfficialCanvas(buf, pagesize=A4, footer_meta=_bill_footer_meta(
        "GST TAX INVOICE", generated_text, payload, left=22, right_m=22,
    ))
    c.setTitle(inv_title)
    page_w, page_h = A4
    left = 22
    right = page_w - 22
    top = page_h - 20
    bottom = 36
    usable = right - left
    page_no = {"n": 0}

    sl_w, hsn_w, unit_w, rate_w, qty_w = 22, 46, 28, 46, 28
    amt_w, gst_r_w, gst_a_w = 52, 26, 44
    product_w = usable - (sl_w + hsn_w + unit_w + rate_w + qty_w + amt_w + gst_r_w + gst_a_w + gst_r_w + gst_a_w)
    widths = [sl_w, product_w, hsn_w, unit_w, rate_w, qty_w, amt_w, gst_r_w, gst_a_w, gst_r_w, gst_a_w]
    xs = [left]
    for w in widths[:-1]:
        xs.append(xs[-1] + w)

    def hline(y, x1=left, x2=right):
        c.setStrokeColor(colors.black)
        c.setLineWidth(0.6)
        c.line(x1, y, x2, y)

    def vline(x, y1, y2):
        c.setStrokeColor(colors.black)
        c.setLineWidth(0.6)
        c.line(x, y1, x, y2)

    def box(x1, y1, x2, y2):
        c.setStrokeColor(colors.black)
        c.setLineWidth(0.6)
        c.rect(x1, y1, x2 - x1, y2 - y1, stroke=1, fill=0)

    def text(x, y, value, font="Times-Roman", size=8, align="left"):
        _mb_text(c, x, y, value, font=font, size=size, align=align)

    def wrapped(value, font, size, width):
        return _mb_wrap(value, font, size, width)

    def draw_wrapped(x, y, value, font, size, width, leading=None, align="left"):
        leading = leading or (size + 1.6)
        lines = wrapped(value, font, size, width)
        for i, line in enumerate(lines):
            if align == "center":
                text(x + width / 2, y - i * leading, line, font=font, size=size, align="center")
            elif align == "right":
                text(x + width, y - i * leading, line, font=font, size=size, align="right")
            else:
                text(x, y - i * leading, line, font=font, size=size)
        return len(lines) * leading

    def new_page():
        if page_no["n"]:
            c.showPage()
        page_no["n"] += 1
        c.setFillColor(OFFICIAL_INK)
        c.setStrokeColor(OFFICIAL_INK)
        y = top
        if page_no["n"] == 1:
            pad_drawn = False
            pad_path = payload.get("company_pad_path") or ""
            if pad_path:
                try:
                    img = ImageReader(pad_path)
                    iw, ih = img.getSize()
                    if iw > 0 and ih > 0:
                        max_h = 92
                        draw_w = usable
                        draw_h = draw_w * ih / iw
                        if draw_h > max_h:
                            draw_h = max_h
                            draw_w = draw_h * iw / ih
                        c.drawImage(
                            img, left + (usable - draw_w) / 2, y - draw_h,
                            width=draw_w, height=draw_h, preserveAspectRatio=True, mask="auto",
                        )
                        y -= draw_h + 6
                        pad_drawn = True
                except Exception:
                    pad_drawn = False
            if not pad_drawn:
                name = (payload.get("supplier_name") or "").strip()
                if name:
                    text(page_w / 2, y - 2, name, font="Times-Bold", size=16, align="center")
                    y -= 18
                tagline = (payload.get("supplier_tagline") or "").strip()
                if tagline:
                    y -= draw_wrapped(left, y, tagline, "Times-Roman", 7.5, usable, 9.2, align="center")
                addr = (payload.get("supplier_address") or "").strip()
                if addr:
                    y -= draw_wrapped(left, y, addr, "Times-Roman", 7.5, usable, 9.2, align="center")
                contact = _inv_join(
                    f"Email: {payload.get('supplier_email')}" if payload.get("supplier_email") else "",
                    f"Contact No: {payload.get('supplier_phone')}" if payload.get("supplier_phone") else "",
                )
                if contact:
                    y -= draw_wrapped(left, y, contact, "Times-Roman", 7.5, usable, 9.2, align="center")
                ids = _inv_join(
                    f"GSTIN No: {payload.get('supplier_gstin')}" if payload.get("supplier_gstin") else "",
                    f"PAN NO-{payload.get('supplier_pan')}" if payload.get("supplier_pan") else "",
                    f"VENDOR NO-{payload.get('supplier_vendor_no')}" if payload.get("supplier_vendor_no") else "",
                    sep="  ",
                )
                if ids:
                    text(page_w / 2, y - 1, ids, font="Times-Bold", size=8, align="center")
                    y -= 13
                y -= 4
            text(page_w / 2, y, "GST TAX INVOICE", font="Times-Bold", size=12, align="center")
            y -= 6
            hline(y)
            y -= 2
        else:
            text(page_w / 2, y, "GST TAX INVOICE (Continued)", font="Times-Bold", size=11, align="center")
            y -= 8
            hline(y)
            y -= 2
        return y

    def party_block(x, y, width, title, lines):
        text(x + 4, y - 10, title, font="Times-Bold", size=8)
        cursor = y - 21
        for entry in lines:
            label, value, bold = entry[0], entry[1], entry[2]
            sep = entry[3] if len(entry) > 3 else ": "
            if not str(value or "").strip() and label not in ("Name", "Address"):
                continue
            if label and sep is not None:
                content = f"{label}{sep}{value}"
            else:
                content = value
            used = draw_wrapped(x + 4, cursor, content, "Times-Bold" if bold else "Times-Roman", 7.4, width - 8, 9)
            cursor -= max(used, 9)
        return cursor

    def meta_rows(x, y, width, rows):
        cursor = y - 11
        label_w = 72
        for label, value in rows:
            text(x + 4, cursor, f"{label}", font="Times-Bold", size=7.4)
            text(x + label_w, cursor, ":", font="Times-Bold", size=7.4)
            draw_wrapped(x + label_w + 8, cursor, value or "", "Times-Roman", 7.4, width - label_w - 14, 9)
            cursor -= 11
        return cursor

    def draw_table_header(y):
        head_h = 28
        y_bot = y - head_h
        box(left, y_bot, right, y)
        for x in xs[1:]:
            vline(x, y, y_bot)
        text((xs[0] + xs[1]) / 2, y - 17, "S.I.", font="Times-Bold", size=7, align="center")
        text((xs[0] + xs[1]) / 2, y - 25, "No", font="Times-Bold", size=7, align="center")
        text((xs[1] + xs[2]) / 2, y - 17, "Product", font="Times-Bold", size=8, align="center")
        text((xs[2] + xs[3]) / 2, y - 17, "HSN/SAC No", font="Times-Bold", size=7, align="center")
        text((xs[3] + xs[4]) / 2, y - 17, "Unit", font="Times-Bold", size=8, align="center")
        text((xs[4] + xs[5]) / 2, y - 17, "Rate", font="Times-Bold", size=8, align="center")
        text((xs[5] + xs[6]) / 2, y - 17, "Quantity", font="Times-Bold", size=7, align="center")
        text((xs[6] + xs[7]) / 2, y - 17, "Total Amount", font="Times-Bold", size=7, align="center")
        c.setFillColor(OFFICIAL_HEAD_BG)
        c.rect(xs[7], y - 12, right - xs[7], 12, stroke=0, fill=1)
        c.setFillColor(OFFICIAL_INK)
        hline(y - 12, xs[7], right)
        vline(xs[9], y, y - 12)
        text((xs[7] + xs[9]) / 2, y - 9, "CGST", font="Times-Bold", size=8, align="center")
        text((xs[9] + right) / 2, y - 9, "SGST", font="Times-Bold", size=8, align="center")
        text((xs[7] + xs[8]) / 2, y - 22, "Rate", font="Times-Bold", size=7, align="center")
        text((xs[8] + xs[9]) / 2, y - 22, "Amount", font="Times-Bold", size=7, align="center")
        text((xs[9] + xs[10]) / 2, y - 22, "Rate", font="Times-Bold", size=7, align="center")
        text((xs[10] + right) / 2, y - 22, "Amount", font="Times-Bold", size=7, align="center")
        return y_bot

    def item_row_height(item):
        product_lines = wrapped(item.get("product") or "", "Times-Roman", 7.2, product_w - 6)
        return max(14, 4 + len(product_lines) * 8.6)

    def draw_item_row(y, item, row_h):
        y_bot = y - row_h
        for x in xs[1:]:
            vline(x, y, y_bot)
        vline(left, y, y_bot)
        vline(right, y, y_bot)
        hline(y_bot)
        mid = y - row_h / 2 - 2
        text((xs[0] + xs[1]) / 2, mid, str(item.get("sl_no") or ""), size=7.2, align="center")
        draw_wrapped(xs[1] + 3, y - 10, item.get("product") or "", "Times-Roman", 7.2, product_w - 6, 8.6)
        text((xs[2] + xs[3]) / 2, mid, item.get("hsn_sac") or "", size=7, align="center")
        text((xs[3] + xs[4]) / 2, mid, item.get("unit") or "", size=7, align="center")
        text(xs[5] - 3, mid, _inv_money(item.get("rate")), size=7, align="right")
        text((xs[5] + xs[6]) / 2, mid, _inv_qty(item.get("quantity")), size=7, align="center")
        text(xs[7] - 3, mid, _inv_money(item.get("taxable_amount")), size=7, align="right")
        text((xs[7] + xs[8]) / 2, mid, _inv_rate_pct(item.get("cgst_rate")), size=7, align="center")
        text(xs[9] - 3, mid, _inv_money(item.get("cgst_amount")), size=7, align="right")
        text((xs[9] + xs[10]) / 2, mid, _inv_rate_pct(item.get("sgst_rate")), size=7, align="center")
        text(right - 3, mid, _inv_money(item.get("sgst_amount")), size=7, align="right")
        return y_bot

    y = new_page()
    col_w = usable / 3
    x1, x2, x3 = left, left + col_w, left + 2 * col_w
    bill_head = " ".join(p for p in [payload.get("bill_to_org") or "", payload.get("bill_to_short") or ""] if p)
    ship_head = " ".join(p for p in [payload.get("ship_to_org") or "", payload.get("ship_to_short") or ""] if p)
    bill_lines = [
        ("Address", bill_head, True, " - "),
        (None, payload.get("bill_to_address") or "", False),
        ("GST/UID", payload.get("bill_to_gstin") or "", False),
        ("PAN", payload.get("bill_to_pan") or "", False),
    ]
    ship_lines = [
        ("Address", ship_head, True, " - "),
        (None, payload.get("ship_to_address") or "", False),
        ("Email", payload.get("ship_to_email") or "", False),
        ("GST/UID", payload.get("ship_to_gstin") or "", False),
        ("PAN", payload.get("ship_to_pan") or "", False),
    ]
    if payload.get("ship_to_phone"):
        ship_lines.insert(3, ("Contact", payload.get("ship_to_phone") or "", False))
    meta = [
        ("Invoice No", payload.get("invoice_number") or ("DRAFT" if payload.get("draft") else "")),
        ("Invoice Dated", payload.get("invoice_date") or ""),
        ("PO No", payload.get("po_number") or ""),
        ("PO Date", payload.get("po_date") or ""),
        ("LOI No", payload.get("loi_number") or ""),
        ("LOI Date", payload.get("loi_date") or ""),
        ("Memo No", payload.get("memo_number") or ""),
        ("Memo Date", payload.get("memo_date") or ""),
    ]
    if str(payload.get("way_bill_no") or "").strip():
        meta.append(("Way Bill No", payload.get("way_bill_no") or ""))
    if str(payload.get("way_bill_date") or "").strip():
        meta.append(("Way Bill Date", payload.get("way_bill_date") or ""))
    if str(payload.get("challan_no") or "").strip():
        meta.append(("Challan No", payload.get("challan_no") or ""))
    if str(payload.get("challan_date") or "").strip():
        meta.append(("Challan Date", payload.get("challan_date") or ""))
    meta.extend([
        ("Date of Commencement", payload.get("commencement_date") or ""),
        ("Date of Completion", payload.get("completion_date") or ""),
    ])
    header_bottom = min(
        party_block(x1, y, col_w, "Details of the Receiver (Bill to)", bill_lines),
        party_block(x2, y, col_w, "Details of the Consignee (Shipped to)", ship_lines),
        meta_rows(x3, y, col_w, meta),
    ) - 6
    box(left, header_bottom, right, y)
    vline(x2, y, header_bottom)
    vline(x3, y, header_bottom)
    y = header_bottom

    subject = (payload.get("subject") or "").strip()
    sub_h = 16 + len(wrapped(f"Sub: {subject}" if subject else "Sub:", "Times-Roman", 8, usable - 50)) * 10
    sub_h = max(22, min(sub_h, 48))
    box(left, y - sub_h, right, y)
    text(left + 6, y - 12, "Sub:", font="Times-Bold", size=8)
    draw_wrapped(left + 32, y - 12, subject, "Times-Roman", 8, usable - 44, 10)
    y -= sub_h

    box(left, y - 14, right, y)
    text(page_w / 2, y - 10, "Products Supplied", font="Times-Bold", size=9, align="center")
    y -= 14
    y = draw_table_header(y)
    table_top = y + 28

    for item in items:
        row_h = item_row_height(item)
        if y - row_h < bottom + 8:
            hline(y)
            for x in xs + [right]:
                vline(x, table_top - 28, y)
            y = new_page()
            y = draw_table_header(y)
            table_top = y + 28
        y = draw_item_row(y, item, row_h)

    total_h = 16
    if y - total_h < bottom + 120:
        hline(y)
        for x in xs + [right]:
            vline(x, table_top - 28, y)
        y = new_page()
        y = draw_table_header(y)
        table_top = y + 28
    y_bot = y - total_h
    hline(y_bot)
    vline(left, y, y_bot)
    vline(xs[6], y, y_bot)
    vline(xs[7], y, y_bot)
    vline(xs[8], y, y_bot)
    vline(xs[9], y, y_bot)
    vline(xs[10], y, y_bot)
    vline(right, y, y_bot)
    text(xs[6] - 4, y - 11, "TOTAL AMOUNT (Rs.)", font="Times-Bold", size=7.5, align="right")
    text(xs[7] - 3, y - 11, _inv_money(taxable), font="Times-Bold", size=7.5, align="right")
    text(xs[9] - 3, y - 11, _inv_money(cgst_amount), font="Times-Bold", size=7.5, align="right")
    text(right - 3, y - 11, _inv_money(sgst_amount), font="Times-Bold", size=7.5, align="right")
    y = y_bot

    footer_needed = 132
    if y - footer_needed < bottom:
        c.showPage()
        page_no["n"] += 1
        y = top - 8

    split = left + usable * 0.58
    foot_top = y
    foot_bot = y - 88
    box(left, foot_bot, right, foot_top)
    vline(split, foot_top, foot_bot)
    pay_lines = [
        "Payment of the Invoice may be made online through NEFT / RTGS mode into our",
        "BNP Account in A/C Holder",
        f"Name: {payload.get('bank_account_name') or payload.get('supplier_name') or ''}",
        _inv_join(
            f"Bank Name: {payload.get('bank_name')}" if payload.get("bank_name") else "",
            f"A/C No - {payload.get('bank_account_number')}" if payload.get("bank_account_number") else "",
        ),
        _inv_join(
            f"Branch Name: {payload.get('bank_branch')}" if payload.get("bank_branch") else "",
            f"IFSC Code: {payload.get('bank_ifsc')}" if payload.get("bank_ifsc") else "",
        ),
        "Kindly communicate us with the invoice details against your payments to facilitate accounting.",
        "For IT-TDS/GST-TDS deduction if any, Certificate has to be given along with the payment.",
    ]
    cursor = foot_top - 11
    for i, line in enumerate(pay_lines):
        font = "Times-Bold" if i in (2, 3, 4) else "Times-Roman"
        used = draw_wrapped(left + 5, cursor, line, font, 6.8, split - left - 10, 8.4)
        cursor -= max(used, 8.4)

    summary_rows = [
        ("TOTAL AMOUNT (Rs.)", _inv_money(taxable)),
        ("CGST - SGST @18%", _inv_money(cgst_amount + sgst_amount + igst_amount)),
        ("TOTAL AMOUNT (Rs.) Including Tax", _inv_money(grand_total)),
        ("Say Amount (Rs.)", str(say_amount)),
    ]
    text((split + right) / 2, foot_top - 11, "COST SUMMARY", font="Times-Bold", size=8, align="center")
    hline(foot_top - 16, split, right)
    row_y = foot_top - 16
    row_h = (foot_top - 16 - foot_bot) / 4
    for i, (label, value) in enumerate(summary_rows):
        next_y = row_y - row_h
        if i:
            hline(row_y, split, right)
        font = "Times-Bold" if i >= 2 else "Times-Roman"
        text(split + 6, next_y + 6, label, font=font, size=7.2)
        text(right - 6, next_y + 6, value, font=font, size=7.4, align="right")
        row_y = next_y

    y = foot_bot - 4
    box(left, y - 28, right, y)
    text(left + 6, y - 11, "Amount Chargeable (in words)", font="Times-Bold", size=7.5)
    draw_wrapped(left + 6, y - 22, amount_words, "Times-Bold", 8, usable - 12, 10)
    y -= 36
    supplier = payload.get("supplier_name") or ""
    text(right - 8, y, supplier, font="Times-Bold", size=10, align="right")
    y -= 36
    text(right - 8, y, "Authorised Signatory", font="Times-Roman", size=8, align="right")
    if payload.get("draft"):
        c.saveState()
        c.setFillColor(colors.Color(0.72, 0.72, 0.72, alpha=0.28))
        c.setFont("Times-Bold", 72)
        c.translate(page_w / 2, page_h / 2)
        c.rotate(38)
        c.drawCentredString(0, 0, "DRAFT")
        c.restoreState()
    c.save()
    buf.seek(0)
    return buf

