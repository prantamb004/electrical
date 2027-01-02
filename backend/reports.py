import io
import logging
import re
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.platypus import (HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

import print_theme as pt
import shutdown_workspace


OFFICIAL_INK = pt.INK
OFFICIAL_RULE = pt.RULE
OFFICIAL_MUTED = pt.MUTED
OFFICIAL_GRID = pt.GRID
OFFICIAL_HEAD_BG = pt.HEAD
OFFICIAL_FONT = pt.BODY_FONT
OFFICIAL_BOLD = pt.BOLD_FONT
OFFICIAL_ITALIC = pt.ITALIC_FONT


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
        y = float(meta.get("y") or 12)
        self.saveState()
        if meta.get("rule", True) is not False:
            self.setStrokeColor(meta.get("rule_color") or OFFICIAL_RULE)
            self.setLineWidth(0.45)
            rule_left = float(meta.get("rule_left", left))
            self.line(rule_left, y + 10, right, y + 10)
        self.setFillColor(meta.get("color") or OFFICIAL_MUTED)
        font = meta.get("font") or OFFICIAL_FONT
        base_size = meta.get("font_size") or 7.5
        generated = meta.get("generated") or ""
        document = (meta.get("document") or "").strip()
        order = (meta.get("order") or "").strip()
        center_bits = [x for x in [document, f"Order No. {order}" if order else ""] if x]
        center = meta.get("center_text")
        if center is None:
            center = "   |   ".join(center_bits)
        page_n = getattr(self, "_pageNumber", 1)
        left_text = meta.get("left_text")
        if left_text is None:
            left_text = f"Generated: {generated}" if generated else ""
        right_template = meta.get("right_template")
        if right_template:
            right_text = right_template.format(
                order=order,
                page=page_n,
                total=total,
                document=document,
                order_part=f"Order No. {order}   |   " if order else "",
            )
        else:
            right_text = meta.get("right_text")
            if right_text is None:
                right_text = f"Page {page_n} of {total}" if total else f"Page {page_n}"
        if left_text:
            self.setFont(font, meta.get("left_size") or base_size)
            self.drawString(left, y, left_text)
        if center:
            self.setFont(font, meta.get("center_size") or base_size)
            self.drawCentredString((left + right) / 2, y, center)
        if right_text:
            self.setFont(font, meta.get("right_size") or base_size)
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


def official_table_style(header_rows=1, font_size=8, row_count=None):
    style = [
        ("FONTNAME", (0, 0), (-1, header_rows - 1), OFFICIAL_BOLD),
        ("FONTNAME", (0, header_rows), (-1, -1), OFFICIAL_FONT),
        ("FONTSIZE", (0, 0), (-1, -1), font_size),
        ("BACKGROUND", (0, 0), (-1, header_rows - 1), pt.TEAL_SOFT),
        ("TEXTCOLOR", (0, 0), (-1, -1), OFFICIAL_INK),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, header_rows - 1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, OFFICIAL_GRID),
        ("BOX", (0, 0), (-1, -1), 0.9, pt.TEAL),
        ("LINEBELOW", (0, header_rows - 1), (-1, header_rows - 1), 0.9, pt.TEAL),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, header_rows - 1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, header_rows - 1), 5),
        ("TOPPADDING", (0, header_rows), (-1, -1), 4),
        ("BOTTOMPADDING", (0, header_rows), (-1, -1), 4),
    ]
    if row_count and row_count > header_rows:
        for r in range(header_rows + 1, row_count, 2):
            style.append(("BACKGROUND", (0, r), (-1, r), pt.ALT))
    return TableStyle(style)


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


ORDER_MATERIAL_HEADERS = (
    "Sl No.",
    "PO Number",
    "Project ID / Work Order",
    "Requisition No",
    "Mat Code",
    "Mat Description",
    "Req. Qty.",
    "Approved Qty.",
    "Issued Qty.",
    "Receive Pending",
    "Unit",
    "Store / Division Name",
)
ORDER_MATERIAL_TEXT_COLS = {2, 4, 5}  # 1-based: PO Number, Requisition No, Mat Code
ORDER_MATERIAL_NUM_COLS = {7, 8, 9, 10}  # 1-based: Req., Approved, Issued, Pending


def build_order_material_workbook(rows):
    wb = Workbook()
    wb.properties.title = "Order Material"
    wb.properties.creator = "M/S I. S. Enterprise"
    wb.properties.subject = "Order Material Register"
    ws = wb.active
    ws.title = "Order Material"
    for col, header in enumerate(ORDER_MATERIAL_HEADERS, start=1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN
    ws.row_dimensions[1].height = 30
    for r_idx, row in enumerate(rows or [], start=2):
        for c_idx, value in enumerate(row, start=1):
            if c_idx in ORDER_MATERIAL_TEXT_COLS:
                value = "" if value is None else str(value)
            cell = ws.cell(row=r_idx, column=c_idx, value=value)
            cell.border = THIN
            cell.font = Font(size=9)
            if c_idx in ORDER_MATERIAL_TEXT_COLS:
                cell.number_format = "@"
                cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=False)
            elif c_idx in ORDER_MATERIAL_NUM_COLS:
                if isinstance(value, (int, float)):
                    cell.number_format = "0.###"
                    cell.alignment = Alignment(horizontal="right", vertical="top")
                else:
                    cell.alignment = Alignment(horizontal="right", vertical="top")
            else:
                cell.alignment = Alignment(vertical="top", wrap_text=c_idx == 6)
        if r_idx % 2 == 0:
            for c_idx in range(1, len(ORDER_MATERIAL_HEADERS) + 1):
                ws.cell(row=r_idx, column=c_idx).fill = ALT_FILL
    for idx, header in enumerate(ORDER_MATERIAL_HEADERS, start=1):
        max_len = len(str(header))
        for row in rows or []:
            if idx - 1 < len(row):
                val = row[idx - 1]
                text = "" if val is None else str(val)
                max_len = max(max_len, len(text))
        cap = 60 if idx == 6 else 40
        floor = 8 if idx == 1 else 12
        ws.column_dimensions[get_column_letter(idx)].width = min(max(floor, max_len + 2), cap)
    ws.freeze_panes = "A2"
    last = max(1, len(rows or []) + 1)
    ws.auto_filter.ref = f"A1:{get_column_letter(len(ORDER_MATERIAL_HEADERS))}{last}"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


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



def build_material_return_pdf(payload):
    buf = io.BytesIO()
    pagesize = A4
    return_number = payload.get("return_number") or ""
    doc = SimpleDocTemplate(
        buf, pagesize=pagesize,
        leftMargin=32, rightMargin=32, topMargin=28, bottomMargin=34,
    )
    styles = official_styles()
    cell = ParagraphStyle("ReturnCell", parent=styles["cell"], fontSize=8, leading=10.5)
    head = ParagraphStyle("ReturnHead", parent=styles["head"], fontSize=8, leading=10)
    label = ParagraphStyle("ReturnLabel", parent=styles["label"], fontSize=8.5, leading=11)
    value = ParagraphStyle("ReturnValue", parent=styles["value"], fontSize=8.5, leading=11)
    small = ParagraphStyle("ReturnSmall", parent=styles["meta"], fontSize=7.5, leading=9.5)

    elements = []
    company = payload.get("company_name") or ""
    if company:
        elements.append(Paragraph(_mcs_xml(company), styles["party"]))
    contact_line = "  |  ".join(x for x in [
        payload.get("company_address"),
        payload.get("company_phone"),
        payload.get("company_email"),
    ] if x)
    if contact_line:
        elements.append(Paragraph(_mcs_xml(contact_line), styles["subtitle"]))
    if payload.get("gst_number"):
        elements.append(Paragraph(_mcs_xml(f"GSTIN: {payload.get('gst_number')}"), styles["meta"]))
    elements.append(HRFlowable(width="100%", thickness=0.8, color=OFFICIAL_RULE, spaceBefore=2, spaceAfter=6))
    elements.append(Paragraph("MATERIAL RETURN SLIP", styles["title"]))
    elements.append(Paragraph(
        _mcs_xml(f"Return Reference: {return_number or '—'}   |   Return Date: {payload.get('return_date') or '—'}"),
        styles["subtitle"],
    ))
    elements.append(Spacer(1, 4))

    meta_pairs = [
        [("Work Order Number", payload.get("order_number")), ("Project / Scheme", payload.get("project_name"))],
        [("Division", payload.get("division_name")), ("Site / Supply", payload.get("site_label"))],
        [("Client / Department", payload.get("client_name")), ("Recorded By", payload.get("recorded_by"))],
    ]
    meta_data = []
    for left, right in meta_pairs:
        meta_data.append([
            Paragraph(_mcs_xml(f"{left[0]}:"), label), Paragraph(_mcs_xml(left[1] or "—"), value),
            Paragraph(_mcs_xml(f"{right[0]}:"), label), Paragraph(_mcs_xml(right[1] or "—"), value),
        ])
    meta_table = Table(meta_data, colWidths=[78, 188, 84, 181])
    meta_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOX", (0, 0), (-1, -1), 0.5, OFFICIAL_RULE),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, OFFICIAL_GRID),
        ("BACKGROUND", (0, 0), (0, -1), OFFICIAL_HEAD_BG),
        ("BACKGROUND", (2, 0), (2, -1), OFFICIAL_HEAD_BG),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(meta_table)
    elements.append(Spacer(1, 10))

    headers = ["Sl. No.", "Material Code", "Description", "Unit", "Qty",
               "Return Type", "Category", "Condition", "Remarks"]
    widths = [30, 58, 110, 34, 36, 68, 58, 58, 73]
    data = [[Paragraph(_mcs_xml(h), head) for h in headers]]
    for idx, row in enumerate(payload.get("rows") or [], start=1):
        data.append([
            Paragraph(_mcs_xml(row.get("serial_no") or idx), cell),
            Paragraph(_mcs_xml(row.get("material_code") or "—"), cell),
            Paragraph(_mcs_xml(row.get("description") or "—"), cell),
            Paragraph(_mcs_xml(row.get("unit") or "—"), cell),
            Paragraph(_mcs_xml(_mcs_qty_text(row.get("quantity"))), cell),
            Paragraph(_mcs_xml(row.get("return_type_label") or "—"), cell),
            Paragraph(_mcs_xml(row.get("return_category") or "—"), cell),
            Paragraph(_mcs_xml(row.get("material_condition") or "—"), cell),
            Paragraph(_mcs_xml(row.get("remarks") or "—"), cell),
        ])
    total_qty = payload.get("total_qty")
    if total_qty in (None, ""):
        total_qty = sum(float(r.get("quantity") or 0) for r in (payload.get("rows") or []))
    data.append([
        Paragraph("<b>Total</b>", cell), Paragraph("", cell), Paragraph("", cell), Paragraph("", cell),
        Paragraph(_mcs_xml(_mcs_qty_text(total_qty)), cell),
        Paragraph("", cell), Paragraph("", cell), Paragraph("", cell),
        Paragraph(_mcs_xml(f"{len(payload.get('rows') or [])} item(s)"), cell),
    ])
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(official_table_style(header_rows=1, font_size=8))
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (4, 0), (4, -1), "RIGHT"),
    ]))
    elements.append(table)
    elements.append(Spacer(1, 14))

    notes = payload.get("notes") or ""
    if notes:
        elements.append(Paragraph(_mcs_xml(notes), small))
        elements.append(Spacer(1, 8))
    sig_table = Table([
        [Paragraph("Recorded By", label), Paragraph("Received / Verified By", label)],
        [Paragraph(" ", value), Paragraph(" ", value)],
        [Paragraph(_mcs_xml(payload.get("recorded_by") or " "), small), Paragraph("Name / Signature & Date", small)],
    ], colWidths=[265, 266])
    sig_table.setStyle(TableStyle([
        ("LINEBELOW", (0, 1), (0, 1), 0.5, OFFICIAL_RULE),
        ("LINEBELOW", (1, 1), (1, 1), 0.5, OFFICIAL_RULE),
        ("TOPPADDING", (0, 1), (-1, 1), 22),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 2),
    ]))
    elements.append(sig_table)

    footer_meta = {
        "generated": datetime.now().strftime("%d-%m-%Y %H:%M"),
        "document": "Material Return Slip",
        "order": payload.get("order_number") or "",
        "left": 32,
        "right_m": 32,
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


PAYROLL_TEAL = "0F3D34"
PAYROLL_SOFT = "E6F0EE"
PAYROLL_ALT = "F6FAF9"
PAYROLL_GRID = "C9D6D2"
PAYROLL_MUTED = "4A5D59"
PAYROLL_INK = "12211F"
PAYROLL_INR = '₹#,##0.00'
PAYROLL_DATE = "dd-mm-yyyy"


def _payroll_fill(color):
    return PatternFill("solid", fgColor=color)


def _payroll_border():
    side = Side(style="thin", color=PAYROLL_GRID)
    return Border(left=side, right=side, top=side, bottom=side)


def _payroll_setup(ws, title, company, period, status_text, generated, header_row):
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.leftMargin = 0.35
    ws.page_setup.rightMargin = 0.35
    ws.page_setup.topMargin = 0.55
    ws.page_setup.bottomMargin = 0.5
    ws.oddHeader.left.text = company or ""
    ws.oddHeader.center.text = title or ""
    ws.oddHeader.right.text = period or ""
    ws.oddFooter.left.text = f"Generated {generated}"
    ws.oddFooter.center.text = f"Status: {status_text}"
    ws.oddFooter.right.text = "Page &P of &N"
    ws.print_options.horizontalCentered = True
    ws.print_title_rows = f"{header_row - 1}:{header_row}"


def _payroll_header(ws, col_count, title, meta, status_text, subtitle=""):
    """Write an official teal header block ending with a blank spacer row."""
    last_col = get_column_letter(max(col_count, 1))
    ws.merge_cells(f"A1:{last_col}1")
    company = meta.get("company_name") or "M/S I. S. ENTERPRISE"
    ws["A1"] = company.upper()
    ws["A1"].font = Font(bold=True, size=14, color=PAYROLL_TEAL)
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 24
    ws.merge_cells(f"A2:{last_col}2")
    ws["A2"] = title
    ws["A2"].font = Font(bold=True, size=11, color=PAYROLL_INK)
    ws["A2"].alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[2].height = 18
    period = f"Period: {meta.get('period_text') or 'All'}"
    generated = meta.get("generated") or datetime.now().strftime("%d-%m-%Y %H:%M")
    bits = [period, f"Status: {status_text}", f"Generated: {generated}"]
    if subtitle:
        bits.append(subtitle)
    ws.merge_cells(f"A3:{last_col}3")
    ws["A3"] = "   |   ".join(b for b in bits if b)
    ws["A3"].font = Font(size=9, color=PAYROLL_MUTED)
    ws["A3"].alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[3].height = 16
    for col in range(1, max(col_count, 1) + 1):
        cell = ws.cell(row=4, column=col)
        cell.fill = _payroll_fill(PAYROLL_TEAL)
    ws.row_dimensions[4].height = 3


def _payroll_table(ws, headers, rows, start_row, money_cols, total_row=None, total_label_col=0):
    """Render a styled table; cells may contain formulas when prefixed with '='."""
    border = _payroll_border()
    money_cols = set(money_cols or [])
    header_font = Font(bold=True, size=9.5, color="FFFFFF")
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=start_row, column=col, value=header)
        cell.fill = _payroll_fill(PAYROLL_TEAL)
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws.row_dimensions[start_row].height = 30
    for r_idx, row in enumerate(rows, start=start_row + 1):
        alt = (r_idx - start_row) % 2 == 0
        for c_idx, value in enumerate(row, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=value)
            cell.border = border
            if alt:
                cell.fill = _payroll_fill(PAYROLL_ALT)
            if isinstance(value, str) and value.startswith("="):
                cell.number_format = PAYROLL_INR if c_idx in money_cols else "General"
                cell.alignment = Alignment(horizontal="right" if c_idx in money_cols else "left", vertical="center")
                cell.font = Font(size=9, color=PAYROLL_INK)
            elif c_idx in money_cols:
                cell.number_format = PAYROLL_INR
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.font = Font(size=9, color=PAYROLL_INK)
            elif isinstance(value, (int, float)):
                cell.number_format = "#,##0.00"
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.font = Font(size=9, color=PAYROLL_INK)
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
                cell.font = Font(size=9, color=PAYROLL_INK)
    ws.row_dimensions[start_row + 1].height = 18 if rows else 16
    last = start_row + len(rows)
    if total_row:
        last += 1
        for c_idx, value in enumerate(total_row, start=1):
            cell = ws.cell(row=last, column=c_idx, value=value)
            cell.border = border
            cell.font = Font(bold=True, size=9.5, color=PAYROLL_TEAL)
            cell.fill = _payroll_fill(PAYROLL_SOFT)
            if isinstance(value, str) and value.startswith("="):
                cell.number_format = PAYROLL_INR if c_idx in money_cols else "General"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif c_idx in money_cols:
                cell.number_format = PAYROLL_INR
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")
        ws.row_dimensions[last].height = 20
    return last


def _payroll_autofit(ws, headers, data_rows, start_row, max_width=30):
    for idx, header in enumerate(headers, start=1):
        width = len(str(header))
        for r_idx in range(start_row + 1, start_row + 1 + len(data_rows)):
            value = ws.cell(row=r_idx, column=idx).value
            if isinstance(value, str) and value.startswith("="):
                value = 999999.99
            if value is not None:
                width = max(width, min(len(str(value)), max_width))
        ws.column_dimensions[get_column_letter(idx)].width = max(10, min(width + 2.5, max_width))


def _payroll_month_key(value):
    text = str(value or "")
    if len(text) >= 7 and text[4] == "-":
        return text[:7]
    return text


def build_consolidated_payroll_workbook(payload, meta):
    """Accountant-ready 4-sheet workbook: Summary, Monthly Breakdown, Ledger, Attendance/Qty."""
    wb = Workbook()
    lines = payload.get("lines") or []
    totals = payload.get("totals") or {}
    months = payload.get("months") or []
    ledger = payload.get("ledger") or []
    attendance_log = payload.get("attendance_log") or []
    qty_log = payload.get("qty_log") or []
    generated = meta.get("generated") or datetime.now().strftime("%d-%m-%Y %H:%M")
    status_raw = (payload.get("status") or "new").lower()
    if len(months) > 1:
        status_text = "Consolidated Report"
    elif status_raw == "finalized":
        status_text = "Finalized"
    elif status_raw == "reviewed":
        status_text = "Reviewed"
    elif status_raw in ("draft", "new", "open"):
        status_text = "Draft"
    else:
        status_text = status_raw.title()
    period_text = meta.get("period_text") or f"{_fmt_date(meta.get('from'))} to {_fmt_date(meta.get('to'))}"
    meta = {**meta, "period_text": period_text, "generated": generated}

    # ---------------- Sheet 1: Summary ----------------
    ws = wb.active
    ws.title = "Summary"
    headers = [
        "ID", "Labourer", "Category", "Salary Type", "Rate",
        "Present / Qty", "OT Hrs", "Base", "OT Pay", "Additions", "Gross",
        "Opening Adv", "Adv Given", "Adv Deducted", "Closing Adv",
        "Other Ded.", "Net Payable", "Already Paid", "Balance Payable", "Status",
    ]
    col = {name: i + 1 for i, name in enumerate(headers)}
    L = {name: get_column_letter(i) for name, i in col.items()}
    data_rows = []
    for row in lines:
        other = (row.get("salary_type") or "daily") == "other"
        rate_text = (
            f"{row.get('monthly_salary') or 0:,.0f}/mo" if (row.get("salary_type") == "monthly")
            else ("Qty × rate" if other else f"{row.get('daily_wage') or 0:,.0f}/day")
        )
        opening = row.get("opening_advance")
        if opening in (None, ""):
            opening = row.get("previous_advance") or row.get("advance_outstanding") or 0
        net = round(row.get("net_payable") or 0, 2)
        paid = round(row.get("paid_amount") or 0, 2)
        status_text_row = row.get("payment_status") or (
            "Paid" if net <= 0 else ("Partially Paid" if paid > 0 else "Unpaid")
        )
        data_rows.append({
            "ID": row.get("labour_code") or "",
            "Labourer": row.get("labourer_name") or "",
            "Category": row.get("category") or "",
            "Salary Type": payroll_mod_label(row.get("salary_type")),
            "Rate": rate_text,
            "Present / Qty": payroll_qty_or_present(row),
            "OT Hrs": None if other else round(row.get("overtime_hours") or 0, 2),
            "Base": round(row.get("base_earnings") or 0, 2),
            "OT Pay": None if other else round(row.get("overtime_amount") or 0, 2),
            "Additions": round(row.get("other_additions") or row.get("adjustment_amount") or 0, 2),
            "Gross": None,
            "Opening Adv": round(opening or 0, 2),
            "Adv Given": round(row.get("period_advance_total") or 0, 2),
            "Adv Deducted": round(row.get("advance_deduction") or row.get("adjusted_this_month") or 0, 2),
            "Closing Adv": None,
            "Other Ded.": round(row.get("other_deductions") or 0, 2),
            "Net Payable": None,
            "Already Paid": paid,
            "Balance Payable": None,
            "Status": status_text_row,
        })
    _payroll_header(ws, len(headers), "Consolidated Payroll Register — Summary", meta, status_text,
                    subtitle=f"{len(lines)} labourer(s)")
    start_row = 6
    for r_idx, row in enumerate(data_rows):
        excel_row = start_row + 1 + r_idx
        row["Gross"] = f"=H{excel_row}+I{excel_row}+J{excel_row}"
        row["Closing Adv"] = f"=L{excel_row}+M{excel_row}-N{excel_row}"
        row["Net Payable"] = f"=MAX(0,K{excel_row}-N{excel_row}-P{excel_row})"
        row["Balance Payable"] = f"=MAX(0,Q{excel_row}-R{excel_row})"
    ordered = [[r.get(h) for h in headers] for r in data_rows]
    first_data = start_row + 1
    last_data = start_row + len(ordered)
    total_row = [""] * len(headers)
    total_row[0] = f"TOTAL ({len(ordered)})"
    if ordered:
        for name in headers:
            if name in ("ID", "Labourer", "Category", "Salary Type", "Rate", "Status"):
                continue
            if name == "Present / Qty" and any(isinstance(row[col[name] - 1], str) for row in ordered):
                continue
            total_row[col[name] - 1] = f"=SUM({L[name]}{first_data}:{L[name]}{last_data})"
    money_cols = {col[h] for h in headers if h in (
        "Base", "OT Pay", "Additions", "Gross", "Opening Adv", "Adv Given",
        "Adv Deducted", "Closing Adv", "Other Ded.", "Net Payable", "Already Paid", "Balance Payable",
    )}
    last_row = _payroll_table(ws, headers, ordered, start_row, money_cols,
                              total_row if ordered else None)
    _payroll_autofit(ws, headers, ordered, start_row)
    ws.column_dimensions["B"].width = 24
    ws.column_dimensions["E"].width = 14
    _payroll_setup(ws, "Consolidated Payroll Register", meta.get("company_name"), period_text,
                   status_text, generated, start_row)

    # ---------------- Sheet 2: Monthly Breakdown ----------------
    multi = len(months) > 1
    breakdown = payload.get("monthly_breakdown") or []
    if multi:
        mb = wb.create_sheet("Monthly Breakdown")
        month_keys = [m.get("key") for m in months]
        month_labels = {m.get("key"): m.get("label") for m in months}
        headers2 = ["ID", "Labourer"]
        for key in month_keys:
            headers2.append(f"{month_labels.get(key, key)} · Net Payable")
            headers2.append(f"{month_labels.get(key, key)} · Already Paid")
        headers2.extend(["Total Net Payable", "Total Already Paid"])
        ordered2 = []
        for row in breakdown:
            label = row.get("labourer_name") or ""
            values = {}
            for m in row.get("months") or []:
                values[m.get("key")] = m
            cells = [row.get("labour_code") or "", label]
            for key in month_keys:
                entry = values.get(key) or {}
                cells.append(round(entry.get("net_payable") or 0, 2))
                cells.append(round(entry.get("paid_amount") or 0, 2))
            ordered2.append(cells)
        first2 = 7
        for i, cells in enumerate(ordered2):
            r = first2 + i
            net_cells = [f"{get_column_letter(3 + j * 2)}{r}" for j in range(len(month_keys))]
            paid_cells = [f"{get_column_letter(4 + j * 2)}{r}" for j in range(len(month_keys))]
            cells.append(f"=SUM({','.join(net_cells)})" if net_cells else 0)
            cells.append(f"=SUM({','.join(paid_cells)})" if paid_cells else 0)
            ordered2[i] = cells
        total2 = [""] * len(headers2)
        total2[0] = f"TOTAL ({len(ordered2)})"
        if ordered2:
            first_r = 7
            last_r = 6 + len(ordered2)
            for c in range(3, len(headers2) + 1):
                letter = get_column_letter(c)
                total2[c - 1] = f"=SUM({letter}{first_r}:{letter}{last_r})"
        money2 = set(range(3, len(headers2) + 1))
        _payroll_header(mb, len(headers2), "Monthly Breakdown — Net Payable & Already Paid", meta, status_text,
                        subtitle="Fixed monthly salary applied once per active month")
        _payroll_table(mb, headers2, ordered2, 6, money2, total2 if ordered2 else None)
        _payroll_autofit(mb, headers2, ordered2, 6)
        mb.column_dimensions["B"].width = 24
        _payroll_setup(mb, "Monthly Breakdown", meta.get("company_name"), period_text,
                       status_text, generated, 6)

    # ---------------- Sheet 3: Payment & Advance Ledger ----------------
    ledger_ws = wb.create_sheet("Payment & Advance Ledger")
    headers3 = ["Date", "Labour ID", "Labourer", "Entry Type", "Amount", "Mode", "Reference / Note"]
    ordered3 = []
    for entry in ledger:
        ordered3.append([
            _fmt_date(entry.get("date")),
            entry.get("labour_code") or "",
            entry.get("labourer_name") or "",
            entry.get("entry_type") or "",
            round(entry.get("amount") or 0, 2),
            entry.get("mode") or "",
            entry.get("reference") or "",
        ])
    total3 = [""] * len(headers3)
    total3[0] = f"TOTAL ({len(ordered3)})"
    if ordered3:
        total3[4] = f"=SUM(E7:E{6 + len(ordered3)})"
    _payroll_header(ledger_ws, len(headers3), "Payment & Advance Ledger", meta, status_text,
                    subtitle="Chronological advances given, recoveries and salary payments")
    _payroll_table(ledger_ws, headers3, ordered3, 6, {5}, total3 if ordered3 else None)
    _payroll_autofit(ledger_ws, headers3, ordered3, 6)
    ledger_ws.column_dimensions["C"].width = 22
    ledger_ws.column_dimensions["G"].width = 30
    _payroll_setup(ledger_ws, "Payment & Advance Ledger", meta.get("company_name"), period_text,
                   status_text, generated, 6)

    # ---------------- Sheet 4: Attendance & Qty Log ----------------
    att_ws = wb.create_sheet("Attendance & Qty Log")
    headers4 = [
        "Date", "Labour ID", "Labourer", "Log Type", "Status / Assignment",
        "Hours Worked", "OT Hours", "OT Approved", "Qty", "Unit", "Rate", "Amount", "Reference",
    ]
    ordered4 = []
    for day in attendance_log:
        ordered4.append([
            _fmt_date(day.get("work_date")),
            day.get("labour_code") or "",
            day.get("labourer_name") or "",
            "Attendance",
            day.get("status") or "",
            round(day.get("hours_worked") or 0, 2),
            round(day.get("overtime_hours") or 0, 2),
            "Yes" if day.get("overtime_approved") else "No",
            "", "", "", "",
            day.get("notes") or "",
        ])
    for item in qty_log:
        ordered4.append([
            _fmt_date(item.get("work_date")),
            item.get("labour_code") or "",
            item.get("labourer_name") or "",
            "Qty × Rate",
            " · ".join(x for x in [item.get("assignment_code"), item.get("project_description") or item.get("order_number")] if x),
            "", "", "",
            round(item.get("quantity") or 0, 3),
            item.get("unit") or "",
            round(item.get("rate_per_unit") or 0, 2),
            round(item.get("amount") or 0, 2),
            item.get("remarks") or "",
        ])
    total4 = [""] * len(headers4)
    total4[0] = f"TOTAL ({len(ordered4)})"
    if ordered4:
        last4 = 6 + len(ordered4)
        for letter in ("F", "G", "I", "L"):
            total4[ord(letter) - ord("A")] = f"=SUM({letter}7:{letter}{last4})"
    _payroll_header(att_ws, len(headers4), "Attendance & Qty Log", meta, status_text,
                    subtitle="Daily attendance, overtime and assignment quantity × rate backing every rupee")
    _payroll_table(att_ws, headers4, ordered4, 6, {11, 12}, total4 if ordered4 else None)
    _payroll_autofit(att_ws, headers4, ordered4, 6)
    att_ws.column_dimensions["C"].width = 22
    att_ws.column_dimensions["E"].width = 26
    _payroll_setup(att_ws, "Attendance & Qty Log", meta.get("company_name"), period_text,
                   status_text, generated, 6)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def _display_date_dmy(value):
    """Normalize ISO / dot / slash date values to DD-MM-YYYY for documents and exports."""
    if value in (None, ""):
        return ""
    text = str(value).strip()
    if hasattr(value, "strftime"):
        return value.strftime("%d-%m-%Y")
    if not text:
        return ""
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        y, m, d = text[:10].split("-")
        if len(y) == 4:
            return f"{d}-{m}-{y}"
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text[:10], fmt).strftime("%d-%m-%Y")
        except ValueError:
            continue
    return text


def payroll_mod_label(value):
    text = (value or "daily").strip().lower()
    return {"monthly": "Monthly Salary", "other": "Other"}.get(text, "Daily Wage")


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
        ("Order Date", _display_date_dmy(order.get("order_date")) or order.get("order_date")),
        ("Date of Commencement", _display_date_dmy(order.get("due_date") or order.get("commencement_date")) or "Not recorded"),
        ("Date of Completion", _display_date_dmy(order.get("completion_date")) or "Not recorded"),
        ("Start Date", _display_date_dmy(order.get("start_date")) or "Not recorded"),
        ("Expected Completion Date", _display_date_dmy(order.get("expected_end_date")) or "Not recorded"),
        ("Actual Completion Date", _display_date_dmy(order.get("actual_completion_date")) or "Not recorded"),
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
    row = _sheet_title_block(mat_ws, company_name, "Description of Material", subtitle, 18, address=company_address)
    mat_headers = [
        "Sl. No.", "Material Code", "Material Description", "Unit", "Rate (INR)",
        "Ordered Quantity", "Total Quantity", "Amount (INR)", "Approved Quantity", "Issue Qty",
        "Consumption", "Returned", "Available Return Quantity", "Asset IDs", "Receipt Status",
    ]
    mat_rows = payload.get("materials") or []
    _write_wo_table(
        mat_ws, mat_headers, mat_rows, start=row,
        money_cols={5, 8}, qty_cols={6, 7, 9, 10, 11, 12, 13},
        empty_message="No description of material recorded for this work order.",
        formula_total_cols={6, 7, 8, 9, 10, 11, 12, 13} if mat_rows else None,
        widths={1: 12, 2: 18, 3: 42, 4: 12, 5: 16, 14: 24, 15: 20},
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
    row = _sheet_title_block(ret_ws, company_name, "Returned Material", subtitle, 10, address=company_address)
    ret_headers = [
        "Sl. No.", "Return Reference", "Return Date", "Work Order Number",
        "Material Code", "Material Description", "Unit", "Returned Quantity",
        "Return Type", "Category", "Material Condition", "Return Reason / Remarks", "Recorded By",
    ]
    ret_rows = [
        [row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7],
         row[13] if len(row) > 13 else "", row[14] if len(row) > 14 else "",
         row[15] if len(row) > 15 else "", row[10], row[11]]
        for row in (payload.get("returns") or [])
    ]
    _write_wo_table(
        ret_ws, ret_headers, ret_rows, start=row,
        qty_cols={8}, date_cols={3},
        empty_message="No returned material recorded",
        formula_total_cols={8} if ret_rows else None,
        widths={2: 20, 5: 18, 6: 42, 9: 24, 10: 22, 11: 20, 12: 32},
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
        "Approved Qty", "Issue Qty", "Consumption", "Returned", "Net", "Available", "Rate", "Amount",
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
        return value.strftime("%d-%m-%Y")
    text = str(value)
    if len(text) >= 10 and text[4] == "-":
        y, m, d = text[:10].split("-")
        return f"{d}-{m}-{y}"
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


def _mcs_bal_text(value):
    if value in (None, ""):
        return "Nil"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if abs(number) < 1e-9:
        return "Nil"
    return _mcs_qty_text(number)


def _mcs_short_date(value):
    return _mcs_dot_date(value)


def _mcs_title_party(party):
    text = " ".join(str(party or "").split())
    if not text:
        return ""
    if not text.upper().startswith(("M/S", "M/S.")):
        text = f"M/S {text}"
    return text


def _mcs_col_widths(usable, sin_count):
    sl_w, unit_w, eo_w, total_w, cons_w, bal_w = 28, 40, 48, 46, 62, 62
    fixed = sl_w + unit_w + eo_w + total_w + cons_w + bal_w
    if sin_count:
        sin_w = 58 if sin_count <= 6 else max(42, (usable - fixed - 150) / sin_count)
        desc_w = usable - fixed - sin_w * sin_count
        if desc_w < 140:
            desc_w = 140
            sin_w = max(36, (usable - fixed - desc_w) / sin_count)
            desc_w = usable - fixed - sin_w * sin_count
    else:
        sin_w = 0
        desc_w = usable - fixed
    widths = [sl_w, desc_w, unit_w, eo_w] + [sin_w] * sin_count + [total_w, cons_w, bal_w]
    drift = usable - sum(widths)
    widths[1] += drift
    return widths


def build_mcs_pdf(payload):
    sins = payload.get("sins") or []
    rows = payload.get("rows") or []
    table_b = payload.get("table_b") or {}
    notes_b = table_b.get("notes") or []
    rows_b = table_b.get("rows") or []
    n_sins = len(sins)
    n_notes_b = len(notes_b)

    if n_sins <= 8:
        pagesize = landscape(A4)
        left_margin = right_margin = 22
        top_margin, bottom_margin = 22, 26
    else:
        pagesize = landscape(A3)
        left_margin = right_margin = 26
        top_margin, bottom_margin = 24, 28

    page_w = pagesize[0] - left_margin - right_margin
    usable = page_w

    if n_sins <= 4:
        cell_size, head_size, sin_size = 8.0, 8.4, 7.6
    elif n_sins <= 8:
        cell_size, head_size, sin_size = 7.4, 7.8, 7.0
    else:
        cell_size, head_size, sin_size = 7.0, 7.4, 6.6

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=pagesize,
        leftMargin=left_margin, rightMargin=right_margin,
        topMargin=top_margin, bottomMargin=bottom_margin,
        title="Material Consumption Statement",
    )

    base = official_styles()

    def _font_name(bold, italic):
        if bold and italic:
            return "Times-BoldItalic"
        if bold:
            return OFFICIAL_BOLD
        if italic:
            return OFFICIAL_ITALIC
        return OFFICIAL_FONT

    def P(text, size, bold=False, italic=False, align=0, leading=None, color=OFFICIAL_INK):
        style = ParagraphStyle(
            f"Mcs{size}{bold}{italic}{align}",
            fontName=_font_name(bold, italic),
            fontSize=size, leading=leading or (size + 2.4), alignment=align, textColor=color,
        )
        return Paragraph(_mcs_xml(text), style)

    def Phtml(html, size, bold=False, italic=False, align=0, leading=None, color=OFFICIAL_INK):
        style = ParagraphStyle(
            f"McsH{size}{bold}{italic}{align}",
            fontName=_font_name(bold, italic),
            fontSize=size, leading=leading or (size + 2.4), alignment=align, textColor=color,
        )
        return Paragraph(html, style)

    elements = []

    # ---- Header block (MEMO / title / dates) ----
    left_w, right_lbl_w, right_val_w = 190, 54, 96
    center_w = usable - left_w - right_lbl_w - right_val_w
    memo_number = (payload.get("memo_number") or "").strip()
    po_number = (payload.get("po_number") or "").strip()
    project_id = (payload.get("project_id") or "").strip()
    order_number = (payload.get("order_number") or "").strip()
    if project_id and order_number and project_id != order_number:
        proj_order = f"{project_id}/ {order_number}"
    else:
        proj_order = project_id or order_number
    computer_no = (payload.get("computer_no") or "").strip()
    memo_date = payload.get("memo_date") or ""
    order_date = payload.get("order_date") or payload.get("po_date") or ""
    req_no = (payload.get("req_no") or "").strip()
    rev_no = payload.get("rev_no") or payload.get("reservation_number") or ""
    party = _mcs_title_party(payload.get("party"))
    title_html = "Material Consumption Statement i.r.o"
    if party:
        title_html += f"&nbsp;&nbsp;&nbsp;{_mcs_xml(party)}"

    h_size = 8.8
    left_lines = [
        f"MEMO No - {memo_number}" if memo_number else "MEMO No - ",
        f"PO NO- {po_number}" if po_number else "PO NO- ",
        f"Project ID/ Order No- {proj_order}" if proj_order else "Project ID/ Order No- ",
        f"Computer no- {computer_no}" if computer_no else "Computer no- ",
    ]
    right_rows = [
        ("Dated-", str(memo_date or "")),
        ("Dated-", str(order_date or "")),
        ("Req No-", req_no),
        ("REV NO-", str(rev_no or "")),
    ]

    header_data = [[P("", h_size), P("", h_size), P("", h_size), P("", h_size)]]
    for i, (label, value) in enumerate(right_rows):
        header_data.append([
            P(left_lines[i], h_size, bold=True),
            Phtml(title_html, 14.5, bold=True, italic=True, align=1, leading=17) if i == 0 else "",
            P(label, h_size, bold=True, align=1),
            P(value, h_size),
        ])

    header_tbl = Table(
        header_data,
        colWidths=[left_w, center_w, right_lbl_w, right_val_w],
        rowHeights=[9, 21, 21, 21, 21],
    )
    header_tbl.setStyle(TableStyle([
        ("SPAN", (0, 0), (-1, 0)),
        ("SPAN", (1, 1), (1, 4)),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("BOX", (0, 0), (-1, -1), 0.9, pt.TEAL),
        ("LINEBELOW", (0, 0), (-1, 0), 0.7, pt.TEAL),
        ("INNERGRID", (0, 1), (-1, -1), 0.5, OFFICIAL_GRID),
    ]))
    elements.append(header_tbl)

    # ---- Subject row ----
    sub_label_w = 38
    subject = (payload.get("subject") or "").strip()
    sub_tbl = Table(
        [[P("SUB:", 8.8, bold=True), P(subject, 8.8, bold=True, italic=True, leading=11)]],
        colWidths=[sub_label_w, usable - sub_label_w],
    )
    sub_tbl.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (1, 0), (1, 0), "CENTER"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("BOX", (0, 0), (-1, -1), 0.9, pt.TEAL),
        ("BACKGROUND", (0, 0), (0, 0), pt.TEAL_SOFT),
        ("LINEAFTER", (0, 0), (0, 0), 0.5, pt.TEAL),
    ]))
    elements.append(sub_tbl)

    # ---- Table A: consumption from store issues ----
    col_widths = _mcs_col_widths(usable, n_sins)
    if n_sins:
        sin_start = 4
        sin_end = 4 + n_sins - 1
        right_start = 4 + n_sins

        row0 = [P("", head_size) for _ in range(4)]
        row0.append(Phtml("Store Issue Note &amp; Date", head_size, bold=True, align=1, leading=head_size + 2))
        row0.extend(P("", head_size) for _ in range(n_sins - 1))
        row0.extend(P("", head_size) for _ in range(3))

        row1 = [P("", head_size) for _ in range(4)]
        for sin in sins:
            number = sin.get("number") or ""
            dt_short = _mcs_short_date(sin.get("date"))
            label = f"{number}<br/>Dt-{dt_short}" if dt_short else f"{number}"
            row1.append(Phtml(label, sin_size, bold=True, align=1, leading=sin_size + 2))
        row1.extend(P("", head_size) for _ in range(3))

        row2 = [
            P("Sl No", head_size, bold=True, align=1),
            P("Description", head_size, bold=True, align=1),
            P("Unit", head_size, bold=True, align=1),
            Phtml("Qty as<br/>Per P.O.", head_size, bold=True, align=1),
        ]
        row2.extend(Phtml("Receive<br/>Qty", sin_size, bold=True, align=1, leading=sin_size + 2) for _ in range(n_sins))
        row2.extend([
            P("Total", head_size, bold=True, align=1),
            P("Consumption", head_size, bold=True, align=1),
            Phtml("Balance /<br/>Return Qty", head_size, bold=True, align=1, leading=head_size + 2),
        ])
        table_data = [row0, row1, row2]
        header_rows = 3
    else:
        sin_start = sin_end = None
        right_start = 4
        table_data = [[
            P("Sl No", head_size, bold=True, align=1),
            P("Description", head_size, bold=True, align=1),
            P("Unit", head_size, bold=True, align=1),
            Phtml("Qty as<br/>Per P.O.", head_size, bold=True, align=1),
            P("Total", head_size, bold=True, align=1),
            P("Consumption", head_size, bold=True, align=1),
            Phtml("Balance /<br/>Return Qty", head_size, bold=True, align=1, leading=head_size + 2),
        ]]
        header_rows = 1

    for idx, row in enumerate(rows, start=1):
        cells = [
            P(str(row.get("sl_no") or idx), cell_size, align=1),
            P(row.get("description") or "", cell_size),
            P(row.get("unit") or "", cell_size, align=1),
            P(_mcs_qty_text(row.get("eo_qty")), cell_size, align=2),
        ]
        for qty in (row.get("sin_quantities") or [])[:n_sins]:
            cells.append(P(_mcs_qty_text(qty, blank_zero=True), cell_size, align=2))
        cells.extend([
            P(_mcs_qty_text(row.get("total")), cell_size, align=2),
            P(_mcs_qty_text(row.get("consumption")), cell_size, align=2),
            P(_mcs_bal_text(row.get("balance")), cell_size, align=2),
        ])
        table_data.append(cells)

    if not rows:
        empty_cols = 7 + n_sins
        table_data.append([P("No Description of Material records for this work order.", cell_size, italic=True)] + [P("", cell_size)] * (empty_cols - 1))

    tbl_a = Table(table_data, colWidths=col_widths, repeatRows=header_rows, splitByRow=1)
    header_last = header_rows - 1
    style_a = [
        ("GRID", (0, 0), (-1, -1), 0.5, OFFICIAL_GRID),
        ("BOX", (0, 0), (-1, -1), 0.9, pt.TEAL),
        ("BACKGROUND", (0, 0), (-1, header_last), pt.TEAL_SOFT),
        ("LINEBELOW", (0, header_last), (-1, header_last), 0.9, pt.TEAL),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, header_last), 2),
        ("BOTTOMPADDING", (0, 0), (-1, header_last), 2),
        ("TOPPADDING", (0, header_rows), (-1, -1), 2),
        ("BOTTOMPADDING", (0, header_rows), (-1, -1), 2),
    ]
    if n_sins:
        style_a.extend([
            ("SPAN", (4, 0), (4 + n_sins - 1, 0)),
        ])
    if not rows:
        style_a.append(("SPAN", (0, header_rows), (-1, header_rows)))
    tbl_a.setStyle(TableStyle(style_a))
    elements.append(tbl_a)
    elements.append(Spacer(1, 4))

    # ---- Table B: store returns (original order + scrap) ----
    if rows_b or notes_b:
        if rows_b:
            elements.append(Spacer(1, 6))
            elements.append(Paragraph(
                "Returned Materials",
                ParagraphStyle(
                    "McsReturnedTitle",
                    fontName=OFFICIAL_BOLD,
                    fontSize=10.5,
                    leading=13,
                    alignment=0,
                    textColor=pt.TEAL,
                ),
            ))
            elements.append(Spacer(1, 4))
        b_sl_w, b_unit_w, b_eo_w, b_bal_w = 28, 40, 48, 62
        b_total = min(usable, 430)
        b_note_w = 92 if n_notes_b <= 2 else max(52, (b_total - (b_sl_w + b_unit_w + b_eo_w + b_bal_w + 120)) / n_notes_b)
        b_desc_w = b_total - (b_sl_w + b_unit_w + b_eo_w + b_bal_w + b_note_w * n_notes_b)
        if b_desc_w < 110:
            b_desc_w = 110
            b_total = b_sl_w + b_desc_w + b_unit_w + b_eo_w + b_bal_w + b_note_w * n_notes_b
        b_widths = [b_sl_w, b_desc_w, b_unit_w, b_eo_w] + [b_note_w] * n_notes_b + [b_bal_w]

        b_head0 = [P("", head_size) for _ in range(4)]
        if n_notes_b:
            b_head0.append(Phtml("Store Return Note &amp; Date", head_size, bold=True, align=1, leading=head_size + 2))
            b_head0.extend(P("", head_size) for _ in range(n_notes_b - 1))
        b_head0.append(P("", head_size))
        b_head1 = [
            P("Sl No", head_size, bold=True, align=1),
            P("Description", head_size, bold=True, align=1),
            P("UoM", head_size, bold=True, align=1),
            Phtml("Qty as<br/>Per P.O.", head_size, bold=True, align=1),
        ]
        for note in notes_b:
            number = note.get("number") or ""
            dated = _mcs_short_date(note.get("date"))
            label = f"{number}<br/>Dt-{dated}" if dated else f"{number}"
            b_head1.append(Phtml(label, sin_size, bold=True, align=1, leading=sin_size + 2))
        b_head1.append(Phtml("Balance /<br/>Return Qty", head_size, bold=True, align=1, leading=head_size + 2))

        b_data = [b_head0, b_head1] if n_notes_b else [b_head1]
        b_header_rows = 2 if n_notes_b else 1
        for idx, row in enumerate(rows_b, start=1):
            cells = [
                P(str(row.get("sl_no") or idx), cell_size, align=1),
                P(row.get("description") or "", cell_size),
                P(row.get("unit") or "", cell_size, align=1),
                P("N/A" if row.get("na") else _mcs_qty_text(row.get("eo_qty")), cell_size, align=2),
            ]
            for qty in (row.get("quantities") or [])[:n_notes_b]:
                cells.append(P(_mcs_qty_text(qty, blank_zero=True), cell_size, align=2))
            cells.append(P(_mcs_bal_text(row.get("balance")), cell_size, align=2))
            b_data.append(cells)
        if not rows_b:
            b_data.append([P("No Store Return records.", cell_size, italic=True)] + [P("", cell_size)] * (len(b_widths) - 1))

        tbl_b = Table(b_data, colWidths=b_widths, repeatRows=b_header_rows, splitByRow=1, hAlign="LEFT")
        style_b = [
            ("GRID", (0, 0), (-1, -1), 0.5, OFFICIAL_GRID),
            ("BOX", (0, 0), (-1, -1), 0.9, pt.TEAL),
            ("BACKGROUND", (0, 0), (-1, b_header_rows - 1), pt.TEAL_SOFT),
            ("LINEBELOW", (0, b_header_rows - 1), (-1, b_header_rows - 1), 0.9, pt.TEAL),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, b_header_rows - 1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, b_header_rows - 1), 2),
            ("TOPPADDING", (0, b_header_rows), (-1, -1), 2),
            ("BOTTOMPADDING", (0, b_header_rows), (-1, -1), 2),
        ]
        if n_notes_b:
            style_b.append(("SPAN", (4, 0), (4 + n_notes_b - 1, 0)))
        if not rows_b:
            style_b.append(("SPAN", (0, b_header_rows), (-1, b_header_rows)))
        tbl_b.setStyle(TableStyle(style_b))
        elements.append(tbl_b)
        elements.append(Spacer(1, 8))

    # ---- Certified paragraph ----
    certified = payload.get("certified") or (
        "No other materials received by us from any store of DCL except shown in this MCS. "
        "All the materials regulised against this order and shown MCS.\n"
        "If subsiquently found irregularity of the same may be deducted from any bill laying in W.B.S.E.D.C.L."
    )
    elements.append(P("Certified that:-", 9.5, italic=False, leading=13))
    for line in str(certified).split("\n"):
        if line.strip():
            elements.append(P(line.strip(), 9.5, leading=13))

    doc.build(elements)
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

    def draw_total_row(y, label, amount, bold=False, rule=True):
        row_h = 16
        if y - row_h < bottom:
            close_table(y)
            y = new_page()
            y = draw_table_header(y)
        top_y = y
        y -= row_h
        if rule:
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

    y = draw_total_row(y, "Grand Total", work_total, bold=True, rule=False)
    if cgst_pct not in (None, "") and float(cgst_pct or 0) > 0:
        pct = f"{float(cgst_pct):g}"
        y = draw_total_row(y, f"Add:- CGST @ {pct}%", cgst_amount, bold=False, rule=False)
    if sgst_pct not in (None, "") and float(sgst_pct or 0) > 0:
        pct = f"{float(sgst_pct):g}"
        y = draw_total_row(y, f"SGST @ {pct}%", sgst_amount, bold=False, rule=False)
    y = draw_total_row(y, "Total Bill Value Rs:-", bill_total, bold=True, rule=False)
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


SMB_INK = pt.INK
SMB_MUTED = pt.MUTED
SMB_GRID = pt.GRID
SMB_ALT = pt.ALT
SMB_CHIP = pt.TEAL_SOFT
SMB_CHIP_BORDER = pt.TEAL
SMB_TEAL = pt.TEAL
SMB_TEAL_SOFT = pt.TEAL_SOFT
SMB_FOOT = pt.FOOT_MUTED


def _smb_wrap(text, font, size, width):
    lines = []
    for part in str(text or "").split("\n"):
        part = " ".join(part.split())
        if not part:
            lines.append("")
            continue
        words = part.split(" ")
        cur = ""
        for word in words:
            trial = word if not cur else f"{cur} {word}"
            if pdfmetrics.stringWidth(trial, font, size) <= width or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
    return lines or [""]


def build_smb_pdf(payload):
    generated = payload.get("generated") or datetime.now()
    generated_text = generated.strftime("%d-%m-%Y %H:%M") if hasattr(generated, "strftime") else str(generated)
    page_w, page_h = A4
    footer_order = payload.get("footer_order") or payload.get("order_number") or payload.get("po_number") or ""
    buf = io.BytesIO()
    c = OfficialCanvas(buf, pagesize=A4, footer_meta={
        "generated": generated_text,
        "document": "SMB (Standard Measurement Book)",
        "order": footer_order,
        "left": 45,
        "right_m": 45,
        "y": 22,
        "rule": False,
        "color": SMB_FOOT,
        "font": "Helvetica",
        "font_size": 8,
        "left_text": f"Generated: {generated_text}",
        "center_text": f"SMB \u00b7 Order No. {footer_order}".strip(),
    })
    c.setTitle("SMB (Standard Measurement Book)")

    FRAME_L, FRAME_R = 45.8, 549.0
    FRAME_TOP = page_h - 45.8
    FRAME_BOT = page_h - 714.8
    CONTENT_L, CONTENT_R = 64.5, 530.2
    CONTENT_W = CONTENT_R - CONTENT_L
    COL_NUM_X = 93.0
    COL_LABEL_X = 250.5
    COL_VALUE_X = 260.2
    BANNER_H = 27.7
    BANNER_TEXT_BASELINE_OFFSET = 10.5

    kicker = payload.get("kicker") or ""
    title = payload.get("title") or ""
    po_label = payload.get("po_label") or ""
    section_title = payload.get("section_title") or ""
    verification_title = payload.get("verification_title") or ""
    po_number = str(payload.get("po_number") or "")

    def draw_frame():
        c.setStrokeColor(SMB_TEAL)
        c.setFillColor(colors.white)
        c.setLineWidth(1.2)
        c.rect(FRAME_L, FRAME_BOT, FRAME_R - FRAME_L, FRAME_TOP - FRAME_BOT, stroke=1, fill=1)

    def draw_banner(y_top):
        banner_top = y_top
        c.setFillColor(SMB_TEAL_SOFT)
        c.setStrokeColor(SMB_TEAL)
        c.setLineWidth(0.9)
        c.rect(CONTENT_L, banner_top - BANNER_H, CONTENT_W, BANNER_H, stroke=1, fill=1)
        c.setFillColor(SMB_INK)
        c.setFont("Helvetica-Bold", 10.5)
        c.drawString(CONTENT_L + 9, banner_top - 17.2, section_title or "")
        return banner_top - BANNER_H

    def draw_first_header():
        draw_frame()
        c.setFillColor(SMB_MUTED)
        c.setFont("Helvetica-Bold", 9)
        c.drawString(CONTENT_L, page_h - 74.2, kicker or "")
        c.setFillColor(SMB_TEAL)
        c.setFont("Times-Bold", 21)
        c.drawString(CONTENT_L, page_h - 100.5, title or "")
        box_l, box_r = 408.4, 529.9
        box_b, box_t = page_h - 105.4, page_h - 67.1
        c.setFillColor(SMB_CHIP)
        c.setStrokeColor(SMB_TEAL)
        c.setLineWidth(0.9)
        c.rect(box_l, box_b, box_r - box_l, box_t - box_b, stroke=1, fill=1)
        c.setFillColor(SMB_MUTED)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(box_l + 9.4, page_h - 82.5, po_label or "")
        c.setFillColor(SMB_INK)
        c.setFont("Helvetica-Bold", 11.5)
        c.drawRightString(box_r - 9.4, page_h - 96.0, po_number)
        c.setStrokeColor(SMB_TEAL)
        c.setLineWidth(1.6)
        c.line(CONTENT_L, page_h - 117.0, CONTENT_R, page_h - 117.0)
        return draw_banner(page_h - 132.8)

    def new_page():
        c.showPage()
        draw_frame()
        return draw_banner(page_h - 66.0)

    rows = list(payload.get("rows") or [])
    y = draw_first_header()
    table_open = False
    for idx, row in enumerate(rows):
        label = str(row.get("label") or "")
        value = str(row.get("value") or "")
        vendor_code = str(row.get("vendor_code") or "")
        bold_value = bool(row.get("bold"))
        chip_text = f"Vendor Code \u2013 {vendor_code}" if vendor_code else ""
        chip_w = (pdfmetrics.stringWidth(chip_text, "Helvetica-Bold", 10) + 20.8) if chip_text else 0
        chip_x = CONTENT_R - 10 - chip_w if chip_text else 0
        label_lines = _smb_wrap(label, "Helvetica-Bold", 10.5, 135)
        value_font = "Helvetica-Bold" if bold_value else "Helvetica"
        value_limit = (CONTENT_R - COL_VALUE_X - 9) - ((chip_w + 10) if chip_text else 0)
        value_lines = _smb_wrap(value, value_font, 10.5, max(80, min(233, value_limit)))
        nlines = max(1, len(label_lines), len(value_lines))
        row_h = 31.1 + 15.5 * (nlines - 1)
        if table_open and y - row_h < FRAME_BOT + 26:
            c.setStrokeColor(SMB_TEAL)
            c.setLineWidth(0.8)
            c.line(CONTENT_L, y, CONTENT_R, y)
            y = new_page()
            table_open = False
        row_top = y
        row_bottom = row_top - row_h
        if idx % 2 == 1:
            c.setFillColor(SMB_ALT)
            c.rect(CONTENT_L, row_bottom, COL_NUM_X - CONTENT_L, row_h, stroke=0, fill=1)
            c.rect(COL_NUM_X, row_bottom, COL_LABEL_X - COL_NUM_X, row_h, stroke=0, fill=1)
            c.rect(COL_LABEL_X, row_bottom, CONTENT_R - COL_LABEL_X, row_h, stroke=0, fill=1)
        c.setStrokeColor(SMB_GRID)
        c.setLineWidth(0.6)
        c.line(CONTENT_L, row_bottom, CONTENT_R, row_bottom)
        for vx in (COL_NUM_X, COL_LABEL_X):
            c.line(vx, row_top, vx, row_bottom)
        c.setStrokeColor(SMB_TEAL)
        c.setLineWidth(0.8)
        c.line(CONTENT_L, row_top, CONTENT_L, row_bottom)
        c.line(CONTENT_R, row_top, CONTENT_R, row_bottom)
        base_y = row_top - 19.3
        c.setFillColor(SMB_INK)
        c.setFont("Helvetica-Bold", 10.5)
        c.drawCentredString((CONTENT_L + COL_NUM_X) / 2, base_y, str(idx + 1))
        c.setFont("Helvetica-Bold", 10.5)
        for i, line in enumerate(label_lines[:2] if nlines == 2 and len(label_lines) > 2 else label_lines):
            c.drawString(COL_NUM_X + 9.14, base_y - i * 15.3, line)
        if value.strip():
            c.setFont(value_font, 10.5)
            for i, line in enumerate(value_lines):
                c.drawString(COL_VALUE_X + 0.04, base_y - i * 15.3, line)
        elif str(row.get("id")) in ("8", "9"):
            c.saveState()
            c.setStrokeColor(SMB_MUTED)
            c.setLineWidth(0.8)
            c.setDash([2.5, 2.5], 0)
            c.line(COL_VALUE_X, row_top - 21.3, CONTENT_R - 9.7, row_top - 21.3)
            c.restoreState()
        if chip_text:
            c.setFillColor(SMB_CHIP)
            c.setStrokeColor(SMB_CHIP_BORDER)
            c.setLineWidth(0.75)
            c.rect(chip_x, row_top - 25.9, chip_w, 18, stroke=1, fill=1)
            c.setFillColor(SMB_INK)
            c.setFont("Helvetica-Bold", 10)
            c.drawString(chip_x + 6.7, row_top - 20.25, chip_text)
        y = row_bottom
        table_open = True
    if table_open:
        c.setStrokeColor(SMB_TEAL)
        c.setLineWidth(0.8)
        c.line(CONTENT_L, y, CONTENT_R, y)
    if not rows:
        y -= 2
        c.setStrokeColor(SMB_TEAL)
        c.setLineWidth(0.8)
        c.line(CONTENT_L, y, CONTENT_R, y)

    table_bottom = y

    def draw_sig_heading(y_top):
        nonlocal y
        c.setFillColor(SMB_MUTED)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(CONTENT_L, y_top - 33.8, verification_title or "")
        c.setStrokeColor(SMB_GRID)
        c.setLineWidth(0.8)
        c.line(CONTENT_L, y_top - 42.4, CONTENT_R, y_top - 42.4)
        return y_top - 106.2

    signatures = [s for s in (payload.get("signatures") or []) if str(s.get("designation") or "").strip() or str(s.get("office") or "").strip()]
    if not signatures:
        if table_bottom - 60 < FRAME_BOT + 10:
            y = new_page()
        _ = draw_sig_heading(table_bottom)
    else:
        y = table_bottom
        sig_started = False
        sig_line_y = None
        usable_center = (CONTENT_L + CONTENT_R) / 2
        for group_start in range(0, len(signatures), 2):
            group = signatures[group_start:group_start + 2]
            blocks = []
            for sig in group:
                office_lines = _smb_wrap(sig.get("office") or "", "Helvetica", 10, 200)
                blocks.append((str(sig.get("designation") or ""), office_lines))
            block_bottom = 19.1 + 17.3 + (max(len(b[1]) for b in blocks) - 1) * 13.4
            if sig_line_y is None:
                if table_bottom - 106.2 - block_bottom < FRAME_BOT + 10:
                    y = new_page()
                    table_bottom = y
                sig_line_y = draw_sig_heading(table_bottom)
                sig_started = True
            elif sig_line_y - block_bottom < FRAME_BOT + 10:
                y = new_page()
                sig_line_y = draw_sig_heading(y) + 24
            if len(blocks) == 1:
                positions = [usable_center]
            else:
                positions = [165.35, 387.7]
            for pos_x, (designation, office_lines) in zip(positions, blocks):
                half = 94.85
                c.setStrokeColor(SMB_TEAL)
                c.setLineWidth(0.9)
                c.line(pos_x - half, sig_line_y, pos_x + half, sig_line_y)
                c.setFillColor(SMB_INK)
                c.setFont("Times-Bold", 11.5)
                c.drawCentredString(pos_x, sig_line_y - 19.1, designation)
                c.setFillColor(SMB_MUTED)
                c.setFont("Helvetica", 10)
                for i, line in enumerate(office_lines):
                    c.drawCentredString(pos_x, sig_line_y - 19.1 - 17.3 - i * 13.4, line)
            sig_line_y = sig_line_y - 19.1 - 17.3 - (max(len(b[1]) for b in blocks) - 1) * 13.4 - 34
    c.save()
    buf.seek(0)
    return buf


def _fit_line(text, font, size, width, min_size=6.0):
    text = " ".join(str(text or "").split())
    if not text:
        return "", size
    s = size
    while s > min_size and pdfmetrics.stringWidth(text, font, s) > width:
        s -= 0.2
    if pdfmetrics.stringWidth(text, font, s) <= width:
        return text, s
    out = text
    while len(out) > 1 and pdfmetrics.stringWidth(out + "\u2026", font, s) > width:
        out = out[:-1]
    return out + "\u2026", s


def clean_office_text(text):
    raw = str(text or "").replace("W.B.S.E.D.C.L.", "WBSEDCL").replace("W.B.S.E.D.C.L", "WBSEDCL")
    out = []
    seen_org = False
    for tok in " ".join(raw.split()).split(" "):
        if not tok:
            continue
        if tok.upper() == "WBSEDCL":
            if seen_org:
                continue
            seen_org = True
        out.append(tok)
    return " ".join(out).strip()


def build_abstract_pdf(payload):
    generated = payload.get("generated") or datetime.now()
    generated_text = generated.strftime("%d-%m-%Y %H:%M") if hasattr(generated, "strftime") else str(generated)
    items = list(payload.get("items") or [])
    page_w, page_h = landscape(A4)
    order_no = str(payload.get("order_number") or payload.get("po_number") or "").strip()
    ink = pt.INK
    muted = pt.MUTED
    grid = pt.GRID
    alt = pt.ALT
    badge_bg = pt.TEAL_SOFT
    sub_head = pt.TEAL
    foot_muted = pt.FOOT_MUTED
    teal = pt.TEAL
    teal_soft = pt.TEAL_SOFT
    body_font = "InvUnicode" if _UNICODE_FONT_READY else "Helvetica"
    bold_font = "InvUnicodeBold" if _UNICODE_FONT_READY else "Helvetica-Bold"
    serif_bold = "Times-Bold"
    desc_size = 9.4
    desc_line_h = 12.0
    desc_max_w = 131.0

    buf = io.BytesIO()
    c = OfficialCanvas(buf, pagesize=(page_w, page_h), footer_meta={
        "generated": generated_text,
        "document": "ABSTRACT",
        "order": order_no,
        "left": 28.3,
        "right_m": page_w - 813.7,
        "y": 12.9,
        "rule": False,
        "color": foot_muted,
        "font": body_font,
        "font_size": 9,
        "left_text": f"Generated: {generated_text}",
        "left_size": 10,
        "center_text": f"ABSTRACT \u00b7 Order No. {order_no}".strip(),
        "center_size": 9,
        "right_template": "Page {page} of {total}",
        "right_size": 9,
    })
    c.setTitle("ABSTRACT")

    def draw_frame():
        c.setStrokeColor(teal)
        c.setFillColor(colors.white)
        c.setLineWidth(1.2)
        c.rect(29.2, page_h - 559.5, 813.0 - 29.2, 559.5 - 26.2, stroke=1, fill=1)

    def draw_header():
        draw_frame()
        c.setFillColor(muted)
        c.setFont(bold_font, 9)
        c.drawString(40.5, page_h - 43.5, "WBSEDCL  \u00b7  WORK-SCHEDULE BILLING ABSTRACT")
        c.setFillColor(teal)
        c.setFont(serif_bold, 18)
        c.drawString(40.5, page_h - 62.2, "ABSTRACT")
        box_l, box_r = 712.9, 801.4
        box_t, box_b = page_h - 34.9, page_h - 66.4
        c.setFillColor(badge_bg)
        c.setStrokeColor(teal)
        c.setLineWidth(0.75)
        c.rect(box_l, box_b, box_r - box_l, box_t - box_b, stroke=1, fill=1)
        c.setFillColor(muted)
        c.setFont(body_font, 10)
        c.drawRightString(793.0, page_h - 47.2, "ORDER NO.")
        c.setFillColor(ink)
        c.setFont(body_font, 10.5)
        c.drawRightString(793.5, page_h - 60.0, order_no)
        c.setFillColor(teal)
        c.rect(40.5, page_h - 73.5, 801.8 - 40.5, 1.5, stroke=0, fill=1)

    col_x = [40.5, 78.8, 223.5, 265.5, 309.0, 356.2, 393.0, 457.5,
             523.5, 584.2, 657.0, 721.5, 801.8]

    HEAD_TOP = page_h - 80.2
    HEAD_GROUP_BOTTOM = page_h - 105.0
    HEAD_BOTTOM = page_h - 137.2

    def draw_table_header():
        # Light ink-friendly header band, crisp borders, bold dark text.
        c.setFillColor(teal_soft)
        c.rect(40.5, HEAD_BOTTOM, 801.8 - 40.5, HEAD_TOP - HEAD_BOTTOM, stroke=0, fill=1)
        # subtle divider between the group band and the sub-head band
        c.setFillColor(pt.HEAD)
        for x0, x1 in ((40.5, 223.5), (356.2, 393.0), (393.0, 457.5), (457.5, 523.5), (523.5, 584.2)):
            c.rect(x0, HEAD_BOTTOM, x1 - x0, HEAD_GROUP_BOTTOM - HEAD_BOTTOM, stroke=0, fill=1)
        # crisp group borders
        c.setStrokeColor(teal)
        c.setLineWidth(1.0)
        c.line(223.5, HEAD_GROUP_BOTTOM, 356.2, HEAD_GROUP_BOTTOM)
        c.line(584.2, HEAD_GROUP_BOTTOM, 801.8, HEAD_GROUP_BOTTOM)
        c.line(40.5, HEAD_TOP, 801.8, HEAD_TOP)
        c.line(40.5, HEAD_BOTTOM, 801.8, HEAD_BOTTOM)
        c.setStrokeColor(pt.HAIR)
        c.setLineWidth(0.5)
        for x in col_x:
            c.line(x, HEAD_TOP, x, HEAD_BOTTOM)
        c.setFillColor(ink)
        c.setFont(bold_font, 10)
        c.drawCentredString((223.5 + 356.2) / 2, page_h - 96.0, "Quantity")
        amount_label = "Amount (" + _inv_rupee() + ")" if _UNICODE_FONT_READY else "Amount (Rs.)"
        c.drawCentredString((584.2 + 801.8) / 2, page_h - 96.0, amount_label)
        c.drawCentredString((40.5 + 78.8) / 2, page_h - 106.5, "Item")
        c.drawCentredString((40.5 + 78.8) / 2, page_h - 117.8, "No.")
        c.drawCentredString((78.8 + 223.5) / 2, page_h - 106.5, "Brief Description of Work")
        c.drawCentredString((78.8 + 223.5) / 2, page_h - 117.8, "Schedule")
        c.drawCentredString((356.2 + 393.0) / 2, page_h - 111.8, "Unit")
        c.drawCentredString((393.0 + 457.5) / 2, page_h - 106.5, "Rate /")
        c.drawCentredString((393.0 + 457.5) / 2, page_h - 117.8, "Unit")
        c.drawCentredString((457.5 + 523.5) / 2, page_h - 100.5, "Actual")
        c.drawCentredString((457.5 + 523.5) / 2, page_h - 111.8, "Rate")
        c.drawCentredString((457.5 + 523.5) / 2, page_h - 123.8, "(applied)")
        c.drawCentredString((523.5 + 584.2) / 2, page_h - 94.5, "Reason")
        c.drawCentredString((523.5 + 584.2) / 2, page_h - 106.5, "for")
        c.drawCentredString((523.5 + 584.2) / 2, page_h - 117.8, "Mod.")
        c.drawCentredString((523.5 + 584.2) / 2, page_h - 129.8, "Rate")
        c.drawCentredString((223.5 + 265.5) / 2, page_h - 118.5, "This")
        c.drawCentredString((223.5 + 265.5) / 2, page_h - 129.8, "Bill (a)")
        c.drawCentredString((265.5 + 309.0) / 2, page_h - 118.5, "Prior")
        c.drawCentredString((265.5 + 309.0) / 2, page_h - 129.8, "(b)")
        c.drawCentredString((309.0 + 356.2) / 2, page_h - 118.5, "Up to")
        c.drawCentredString((309.0 + 356.2) / 2, page_h - 129.8, "(a+b)")
        c.drawCentredString((584.2 + 657.0) / 2, page_h - 124.5, "This Bill (d)")
        c.drawCentredString((657.0 + 721.5) / 2, page_h - 124.5, "Prior (e)")
        c.drawCentredString((721.5 + 801.8) / 2, page_h - 124.5, "Up to (d+e)")

    def qty_text(value):
        if value in (None, ""):
            return "\u2013"
        text = _bill_qty(value)
        return text if text else "\u2013"

    def money_text(value):
        text = _bill_money(value)
        return text if text else "\u2013"

    def desc_lines(text):
        cleaned = " ".join(str(text or "").split())
        cleaned = cleaned.replace("Cable(3C", "Cable (3C")
        return _smb_wrap(cleaned, body_font, desc_size, desc_max_w) or [""]

    row_specs = []
    for it in items:
        lines = desc_lines(it.get("description"))
        weight = 22.0 + 11.5 * max(0, len(lines) - 1)
        row_specs.append([it, lines, weight])

    BODY_TOP = page_h - 137.2
    TOTAL_TOP = page_h - 420.0
    BODY_AVAIL = BODY_TOP - TOTAL_TOP
    nat = sum(r[2] for r in row_specs)
    if row_specs and nat > BODY_AVAIL and (BODY_AVAIL / nat) >= 0.80:
        # Slightly compress rows so standard 9-10 row bills stay on one page.
        scale = BODY_AVAIL / nat
        chunks = [[(s[0], s[1], s[2] * scale) for s in row_specs]]
    elif row_specs and nat > BODY_AVAIL:
        # Too many rows to compress reasonably: paginate using natural heights.
        chunks = []
        cur = []
        acc = 0.0
        for spec in row_specs:
            h = max(18.0, spec[2])
            if cur and acc + h > BODY_AVAIL + 0.01:
                chunks.append([(s[0], s[1], max(18.0, s[2])) for s in cur])
                cur = []
                acc = 0.0
            cur.append(spec)
            acc += h
        if cur:
            chunks.append([(s[0], s[1], max(18.0, s[2])) for s in cur])
    else:
        if row_specs and nat >= BODY_AVAIL * 0.85:
            scale = BODY_AVAIL / nat
            chunks = [[(s[0], s[1], s[2] * scale) for s in row_specs]]
        else:
            chunks = [[(s[0], s[1], max(18.0, s[2])) for s in row_specs]]
    if not chunks:
        chunks = [[]]

    def draw_row(idx, it, lines, height, row_top):
        row_bot = row_top - height
        if idx % 2 == 1:
            c.setFillColor(alt)
            c.rect(40.5, row_bot, 801.8 - 40.5, height, stroke=0, fill=1)
        c.setStrokeColor(grid)
        c.setLineWidth(0.6)
        for x in col_x[1:-1]:
            c.line(x, row_top, x, row_bot)
        c.line(40.5, row_bot, 801.8, row_bot)
        c.setStrokeColor(teal)
        c.setLineWidth(0.8)
        c.line(40.5, row_top, 40.5, row_bot)
        c.line(801.8, row_top, 801.8, row_bot)
        center_y = (row_top + row_bot) / 2
        num_base = center_y - 4.1
        c.setFillColor(ink)
        c.setFont(body_font, 10)
        c.drawCentredString((40.5 + 78.8) / 2, num_base, str(it.get("item_no") or ""))
        c.setFont(body_font, desc_size)
        for li, line in enumerate(lines):
            c.drawString(85.3, row_top - 15.0 - li * desc_line_h, line)
        c.setFont(body_font, 10)
        c.drawRightString(col_x[3] - 6.5, num_base, qty_text(it.get("this_qty")))
        c.drawRightString(col_x[4] - 6.5, num_base, qty_text(it.get("prior_qty")))
        c.drawRightString(col_x[5] - 6.5, num_base, qty_text(it.get("upto_qty")))
        c.drawCentredString((356.2 + 393.0) / 2, num_base, str(it.get("unit") or "\u2013"))
        c.drawRightString(col_x[7] - 6.5, num_base, money_text(it.get("rate")))
        c.drawRightString(col_x[8] - 6.5, num_base, money_text(it.get("actual_rate")))
        reason = str(it.get("rate_reason") or "").strip() or "\u2013"
        c.drawCentredString((523.5 + 584.2) / 2, num_base, reason)
        c.drawRightString(col_x[10] - 6.5, num_base, money_text(it.get("this_amount")))
        c.drawRightString(col_x[11] - 6.5, num_base, money_text(it.get("prior_amount")))
        c.drawRightString(col_x[12] - 6.5, num_base, money_text(it.get("upto_amount")))
        return row_bot

    def totals_rows():
        rows = [("Grand Total", payload.get("work_total"), "normal")]
        cgst_amt = payload.get("cgst_amount")
        sgst_amt = payload.get("sgst_amount")
        cgst_pct = payload.get("cgst_percent")
        sgst_pct = payload.get("sgst_percent")
        if cgst_amt not in (None, ""):
            label = f"Add: CGST @ {float(cgst_pct):g}%" if cgst_pct not in (None, "") and float(cgst_pct or 0) > 0 else "Add: CGST"
            rows.append((label, cgst_amt, "normal"))
        if sgst_amt not in (None, ""):
            label = f"Add: SGST @ {float(sgst_pct):g}%" if sgst_pct not in (None, "") and float(sgst_pct or 0) > 0 else "Add: SGST"
            rows.append((label, sgst_amt, "normal"))
        rows.append(("Total Bill Value", payload.get("bill_total"), "total"))
        return rows

    def draw_totals():
        trows = totals_rows()
        t_bottom = page_h - 489.8
        if len(trows) == 4:
            heights = [17.2, 18.0, 17.3, 17.3]
        else:
            heights = [(TOTAL_TOP - t_bottom) / max(1, len(trows))] * len(trows)
        ty = TOTAL_TOP
        for i, ((label, amount, kind), rh) in enumerate(zip(trows, heights)):
            ttop, tbot = ty, ty - rh
            solid = kind == "total"
            c.setFillColor(colors.white)
            c.rect(40.5, tbot, 584.2 - 40.5, rh, stroke=0, fill=1)
            c.setFillColor(teal_soft if solid else alt)
            c.rect(584.2, tbot, 801.8 - 584.2, rh, stroke=0, fill=1)
            c.setStrokeColor(teal if solid else grid)
            c.setLineWidth(1.0 if solid else 0.6)
            c.line(40.5, tbot, 801.8, tbot)
            c.line(584.2, ttop, 584.2, tbot)
            c.line(721.5, ttop, 721.5, tbot)
            c.line(801.8, ttop, 801.8, tbot)
            c.line(40.5, ttop, 40.5, tbot)
            base = (ttop + tbot) / 2 - 4.2
            c.setFillColor(ink)
            c.setFont(bold_font, 10)
            c.drawRightString(716.5, base, label)
            c.drawRightString(796.5, base, _bill_money(amount))
            ty = tbot

    def draw_words_and_signature():
        WORDS_L, WORDS_T, WORDS_R, WORDS_B = 40.9, page_h - 498.4, 481.9, page_h - 550.9
        c.setFillColor(alt)
        c.setStrokeColor(teal)
        c.setLineWidth(0.75)
        c.rect(WORDS_L, WORDS_B, WORDS_R - WORDS_L, WORDS_T - WORDS_B, stroke=1, fill=1)
        c.setFillColor(muted)
        c.setFont(bold_font, 10)
        c.drawString(50.2, page_h - 514.5, "AMOUNT IN WORDS")
        words_text = (payload.get("amount_in_words") or "").strip()
        if words_text:
            words_text = words_text.rstrip(".")
            if words_text.lower().endswith(" only"):
                words_text = words_text[:-5] + " only"
            if not words_text.startswith("("):
                words_text = f"({words_text}.)"
        c.setFillColor(ink)
        words_font = "Helvetica-Bold"
        c.setFont(words_font, 10)
        word_lines = _smb_wrap(words_text, words_font, 10, 410)
        for wi, wl in enumerate(word_lines[:3]):
            c.drawString(50.2, page_h - 528.0 - wi * 13.5, wl)

        default_caption = "(Signature of the bill certifying authority)"
        sigs = []
        for raw in (payload.get("signatures") or []):
            if not isinstance(raw, dict):
                continue
            cap = str(raw.get("caption") or "").strip() or str(payload.get("caption") or "").strip() or default_caption
            desig = str(raw.get("designation") or "").strip()
            off_raw = str(raw.get("office") or "").strip()
            off = clean_office_text(off_raw)
            if cap or desig or off:
                sigs.append((cap, desig, off))
        if not sigs:
            cap = str(payload.get("caption") or "").strip() or default_caption
            desig = str(payload.get("designation") or "A.E. & S.M.").strip() or "A.E. & S.M."
            off = clean_office_text(payload.get("office_line") or "")
            sigs = [(cap, desig, off)]

        if len(sigs) == 1:
            cap, desig, off = sigs[0]
            c.setFillColor(muted)
            c.setFont(body_font, 9)
            c.drawCentredString(657.7, page_h - 507.8, cap)
            c.setStrokeColor(teal)
            c.setLineWidth(1.1)
            c.line(528.8, page_h - 520.9, 785.2, page_h - 520.9)
            if desig:
                c.setFillColor(ink)
                c.setFont(serif_bold, 10.5)
                c.drawCentredString(657.1, page_h - 534.8, desig)
            if off:
                c.setFillColor(muted)
                off_text, off_size = _fit_line(off, body_font, 10, 250, 7.6)
                c.setFont(body_font, off_size)
                c.drawCentredString(657.1, page_h - 548.2, off_text)
        else:
            area_l, area_r = 489.0, 795.0
            gap = 8.0
            n = len(sigs)
            block_w = (area_r - area_l - gap * (n - 1)) / n
            line_half = max(30.0, block_w / 2 - 3.0)
            compact = n >= 3
            line_y = page_h - (522.0 if compact else 520.9)
            cap_size = 7.0 if compact else 8.0
            cap_lead = cap_size + 2.4
            desig_size = 8.8 if compact else 9.8
            off_size = 7.0 if compact else 8.4
            off_lead = off_size + 2.3
            frame_floor = page_h - 556.0
            for i, (cap, desig, off) in enumerate(sigs):
                cx = area_l + i * (block_w + gap) + block_w / 2
                cap_lines = _smb_wrap(cap, body_font, cap_size, block_w)[:2]
                c.setFillColor(muted)
                c.setFont(body_font, cap_size)
                cap_last = line_y + (8.8 if compact else 10.5)
                for ci, cl in enumerate(reversed(cap_lines)):
                    c.drawCentredString(cx, cap_last + ci * cap_lead, cl)
                c.setStrokeColor(teal)
                c.setLineWidth(1.1)
                c.line(cx - line_half, line_y, cx + line_half, line_y)
                if desig:
                    c.setFillColor(ink)
                    c.setFont(serif_bold, desig_size)
                    c.drawCentredString(cx, line_y - (12.6 if compact else 14.0), desig)
                if off:
                    c.setFillColor(muted)
                    c.setFont(body_font, off_size)
                    off_lines = _smb_wrap(off, body_font, off_size, block_w)[:2]
                    for oi, ol in enumerate(off_lines):
                        oy = line_y - (23.2 if compact else 26.5) - oi * off_lead
                        if oy >= frame_floor:
                            c.drawCentredString(cx, oy, ol)

    last_chunk_idx = len(chunks) - 1
    drawn = 0
    for ci, chunk in enumerate(chunks):
        if ci > 0:
            c.showPage()
        draw_header()
        draw_table_header()
        y = BODY_TOP
        for local_idx, (it, lines, height) in enumerate(chunk):
            y = draw_row(drawn, it, lines, height, y)
            drawn += 1
        if ci == last_chunk_idx:
            if chunk and y > TOTAL_TOP + 0.5:
                c.setStrokeColor(grid)
                c.setLineWidth(0.6)
                for x in col_x:
                    c.line(x, y, x, TOTAL_TOP)
                c.setStrokeColor(teal)
                c.setLineWidth(1.0)
                c.line(40.5, TOTAL_TOP, 801.8, TOTAL_TOP)
            draw_totals()
            draw_words_and_signature()
        else:
            c.setStrokeColor(teal)
            c.setLineWidth(1.0)
            c.line(40.5, y, 801.8, y)

    c.showPage()
    c.save()
    buf.seek(0)
    return buf


def build_declaration_pdf(payload):
    generated = payload.get("generated") or datetime.now()
    generated_text = generated.strftime("%d-%m-%Y %H:%M") if hasattr(generated, "strftime") else str(generated)
    page_w, page_h = A4
    ink = pt.INK
    muted = pt.MUTED
    grid = pt.GRID
    alt = pt.ALT
    badge_bg = pt.TEAL_SOFT
    pill_border = pt.TEAL
    foot_muted = pt.FOOT_MUTED
    teal = pt.TEAL
    teal_soft = pt.TEAL_SOFT
    DASH = "\u2013"
    body_font = "InvUnicode" if _UNICODE_FONT_READY else "Helvetica"
    bold_font = "InvUnicodeBold" if _UNICODE_FONT_READY else "Helvetica-Bold"
    serif_bold = "Times-Bold"

    def val(key, fallback=""):
        text = " ".join(str(payload.get(key) or "").split())
        return text or fallback

    supervisor_name = val("supervisor_name")
    scc_no = val("scc_no")
    address = val("address")
    licence_valid = val("licence_valid")
    recipient_designation = val("recipient_designation", "The Divisional Manager")
    recipient_division = val("recipient_division")
    recipient_location = val("recipient_location")
    memo_no = val("memo_no")
    memo_date = val("memo_date")
    po_no = val("po_no")
    po_date = val("po_date")
    engaged_against = val("engaged_against", "I. S. Enterprise")

    buf = io.BytesIO()
    c = OfficialCanvas(buf, pagesize=A4, footer_meta={
        "left": 44,
        "right_m": 44,
        "y": 26,
        "rule": False,
        "color": foot_muted,
        "font": body_font,
        "font_size": 7.5,
        "left_text": f"Generated: {generated_text}",
        "center_text": f"SUPERVISOR DECLARATION \u00b7 P.O. No. {po_no}".strip(),
        "right_template": "Page {page} of {total}",
    })
    c.setTitle("SUPERVISOR DECLARATION")

    FRAME_L, FRAME_R = 36.0, page_w - 36.0
    FRAME_T, FRAME_B = page_h - 30.0, 46.0
    CONTENT_L, CONTENT_R = FRAME_L + 14.0, FRAME_R - 14.0
    CONTENT_W = CONTENT_R - CONTENT_L

    def wrap(text, font, size, width):
        return _smb_wrap(text, font, size, width)

    def fit(text, font, size, width, min_size=6.0):
        text = str(text or "")
        s = size
        while s > min_size and pdfmetrics.stringWidth(text, font, s) > width:
            s -= 0.2
        return s

    def frame():
        c.setFillColor(colors.white)
        c.setStrokeColor(teal)
        c.setLineWidth(1.2)
        c.rect(FRAME_L, FRAME_B, FRAME_R - FRAME_L, FRAME_T - FRAME_B, stroke=1, fill=1)

    def header():
        frame()
        c.setFillColor(muted)
        c.setFont(bold_font, 8.0)
        c.drawString(CONTENT_L, page_h - 50.0, "WBSEDCL \u00b7 WORK EXECUTION & SUPERVISION DECLARATION")
        c.setFillColor(teal)
        c.setFont(serif_bold, 17.5)
        c.drawString(CONTENT_L, page_h - 70.5, "SUPERVISOR DECLARATION")
        box_l, box_r = CONTENT_R - 132.0, CONTENT_R
        box_t, box_b = page_h - 44.0, page_h - 76.0
        c.setFillColor(badge_bg)
        c.setStrokeColor(teal)
        c.setLineWidth(1.0)
        c.rect(box_l, box_b, box_r - box_l, box_t - box_b, stroke=1, fill=1)
        c.setFillColor(muted)
        c.setFont(body_font, 7.6)
        c.drawRightString(box_r - 8.0, page_h - 56.5, "P.O. NO.")
        c.setFillColor(ink)
        c.setFont(bold_font, 10.0)
        po_fit = fit(po_no or DASH, bold_font, 10.0, box_r - box_l - 16.0)
        c.setFont(bold_font, po_fit)
        c.drawRightString(box_r - 8.0, page_h - 70.0, po_no or DASH)
        c.setFillColor(teal)
        c.rect(CONTENT_L, page_h - 84.0, CONTENT_W, 2.0, stroke=0, fill=1)

    header()

    y = page_h - 104.0
    # Recipient & contractor row
    left_w = CONTENT_W * 0.60
    right_w = CONTENT_W * 0.36
    right_x = CONTENT_R - right_w
    c.setFillColor(ink)
    c.setFont(bold_font, 7.6)
    c.drawString(CONTENT_L, y, "TO")
    c.setFillColor(ink)
    c.setFont(body_font, 10.0)
    c.drawString(CONTENT_L, y - 14.0, recipient_designation)
    div_line = recipient_division or DASH
    c.drawString(CONTENT_L, y - 27.5, div_line[:80])
    loc_lines = wrap(recipient_location, body_font, 9.2, left_w - 8.0)[:2] if recipient_location else []
    loc_y = y - 40.5
    for li, line in enumerate(loc_lines):
        c.drawString(CONTENT_L, loc_y - li * 11.5, line)
    org_y = loc_y - (len(loc_lines) - 1) * 11.5 - 12.0 if loc_lines else loc_y - 12.0
    c.drawString(CONTENT_L, org_y, "W.B.S.E.D.C.L.")
    left_bottom = org_y

    eng_lines_src = engaged_against
    eng_lines = wrap(eng_lines_src, bold_font, 9.6, right_w - 16.0)[:2]
    box_h = 26.0 + len(eng_lines) * 12.0
    box_b = y + 6.0 - box_h
    c.setFillColor(alt)
    c.setStrokeColor(grid)
    c.setLineWidth(0.8)
    c.rect(right_x, box_b, right_w, box_h, stroke=1, fill=1)
    c.setFillColor(muted)
    c.setFont(bold_font, 7.0)
    c.drawString(right_x + 8.0, y - 4.0, "ENGAGED AGAINST")
    c.setFillColor(ink)
    c.setFont(bold_font, 9.6)
    for ei, line in enumerate(eng_lines):
        c.drawString(right_x + 8.0, y - 16.0 - ei * 12.0, line)
    row_bottom = min(left_bottom, box_b)

    y = row_bottom - 18.0
    # Subject strip
    strip_h = 19.0
    c.setFillColor(badge_bg)
    c.rect(CONTENT_L, y - 7.0, CONTENT_W, strip_h, stroke=0, fill=1)
    c.setFillColor(teal)
    c.rect(CONTENT_L, y - 7.0, 3.0, strip_h, stroke=0, fill=1)
    c.setFillColor(ink)
    c.setFont(bold_font, 9.4)
    c.drawString(CONTENT_L + 10.0, y + 0.2, "SUB: SUPERVISOR DECLARATION")

    y -= 28.0
    # Reference metadata 2x2 panel
    panel_rows = [
        ("REF: MEMO NO.", memo_no or DASH, "MEMO DATE", memo_date or DASH),
        ("P.O. NO.", po_no or DASH, "P.O. DATE", po_date or DASH),
    ]
    cell_w = CONTENT_W / 2.0
    row_h = 34.0
    panel_top = y + 8.0
    mid_x = CONTENT_L + cell_w
    c.setFillColor(alt)
    c.setStrokeColor(teal)
    c.setLineWidth(0.9)
    panel_h = row_h * len(panel_rows)
    c.rect(CONTENT_L, panel_top - panel_h, CONTENT_W, panel_h, stroke=1, fill=1)
    c.setStrokeColor(grid)
    c.setLineWidth(0.6)
    for ri in range(len(panel_rows) + 1):
        c.line(CONTENT_L, panel_top - ri * row_h, CONTENT_R, panel_top - ri * row_h)
    c.line(CONTENT_L, panel_top, CONTENT_L, panel_top - panel_h)
    c.line(CONTENT_R, panel_top, CONTENT_R, panel_top - panel_h)
    c.setStrokeColor(teal)
    c.setLineWidth(0.9)
    c.line(mid_x, panel_top, mid_x, panel_top - panel_h)
    for ri, (lbl1, v1, lbl2, v2) in enumerate(panel_rows):
        row_top = panel_top - ri * row_h
        base_lbl = row_top - 13.0
        base_val = row_top - 27.0
        for ci, (lbl, value) in enumerate(((lbl1, v1), (lbl2, v2))):
            x0 = CONTENT_L if ci == 0 else mid_x
            c.setFillColor(muted)
            c.setFont(bold_font, 7.0)
            c.drawString(x0 + 8.0, base_lbl, lbl)
            c.setFillColor(ink)
            v_fit = fit(value, bold_font, 10.2, cell_w - 16.0)
            c.setFont(bold_font, v_fit)
            c.drawString(x0 + 8.0, base_val, value)

    y = panel_top - panel_h - 24.0
    # Body (salutation + declaration paragraph + closing line)
    def payload_text(key, default):
        raw = payload.get(key)
        if raw is None:
            return default
        return str(raw).replace("\r\n", "\n").replace("\r", "\n").strip("\n")

    default_body = (
        f"I, {val('supervisor_name') or DASH}, engaged against "
        f"{val('engaged_against') or 'I. S. Enterprise'} "
        f"(holding supervisor licence S.C.C. No. {val('scc_no') or DASH} "
        f"Valid Up To {val('licence_valid') or DASH}), "
        f"hereby declare that the work as per the above-mentioned P.O. No. "
        f"{val('po_no') or DASH} under {val('recipient_division') or DASH} "
        "has been executed under my direct supervision in accordance with "
        "W.B.S.E.D.C.L. norms and completed as per I.E. rules."
    )
    salutation = payload_text("salutation", "Dear Sir,")
    declaration_body = payload_text("declaration_body", default_body)
    closing_line = payload_text(
        "closing_line",
        "This is for your kind information and taking necessary action, please.",
    )

    def _body_lines(font, size):
        body_lines = []
        for part in declaration_body.split("\n"):
            if part.strip():
                body_lines.extend(wrap(part, font, size, CONTENT_W))
            else:
                body_lines.append("")
        return body_lines

    def _content_layout(size):
        lead = round(size * 1.5, 2)
        sal_lines = wrap(salutation, body_font, size, CONTENT_W) if salutation.strip() else []
        body_lines = _body_lines(body_font, size) if declaration_body.strip() else []
        close_lines = wrap(closing_line, body_font, size, CONTENT_W) if closing_line.strip() else []
        cursor = y
        sal_y = cursor
        if sal_lines:
            cursor -= (len(sal_lines) - 1) * lead
            cursor -= lead + 6.0
        body_y = cursor
        if body_lines:
            cursor -= (len(body_lines) - 1) * lead
            cursor -= lead + 9.0
        close_y = cursor
        if close_lines:
            cursor -= (len(close_lines) - 1) * lead
            cursor -= lead + 12.0
        else:
            cursor -= 12.0
        return {
            "size": size, "lead": lead, "sal_lines": sal_lines, "body_lines": body_lines,
            "close_lines": close_lines, "sal_y": sal_y, "body_y": body_y,
            "close_y": close_y, "end_y": cursor,
        }

    min_body_bottom = FRAME_B + 210.0
    layout = _content_layout(10.0)
    for candidate in (9.6, 9.2, 8.8, 8.4, 8.0, 7.6, 7.2, 6.8):
        if layout["end_y"] >= min_body_bottom:
            break
        layout = _content_layout(candidate)

    body_size = layout["size"]
    lead = layout["lead"]
    c.setFillColor(ink)
    c.setFont(body_font, body_size)
    for i, line in enumerate(layout["sal_lines"]):
        c.drawString(CONTENT_L, layout["sal_y"] - i * lead, line)
    for i, line in enumerate(layout["body_lines"]):
        if not line:
            continue
        c.drawString(CONTENT_L, layout["body_y"] - i * lead, line)
    for i, line in enumerate(layout["close_lines"]):
        c.drawString(CONTENT_L, layout["close_y"] - i * lead, line)
    y = layout["end_y"]

    # Credentials strip
    strip_top = y
    head_h = 17.0
    row_h2 = 21.0
    col_w = CONTENT_W / 3.0
    c.setFillColor(teal_soft)
    c.setStrokeColor(teal)
    c.setLineWidth(0.75)
    c.rect(CONTENT_L, strip_top - head_h, CONTENT_W, head_h, stroke=1, fill=1)
    c.setFillColor(ink)
    c.setFont(bold_font, 7.6)
    heads = ("SUPERVISOR NAME", "S.C.C. LICENCE NO.", "VALID UP TO")
    for i, head in enumerate(heads):
        cx = CONTENT_L + i * col_w
        c.drawString(cx + 8.0, strip_top - 11.4, head)
    row_top = strip_top - head_h
    c.setStrokeColor(grid)
    c.setLineWidth(0.5)
    c.line(CONTENT_L + col_w, strip_top, CONTENT_L + col_w, row_top)
    c.line(CONTENT_L + col_w * 2, strip_top, CONTENT_L + col_w * 2, row_top)
    c.setFillColor(alt)
    c.setStrokeColor(teal)
    c.setLineWidth(0.75)
    c.rect(CONTENT_L, row_top - row_h2, CONTENT_W, row_h2, stroke=1, fill=1)
    c.setStrokeColor(grid)
    c.setLineWidth(0.5)
    c.line(CONTENT_L + col_w, row_top, CONTENT_L + col_w, row_top - row_h2)
    c.line(CONTENT_L + col_w * 2, row_top, CONTENT_L + col_w * 2, row_top - row_h2)
    vals = (supervisor_name or DASH, scc_no or DASH, licence_valid or DASH)
    c.setFillColor(ink)
    for i, v in enumerate(vals):
        cx = CONTENT_L + i * col_w
        v_fit = fit(v, bold_font, 9.8, col_w - 16.0, 8.0)
        c.setFont(bold_font, v_fit)
        c.drawString(cx + 8.0, row_top - 14.0, v)
    y = row_top - row_h2 - 14.0

    # Address note line
    note_text = (
        f"Address on Record: {address or DASH} \u00b7 Compliance Standard: "
        "W.B.S.E.D.C.L. Norms & I.E. Rules"
    )
    note_h = 22.0
    c.setFillColor(colors.white)
    c.setStrokeColor(grid)
    c.setLineWidth(0.7)
    c.rect(CONTENT_L, y - note_h + 8.0, CONTENT_W, note_h, stroke=1, fill=1)
    c.setFillColor(muted)
    note_size = fit(note_text, body_font, 8.4, CONTENT_W - 16.0)
    c.setFont(body_font, note_size)
    c.drawString(CONTENT_L + 8.0, y - 6.6, note_text)
    y = y - note_h - 14.0

    # Footer: thank you + signature (anchored toward the bottom of the frame)
    y = max(y, FRAME_B + 122.0)
    c.setFillColor(ink)
    c.setFont(body_font, body_size)
    c.drawString(CONTENT_L, y, "Thanking you,")
    sig_cx = CONTENT_R - CONTENT_W * 0.30
    sig_w = CONTENT_W * 0.44
    sig_left = CONTENT_R - sig_w
    c.setFont(body_font, body_size)
    c.drawCentredString(sig_cx, y, "Yours faithfully,")
    c.setFillColor(muted)
    c.setFont(body_font, 8.2)
    c.drawCentredString(sig_cx, y - 21.0, "(Signature of Supervisor)")
    c.setFillColor(ink)
    line_y = y - 40.0
    c.setStrokeColor(teal)
    c.setLineWidth(1.1)
    c.line(sig_left, line_y, CONTENT_R, line_y)
    ty = line_y - 14.0
    c.setFillColor(ink)
    c.setFont(serif_bold, 10.8)
    name_fit = fit(supervisor_name or DASH, serif_bold, 10.8, sig_w)
    c.setFont(serif_bold, name_fit)
    c.drawCentredString(sig_cx, ty, supervisor_name or DASH)
    ty -= 13.0
    c.setFillColor(muted)
    c.setFont(body_font, 9.0)
    addr_lines = wrap(address, body_font, 9.0, sig_w)[:2] if address else []
    for line in addr_lines:
        c.drawCentredString(sig_cx, ty, line)
        ty -= 11.5
    c.setFont(body_font, 9.0)
    c.drawCentredString(sig_cx, ty, f"S.C.C. No. {scc_no or DASH}")

    c.showPage()
    c.save()
    buf.seek(0)
    return buf


def build_certificate_pdf(payload):
    generated = payload.get("generated") or datetime.now()
    generated_text = generated.strftime("%d-%m-%Y %H:%M") if hasattr(generated, "strftime") else str(generated)
    page_w, page_h = A4
    ink = pt.INK
    muted = pt.MUTED
    grid = pt.GRID
    alt = pt.ALT
    badge_bg = pt.TEAL_SOFT
    pill_border = pt.TEAL
    foot_muted = pt.FOOT_MUTED
    teal = pt.TEAL
    teal_soft = pt.TEAL_SOFT
    DASH = "\u2013"
    body_font = "InvUnicode" if _UNICODE_FONT_READY else "Helvetica"
    bold_font = "InvUnicodeBold" if _UNICODE_FONT_READY else "Helvetica-Bold"
    serif_bold = "Times-Bold"

    def val(key, fallback=""):
        text = " ".join(str(payload.get(key) or "").split())
        return text or fallback

    eyebrow = val("eyebrow", "WBSEDCL \u00b7 WORK COMPLETION & BILLING CERTIFICATE")
    title = val("title", "CERTIFICATE")
    badge_label = val("badge_label", "OFFICE / CCC")
    badge_value = val("badge_value")
    subhead = val("subhead", "Certified that")
    completion_date = val("completion_date")
    clauses = payload.get("clauses") or []
    sins = payload.get("sins") or []
    srns = payload.get("srns") or []
    signatures = payload.get("signatures") or []

    buf = io.BytesIO()
    c = OfficialCanvas(buf, pagesize=A4, footer_meta={
        "left": 44,
        "right_m": 44,
        "y": 26,
        "rule": False,
        "color": foot_muted,
        "font": body_font,
        "font_size": 7.5,
        "left_text": f"Generated: {generated_text}",
        "center_text": "CERTIFICATE \u00b7 WBSEDCL WORK COMPLETION & BILLING",
        "right_template": "Page {page} of {total}",
        "document": "CERTIFICATE",
    })
    c.setTitle("CERTIFICATE")

    FRAME_L, FRAME_R = 36.0, page_w - 36.0
    FRAME_T, FRAME_B = page_h - 30.0, 46.0
    CONTENT_L, CONTENT_R = FRAME_L + 14.0, FRAME_R - 14.0
    CONTENT_W = CONTENT_R - CONTENT_L

    # ---- adaptive density tiers driven by embedded table rows ----
    combined = len(sins) + len(srns)
    if combined <= 8:
        tier = "relaxed"
        body_size = 10.0
        lead = body_size * 1.45
        clause_gap = 12.0
        box_gap = 15.0
        summary_gap = 25.0
        cell_pad = 5.0
        row_gap = 2.6
        summary_h = 42.0
        summary_pad = 10.0
    elif combined <= 16:
        tier = "balanced"
        body_size = 9.5
        lead = body_size * 1.35
        clause_gap = 8.0
        box_gap = 10.0
        summary_gap = 16.0
        cell_pad = 3.8
        row_gap = 2.0
        summary_h = 33.0
        summary_pad = 8.0
    else:
        tier = "compact"
        body_size = 8.8
        lead = body_size * 1.25
        clause_gap = 5.5
        box_gap = 8.0
        summary_gap = 12.0
        cell_pad = 3.2
        row_gap = 1.5
        summary_h = 30.0
        summary_pad = 7.0

    pill_size = max(body_size - 0.9, 7.4)
    badge_w = 24.0
    badge_h = 13.0
    text_x = CONTENT_L + badge_w + 8.0
    text_w = CONTENT_R - text_x

    BODY_TOP = page_h - 134.0
    SIG_LINE_Y = FRAME_B + 64.0
    SIGN_MIN = 44.0
    SIGN_TARGET = 72.0
    PAGE_CONT_BOTTOM = FRAME_B + 30.0

    def wrap(text, font, size, width):
        return _smb_wrap(text, font, size, width)

    def fit(text, font, size, width, min_size=6.0):
        _txt, s = _fit_line(text, font, size, width, min_size)
        return s

    def draw_frame():
        c.setFillColor(colors.white)
        c.setStrokeColor(teal)
        c.setLineWidth(1.2)
        c.rect(FRAME_L, FRAME_B, FRAME_R - FRAME_L, FRAME_T - FRAME_B, stroke=1, fill=1)

    def draw_page_top():
        draw_frame()
        c.setFillColor(muted)
        c.setFont(bold_font, 8.0)
        c.drawString(CONTENT_L, page_h - 50.0, eyebrow)
        c.setFillColor(teal)
        c.setFont(serif_bold, 17.5)
        c.drawString(CONTENT_L, page_h - 70.5, title)
        box_l, box_r = CONTENT_R - 132.0, CONTENT_R
        box_t, box_b = page_h - 44.0, page_h - 76.0
        c.setFillColor(badge_bg)
        c.setStrokeColor(teal)
        c.setLineWidth(1.0)
        c.rect(box_l, box_b, box_r - box_l, box_t - box_b, stroke=1, fill=1)
        c.setFillColor(muted)
        label_fit = fit(badge_label, body_font, 7.2, box_r - box_l - 16.0, 5.6)
        c.setFont(body_font, label_fit)
        c.drawRightString(box_r - 8.0, page_h - 56.5, badge_label)
        c.setFillColor(ink)
        value_fit = fit(badge_value or DASH, bold_font, 10.0, box_r - box_l - 16.0, 7.0)
        c.setFont(bold_font, value_fit)
        c.drawRightString(box_r - 8.0, page_h - 70.0, badge_value or DASH)
        c.setFillColor(teal)
        c.rect(CONTENT_L, page_h - 84.0, CONTENT_W, 2.0, stroke=0, fill=1)
        strip_y = page_h - 104.0
        strip_h = 19.0
        c.setFillColor(badge_bg)
        c.rect(CONTENT_L, strip_y - 7.0, CONTENT_W, strip_h, stroke=0, fill=1)
        c.setFillColor(teal)
        c.rect(CONTENT_L, strip_y - 7.0, 3.0, strip_h, stroke=0, fill=1)
        c.setFillColor(ink)
        c.setFont(bold_font, 9.4)
        c.drawString(CONTENT_L + 10.0, strip_y + 0.2, subhead)

    def draw_badge(num, base_y):
        c.setFillColor(badge_bg)
        c.setStrokeColor(pill_border)
        c.setLineWidth(0.75)
        c.roundRect(CONTENT_L, base_y - 2.8, badge_w, badge_h, 2.0, stroke=1, fill=1)
        c.setFillColor(ink)
        c.setFont(bold_font, 7.8)
        c.drawCentredString(CONTENT_L + badge_w / 2.0, base_y, f"{num:02d}")

    def draw_clause_item(top, num, kind, text, has_data):
        first_baseline = top - body_size * 0.83
        baseline = first_baseline
        if kind == "completion":
            pill_text = completion_date or DASH
            prefix = text or "The work completed by the contractor on"
            pill_font = bold_font
            pill_w = pdfmetrics.stringWidth(pill_text, pill_font, pill_size) + 9.0
            prefix_w = pdfmetrics.stringWidth(prefix, body_font, body_size)
            if prefix_w + 4.0 + pill_w <= text_w:
                draw_badge(num, baseline)
                c.setFillColor(ink)
                c.setFont(body_font, body_size)
                c.drawString(text_x, baseline, prefix)
                px = text_x + prefix_w + 3.0
                c.setFillColor(badge_bg)
                c.setStrokeColor(pill_border)
                c.setLineWidth(0.6)
                c.roundRect(px, baseline - 2.6, pill_w, 12.4, 2.0, stroke=1, fill=1)
                c.setFillColor(ink)
                c.setFont(pill_font, pill_size)
                c.drawString(px + 4.5, baseline, pill_text)
            else:
                lines = wrap(prefix, body_font, body_size, text_w)
                draw_badge(num, baseline)
                c.setFillColor(ink)
                c.setFont(body_font, body_size)
                for li, ln in enumerate(lines):
                    c.drawString(text_x, baseline - li * lead, ln)
                py = baseline - len(lines) * lead
                c.setFillColor(badge_bg)
                c.setStrokeColor(pill_border)
                c.setLineWidth(0.6)
                c.roundRect(text_x, py - 2.6, pill_w, 12.4, 2.0, stroke=1, fill=1)
                c.setFillColor(ink)
                c.setFont(pill_font, pill_size)
                c.drawString(text_x + 4.5, py, pill_text)
            return

        lines = wrap(text, body_font, body_size, text_w) if text else [""]
        draw_badge(num, baseline)
        c.setFillColor(ink)
        c.setFont(body_font, body_size)
        for li, ln in enumerate(lines):
            if ln:
                c.drawString(text_x, baseline - li * lead, ln)
        if kind in ("sirn", "srn") and not has_data:
            dash_y = baseline - len(lines) * lead
            c.setFillColor(ink)
            c.setFont(body_font, body_size)
            c.drawString(text_x, dash_y, DASH)

    def draw_sirn_box(top):
        half = (len(sins) + 1) // 2
        col_gap = 6.0
        col_w = (text_w - col_gap) / 2.0
        row_h = body_size + 2 * cell_pad
        for r in range(half):
            cell_top = top - r * (row_h + row_gap)
            for col in (0, 1):
                item_idx = r if col == 0 else r + half
                if item_idx >= len(sins):
                    continue
                item = sins[item_idx]
                x0 = text_x + col * (col_w + col_gap)
                c.setStrokeColor(grid)
                c.setLineWidth(0.6)
                c.setFillColor(colors.white)
                c.rect(x0, cell_top - row_h, col_w, row_h, stroke=1, fill=1)
                baseline = cell_top - (row_h + body_size * 0.7) / 2.0
                c.setFillColor(ink)
                c.setFont(bold_font, max(body_size - 1.6, 7.2))
                roman_label = f"{_roman(item_idx + 1)})"
                c.setFont(bold_font, max(body_size - 1.6, 7.2))
                c.setFillColor(ink)
                c.drawString(x0 + 4.5, baseline, roman_label)
                roman_w = pdfmetrics.stringWidth(roman_label, bold_font, max(body_size - 1.6, 7.2))
                number = str(item.get("number") or "").strip() or DASH
                date_text = _bill_dot_date(item.get("date")) or DASH
                line = f"{number}  \u00b7  {date_text}"
                text_x_cell = x0 + 4.5 + roman_w + 4.0
                avail = x0 + col_w - 4.5 - text_x_cell
                line_fit = fit(line, body_font, max(body_size - 1.2, 7.2), avail, 6.2)
                c.setFont(body_font, line_fit)
                c.drawString(text_x_cell, baseline, line)

    def draw_srn_table(top):
        cols = (0.14, 0.50, 0.36)
        row_h = body_size + 2 * cell_pad
        head_h = row_h
        head_size = max(body_size - 2.0, 7.0)
        c.setFillColor(teal_soft)
        c.setStrokeColor(teal)
        c.setLineWidth(0.75)
        c.rect(text_x, top - head_h, text_w, head_h, stroke=1, fill=1)
        c.setFillColor(ink)
        c.setFont(bold_font, head_size)
        cx = text_x
        for ci, head in enumerate(("SL.", "SRN NO.", "RETURN DATE")):
            c.drawString(cx + 6.0, top - (head_h + head_size * 0.7) / 2.0, head)
            cx += cols[ci] * text_w
        y_row = top - head_h
        for ri, item in enumerate(srns, start=1):
            row_top = y_row - (ri - 1) * row_h
            row_bg = alt if ri % 2 == 1 else colors.white
            c.setFillColor(row_bg)
            c.setStrokeColor(grid)
            c.setLineWidth(0.6)
            c.rect(text_x, row_top - row_h, text_w, row_h, stroke=1, fill=1)
            cx = text_x
            number = str(item.get("number") or "").strip() or DASH
            date_text = _bill_dot_date(item.get("date")) or DASH
            cells = (str(ri), number, date_text)
            baseline = row_top - (row_h + body_size * 0.7) / 2.0
            c.setFillColor(ink)
            for ci, cell in enumerate(cells):
                seg_w = cols[ci] * text_w
                if ci > 0:
                    c.setStrokeColor(grid)
                    c.setLineWidth(0.6)
                    c.line(cx, row_top - row_h, cx, row_top)
                cell_fit = fit(cell, body_font, max(body_size - 1.2, 7.2), seg_w - 12.0, 6.2)
                c.setFont(bold_font if ci == 0 else body_font, cell_fit)
                c.drawString(cx + 6.0, baseline, cell)
                cx += seg_w

    def draw_summary(top):
        total_clauses = len(clauses)
        summary = (
            ("TOTAL SIRN REFERENCED", str(len(sins)) if sins else "0"),
            ("TOTAL SRN REFERENCED", str(len(srns)) if srns else "0"),
            ("COMPLETION DATE", completion_date or DASH),
            ("TOTAL CLAUSES", str(total_clauses)),
        )
        cell_w = CONTENT_W / 4.0
        c.setFillColor(teal_soft)
        c.setStrokeColor(teal)
        c.setLineWidth(0.8)
        c.rect(CONTENT_L, top - summary_h, CONTENT_W, summary_h, stroke=1, fill=1)
        for i, (label, value) in enumerate(summary):
            x0 = CONTENT_L + i * cell_w
            if i > 0:
                c.setStrokeColor(grid)
                c.setLineWidth(0.6)
                c.line(x0, top - summary_h, x0, top)
            c.setFillColor(muted)
            lab_size = 6.8
            lab_fit = fit(label, bold_font, lab_size, cell_w - 12.0, 5.4)
            c.setFont(bold_font, lab_fit)
            c.drawString(x0 + 7.0, top - summary_pad - 3.0, label)
            c.setFillColor(ink)
            val_size = 10.5 if tier != "compact" else 9.6
            val_fit = fit(value, bold_font, val_size, cell_w - 12.0, 7.2)
            c.setFont(bold_font, val_fit)
            c.drawString(x0 + 7.0, top - summary_h + summary_pad - 2.0, value)

    # ---- build measured groups ----
    def make_clause_items():
        seizure_groups = []
        prev_gap = 0.0
        for idx, clause in enumerate(clauses, start=1):
            kind = (clause.get("kind") or "text").strip()
            text = " ".join(str(clause.get("text") or "").split())
            if kind == "completion":
                pill_text = completion_date or DASH
                prefix = text or "The work completed by the contractor on"
                pill_w = pdfmetrics.stringWidth(pill_text, bold_font, pill_size) + 9.0
                prefix_w = pdfmetrics.stringWidth(prefix, body_font, body_size)
                inline = prefix_w + 4.0 + pill_w <= text_w
                nlines = len(wrap(prefix, body_font, body_size, text_w))
                lines_count = nlines if inline else nlines + 1
                clause_h = max(lines_count, 1) * lead
            else:
                nlines = len(wrap(text, body_font, body_size, text_w)) if text else 1
                has_dash = kind in ("sirn", "srn") and not (sins if kind == "sirn" else srns)
                if has_dash:
                    nlines += 1
                clause_h = max(nlines, 1) * lead

            cl_item = {
                "height": clause_h,
                "draw": (lambda top, num=idx, k=kind, t=text: draw_clause_item(top, num, k, t, bool(sins if k == "sirn" else srns))),
            }
            group = {"items": [cl_item], "gap_before": prev_gap}

            box_item = None
            if kind == "sirn" and sins:
                half = (len(sins) + 1) // 2
                row_h = body_size + 2 * cell_pad
                box_h = half * row_h + (half - 1) * row_gap
                box_item = {
                    "height": box_h,
                    "gap_before": box_gap,
                    "draw": (lambda top: draw_sirn_box(top)),
                }
            elif kind == "srn" and srns:
                row_h = body_size + 2 * cell_pad
                box_h = len(srns) * row_h + row_h  # header + rows
                box_item = {
                    "height": box_h,
                    "gap_before": box_gap,
                    "draw": (lambda top: draw_srn_table(top)),
                }
            if box_item is not None:
                group["items"].append(box_item)
                prev_gap = box_gap
            else:
                prev_gap = clause_gap
            seizure_groups.append(group)

        summary_group = {
            "items": [{
                "height": summary_h,
                "draw": (lambda top: draw_summary(top)),
            }],
            "gap_before": summary_gap,
            "is_summary": True,
        }
        seizure_groups.append(summary_group)
        return seizure_groups

    groups = make_clause_items()

    def group_height(group):
        h = sum(item["height"] for item in group["items"])
        for k in range(1, len(group["items"])):
            h += group["items"][k].get("gap_before", 0.0)
        return h

    # ---- relaxed tier: stretch vertical gaps to fill the page naturally ----
    if tier == "relaxed" and groups:
        base_total = sum(group_height(g) for g in groups)
        base_total += sum(g["gap_before"] for g in groups[1:])
        target_bottom = SIG_LINE_Y + SIGN_TARGET
        available = BODY_TOP - target_bottom
        delta = available - base_total
        if delta > 0:
            gaps = [g for g in groups[1:] if g["gap_before"] > 0]
            heads = []
            for g in gaps:
                cap = g["gap_before"] * 1.9
                heads.append(max(cap - g["gap_before"], 0.0))
            total_head = sum(heads)
            if total_head > 0:
                applied = min(delta, total_head)
                for g, head in zip(gaps, heads):
                    g["gap_before"] += applied * (head / total_head)

    # ---- flow layout with clean pagination ----
    state = {"page_started": False, "y": BODY_TOP, "first_on_page": True}

    def new_page():
        if state["page_started"]:
            c.showPage()
        draw_page_top()
        state["y"] = BODY_TOP
        state["first_on_page"] = True
        state["page_started"] = True

    def place_item(item, gap):
        state["y"] -= gap
        item["draw"](state["y"])
        state["y"] -= item["height"]

    def place_group_individually(group):
        items = group["items"]
        for k, item in enumerate(items):
            gap = item.get("gap_before", 0.0) if k > 0 else 0.0
            need = gap + item["height"]
            # Keep a clause glued to its directly following embedded box when
            # both fit together on a fresh page.
            glued_need = need
            if k + 1 < len(items):
                nxt = items[k + 1]
                glued_need = need + nxt.get("gap_before", 0.0) + nxt["height"]
            if state["y"] - glued_need < PAGE_CONT_BOTTOM and not state["first_on_page"]:
                fresh_fits_glued = BODY_TOP - glued_need >= PAGE_CONT_BOTTOM
                if fresh_fits_glued or state["y"] - need < PAGE_CONT_BOTTOM:
                    new_page()
                    gap = 0.0
            place_item(item, gap)
            state["first_on_page"] = False

    new_page()
    for group in groups:
        gap = 0.0 if state["first_on_page"] else group["gap_before"]
        gh = group_height(group)
        limit = PAGE_CONT_BOTTOM
        if group.get("is_summary"):
            limit = SIG_LINE_Y + SIGN_MIN
        fits = state["y"] - (gap + gh) >= limit
        if not fits:
            fresh_fits = BODY_TOP - gh >= limit
            if not state["first_on_page"] and fresh_fits:
                new_page()
                gap = 0.0
            elif not fresh_fits:
                place_group_individually(group)
                continue
        place_item_group = group
        state["y"] -= gap
        for k, item in enumerate(place_item_group["items"]):
            if k > 0:
                state["y"] -= item.get("gap_before", 0.0)
            item["draw"](state["y"])
            state["y"] -= item["height"]
        state["first_on_page"] = False

    # ---- signatures anchored cleanly above the footer ----
    if state["y"] < SIG_LINE_Y + SIGN_MIN:
        new_page()

    sig_blocks = signatures or [
        {
            "id": "left",
            "caption": "(Signature of the bill certifying authority)",
            "designation": "",
            "office": "",
        },
        {
            "id": "right",
            "caption": "(Signature of the Controlling Officer)",
            "designation": "",
            "office": "",
        },
    ]
    count = len(sig_blocks)
    gap = 32.0
    block_w = (CONTENT_W - gap * (count - 1)) / max(count, 1)
    if block_w < 90.0:
        gap = 14.0
        block_w = (CONTENT_W - gap * (count - 1)) / max(count, 1)
    for si, sig in enumerate(sig_blocks):
        x0 = CONTENT_L + si * (block_w + gap)
        x1 = x0 + block_w
        cx = (x0 + x1) / 2.0
        c.setStrokeColor(teal)
        c.setLineWidth(1.1)
        c.line(x0, SIG_LINE_Y, x1, SIG_LINE_Y)
        ty = SIG_LINE_Y - 13.5
        caption = " ".join(str(sig.get("caption") or "").split())
        if caption:
            cap_fit = fit(caption, body_font, 8.0, block_w, 6.0)
            c.setFillColor(muted)
            c.setFont(body_font, cap_fit)
            c.drawCentredString(cx, ty, caption)
            ty -= 12.5
        designation = " ".join(str(sig.get("designation") or "").split())
        if designation:
            des_fit = fit(designation, serif_bold, 10.0, block_w, 7.2)
            c.setFillColor(ink)
            c.setFont(serif_bold, des_fit)
            c.drawCentredString(cx, ty, designation)
            ty -= 12.0
        office = str(sig.get("office") or "")
        office_lines = [ln.strip() for ln in office.splitlines() if ln.strip()]
        cleaned_office_lines = []
        for ln in office_lines:
            parts = ln.upper().replace("W.B.S.E.D.C.L.", "WBSEDCL").split()
            kept = []
            seen_org = False
            for tok in parts:
                if tok == "WBSEDCL":
                    if seen_org:
                        continue
                    seen_org = True
                    kept.append("W.B.S.E.D.C.L.")
                else:
                    kept.append(tok)
            cleaned_office_lines.append(" ".join(kept))
        if cleaned_office_lines:
            for ln in cleaned_office_lines[:2]:
                off_fit = fit(ln, body_font, 8.4, block_w, 6.4)
                c.setFillColor(muted)
                c.setFont(body_font, off_fit)
                c.drawCentredString(cx, ty, ln)
                ty -= 11.0

    c.showPage()
    c.save()
    buf.seek(0)
    return buf


def _dom_qty(value, unit=""):
    """Format quantities: 3 decimals for fractional units, plain integers for counts."""
    if value in (None, ""):
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if abs(number) < 1e-9:
        return "0"
    unit_key = (unit or "").strip().upper()
    integer_units = {"NOS", "NO", "NOS.", "SET", "SETS", "EA", "EACH", "JOB", "LS", "LOT", "PAIR", "KG"}
    if unit_key in integer_units or abs(number - round(number)) < 1e-9:
        return str(int(round(number)))
    return f"{number:.3f}"


def build_details_of_measurement_pdf(payload):
    generated = payload.get("generated") or datetime.now()
    generated_text = generated.strftime("%d-%m-%Y %H:%M") if hasattr(generated, "strftime") else str(generated)
    page_w, page_h = A4
    teal = colors.HexColor("#0F3D34")
    teal_soft = colors.HexColor("#E6F0EE")
    ink = colors.HexColor("#12211F")
    muted = colors.HexColor("#4A5D59")
    grid = colors.HexColor("#C9D6D2")
    alt = colors.HexColor("#F6FAF9")
    foot_muted = colors.HexColor("#555555")
    DASH = "\u2013"
    body_font = "InvUnicode" if _UNICODE_FONT_READY else "Helvetica"
    bold_font = "InvUnicodeBold" if _UNICODE_FONT_READY else "Helvetica-Bold"
    serif_bold = "Times-Bold"

    def val(key, fallback=""):
        text = " ".join(str(payload.get(key) or "").split())
        return text or fallback

    order_no = val("order_number")
    order_date = val("order_date")
    po_no = val("po_number")
    po_date = val("po_date")
    division = val("division_line")
    scheme = val("scheme_line")
    work_name = val("work_name")
    agency = val("agency_name", "M/S I. S. ENTERPRISE")
    client = val("client_name", "W.B.S.E.D.C.L.")
    items = payload.get("items") or []
    show_middle = bool(payload.get("show_middle"))
    sigs = payload.get("signatures") if isinstance(payload.get("signatures"), dict) else {}

    buf = io.BytesIO()
    c = OfficialCanvas(buf, pagesize=A4, footer_meta={
        "left": 44,
        "right_m": 44,
        "y": 26,
        "rule": False,
        "color": foot_muted,
        "font": body_font,
        "font_size": 7.8,
        "left_text": f"Generated: {generated_text}",
        "center_text": f"Details of Measurement \u00b7 {order_no}" if order_no else "Details of Measurement",
        "right_template": "Page {page} of {total}",
    })
    c.setTitle("DETAILS OF MEASUREMENT")

    FRAME_L, FRAME_R = 36.0, page_w - 36.0
    FRAME_T, FRAME_B = page_h - 30.0, 50.0
    CONTENT_L, CONTENT_R = FRAME_L + 12.0, FRAME_R - 12.0
    CONTENT_W = CONTENT_R - CONTENT_L

    def wrap(text, font, size, width):
        return _smb_wrap(text, font, size, width)

    def fit(text, font, size, width, min_size=6.0):
        _txt, s = _fit_line(text, font, size, width, min_size)
        return s

    def draw_frame():
        c.setFillColor(colors.white)
        c.setStrokeColor(teal)
        c.setLineWidth(1.2)
        c.rect(FRAME_L, FRAME_B, FRAME_R - FRAME_L, FRAME_T - FRAME_B, stroke=1, fill=1)

    def draw_header():
        draw_frame()
        # Compact identity strip
        c.setFillColor(muted)
        c.setFont(body_font, 7.4)
        c.drawString(CONTENT_L, page_h - 46.0, agency)
        c.drawRightString(CONTENT_R, page_h - 46.0, client)
        # Centered title with accent underline
        c.setFillColor(teal)
        c.setFont(serif_bold, 16.5)
        c.drawCentredString((CONTENT_L + CONTENT_R) / 2.0, page_h - 67.5, "DETAILS OF MEASUREMENT")
        title_w = pdfmetrics.stringWidth("DETAILS OF MEASUREMENT", serif_bold, 16.5)
        mid = (CONTENT_L + CONTENT_R) / 2.0
        c.setStrokeColor(teal)
        c.setLineWidth(1.4)
        c.line(mid - title_w / 2.0, page_h - 73.0, mid + title_w / 2.0, page_h - 73.0)
        c.setStrokeColor(grid)
        c.setLineWidth(0.5)
        c.line(CONTENT_L, page_h - 79.0, CONTENT_R, page_h - 79.0)

    # ---- metadata grid geometry ----
    META_LABEL_W = 74.0
    META_ROW_H = 18.0
    META_TOP = page_h - 88.0
    work_label_w = pdfmetrics.stringWidth("Name of Work / Subject", bold_font, 7.0) + 12.0
    work_text_w = CONTENT_W - (6.0 + work_label_w) - 6.0
    work_lines = wrap(work_name, body_font, 8.6, work_text_w) if work_name else [DASH]
    work_row_h = max(META_ROW_H, len(work_lines) * 10.4 + 8.0)
    META_ROWS = (
        (("Order No.", order_no or DASH), ("Order Date", order_date or DASH)),
        (("PO No.", po_no or DASH), ("PO Date", po_date or DASH)),
        (("Division / CCC", division or DASH), ("Scheme / ERP ID", scheme or DASH)),
    )
    meta_height = META_ROW_H * len(META_ROWS) + work_row_h
    META_BOTTOM = META_TOP - meta_height

    def draw_meta_box():
        c.setFillColor(colors.white)
        c.setStrokeColor(teal)
        c.setLineWidth(0.9)
        c.rect(CONTENT_L, META_BOTTOM, CONTENT_W, meta_height, stroke=1, fill=1)
        half = CONTENT_W / 2.0
        # horizontal dividers
        for ri in range(1, len(META_ROWS) + 2):
            y = META_TOP - (ri * META_ROW_H if ri <= len(META_ROWS) else META_ROW_H * len(META_ROWS) + work_row_h)
            if ri == len(META_ROWS) + 1:
                y = META_BOTTOM
            c.setStrokeColor(grid)
            c.setLineWidth(0.5)
            c.line(CONTENT_L, y, CONTENT_R, y)
        for row_i, row in enumerate(META_ROWS):
            y_top = META_TOP - row_i * META_ROW_H
            if row_i == 0:
                pass
            # label/value pairs
            for col_i, (label, value) in enumerate(row):
                x0 = CONTENT_L + col_i * half
                if col_i == 1:
                    c.setStrokeColor(grid)
                    c.setLineWidth(0.5)
                    c.line(x0, y_top, x0, y_top - META_ROW_H)
                c.setFillColor(muted)
                c.setFont(bold_font, 7.0)
                c.drawString(x0 + 6.0, y_top - 11.6, label)
                c.setFillColor(ink)
                label_w = pdfmetrics.stringWidth(label, bold_font, 7.0) + 10.0
                val_x = x0 + 6.0 + label_w
                val_w = x0 + half - 6.0 - val_x
                val_fit = fit(value, body_font, 8.4, val_w)
                c.setFont(body_font, val_fit)
                c.drawString(val_x, y_top - 11.8, value)
        # Name of Work full-width row
        wy_top = META_TOP - META_ROW_H * len(META_ROWS)
        c.setFillColor(muted)
        c.setFont(bold_font, 7.0)
        c.drawString(CONTENT_L + 6.0, wy_top - 11.6, "Name of Work / Subject")
        c.setFillColor(ink)
        c.setFont(body_font, 8.6)
        for li, line in enumerate(work_lines):
            c.drawString(CONTENT_L + 6.0 + work_label_w, wy_top - 11.6 - li * 10.4, line)

    # ---- table geometry ----
    TABLE_TOP_PAD = 10.0
    HEAD_H = 30.0
    BODY_SIZE = 8.4
    BODY_LEAD = 10.6
    CELL_PAD_X = 4.0
    CELL_PAD_Y = 4.2
    cols = (0.075, 0.36, 0.07, 0.135, 0.15, 0.21)
    col_w = [CONTENT_W * x for x in cols]
    col_x = [CONTENT_L]
    for w in col_w[:-1]:
        col_x.append(col_x[-1] + w)
    TABLE_R = col_x[-1] + col_w[-1]

    def draw_table_header(top):
        c.setFillColor(teal_soft)
        c.setStrokeColor(teal)
        c.setLineWidth(0.6)
        c.rect(CONTENT_L, top - HEAD_H, CONTENT_W, HEAD_H, stroke=1, fill=1)
        heads = (
            ("Sl. No.", "center"),
            ("Brief Description of Work Schedule", "left"),
            ("Unit", "center"),
            ("Qty as per Final PO", "center"),
            ("Measured Quantity", "center"),
            ("Remarks", "left"),
        )
        for ci, (label, align) in enumerate(heads):
            x0, cw = col_x[ci], col_w[ci]
            size = 7.4
            lines = wrap(label, bold_font, size, cw - 6.0)
            lh = 8.6
            block_h = len(lines) * lh
            ly = top - (HEAD_H - block_h) / 2.0 - (lh - size) / 2.0 - size * 0.2
            c.setFillColor(teal)
            c.setFont(bold_font, size)
            for li, ln in enumerate(lines):
                if align == "center":
                    c.drawCentredString(x0 + cw / 2.0, ly - li * lh, ln)
                else:
                    c.drawString(x0 + 4.0, ly - li * lh, ln)
            if ci > 0:
                c.setStrokeColor(teal)
                c.setLineWidth(0.45)
                c.line(x0, top - HEAD_H, x0, top)

    def row_lines(item):
        desc = str(item.get("description") or "").strip()
        rem = str(item.get("remarks") or "").strip()
        desc_lines = wrap(desc, body_font, BODY_SIZE, col_w[1] - CELL_PAD_X * 2) if desc else [""]
        rem_lines = wrap(rem, body_font, BODY_SIZE, col_w[5] - CELL_PAD_X * 2) if rem else [""]
        return desc_lines, rem_lines

    def row_height(item):
        d_lines, r_lines = row_lines(item)
        return max(len(d_lines), len(r_lines), 1) * BODY_LEAD + CELL_PAD_Y * 2

    def draw_row(top, item, idx, shaded):
        dl, rl = row_lines(item)
        rh = max(len(dl), len(rl), 1) * BODY_LEAD + CELL_PAD_Y * 2
        c.setFillColor(alt if shaded else colors.white)
        c.setStrokeColor(grid)
        c.setLineWidth(0.5)
        c.rect(CONTENT_L, top - rh, CONTENT_W, rh, stroke=1, fill=1)
        for ci in range(len(cols) - 1):
            c.setStrokeColor(grid)
            c.setLineWidth(0.45)
            c.line(col_x[ci + 1], top - rh, col_x[ci + 1], top)
        c.setFillColor(ink)
        # Sl. No.
        c.setFont(body_font, BODY_SIZE)
        c.drawCentredString(col_x[0] + col_w[0] / 2.0, top - CELL_PAD_Y - BODY_SIZE * 0.82, str(item.get("item_no") or idx))
        # Description
        for li, ln in enumerate(dl):
            if ln:
                c.drawString(col_x[1] + CELL_PAD_X, top - CELL_PAD_Y - BODY_SIZE * 0.82 - li * BODY_LEAD, ln)
        # Unit
        unit = str(item.get("unit") or "").strip()
        c.drawCentredString(col_x[2] + col_w[2] / 2.0, top - CELL_PAD_Y - BODY_SIZE * 0.82, unit)
        # Final PO qty
        po_text = _dom_qty(item.get("po_qty"), unit)
        c.setFont(bold_font, BODY_SIZE)
        c.drawRightString(col_x[3] + col_w[3] - CELL_PAD_X, top - CELL_PAD_Y - BODY_SIZE * 0.82, po_text)
        # Measured qty
        measured = _dom_qty(item.get("measured_qty"), unit)
        c.setFont(body_font, BODY_SIZE)
        c.drawRightString(col_x[4] + col_w[4] - CELL_PAD_X, top - CELL_PAD_Y - BODY_SIZE * 0.82, measured)
        # Remarks
        for li, ln in enumerate(rl):
            if ln:
                c.drawString(col_x[5] + CELL_PAD_X, top - CELL_PAD_Y - BODY_SIZE * 0.82 - li * BODY_LEAD, ln)
        return rh

    # ---- signatures (anchored near page bottom) ----
    SIG_LINE_Y = FRAME_B + 74.0
    SIGN_MIN = 48.0

    def sig_blocks():
        blocks = []
        left = sigs.get("left") or {}
        right = sigs.get("right") or {}
        middle = sigs.get("middle") or {}
        blocks.append(("left", left))
        if show_middle:
            blocks.append(("middle", middle))
        blocks.append(("right", right))
        return blocks

    def wrap_sig_lines(block, width):
        lines = []
        caption = str(block.get("caption") or "").strip()
        org = str(block.get("org") or "").strip()
        designation = str(block.get("designation") or "").strip()
        name = str(block.get("name") or "").strip()
        office = str(block.get("office") or "").strip()
        date_line = bool(block.get("date_line"))
        if org:
            lines.append(("org", org))
        if name:
            lines.append(("name", name))
        if designation:
            lines.append(("org", designation))
        if office:
            lines.append(("org", office))
        if caption:
            lines.append(("caption", caption))
        if date_line:
            lines.append(("date", "Date: ____________________"))
        out = []
        for kind, text in lines:
            font = bold_font if kind in ("org", "name") else body_font
            size = 8.6 if kind in ("org", "name") else 7.6
            for ln in wrap(text, font, size, width):
                out.append((kind, ln, font, size))
        return out

    def draw_signatures():
        blocks = sig_blocks()
        n = len(blocks)
        gap = 18.0
        col_w_sig = (CONTENT_W - gap * (n - 1)) / n
        prepared = []
        max_h = 0.0
        for bid, block in blocks:
            wrapped = wrap_sig_lines(block, col_w_sig - 10.0)
            block_h = 12.0
            for _kind, _ln, _font, size in wrapped:
                block_h += size + 2.2
            max_h = max(max_h, block_h)
            prepared.append((bid, wrapped))
        # Anchor the signature group near the lower portion but never past the frame.
        line_y = max(SIG_LINE_Y, FRAME_B + 14.0 + max_h)
        line_y = min(line_y, FRAME_T - 80.0)
        for bi, (_bid, wrapped) in enumerate(prepared):
            x0 = CONTENT_L + bi * (col_w_sig + gap)
            line_w = min(col_w_sig - 12.0, 170.0)
            lx = x0 + (col_w_sig - line_w) / 2.0
            c.setStrokeColor(ink)
            c.setLineWidth(0.9)
            c.line(lx, line_y, lx + line_w, line_y)
            ty = line_y - 12.0
            for kind, ln, font, size in wrapped:
                c.setFillColor(ink if kind in ("org", "name") else muted)
                c.setFont(font, size)
                c.drawCentredString(x0 + col_w_sig / 2.0, ty, ln)
                ty -= size + 2.2

    def draw_summary_strip(top):
        strip_h = 22.0
        c.setFillColor(teal_soft)
        c.setStrokeColor(teal)
        c.setLineWidth(0.7)
        c.rect(CONTENT_L, top - strip_h, CONTENT_W, strip_h, stroke=1, fill=1)
        c.setFillColor(teal)
        c.setFont(bold_font, 8.2)
        c.drawString(CONTENT_L + 8.0, top - 14.2, f"Total Items: {len(items)}")
        c.setFont(body_font, 7.6)
        c.drawRightString(CONTENT_R - 8.0, top - 14.0, "Details of Measurement \u00b7 Certified measurement record")
        return strip_h

    # ---- page layout loop ----
    state = {"page": 0}

    def start_page():
        state["page"] += 1
        draw_header()
        y = META_TOP
        if state["page"] == 1:
            draw_meta_box()
            y = META_BOTTOM
        y -= TABLE_TOP_PAD
        draw_table_header(y)
        return y - HEAD_H

    new_page = False
    y = start_page()
    SIGN_RESERVE = 150.0
    for idx, item in enumerate(items, start=1):
        rh = row_height(item)
        if y - rh < FRAME_B + 26.0:
            c.showPage()
            y = start_page()
        y -= rh
        draw_row(y + rh, item, idx, idx % 2 == 0)

    if not items:
        c.setFillColor(muted)
        c.setFont(body_font, 8.6)
        c.drawString(CONTENT_L + 4.0, y - 16.0, "No measurement items available for this order.")
        y -= 26.0

    # bottom summary strip pinned after table (flows naturally)
    if y - 30.0 < FRAME_B + SIGN_RESERVE:
        c.showPage()
        y = start_page()
    y -= 8.0
    y -= draw_summary_strip(y)

    # signatures on the last page, anchored near the bottom above the footer
    if y < SIG_LINE_Y + SIGN_MIN + 60.0:
        # If remaining space is tight, start a fresh page so signatures never clip.
        pass
    draw_signatures()

    c.showPage()
    c.save()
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


def _register_invoice_unicode_font():
    candidates = [
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        (str(Path(__file__).resolve().parent / "fonts" / "DejaVuSans.ttf"), str(Path(__file__).resolve().parent / "fonts" / "DejaVuSans-Bold.ttf")),
    ]
    for regular, bold in candidates:
        if "InvUnicode" in pdfmetrics.getRegisteredFontNames():
            return True
        if not Path(regular).exists():
            continue
        try:
            pdfmetrics.registerFont(TTFont("InvUnicode", regular))
            if Path(bold).exists():
                pdfmetrics.registerFont(TTFont("InvUnicodeBold", bold))
            else:
                pdfmetrics.registerFont(TTFont("InvUnicodeBold", regular))
            return True
        except Exception:
            continue
    return False


_UNICODE_FONT_READY = _register_invoice_unicode_font()
INVOICE_INK = pt.INK
INVOICE_MUTED = pt.MUTED
INVOICE_DEEP = pt.TEAL
INVOICE_TEAL = pt.TEAL
INVOICE_AMBER = pt.TEAL
INVOICE_AMBER_SOFT = pt.TEAL_SOFT
INVOICE_TINT = pt.TEAL_SOFT
INVOICE_PALE = pt.PAGE
INVOICE_LINE = pt.GRID
INVOICE_TABLE_HEAD = pt.TEAL_SOFT


def _inv_rupee():
    return "₹" if _UNICODE_FONT_READY else "Rs."


def _inv_font(bold=False, unicode_ok=False):
    return "Times-Bold" if bold else "Times-Roman"


# Geometry for the uploaded letterhead: the scanned pad carries a ~48 mm
# header block and a ~20 mm footer strip, so the invoice body starts below the
# header and ends above the footer. Overridable per payload for other pads.
PAD_TOP_RESERVE = 138.0
PAD_BOTTOM_MARGIN = 78.0


def _render_pdf_first_page_png(path, dpi=300):
    """Rasterise page 1 of a PDF pad to a crisp PNG for use as a letterhead layer.

    Returns None when the pad genuinely cannot be read, logging the reason so a
    broken letterhead is never confused with "no pad configured".
    """
    log = logging.getLogger(__name__)
    try:
        import pymupdf
    except Exception as exc:  # noqa: BLE001
        log.error("Tax invoice letterhead: PyMuPDF unavailable (%s): %s", path, exc)
        return None
    if not path or not Path(path).is_file():
        log.error("Tax invoice letterhead: PDF pad file not found: %s", path)
        return None
    try:
        doc = pymupdf.open(path)
    except Exception as exc:  # noqa: BLE001
        log.error("Tax invoice letterhead: cannot open PDF pad %s: %s", path, exc)
        return None
    try:
        if getattr(doc, "page_count", 0) < 1:
            log.error("Tax invoice letterhead: PDF pad has no pages: %s", path)
            return None
        page = doc.load_page(0)
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        return pix.tobytes("png")
    except Exception as exc:  # noqa: BLE001
        log.error("Tax invoice letterhead: cannot rasterise PDF pad %s: %s", path, exc)
        return None
    finally:
        try:
            doc.close()
        except Exception:
            pass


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
    pad_path = str(payload.get("company_pad_path") or "").strip()
    pad_is_pdf = pad_path.lower().endswith(".pdf")
    pad_error = ""
    pad_png_bytes = None
    if pad_path:
        if not Path(pad_path).is_file():
            pad_error = f"Letterhead file is missing on disk ({Path(pad_path).name})."
            logging.getLogger(__name__).error("Tax invoice letterhead: configured file not found: %s", pad_path)
        elif pad_is_pdf:
            pad_png_bytes = _render_pdf_first_page_png(pad_path)
            if not pad_png_bytes:
                pad_error = f"Letterhead PDF could not be rendered ({Path(pad_path).name})."
        else:
            try:
                probe = ImageReader(pad_path)
                if not probe.getSize()[0]:
                    pad_error = f"Letterhead image is unreadable ({Path(pad_path).name})."
            except Exception as exc:  # noqa: BLE001
                pad_error = f"Letterhead image could not be read ({Path(pad_path).name})."
                logging.getLogger(__name__).error("Tax invoice letterhead: cannot read %s: %s", pad_path, exc)
    pad_active = bool(pad_path and not pad_error)
    pdf_pad_drawn = False
    c = OfficialCanvas(buf, pagesize=A4, footer_meta={
        **_bill_footer_meta("GST TAX INVOICE", generated_text, payload, left=22, right_m=22),
        "rule": False,
        "left_text": "",
        "center_text": "",
        "right_template": "GST TAX INVOICE   |   {order_part}Page {page} of {total}",
    })
    c.setTitle(inv_title)
    page_w, page_h = A4
    left = 22
    right = page_w - 22
    top = page_h - 18
    bottom = 36
    usable = right - left
    page_no = {"n": 0}

    def draw_pdf_pad():
        if not pad_png_bytes:
            return False
        try:
            c.drawImage(
                ImageReader(io.BytesIO(pad_png_bytes)),
                0, 0, width=page_w, height=page_h,
                preserveAspectRatio=False, mask="auto",
            )
            return True
        except Exception:
            return False

    pad_top_reserve = float(payload.get("company_pad_top_reserve") or PAD_TOP_RESERVE)
    pad_bottom_margin = float(payload.get("company_pad_bottom_margin") or PAD_BOTTOM_MARGIN)
    if draw_pdf_pad():
        pdf_pad_drawn = True
        # Uploaded pad occupies ~48 mm at the top and ~20 mm at the bottom:
        # push the body below the letterhead and keep the footer above the pad.
        bottom = pad_bottom_margin
        c._footer_meta = {**c._footer_meta, "y": 62.0}

    sl_w, hsn_w, unit_w, rate_w, qty_w = 24, 32, 26, 48, 24
    amt_w, gst_r_w, gst_a_w = 56, 32, 54
    product_w = usable - (sl_w + hsn_w + unit_w + rate_w + qty_w + amt_w + gst_r_w + gst_a_w + gst_r_w + gst_a_w)
    widths = [sl_w, product_w, hsn_w, unit_w, rate_w, qty_w, amt_w, gst_r_w, gst_a_w, gst_r_w, gst_a_w]
    xs = [left]
    for w in widths[:-1]:
        xs.append(xs[-1] + w)

    row_fs = 8.2
    row_lead = 9.2
    row_pad_top, row_pad_bottom = 2.4, 1.4
    row_min_h = 12.8
    thead_h = 31
    party_head_h = 18
    party_lead_b, party_lead_n = 8.4, 8.2
    party_gap_y = 0.4
    party_bottom_pad = 1.8
    body_top_gap = 5.0
    body_bottom_pad = 5.0
    meta_step = 9.4
    subject_fs, subject_lead = 7.4, 8.4
    total_h = 18
    panel_h = 90
    words_h = 16
    sign_h = 40
    gap_section = 3
    gap_total_panel = 6
    gap_panel_words = 4
    gap_words_sign = 4
    tail_reserve = total_h + gap_total_panel + panel_h + gap_panel_words + words_h + gap_words_sign + sign_h

    def set_ink(color=None):
        c.setFillColor(color or INVOICE_INK)
        c.setStrokeColor(color or INVOICE_INK)

    def text(x, y, value, font="Times-Roman", size=8, align="left", color=None):
        val = "" if value is None else str(value)
        run_font = font
        if "₹" in val and _UNICODE_FONT_READY:
            run_font = "InvUnicodeBold" if "Bold" in font else "InvUnicode"
        c.setFont(run_font, size)
        c.setFillColor(color or INVOICE_INK)
        if align == "right":
            c.drawRightString(x, y, val)
        elif align == "center":
            c.drawCentredString(x, y, val)
        else:
            c.drawString(x, y, val)

    def wrapped(value, font, size, width):
        return _mb_wrap(value, font, size, width)

    def draw_wrapped(x, y, value, font, size, width, leading=None, align="left", color=None):
        leading = leading or (size + 1.8)
        lines = wrapped(value, font, size, width)
        for i, line in enumerate(lines):
            if align == "center":
                text(x + width / 2, y - i * leading, line, font=font, size=size, align="center", color=color)
            elif align == "right":
                text(x + width, y - i * leading, line, font=font, size=size, align="right", color=color)
            else:
                text(x, y - i * leading, line, font=font, size=size, color=color)
        return len(lines) * leading

    def fill_rect(x1, y1, x2, y2, color, radius=0):
        c.saveState()
        c.setFillColor(color)
        if radius:
            c.roundRect(x1, y1, x2 - x1, y2 - y1, radius, stroke=0, fill=1)
        else:
            c.rect(x1, y1, x2 - x1, y2 - y1, stroke=0, fill=1)
        c.restoreState()

    def stroke_box(x1, y1, x2, y2, color=None, width=0.6, radius=0):
        c.saveState()
        c.setStrokeColor(color or INVOICE_LINE)
        c.setLineWidth(width)
        if radius:
            c.roundRect(x1, y1, x2 - x1, y2 - y1, radius, stroke=1, fill=0)
        else:
            c.rect(x1, y1, x2 - x1, y2 - y1, stroke=1, fill=0)
        c.restoreState()

    def line(x1, y1, x2, y2, color=None, width=0.6):
        c.saveState()
        c.setStrokeColor(color or INVOICE_LINE)
        c.setLineWidth(width)
        c.line(x1, y1, x2, y2)
        c.restoreState()

    def pill(x, y, w, h, label, fill_color, stroke_color=None, text_color=None, font=None, size=7, radius=None):
        c.saveState()
        c.setFillColor(fill_color)
        if stroke_color:
            c.setStrokeColor(stroke_color)
            c.setLineWidth(0.7)
        c.roundRect(x, y, w, h, radius if radius is not None else h / 2, stroke=1 if stroke_color else 0, fill=1)
        c.restoreState()
        text(x + w / 2, y + h / 2 - size * 0.35, label, font=font or _inv_font(True), size=size, align="center", color=text_color or INVOICE_INK)

    def company_initial(name):
        words = "".join(ch if (ch.isalnum() or ch == " ") else " " for ch in (name or "")).split()
        while len(words) > 1 and words[0].upper() in ("M", "S", "MS", "AND"):
            words.pop(0)
        words = [w for w in words if w.upper() != "AND"]
        if not words:
            return "IS"
        if len(words) >= 2:
            return (words[0][0] + words[1][0]).upper()
        return words[0][:2].upper()

    def draw_brand_header(y):
        name = (payload.get("supplier_name") or "").strip()
        tagline = (payload.get("supplier_tagline") or "").strip()
        addr = (payload.get("supplier_address") or "").strip()
        gstin = (payload.get("supplier_gstin") or "").strip()
        pan = (payload.get("supplier_pan") or "").strip()

        badge_x, badge_y, badge_w, badge_h = left, y - 74, 68, 76
        fill_rect(badge_x, badge_y, badge_x + badge_w, badge_y + badge_h, colors.white, radius=10)
        stroke_box(badge_x, badge_y, badge_x + badge_w, badge_y + badge_h, INVOICE_TEAL, width=1.2, radius=10)
        stroke_box(badge_x + 5, badge_y + 5, badge_x + badge_w - 5, badge_y + badge_h - 5, INVOICE_LINE, width=0.6, radius=6)
        text(badge_x + badge_w / 2, badge_y + 42, company_initial(name), font=_inv_font(True), size=22, align="center", color=INVOICE_DEEP)
        text(badge_x + badge_w / 2, badge_y + 18, "ESTD.", font=_inv_font(True), size=5.5, align="center", color=INVOICE_MUTED)

        name_x = badge_x + badge_w + 14
        name_w = 258
        text(name_x, y - 22, name, font=_inv_font(True), size=21.5, color=INVOICE_DEEP)
        if tagline:
            draw_wrapped(name_x, y - 40, tagline, "Times-Roman", 9.2, name_w, 11.2, color=INVOICE_MUTED)

        reg_w = 164
        reg_x = right - reg_w
        fill_rect(reg_x, y - 84, right, y - 16, INVOICE_TINT, radius=7)
        stroke_box(reg_x, y - 84, right, y - 16, INVOICE_TEAL, width=0.8, radius=7)
        text(reg_x + 11, y - 30, "TAX & STATUTORY REGISTRATION", font=_inv_font(True), size=6.6, color=INVOICE_MUTED)
        if gstin:
            text(reg_x + 11, y - 46, f"GSTIN : {gstin}", font=_inv_font(True), size=9.4, color=INVOICE_INK)
        if pan:
            text(reg_x + 11, y - 61, f"PAN : {pan}", font=_inv_font(True), size=9.4, color=INVOICE_INK)
        line(reg_x, y - 16, right, y - 16, INVOICE_TEAL, width=2)

        addr_top = y - 84
        fill_rect(left, addr_top - 20, right, addr_top, INVOICE_TINT, radius=5)
        line(left, addr_top, right, addr_top, INVOICE_TEAL, width=1.6)
        line(left, addr_top - 20, right, addr_top - 20, INVOICE_AMBER, width=1.4)
        if addr:
            draw_wrapped(left, addr_top - 13.5, addr, "Times-Roman", 9.2, usable, 11.2, align="center", color=INVOICE_INK)
        return addr_top - 25

    def draw_title_bar(y):
        h = 26
        fill_rect(left, y - h, right, y, INVOICE_TINT, radius=5)
        stroke_box(left, y - h, right, y, INVOICE_TEAL, width=0.9, radius=5)
        fill_rect(left, y - h, left + 4, y, INVOICE_TEAL)
        text(left + 14, y - h / 2 - 4.2, "GST TAX INVOICE", font=_inv_font(True), size=12.5, color=INVOICE_TEAL)
        order = (payload.get("order_number") or "").strip()
        if order:
            text(right - 12, y - h / 2 - 4, f"Order No.: {order}", font=_inv_font(True), size=8.6, align="right", color=INVOICE_INK)
        return y - h

    party_pad_x = 8

    def _clean_optional(value):
        text_value = "" if value is None else str(value).strip()
        if text_value in ("", "-", "—", "–"):
            return ""
        return text_value

    def _optional_pair(label, left_val, right_val):
        left_val = _clean_optional(left_val)
        right_val = _clean_optional(right_val)
        if not left_val and not right_val:
            return None
        if left_val and right_val:
            return (f"{label} No. / Date", f"{left_val} / {right_val}")
        if left_val:
            return (f"{label} No.", left_val)
        return (f"{label} Date", right_val)

    def _build_meta_rows():
        rows = []
        inv_no = _clean_optional(payload.get("invoice_number")) or ("DRAFT" if payload.get("draft") else "")
        rows.append(("Invoice No.", inv_no or "—"))
        for label, key in (
            ("Invoice Date", "invoice_date"),
            ("PO No.", "po_number"),
            ("PO Date", "po_date"),
        ):
            rows.append((label, _clean_optional(payload.get(key)) or "—"))
        pair = _optional_pair("LOI", payload.get("loi_number"), payload.get("loi_date"))
        if pair:
            rows.append(pair)
        memo_no = _clean_optional(payload.get("memo_number"))
        if memo_no:
            rows.append(("Memo No.", memo_no))
        memo_date = _clean_optional(payload.get("memo_date"))
        if memo_date:
            rows.append(("Memo Date", memo_date))
        for label, key in (
            ("Commencement", "commencement_date"),
            ("Completion", "completion_date"),
        ):
            rows.append((label, _clean_optional(payload.get(key)) or "—"))
        pair = _optional_pair("Way Bill", payload.get("way_bill_no"), payload.get("way_bill_date"))
        if pair:
            rows.append(pair)
        pair = _optional_pair("Challan", payload.get("challan_no"), payload.get("challan_date"))
        if pair:
            rows.append(pair)
        return rows

    def party_entries(prefix):
        org = payload.get(prefix + "_org") or ""
        short = payload.get(prefix + "_short") or ""
        head = " ".join(p for p in [org, short] if p).strip()
        raw = [
            (None, payload.get(prefix + "_name") or "", True),
            ("Address", head, False, " - "),
            (None, payload.get(prefix + "_address") or "", False),
            ("Tel: ", payload.get(prefix + "_phone") or "", False, ""),
            ("Email: ", payload.get(prefix + "_email") or "", False, ""),
            ("GST/UID: ", payload.get(prefix + "_gstin") or "", False, ""),
            ("PAN: ", payload.get(prefix + "_pan") or "", False, ""),
        ]
        entries = []
        for entry in raw:
            label, value, bold = entry[0], entry[1], entry[2]
            sep = entry[3] if len(entry) > 3 else ": "
            value = "" if value is None else str(value).strip()
            if label and label not in ("Address",) and not value:
                continue
            content = f"{label}{sep}{value}" if (label and sep is not None) else value
            if content:
                entries.append((content, bold))
        return entries

    def _font_ascent(font, size):
        try:
            return pdfmetrics.getAscent(font, size)
        except Exception:  # noqa: BLE001
            return size * 0.72

    def _font_descent(font, size):
        try:
            return abs(pdfmetrics.getDescent(font, size))
        except Exception:  # noqa: BLE001
            return size * 0.22

    meta_label_font = "Times-Roman"
    meta_label_size = 7.4
    meta_value_font = _inv_font(True)
    meta_value_size = 7.6
    meta_ascent = max(
        _font_ascent(meta_label_font, meta_label_size),
        _font_ascent(meta_value_font, meta_value_size),
    )
    meta_descent = max(
        _font_descent(meta_label_font, meta_label_size),
        _font_descent(meta_value_font, meta_value_size),
    )

    def party_entries_height(entries, width):
        if not entries:
            return party_head_h + body_top_gap + body_bottom_pad
        first_bold = bool(entries[0][1])
        first_font = _inv_font(True) if first_bold else "Times-Roman"
        first_size = 8.5 if first_bold else 7.9
        baseline = body_top_gap + _font_ascent(first_font, first_size)
        last_font = first_font
        last_size = first_size
        for content, bold in entries:
            font = _inv_font(True) if bold else "Times-Roman"
            size = 8.5 if bold else 7.9
            lead = party_lead_b if bold else party_lead_n
            lines = wrapped(content, font, size, width)
            n = max(1, len(lines))
            last_baseline = baseline + (n - 1) * lead
            baseline = last_baseline + lead + party_gap_y
            last_font, last_size = font, size
        reach = (last_baseline + _font_descent(last_font, last_size))
        return party_head_h + reach + body_bottom_pad

    def draw_party_box(x, y, width, title, entries, bottom_y):
        stroke_box(x, bottom_y, x + width, y, INVOICE_TEAL, width=0.8, radius=4)
        fill_rect(x, y - party_head_h, x + width, y, INVOICE_TINT, radius=4)
        fill_rect(x, y - party_head_h, x + width, y - party_head_h + 5, INVOICE_TINT)
        divider = y - party_head_h
        line(x + 2, divider, x + width - 2, divider, INVOICE_AMBER, width=1.4)
        text(x + party_pad_x, y - 12.4, title, font=_inv_font(True), size=8.1 if len(title) > 30 else 8.3, color=INVOICE_DEEP)
        baseline = divider - body_top_gap
        if entries:
            first_bold = bool(entries[0][1])
            first_font = _inv_font(True) if first_bold else "Times-Roman"
            first_size = 8.5 if first_bold else 7.9
            baseline -= _font_ascent(first_font, first_size)
        for content, bold in entries:
            font = _inv_font(True) if bold else "Times-Roman"
            size = 8.5 if bold else 7.9
            lead = party_lead_b if bold else party_lead_n
            lines = wrapped(content, font, size, width - 16)
            n = max(1, len(lines))
            draw_wrapped(x + party_pad_x, baseline, content, font, size, width - 16, lead)
            baseline -= (n - 1) * lead + lead + party_gap_y
        return baseline

    def draw_meta_box(x, y, width, rows, bottom_y):
        stroke_box(x, bottom_y, x + width, y, INVOICE_TEAL, width=0.8, radius=4)
        fill_rect(x, y - party_head_h, x + width, y, INVOICE_TINT, radius=4)
        fill_rect(x, y - party_head_h, x + width, y - party_head_h + 5, INVOICE_TINT)
        divider = y - party_head_h
        line(x + 2, divider, x + width - 2, divider, INVOICE_AMBER, width=1.4)
        text(x + party_pad_x, y - 12.4, "INVOICE & ORDER DETAILS", font=_inv_font(True), size=7.9, color=INVOICE_DEEP)
        baseline = divider - body_top_gap - meta_ascent
        for label, value in rows:
            text(x + party_pad_x, baseline, label, font=meta_label_font, size=meta_label_size, color=INVOICE_MUTED)
            text(x + width - party_pad_x, baseline, value, font=meta_value_font, size=meta_value_size, align="right", color=INVOICE_DEEP)
            baseline -= meta_step
        return baseline

    def draw_subject(y):
        subject = (payload.get("subject") or "").strip()
        lines = wrapped(subject, "Times-Roman", subject_fs, usable - 64) if subject else []
        h = max(20.0, 8 + len(lines) * subject_lead)
        fill_rect(left, y - h, right, y, INVOICE_PALE, radius=4)
        stroke_box(left, y - h, right, y, INVOICE_LINE, width=0.7, radius=4)
        fill_rect(left, y - h, left + 3.5, y, INVOICE_TEAL)
        text(left + 10, y - h / 2 - 2.4, "Subject:", font=_inv_font(True), size=7.9, color=INVOICE_DEEP)
        if lines:
            first_base = y - (h - (len(lines) - 1) * subject_lead) / 2 - 2.0
            draw_wrapped(left + 54, first_base, subject, "Times-Roman", subject_fs, usable - 64, subject_lead, color=INVOICE_INK)
        return y - h

    def draw_table_header(y):
        head_h = thead_h
        y_bot = y - head_h
        fill_rect(left, y_bot, right, y, INVOICE_TABLE_HEAD)
        for x in xs[1:]:
            line(x, y, x, y_bot, INVOICE_LINE, width=0.5)
        line(left, y, right, y, INVOICE_TEAL, width=0.9)
        line(left, y_bot, right, y_bot, INVOICE_TEAL, width=0.9)
        line(left, y, left, y_bot, INVOICE_TEAL, width=0.9)
        line(right, y, right, y_bot, INVOICE_TEAL, width=0.9)
        ink_c = INVOICE_INK
        two_a, two_b = y - 11.6, y - 22.2
        one = y - head_h / 2 - 2.2
        text((xs[0] + xs[1]) / 2, one, "Sl.", font=_inv_font(True), size=7.2, align="center", color=ink_c)
        text((xs[1] + xs[2]) / 2, two_a, "Product /", font=_inv_font(True), size=7.5, align="center", color=ink_c)
        text((xs[1] + xs[2]) / 2, two_b, "Description", font=_inv_font(True), size=7.5, align="center", color=ink_c)
        text((xs[2] + xs[3]) / 2, two_a, "HSN/", font=_inv_font(True), size=7.1, align="center", color=ink_c)
        text((xs[2] + xs[3]) / 2, two_b, "SAC", font=_inv_font(True), size=7.1, align="center", color=ink_c)
        text((xs[3] + xs[4]) / 2, one, "Unit", font=_inv_font(True), size=7.5, align="center", color=ink_c)
        text((xs[4] + xs[5]) / 2, one, f"Rate ({_inv_rupee()})", font=_inv_font(True), size=7.5, align="center", color=ink_c)
        text((xs[5] + xs[6]) / 2, one, "Qty", font=_inv_font(True), size=7.5, align="center", color=ink_c)
        text((xs[6] + xs[7]) / 2, two_a, "Taxable Val.", font=_inv_font(True), size=7.3, align="center", color=ink_c)
        text((xs[6] + xs[7]) / 2, two_b, f"({_inv_rupee()})", font=_inv_font(True), size=7.3, align="center", color=ink_c)
        line(xs[7], y - 16.6, right, y - 16.6, INVOICE_LINE, width=0.6)
        text((xs[7] + xs[9]) / 2, two_a, "CGST", font=_inv_font(True), size=8.0, align="center", color=ink_c)
        text((xs[9] + right) / 2, two_a, "SGST", font=_inv_font(True), size=8.0, align="center", color=ink_c)
        text((xs[7] + xs[8]) / 2, two_b, "%", font=_inv_font(True), size=7.5, align="center", color=ink_c)
        text((xs[8] + xs[9]) / 2, two_b, f"Amt ({_inv_rupee()})", font=_inv_font(True), size=7.3, align="center", color=ink_c)
        text((xs[9] + xs[10]) / 2, two_b, "%", font=_inv_font(True), size=7.5, align="center", color=ink_c)
        text((xs[10] + right) / 2, two_b, f"Amt ({_inv_rupee()})", font=_inv_font(True), size=7.3, align="center", color=ink_c)
        return y_bot

    def item_row_height(item):
        product_lines = wrapped(item.get("product") or "", "Times-Roman", row_fs, product_w - 12)
        return max(row_min_h, row_pad_top + len(product_lines) * row_lead + row_pad_bottom)

    inv_row = {"n": 0}

    def draw_item_row(y, item, row_h):
        y_bot = y - row_h
        inv_row["n"] += 1
        if inv_row["n"] % 2 == 0:
            fill_rect(left, y_bot, right, y, pt.ALT)
        for x in xs[1:]:
            line(x, y, x, y_bot, INVOICE_LINE, width=0.5)
        line(left, y, left, y_bot, INVOICE_TEAL, width=0.7)
        line(right, y, right, y_bot, INVOICE_TEAL, width=0.7)
        line(left, y_bot, right, y_bot, INVOICE_LINE, width=0.5)
        mid = y - row_h / 2 - row_fs * 0.34
        product_lines = wrapped(item.get("product") or "", "Times-Roman", row_fs, product_w - 12)
        block_h = (len(product_lines) - 1) * row_lead + row_fs
        first_base = y - (row_h - block_h) / 2 - row_fs * 0.78
        draw_wrapped(xs[1] + 7, first_base, item.get("product") or "", "Times-Roman", row_fs, product_w - 12, row_lead)
        text((xs[0] + xs[1]) / 2, mid, str(item.get("sl_no") or ""), size=row_fs, align="center")
        hsn = (item.get("hsn_sac") or "").strip() or "—"
        text((xs[2] + xs[3]) / 2, mid, hsn, size=7.7, align="center", color=INVOICE_MUTED)
        text((xs[3] + xs[4]) / 2, mid, item.get("unit") or "", size=row_fs - 0.2, align="center")
        text(xs[5] - 4, mid, _inv_money(item.get("rate")), size=row_fs, align="right")
        text((xs[5] + xs[6]) / 2, mid, _inv_qty(item.get("quantity")), size=row_fs, align="center")
        text(xs[7] - 4, mid, _inv_money(item.get("taxable_amount")), size=row_fs, align="right")
        cgst_rate = _inv_rate_pct(item.get("cgst_rate"))
        sgst_rate = _inv_rate_pct(item.get("sgst_rate"))
        if cgst_rate:
            text((xs[7] + xs[8]) / 2, mid, cgst_rate, size=row_fs - 0.3, align="center", color=INVOICE_MUTED)
        text(xs[9] - 4, mid, _inv_money(item.get("cgst_amount")), size=row_fs, align="right")
        if sgst_rate:
            text((xs[9] + xs[10]) / 2, mid, sgst_rate, size=row_fs - 0.3, align="center", color=INVOICE_MUTED)
        text(right - 4, mid, _inv_money(item.get("sgst_amount")), size=row_fs, align="right")
        return y_bot

    y = top
    pad_drawn = False
    if pdf_pad_drawn:
        y = top - pad_top_reserve
        pad_drawn = True
    elif pad_error:
        pad_drawn = False
    elif pad_path:
        try:
            img = ImageReader(pad_path)
            iw, ih = img.getSize()
            if iw > 0 and ih > 0:
                draw_h = usable * ih / iw
                max_h = 92
                if draw_h > max_h:
                    draw_h = max_h
                    draw_w = draw_h * iw / ih
                else:
                    draw_w = usable
                c.drawImage(img, left + (usable - draw_w) / 2, y - draw_h, width=draw_w, height=draw_h, preserveAspectRatio=True, mask="auto")
                y -= draw_h + 6
                pad_drawn = True
            else:
                pad_error = f"Letterhead image is empty ({Path(pad_path).name})."
        except Exception as exc:  # noqa: BLE001
            pad_error = f"Letterhead image could not be drawn ({Path(pad_path).name})."
            logging.getLogger(__name__).error("Tax invoice letterhead: cannot draw %s: %s", pad_path, exc)
            pad_drawn = False
    if not pad_drawn:
        if pad_error:
            y -= 22.0
        y = draw_brand_header(y)
    y = draw_title_bar(y)

    party_y = y
    bill_lines = party_entries("bill_to")
    ship_lines = party_entries("ship_to")
    meta = _build_meta_rows()

    party_gap = 10
    col_w = (usable - 2 * party_gap) / 3
    x1 = left
    x2 = left + col_w + party_gap
    x3 = left + 2 * (col_w + party_gap)
    bill_h = party_entries_height(bill_lines, col_w - 16)
    ship_h = party_entries_height(ship_lines, col_w - 16)
    meta_rows_h = (len(meta) - 1) * meta_step if meta else 0.0
    meta_h = (
        party_head_h
        + body_top_gap
        + meta_ascent
        + max(0.0, meta_rows_h)
        + (meta_descent if meta else 0.0)
        + body_bottom_pad
    )
    party_h = max(bill_h, ship_h, meta_h, 86.0)
    party_bottom = party_y - party_h
    b1 = draw_party_box(x1, party_y, col_w, "DETAILS OF RECEIVER (BILL TO)", bill_lines, party_bottom)
    b2 = draw_party_box(x2, party_y, col_w, "DETAILS OF CONSIGNEE (SHIPPED TO)", ship_lines, party_bottom)
    b3 = draw_meta_box(x3, party_y, col_w, meta, party_bottom)
    y = party_bottom - gap_section
    y = draw_subject(y) - gap_section
    y = draw_table_header(y)

    def start_continuation_page(show_title=True):
        c.showPage()
        page_no["n"] += 1
        ny = top
        if pdf_pad_drawn:
            draw_pdf_pad()
            ny = top - pad_top_reserve
        if show_title:
            text(page_w / 2, ny - 8, "GST TAX INVOICE (Continued)", font=_inv_font(True), size=10.5, align="center", color=INVOICE_DEEP)
            ny -= 14
        return ny

    if not items:
        row_h = 28
        if y - row_h < bottom + tail_reserve:
            y = start_continuation_page(show_title=False)
            y = draw_table_header(y)
        y = draw_item_row(y, {"product": "No material or service rows"}, row_h)

    row_heights = [item_row_height(item) for item in items]

    # Strict sequential fill-first pagination. No balanced split and no fixed
    # rows-per-page cap: rows are packed in order until the next row physically
    # cannot fit above the safe bottom margin. The closing block (total + bank /
    # cost summary + words + declaration and signature) stays on the same page
    # when it genuinely fits; otherwise only the overflowing closing block is
    # moved to a continuation page (repeating the table header and total row).
    closing_block_h = (
        total_h + gap_total_panel + panel_h + gap_panel_words
        + words_h + gap_words_sign + sign_h
    )

    def next_page():
        nonlocal y
        y = start_continuation_page(show_title=True)
        y = draw_table_header(y)

    for item, row_h in zip(items, row_heights):
        if y - row_h < bottom + 4:
            next_page()
        y = draw_item_row(y, item, row_h)

    # Rows fill the page first. If the closing block cannot follow the last row,
    # start a fresh table page for the closing block only and repeat the header.
    if y - total_h < bottom + 4:
        next_page()
    if y - closing_block_h < bottom:
        y = start_continuation_page(show_title=True)
        y = draw_table_header(y)
    y_bot = y - total_h
    fill_rect(left, y_bot, right, y, INVOICE_TINT)
    for x in xs[1:]:
        line(x, y_bot, x, y, INVOICE_LINE, width=0.5)
    line(left, y_bot, right, y_bot, INVOICE_TEAL, width=1.2)
    line(left, y, right, y, INVOICE_TEAL, width=1.1)
    total_base = y_bot + (total_h - 8.2) / 2 + 1.2
    text(xs[6] - 4, total_base, "TOTAL AMOUNT (Rs.)", font=_inv_font(True), size=7.9, align="right", color=INVOICE_INK)
    text(xs[8] - 4, total_base, _inv_money(taxable), font=_inv_font(True), size=7.9, align="right", color=INVOICE_INK)
    text(xs[9] - 4, total_base, _inv_money(cgst_amount), font=_inv_font(True), size=7.9, align="right", color=INVOICE_INK)
    text(right - 4, total_base, _inv_money(sgst_amount), font=_inv_font(True), size=7.9, align="right", color=INVOICE_INK)
    y = y_bot - gap_total_panel

    bank_right = left + usable * 0.5705
    cost_left = bank_right + 10
    foot_top = y
    foot_bot = y - panel_h
    stroke_box(left, foot_bot, bank_right, foot_top, INVOICE_LINE, width=0.8, radius=4)
    fill_rect(left + 1, foot_top - 16, bank_right - 1, foot_top - 1, INVOICE_TINT)
    fill_rect(left + 1, foot_top - 16, bank_right - 1, foot_top - 13.5, INVOICE_TINT)
    line(left + 2, foot_top - 16, bank_right - 2, foot_top - 16, INVOICE_AMBER, width=1.4)
    text(left + 9, foot_top - 11.3, "BANK DETAILS (NEFT / RTGS PAYMENT)", font=_inv_font(True), size=7.6, color=INVOICE_DEEP)
    fill_rect(left + 1, foot_bot + 1, bank_right - 1, foot_top - 16, INVOICE_PALE)

    bank_rows = [
        ("A/C Holder Name:", payload.get("bank_account_name") or payload.get("supplier_name") or ""),
        ("Bank Name:", payload.get("bank_name") or ""),
        ("Account No.:", payload.get("bank_account_number") or ""),
    ]
    cursor = foot_top - 26
    for label, value in bank_rows:
        text(left + 9, cursor, label, font=_inv_font(True), size=7.2, color=INVOICE_DEEP)
        text(left + 9 + pdfmetrics.stringWidth(label, _inv_font(True), 7.2) + 4, cursor, value, font="Times-Roman", size=7.3, color=INVOICE_INK)
        cursor -= 8.6
    branch_label = "Branch Name:"
    branch_val = payload.get("bank_branch") or ""
    branch_text = f"{branch_label} {branch_val}" if branch_val else ""
    if payload.get("bank_ifsc"):
        branch_text = f"{branch_text}   |   IFSC: {payload.get('bank_ifsc')}" if branch_text else f"IFSC: {payload.get('bank_ifsc')}"
    text(left + 9, cursor, branch_text, font="Times-Roman", size=7.3, color=INVOICE_INK)
    note_top = foot_bot + 32
    line(left + 7, note_top, bank_right - 7, note_top, INVOICE_LINE, width=0.5)
    note_lines = [
        "Kindly communicate invoice details against your payments to",
        "facilitate accounting. For IT-TDS / GST-TDS deduction, if any,",
        "certificate has to be provided along with the payment.",
    ]
    ny = note_top - 7.2
    for nl in note_lines:
        text(left + 9, ny, nl, font="Times-Roman", size=6.6, color=INVOICE_MUTED)
        ny -= 7.2

    stroke_box(cost_left, foot_bot, right, foot_top, INVOICE_LINE, width=0.8, radius=4)
    fill_rect(cost_left + 1, foot_top - 16, right - 1, foot_top - 1, INVOICE_TINT)
    line(cost_left + 2, foot_top - 16, right - 2, foot_top - 16, INVOICE_AMBER, width=1.4)
    text(cost_left + 9, foot_top - 11.3, "COST SUMMARY", font=_inv_font(True), size=7.6, color=INVOICE_DEEP)
    summary = [
        ("Taxable Amount (Rs.)", _inv_money(taxable)),
        ("Tax + GST @ 18%", _inv_money(cgst_amount + sgst_amount + igst_amount)),
        ("Total Amount Including Tax (Rs.)", _inv_money(grand_total)),
        ("Say Amount (Rounded Rs.)", _inv_money(say_amount)),
    ]
    row_heights_cs = [16, 15, 24, 17]
    ry = foot_top - 16
    for i, (label, value) in enumerate(summary):
        rh = row_heights_cs[i]
        if i in (1, 2):
            line(cost_left + 7, ry, right - 7, ry, INVOICE_AMBER if i == 2 else INVOICE_LINE, width=1.2 if i == 2 else 0.5)
        if i == 2:
            fill_rect(cost_left + 1, ry - rh, right - 1, ry, INVOICE_TINT)
        if i >= 2:
            font_l = _inv_font(True)
            font_v = _inv_font(True)
        else:
            font_l = "Times-Roman"
            font_v = _inv_font(True)
        label_size = 7.5 if i < 2 else (6.8 if len(label) > 32 else 7.3)
        text(cost_left + 9, ry - rh / 2 - 2.0, label, font=font_l, size=label_size, color=INVOICE_AMBER if i == 3 else INVOICE_DEEP)
        text(right - 9, ry - rh / 2 - 2.0, value, font=font_v, size=8.2 if i == 2 else 7.8, align="right", color=INVOICE_AMBER if i == 3 else INVOICE_DEEP)
        ry -= rh
    line(cost_left + 7, foot_bot + 1, right - 7, foot_bot + 1, INVOICE_AMBER, width=1.2)

    y = foot_bot - gap_panel_words
    fill_rect(left, y - words_h, right, y, INVOICE_AMBER_SOFT, radius=4)
    words_base = y - words_h + 5.2
    words_label = "Amount Chargeable (in words):"
    text(left + 9, words_base, words_label, font=_inv_font(True), size=7.4, color=INVOICE_DEEP)
    text(left + 9 + pdfmetrics.stringWidth(words_label, _inv_font(True), 7.4) + 6, words_base, amount_words, font=_inv_font(True), size=7.4, color=INVOICE_DEEP)

    sign_h_box = sign_h
    sign_base = bottom + 4 + sign_h_box
    decl_base = sign_base - 3
    declaration = "Declaration: We declare that this invoice shows the actual price of the goods/services described and that all particulars are true and correct."
    draw_wrapped(left, decl_base, declaration, "Times-Roman", 7.0, usable * 0.62, 8.4, color=INVOICE_MUTED)

    sign_x = right - 162
    fill_rect(sign_x, sign_base - sign_h_box, right, sign_base, INVOICE_PALE, radius=4)
    stroke_box(sign_x, sign_base - sign_h_box, right, sign_base, INVOICE_LINE, width=0.7, radius=4)
    supplier_name = payload.get("supplier_name") or ""
    text((sign_x + right) / 2, sign_base - 14, f"For {supplier_name}", font=_inv_font(True), size=7.6, align="center", color=INVOICE_DEEP)
    line(sign_x + 16, sign_base - 27, right - 16, sign_base - 27, INVOICE_INK, width=0.7)
    text((sign_x + right) / 2, sign_base - 36, "Authorised Signatory", font="Times-Roman", size=7.2, align="center", color=INVOICE_INK)

    contact_email = (payload.get("supplier_email") or "").strip()
    contact_phone = (payload.get("supplier_phone") or "").strip()
    if not pad_drawn and (contact_email or contact_phone):
        pill_h = 30
        pill_y = 22
        pill_w = 218
        fill_rect(left - 6, pill_y, left + pill_w, pill_y + pill_h, INVOICE_TINT, radius=5)
        stroke_box(left - 6, pill_y, left + pill_w, pill_y + pill_h, INVOICE_TEAL, width=0.7, radius=5)
        fill_rect(left - 6, pill_y + pill_h - 3, left + 80, pill_y + pill_h, INVOICE_TEAL, radius=1)
        if contact_email:
            text(left + 3, pill_y + 18, f"Email: {contact_email}", font="Times-Roman", size=7.2, color=INVOICE_INK)
        if contact_phone:
            text(left + 3, pill_y + 7, f"Contact No.: {contact_phone}", font="Times-Roman", size=7.2, color=INVOICE_INK)

    if not pad_error and payload.get("company_pad_warning"):
        pad_error = str(payload.get("company_pad_warning"))
    if pad_error and getattr(c, "_pageNumber", 1) == 1:
        warn_w = pdfmetrics.stringWidth(pad_error, _inv_font(True), 7.6)
        c.saveState()
        c.setFillColor(colors.HexColor("#FEF3F2"))
        c.setStrokeColor(colors.HexColor("#B42318"))
        c.setLineWidth(0.7)
        c.roundRect(left, page_h - 40, min(usable, warn_w + 34), 15, 3, stroke=1, fill=1)
        c.setFillColor(colors.HexColor("#B42318"))
        c.setFont(_inv_font(True), 7.6)
        c.drawString(left + 8, page_h - 30.4, f"Letterhead warning: {pad_error}")
        c.restoreState()

    if payload.get("draft"):
        c.saveState()
        c.setFillColor(colors.Color(0.72, 0.72, 0.72, alpha=0.22))
        c.setFont(_inv_font(True), 72)
        c.translate(page_w / 2, page_h / 2)
        c.rotate(38)
        c.drawCentredString(0, 0, "DRAFT")
        c.restoreState()
    c.save()
    buf.seek(0)
    return buf



def _shutdown_work_date(value):
    text = str(value or "").strip()
    if not text:
        return "DD-MM-YYYY"
    if hasattr(value, "strftime"):
        return value.strftime("%d-%m-%Y")
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).strftime("%d-%m-%Y")
        except ValueError:
            continue
    return text


def build_shutdown_form_pdf(payload):
    payload = payload if isinstance(payload, dict) else {}
    generated = payload.get("generated") or datetime.now()
    generated_text = generated.strftime("%d-%m-%Y %H:%M") if hasattr(generated, "strftime") else str(generated)
    raw_doc = payload.get("document") if isinstance(payload.get("document"), dict) else payload
    doc = shutdown_workspace.normalize_document(raw_doc)

    page_w, page_h = A4
    teal = colors.HexColor("#0F3D34")
    teal_soft = colors.HexColor("#E6F0EE")
    alt = colors.HexColor("#F6FAF9")
    grid = colors.HexColor("#C9D6D2")
    ink = colors.HexColor("#12211F")
    muted = colors.HexColor("#4A5D59")
    foot_muted = colors.HexColor("#555555")
    body_font = "InvUnicode" if _UNICODE_FONT_READY else "Helvetica"
    bold_font = "InvUnicodeBold" if _UNICODE_FONT_READY else "Helvetica-Bold"

    workmen_count_raw = re.sub(r"[^\d]", "", str(doc.get("workmen_count") or ""))
    workmen_count = workmen_count_raw[:3] if workmen_count_raw else ""
    count_display = workmen_count.zfill(2) if workmen_count else "00"
    declaration_2 = (doc.get("declaration_2") or "").replace("{count}", count_display)
    location = (doc.get("location") or "").strip()
    location_display = location if location else ("_" * 38)
    rows = [
        ("Name of the Contractor / Agency", (doc.get("contractor_name") or "").strip() or "\u2014"),
        ("Address", (doc.get("address") or "").strip() or "\u2014"),
        ("L.O.I. / E.O. / P.O. No.", (doc.get("loi_no") or "").strip() or "\u2014"),
        ("Name of Work / Subject", (doc.get("subject") or "").strip() or "\u2014"),
        ("Division / Region", (doc.get("division_region") or "").strip() or "\u2014"),
        ("Feeder", (doc.get("feeder") or "").strip() or "\u2014"),
        ("Location", location_display),
        ("Date of Works", _shutdown_work_date(doc.get("date_of_works"))),
        ("Duration of Works", (doc.get("duration") or "").strip() or "\u2014"),
    ]
    recipients = list(doc.get("recipients") or [])

    buf = io.BytesIO()
    c = OfficialCanvas(buf, pagesize=A4, footer_meta={
        "left": 44,
        "right_m": 44,
        "y": 24,
        "rule": False,
        "color": foot_muted,
        "font": body_font,
        "font_size": 7.6,
        "left_text": "Safety Induction Form",
        "center_text": "Shutdown Template",
        "right_template": "Page {page} of {total}",
    })
    c.setTitle("SAFETY INDUCTION FORM")

    FRAME_L, FRAME_R = 36.0, page_w - 36.0
    FRAME_T, FRAME_B = page_h - 30.0, 46.0
    INNER_L, INNER_R = FRAME_L + 16.0, FRAME_R - 16.0
    CONTENT_W = INNER_R - INNER_L
    MID = (INNER_L + INNER_R) / 2.0

    def render(scale, canvas, gap_extra=0.0):
        s = scale

        def txt(x, y, value, font, size, align="left", color=None):
            if canvas is None or not value:
                return
            canvas.setFont(font, size)
            canvas.setFillColor(color or ink)
            if align == "center":
                canvas.drawCentredString(x, y, value)
            elif align == "right":
                canvas.drawRightString(x, y, value)
            else:
                canvas.drawString(x, y, value)

        def rule(x1, y, x2, color=None, width=0.5):
            if canvas is None:
                return
            canvas.setStrokeColor(color or grid)
            canvas.setLineWidth(width)
            canvas.line(x1, y, x2, y)

        def draw_lines(x, top, lines, font, size, leading, align="left", color=None):
            for i, ln in enumerate(lines):
                if not ln:
                    continue
                txt(x, top - size * 0.82 - i * leading, ln, font, size, align=align, color=color)
            return top - len(lines) * leading

        y = FRAME_T - 12.0

        org_lines = _smb_wrap(doc.get("org_line") or "", bold_font, 9.8 * s, CONTENT_W - 12.0)
        y = draw_lines(MID, y, org_lines, bold_font, 9.8 * s, 11.4 * s, align="center", color=teal)
        if (doc.get("org_subline") or "").strip():
            sub_lines = _smb_wrap(doc["org_subline"], body_font, 7.5 * s, CONTENT_W - 20.0)
            y = draw_lines(MID, y, sub_lines, body_font, 7.5 * s, 8.9 * s, align="center", color=muted)
        for key in ("office_line1", "office_line2"):
            office_text = (doc.get(key) or "").strip()
            if not office_text:
                continue
            office_lines = _smb_wrap(office_text, body_font, 8.1 * s, CONTENT_W - 24.0)
            y = draw_lines(MID, y, office_lines, body_font, 8.1 * s, 9.7 * s, align="center", color=ink)
        y -= 1.0 * s
        title_size = 15.5 * s
        title_lines = _smb_wrap(doc.get("form_title") or "SAFETY INDUCTION FORM", bold_font, title_size, CONTENT_W - 24.0)
        y = draw_lines(MID, y, title_lines, bold_font, title_size, title_size * 1.2, align="center", color=teal)
        if title_lines:
            last_w = pdfmetrics.stringWidth(title_lines[-1], bold_font, title_size)
            half = min(last_w, CONTENT_W - 24.0) / 2.0
            rule(MID - half, y - 2.2 * s, MID + half, color=teal, width=1.15)
            y -= 5.4 * s
        if (doc.get("form_subtitle") or "").strip():
            subtitle_lines = _smb_wrap(doc["form_subtitle"], body_font, 7.8 * s, CONTENT_W - 24.0)
            y = draw_lines(MID, y, subtitle_lines, body_font, 7.8 * s, 9.4 * s, align="center", color=muted)
        y -= 6.5 * s
        rule(INNER_L, y, INNER_R, color=grid, width=0.6)
        y -= 7.0 * s + gap_extra

        # ---- 1-9 particulars table ----
        num_w = 26.0 * s
        label_w = 150.0 * s
        value_w = CONTENT_W - num_w - label_w
        pad_x = 5.0 * s
        pad_y = 4.2 * s
        body_sz = 8.5 * s
        lead = 10.4 * s
        header_sz = 7.5 * s
        header_h = 16.5 * s
        table_top = y

        if canvas is not None:
            canvas.setFillColor(teal_soft)
            canvas.rect(INNER_L, y - header_h, CONTENT_W, header_h, stroke=0, fill=1)
        header_base = y - header_h / 2.0 - header_sz * 0.33
        txt(INNER_L + num_w / 2.0, header_base, "Sl. No.", bold_font, header_sz, align="center", color=teal)
        txt(INNER_L + num_w + pad_x, header_base, "Particulars", bold_font, header_sz, color=teal)
        txt(INNER_L + num_w + label_w + pad_x, header_base, "Details", bold_font, header_sz, color=teal)
        y -= header_h
        row_bounds = [table_top, y]

        for idx, (label, value) in enumerate(rows, start=1):
            label_lines = _smb_wrap(label, bold_font, 8.0 * s, label_w - pad_x * 2.0)
            value_lines = _smb_wrap(value, body_font, body_sz, value_w - pad_x * 2.0)
            nlines = max(len(label_lines), len(value_lines), 1)
            rh = nlines * lead + pad_y * 2.0
            if canvas is not None and idx % 2 == 0:
                canvas.setFillColor(alt)
                canvas.rect(INNER_L, y - rh, CONTENT_W, rh, stroke=0, fill=1)
            txt(INNER_L + num_w / 2.0, y - rh / 2.0 - body_sz * 0.32, str(idx), bold_font, body_sz,
                align="center", color=teal)
            text_top = y - pad_y
            draw_lines(INNER_L + num_w + pad_x, text_top, label_lines, bold_font, 8.0 * s, lead, color=muted)
            draw_lines(INNER_L + num_w + label_w + pad_x, text_top, value_lines, body_font, body_sz, lead, color=ink)
            y -= rh
            row_bounds.append(y)

        for bound in row_bounds[1:]:
            rule(INNER_L, bound, INNER_R, color=grid, width=0.5)
        for vx in (INNER_L + num_w, INNER_L + num_w + label_w):
            if canvas is not None:
                canvas.setStrokeColor(grid)
                canvas.setLineWidth(0.5)
                canvas.line(vx, table_top, vx, y)
        if canvas is not None:
            canvas.setStrokeColor(teal)
            canvas.setLineWidth(0.9)
            canvas.rect(INNER_L, y, CONTENT_W, table_top - y, stroke=1, fill=0)
        y -= 9.0 * s + gap_extra

        def section_band(label):
            nonlocal y
            band_h = 16.0 * s
            if canvas is not None:
                canvas.setFillColor(teal_soft)
                canvas.setStrokeColor(teal)
                canvas.setLineWidth(0.6)
                canvas.rect(INNER_L, y - band_h, CONTENT_W, band_h, stroke=1, fill=1)
            txt(INNER_L + 7.0 * s, y - band_h + 5.4 * s, label, bold_font, 8.2 * s, color=teal)
            y -= band_h + 5.0 * s

        def signature_block(label, width=None):
            nonlocal y
            block_w = width or (195.0 * s)
            lines = _smb_wrap(label, body_font, 7.6 * s, block_w - 4.0) if (label or "").strip() else []
            if canvas is not None:
                line_y = y - 23.0 * s
                canvas.setStrokeColor(teal)
                canvas.setLineWidth(1.0)
                canvas.line(INNER_R - block_w, line_y, INNER_R, line_y)
            if lines:
                draw_lines(INNER_R - block_w / 2.0, y - 26.0 * s, lines, body_font, 7.6 * s, 9.0 * s,
                           align="center", color=muted)
            y -= 23.0 * s + 4.0 * s + max(len(lines), 0) * 9.0 * s + 2.0 * s

        def paragraph(text, size=8.6, leading=10.5, after=3.2):
            nonlocal y
            lines = _smb_wrap(text or "", body_font, size * s, CONTENT_W - 4.0)
            y = draw_lines(INNER_L + 2.0, y, lines, body_font, size * s, leading * s, color=ink)
            y -= after * s

        # ---- declaration ----
        section_band("DECLARATION")
        paragraph(doc.get("declaration_1") or "")
        paragraph(declaration_2, after=5.0)
        signature_block(doc.get("contractor_sig_label") or "")
        y -= 8.0 * s + gap_extra

        # ---- verification ----
        section_band("VERIFICATION OF SAFETY INSTRUCTIONS")
        paragraph(doc.get("verify_1") or "")
        paragraph(doc.get("verify_2") or "", after=4.0)
        signature_block(doc.get("verify_sig_label") or "", width=190.0 * s)
        y -= 8.0 * s + gap_extra

        # ---- memo & copy forwarded ----
        section_band("OFFICE MEMO & COPY FORWARDED")
        memo_text = (doc.get("memo_no") or "").strip()
        if memo_text:
            memo_lines = _smb_wrap(f"Memo No.: {memo_text}", bold_font, 8.6 * s, CONTENT_W - 4.0)
            y = draw_lines(INNER_L + 2.0, y, memo_lines, bold_font, 8.6 * s, 10.4 * s, color=ink)
            y -= 3.0 * s
        copy_heading = (doc.get("copy_forwarded_heading") or "").strip()
        if copy_heading:
            heading_lines = _smb_wrap(copy_heading, bold_font, 8.3 * s, CONTENT_W - 4.0)
            y = draw_lines(INNER_L + 2.0, y, heading_lines, bold_font, 8.3 * s, 10.0 * s, color=muted)
            y -= 1.6 * s
        for idx, recip in enumerate(recipients, start=1):
            recip_lines = _smb_wrap(f"{idx}. {recip}", body_font, 8.3 * s, CONTENT_W - 12.0)
            y = draw_lines(INNER_L + 8.0, y, recip_lines, body_font, 8.3 * s, 10.0 * s, color=ink)
            y -= 1.6 * s
        y -= 4.0 * s
        signature_block(doc.get("dm_sig_label") or "")
        return y

    chosen = 0.5
    gap_extra = 0.0
    step = 0.025
    scale = 1.0
    while scale >= 0.5:
        bottom = render(scale, None)
        if bottom >= FRAME_B + 4.0:
            chosen = scale
            slack = bottom - (FRAME_B + 10.0)
            if slack > 0:
                gap_extra = slack / 5.0
            break
        scale -= step

    c.setFillColor(colors.white)
    c.rect(0, 0, page_w, page_h, stroke=0, fill=1)
    c.setStrokeColor(teal)
    c.setLineWidth(1.2)
    c.rect(FRAME_L, FRAME_B, FRAME_R - FRAME_L, FRAME_T - FRAME_B, stroke=1, fill=0)
    c.saveState()
    clip = c.beginPath()
    clip.rect(FRAME_L, FRAME_B, FRAME_R - FRAME_L, FRAME_T - FRAME_B)
    c.clipPath(clip, stroke=0, fill=0)
    render(chosen, c, gap_extra)
    c.restoreState()

    c.showPage()
    c.save()
    buf.seek(0)
    return buf


# ---------------------------------------------------------------------------
# Shutdown Register — Division-wise Summary & Detailed List (XLSX / PDF)
# ---------------------------------------------------------------------------

def _shutdown_display_date(value):
    text = str(value or "").strip()
    if not text:
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%d-%m-%Y")
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(text[:10], fmt).strftime("%d-%m-%Y")
        except ValueError:
            continue
    return text


def build_shutdown_summary_workbook(payload, meta):
    """Two-sheet workbook: Division Summary (live =SUM formulas) + Detailed Shutdown List."""
    wb = Workbook()
    summary_rows = payload.get("summary") or []
    details = payload.get("details") or []
    generated = meta.get("generated") or datetime.now().strftime("%d-%m-%Y %H:%M")
    period_text = meta.get("period_text") or "All periods"
    include_drafts = bool(payload.get("include_drafts"))
    status_text = "Shutdown Register — Division-wise Summary"

    headers = [
        "Division", "Total Shutdowns", "Issued", "In Progress", "Completed",
        "Cancelled", "Total Workmen Deployed",
    ]
    money_cols = set()
    count_cols = {2, 3, 4, 5, 6, 7}

    ws = wb.active
    ws.title = "Division Summary"
    _payroll_header(ws, len(headers), "SHUTDOWN REGISTER — DIVISION-WISE SUMMARY", {**meta, "period_text": period_text},
                    status_text, subtitle=f"{'Including drafts' if include_drafts else 'Excluding drafts'}")
    start_row = 6
    first_data = start_row + 1
    last_data = start_row + len(summary_rows)
    ordered = []
    for row in summary_rows:
        ordered.append([
            row.get("division") or "Unassigned",
            row.get("total") or 0,
            row.get("issued") or 0,
            row.get("in_progress") or 0,
            row.get("completed") or 0,
            row.get("cancelled") or 0,
            row.get("workmen") or 0,
        ])
    total_row = ["TOTAL", 0, 0, 0, 0, 0, 0]
    if ordered:
        for idx in range(2, len(headers) + 1):
            letter = get_column_letter(idx)
            total_row[idx - 1] = f"=SUM({letter}{first_data}:{letter}{last_data})"
    else:
        total_row = None
    _payroll_table(ws, headers, ordered, start_row, money_cols, total_row)
    _payroll_autofit(ws, headers, ordered, start_row)
    ws.column_dimensions["A"].width = 28
    _payroll_setup(ws, "Division Summary", meta.get("company_name"), period_text, status_text, generated, start_row)

    # Sheet 2: Detailed Shutdown List
    dheaders = [
        "Tracking ID", "Shutdown Date", "Start Time", "End Time", "Status",
        "Division", "Feeder", "Location", "Work / Subject", "Memo No.",
        "L.O.I. / E.O. / P.O. No.", "Order Ref", "Workmen",
    ]
    dws = wb.create_sheet("Detailed Shutdown List")
    _payroll_header(dws, len(dheaders), "SHUTDOWN REGISTER — DETAILED LIST", {**meta, "period_text": period_text},
                    status_text, subtitle=f"{len(details)} shutdown(s)")
    drows = []
    for row in details:
        drows.append([
            row.get("tracking_id") or "",
            _shutdown_display_date(row.get("shutdown_date")),
            row.get("start_time") or "",
            row.get("end_time") or "",
            row.get("status") or "",
            row.get("division") or "Unassigned",
            row.get("feeder") or "",
            row.get("location") or "",
            row.get("work_subject") or "",
            row.get("memo_no") or "",
            row.get("loi_no") or "",
            row.get("order_ref") or "",
            int(row.get("workmen_count") or 0),
        ])
    dtotal = [""] * len(dheaders)
    dtotal[0] = f"TOTAL ({len(drows)})"
    if drows:
        dtotal[-1] = f"=SUM({get_column_letter(len(dheaders))}{start_row + 1}:{get_column_letter(len(dheaders))}{start_row + len(drows)})"
    _payroll_table(dws, dheaders, drows, start_row, set(), dtotal if drows else None)
    _payroll_autofit(dws, dheaders, drows, start_row, max_width=34)
    dswidths = {"A": 14, "B": 13, "C": 9, "D": 9, "E": 12, "F": 22, "G": 20, "H": 18, "I": 34, "J": 18, "K": 18, "L": 16, "M": 9}
    for key, val in dswidths.items():
        dws.column_dimensions[key].width = val
    _payroll_setup(dws, "Detailed Shutdown List", meta.get("company_name"), period_text, status_text, generated, start_row)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def build_shutdown_summary_pdf(payload, meta):
    """A4 landscape Division-wise Summary with grouped detailed shutdown list and signature block."""
    summary_rows = payload.get("summary") or []
    details = payload.get("details") or []
    generated = meta.get("generated") or datetime.now().strftime("%d-%m-%Y %H:%M")
    period_text = meta.get("period_text") or "All periods"
    include_drafts = bool(payload.get("include_drafts"))
    pagesize = landscape(A4)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=pagesize,
        leftMargin=20, rightMargin=20, topMargin=20, bottomMargin=34,
        title="Shutdown Register — Division-wise Summary",
    )
    styles = official_styles()
    body_font, bold_font = pt.active_fonts()
    title_style = ParagraphStyle("ShTitle", parent=styles["title"], fontName=bold_font, fontSize=14, leading=17)
    party_style = ParagraphStyle("ShParty", parent=styles["party"], fontName=bold_font, fontSize=10.5, leading=13)
    sub_style = ParagraphStyle("ShSub", parent=styles["subtitle"], fontName=body_font, fontSize=8, leading=10)
    meta_style = ParagraphStyle("ShMeta", parent=styles["meta"], fontName=body_font, fontSize=7.8, leading=10)
    cell_style = ParagraphStyle("ShCell", parent=styles["cell"], fontName=body_font, fontSize=7.4, leading=9)
    cell_r = ParagraphStyle("ShCellR", parent=cell_style, alignment=2)
    cell_c = ParagraphStyle("ShCellC", parent=cell_style, alignment=1)
    head_style = ParagraphStyle("ShHead", parent=styles["head"], fontName=bold_font, fontSize=7.4, leading=9)
    section_style = ParagraphStyle("ShSection", parent=styles["party"], fontName=bold_font, fontSize=10, leading=13,
                                   textColor=pt.TEAL, alignment=0, spaceBefore=8, spaceAfter=4)
    sig_style = ParagraphStyle("ShSig", parent=styles["sig"], fontName=bold_font, fontSize=8.4, leading=11)

    company = meta.get("company_name") or ""
    elements = [Paragraph(_mcs_xml("SHUTDOWN REGISTER — DIVISION-WISE SUMMARY"), title_style)]
    if company:
        elements.append(Paragraph(_mcs_xml(company), party_style))
    contact = "   |   ".join(x for x in [meta.get("company_phone"), meta.get("company_email")] if x)
    if contact:
        elements.append(Paragraph(_mcs_xml(contact), sub_style))
    elements.append(Paragraph(
        _mcs_xml(f"Period: {period_text}   |   {'Including drafts' if include_drafts else 'Excluding drafts'}   |   "
                 f"Generated: {generated}   |   Divisions: {len(summary_rows)}   |   Records: {len(details)}"),
        meta_style,
    ))
    elements.append(HRFlowable(width="100%", thickness=0.7, color=pt.TEAL, spaceBefore=2, spaceAfter=8))

    available = pagesize[0] - 40
    s_headers = ["Division", "Total", "Issued", "In Progress", "Completed", "Cancelled", "Workmen Deployed"]
    s_data = [[Paragraph(_mcs_xml(h), head_style) for h in s_headers]]
    totals = {"total": 0, "issued": 0, "in_progress": 0, "completed": 0, "cancelled": 0, "workmen": 0}
    for row in summary_rows:
        totals["total"] += row.get("total") or 0
        totals["issued"] += row.get("issued") or 0
        totals["in_progress"] += row.get("in_progress") or 0
        totals["completed"] += row.get("completed") or 0
        totals["cancelled"] += row.get("cancelled") or 0
        totals["workmen"] += row.get("workmen") or 0
        s_data.append([
            Paragraph(_mcs_xml(row.get("division") or "Unassigned"), cell_style),
            Paragraph(_mcs_xml(str(row.get("total") or 0)), cell_r),
            Paragraph(_mcs_xml(str(row.get("issued") or 0)), cell_r),
            Paragraph(_mcs_xml(str(row.get("in_progress") or 0)), cell_r),
            Paragraph(_mcs_xml(str(row.get("completed") or 0)), cell_r),
            Paragraph(_mcs_xml(str(row.get("cancelled") or 0)), cell_r),
            Paragraph(_mcs_xml(str(row.get("workmen") or 0)), cell_r),
        ])
    s_data.append([
        Paragraph(_mcs_xml(f"TOTAL ({len(summary_rows)} divisions)"), ParagraphStyle("ShTot", parent=cell_style, fontName=bold_font)),
        Paragraph(_mcs_xml(str(totals["total"])), ParagraphStyle("ShTotR", parent=cell_r, fontName=bold_font)),
        Paragraph(_mcs_xml(str(totals["issued"])), ParagraphStyle("ShTotR2", parent=cell_r, fontName=bold_font)),
        Paragraph(_mcs_xml(str(totals["in_progress"])), ParagraphStyle("ShTotR3", parent=cell_r, fontName=bold_font)),
        Paragraph(_mcs_xml(str(totals["completed"])), ParagraphStyle("ShTotR4", parent=cell_r, fontName=bold_font)),
        Paragraph(_mcs_xml(str(totals["cancelled"])), ParagraphStyle("ShTotR5", parent=cell_r, fontName=bold_font)),
        Paragraph(_mcs_xml(str(totals["workmen"])), ParagraphStyle("ShTotR6", parent=cell_r, fontName=bold_font)),
    ])
    s_weights = [2.6, 0.9, 0.9, 1.2, 1.2, 1.1, 1.6]
    s_total_w = sum(s_weights)
    s_table = Table(s_data, colWidths=[available * w / s_total_w for w in s_weights], repeatRows=1)
    s_style = official_table_style(header_rows=1, font_size=7.4, row_count=len(s_data))
    s_style.add("BACKGROUND", (0, 0), (-1, 0), pt.TEAL)
    s_style.add("TEXTCOLOR", (0, 0), (-1, 0), colors.white)
    s_style.add("ALIGN", (1, 1), (-1, -1), "RIGHT")
    s_style.add("BACKGROUND", (0, -1), (-1, -1), pt.TEAL_SOFT)
    s_style.add("LINEABOVE", (0, -1), (-1, -1), 0.8, pt.TEAL)
    s_table.setStyle(s_style)
    elements.append(s_table)

    elements.append(Spacer(1, 8))
    elements.append(Paragraph(_mcs_xml("DETAILED SHUTDOWN LIST (GROUPED BY DIVISION)"), section_style))

    d_headers = ["Tracking ID", "Date", "Time", "Status", "Feeder / Location", "Work / Subject", "Memo / L.O.I.", "Workmen"]
    d_data = [[Paragraph(_mcs_xml(h), head_style) for h in d_headers]]
    grouped = []
    for row in details:
        div = row.get("division") or "Unassigned"
        if not grouped or grouped[-1][0] != div:
            grouped.append([div, []])
        grouped[-1][1].append(row)
    for div, rows in grouped:
        d_data.append([Paragraph(_mcs_xml(f"{div} ({len(rows)})"), ParagraphStyle(
            "ShGroup", parent=cell_style, fontName=bold_font, textColor=pt.TEAL, fontSize=7.8)), "", "", "", "", "", "", ""])
        for row in rows:
            time_text = " - ".join(x for x in [row.get("start_time"), row.get("end_time")] if x) or "—"
            fl = " / ".join(x for x in [row.get("feeder"), row.get("location")] if x) or "—"
            memo = " / ".join(x for x in [row.get("memo_no"), row.get("loi_no")] if x) or "—"
            d_data.append([
                Paragraph(_mcs_xml(row.get("tracking_id") or "—"), cell_style),
                Paragraph(_mcs_xml(_shutdown_display_date(row.get("shutdown_date")) or "—"), cell_style),
                Paragraph(_mcs_xml(time_text), cell_style),
                Paragraph(_mcs_xml(row.get("status") or "—"), cell_style),
                Paragraph(_mcs_xml(fl), cell_style),
                Paragraph(_mcs_xml(row.get("work_subject") or "—"), cell_style),
                Paragraph(_mcs_xml(memo), cell_style),
                Paragraph(_mcs_xml(str(row.get("workmen_count") or 0)), cell_r),
            ])
    if not details:
        d_data.append([Paragraph("No shutdown records for the selected filters.", styles["empty"]), "", "", "", "", "", "", ""])
    d_weights = [1.05, 0.9, 0.95, 0.95, 2.1, 2.8, 1.7, 0.65]
    d_total_w = sum(d_weights)
    d_table = Table(d_data, colWidths=[available * w / d_total_w for w in d_weights], repeatRows=1)
    d_style = official_table_style(header_rows=1, font_size=7.4, row_count=len(d_data))
    d_style.add("BACKGROUND", (0, 0), (-1, 0), pt.TEAL)
    d_style.add("TEXTCOLOR", (0, 0), (-1, 0), colors.white)
    d_style.add("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    d_table.setStyle(d_style)
    elements.append(d_table)

    sign_pairs = [
        ("Prepared By / Accountant", "Signature: ______________    Date: __________"),
        ("Divisional Manager", "Signature: ______________    Date: __________"),
    ]
    sig_table = Table([[
        Paragraph(_mcs_xml(label), sig_style), Paragraph(_mcs_xml(hint), sig_style),
    ] for label, hint in sign_pairs], colWidths=[available * 0.48, available * 0.48])
    sig_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 16),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("LINEABOVE", (0, 0), (0, 0), 0.6, pt.TEAL),
        ("LINEABOVE", (1, 0), (1, 0), 0.6, pt.TEAL),
        ("LINEABOVE", (0, 1), (0, 1), 0.6, pt.TEAL),
        ("LINEABOVE", (1, 1), (1, 1), 0.6, pt.TEAL),
    ]))
    elements.append(Spacer(1, 14))
    elements.append(sig_table)

    footer_meta = {
        "generated": generated,
        "document": "Shutdown Register — Division-wise Summary",
        "order": "",
        "left": 20,
        "right_m": 20,
        "rule": True,
        "rule_color": pt.GRID,
        "color": pt.MUTED,
        "font": body_font,
        "font_size": 7.5,
        "left_text": f"Generated: {generated}",
        "center_text": f"Shutdown Register   |   Period: {period_text}   |   {'Including drafts' if include_drafts else 'Excluding drafts'}",
        "right_template": "Page {page} of {total}",
    }
    doc.build(elements, canvasmaker=official_canvasmaker(footer_meta, pagesize))
    buf.seek(0)
    return buf


# ---------------------------------------------------------------------------
# Letter-style bill documents (Handover Letter, Guarantee Certificate,
# Labour Declaration, Completion Report)
# ---------------------------------------------------------------------------

LETTER_TOP_RESERVE = 126.0
LETTER_BOTTOM_MARGIN = 76.0
LETTER_NO_PAD_TOP = 52.0
LETTER_NO_PAD_BOTTOM = 60.0
LETTER_SIGNATORY_DEFAULT = "M/S I. S. Enterprise"


def _letter_pad_png(payload):
    pad_path = str((payload or {}).get("company_pad_path") or "").strip()
    if not pad_path or not Path(pad_path).is_file():
        return None
    if pad_path.lower().endswith(".pdf"):
        return _render_pdf_first_page_png(pad_path)
    try:
        return Path(pad_path).read_bytes()
    except Exception:  # noqa: BLE001
        return None


class _LetterDoc:
    """A4 portrait letter canvas that reserves the active letterhead pad."""

    def __init__(self, payload, title, footer_center):
        self.payload = payload or {}
        self.page_w, self.page_h = A4
        generated = self.payload.get("generated") or datetime.now()
        self.generated_text = (
            generated.strftime("%d-%m-%Y %H:%M") if hasattr(generated, "strftime") else str(generated)
        )
        self.title = title
        self.body_font = "InvUnicode" if _UNICODE_FONT_READY else "Helvetica"
        self.bold_font = "InvUnicodeBold" if _UNICODE_FONT_READY else "Helvetica-Bold"
        self.serif_bold = "Times-Bold"
        self.pad_png = _letter_pad_png(self.payload)
        self.pad_active = bool(self.pad_png)
        if self.pad_active:
            self.top = self.page_h - float(
                self.payload.get("company_pad_top_reserve") or LETTER_TOP_RESERVE
            )
            self.bottom = float(
                self.payload.get("company_pad_bottom_margin") or LETTER_BOTTOM_MARGIN
            )
            footer_y = 64.0
        else:
            self.top = self.page_h - LETTER_NO_PAD_TOP
            self.bottom = LETTER_NO_PAD_BOTTOM
            footer_y = 28.0
        self.left = 46.0 if self.pad_active else 38.0
        self.right = self.page_w - self.left
        self.width = self.right - self.left
        self.y = self.top
        self.started = False
        self.buf = io.BytesIO()
        self.c = OfficialCanvas(self.buf, pagesize=A4, footer_meta={
            "left": 44,
            "right_m": 44,
            "y": footer_y,
            "rule": False,
            "color": pt.FOOT_MUTED,
            "font": self.body_font,
            "font_size": 7.4,
            "left_text": f"Generated: {self.generated_text}",
            "center_text": footer_center or title,
            "right_template": "Page {page} of {total}",
        })
        self.c.setTitle(title)

    def begin_page(self):
        if self.started:
            self.c.showPage()
        self.started = True
        if self.pad_active:
            try:
                self.c.drawImage(
                    ImageReader(io.BytesIO(self.pad_png)),
                    0, 0, width=self.page_w, height=self.page_h,
                    preserveAspectRatio=False, mask="auto",
                )
            except Exception:  # noqa: BLE001
                self.pad_active = False
        self.y = self.top

    def ensure(self, height):
        if self.y - height < self.bottom:
            self.begin_page()

    def wrap(self, text, font=None, size=10.2, width=None):
        return _smb_wrap(str(text or ""), font or self.body_font, size, width or self.width)

    def label(self, text, x=None, size=7.6, color=None):
        x = self.left if x is None else x
        self.c.setFillColor(color or pt.MUTED)
        self.c.setFont(self.bold_font, size)
        self.c.drawString(x, self.y - size, str(text or "").upper())

    def line(self, text, x=None, font=None, size=10.2, color=None, after=2.0, align="left", width=None):
        text = str(text or "").strip()
        if not text:
            return
        font = font or self.body_font
        self.ensure(size + 4.0)
        self.c.setFillColor(color or pt.INK)
        self.c.setFont(font, size)
        if align == "right":
            self.c.drawRightString(x if x is not None else self.right, self.y - size, text)
        elif align == "center":
            self.c.drawCentredString(x if x is not None else (self.left + self.right) / 2, self.y - size, text)
        else:
            self.c.drawString(self.left if x is None else x, self.y - size, text)
        self.y -= size + after

    def wrapped(self, text, x=None, font=None, size=10.2, leading=15.0, color=None, after=8.0, width=None):
        raw = str(text or "")
        if not raw.strip():
            return
        font = font or self.body_font
        x0 = self.left if x is None else x
        w = width or self.width
        for part in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            if not part.strip():
                self.y -= leading * 0.6
                continue
            for line in self.wrap(part, font, size, w):
                self.ensure(leading)
                self.c.setFillColor(color or pt.INK)
                self.c.setFont(font, size)
                self.c.drawString(x0, self.y - size, line)
                self.y -= leading
        self.y -= after

    def header(self, eyebrow, title):
        self.begin_page()
        self.label(eyebrow, size=7.8)
        self.y -= 15.0
        self.c.setFillColor(pt.TEAL)
        self.c.setFont(self.serif_bold, 16.5)
        self.c.drawString(self.left, self.y - 13.0, title)
        self.c.setFillColor(pt.TEAL)
        self.c.rect(self.left, self.y - 21.0, self.width, 1.6, stroke=0, fill=1)
        self.y -= 33.0

    def recipient(self, designation, division="", location="", org="W.B.S.E.D.C.L.", through=""):
        self.ensure(112)
        self.label("TO")
        self.y -= 13.0
        self.line(designation or "\u2013", size=10.4, after=2.0)
        if division:
            self.line(division, size=10.4, after=2.0)
        if location:
            self.wrapped(location, size=9.4, leading=12.8, after=2.0, color=pt.INK)
        self.line(org, size=10.0, after=2.0)
        if through:
            through_text = str(through).strip()
            if not through_text.startswith("("):
                through_text = f"({through_text})"
            self.wrapped(through_text, size=9.4, leading=12.8, after=0.0, color=pt.MUTED)
        self.y -= 10.0

    def meta_box(self, rows):
        rows = [row for row in (rows or []) if row]
        if not rows:
            return
        row_h = 29.0
        head_h = 18.0
        box_h = head_h + len(rows) * row_h + 4.0
        self.ensure(box_h + 12.0)
        top = self.y
        self.c.setFillColor(pt.ALT)
        self.c.setStrokeColor(pt.GRID)
        self.c.setLineWidth(0.7)
        self.c.rect(self.left, top - box_h, self.width, box_h, stroke=1, fill=1)
        self.c.setFillColor(pt.TEAL)
        self.c.rect(self.left, top - box_h, 3.0, box_h, stroke=0, fill=1)
        self.c.setFillColor(pt.TEAL)
        self.c.setFont(self.bold_font, 7.2)
        self.c.drawString(self.left + 12.0, top - 13.0, "REFERENCE")
        self.c.setStrokeColor(pt.GRID)
        self.c.setLineWidth(0.5)
        self.c.line(self.left + 12.0, top - head_h, self.right - 12.0, top - head_h)
        mid = self.left + self.width / 2.0
        self.c.line(mid, top - head_h, mid, top - box_h + 4.0)
        cell_w = self.width / 2.0
        for ri, row in enumerate(rows):
            row_top = top - head_h - ri * row_h
            if ri:
                self.c.setStrokeColor(pt.GRID)
                self.c.setLineWidth(0.5)
                self.c.line(self.left + 12.0, row_top, self.right - 12.0, row_top)
            for ci, pair in enumerate(row[:2]):
                label, value = pair
                x0 = (self.left if ci == 0 else mid) + 12.0
                self.c.setFillColor(pt.MUTED)
                self.c.setFont(self.bold_font, 6.8)
                self.c.drawString(x0, row_top - 11.0, str(label).upper())
                fitted, size = _fit_line(value or "\u2013", self.bold_font, 9.6, cell_w - 24.0, 7.2)
                self.c.setFillColor(pt.INK)
                self.c.setFont(self.bold_font, size)
                self.c.drawString(x0, row_top - 23.0, fitted)
        self.y = top - box_h - 12.0

    def subject(self, text):
        text = " ".join(str(text or "").split())
        if not text:
            return
        prefix = "Sub: "
        full = f"{prefix}{text}"
        size = 10.6
        lines = self.wrap(full, self.bold_font, size)
        max_lines = 3
        if len(lines) > max_lines:
            # Compress overly long subjects (e.g. full work description) to fit
            # within three lines by trimming the displayed wording.
            width = self.width
            keep = text
            while keep:
                trimmed = keep.rstrip()
                cut = trimmed.rfind(" ")
                if cut <= 0:
                    break
                keep = trimmed[:cut]
                trial = self.wrap(f"{prefix}{keep} …", self.bold_font, size)
                if len(trial) <= max_lines:
                    lines = trial
                    break
            else:
                lines = lines[:max_lines]
        for li, line in enumerate(lines):
            self.ensure(17.0)
            self.c.setFillColor(pt.INK)
            self.c.setFont(self.bold_font, size)
            self.c.drawString(self.left, self.y - size, line)
            w = pdfmetrics.stringWidth(line, self.bold_font, size)
            # Underline the subject wording (not the leading "Sub: ").
            start = self.left
            if li == 0 and line.startswith(prefix):
                start += pdfmetrics.stringWidth(prefix, self.bold_font, size)
            self.c.setStrokeColor(pt.INK)
            self.c.setLineWidth(0.6)
            self.c.line(start, self.y - size - 2.4, self.left + w, self.y - size - 2.4)
            self.y -= 15.8
        self.y -= 8.0

    def dates_row(self, commencement, completion):
        if not (str(commencement or "").strip() or str(completion or "").strip()):
            return
        height = 32.0
        self.ensure(height + 10.0)
        top = self.y
        self.c.setFillColor(pt.TEAL_SOFT)
        self.c.setStrokeColor(pt.GRID)
        self.c.setLineWidth(0.6)
        self.c.rect(self.left, top - height, self.width, height, stroke=1, fill=1)
        half = self.width / 2.0
        mid = self.left + half
        self.c.setStrokeColor(pt.GRID)
        self.c.line(mid, top, mid, top - height)
        for idx, (lbl, val) in enumerate((
            ("DATE OF COMMENCEMENT", commencement or "\u2013"),
            ("DATE OF COMPLETION", completion or "\u2013"),
        )):
            x0 = self.left + idx * half
            self.c.setFillColor(pt.MUTED)
            self.c.setFont(self.bold_font, 7.0)
            self.c.drawString(x0 + 10.0, top - 12.0, lbl)
            self.c.setFillColor(pt.INK)
            self.c.setFont(self.bold_font, 9.8)
            self.c.drawString(x0 + 10.0, top - 25.0, str(val))
        self.y = top - height - 12.0

    def signature(self, closing_line="", sign_off="Yours faithfully,", signatory="", proprietor="Proprietor"):
        signatory = str(signatory or "").strip() or LETTER_SIGNATORY_DEFAULT
        blocks = [x for x in (str(closing_line or "").strip(), str(sign_off or "").strip()) if x]
        height = 18.0 + (len(blocks) * 13.0 if blocks else 0.0) + 46.0
        self.ensure(height)
        if blocks:
            for item in blocks:
                self.line(item, size=10.2, after=4.0)
            self.y -= 4.0
        for i, (text, bold) in enumerate(((signatory, True), (proprietor, False))):
            self.ensure(16.0)
            font = self.bold_font if bold else self.body_font
            self.c.setFillColor(pt.INK)
            self.c.setFont(font, 10.2)
            self.c.drawRightString(self.right - 10.0, self.y - 10.2, text)
            self.y -= 15.5
        self.y -= 4.0

    def finish(self):
        self.c.save()
        self.buf.seek(0)
        return self.buf


def _letter_val(payload, key, fallback=""):
    text = " ".join(str((payload or {}).get(key) or "").split())
    return text or fallback


def _letter_meta_rows(payload):
    DASH = "\u2013"
    return [
        [
            ("Ref: Memo No.", _letter_val(payload, "memo_no", DASH)),
            ("Date", _letter_val(payload, "memo_date", DASH)),
        ],
        [
            ("P.O. No.", _letter_val(payload, "po_no", DASH)),
            ("Date", _letter_val(payload, "po_date", DASH)),
        ],
    ]


def _letter_through(payload, default_division=""):
    explicit = _letter_val(payload, "through_line")
    if explicit:
        return explicit
    division = _letter_val(payload, "recipient_division", default_division)
    if not division or division == "\u2013":
        return ""
    return f"(Through the D.E (TECH) {division})"


def build_guarantee_pdf(payload):
    payload = payload or {}
    DASH = "\u2013"
    division = _letter_val(payload, "recipient_division")
    doc = _LetterDoc(
        payload,
        "GUARANTEE CERTIFICATE",
        f"GUARANTEE CERTIFICATE \u00b7 P.O. No. {_letter_val(payload, 'po_no', DASH)}",
    )
    doc.header("WBSEDCL \u00b7 WORK COMPLETION & GUARANTEE", "GUARANTEE CERTIFICATE")
    doc.recipient(
        _letter_val(payload, "recipient_designation", "The Divisional Manager"),
        division,
        _letter_val(payload, "recipient_location"),
        through=_letter_through(payload, division),
    )
    doc.meta_box(_letter_meta_rows(payload))
    doc.subject(_letter_val(payload, "subject", "Guarantee Certificate"))
    doc.wrapped(_letter_val(payload, "salutation", "Dear Sir,"), size=10.2, leading=15.0, after=8.0)
    for key in ("body_1", "body_2", "body_3"):
        doc.wrapped(payload.get(key) or "", size=10.2, leading=15.4, after=9.0)
    doc.signature(
        payload.get("closing_line") or "",
        payload.get("sign_off") or "Yours faithfully,",
        payload.get("signatory_name") or "",
    )
    return doc.finish()


def build_labour_declaration_pdf(payload):
    payload = payload or {}
    DASH = "\u2013"
    division = _letter_val(payload, "recipient_division")
    doc = _LetterDoc(
        payload,
        "LABOUR DECLARATION",
        f"LABOUR DECLARATION \u00b7 P.O. No. {_letter_val(payload, 'po_no', DASH)}",
    )
    doc.header("WBSEDCL \u00b7 WORK EXECUTION & LABOUR COMPLIANCE", "LABOUR DECLARATION")
    doc.recipient(
        _letter_val(payload, "recipient_designation", "The Divisional Manager"),
        division,
        _letter_val(payload, "recipient_location"),
        through=_letter_through(payload, division),
    )
    doc.meta_box(_letter_meta_rows(payload))
    doc.subject(_letter_val(payload, "subject", "Labour Declaration"))
    doc.wrapped(_letter_val(payload, "salutation", "Dear Sir,"), size=10.2, leading=15.0, after=8.0)
    doc.wrapped(payload.get("declaration_body") or "", size=10.2, leading=15.4, after=9.0)
    doc.wrapped(payload.get("submission_line") or "", size=10.2, leading=15.4, after=10.0)
    doc.signature(
        payload.get("closing_line") or "",
        payload.get("sign_off") or "Yours faithfully,",
        payload.get("signatory_name") or "",
    )
    return doc.finish()


def build_completion_report_pdf(payload):
    payload = payload or {}
    DASH = "\u2013"
    division = _letter_val(payload, "recipient_division")
    doc = _LetterDoc(
        payload,
        "COMPLETION REPORT",
        f"COMPLETION REPORT \u00b7 P.O. No. {_letter_val(payload, 'po_no', DASH)}",
    )
    doc.header("WBSEDCL \u00b7 WORK COMPLETION REPORT", "COMPLETION REPORT")
    doc.recipient(
        _letter_val(payload, "recipient_designation", "The DE (TECH)"),
        division,
        _letter_val(payload, "recipient_location"),
    )
    doc.meta_box(_letter_meta_rows(payload))
    doc.dates_row(_letter_val(payload, "commencement_date"), _letter_val(payload, "completion_date"))
    doc.subject(_letter_val(payload, "subject", "Completion Report"))
    doc.wrapped(_letter_val(payload, "salutation", "Dear Sir,"), size=10.2, leading=15.0, after=8.0)
    for key in ("body_1", "body_2"):
        doc.wrapped(payload.get(key) or "", size=10.2, leading=15.4, after=9.0)
    doc.signature(
        payload.get("closing_line") or "",
        payload.get("sign_off") or "Yours Faithfully,",
        payload.get("signatory_name") or "",
    )
    return doc.finish()


def _handover_page(doc, payload, page_no):
    DASH = "\u2013"
    if page_no == 1:
        designation = _letter_val(payload, "p1_designation", "The Client")
        division = _letter_val(payload, "p1_division") or _letter_val(payload, "recipient_division")
        location = _letter_val(payload, "p1_location")
        eyebrow = "WBSEDCL \u00b7 CLIENT COMPLETION REPORT"
        title = "COMPLETION REPORT"
        subject = _letter_val(payload, "p1_subject", "Completion Report")
        salutation = _letter_val(payload, "p1_salutation", "Dear Sir,")
        bodies = [payload.get("p1_body_1") or "", payload.get("p1_body_2") or ""]
        closing = payload.get("p1_closing_line") or ""
        sign_off = payload.get("p1_sign_off") or "Yours Faithfully,"
        doc.header(eyebrow, title)
        doc.recipient(
            designation,
            division,
            location,
            org="W.B.S.E.D.C.L.",
            through=_letter_through(payload, division),
        )
    else:
        division = _letter_val(payload, "recipient_division")
        eyebrow = "WBSEDCL \u00b7 CCC COMPLETION & HANDOVER"
        title = "COMPLETION & HANDOVER REPORT"
        subject = _letter_val(payload, "p2_subject", "Completion & Handover Report")
        salutation = _letter_val(payload, "p2_salutation", "Dear Sir,")
        bodies = [
            payload.get("p2_body_1") or "",
            payload.get("p2_body_2") or "",
            payload.get("p2_body_3") or "",
        ]
        closing = payload.get("p2_closing_line") or ""
        sign_off = payload.get("p2_sign_off") or "Yours Faithfully,"
        doc.header(eyebrow, title)
        doc.recipient(
            _letter_val(payload, "recipient_designation", "The Divisional Manager"),
            division,
            _letter_val(payload, "recipient_location"),
            through=_letter_through(payload, division),
        )
    doc.meta_box(_letter_meta_rows(payload))
    doc.dates_row(_letter_val(payload, "commencement_date"), _letter_val(payload, "completion_date"))
    doc.subject(subject)
    doc.wrapped(salutation, size=10.2, leading=15.0, after=8.0)
    for body in bodies:
        doc.wrapped(body, size=10.2, leading=15.4, after=9.0)
    doc.signature(closing, sign_off, payload.get("signatory_name") or "")


def build_handover_letter_pdf(payload):
    payload = payload or {}
    DASH = "\u2013"
    page_mode = str(payload.get("page_mode") or "both").strip().lower()
    doc = _LetterDoc(
        payload,
        "HANDOVER LETTER",
        f"HANDOVER LETTER \u00b7 Order No. {_letter_val(payload, 'order_number', DASH)}",
    )
    if page_mode == "page1":
        _handover_page(doc, payload, 1)
    elif page_mode == "page2":
        _handover_page(doc, payload, 2)
    else:
        _handover_page(doc, payload, 1)
        _handover_page(doc, payload, 2)
    return doc.finish()
