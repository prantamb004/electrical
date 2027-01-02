import base64
import csv
import io
import json
import math
import os
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

import jwt
from flask import Flask, jsonify, request, send_file, g, abort
from flask_cors import CORS
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
import pymupdf
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
import print_theme as pt

from models import (
    db, User, Division, Labourer, WorkOrder, Assignment, Material,
    Expense, Attachment, StockItem, Setting, AuditLog, MaterialCatalog,
    OrderExtractJob, OrderMaterial, MaterialReturn, MaterialReceipt, MaterialReceiptLine,
    MaterialPurchase, MaterialPurchaseLine, WageHistory, LabourAdvance,
    SalarySettlement, SalarySettlementLine, SalaryPayment, AdvanceRecovery,
    Supply, Substation, AssignmentPayment, LabourAttendance, SalaryAssignmentItem,
    WorkOrderSequence, MaterialConsumption, org_site_label, assignment_labourers,
    TaxInvoice, TaxInvoiceItem, TaxInvoiceSequence, CompanyClient, OrderMaterialAsset,
    derive_client_short_name, category_label, ShutdownForm, SHUTDOWN_STATUSES,
)
import sheet_import
import extract as extract_mod
import po_parser
import payroll as payroll_mod
import attendance as attendance_mod
import mb_template as mb_template_mod
import mb_grid
import mb_excel_pdf
import mb_workspace
import mcs_workspace
import smb_workspace
import abstract_workspace
import declaration_workspace
import certificate_workspace
import measurement_workspace
import letter_workspace
import shutdown_workspace
from reports import build_excel_report, build_pdf_report, build_assignment_workbook, build_payroll_workbook, build_labour_wise_salary_workbook, build_consolidated_payroll_workbook, build_work_order_workbook, build_material_movement_workbook, build_order_material_workbook, build_mcs_pdf, build_mb_bill_pdf, build_smb_pdf, build_abstract_pdf, build_declaration_pdf, build_certificate_pdf, build_details_of_measurement_pdf, build_tax_invoice_pdf, build_material_return_pdf, build_shutdown_form_pdf, build_shutdown_summary_workbook, build_shutdown_summary_pdf, build_guarantee_pdf, build_labour_declaration_pdf, build_completion_report_pdf, build_handover_letter_pdf, amount_in_words_inr, official_styles, official_table_style, official_canvasmaker, _mcs_xml

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR") or (BASE_DIR / "uploads")).resolve()
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "pdf", "xlsx", "xls"}
PHOTO_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
PAD_EXTENSIONS = PHOTO_EXTENSIONS | {"pdf"}
EXTRACT_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "xlsx", "xls"}
EXCEL_EXTENSIONS = {"xlsx", "xls"}
ORDER_TEXT_FIELDS = [
    "client_name", "project_name", "work_location", "description", "remarks",
    "plant", "store_name", "memo_number", "po_number", "project_id", "wbs_number",
    "network_number", "reservation_number", "serial_number", "reference_number",
    "contractor_name", "req_no", "measured_by", "smb_left_designation",
    "smb_left_office", "smb_right_designation", "smb_right_office",
    "asset_id", "loi_number",
    "note_sheet_no", "bill_sent_company_memo", "bill_sent_memo_no",
    "division_memo_no", "mb_no", "br_no",
]
ORDER_DATE_FIELDS = [
    "order_date", "po_date", "due_date", "completion_date", "start_date",
    "expected_end_date", "measurement_date", "memo_date", "loi_date", "note_sheet_date",
]
ORDER_REGISTER_EXTRA_FIELDS = [
    "memo_date", "loi_date", "note_sheet_date",
]
LABOUR_CATEGORIES = ["Skilled", "Unskilled", "Supervisor", "Other"]
MAX_FILE_BYTES = 10 * 1024 * 1024
SECRET = os.environ.get("APP_SECRET", "electrical-portal-secret-change-me")
TOKEN_HOURS = 12

DEFAULT_DATABASE_URL = (
    "mysql+pymysql://REPLACE_DB_USER:REPLACE_DB_PASSWORD@127.0.0.1:3306/"
    "electrical_contractor_portal?charset=utf8mb4"
)

app = Flask(__name__)
APP_ENV = (os.environ.get("FLASK_ENV") or os.environ.get("APP_ENV") or "development").strip().lower()
DATABASE_URI = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
if APP_ENV in ("production", "prod"):
    if not os.environ.get("APP_SECRET") or SECRET == "electrical-portal-secret-change-me":
        raise RuntimeError("APP_SECRET must be set to a strong unique value in production")
    if "REPLACE_DB_" in DATABASE_URI or not DATABASE_URI.lower().startswith("mysql"):
        raise RuntimeError("DATABASE_URL must be a configured MySQL connection string in production")
app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URI
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_pre_ping": True,
    "pool_recycle": 280,
    "pool_size": 5,
    "max_overflow": 10,
}
app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_BYTES + (1024 * 1024)
app.config["SECRET_KEY"] = SECRET
CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "*").strip() or "*"
CORS(
    app,
    resources={r"/api/*": {"origins": "*" if CORS_ORIGINS == "*" else [o.strip() for o in CORS_ORIGINS.split(",") if o.strip()]}},
)
db.init_app(app)


def ensure_schema():
    """Add columns introduced after first release. Works on SQLite and MySQL."""
    from sqlalchemy import inspect, text
    insp = inspect(db.engine)
    if "labourers" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("labourers")}
        added = {
            "photo": "ALTER TABLE labourers ADD COLUMN photo VARCHAR(255) DEFAULT ''",
            "salary_type": "ALTER TABLE labourers ADD COLUMN salary_type VARCHAR(20) DEFAULT 'daily'",
            "monthly_salary": "ALTER TABLE labourers ADD COLUMN monthly_salary DOUBLE DEFAULT 0",
            "leave_policy": "ALTER TABLE labourers ADD COLUMN leave_policy VARCHAR(20) DEFAULT 'fixed'",
            "overtime_rate": "ALTER TABLE labourers ADD COLUMN overtime_rate DOUBLE DEFAULT 0",
        }
        for name, ddl in added.items():
            if name not in cols:
                db.session.execute(text(ddl))
        db.session.commit()
    if "work_orders" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("work_orders")}
        added = {
            "labour_value": "ALTER TABLE work_orders ADD COLUMN labour_value DOUBLE DEFAULT 0",
            "scheme_value": "ALTER TABLE work_orders ADD COLUMN scheme_value DOUBLE DEFAULT 0",
            "pdf_attachment_id": "ALTER TABLE work_orders ADD COLUMN pdf_attachment_id INTEGER",
            "plant": "ALTER TABLE work_orders ADD COLUMN plant VARCHAR(160) DEFAULT ''",
            "store_name": "ALTER TABLE work_orders ADD COLUMN store_name VARCHAR(200) DEFAULT ''",
            "memo_number": "ALTER TABLE work_orders ADD COLUMN memo_number VARCHAR(80) DEFAULT ''",
            "po_number": "ALTER TABLE work_orders ADD COLUMN po_number VARCHAR(80) DEFAULT ''",
            "po_date": "ALTER TABLE work_orders ADD COLUMN po_date DATE",
            "due_date": "ALTER TABLE work_orders ADD COLUMN due_date DATE",
            "completion_date": "ALTER TABLE work_orders ADD COLUMN completion_date DATE",
            "project_id": "ALTER TABLE work_orders ADD COLUMN project_id VARCHAR(80) DEFAULT ''",
            "wbs_number": "ALTER TABLE work_orders ADD COLUMN wbs_number VARCHAR(80) DEFAULT ''",
            "network_number": "ALTER TABLE work_orders ADD COLUMN network_number VARCHAR(80) DEFAULT ''",
            "reservation_number": "ALTER TABLE work_orders ADD COLUMN reservation_number VARCHAR(80) DEFAULT ''",
            "serial_number": "ALTER TABLE work_orders ADD COLUMN serial_number VARCHAR(80) DEFAULT ''",
            "reference_number": "ALTER TABLE work_orders ADD COLUMN reference_number VARCHAR(80) DEFAULT ''",
            "contractor_name": "ALTER TABLE work_orders ADD COLUMN contractor_name VARCHAR(200) DEFAULT ''",
            "tax_amount": "ALTER TABLE work_orders ADD COLUMN tax_amount DOUBLE DEFAULT 0",
            "document_total": "ALTER TABLE work_orders ADD COLUMN document_total DOUBLE DEFAULT 0",
            "sundry_charges_percent": "ALTER TABLE work_orders ADD COLUMN sundry_charges_percent DOUBLE DEFAULT 0",
            "supervision_charges_percent": "ALTER TABLE work_orders ADD COLUMN supervision_charges_percent DOUBLE DEFAULT 0",
            "cess_percent": "ALTER TABLE work_orders ADD COLUMN cess_percent DOUBLE DEFAULT 0",
            "gst_rate": "ALTER TABLE work_orders ADD COLUMN gst_rate DOUBLE NULL",
            "extract_job_id": "ALTER TABLE work_orders ADD COLUMN extract_job_id INTEGER",
            "req_no": "ALTER TABLE work_orders ADD COLUMN req_no VARCHAR(80) DEFAULT ''",
            "asset_id": "ALTER TABLE work_orders ADD COLUMN asset_id VARCHAR(160) DEFAULT ''",
            "loi_number": "ALTER TABLE work_orders ADD COLUMN loi_number VARCHAR(80) DEFAULT ''",
            "loi_date": "ALTER TABLE work_orders ADD COLUMN loi_date DATE",
            "memo_date": "ALTER TABLE work_orders ADD COLUMN memo_date DATE",
            "note_sheet_no": "ALTER TABLE work_orders ADD COLUMN note_sheet_no VARCHAR(160) DEFAULT ''",
            "note_sheet_date": "ALTER TABLE work_orders ADD COLUMN note_sheet_date DATE",
            "bill_sent_company_memo": "ALTER TABLE work_orders ADD COLUMN bill_sent_company_memo VARCHAR(200) DEFAULT ''",
            "bill_sent_memo_no": "ALTER TABLE work_orders ADD COLUMN bill_sent_memo_no VARCHAR(200) DEFAULT ''",
            "division_memo_no": "ALTER TABLE work_orders ADD COLUMN division_memo_no VARCHAR(160) DEFAULT ''",
            "mb_no": "ALTER TABLE work_orders ADD COLUMN mb_no VARCHAR(80) DEFAULT ''",
            "br_no": "ALTER TABLE work_orders ADD COLUMN br_no VARCHAR(80) DEFAULT ''",
        }
        for name, ddl in added.items():
            if name not in cols:
                db.session.execute(text(ddl))
        db.session.commit()
        db.session.execute(text(
            "UPDATE work_orders SET completion_date = due_date "
            "WHERE completion_date IS NULL AND due_date IS NOT NULL"
        ))
        db.session.commit()
    if "order_extract_jobs" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("order_extract_jobs")}
        if "kind" not in cols:
            db.session.execute(text("ALTER TABLE order_extract_jobs ADD COLUMN kind VARCHAR(40) DEFAULT 'material_service'"))
            db.session.commit()
    if "order_materials" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("order_materials")}
        if "kind" not in cols:
            db.session.execute(text("ALTER TABLE order_materials ADD COLUMN kind VARCHAR(40) DEFAULT 'material_service'"))
            db.session.commit()
        if "total_quantity" not in cols:
            db.session.execute(text("ALTER TABLE order_materials ADD COLUMN total_quantity DOUBLE"))
            db.session.commit()
        for name, ddl in {
            "req_no": "ALTER TABLE order_materials ADD COLUMN req_no VARCHAR(80) DEFAULT ''",
            "project_id": "ALTER TABLE order_materials ADD COLUMN project_id VARCHAR(80) DEFAULT ''",
            "order_no": "ALTER TABLE order_materials ADD COLUMN order_no VARCHAR(80) DEFAULT ''",
            "network_number": "ALTER TABLE order_materials ADD COLUMN network_number VARCHAR(80) DEFAULT ''",
            "po_number": "ALTER TABLE order_materials ADD COLUMN po_number VARCHAR(80) DEFAULT ''",
            "reservation_number": "ALTER TABLE order_materials ADD COLUMN reservation_number VARCHAR(80) DEFAULT ''",
            "approved_quantity": "ALTER TABLE order_materials ADD COLUMN approved_quantity DOUBLE",
            "consumption": "ALTER TABLE order_materials ADD COLUMN consumption DOUBLE DEFAULT 0",
        }.items():
            if name not in cols:
                db.session.execute(text(ddl))
        db.session.commit()
    if "work_orders" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("work_orders")}
        for name, ddl in {
            "supply_id": "ALTER TABLE work_orders ADD COLUMN supply_id INTEGER",
            "substation_id": "ALTER TABLE work_orders ADD COLUMN substation_id INTEGER",
            "measurement_date": "ALTER TABLE work_orders ADD COLUMN measurement_date DATE",
            "measured_by": "ALTER TABLE work_orders ADD COLUMN measured_by VARCHAR(200) DEFAULT ''",
            "smb_left_designation": "ALTER TABLE work_orders ADD COLUMN smb_left_designation VARCHAR(200) NULL",
            "smb_left_office": "ALTER TABLE work_orders ADD COLUMN smb_left_office VARCHAR(300) NULL",
            "smb_right_designation": "ALTER TABLE work_orders ADD COLUMN smb_right_designation VARCHAR(200) NULL",
            "smb_right_office": "ALTER TABLE work_orders ADD COLUMN smb_right_office VARCHAR(300) NULL",
        }.items():
            if name not in cols:
                db.session.execute(text(ddl))
        db.session.commit()
    if "assignments" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("assignments")}
        for name, ddl in {
            "supply_id": "ALTER TABLE assignments ADD COLUMN supply_id INTEGER",
            "substation_id": "ALTER TABLE assignments ADD COLUMN substation_id INTEGER",
            "completed_at": "ALTER TABLE assignments ADD COLUMN completed_at DATE",
            "confirmed_payable": "ALTER TABLE assignments ADD COLUMN confirmed_payable DOUBLE",
        }.items():
            if name not in cols:
                db.session.execute(text(ddl))
        db.session.commit()
        db.session.execute(text(
            "UPDATE assignments SET completed_at = COALESCE(expected_completion, work_date) "
            "WHERE status = 'Completed' AND completed_at IS NULL"
        ))
        db.session.commit()
    if "salary_settlement_lines" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("salary_settlement_lines")}
        for name, ddl in {
            "present_days": "ALTER TABLE salary_settlement_lines ADD COLUMN present_days DOUBLE DEFAULT 0",
            "absent_days": "ALTER TABLE salary_settlement_lines ADD COLUMN absent_days DOUBLE DEFAULT 0",
            "unmarked_days": "ALTER TABLE salary_settlement_lines ADD COLUMN unmarked_days DOUBLE DEFAULT 0",
            "overtime_hours": "ALTER TABLE salary_settlement_lines ADD COLUMN overtime_hours DOUBLE DEFAULT 0",
            "base_earnings": "ALTER TABLE salary_settlement_lines ADD COLUMN base_earnings DOUBLE DEFAULT 0",
            "opening_advance": "ALTER TABLE salary_settlement_lines ADD COLUMN opening_advance DOUBLE DEFAULT 0",
            "period_advance_total": "ALTER TABLE salary_settlement_lines ADD COLUMN period_advance_total DOUBLE DEFAULT 0",
            "closing_advance": "ALTER TABLE salary_settlement_lines ADD COLUMN closing_advance DOUBLE DEFAULT 0",
        }.items():
            if name not in cols:
                db.session.execute(text(ddl))
        db.session.commit()
        dedupe_settlement_lines()
    if "salary_payments" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("salary_payments")}
        for name, ddl in {
            "reference_number": "ALTER TABLE salary_payments ADD COLUMN reference_number VARCHAR(80) DEFAULT ''",
            "idempotency_key": "ALTER TABLE salary_payments ADD COLUMN idempotency_key VARCHAR(80) DEFAULT ''",
        }.items():
            if name not in cols:
                db.session.execute(text(ddl))
        db.session.commit()
    if "assignment_labourers" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("assignment_labourers")}
        for name, ddl in {
            "days": "ALTER TABLE assignment_labourers ADD COLUMN days DOUBLE DEFAULT 1",
            "wage_override": "ALTER TABLE assignment_labourers ADD COLUMN wage_override DOUBLE",
            "quantity": "ALTER TABLE assignment_labourers ADD COLUMN quantity DOUBLE",
            "unit": "ALTER TABLE assignment_labourers ADD COLUMN unit VARCHAR(40) DEFAULT ''",
            "rate_per_unit": "ALTER TABLE assignment_labourers ADD COLUMN rate_per_unit DOUBLE",
            "line_amount": "ALTER TABLE assignment_labourers ADD COLUMN line_amount DOUBLE DEFAULT 0",
            "paid_amount": "ALTER TABLE assignment_labourers ADD COLUMN paid_amount DOUBLE DEFAULT 0",
            "remarks": "ALTER TABLE assignment_labourers ADD COLUMN remarks TEXT DEFAULT ''",
        }.items():
            if name not in cols:
                db.session.execute(text(ddl))
        db.session.commit()
    if "materials" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("materials")}
        for name, ddl in {
            "material_code": "ALTER TABLE materials ADD COLUMN material_code VARCHAR(40) DEFAULT ''",
            "catalog_id": "ALTER TABLE materials ADD COLUMN catalog_id INTEGER",
            "source_type": "ALTER TABLE materials ADD COLUMN source_type VARCHAR(20) DEFAULT ''",
            "source_id": "ALTER TABLE materials ADD COLUMN source_id INTEGER",
        }.items():
            if name not in cols:
                db.session.execute(text(ddl))
        db.session.commit()
    if "labour_advances" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("labour_advances")}
        for name, ddl in {
            "advance_code": "ALTER TABLE labour_advances ADD COLUMN advance_code VARCHAR(20)",
            "payment_method": "ALTER TABLE labour_advances ADD COLUMN payment_method VARCHAR(40) DEFAULT 'Cash'",
            "reference_number": "ALTER TABLE labour_advances ADD COLUMN reference_number VARCHAR(80) DEFAULT ''",
            "idempotency_key": "ALTER TABLE labour_advances ADD COLUMN idempotency_key VARCHAR(80) DEFAULT ''",
            "reversed_at": "ALTER TABLE labour_advances ADD COLUMN reversed_at DATETIME",
            "reversed_by": "ALTER TABLE labour_advances ADD COLUMN reversed_by VARCHAR(80) DEFAULT ''",
            "reversal_reason": "ALTER TABLE labour_advances ADD COLUMN reversal_reason TEXT DEFAULT ''",
            "updated_at": "ALTER TABLE labour_advances ADD COLUMN updated_at DATETIME",
        }.items():
            if name not in cols:
                db.session.execute(text(ddl))
        db.session.commit()
        for row in LabourAdvance.query.filter(db.or_(LabourAdvance.advance_code.is_(None), LabourAdvance.advance_code == "")).all():
            row.advance_code = f"ADV-{row.id:04d}"
        db.session.commit()
    if "advance_recoveries" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("advance_recoveries")}
        for name, ddl in {
            "created_by": "ALTER TABLE advance_recoveries ADD COLUMN created_by VARCHAR(80) DEFAULT 'admin'",
            "reversed_at": "ALTER TABLE advance_recoveries ADD COLUMN reversed_at DATETIME",
            "reversed_by": "ALTER TABLE advance_recoveries ADD COLUMN reversed_by VARCHAR(80) DEFAULT ''",
            "reversal_reason": "ALTER TABLE advance_recoveries ADD COLUMN reversal_reason TEXT DEFAULT ''",
        }.items():
            if name not in cols:
                db.session.execute(text(ddl))
        db.session.commit()
    if "attachments" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("attachments")}
        if "advance_id" not in cols:
            db.session.execute(text("ALTER TABLE attachments ADD COLUMN advance_id INTEGER"))
            db.session.commit()
    if "labour_attendance" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("labour_attendance")}
        for name, ddl in {
            "hours_worked": "ALTER TABLE labour_attendance ADD COLUMN hours_worked DOUBLE DEFAULT 0",
            "overtime_hours": "ALTER TABLE labour_attendance ADD COLUMN overtime_hours DOUBLE DEFAULT 0",
            "overtime_approved": "ALTER TABLE labour_attendance ADD COLUMN overtime_approved BOOLEAN DEFAULT 0",
            "overtime_rate": "ALTER TABLE labour_attendance ADD COLUMN overtime_rate DOUBLE DEFAULT 0",
            "start_time": "ALTER TABLE labour_attendance ADD COLUMN start_time VARCHAR(10) DEFAULT ''",
            "end_time": "ALTER TABLE labour_attendance ADD COLUMN end_time VARCHAR(10) DEFAULT ''",
            "break_minutes": "ALTER TABLE labour_attendance ADD COLUMN break_minutes INTEGER DEFAULT 0",
        }.items():
            if name not in cols:
                db.session.execute(text(ddl))
        db.session.commit()
    if "material_catalog" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("material_catalog")}
        for name, ddl in {
            "list_kind": "ALTER TABLE material_catalog ADD COLUMN list_kind VARCHAR(20) DEFAULT 'local'",
            "gst": "ALTER TABLE material_catalog ADD COLUMN gst VARCHAR(40) DEFAULT ''",
            "row_kind": "ALTER TABLE material_catalog ADD COLUMN row_kind VARCHAR(20) DEFAULT 'item'",
            "sort_order": "ALTER TABLE material_catalog ADD COLUMN sort_order INTEGER DEFAULT 0",
            "sl_no": "ALTER TABLE material_catalog ADD COLUMN sl_no VARCHAR(40) DEFAULT ''",
        }.items():
            if name not in cols:
                db.session.execute(text(ddl))
        db.session.commit()
    if "material_returns" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("material_returns")}
        for name, ddl in {
            "return_number": "ALTER TABLE material_returns ADD COLUMN return_number VARCHAR(80) DEFAULT ''",
            "return_type": "ALTER TABLE material_returns ADD COLUMN return_type VARCHAR(30) DEFAULT 'original'",
            "return_category": "ALTER TABLE material_returns ADD COLUMN return_category VARCHAR(80) DEFAULT ''",
            "material_condition": "ALTER TABLE material_returns ADD COLUMN material_condition VARCHAR(80) DEFAULT ''",
        }.items():
            if name not in cols:
                db.session.execute(text(ddl))
        db.session.commit()
    if "stock_items" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("stock_items")}
        for name, ddl in {
            "material_code": "ALTER TABLE stock_items ADD COLUMN material_code VARCHAR(80) DEFAULT ''",
            "remarks": "ALTER TABLE stock_items ADD COLUMN remarks TEXT DEFAULT ''",
            "stock_date": "ALTER TABLE stock_items ADD COLUMN stock_date DATE",
        }.items():
            if name not in cols:
                db.session.execute(text(ddl))
        db.session.commit()
    org_columns = {
        "gstin": "VARCHAR(20) DEFAULT ''",
        "pan": "VARCHAR(20) DEFAULT ''",
        "email": "VARCHAR(160) DEFAULT ''",
        "phone": "VARCHAR(40) DEFAULT ''",
    }
    for table in ("divisions", "supplies"):
        if table in insp.get_table_names():
            cols = {c["name"] for c in insp.get_columns(table)}
            for name, coltype in org_columns.items():
                if name not in cols:
                    db.session.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {coltype}"))
            db.session.commit()
    TaxInvoiceSequence.__table__.create(bind=db.engine, checkfirst=True)
    TaxInvoice.__table__.create(bind=db.engine, checkfirst=True)
    TaxInvoiceItem.__table__.create(bind=db.engine, checkfirst=True)
    CompanyClient.__table__.create(bind=db.engine, checkfirst=True)
    OrderMaterialAsset.__table__.create(bind=db.engine, checkfirst=True)
    if "company_clients" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("company_clients")}
        if "short_name" not in cols:
            db.session.execute(text(
                "ALTER TABLE company_clients ADD COLUMN short_name VARCHAR(40) DEFAULT ''"
            ))
            db.session.commit()
        changed = False
        for client in CompanyClient.query.all():
            if not (client.short_name or "").strip():
                client.short_name = derive_client_short_name(client.name)
                changed = True
        if changed:
            db.session.commit()
    if "tax_invoices" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("tax_invoices")}
        for name, ddl in {
            "way_bill_no": "ALTER TABLE tax_invoices ADD COLUMN way_bill_no VARCHAR(80) DEFAULT ''",
            "way_bill_date": "ALTER TABLE tax_invoices ADD COLUMN way_bill_date DATE",
            "challan_no": "ALTER TABLE tax_invoices ADD COLUMN challan_no VARCHAR(80) DEFAULT ''",
            "challan_date": "ALTER TABLE tax_invoices ADD COLUMN challan_date DATE",
            "bill_to_org": "ALTER TABLE tax_invoices ADD COLUMN bill_to_org VARCHAR(200) DEFAULT ''",
            "ship_to_org": "ALTER TABLE tax_invoices ADD COLUMN ship_to_org VARCHAR(200) DEFAULT ''",
            "ship_to_type": "ALTER TABLE tax_invoices ADD COLUMN ship_to_type VARCHAR(20) DEFAULT ''",
            "ship_to_entity_id": "ALTER TABLE tax_invoices ADD COLUMN ship_to_entity_id INTEGER NULL",
            "bill_to_email": "ALTER TABLE tax_invoices ADD COLUMN bill_to_email VARCHAR(160) DEFAULT ''",
            "bill_to_phone": "ALTER TABLE tax_invoices ADD COLUMN bill_to_phone VARCHAR(80) DEFAULT ''",
            "updated_at": "ALTER TABLE tax_invoices ADD COLUMN updated_at DATETIME NULL",
        }.items():
            if name not in cols:
                db.session.execute(text(ddl))
        db.session.commit()
        dedupe_tax_invoices()
        try:
            db.session.execute(text(
                "CREATE UNIQUE INDEX uq_tax_invoices_order_id ON tax_invoices (order_id)"
            ))
            db.session.commit()
        except Exception:
            db.session.rollback()
    if "work_orders" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("work_orders")}
        if "company_client_id" not in cols:
            db.session.execute(text("ALTER TABLE work_orders ADD COLUMN company_client_id INTEGER"))
            db.session.commit()
    if "shutdown_forms" not in insp.get_table_names():
        ShutdownForm.__table__.create(bind=db.engine, checkfirst=True)
    if "shutdown_forms" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("shutdown_forms")}
        for name, ddl in {
            "tracking_id": "ALTER TABLE shutdown_forms ADD COLUMN tracking_id VARCHAR(40) NULL",
            "order_id": "ALTER TABLE shutdown_forms ADD COLUMN order_id INTEGER NULL",
            "order_ref": "ALTER TABLE shutdown_forms ADD COLUMN order_ref VARCHAR(120) DEFAULT ''",
            "shutdown_date": "ALTER TABLE shutdown_forms ADD COLUMN shutdown_date DATE NULL",
            "start_time": "ALTER TABLE shutdown_forms ADD COLUMN start_time VARCHAR(20) DEFAULT ''",
            "end_time": "ALTER TABLE shutdown_forms ADD COLUMN end_time VARCHAR(20) DEFAULT ''",
            "status": "ALTER TABLE shutdown_forms ADD COLUMN status VARCHAR(30) DEFAULT 'Draft'",
            "division": "ALTER TABLE shutdown_forms ADD COLUMN division VARCHAR(160) DEFAULT ''",
            "division_region": "ALTER TABLE shutdown_forms ADD COLUMN division_region VARCHAR(200) DEFAULT ''",
            "location": "ALTER TABLE shutdown_forms ADD COLUMN location VARCHAR(300) DEFAULT ''",
            "work_subject": "ALTER TABLE shutdown_forms ADD COLUMN work_subject TEXT",
            "loi_no": "ALTER TABLE shutdown_forms ADD COLUMN loi_no VARCHAR(160) DEFAULT ''",
            "template_fields_json": "ALTER TABLE shutdown_forms ADD COLUMN template_fields_json TEXT",
            "issued_by": "ALTER TABLE shutdown_forms ADD COLUMN issued_by VARCHAR(120) DEFAULT ''",
            "issued_at": "ALTER TABLE shutdown_forms ADD COLUMN issued_at DATETIME NULL",
        }.items():
            if name not in cols:
                db.session.execute(text(ddl))
        db.session.commit()
        try:
            db.session.execute(text(
                "CREATE UNIQUE INDEX uq_shutdown_forms_tracking_id "
                "ON shutdown_forms (tracking_id)"
            ))
            db.session.commit()
        except Exception:
            db.session.rollback()
    migrate_company_clients()


def dedupe_tax_invoices():
    """Keep one invoice per work order: the earliest issued invoice wins and duplicates are removed."""
    from sqlalchemy import text
    groups = db.session.execute(text(
        "SELECT order_id FROM tax_invoices GROUP BY order_id HAVING COUNT(*) > 1"
    )).fetchall()
    for (order_id,) in groups:
        rows = TaxInvoice.query.filter_by(order_id=order_id).order_by(
            TaxInvoice.id.asc()
        ).all()
        keep = rows[0]
        for dup in rows[1:]:
            if dup.pdf_path:
                path = Path(dup.pdf_path)
                if not path.is_absolute():
                    path = BASE_DIR / path
                try:
                    if path.exists() and path.is_file():
                        path.unlink()
                except OSError:
                    pass
            db.session.delete(dup)
        db.session.flush()
        audit("tax_invoice", keep.id, "dedupe", keep.invoice_number)
        db.session.commit()


def dedupe_settlement_lines():
    """Merge duplicate settlement lines created by concurrent refreshes and enforce one line per labourer."""
    from sqlalchemy import text
    groups = db.session.execute(text(
        "SELECT settlement_id, labourer_id FROM salary_settlement_lines "
        "GROUP BY settlement_id, labourer_id HAVING COUNT(*) > 1"
    )).fetchall()
    for settlement_id, labourer_id in groups:
        rows = SalarySettlementLine.query.filter_by(
            settlement_id=settlement_id, labourer_id=labourer_id
        ).order_by(SalarySettlementLine.id.asc()).all()
        if len(rows) < 2:
            continue
        keep = max(rows, key=lambda r: (
            payroll_mod.money(r.paid_amount) > 0,
            bool(r.payments),
            r.status == "finalized",
            r.updated_at or datetime.min,
            r.id,
        ))
        for dup in rows:
            if dup.id == keep.id:
                continue
            for payment in list(dup.payments):
                payment.line_id = keep.id
            for recovery in list(dup.recoveries):
                recovery.settlement_line_id = keep.id
            for item in list(dup.assignment_items):
                item.settlement_line_id = keep.id
            db.session.flush()
            db.session.delete(dup)
        if payroll_mod.money(keep.paid_amount) <= 0 and keep.payments:
            keep.paid_amount = payroll_mod.money(sum((p.amount or 0) for p in keep.payments))
        db.session.commit()
    try:
        db.session.execute(text(
            "CREATE UNIQUE INDEX uq_settlement_line_labourer "
            "ON salary_settlement_lines (settlement_id, labourer_id)"
        ))
        db.session.commit()
    except Exception:
        db.session.rollback()


def migrate_company_clients():
    """Link existing work orders to CompanyClient rows without inventing vendor codes."""
    from collections import defaultdict
    existing = {c.name.lower(): c for c in CompanyClient.query.all()}
    groups = defaultdict(list)
    for o in WorkOrder.query.all():
        name = (o.client_name or "").strip()
        if not name:
            continue
        groups[name.lower()].append(o)
    changed = False
    for key, group in groups.items():
        client = existing.get(key)
        if not client:
            display = next(((o.client_name or "").strip() for o in group if (o.client_name or "").strip()), "")
            client = CompanyClient(
                name=display, short_name=derive_client_short_name(display),
                vendor_code="", active=True,
            )
            db.session.add(client)
            db.session.flush()
            existing[key] = client
            changed = True
        for o in group:
            if o.company_client_id != client.id:
                o.company_client_id = client.id
                changed = True
    if changed:
        db.session.commit()


def order_vendor_code(o):
    if getattr(o, "company_client", None):
        return (o.company_client.vendor_code or "").strip()
    return ""


def order_client_name(o):
    if getattr(o, "company_client", None):
        return o.company_client.name or ""
    return o.client_name or ""


def order_client_short_name(o):
    client = getattr(o, "company_client", None)
    if client:
        return (client.short_name or "").strip() or derive_client_short_name(client.name)
    return derive_client_short_name(order_client_name(o))


def order_ccc_label(o):
    parts = [order_client_short_name(o)]
    division = (o.division.name or "").strip() if getattr(o, "division", None) else ""
    if division:
        parts.append(division)
    return " · ".join(p for p in parts if p)


def latest_order_invoice(o):
    return TaxInvoice.query.filter_by(order_id=o.id).order_by(
        TaxInvoice.invoice_date.desc(), TaxInvoice.id.desc()
    ).first()


def order_invoice_fallback(o):
    """Read-only LOI/memo-date values stored on the latest invoice, used when the order field is blank."""
    inv = latest_order_invoice(o)
    if not inv:
        return {"invoice_loi_number": "", "invoice_loi_date": None, "invoice_memo_date": None}
    return {
        "invoice_loi_number": (inv.loi_number or "").strip() if not (o.loi_number or "").strip() else "",
        "invoice_loi_date": inv.loi_date.isoformat() if inv.loi_date and not o.loi_date else None,
        "invoice_memo_date": inv.memo_date.isoformat() if inv.memo_date and not o.memo_date else None,
    }


def order_material_asset_ids(order_id):
    rows = OrderMaterialAsset.query.filter_by(order_id=order_id, active=True).order_by(
        OrderMaterialAsset.id.asc()
    ).all()
    seen = set()
    out = []
    for row in rows:
        aid = (row.asset_id or "").strip()
        key = aid.casefold()
        if not aid or key in seen:
            continue
        seen.add(key)
        out.append(aid)
    return out


ORDER_REGISTER_COLUMNS = [
    ("order_number", "Order ID"),
    ("ccc", "C.C.C. Name"),
    ("po_number", "P.O. No."),
    ("subject", "Sub"),
    ("eoffice", "E-Office No"),
    ("asset_id", "Asset ID"),
    ("network", "Network No"),
    ("loi_no", "L.O.I. No"),
    ("loi_date", "L.O.I. Date"),
    ("commencement", "Commencement"),
    ("completion", "Completion"),
    ("note_sheet", "Note Sheet No & Date"),
    ("memo", "Memo No & Date"),
    ("req_no", "REQ No."),
    ("labour", "Labour Amount"),
    ("bill_sent_co_memo", "Bill Sent Co. Memo"),
    ("bill_sent_memo_no", "Bill Sent & Memo No"),
    ("division_memo_no", "Division Memo No"),
    ("mb_no", "M.B. No."),
    ("br_no", "BR No."),
    ("remarks", "Remarks"),
]
ORDER_REGISTER_KEYS = [k for k, _ in ORDER_REGISTER_COLUMNS]


def _register_date_text(value):
    if not value:
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%d-%m-%Y")
    return str(value)


def _register_pair(number, date_value):
    number = (number or "").strip()
    date_text = _register_date_text(date_value)
    if number and date_text:
        return f"{number} · {date_text}"
    return number or date_text


def order_register_asset_id(o, material_asset_ids=None):
    value = (o.asset_id or "").strip()
    if value:
        return value
    ids = material_asset_ids if material_asset_ids is not None else order_material_asset_ids(o.id)
    return ", ".join(ids)


def order_register_values(o, seq=0, material_asset_ids=None):
    inv_fallback = order_invoice_fallback(o)
    loi_no = (o.loi_number or "").strip() or inv_fallback["invoice_loi_number"]
    loi_date = o.loi_date or (parse_date(inv_fallback["invoice_loi_date"]) if inv_fallback["invoice_loi_date"] else None)
    memo_date = o.memo_date or (parse_date(inv_fallback["invoice_memo_date"]) if inv_fallback["invoice_memo_date"] else None)
    subject = (o.description or o.project_name or "").strip()
    ccc_division = (o.division.name or "").strip() if getattr(o, "division", None) else ""
    return {
        "order_number": (o.order_number or "").strip(),
        "ccc": order_ccc_label(o),
        "ccc_client": order_client_short_name(o),
        "ccc_division": ccc_division,
        "po_number": (o.po_number or "").strip(),
        "subject": subject,
        "eoffice": (o.wbs_number or "").strip(),
        "asset_id": order_register_asset_id(o, material_asset_ids),
        "network": (o.network_number or "").strip(),
        "loi_no": loi_no,
        "loi_date": _register_date_text(loi_date),
        "commencement": _register_date_text(o.due_date),
        "completion": _register_date_text(o.completion_date),
        "note_sheet": _register_pair(o.note_sheet_no, o.note_sheet_date),
        "memo": _register_pair(o.memo_number, memo_date),
        "req_no": (o.req_no or "").strip(),
        "labour": round(float(o.labour_value or 0), 2),
        "bill_sent_co_memo": (o.bill_sent_company_memo or "").strip(),
        "bill_sent_memo_no": (o.bill_sent_memo_no or "").strip(),
        "division_memo_no": (o.division_memo_no or "").strip(),
        "mb_no": (o.mb_no or "").strip(),
        "br_no": (o.br_no or "").strip(),
        "remarks": (o.remarks or "").strip(),
    }


def apply_company_client(o, data, allow_inactive=False):
    client = None
    raw_id = data.get("company_client_id") if "company_client_id" in data else None
    if raw_id not in (None, "", 0, "0"):
        try:
            cid = int(raw_id)
        except (TypeError, ValueError):
            abort(400, description="Invalid company client")
        client = db.get_or_404(CompanyClient, cid)
        if not client.active and not allow_inactive:
            abort(400, description="Select an active company / client")
    else:
        name = (data.get("client_name") or getattr(o, "client_name", None) or "").strip()
        if name:
            client = CompanyClient.query.filter(db.func.lower(CompanyClient.name) == name.lower()).first()
            if client and not client.active and not allow_inactive:
                client = None
    if client:
        o.company_client_id = client.id
        o.client_name = client.name
    return client


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def parse_date(value, field="date"):
    if not value:
        return None
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt, sample in (("%Y-%m-%d", text[:10]), ("%d-%m-%Y", text), ("%d/%m/%Y", text), ("%d.%m.%Y", text)):
        try:
            return datetime.strptime(sample, fmt).date()
        except ValueError:
            continue
    abort(400, description=f"Invalid {field}. Use dd-mm-yyyy.")


def parse_percent(value, field="Sundry charges"):
    if value in (None, ""):
        return 0.0
    try:
        amount = float(value)
    except (TypeError, ValueError):
        abort(400, description=f"{field} must be a number")
    if amount < 0:
        abort(400, description=f"{field} cannot be negative")
    return round(amount, 4)


def first_present(*values):
    for value in values:
        if value not in (None, ""):
            return value
    return None


def resolve_order_schedule_dates(data, existing=None, required=True):
    has_commencement = "due_date" in data or "commencement_date" in data
    has_completion = "completion_date" in data
    commencement_raw = first_present(data.get("due_date"), data.get("commencement_date"))
    completion_raw = first_present(data.get("completion_date"))
    if has_commencement:
        commencement = parse_date(commencement_raw, "Date of commencement") if commencement_raw else None
    else:
        commencement = existing.due_date if existing else None
    if has_completion:
        completion = parse_date(completion_raw, "Date of completion") if completion_raw else None
    else:
        completion = existing.completion_date if existing else None
    if required:
        if commencement is None:
            abort(400, description="Date of commencement is required")
        if completion is None:
            abort(400, description="Date of completion is required")
    if commencement and completion and completion < commencement:
        abort(400, description="Date of completion must not be earlier than date of commencement")
    return commencement, completion


def num(value, default=0.0):
    if value in (None, ""):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def money(value, field):
    """Parse a non-negative currency amount; abort(400) on invalid input."""
    if value in (None, ""):
        return 0.0
    try:
        amount = float(value)
    except (TypeError, ValueError):
        abort(400, description=f"{field} must be a valid number")
    if amount < 0:
        abort(400, description=f"{field} cannot be negative")
    return round(amount, 2)


def created_token(user):
    payload = {
        "sub": user.id,
        "username": user.username,
        "role": user.role,
        "name": user.full_name,
        "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS),
    }
    return jwt.encode(payload, SECRET, algorithm="HS256")


def auth_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        header = request.headers.get("Authorization", "")
        token = header[7:] if header.startswith("Bearer ") else request.args.get("token")
        if not token:
            return jsonify({"error": "Authentication required"}), 401
        try:
            data = jwt.decode(token, SECRET, algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Session expired. Please sign in again."}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Invalid session"}), 401
        user = db.session.get(User, data.get("sub"))
        if not user or not user.active:
            return jsonify({"error": "Account unavailable"}), 401
        g.user = user
        return fn(*args, **kwargs)
    return wrapper


def is_admin_user():
    user = getattr(g, "user", None)
    return bool(user and (user.role or "").strip().lower() == "admin")


def audit(entity, entity_id, action, details=""):
    db.session.add(AuditLog(
        entity=entity, entity_id=entity_id, action=action,
        details=details, user_name=getattr(g, "user", None).username if getattr(g, "user", None) else "system",
    ))


SETTINGS_DEFAULTS = {
    "company_name": "M/S I. S. ENTERPRISE",
    "company_legal_name": "M/S I. S. ENTERPRISE",
    "company_tagline": "West Bengal Govt. License Electrical Contractor, Electrical Supervisor & General Order Suppliers",
    "company_address": "Vill+PO: Dhalittha, PS: Basirhat, North 24 Parganas, Pin: 743412",
    "company_phone": "9851712631, 9732101269",
    "company_phones": "",
    "company_email": "sujitsarkar2631@gmail.com",
    "gst_number": "19BYWPS3518N1ZA",
    "company_pan": "BYWPS3518N",
    "bank_account_name": "M/S. I. S. Enterprise",
    "bank_name": "Bank of India",
    "bank_account_number": "428210110000031",
    "bank_branch": "Haroa, Gandharhapur",
    "bank_ifsc": "BKID0004287",
    "currency": "INR",
    "stock_enabled": "true",
    "advance_recovery_policy": "none",
    "backup_note": "Back up the MySQL database electrical_contractor_portal and the uploads folder together. Keep backend/portal.db as a SQLite snapshot.",
    "company_pad": "",
    "mb_bill_template": "",
}
SETTINGS_KEYS = list(SETTINGS_DEFAULTS.keys())

TEMPLATE_DIR = BASE_DIR / "templates"
DEFAULT_MB_TEMPLATE = TEMPLATE_DIR / "mb_bill_template.pdf"


def company_pad_filename(value=""):
    name = Path(str(value or "")).name
    if not name or name in (".", ".."):
        return ""
    return name


def company_pad_file(name=""):
    stored = company_pad_filename(name)
    if not stored:
        return None
    path = UPLOAD_DIR / stored
    if path.exists() and path.is_file():
        return path
    return None


def mb_template_filename(value=""):
    name = Path(str(value or "")).name
    if not name or name in (".", ".."):
        return ""
    return name


def mb_template_file(name=""):
    stored = mb_template_filename(name)
    if not stored:
        return None
    path = UPLOAD_DIR / stored
    if path.exists() and path.is_file():
        return path
    return None


def active_mb_template():
    """Return the admin-uploaded MB template, else the bundled original."""
    row = Setting.query.filter_by(key="mb_bill_template").first()
    uploaded = mb_template_file(row.value if row else "")
    if uploaded:
        return uploaded
    if DEFAULT_MB_TEMPLATE.exists():
        return DEFAULT_MB_TEMPLATE
    return None


def parse_phone_list(value):
    """Return a clean list of phone numbers from a JSON list or comma string."""
    if value in (None, ""):
        return []
    if isinstance(value, (list, tuple)):
        items = value
    else:
        text = str(value).strip()
        if not text:
            return []
        items = None
        if text.startswith("["):
            try:
                parsed = json.loads(text)
                if isinstance(parsed, list):
                    items = parsed
            except (ValueError, TypeError):
                items = None
        if items is None:
            items = text.split(",")
    cleaned = []
    for item in items:
        phone = str(item or "").strip()
        if phone and phone not in cleaned:
            cleaned.append(phone)
    return cleaned


def load_settings():
    data = dict(SETTINGS_DEFAULTS)
    data.update({row.key: row.value for row in Setting.query.all() if row.key})
    data["stock_enabled"] = "true" if str(data.get("stock_enabled") or "").strip().lower() in ("1", "true", "yes", "on") else "false"
    data["currency"] = "INR"
    data["advance_recovery_policy"] = payroll_mod.recovery_policy_value(data.get("advance_recovery_policy"))
    data["company_pad"] = company_pad_filename(data.get("company_pad"))
    pad_file = company_pad_file(data["company_pad"])
    data["company_pad_url"] = "/api/settings/company-pad" if pad_file else ""
    data["company_pad_missing"] = bool(data["company_pad"] and not pad_file)
    data["company_pad_warning"] = (
        f"Saved company pad {data['company_pad']} is missing from the uploads folder. Upload it again so Tax Invoice PDFs keep the letterhead."
        if data["company_pad_missing"] else ""
    )
    phones = parse_phone_list(data.get("company_phones"))
    if not phones:
        phones = parse_phone_list(data.get("company_phone"))
    data["company_phones"] = phones
    if phones:
        data["company_phone"] = ", ".join(phones)
    data["mb_bill_template"] = mb_template_filename(data.get("mb_bill_template"))
    template_path = active_mb_template()
    data["mb_bill_template_url"] = "/api/settings/mb-bill-template" if template_path else ""
    data["mb_bill_template_source"] = "custom" if mb_template_file(data["mb_bill_template"]) else ("bundled" if template_path else "")
    return data


def stock_enabled():
    return load_settings().get("stock_enabled") == "true"


def company_meta():
    s = load_settings()
    phones = s.get("company_phones") or parse_phone_list(s.get("company_phone"))
    return {
        "company_name": s.get("company_name") or SETTINGS_DEFAULTS["company_name"],
        "company_legal_name": s.get("company_legal_name") or s.get("company_name") or SETTINGS_DEFAULTS["company_name"],
        "company_tagline": s.get("company_tagline") or "",
        "company_address": s.get("company_address") or "",
        "company_phone": ", ".join(phones) if phones else (s.get("company_phone") or ""),
        "company_phones": phones,
        "company_email": s.get("company_email") or "",
        "gst_number": s.get("gst_number") or "",
        "company_pan": s.get("company_pan") or "",
        "bank_account_name": s.get("bank_account_name") or "",
        "bank_name": s.get("bank_name") or "",
        "bank_account_number": s.get("bank_account_number") or "",
        "bank_branch": s.get("bank_branch") or "",
        "bank_ifsc": s.get("bank_ifsc") or "",
        "currency": "INR",
        "stock_enabled": s.get("stock_enabled") == "true",
    }


def require_stock_enabled():
    if not stock_enabled():
        abort(400, description="Stock management is disabled in Settings.")


@app.errorhandler(400)
def bad_request(e):
    return jsonify({"error": getattr(e, "description", "Bad request")}), 400


@app.errorhandler(404)
def not_found(e):
    return jsonify({"error": "Record not found"}), 404


@app.errorhandler(413)
def too_large(e):
    return jsonify({"error": "File is too large. Maximum size is 10 MB."}), 413


@app.errorhandler(500)
def server_error(e):
    db.session.rollback()
    return jsonify({"error": "An unexpected server error occurred"}), 500


def next_code(model, field, prefix, width=4):
    rows = db.session.query(getattr(model, field)).all()
    highest = 0
    for (value,) in rows:
        if not value:
            continue
        m = re.search(r"(\d+)$", value)
        if m:
            highest = max(highest, int(m.group(1)))
    return f"{prefix}{highest + 1:0{width}d}"


WORK_ORDER_NUMBER_PREFIX = "IS"
WORK_ORDER_NUMBER_RE = re.compile(r"^IS/(\d{2}-\d{2})/(\d+)$", re.IGNORECASE)


def indian_financial_year(order_date):
    if not order_date:
        order_date = date.today()
    year = order_date.year
    if order_date.month < 4:
        start = year - 1
    else:
        start = year
    return f"{str(start)[-2:]}-{str(start + 1)[-2:]}"


def format_work_order_number(fy, seq):
    seq = int(seq)
    padded = f"{seq:03d}" if seq < 1000 else str(seq)
    return f"{WORK_ORDER_NUMBER_PREFIX}/{fy}/{padded}"


def max_existing_work_order_seq(fy):
    prefix = f"{WORK_ORDER_NUMBER_PREFIX}/{fy}/"
    highest = 0
    for (value,) in db.session.query(WorkOrder.order_number).all():
        text = str(value or "").strip()
        if not text.upper().startswith(prefix.upper()):
            continue
        m = WORK_ORDER_NUMBER_RE.match(text)
        if m and m.group(1) == fy:
            highest = max(highest, int(m.group(2)))
    return highest


def preview_work_order_number(order_date):
    fy = indian_financial_year(order_date)
    row = db.session.get(WorkOrderSequence, fy)
    last = row.last_number if row else 0
    last = max(last, max_existing_work_order_seq(fy))
    return format_work_order_number(fy, last + 1), fy, last + 1


def allocate_work_order_number(order_date):
    fy = indian_financial_year(order_date)
    row = WorkOrderSequence.query.filter_by(financial_year=fy).with_for_update().first()
    if row is None:
        try:
            with db.session.begin_nested():
                row = WorkOrderSequence(financial_year=fy, last_number=max_existing_work_order_seq(fy))
                db.session.add(row)
                db.session.flush()
        except IntegrityError:
            row = WorkOrderSequence.query.filter_by(financial_year=fy).with_for_update().first()
    if row is None:
        abort(400, description="Could not allocate a unique work order number")
    existing_max = max_existing_work_order_seq(fy)
    if existing_max > (row.last_number or 0):
        row.last_number = existing_max
    for _ in range(20):
        row.last_number = int(row.last_number or 0) + 1
        number = format_work_order_number(fy, row.last_number)
        clash = WorkOrder.query.filter(db.func.lower(WorkOrder.order_number) == number.lower()).first()
        if not clash:
            db.session.flush()
            return number
    abort(400, description="Could not allocate a unique work order number")


TAX_INVOICE_MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
TAX_INVOICE_NUMBER_RE = re.compile(r"^IS/(\d{2}-\d{2})/([A-Z]{3})/(\d+)$", re.IGNORECASE)
INVOICE_DIR = UPLOAD_DIR / "invoices"


def tax_invoice_month_code(invoice_date):
    if not invoice_date:
        invoice_date = date.today()
    return TAX_INVOICE_MONTHS[invoice_date.month - 1]


def format_tax_invoice_number(fy, month_code, seq):
    seq = int(seq)
    padded = f"{seq:03d}" if seq < 1000 else str(seq)
    return f"IS/{fy}/{month_code}/{padded}"


def max_existing_tax_invoice_seq(fy, month_code):
    prefix = f"IS/{fy}/{month_code}/"
    highest = 0
    for (value,) in db.session.query(TaxInvoice.invoice_number).all():
        text = str(value or "").strip()
        if not text.upper().startswith(prefix.upper()):
            continue
        m = TAX_INVOICE_NUMBER_RE.match(text)
        if m and m.group(1) == fy and m.group(2).upper() == month_code:
            highest = max(highest, int(m.group(3)))
    return highest


def preview_tax_invoice_number(invoice_date):
    fy = indian_financial_year(invoice_date)
    month_code = tax_invoice_month_code(invoice_date)
    row = TaxInvoiceSequence.query.filter_by(financial_year=fy, month_code=month_code).first()
    last = row.last_number if row else 0
    last = max(last, max_existing_tax_invoice_seq(fy, month_code))
    return format_tax_invoice_number(fy, month_code, last + 1), fy, month_code, last + 1


def allocate_tax_invoice_number(invoice_date):
    fy = indian_financial_year(invoice_date)
    month_code = tax_invoice_month_code(invoice_date)
    row = TaxInvoiceSequence.query.filter_by(
        financial_year=fy, month_code=month_code
    ).with_for_update().first()
    if row is None:
        try:
            with db.session.begin_nested():
                row = TaxInvoiceSequence(
                    financial_year=fy,
                    month_code=month_code,
                    last_number=max_existing_tax_invoice_seq(fy, month_code),
                )
                db.session.add(row)
                db.session.flush()
        except IntegrityError:
            row = TaxInvoiceSequence.query.filter_by(
                financial_year=fy, month_code=month_code
            ).with_for_update().first()
    if row is None:
        abort(400, description="Could not allocate a unique tax invoice number")
    existing_max = max_existing_tax_invoice_seq(fy, month_code)
    if existing_max > (row.last_number or 0):
        row.last_number = existing_max
    for _ in range(20):
        row.last_number = int(row.last_number or 0) + 1
        number = format_tax_invoice_number(fy, month_code, row.last_number)
        clash = TaxInvoice.query.filter(db.func.lower(TaxInvoice.invoice_number) == number.lower()).first()
        if not clash:
            db.session.flush()
            return number, fy, month_code, row.last_number
    abort(400, description="Could not allocate a unique tax invoice number")


def parse_salary_type(value, fallback="daily"):
    text = (value or fallback or "daily").strip().lower()
    if text not in payroll_mod.SALARY_TYPES:
        abort(400, description="Salary type must be Daily Wage, Monthly Salary or Other")
    return text


def parse_leave_policy(value, fallback="fixed"):
    text = (value or fallback or "fixed").strip().lower()
    if text not in payroll_mod.LEAVE_POLICIES:
        abort(400, description="Leave policy must be fixed or pro_rata")
    return text


def apply_labourer_pay(labourer, data, is_new=False):
    salary_type = parse_salary_type(data.get("salary_type"), labourer.salary_type if not is_new else "daily")
    leave_policy = parse_leave_policy(data.get("leave_policy"), labourer.leave_policy if not is_new else "fixed")
    daily_wage = money(data.get("daily_wage"), "Daily wage") if "daily_wage" in data or is_new else (labourer.daily_wage or 0)
    monthly_salary = money(data.get("monthly_salary"), "Monthly salary") if "monthly_salary" in data or is_new else (labourer.monthly_salary or 0)
    overtime_rate = money(data.get("overtime_rate"), "Overtime rate") if "overtime_rate" in data or is_new else (labourer.overtime_rate or 0)
    if salary_type == "monthly" and monthly_salary <= 0:
        abort(400, description="Monthly salary is required for monthly labourers")
    if salary_type == "daily" and daily_wage <= 0:
        abort(400, description="Daily wage is required for daily-wage labourers")
    if salary_type == "other":
        daily_wage = 0
        monthly_salary = 0
        overtime_rate = 0
    labourer.salary_type = salary_type
    labourer.leave_policy = leave_policy
    labourer.daily_wage = daily_wage
    labourer.monthly_salary = monthly_salary
    labourer.overtime_rate = overtime_rate
    return labourer


def labourer_pay_summary(labourer):
    outstanding, _ = payroll_mod.outstanding_advances(labourer.id)
    return {
        "advance_outstanding": outstanding,
        "current_rate_label": (
            f"Monthly {payroll_mod.money(labourer.monthly_salary)}"
            if (labourer.salary_type or "daily") == "monthly"
            else (
                "Assignment quantity x rate"
                if (labourer.salary_type or "daily") == "other"
                else f"Daily {payroll_mod.money(labourer.daily_wage)}"
            )
        ),
    }


def serialize_advance(row, include_history=False):
    extra = None
    if include_history:
        extra = {"recoveries": [r.to_dict() for r in row.recoveries]}
    data = row.to_dict(extra)
    data["status_label"] = display_advance_status(data.get("status"))
    return data


def parse_advance_method(value, fallback="Cash"):
    method = (value or fallback or "Cash").strip()
    if method not in payroll_mod.ADVANCE_METHODS:
        abort(400, description="Payment method must be Cash, Bank Transfer, UPI or Other")
    return method


def display_advance_status(status):
    return {
        "open": "Pending",
        "partial": "Partially Adjusted",
        "recovered": "Fully Adjusted",
        "reversed": "Reversed",
        "pending": "Pending",
        "outstanding": "Outstanding",
    }.get((status or "open").lower(), status or "Pending")


def canonical_settlement_lines(settlement):
    by_labourer = {}
    for line in sorted(settlement.lines, key=lambda x: x.id or 0):
        current = by_labourer.get(line.labourer_id)
        if current is None:
            by_labourer[line.labourer_id] = line
        elif payroll_mod.money(line.paid_amount) > payroll_mod.money(current.paid_amount):
            by_labourer[line.labourer_id] = line
    return sorted(by_labourer.values(), key=lambda x: x.id or 0)


def settlement_totals(settlement):
    payload = []
    for x in canonical_settlement_lines(settlement):
        payload.append({
            "gross_amount": x.gross_amount,
            "base_earnings": getattr(x, "base_earnings", 0) or 0,
            "overtime_amount": x.overtime_amount,
            "overtime_hours": getattr(x, "overtime_hours", 0) or 0,
            "period_advance_total": getattr(x, "period_advance_total", 0) or 0,
            "advance_deduction": x.advance_deduction,
            "other_deductions": x.other_deductions,
            "other_additions": x.adjustment_amount or 0,
            "adjustment_amount": x.adjustment_amount or 0,
            "net_payable": x.net_payable,
            "paid_amount": x.paid_amount,
            "opening_advance": getattr(x, "opening_advance", 0) or 0,
            "closing_advance": getattr(x, "closing_advance", 0) or 0,
            "previous_advance": getattr(x, "advance_outstanding", 0) or 0,
            "adjusted_this_month": x.advance_deduction,
            "remaining_advance": getattr(x, "closing_advance", 0) or 0,
            "net_recoverable": getattr(x, "closing_advance", 0) or 0,
            "unmarked_days": getattr(x, "unmarked_days", 0) or 0,
            "salary_type": x.salary_type,
            "monthly_salary": x.monthly_salary,
            "daily_wage": x.daily_wage,
        })
    return payroll_mod.month_summary_totals(payload)


def serialize_settlement(settlement, include_lines=False):
    extra = settlement_totals(settlement)
    extra["recovery_policy"] = payroll_mod.recovery_policy_value()
    if include_lines:
        extra["lines"] = [serialize_settlement_line(x) for x in canonical_settlement_lines(settlement)]
    return settlement.to_dict(extra)


def serialize_settlement_line(line):
    recoveries = [r.to_dict() for r in line.recoveries if not getattr(r, "reversed_at", None)]
    remaining = payroll_mod.money(max(0.0, (line.net_payable or 0) - (line.paid_amount or 0)))
    previous = payroll_mod.money(line.advance_outstanding)
    deducted = payroll_mod.money(line.advance_deduction)
    remaining_advance = payroll_mod.money(getattr(line, "closing_advance", 0) or max(0.0, previous - deducted))
    extra = {
        "payments": [p.to_dict() for p in line.payments],
        "recoveries": recoveries,
        "advances": payroll_mod.outstanding_advances(line.labourer_id, exclude_settlement_id=line.settlement_id)[1] if line.labourer_id else [],
        "payment_status": payroll_mod.display_payment_status(line.paid_amount, line.net_payable),
        "remaining": remaining,
        "can_pay": remaining > 0,
        "previous_advance": previous,
        "adjusted_this_month": deducted,
        "remaining_advance": remaining_advance,
        "net_recoverable": remaining_advance,
        "adjustment_status": payroll_mod.advance_adjustment_status(previous, deducted, remaining_advance),
        "suggested_advance_deduction": payroll_mod.suggested_pay_deduction(
            previous, line.gross_amount, line.other_deductions
        ),
        "assignment_items": [x.to_dict() for x in (line.assignment_items or [])],
    }
    if line.settlement and line.labourer:
        try:
            year, month, month_key = payroll_mod.parse_month(line.settlement.month)
            start, end = payroll_mod.month_bounds(year, month)
            extra["period_advance_total"], extra["period_advances"] = payroll_mod.advances_in_period(line.labourer_id, start, end)
            extra["period_recovered_total"], extra["period_recoveries"] = payroll_mod.recoveries_in_period(
                line.labourer_id, month_key, exclude_settlement_id=None
            )
            stored_opening = getattr(line, "opening_advance", None)
            extra["opening_advance"] = stored_opening if stored_opening is not None else payroll_mod.opening_advance_balance(
                line.labourer_id, start, line.settlement_id
            )
            extra["closing_advance"] = payroll_mod.money(max(
                0.0,
                (extra.get("opening_advance") or 0) + (extra.get("period_advance_total") or 0) - (line.advance_deduction or 0),
            ))
            extra["remaining_advance"] = extra["closing_advance"]
            extra["net_recoverable"] = extra["closing_advance"]
            extra["adjustment_status"] = payroll_mod.advance_adjustment_status(
                extra.get("previous_advance") or 0, line.advance_deduction or 0, extra["closing_advance"]
            )
            if (line.salary_type or "daily") == "other":
                extra["work_items"] = payroll_mod.other_work_items(
                    line.labourer_id, start, end, include_prior_unpaid=True, exclude_settlement_id=line.settlement_id
                )
                extra["eligible_assignments"] = [row for row in extra["work_items"] if payroll_mod.money(row.get("remaining")) > 0]
                extra["assignment_items"] = [x.to_dict() for x in (line.assignment_items or [])]
                extra["selected_assignments"] = extra["assignment_items"] or extra["eligible_assignments"]
                extra["quantity_totals"] = payroll_mod.quantity_totals(extra["selected_assignments"])
                extra["assignment_earnings"] = payroll_mod.money(line.base_earnings)
                extra["present_days"] = 0
                extra["absent_days"] = 0
                extra["unmarked_days"] = 0
                extra["payable_days"] = 0
                extra["overtime_details"] = []
                extra["overtime_hours"] = 0
                extra["overtime_days"] = 0
                extra["overtime_amount"] = 0
                extra["pending_overtime_hours"] = 0
                extra["hours_worked"] = 0
                extra["hours_incomplete"] = 0
                extra["overtime_pending"] = 0
            else:
                ot_info = attendance_mod.overtime_details_for(line.labourer, start, end)
                extra["overtime_details"] = ot_info.get("days") or []
                extra["hours_worked"] = ot_info.get("hours_worked") if ot_info.get("hours_worked") is not None else sum((d.get("hours_worked") or 0) for d in extra["overtime_details"])
                extra["pending_overtime_hours"] = ot_info.get("pending_overtime_hours") or 0
                extra["hours_incomplete"] = ot_info.get("hours_incomplete") or 0
                extra["overtime_pending"] = ot_info.get("overtime_pending") or 0
                extra["overtime_hours"] = ot_info.get("approved_overtime_hours") or 0
                extra["overtime_days"] = (extra["overtime_hours"] or 0) / payroll_mod.STANDARD_DAY_HOURS if extra["overtime_hours"] else 0
                extra["overtime_amount"] = payroll_mod.money(sum((d.get("overtime_amount") or 0) for d in extra["overtime_details"] if d.get("overtime_approved")))
        except ValueError:
            extra["period_advances"] = []
            extra["period_advance_total"] = getattr(line, "period_advance_total", 0) or 0
    return payroll_mod.enrich_line_display(line.to_dict(extra))


def apply_line_preview(line, preview):
    line.salary_type = preview["salary_type"]
    line.daily_wage = preview["daily_wage"]
    line.monthly_salary = preview["monthly_salary"]
    line.leave_policy = preview["leave_policy"]
    line.overtime_rate = preview["overtime_rate"]
    line.payable_days = preview["payable_days"]
    line.present_days = preview.get("present_days", preview["payable_days"])
    line.absent_days = preview.get("absent_days", 0)
    line.unmarked_days = preview.get("unmarked_days", 0)
    line.working_days = preview["working_days"]
    line.overtime_days = preview["overtime_days"]
    line.overtime_hours = preview.get("overtime_hours") or 0
    line.overtime_amount = preview["overtime_amount"]
    line.base_earnings = preview.get("base_earnings") or 0
    line.gross_amount = preview["gross_amount"]
    line.opening_advance = preview.get("opening_advance") or 0
    line.period_advance_total = preview.get("period_advance_total") or 0
    line.closing_advance = preview.get("closing_advance") or 0
    line.advance_outstanding = preview["advance_outstanding"]
    line.advance_deduction = preview["advance_deduction"]
    line.other_deductions = preview["other_deductions"]
    line.other_deduction_notes = preview.get("other_deduction_notes") or ""
    line.adjustment_amount = preview.get("other_additions", preview.get("adjustment_amount") or 0)
    line.adjustment_reason = preview.get("other_addition_notes") or preview.get("adjustment_reason") or ""
    line.net_payable = preview["net_payable"]
    line.notes = preview.get("notes") or ""
    line.warnings_json = json.dumps(preview.get("warnings") or [])
    snapshot_line_assignment_items(line, preview)
    return line


def snapshot_line_assignment_items(line, preview=None):
    if not line.id:
        db.session.flush()
    if (line.salary_type or "daily") != "other":
        for item in list(line.assignment_items or []):
            db.session.delete(item)
        return
    selected = (preview or {}).get("selected_assignments") or []
    existing = {int(item.assignment_id): item for item in list(line.assignment_items or [])}
    keep = set()
    for row in selected:
        try:
            aid = int(row.get("assignment_id") or 0)
        except (TypeError, ValueError):
            continue
        if not aid:
            continue
        keep.add(aid)
        item = existing.get(aid)
        remaining_now = payroll_mod.money(row.get("remaining"))
        amount = remaining_now
        if not item:
            item = SalaryAssignmentItem(
                settlement_line_id=line.id,
                assignment_id=aid,
                labourer_id=line.labourer_id,
                paid_amount=0,
            )
            db.session.add(item)
        item.quantity = payroll_mod.money(row.get("quantity"))
        item.unit = (row.get("unit") or "").strip()
        item.rate_per_unit = payroll_mod.money(row.get("rate_per_unit"))
        item.amount = amount
        raw_date = row.get("work_date")
        if isinstance(raw_date, date):
            item.work_date = raw_date
        elif raw_date:
            try:
                item.work_date = date.fromisoformat(str(raw_date)[:10])
            except ValueError:
                item.work_date = None
        else:
            item.work_date = None
        item.order_number = row.get("order_number") or ""
        item.assignment_code = row.get("assignment_code") or ""
        item.project_description = row.get("project_description") or ""
    for aid, item in existing.items():
        if aid not in keep and payroll_mod.money(item.paid_amount) <= 0:
            db.session.delete(item)


def allocate_other_payment(line, amount):
    amount = payroll_mod.money(amount)
    if (line.salary_type or "daily") != "other" or amount <= 0:
        return
    if not line.assignment_items and line.labourer and line.settlement:
        year, month, _ = payroll_mod.parse_month(line.settlement.month)
        preview = payroll_mod.preview_labourer(
            line.labourer, year, month, exclude_settlement_id=line.settlement_id
        )
        snapshot_line_assignment_items(line, preview)
        db.session.flush()
    remaining_pay = amount
    items = sorted(line.assignment_items or [], key=lambda x: (x.work_date or date.min, x.id or 0))
    for item in items:
        due = payroll_mod.money(max(0.0, (item.amount or 0) - (item.paid_amount or 0)))
        if due <= 0 or remaining_pay <= 0:
            continue
        applied = payroll_mod.money(min(due, remaining_pay))
        item.paid_amount = payroll_mod.money((item.paid_amount or 0) + applied)
        current = db.session.execute(
            db.select(assignment_labourers.c.paid_amount)
            .where(assignment_labourers.c.assignment_id == item.assignment_id)
            .where(assignment_labourers.c.labourer_id == line.labourer_id)
        ).scalar()
        db.session.execute(
            assignment_labourers.update()
            .where(assignment_labourers.c.assignment_id == item.assignment_id)
            .where(assignment_labourers.c.labourer_id == line.labourer_id)
            .values(paid_amount=payroll_mod.money(payroll_mod.money(current) + applied))
        )
        remaining_pay = payroll_mod.money(remaining_pay - applied)


def rebuild_line_recoveries(line):
    now = datetime.utcnow()
    actor = getattr(getattr(g, "user", None), "username", None) or "admin"
    for recovery in list(line.recoveries):
        if getattr(recovery, "reversed_at", None):
            continue
        recovery.reversed_at = now
        recovery.reversed_by = actor
        recovery.reversal_reason = recovery.reversal_reason or "Settlement recalculated"
    db.session.flush()
    payroll_mod.apply_advance_recoveries(line, line.labourer_id, line.advance_deduction, created_by=actor)
    payroll_mod.refresh_advance_status(line.labourer_id)


def assignment_actuals(a, labour_total=None):
    material_actual = sum((m.qty_used or 0) * (m.actual_unit_price or 0) for m in a.materials)
    labour_expenses = sum((e.actual_amount or 0) for e in a.expenses if e.category == "Labour")
    other_expenses = sum((e.actual_amount or 0) for e in a.expenses if e.category != "Labour")
    base_labour = a.actual_labour_cost or 0
    if not base_labour and labour_total is not None:
        base_labour = labour_total
    labour_actual = round(base_labour + labour_expenses, 2)
    total = round(labour_actual + material_actual + other_expenses, 2)
    return {
        "material_actual": round(material_actual, 2),
        "expense_actual": round(other_expenses, 2),
        "labour_actual": labour_actual,
        "total_actual": total,
    }


def assignment_paid_total(a):
    return round(sum((p.amount or 0) for p in (a.payments or [])), 2)


def assignment_payable_amount(a, actuals=None):
    if a.confirmed_payable not in (None, ""):
        return round(float(a.confirmed_payable or 0), 2)
    actuals = actuals or assignment_actuals(a)
    if (actuals.get("total_actual") or 0) > 0:
        return round(actuals["total_actual"], 2)
    return round(a.total_estimated or 0, 2)


def assignment_payment_status(paid, payable):
    paid = round(float(paid or 0), 2)
    payable = round(float(payable or 0), 2)
    if paid <= 0:
        return "Unpaid"
    if payable > 0 and paid + 0.009 >= payable:
        return "Paid"
    return "Partially Paid"


def assignment_payment_summary(a, actuals=None):
    actuals = actuals or assignment_actuals(a)
    payable = assignment_payable_amount(a, actuals)
    paid = assignment_paid_total(a)
    remaining = round(max(0.0, payable - paid), 2)
    return {
        "payable_amount": payable,
        "paid_amount": paid,
        "balance_due": remaining,
        "payment_status": assignment_payment_status(paid, payable),
        "payment_count": len(a.payments or []),
        "payable_confirmed": a.confirmed_payable not in (None, ""),
    }


def assignment_with_costs(a, include_payments=False):
    d = a.to_dict()
    labour_rows, labour_total = assignment_labour_rows(a)
    actuals = assignment_actuals(a, labour_total)
    d.update(actuals)
    d["variance"] = round(d["total_estimated"] - d["total_actual"], 2)
    d["labour_allocations"] = labour_rows
    d["computed_labour_cost"] = labour_total
    d.update(assignment_payment_summary(a, actuals))
    if include_payments:
        d["payments"] = [p.to_dict() for p in sorted(a.payments or [], key=lambda x: (x.payment_date or date.min, x.id), reverse=True)]
    return d


def daily_rate_for(labourer, wage_override=None):
    if wage_override not in (None, ""):
        try:
            override = float(wage_override)
        except (TypeError, ValueError):
            abort(400, description="Wage override must be a valid number")
        if override < 0:
            abort(400, description="Wage override cannot be negative")
        return round(override, 2)
    if (labourer.salary_type or "daily") == "monthly":
        return 0.0
    return round(float(labourer.daily_wage or 0), 2)


def labour_alloc_map(assignment):
    rows = db.session.execute(
        db.select(assignment_labourers)
        .where(assignment_labourers.c.assignment_id == assignment.id)
    ).mappings().all()
    return {int(r["labourer_id"]): r for r in rows}


def assignment_labour_rows(assignment, attendance_cache=None, share_counts=None):
    alloc = labour_alloc_map(assignment)
    rows = []
    total = 0.0
    work_date = assignment.work_date
    labourer_ids = [labourer.id for labourer in assignment.labourers]
    if attendance_cache is None and work_date and labourer_ids:
        attendance_cache = attendance_mod.attendance_map(labourer_ids, work_date, work_date)
    if share_counts is None and work_date and labourer_ids:
        share_counts = attendance_mod.assignment_day_counts(work_date, labourer_ids)
    for labourer in assignment.labourers:
        link = alloc.get(labourer.id) or {}
        planned_days = float(link.get("days") or 1)
        if planned_days <= 0:
            planned_days = 1.0
        att_row = ((attendance_cache or {}).get(labourer.id) or {}).get(work_date) if work_date else None
        att_status = att_row.status if att_row else attendance_mod.UNMARKED
        present = att_status == attendance_mod.PRESENT
        actual_days = attendance_mod.actual_days_for(labourer.id, work_date, attendance_cache, share_counts) if work_date else 0.0
        wage_override = link.get("wage_override")
        salary_type = labourer.salary_type or "daily"
        other = salary_type == "other"
        monthly = salary_type == "monthly" and wage_override in (None, "")
        quantity = payroll_mod.money(link.get("quantity"))
        unit = (link.get("unit") or "").strip()
        rate_per_unit = payroll_mod.money(link.get("rate_per_unit"))
        stored_amount = payroll_mod.money(link.get("line_amount"))
        paid_amount = payroll_mod.money(link.get("paid_amount"))
        if other:
            daily_rate = rate_per_unit
            line_cost = payroll_mod.other_line_amount(quantity, rate_per_unit, stored_amount)
        else:
            daily_rate = daily_rate_for(labourer, wage_override)
            line_cost = 0.0 if monthly else round(daily_rate * actual_days, 2)
        remaining = payroll_mod.money(max(0.0, line_cost - paid_amount))
        if paid_amount <= 0:
            pay_status = "Unpaid"
        elif remaining <= 0:
            pay_status = "Paid"
        else:
            pay_status = "Partially Paid"
        total += line_cost
        rows.append({
            "labourer_id": labourer.id,
            "labour_code": labourer.labour_code,
            "full_name": labourer.full_name,
            "category": labourer.category,
            "photo_url": f"/api/labourers/{labourer.id}/photo" if labourer.photo else "",
            "salary_type": salary_type,
            "daily_wage": labourer.daily_wage or 0,
            "monthly_salary": labourer.monthly_salary or 0,
            "days": planned_days,
            "planned_days": planned_days,
            "actual_days": actual_days,
            "attendance_status": att_status,
            "present": present,
            "wage_override": wage_override,
            "daily_rate": daily_rate,
            "quantity": quantity,
            "unit": unit,
            "rate_per_unit": rate_per_unit,
            "line_amount": line_cost,
            "paid_amount": paid_amount,
            "remaining": remaining,
            "payment_status": pay_status,
            "alloc_remarks": link.get("remarks") or "",
            "line_cost": line_cost,
            "monthly_excluded": monthly,
        })
    return rows, round(total, 2)


def set_assignment_labourers(assignment, allocations):
    if assignment.id is None:
        db.session.add(assignment)
        db.session.flush()
    previous = labour_alloc_map(assignment) if assignment.id else {}
    db.session.execute(
        assignment_labourers.delete().where(assignment_labourers.c.assignment_id == assignment.id)
    )
    computed = 0.0
    seen = set()
    for item in allocations or []:
        if isinstance(item, dict):
            lid = item.get("labourer_id") or item.get("id")
            days_raw = item.get("days", 1)
            wage_override = item.get("wage_override")
            quantity_raw = item.get("quantity")
            unit = (item.get("unit") or "").strip()
            rate_raw = item.get("rate_per_unit") if item.get("rate_per_unit") not in (None, "") else item.get("rate")
            remarks = (item.get("remarks") or item.get("alloc_remarks") or "").strip()
        else:
            lid = item
            days_raw = 1
            wage_override = None
            quantity_raw = None
            unit = ""
            rate_raw = None
            remarks = ""
        try:
            lid = int(lid)
        except (TypeError, ValueError):
            abort(400, description="Invalid labourer")
        if lid in seen:
            continue
        seen.add(lid)
        labourer = db.session.get(Labourer, lid)
        if not labourer:
            abort(400, description="Labourer not found")
        try:
            days = float(days_raw if days_raw not in (None, "") else 1)
        except (TypeError, ValueError):
            abort(400, description=f"Working days for {labourer.full_name} must be a number")
        override_value = None
        if wage_override not in (None, ""):
            override_value = money(wage_override, "Wage override")
        salary_type = labourer.salary_type or "daily"
        quantity = None
        rate_per_unit = None
        line_amount = 0.0
        paid_amount = payroll_mod.money((previous.get(lid) or {}).get("paid_amount"))
        if salary_type == "other":
            if quantity_raw in (None, ""):
                abort(400, description=f"Quantity is required for {labourer.full_name}")
            if rate_raw in (None, ""):
                abort(400, description=f"Rate per unit is required for {labourer.full_name}")
            try:
                quantity = float(quantity_raw)
                rate_per_unit = float(rate_raw)
            except (TypeError, ValueError):
                abort(400, description=f"Quantity and rate for {labourer.full_name} must be numbers")
            if quantity < 0:
                abort(400, description=f"Quantity for {labourer.full_name} cannot be negative")
            if rate_per_unit < 0:
                abort(400, description=f"Rate per unit for {labourer.full_name} cannot be negative")
            if not unit:
                abort(400, description=f"Unit of measurement is required for {labourer.full_name}")
            line_amount = payroll_mod.money(quantity * rate_per_unit)
            if paid_amount - line_amount > 0.009:
                abort(400, description=f"{labourer.full_name} already has {paid_amount} paid on this assignment. Reduce payment or enter an adjustment instead of lowering the amount below paid.")
            computed += line_amount
            days = 1.0
        else:
            if days <= 0:
                abort(400, description=f"Working days for {labourer.full_name} must be greater than 0")
            daily_rate = daily_rate_for(labourer, override_value)
            monthly = salary_type == "monthly" and override_value is None
            if not monthly:
                computed += round(daily_rate * days, 2)
        db.session.execute(assignment_labourers.insert().values(
            assignment_id=assignment.id,
            labourer_id=lid,
            days=days,
            wage_override=override_value,
            quantity=quantity,
            unit=unit,
            rate_per_unit=rate_per_unit,
            line_amount=line_amount,
            paid_amount=paid_amount,
            remarks=remarks,
        ))
    db.session.expire(assignment, ["labourers"])
    return round(computed, 2)


def material_name_key(name, unit):
    return re.sub(r"\s+", " ", (name or "").strip().upper()) + "|" + (unit or "").strip().upper()


def sync_assignment_materials(assignment, rows):
    by_id = {m.id: m for m in assignment.materials if m.id}
    by_code = {(m.material_code or "").strip().upper(): m for m in assignment.materials if (m.material_code or "").strip()}
    by_name = {material_name_key(m.name, m.unit): m for m in assignment.materials}
    keep = set()
    total = 0.0
    seen_keys = set()
    for raw in rows or []:
        name = (raw.get("name") or "").strip()
        qty = num(raw.get("qty_required"), 0)
        if not name and qty <= 0 and not (raw.get("material_code") or "").strip():
            continue
        if not name:
            abort(400, description="Each material row needs a description")
        if qty <= 0:
            abort(400, description=f"Quantity for {name} must be greater than 0")
        code = (raw.get("material_code") or "").strip()
        unit = (raw.get("unit") or "").strip()
        key = f"id:{raw.get('id')}" if raw.get("id") else (f"code:{code.upper()}" if code else f"name:{material_name_key(name, unit)}")
        if key in seen_keys:
            abort(400, description=f"Duplicate material {name}. Combine quantities instead of adding it twice.")
        seen_keys.add(key)
        catalog = None
        catalog_id = raw.get("catalog_id")
        if catalog_id:
            catalog = db.session.get(MaterialCatalog, int(catalog_id))
        if not catalog and code:
            catalog = MaterialCatalog.query.filter(
                db.func.upper(MaterialCatalog.material_code) == code.upper(),
                db.or_(MaterialCatalog.row_kind.is_(None), MaterialCatalog.row_kind != "section"),
            ).first()
        m = None
        if raw.get("id"):
            m = by_id.get(int(raw["id"]))
        if m is None and code:
            m = by_code.get(code.upper())
        if m is None:
            m = by_name.get(material_name_key(name, unit or (catalog.unit if catalog else "")))
        if m is None:
            m = Material(assignment_id=assignment.id, status="Required")
            db.session.add(m)
            assignment.materials.append(m)
        apply_material({
            "name": name,
            "category": raw.get("category") or (catalog.category if catalog else m.category or "Electrical"),
            "specification": raw.get("specification", m.specification or ""),
            "qty_required": qty,
            "unit": raw.get("unit") or (catalog.unit if catalog else m.unit or "NOS"),
            "estimated_unit_price": raw["estimated_unit_price"] if "estimated_unit_price" in raw else (catalog.rate if catalog else m.estimated_unit_price),
            "qty_used": raw.get("qty_used", m.qty_used or 0),
            "actual_unit_price": raw.get("actual_unit_price", m.actual_unit_price or 0),
            "supplier_name": raw.get("supplier_name", m.supplier_name or ""),
            "status": raw.get("status", m.status or "Required"),
            "remarks": raw.get("remarks", m.remarks or ""),
            "stock_item_id": raw.get("stock_item_id", m.stock_item_id),
            "source_type": raw.get("source_type", m.source_type),
            "source_id": raw.get("source_id", m.source_id),
            "material_code": code or (catalog.material_code if catalog else m.material_code or ""),
            "catalog_id": catalog.id if catalog else raw.get("catalog_id") or m.catalog_id,
        }, m)
        db.session.flush()
        keep.add(m.id)
        total += m.estimated_total
    for m in list(assignment.materials):
        if m.id not in keep:
            db.session.delete(m)
    return round(total, 2)


def resolve_org_ids(data, current=None):
    division_id = data.get("division_id") if "division_id" in data else (current.division_id if current else None)
    supply_id = data.get("supply_id") if "supply_id" in data else (getattr(current, "supply_id", None) if current else None)
    substation_id = data.get("substation_id") if "substation_id" in data else (getattr(current, "substation_id", None) if current else None)
    division_id = int(division_id) if division_id else None
    supply_id = int(supply_id) if supply_id else None
    substation_id = int(substation_id) if substation_id else None
    if supply_id and substation_id:
        abort(400, description="Select either a Supply or a Substation, not both")
    if supply_id:
        supply = db.get_or_404(Supply, supply_id)
        if division_id and supply.division_id != division_id:
            abort(400, description="Supply does not belong to the selected division")
        division_id = supply.division_id
        substation_id = None
    elif substation_id:
        substation = db.get_or_404(Substation, substation_id)
        if division_id and substation.division_id != division_id:
            abort(400, description="Substation does not belong to the selected division")
        division_id = substation.division_id
        supply_id = None
    return division_id, supply_id, substation_id


def apply_assignment(data, a, is_new=False):
    a.work_date = parse_date(data.get("work_date")) or a.work_date or date.today()
    if "order_id" in data:
        a.order_id = data.get("order_id") or None
    a.division_id, a.supply_id, a.substation_id = resolve_org_ids(data, a)
    if a.order_id and not a.division_id:
        order = db.session.get(WorkOrder, a.order_id)
        if order:
            a.division_id = order.division_id
            if not a.supply_id and not a.substation_id:
                a.supply_id = order.supply_id
                a.substation_id = order.substation_id
    a.project_description = data.get("project_description", a.project_description or "")
    a.site_location = data.get("site_location", a.site_location or "")
    a.instructions = data.get("instructions", a.instructions or "")
    a.other_estimated_expenses = num(data.get("other_estimated_expenses"), a.other_estimated_expenses or 0)
    a.actual_labour_cost = num(data.get("actual_labour_cost"), a.actual_labour_cost or 0)
    a.priority = data.get("priority", a.priority or "Medium")
    a.start_date = parse_date(data.get("start_date")) if data.get("start_date") else a.start_date
    a.expected_completion = parse_date(data.get("expected_completion")) if data.get("expected_completion") else a.expected_completion
    previous_status = a.status
    previous_materials = snapshot_assignment_materials(a) if a.id and not is_new else []
    a.status = data.get("status", a.status or "Not Started")
    if "completed_at" in data:
        a.completed_at = parse_date(data.get("completed_at")) if data.get("completed_at") else None
    elif a.status == "Completed" and not a.completed_at:
        a.completed_at = a.expected_completion or a.work_date or date.today()
    elif previous_status == "Completed" and a.status != "Completed":
        a.completed_at = None
    if "confirmed_payable" in data:
        raw_payable = data.get("confirmed_payable")
        a.confirmed_payable = None if raw_payable in (None, "") else money(raw_payable, "Payable amount")
    a.remarks = data.get("remarks", a.remarks or "")
    if is_new:
        a.assignment_code = next_code(Assignment, "assignment_code", "WA-")
        db.session.add(a)
        db.session.flush()

    needs_id = "labour_allocations" in data or "labourer_ids" in data or "materials" in data
    if needs_id and a.id is None:
        db.session.add(a)
        db.session.flush()

    if "labour_allocations" in data or "labourer_ids" in data:
        allocations = data.get("labour_allocations")
        if allocations is None:
            allocations = [{"labourer_id": lid, "days": 1} for lid in (data.get("labourer_ids") or [])]
        computed_labour = set_assignment_labourers(a, allocations)
        a.estimated_labour_cost = computed_labour
    elif "estimated_labour_cost" in data:
        a.estimated_labour_cost = num(data.get("estimated_labour_cost"), a.estimated_labour_cost or 0)

    cancelled = a.status == "Cancelled"
    was_cancelled = previous_status == "Cancelled"
    if "materials" in data:
        a.estimated_material_cost = sync_assignment_materials(a, data.get("materials") or [])
        if not cancelled:
            validate_assignment_inventory(a)
    elif "estimated_material_cost" in data:
        a.estimated_material_cost = num(data.get("estimated_material_cost"), a.estimated_material_cost or 0)

    if cancelled and not was_cancelled:
        reverse_assignment_snapshot(a, previous_materials)
    elif not cancelled and was_cancelled:
        validate_assignment_inventory(a)
        for m in list(a.materials or []):
            qty = float(m.qty_required or 0)
            if qty > 0 and m.source_type and m.source_id:
                record_material_consumption(a, m, qty, "consumption")
    elif not cancelled and "materials" in data:
        reconcile_assignment_inventory(a, previous_materials)


def assignment_report_date_expr():
    return db.func.coalesce(Assignment.completed_at, Assignment.work_date)


def assignment_query(args=None):
    q = Assignment.query
    args = args if args is not None else request.args
    assignment_type = (args.get("assignment_type") or args.get("type") or "").strip()
    if assignment_type in ("With Order", "with_order"):
        q = q.filter(Assignment.order_id.isnot(None))
    elif assignment_type in ("Adhoc", "adhoc"):
        q = q.filter(Assignment.order_id.is_(None))
    if args.get("status"):
        q = q.filter(Assignment.status == args["status"])
    if args.get("priority"):
        q = q.filter(Assignment.priority == args["priority"])
    if args.get("division_id"):
        q = q.filter(Assignment.division_id == int(args["division_id"]))
    if args.get("supply_id"):
        q = q.filter(Assignment.supply_id == int(args["supply_id"]))
    if args.get("substation_id"):
        q = q.filter(Assignment.substation_id == int(args["substation_id"]))
    if args.get("order_id"):
        q = q.filter(Assignment.order_id == int(args["order_id"]))
    if args.get("labourer_id"):
        q = q.filter(Assignment.labourers.any(Labourer.id == int(args["labourer_id"])))
    if args.get("work_date"):
        q = q.filter(assignment_report_date_expr() == parse_date(args["work_date"]))
    if args.get("from_date"):
        q = q.filter(assignment_report_date_expr() >= parse_date(args["from_date"]))
    if args.get("to_date"):
        q = q.filter(assignment_report_date_expr() <= parse_date(args["to_date"]))
    if args.get("payment_status"):
        wanted = args["payment_status"]
        matching_ids = [
            a.id for a in q.all()
            if assignment_payment_summary(a)["payment_status"] == wanted
        ]
        q = Assignment.query.filter(Assignment.id.in_(matching_ids or [-1]))
    if args.get("search"):
        term = f"%{args['search']}%"
        q = q.filter(db.or_(
            Assignment.assignment_code.ilike(term),
            Assignment.project_description.ilike(term),
            Assignment.site_location.ilike(term),
            Assignment.remarks.ilike(term),
            Assignment.labourers.any(Labourer.full_name.ilike(term)),
            Assignment.labourers.any(Labourer.labour_code.ilike(term)),
            Assignment.division.has(Division.name.ilike(term)),
            Assignment.supply.has(Supply.name.ilike(term)),
            Assignment.substation.has(Substation.name.ilike(term)),
            Assignment.order.has(WorkOrder.order_number.ilike(term)),
        ))
    return q


def serialize_assignment(a, include_detail=False):
    item = assignment_with_costs(a, include_payments=include_detail)
    item["material_count"] = len(a.materials)
    item["attachment_count"] = len(a.attachments)
    if include_detail:
        attachments = Attachment.query.filter_by(assignment_id=a.id).order_by(Attachment.created_at.desc()).all()
        item["materials"] = [material_dict(m) for m in a.materials]
        item["expenses"] = [e.to_dict() for e in a.expenses]
        item["attachments"] = [x.to_dict() for x in attachments]
    return item


def record_assignment_payment(a, data, mark_paid=False):
    summary = assignment_payment_summary(a)
    payable = summary["payable_amount"]
    remaining = summary["balance_due"]
    if payable <= 0 and a.confirmed_payable in (None, ""):
        abort(400, description="Confirm the payable amount before recording a payment")
    if remaining <= 0 and not mark_paid:
        abort(400, description="This assignment has no outstanding balance")
    idempotency_key = (data.get("idempotency_key") or "").strip()
    if idempotency_key:
        existing = AssignmentPayment.query.filter_by(assignment_id=a.id, idempotency_key=idempotency_key).first()
        if existing:
            return existing, True
    if mark_paid:
        amount = remaining if data.get("amount") in (None, "") else money(data.get("amount"), "Payment amount")
        if amount <= 0:
            abort(400, description="There is no outstanding balance to mark as paid")
        if amount + 0.009 < remaining:
            abort(400, description="Cannot mark as Paid when the amount is below the outstanding balance")
        if amount - remaining > 0.009:
            abort(400, description=f"Payment cannot exceed remaining balance of {remaining}")
    else:
        amount = money(data.get("amount"), "Payment amount")
        if amount <= 0:
            abort(400, description="Payment amount must be greater than zero")
        if amount - remaining > 0.009:
            abort(400, description=f"Payment cannot exceed remaining balance of {remaining}")
    payment = AssignmentPayment(
        assignment_id=a.id,
        amount=amount,
        payment_date=parse_date(data.get("payment_date"), "payment date") or date.today(),
        method=(data.get("method") or data.get("payment_method") or "Cash").strip() or "Cash",
        reference_number=(data.get("reference_number") or data.get("reference") or "").strip(),
        remarks=(data.get("remarks") or data.get("notes") or "").strip(),
        idempotency_key=idempotency_key,
        created_by=g.user.username,
    )
    db.session.add(payment)
    db.session.flush()
    return payment, False


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

@app.post("/api/auth/login")
def login():
    data = request.get_json(silent=True) or {}
    user = User.query.filter_by(username=(data.get("username") or "").strip()).first()
    if not user or not check_password_hash(user.password_hash, data.get("password") or ""):
        return jsonify({"error": "Incorrect username or password"}), 401
    if not user.active:
        return jsonify({"error": "This account is inactive"}), 403
    return jsonify({"token": created_token(user), "user": user.to_dict()})


@app.get("/api/auth/me")
@auth_required
def me():
    return jsonify(g.user.to_dict())


@app.put("/api/auth/profile")
@auth_required
def update_profile():
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()
    username = (data.get("username") or "").strip()
    if not full_name:
        return jsonify({"error": "Full name is required"}), 400
    if not username:
        return jsonify({"error": "Username is required"}), 400
    if len(username) < 3:
        return jsonify({"error": "Username must be at least 3 characters"}), 400
    if not re.match(r"^[A-Za-z0-9._-]+$", username):
        return jsonify({"error": "Username may contain letters, numbers, dot, underscore or hyphen"}), 400
    clash = User.query.filter(User.username == username, User.id != g.user.id).first()
    if clash:
        return jsonify({"error": "That username is already in use"}), 400
    g.user.full_name = full_name
    g.user.username = username
    audit("user", g.user.id, "update", f"Profile updated ({username})")
    db.session.commit()
    return jsonify(g.user.to_dict())


@app.post("/api/auth/change-password")
@auth_required
def change_password():
    data = request.get_json(silent=True) or {}
    if not check_password_hash(g.user.password_hash, data.get("current_password") or ""):
        return jsonify({"error": "Current password is incorrect"}), 400
    new = data.get("new_password") or ""
    if len(new) < 6:
        return jsonify({"error": "New password must be at least 6 characters"}), 400
    g.user.password_hash = generate_password_hash(new)
    db.session.commit()
    return jsonify({"message": "Password updated successfully"})


# ---------------------------------------------------------------------------
# Divisions
# ---------------------------------------------------------------------------

@app.get("/api/divisions")
@auth_required
def list_divisions():
    q = Division.query
    if request.args.get("search"):
        q = q.filter(Division.name.ilike(f"%{request.args['search']}%"))
    if request.args.get("active") == "true":
        q = q.filter(Division.active.is_(True))
    divisions = q.order_by(Division.name).all()
    result = []
    for d in divisions:
        assignments = Assignment.query.filter_by(division_id=d.id).all()
        labour_ids = {l.id for a in assignments for l in a.labourers}
        supplies = [s.to_dict() for s in sorted(d.supplies, key=lambda x: x.name)]
        substations = [s.to_dict() for s in sorted(d.substations, key=lambda x: x.name)]
        item = d.to_dict({
            "assignment_count": len(assignments),
            "order_count": WorkOrder.query.filter_by(division_id=d.id).count(),
            "supply_count": len(supplies),
            "substation_count": len(substations),
            "labour_count": len(labour_ids),
            "supplies": supplies,
            "substations": substations,
        })
        result.append(item)
    return jsonify(result)


@app.post("/api/divisions")
@auth_required
def create_division():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Division name is required"}), 400
    if Division.query.filter(db.func.lower(Division.name) == name.lower()).first():
        return jsonify({"error": "A division with this name already exists"}), 400
    d = Division(
        name=name,
        description=data.get("description", ""),
        location=data.get("location", ""),
        gstin=(data.get("gstin") or "").strip(),
        pan=(data.get("pan") or "").strip(),
        email=(data.get("email") or "").strip(),
        phone=(data.get("phone") or "").strip(),
        active=bool(data.get("active", True)),
    )
    db.session.add(d)
    db.session.flush()
    audit("division", d.id, "create", name)
    db.session.commit()
    return jsonify(d.to_dict()), 201


@app.put("/api/divisions/<int:did>")
@auth_required
def update_division(did):
    d = db.get_or_404(Division, did)
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or d.name).strip()
    dup = Division.query.filter(db.func.lower(Division.name) == name.lower(), Division.id != did).first()
    if dup:
        return jsonify({"error": "A division with this name already exists"}), 400
    d.name = name
    d.description = data.get("description", d.description)
    d.location = data.get("location", d.location)
    d.gstin = (data.get("gstin") or d.gstin or "").strip()
    d.pan = (data.get("pan") or d.pan or "").strip()
    d.email = (data.get("email") or d.email or "").strip()
    d.phone = (data.get("phone") or d.phone or "").strip()
    d.active = bool(data.get("active", d.active))
    audit("division", d.id, "update", d.name)
    db.session.commit()
    return jsonify(d.to_dict())


@app.delete("/api/divisions/<int:did>")
@auth_required
def delete_division(did):
    d = db.get_or_404(Division, did)
    if Assignment.query.filter_by(division_id=did).count() or WorkOrder.query.filter_by(division_id=did).count():
        return jsonify({"error": "Division is in use. Deactivate it instead."}), 400
    if Supply.query.filter_by(division_id=did).count() or Substation.query.filter_by(division_id=did).count():
        return jsonify({"error": "Division still has supplies or substations. Deactivate it instead."}), 400
    db.session.delete(d)
    db.session.commit()
    return jsonify({"message": "Division removed"})


# ---------------------------------------------------------------------------
# Company / Client
# ---------------------------------------------------------------------------

def company_client_payload(c):
    return c.to_dict({
        "order_count": WorkOrder.query.filter_by(company_client_id=c.id).count(),
    })


@app.get("/api/company-clients")
@auth_required
def list_company_clients():
    q = CompanyClient.query
    if request.args.get("search"):
        term = f"%{request.args['search']}%"
        q = q.filter(db.or_(
            CompanyClient.name.ilike(term),
            CompanyClient.short_name.ilike(term),
            CompanyClient.vendor_code.ilike(term),
        ))
    if request.args.get("active") == "true":
        q = q.filter(CompanyClient.active.is_(True))
    rows = q.order_by(CompanyClient.name).all()
    return jsonify([company_client_payload(c) for c in rows])


@app.post("/api/company-clients")
@auth_required
def create_company_client():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or data.get("company_client_name") or "").strip()
    if not name:
        return jsonify({"error": "Company / Client name is required"}), 400
    if CompanyClient.query.filter(db.func.lower(CompanyClient.name) == name.lower()).first():
        return jsonify({"error": "A company / client with this name already exists"}), 400
    c = CompanyClient(
        name=name,
        short_name=(data.get("short_name") or "").strip() or derive_client_short_name(name),
        vendor_code=(data.get("vendor_code") or "").strip(),
        active=bool(data.get("active", True)),
    )
    db.session.add(c)
    db.session.flush()
    audit("company_client", c.id, "create", name)
    db.session.commit()
    return jsonify(company_client_payload(c)), 201


@app.put("/api/company-clients/<int:cid>")
@auth_required
def update_company_client(cid):
    c = db.get_or_404(CompanyClient, cid)
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or data.get("company_client_name") or c.name).strip()
    if not name:
        return jsonify({"error": "Company / Client name is required"}), 400
    dup = CompanyClient.query.filter(db.func.lower(CompanyClient.name) == name.lower(), CompanyClient.id != cid).first()
    if dup:
        return jsonify({"error": "A company / client with this name already exists"}), 400
    c.name = name
    if "short_name" in data:
        c.short_name = (data.get("short_name") or "").strip() or derive_client_short_name(name)
    elif (c.short_name or "").strip():
        c.short_name = c.short_name.strip()
    else:
        c.short_name = derive_client_short_name(name)
    if "vendor_code" in data:
        c.vendor_code = (data.get("vendor_code") or "").strip()
    if "active" in data:
        c.active = bool(data.get("active"))
    for order in c.orders:
        order.client_name = c.name
    audit("company_client", c.id, "update", c.name)
    db.session.commit()
    return jsonify(company_client_payload(c))


@app.delete("/api/company-clients/<int:cid>")
@auth_required
def delete_company_client(cid):
    c = db.get_or_404(CompanyClient, cid)
    if WorkOrder.query.filter_by(company_client_id=cid).count():
        return jsonify({"error": "Company / Client is linked to orders. Deactivate it instead."}), 400
    db.session.delete(c)
    db.session.commit()
    return jsonify({"message": "Company / Client removed"})


def unique_org_code(model, division_id, prefix, name):
    token = re.sub(r"[^A-Z0-9]+", "-", (name or "UNIT").upper()).strip("-")[:16] or "UNIT"
    base = f"{prefix}-{token}"
    code = base
    n = 1
    while model.query.filter(
        model.division_id == int(division_id),
        db.func.upper(model.code) == code,
    ).first():
        n += 1
        code = f"{base}-{n}"
    return code


def apply_org_unit(model, data, is_new=False, current=None):
    name = (data.get("name") or (current.name if current else "")).strip()
    code = (data.get("code") or (current.code if current else "")).strip().upper()
    division_id = data.get("division_id") or (current.division_id if current else None)
    if not name:
        abort(400, description="Name is required")
    if not division_id:
        abort(400, description="Parent division is required")
    db.get_or_404(Division, int(division_id))
    if not code:
        prefix = "SUP" if model is Supply else "SS"
        code = unique_org_code(model, division_id, prefix, name)
    q = model.query.filter(db.func.lower(model.code) == code.lower(), model.division_id == int(division_id))
    if current:
        q = q.filter(model.id != current.id)
    if q.first():
        abort(400, description="This code already exists in the selected division")
    name_q = model.query.filter(db.func.lower(model.name) == name.lower(), model.division_id == int(division_id))
    if current:
        name_q = name_q.filter(model.id != current.id)
    if name_q.first():
        kind = "supply" if model is Supply else "substation"
        abort(400, description=f"A {kind} with this name already exists in the selected division")
    if is_new:
        row = model(name=name, code=code, division_id=int(division_id))
    else:
        row = current
        row.name = name
        row.code = code
        row.division_id = int(division_id)
    row.address = data.get("address", row.address if not is_new else "")
    row.description = data.get("description", row.description if not is_new else "")
    for field in ("gstin", "pan", "email", "phone"):
        setattr(row, field, (data.get(field, getattr(row, field) if not is_new else "") or "").strip())
    if "active" in data or is_new:
        row.active = bool(data.get("active", True if is_new else row.active))
    return row


@app.get("/api/supplies")
@auth_required
def list_supplies():
    q = Supply.query
    if request.args.get("division_id"):
        q = q.filter(Supply.division_id == int(request.args["division_id"]))
    if request.args.get("active") == "true":
        q = q.filter(Supply.active.is_(True))
    rows = q.order_by(Supply.name).all()
    return jsonify([s.to_dict({
        "order_count": WorkOrder.query.filter_by(supply_id=s.id).count(),
        "assignment_count": Assignment.query.filter_by(supply_id=s.id).count(),
    }) for s in rows])


@app.post("/api/supplies")
@auth_required
def create_supply():
    data = request.get_json(silent=True) or {}
    row = apply_org_unit(Supply, data, is_new=True)
    db.session.add(row)
    db.session.flush()
    audit("supply", row.id, "create", row.name)
    db.session.commit()
    return jsonify(row.to_dict()), 201


@app.put("/api/supplies/<int:sid>")
@auth_required
def update_supply(sid):
    row = db.get_or_404(Supply, sid)
    apply_org_unit(Supply, request.get_json(silent=True) or {}, current=row)
    audit("supply", row.id, "update", row.name)
    db.session.commit()
    return jsonify(row.to_dict())


@app.delete("/api/supplies/<int:sid>")
@auth_required
def delete_supply(sid):
    row = db.get_or_404(Supply, sid)
    if WorkOrder.query.filter_by(supply_id=sid).count() or Assignment.query.filter_by(supply_id=sid).count():
        return jsonify({"error": "Supply is in use. Deactivate it instead."}), 400
    db.session.delete(row)
    db.session.commit()
    return jsonify({"message": "Supply removed"})


@app.get("/api/substations")
@auth_required
def list_substations():
    q = Substation.query
    if request.args.get("division_id"):
        q = q.filter(Substation.division_id == int(request.args["division_id"]))
    if request.args.get("active") == "true":
        q = q.filter(Substation.active.is_(True))
    rows = q.order_by(Substation.name).all()
    return jsonify([s.to_dict({
        "order_count": WorkOrder.query.filter_by(substation_id=s.id).count(),
        "assignment_count": Assignment.query.filter_by(substation_id=s.id).count(),
    }) for s in rows])


@app.post("/api/substations")
@auth_required
def create_substation():
    data = request.get_json(silent=True) or {}
    row = apply_org_unit(Substation, data, is_new=True)
    db.session.add(row)
    db.session.flush()
    audit("substation", row.id, "create", row.name)
    db.session.commit()
    return jsonify(row.to_dict()), 201


@app.put("/api/substations/<int:sid>")
@auth_required
def update_substation(sid):
    row = db.get_or_404(Substation, sid)
    apply_org_unit(Substation, request.get_json(silent=True) or {}, current=row)
    audit("substation", row.id, "update", row.name)
    db.session.commit()
    return jsonify(row.to_dict())


@app.delete("/api/substations/<int:sid>")
@auth_required
def delete_substation(sid):
    row = db.get_or_404(Substation, sid)
    if WorkOrder.query.filter_by(substation_id=sid).count() or Assignment.query.filter_by(substation_id=sid).count():
        return jsonify({"error": "Substation is in use. Deactivate it instead."}), 400
    db.session.delete(row)
    db.session.commit()
    return jsonify({"message": "Substation removed"})


# ---------------------------------------------------------------------------
# Labourers
# ---------------------------------------------------------------------------

@app.get("/api/labourers")
@auth_required
def list_labourers():
    q = Labourer.query
    a = request.args
    if a.get("search"):
        term = f"%{a['search']}%"
        q = q.filter(db.or_(
            Labourer.full_name.ilike(term), Labourer.mobile.ilike(term),
            Labourer.labour_code.ilike(term), Labourer.category.ilike(term),
        ))
    if a.get("category"):
        q = q.filter(db.func.lower(Labourer.category) == a["category"].strip().lower())
    if a.get("active") == "true":
        q = q.filter(Labourer.active.is_(True))
    if a.get("active") == "false":
        q = q.filter(Labourer.active.is_(False))
    rows = q.order_by(Labourer.full_name).all()
    today = date.today()
    summaries = attendance_mod.month_summaries([l.id for l in rows], today.year, today.month, today)
    result = []
    for l in rows:
        item = l.to_dict(labourer_pay_summary(l))
        item["assignment_count"] = len(l.assignments)
        att = summaries.get(l.id) or {}
        item["present_days"] = att.get("present_days", 0)
        item["absent_days"] = att.get("absent_days", 0)
        item["unmarked_days"] = att.get("unmarked_days", 0)
        item["payable_days"] = att.get("payable_days", 0)
        item["total_days"] = att.get("payable_days", 0)
        item["attendance_month"] = today.strftime("%Y-%m")
        result.append(item)
    return jsonify(result)


@app.get("/api/labourers/<int:lid>")
@auth_required
def get_labourer(lid):
    l = db.get_or_404(Labourer, lid)
    assignments = sorted(l.assignments, key=lambda x: x.work_date or date.min, reverse=True)
    history = [assignment_with_costs(x) for x in assignments]
    total_earned = round(sum(h["labour_actual"] or h["estimated_labour_cost"] for h in history), 2)
    total_days = round(sum(
        next((row["days"] for row in (h.get("labour_allocations") or []) if row["labourer_id"] == lid), 1)
        for h in history if h.get("status") != "Cancelled"
    ), 2)
    attachments = Attachment.query.filter_by(labourer_id=lid).order_by(Attachment.created_at.desc()).all()
    advances = LabourAdvance.query.filter_by(labourer_id=lid).order_by(LabourAdvance.advance_date.desc(), LabourAdvance.id.desc()).all()
    wage_history = WageHistory.query.filter_by(labourer_id=lid).order_by(WageHistory.effective_from.desc(), WageHistory.id.desc()).all()
    pay_lines = (
        SalarySettlementLine.query
        .join(SalarySettlement)
        .filter(SalarySettlementLine.labourer_id == lid)
        .order_by(SalarySettlement.month.desc())
        .all()
    )
    outstanding, _ = payroll_mod.outstanding_advances(lid)
    today = date.today()
    month_start, month_end = attendance_mod.month_bounds(today.year, today.month)
    att = attendance_mod.range_summary(l, month_start, month_end)
    return jsonify(l.to_dict({
        "history": history,
        "attendance": att,
        "stats": {
            "total_assignments": total_days,
            "total_days": total_days,
            "present_days": att.get("present_days", 0),
            "absent_days": att.get("absent_days", 0),
            "unmarked_days": att.get("unmarked_days", 0),
            "payable_days": att.get("payable_days", 0),
            "total_labour_value": total_earned,
            "completed": sum(1 for x in assignments if x.status == "Completed"),
            "in_progress": sum(1 for x in assignments if x.status == "In Progress"),
            "advance_outstanding": outstanding,
        },
        "attachments": [x.to_dict() for x in attachments],
        "advances": [serialize_advance(x, include_history=True) for x in advances],
        "advance_summary": payroll_mod.advance_summary(advances),
        "wage_history": [x.to_dict() for x in wage_history],
        "settlements": [x.to_dict({"month": x.settlement.month if x.settlement else "", "settlement_status": x.settlement.status if x.settlement else ""}) for x in pay_lines],
        "advance_outstanding": outstanding,
    }))


@app.post("/api/labourers")
@auth_required
def create_labourer():
    data = request.get_json(silent=True) or {}
    name = (data.get("full_name") or "").strip()
    if not name:
        return jsonify({"error": "Full name is required"}), 400
    mobile = (data.get("mobile") or "").strip()
    if mobile and Labourer.query.filter_by(mobile=mobile).first():
        return jsonify({"error": "A labourer with this mobile number already exists"}), 400
    l = Labourer(
        labour_code=next_code(Labourer, "labour_code", "LAB-"),
        full_name=name,
        mobile=mobile,
        address=data.get("address", ""),
        category=category_label(data.get("category", "Skilled")),
        joining_date=parse_date(data.get("joining_date")) if data.get("joining_date") else date.today(),
        active=bool(data.get("active", True)),
        remarks=data.get("remarks", ""),
    )
    apply_labourer_pay(l, data, is_new=True)
    db.session.add(l)
    db.session.flush()
    payroll_mod.record_wage_history(l, effective_from=l.joining_date or date.today(), notes="Initial rate", created_by=g.user.username)
    audit("labourer", l.id, "create", name)
    db.session.commit()
    return jsonify(l.to_dict()), 201


@app.put("/api/labourers/<int:lid>")
@auth_required
def update_labourer(lid):
    l = db.get_or_404(Labourer, lid)
    data = request.get_json(silent=True) or {}
    name = (data.get("full_name") or l.full_name).strip()
    mobile = (data.get("mobile") or "").strip()
    dup = Labourer.query.filter(Labourer.mobile == mobile, Labourer.id != lid, Labourer.mobile != "").first()
    if mobile and dup:
        return jsonify({"error": "Another labourer already uses this mobile number"}), 400
    l.full_name = name
    l.mobile = mobile
    l.address = data.get("address", l.address)
    l.category = category_label(data.get("category", l.category))
    apply_labourer_pay(l, data, is_new=False)
    if data.get("joining_date"):
        l.joining_date = parse_date(data.get("joining_date"))
    l.active = bool(data.get("active", l.active))
    l.remarks = data.get("remarks", l.remarks)
    effective = parse_date(data.get("rate_effective_from")) if data.get("rate_effective_from") else date.today()
    payroll_mod.record_wage_history(
        l,
        effective_from=effective,
        notes=(data.get("rate_notes") or "Rate update"),
        created_by=g.user.username,
    )
    audit("labourer", l.id, "update", l.full_name)
    db.session.commit()
    return jsonify(l.to_dict())


@app.delete("/api/labourers/<int:lid>")
@auth_required
def delete_labourer(lid):
    l = db.get_or_404(Labourer, lid)
    if l.assignments or LabourAttendance.query.filter_by(labourer_id=lid).first():
        return jsonify({"error": "Labourer has work history. Deactivate instead of deleting."}), 400
    if l.photo:
        old = UPLOAD_DIR / l.photo
        if old.exists():
            old.unlink()
    db.session.delete(l)
    db.session.commit()
    return jsonify({"message": "Labourer removed"})


@app.post("/api/labourers/<int:lid>/photo")
@auth_required
def upload_labourer_photo(lid):
    l = db.get_or_404(Labourer, lid)
    if "file" not in request.files:
        return jsonify({"error": "No file was provided"}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"error": "No file selected"}), 400
    ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
    if ext not in PHOTO_EXTENSIONS:
        return jsonify({"error": "Photo must be a PNG, JPG, GIF or WEBP image"}), 400
    data = f.read()
    if len(data) > MAX_FILE_BYTES:
        return jsonify({"error": "Photo exceeds the 10 MB limit"}), 400
    if l.photo:
        old = UPLOAD_DIR / l.photo
        if old.exists():
            old.unlink()
    stored = f"labour-{l.id}-{uuid.uuid4().hex}.{ext}"
    (UPLOAD_DIR / stored).write_bytes(data)
    l.photo = stored
    audit("labourer", l.id, "photo", l.full_name)
    db.session.commit()
    return jsonify(l.to_dict()), 201


@app.get("/api/labourers/<int:lid>/photo")
@auth_required
def get_labourer_photo(lid):
    l = db.get_or_404(Labourer, lid)
    if not l.photo:
        abort(404)
    path = UPLOAD_DIR / l.photo
    if not path.exists():
        abort(404)
    return send_file(path, max_age=86400)


@app.delete("/api/labourers/<int:lid>/photo")
@auth_required
def delete_labourer_photo(lid):
    l = db.get_or_404(Labourer, lid)
    if l.photo:
        old = UPLOAD_DIR / l.photo
        if old.exists():
            old.unlink()
        l.photo = ""
        audit("labourer", l.id, "photo-removed", l.full_name)
        db.session.commit()
    return jsonify({"message": "Photo removed"})


# ---------------------------------------------------------------------------
# Attendance
# ---------------------------------------------------------------------------

def labourer_has_month_activity(labourer, year, month):
    start, end = attendance_mod.month_bounds(year, month)
    return labourer_has_period_activity(labourer, start, end)


def labourer_has_period_activity(labourer, start, end):
    if any(
        a.work_date and start <= a.work_date <= end and a.status != "Cancelled"
        for a in labourer.assignments
    ):
        return True
    if LabourAttendance.query.filter(
        LabourAttendance.labourer_id == labourer.id,
        LabourAttendance.work_date >= start,
        LabourAttendance.work_date <= end,
    ).first() is not None:
        return True
    if LabourAdvance.query.filter(
        LabourAdvance.labourer_id == labourer.id,
        LabourAdvance.advance_date >= start,
        LabourAdvance.advance_date <= end,
        LabourAdvance.status != "reversed",
    ).first() is not None:
        return True
    months = [month_key for _, _, month_key, _, _, _ in payroll_mod.iter_month_spans(start, end)]
    if months:
        if SalarySettlementLine.query.join(SalarySettlement).filter(
            SalarySettlementLine.labourer_id == labourer.id,
            SalarySettlement.month.in_(months),
        ).first() is not None:
            return True
    return False


def current_month_bounds():
    today = date.today()
    return payroll_mod.month_bounds(today.year, today.month)


def resolve_payroll_period(args):
    from_raw = args.get("from_date") or args.get("from")
    to_raw = args.get("to_date") or args.get("to")
    month_raw = args.get("month")
    if from_raw or to_raw:
        start = parse_date(from_raw, "from date") if from_raw else None
        end = parse_date(to_raw, "to date") if to_raw else None
        if start and not end:
            end = start
        if end and not start:
            start = end
        if not start or not end:
            start, end = current_month_bounds()
        if end < start:
            abort(400, description="To date cannot be earlier than from date")
        return start, end
    if month_raw:
        year, month, _ = payroll_mod.parse_month(month_raw)
        return payroll_mod.month_bounds(year, month)
    return current_month_bounds()


def payroll_month_context(start, end):
    context = {}
    policy = load_settings().get("advance_recovery_policy")
    months = [month_key for _, _, month_key, _, _, _ in payroll_mod.iter_month_spans(start, end)]
    settlements = SalarySettlement.query.filter(SalarySettlement.month.in_(months)).all() if months else []
    by_month = {row.month: row for row in settlements}
    for year, month, month_key, overlap_start, overlap_end, full in payroll_mod.iter_month_spans(start, end):
        settlement = by_month.get(month_key)
        stored_map = {}
        if settlement:
            for line in settlement.lines:
                stored_map[line.labourer_id] = {
                    "id": line.id,
                    "settlement_id": settlement.id,
                    "paid_amount": line.paid_amount,
                    "status": line.status,
                    "payments": [p.to_dict() for p in line.payments],
                    "recoveries": [r.to_dict() for r in line.recoveries if not getattr(r, "reversed_at", None)],
                    "overrides": {
                        "adjustment_amount": line.adjustment_amount,
                        "other_additions": line.adjustment_amount,
                        "adjustment_reason": line.adjustment_reason,
                        "other_addition_notes": line.adjustment_reason,
                        "other_deductions": line.other_deductions,
                        "other_deduction_notes": line.other_deduction_notes,
                        "advance_deduction": line.advance_deduction,
                        "notes": line.notes,
                        "recovery_policy": policy,
                    },
                }
        context[month_key] = {
            "year": year,
            "month": month,
            "overlap_start": overlap_start,
            "overlap_end": overlap_end,
            "full": full,
            "settlement": settlement,
            "settlement_id": settlement.id if settlement else None,
            "stored_map": stored_map,
        }
    return context, by_month


def build_payroll_period_lines(start, end, filters=None):
    filters = filters or {}
    labourers = Labourer.query.order_by(Labourer.full_name).all()
    context, settlements = payroll_month_context(start, end)
    lines = []
    labourer_opts = []
    for labourer in labourers:
        month_ctx = {}
        for month_key, ctx in context.items():
            stored = (ctx.get("stored_map") or {}).get(labourer.id)
            month_ctx[month_key] = {
                "settlement_id": ctx.get("settlement_id"),
                "overrides": (stored or {}).get("overrides") or {},
                "stored": stored,
            }
        has_stored = any((ctx.get("stored_map") or {}).get(labourer.id) for ctx in context.values())
        if not labourer.active and not has_stored and not labourer_has_period_activity(labourer, start, end):
            continue
        item = payroll_mod.preview_labourer_range(labourer, start, end, month_ctx)
        if not item:
            continue
        lines.append(item)
        labourer_opts.append({
            "id": labourer.id,
            "full_name": labourer.full_name,
            "labour_code": labourer.labour_code,
            "salary_type": labourer.salary_type,
        })
    lines = filter_payroll_lines(
        lines,
        labourer_id=filters.get("labourer_id"),
        salary_type=filters.get("salary_type"),
        payment_status=filters.get("payment_status"),
        search=filters.get("search"),
    )
    totals = payroll_mod.month_summary_totals(lines)
    warnings = []
    if totals.get("unmarked_days"):
        warnings.append(f"{totals['unmarked_days']} day(s) are still Not Marked.")
    if totals.get("hours_incomplete"):
        warnings.append(f"{totals['hours_incomplete']} Present day(s) have no working hours recorded.")
    if totals.get("overtime_pending"):
        warnings.append(f"{totals['overtime_pending']} day(s) have overtime that is not approved and will not be paid.")
    if totals.get("missing_salary"):
        warnings.append(f"{totals['missing_salary']} labourer(s) are missing salary details.")
    statuses = [row.status for row in settlements.values() if row]
    status = statuses[0] if len(set(statuses)) == 1 and statuses else ("mixed" if statuses else "new")
    settlement_id = None
    month_keys = [f"{year:04d}-{mo:02d}" for year, mo, _key, _s, _e, _full in payroll_mod.iter_month_spans(start, end)]
    month_items = [{"key": key, "label": month_label_text(key)} for key in month_keys]
    if start.year == end.year and start.month == end.month:
        settlement = settlements.get(f"{start.year:04d}-{start.month:02d}")
        settlement_id = settlement.id if settlement else None
        status = settlement.status if settlement else "new"
    return {
        "from_date": start.isoformat(),
        "to_date": end.isoformat(),
        "month": f"{start.year:04d}-{start.month:02d}" if start.year == end.year and start.month == end.month else "",
        "status": status,
        "settlement_id": settlement_id,
        "recovery_policy": payroll_mod.recovery_policy_value(),
        "lines": lines,
        "totals": totals,
        "warnings": warnings,
        "labourers": labourer_opts,
        "months": month_items,
    }


def month_label_text(month_key):
    try:
        year, month = [int(part) for part in str(month_key)[:7].split("-")]
        return date(year, month, 1).strftime("%b %Y")
    except Exception:
        return str(month_key)


def build_consolidated_payroll_payload(start, end, filters=None):
    """Build the full consolidated register payload for exports and the /reports card."""
    base = build_payroll_period_lines(start, end, filters)
    lines = base.get("lines") or []
    months = base.get("months") or []
    month_keys = [m["key"] for m in months]
    month_ctx_map = {}
    if len(month_keys) > 1:
        context, _settlements = payroll_month_context(start, end)
        selected = []
        for line in lines:
            labourer = db.session.get(Labourer, line.get("labourer_id"))
            if not labourer:
                continue
            labourer_ctx = {}
            for year, month, key, _os, _oe, full in payroll_mod.iter_month_spans(start, end):
                ctx = context.get(key) or {}
                stored = (ctx.get("stored_map") or {}).get(labourer.id)
                labourer_ctx[key] = {
                    "settlement_id": ctx.get("settlement_id"),
                    "overrides": (stored or {}).get("overrides") or {},
                    "stored": stored,
                }
            month_rows = []
            for year, month, key, _os, _oe, full in payroll_mod.iter_month_spans(start, end):
                if not full:
                    month_rows.append({"key": key, "net_payable": 0.0, "paid_amount": 0.0})
                    continue
                month_start, month_end = payroll_mod.month_bounds(year, month)
                chunk = payroll_mod.preview_labourer_range(labourer, month_start, month_end, labourer_ctx)
                if not chunk:
                    month_rows.append({"key": key, "net_payable": 0.0, "paid_amount": 0.0})
                    continue
                month_rows.append({
                    "key": key,
                    "net_payable": payroll_mod.money(chunk.get("net_payable")),
                    "paid_amount": payroll_mod.money(chunk.get("paid_amount")),
                })
            selected.append({
                "labour_code": line.get("labour_code") or "",
                "labourer_name": line.get("labourer_name") or "",
                "labourer_id": line.get("labourer_id"),
                "months": month_rows,
            })
        month_ctx_map["monthly_breakdown"] = selected
    else:
        month_ctx_map["monthly_breakdown"] = []

    ledger = []
    attendance_log = []
    qty_log = []
    for line in lines:
        code = line.get("labour_code") or ""
        name = line.get("labourer_name") or ""
        for adv in line.get("period_advances") or []:
            ledger.append({
                "date": adv.get("advance_date"),
                "labour_code": code,
                "labourer_name": name,
                "entry_type": "Advance Given",
                "amount": payroll_mod.money(adv.get("amount")),
                "mode": adv.get("payment_method") or "Cash",
                "reference": " · ".join(x for x in [adv.get("advance_code"), adv.get("reference_number"), adv.get("notes")] if x),
                "sort": adv.get("advance_date") or "",
            })
        for rec in (line.get("period_recoveries") or line.get("recoveries") or []):
            if rec.get("reversed_at"):
                continue
            ledger.append({
                "date": rec.get("created_at"),
                "labour_code": code,
                "labourer_name": name,
                "entry_type": "Advance Recovered",
                "amount": payroll_mod.money(rec.get("amount")),
                "mode": "Payroll",
                "reference": " · ".join(x for x in [rec.get("advance_code"), rec.get("settlement_month")] if x),
                "sort": rec.get("created_at") or "",
            })
        for pay in line.get("payments") or []:
            ledger.append({
                "date": pay.get("payment_date"),
                "labour_code": code,
                "labourer_name": name,
                "entry_type": "Salary Payment",
                "amount": payroll_mod.money(pay.get("amount")),
                "mode": pay.get("method") or "Cash",
                "reference": " · ".join(x for x in [pay.get("reference_number"), pay.get("notes"), pay.get("created_by")] if x),
                "sort": pay.get("payment_date") or "",
            })
        ot_by_date = {d.get("work_date"): d for d in (line.get("overtime_details") or [])}
        for day in line.get("attendance_days") or []:
            work_date = day.get("work_date")
            ot = ot_by_date.get(work_date) or {}
            attendance_log.append({
                "work_date": work_date,
                "labour_code": code,
                "labourer_name": name,
                "status": day.get("status") or "",
                "hours_worked": day.get("hours_worked") or 0,
                "overtime_hours": day.get("overtime_hours") or ot.get("overtime_hours") or 0,
                "overtime_approved": bool(day.get("overtime_approved") or ot.get("overtime_approved")),
                "notes": day.get("notes") or "",
            })
        for item in line.get("selected_assignments") or line.get("work_items") or []:
            work_date = item.get("work_date")
            if work_date and (work_date < start.isoformat() or work_date > end.isoformat()):
                if not item.get("in_period"):
                    continue
            qty_log.append({
                "work_date": work_date,
                "labour_code": code,
                "labourer_name": name,
                "assignment_code": item.get("assignment_code") or "",
                "order_number": item.get("order_number") or "",
                "project_description": item.get("project_description") or "",
                "quantity": item.get("quantity") or 0,
                "unit": item.get("unit") or "",
                "rate_per_unit": item.get("rate_per_unit") or 0,
                "amount": item.get("amount") or 0,
                "remarks": item.get("remarks") or "",
            })
    ledger.sort(key=lambda e: (e.get("sort") or "", e.get("entry_type") or ""))
    attendance_log.sort(key=lambda e: (e.get("work_date") or "", e.get("labourer_name") or ""))
    qty_log.sort(key=lambda e: (e.get("work_date") or "", e.get("labourer_name") or ""))
    base.update({
        "ledger": ledger,
        "attendance_log": attendance_log,
        "qty_log": qty_log,
        **month_ctx_map,
    })
    return base


def build_consolidated_payroll_pdf(payload, meta):
    """A4 landscape consolidated register with teal header, totals, signatures and page numbers."""
    lines = payload.get("lines") or []
    headers, rows = payroll_register_table(lines)
    buf = io.BytesIO()
    pagesize = landscape(A4)
    generated = meta.get("generated") or datetime.now().strftime("%d-%m-%Y %H:%M")
    doc = SimpleDocTemplate(
        buf, pagesize=pagesize,
        leftMargin=20, rightMargin=20, topMargin=20, bottomMargin=34,
        title="Consolidated Payroll Register",
    )
    styles = official_styles()
    body_font, bold_font = pt.active_fonts()
    cell_style = ParagraphStyle(
        "PayCell", parent=styles["cell"], fontName=body_font, fontSize=6.6, leading=8.2,
    )
    cell_r = ParagraphStyle("PayCellR", parent=cell_style, alignment=2)
    head_style = ParagraphStyle(
        "PayHead", parent=styles["head"], fontName=bold_font, fontSize=6.4, leading=7.8,
    )
    title_style = ParagraphStyle("PayTitle", parent=styles["title"], fontName=bold_font, fontSize=14, leading=17)
    party_style = ParagraphStyle("PayParty", parent=styles["party"], fontName=bold_font, fontSize=10.5, leading=13)
    sub_style = ParagraphStyle("PaySub", parent=styles["subtitle"], fontName=body_font, fontSize=8, leading=10)
    meta_style = ParagraphStyle("PayMeta", parent=styles["meta"], fontName=body_font, fontSize=7.8, leading=10)
    sig_style = ParagraphStyle("PaySig", parent=styles["sig"], fontName=bold_font, fontSize=8.4, leading=11)
    money_idx = {i for i, h in enumerate(headers) if "(INR)" in h}
    number_idx = {i for i, h in enumerate(headers) if h in ("Present / Qty", "OT Hrs")}

    def fmt_row(row):
        cells = []
        for i, value in enumerate(row):
            if value in (None, ""):
                text = ""
            elif i in money_idx and isinstance(value, (int, float)):
                text = f"{value:,.2f}"
            elif i in number_idx and isinstance(value, (int, float)):
                text = f"{value:g}"
            else:
                text = str(value)
            cells.append(Paragraph(_mcs_xml(text), cell_r if i in money_idx or i in number_idx else cell_style))
        return cells

    elements = [Paragraph(_mcs_xml("CONSOLIDATED PAYROLL REGISTER"), title_style)]
    company = meta.get("company_name") or ""
    if company:
        elements.append(Paragraph(_mcs_xml(company), party_style))
    contact = "   |   ".join(x for x in [meta.get("company_phone"), meta.get("company_email")] if x)
    if contact:
        elements.append(Paragraph(_mcs_xml(contact), sub_style))
    period = f"Period: {meta.get('from') or ''} to {meta.get('to') or ''}"
    months = payload.get("months") or []
    status_text = meta.get("status_text")
    if not status_text:
        status = payload.get("status") or "new"
        status_text = "Consolidated Report" if len(months) > 1 else {
            "finalized": "Finalized", "reviewed": "Reviewed", "draft": "Draft", "new": "Draft",
        }.get(str(status).lower(), str(status).title())
    elements.append(Paragraph(
        _mcs_xml(f"{period}   |   Status: {status_text}   |   Generated: {generated}   |   Records: {len(rows)}"),
        meta_style,
    ))
    elements.append(HRFlowable(width="100%", thickness=0.7, color=pt.TEAL, spaceBefore=2, spaceAfter=7))

    data = [[Paragraph(_mcs_xml(h), head_style) for h in headers]]
    for row in rows:
        data.append(fmt_row(row))
    total_cells = [""] * len(headers)

    def total_for(idx):
        return sum((row[idx] or 0) for row in rows if isinstance(row[idx], (int, float)))

    total_cells[0] = f"TOTAL ({len(rows)})"
    for idx in money_idx:
        total_cells[idx] = f"{total_for(idx):,.2f}"
    total_row = []
    for i, value in enumerate(total_cells):
        total_row.append(Paragraph(_mcs_xml(value), ParagraphStyle(
            "PayTotal", parent=cell_r if i in money_idx else cell_style, fontName=bold_font, fontSize=6.2,
        )))
    data.append(total_row)

    available = pagesize[0] - 40
    weights = [
        0.86, 1.05, 0.74, 0.70, 0.66, 0.42, 0.80, 0.68, 0.72, 0.80, 0.76,
        0.74, 0.86, 0.80, 0.74, 0.86, 0.80, 0.86, 0.62,
    ]
    total_weight = sum(weights) or 1
    col_widths = [available * w / total_weight for w in weights]
    table = Table(data, colWidths=col_widths, repeatRows=1, splitByRow=1)
    style = official_table_style(header_rows=1, font_size=6.6, row_count=len(data))
    style.add("BACKGROUND", (0, 0), (-1, 0), pt.TEAL)
    style.add("TEXTCOLOR", (0, 0), (-1, 0), colors.white)
    style.add("ALIGN", (0, 1), (-1, -1), "LEFT")
    style.add("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    for idx in money_idx:
        style.add("ALIGN", (idx, 1), (idx, -1), "RIGHT")
    style.add("BACKGROUND", (0, -1), (-1, -1), pt.TEAL_SOFT)
    style.add("LINEABOVE", (0, -1), (-1, -1), 0.8, pt.TEAL)
    style.add("FONTNAME", (0, -1), (-1, -1), bold_font)
    style.add("LEFTPADDING", (0, 0), (-1, -1), 2.5)
    style.add("RIGHTPADDING", (0, 0), (-1, -1), 2.5)
    style.add("TOPPADDING", (0, 1), (-1, -1), 2.4)
    style.add("BOTTOMPADDING", (0, 1), (-1, -1), 2.4)
    table.setStyle(style)
    elements.append(table)

    if not rows:
        elements.append(Spacer(1, 10))
        elements.append(Paragraph("No payroll records for the selected period.", styles["empty"]))

    elements.append(Spacer(1, 18))
    sign_pairs = [
        ("Prepared By / Accountant", "Signature: ______________    Date: __________"),
        ("Proprietor / Authorised Signatory", "Signature: ______________    Date: __________"),
    ]
    sig_data = [[
        Paragraph(_mcs_xml(label), sig_style),
        Paragraph(_mcs_xml(hint), sig_style),
    ] for label, hint in sign_pairs]
    sig_table = Table(sig_data, colWidths=[available * 0.48, available * 0.48])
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
    elements.append(sig_table)

    footer_meta = {
        "generated": generated,
        "document": "Consolidated Payroll Register",
        "order": "",
        "left": 20,
        "right_m": 20,
        "rule": True,
        "rule_color": pt.GRID,
        "color": pt.MUTED,
        "font": body_font,
        "font_size": 7.5,
        "left_text": f"Generated: {generated}",
        "center_text": f"Consolidated Payroll Register   |   Period: {meta.get('from') or ''} to {meta.get('to') or ''}   |   Status: {status_text}",
        "right_template": "Page {page} of {total}",
    }
    doc.build(elements, canvasmaker=official_canvasmaker(footer_meta, pagesize))
    buf.seek(0)
    return buf


def refresh_draft_settlement_for_date(work_date):
    month_key = attendance_mod.month_key(work_date)
    settlement = SalarySettlement.query.filter_by(month=month_key).first()
    if not settlement or settlement.status == "finalized":
        return
    refresh_settlement_lines(settlement, work_date.year, work_date.month, prune=True, reset_status=True)


def refresh_settlement_lines(settlement, year, month, prune=False, reset_status=False):
    labourers = Labourer.query.order_by(Labourer.full_name).all()
    existing_rows = SalarySettlementLine.query.filter_by(settlement_id=settlement.id).order_by(SalarySettlementLine.id.asc()).all()
    existing = {line.labourer_id: line for line in existing_rows}
    keep_ids = set()
    for labourer in labourers:
        if not labourer.active and not labourer_has_month_activity(labourer, year, month):
            continue
        line = existing.get(labourer.id)
        overrides = {"recovery_policy": load_settings().get("advance_recovery_policy")}
        if line:
            overrides.update({
                "adjustment_amount": line.adjustment_amount,
                "other_additions": line.adjustment_amount,
                "adjustment_reason": line.adjustment_reason,
                "other_addition_notes": line.adjustment_reason,
                "other_deductions": line.other_deductions,
                "other_deduction_notes": line.other_deduction_notes,
                "advance_deduction": line.advance_deduction,
                "notes": line.notes,
            })
        preview = payroll_mod.preview_labourer(labourer, year, month, overrides, exclude_settlement_id=settlement.id)
        if not line:
            line = SalarySettlementLine(settlement_id=settlement.id, labourer_id=labourer.id, status="draft")
            db.session.add(line)
            db.session.flush()
            existing[labourer.id] = line
        apply_line_preview(line, preview)
        rebuild_line_recoveries(line)
        if payroll_mod.money(line.paid_amount) > 0:
            line.status = payroll_mod.line_payment_status(line)
        elif reset_status and line.status in ("draft", "reviewed", "finalized"):
            line.status = "draft"
        keep_ids.add(labourer.id)
    if prune:
        for line in list(settlement.lines):
            if line.labourer_id not in keep_ids and not line.payments:
                db.session.delete(line)
    return keep_ids


def commit_attendance_and_refresh(work_date):
    db.session.commit()
    try:
        refresh_draft_settlement_for_date(work_date)
        db.session.commit()
    except Exception:
        db.session.rollback()


@app.get("/api/labourers/<int:lid>/attendance")
@auth_required
def get_labourer_attendance(lid):
    labourer = db.get_or_404(Labourer, lid)
    args = request.args
    if args.get("from_date") or args.get("to_date"):
        start = parse_date(args.get("from_date"), "from date") or date.today().replace(day=1)
        end = parse_date(args.get("to_date"), "to date") or date.today()
        if end < start:
            return jsonify({"error": "To date cannot be earlier than from date"}), 400
        records = attendance_mod.records_for(lid, start, end)
        totals = attendance_mod.summarize(records, start, end)
        days = []
        for day in attendance_mod.daterange(start, end):
            row = records.get(day)
            days.append({
                "date": day.isoformat(),
                "status": row.status if row else attendance_mod.UNMARKED,
                "notes": row.notes if row else "",
                "locked": attendance_mod.is_finalized_date(day),
                **attendance_mod.hours_payload(row, row.status if row else attendance_mod.UNMARKED, labourer),
            })
        return jsonify({
            "labourer_id": labourer.id,
            "labourer_name": labourer.full_name,
            "labour_code": labourer.labour_code,
            "from_date": start.isoformat(),
            "to_date": end.isoformat(),
            "days": days,
            **totals,
        })
    try:
        year, month, month_key = payroll_mod.parse_month(args.get("month") or date.today().strftime("%Y-%m"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(attendance_mod.calendar_payload(labourer, year, month))


@app.put("/api/labourers/<int:lid>/attendance")
@auth_required
def put_labourer_attendance(lid):
    labourer = db.get_or_404(Labourer, lid)
    data = request.get_json(silent=True) or {}
    work_date = parse_date(data.get("work_date") or data.get("date"), "work date")
    if not work_date:
        return jsonify({"error": "Work date is required"}), 400
    try:
        status = attendance_mod.parse_status(data.get("status"), allow_clear=True)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    notes = (data.get("notes") or "").strip()
    try:
        row, action = attendance_mod.set_status(labourer, work_date, status, notes, hours_data=data)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 400
    if action != "unchanged":
        audit("attendance", labourer.id, action, f"{labourer.full_name} {work_date.isoformat()} {status or attendance_mod.UNMARKED}")
        commit_attendance_and_refresh(work_date)
    year, month = work_date.year, work_date.month
    return jsonify(attendance_mod.calendar_payload(labourer, year, month))


@app.get("/api/attendance")
@auth_required
def list_attendance():
    args = request.args
    work_date = parse_date(args.get("date") or args.get("work_date"), "work date") or date.today()
    q = Labourer.query
    if args.get("search"):
        term = f"%{args['search']}%"
        q = q.filter(db.or_(
            Labourer.full_name.ilike(term), Labourer.mobile.ilike(term),
            Labourer.labour_code.ilike(term), Labourer.category.ilike(term),
        ))
    if args.get("category"):
        q = q.filter(db.func.lower(Labourer.category) == args["category"].strip().lower())
    if args.get("active") == "true":
        q = q.filter(Labourer.active.is_(True))
    if args.get("active") == "false":
        q = q.filter(Labourer.active.is_(False))
    if args.get("salary_type"):
        q = q.filter(Labourer.salary_type == args["salary_type"])
    labourers = q.order_by(Labourer.full_name).all()
    return jsonify(attendance_mod.daily_sheet(work_date, labourers))


@app.post("/api/attendance")
@auth_required
def save_attendance():
    data = request.get_json(silent=True) or {}
    work_date = parse_date(data.get("work_date") or data.get("date"), "work date")
    if not work_date:
        return jsonify({"error": "Work date is required"}), 400
    entries = data.get("entries") or data.get("items") or []
    if not entries:
        return jsonify({"error": "At least one attendance entry is required"}), 400
    saved = 0
    errors = []
    for item in entries:
        try:
            lid = int(item.get("labourer_id") or item.get("id"))
        except (TypeError, ValueError):
            errors.append("Invalid labourer")
            continue
        labourer = db.session.get(Labourer, lid)
        if not labourer:
            errors.append(f"Labourer {lid} not found")
            continue
        try:
            status = attendance_mod.parse_status(item.get("status"), allow_clear=True)
        except ValueError as exc:
            errors.append(f"{labourer.full_name}: {exc}")
            continue
        notes = (item.get("notes") or "").strip()
        try:
            _, action = attendance_mod.set_status(labourer, work_date, status, notes, hours_data=item)
        except ValueError as exc:
            errors.append(f"{labourer.full_name}: {exc}")
            continue
        except PermissionError as exc:
            return jsonify({"error": str(exc)}), 400
        if action != "unchanged":
            saved += 1
    if errors and not saved:
        return jsonify({"error": errors[0]}), 400
    if saved:
        audit("attendance", 0, "bulk", f"{work_date.isoformat()} {saved} records")
        commit_attendance_and_refresh(work_date)
    q = Labourer.query
    if data.get("active") is True or str(data.get("active") or "").lower() == "true":
        q = q.filter(Labourer.active.is_(True))
    labourers = q.order_by(Labourer.full_name).all()
    return jsonify(attendance_mod.daily_sheet(work_date, labourers))


# ---------------------------------------------------------------------------
# Payroll: advances, wage history, monthly settlement
# ---------------------------------------------------------------------------

@app.get("/api/labourers/<int:lid>/advances")
@auth_required
def list_labourer_advances(lid):
    db.get_or_404(Labourer, lid)
    rows = LabourAdvance.query.filter_by(labourer_id=lid).order_by(LabourAdvance.advance_date.desc(), LabourAdvance.id.desc()).all()
    outstanding, _ = payroll_mod.outstanding_advances(lid)
    return jsonify({
        "items": [serialize_advance(x, include_history=True) for x in rows],
        "outstanding": outstanding,
        "summary": payroll_mod.advance_summary(rows),
    })


@app.post("/api/labourers/<int:lid>/advances")
@auth_required
def create_labourer_advance(lid):
    labourer = db.get_or_404(Labourer, lid)
    data = request.get_json(silent=True) or {}
    amount = money(data.get("amount"), "Advance amount")
    if amount <= 0:
        return jsonify({"error": "Advance amount must be greater than zero"}), 400
    method = parse_advance_method(data.get("payment_method") or data.get("method"))
    reference = (data.get("reference_number") or data.get("reference") or "").strip()
    if method in ("Bank Transfer", "UPI") and not reference:
        return jsonify({"error": "Transaction / reference number is required for digital payments"}), 400
    idempotency_key = (data.get("idempotency_key") or "").strip()
    if idempotency_key:
        existing = LabourAdvance.query.filter_by(labourer_id=lid, idempotency_key=idempotency_key).first()
        if existing:
            payload = serialize_advance(existing, include_history=True)
            payload["reused"] = True
            return jsonify(payload), 200
    row = LabourAdvance(
        labourer_id=lid,
        advance_code=next_code(LabourAdvance, "advance_code", "ADV-"),
        advance_date=parse_date(data.get("advance_date"), "advance date") or date.today(),
        amount=amount,
        payment_method=method,
        reference_number=reference,
        notes=(data.get("notes") or data.get("purpose") or "").strip(),
        status="open",
        idempotency_key=idempotency_key,
        created_by=g.user.username,
    )
    db.session.add(row)
    db.session.flush()
    payroll_mod.refresh_advance_status(lid)
    audit("advance", row.id, "create", f"{labourer.full_name} {row.advance_code} {amount}")
    db.session.commit()
    return jsonify(serialize_advance(row, include_history=True)), 201


@app.get("/api/advances/<int:aid>")
@auth_required
def get_advance(aid):
    row = db.get_or_404(LabourAdvance, aid)
    return jsonify(serialize_advance(row, include_history=True))


@app.put("/api/advances/<int:aid>")
@auth_required
def update_advance(aid):
    row = db.get_or_404(LabourAdvance, aid)
    if row.status == "reversed" or row.reversed_at:
        return jsonify({"error": "A reversed advance cannot be edited."}), 400
    if any(not getattr(r, "reversed_at", None) for r in row.recoveries):
        return jsonify({"error": "This advance already has recoveries and cannot be edited. Reverse it or record a new advance instead."}), 400
    data = request.get_json(silent=True) or {}
    if "amount" in data:
        amount = money(data.get("amount"), "Advance amount")
        if amount <= 0:
            return jsonify({"error": "Advance amount must be greater than zero"}), 400
        row.amount = amount
    if data.get("advance_date"):
        row.advance_date = parse_date(data.get("advance_date"), "advance date")
    if "notes" in data or "purpose" in data:
        row.notes = (data.get("notes") or data.get("purpose") or "").strip()
    if data.get("payment_method") or data.get("method"):
        row.payment_method = parse_advance_method(data.get("payment_method") or data.get("method"), row.payment_method)
    if "reference_number" in data or "reference" in data:
        row.reference_number = (data.get("reference_number") or data.get("reference") or "").strip()
    payroll_mod.refresh_advance_status(row.labourer_id)
    audit("advance", row.id, "update", row.labourer.full_name if row.labourer else "")
    db.session.commit()
    return jsonify(serialize_advance(row, include_history=True))


@app.post("/api/advances/<int:aid>/reverse")
@auth_required
def reverse_advance(aid):
    row = db.get_or_404(LabourAdvance, aid)
    if row.status == "reversed" or row.reversed_at:
        return jsonify({"error": "This advance is already reversed."}), 400
    data = request.get_json(silent=True) or {}
    reason = (data.get("reason") or data.get("reversal_reason") or "").strip()
    if not reason:
        return jsonify({"error": "A reversal reason is required"}), 400
    active = [r for r in row.recoveries if not getattr(r, "reversed_at", None)]
    now = datetime.utcnow()
    for recovery in active:
        recovery.reversed_at = now
        recovery.reversed_by = g.user.username
        recovery.reversal_reason = reason
    row.status = "reversed"
    row.reversed_at = now
    row.reversed_by = g.user.username
    row.reversal_reason = reason
    payroll_mod.refresh_advance_status(row.labourer_id)
    audit("advance", row.id, "reverse", f"{row.advance_code} {reason}")
    db.session.commit()
    return jsonify(serialize_advance(row, include_history=True))


@app.delete("/api/advances/<int:aid>")
@auth_required
def delete_advance(aid):
    row = db.get_or_404(LabourAdvance, aid)
    if row.recoveries or row.status == "reversed" or row.reversed_at:
        return jsonify({"error": "This advance already has recoveries or was reversed. Use reverse with a reason instead of deleting."}), 400
    db.session.delete(row)
    db.session.commit()
    return jsonify({"message": "Advance removed"})


@app.get("/api/payroll/preview")
@auth_required
def payroll_preview():
    args = request.args
    if args.get("from_date") or args.get("to_date") or args.get("from") or args.get("to"):
        try:
            start, end = resolve_payroll_period(args)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        payload = build_payroll_period_lines(start, end, {
            "labourer_id": args.get("labourer_id"),
            "salary_type": args.get("salary_type"),
            "payment_status": args.get("payment_status"),
            "search": args.get("search"),
        })
        return jsonify(payload)
    try:
        year, month, month_key = payroll_mod.parse_month(request.args.get("month"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    settlement = SalarySettlement.query.filter_by(month=month_key).first()
    labourers = Labourer.query.order_by(Labourer.full_name).all()
    stored = {line.labourer_id: line for line in settlement.lines} if settlement else {}
    lines = []
    for labourer in labourers:
        if not labourer.active and not labourer_has_month_activity(labourer, year, month):
            continue
        overrides = {}
        line = stored.get(labourer.id)
        if line:
            overrides = {
                "adjustment_amount": line.adjustment_amount,
                "other_additions": line.adjustment_amount,
                "adjustment_reason": line.adjustment_reason,
                "other_addition_notes": line.adjustment_reason,
                "other_deductions": line.other_deductions,
                "other_deduction_notes": line.other_deduction_notes,
                "advance_deduction": line.advance_deduction,
                "notes": line.notes,
                "recovery_policy": load_settings().get("advance_recovery_policy"),
            }
        lines.append(payroll_mod.preview_labourer(
            labourer, year, month, overrides,
            exclude_settlement_id=settlement.id if settlement else None,
        ))
    if settlement:
        stored = {line.labourer_id: line for line in settlement.lines}
        for item in lines:
            line = stored.get(item["labourer_id"])
            if not line:
                continue
            item["id"] = line.id
            item["settlement_id"] = settlement.id
            item["paid_amount"] = payroll_mod.money(line.paid_amount)
            item["remaining"] = payroll_mod.money(max(0.0, (item["net_payable"] or 0) - (line.paid_amount or 0)))
            item["payment_status"] = payroll_mod.display_payment_status(line.paid_amount, item["net_payable"])
            item["status"] = line.status
            item["payments"] = [p.to_dict() for p in line.payments]
            item["recoveries"] = [r.to_dict() for r in line.recoveries if not getattr(r, "reversed_at", None)]
            item["overtime_days"] = item.get("overtime_days")
            item["overtime_hours"] = item.get("overtime_hours")
            item["adjustment_amount"] = line.adjustment_amount
            item["other_additions"] = payroll_mod.money(line.adjustment_amount)
            item["adjustment_reason"] = line.adjustment_reason or ""
            item["other_addition_notes"] = line.adjustment_reason or ""
            item["other_deductions"] = line.other_deductions
            item["other_deduction_notes"] = line.other_deduction_notes or ""
            item["notes"] = line.notes or ""
            item["remaining"] = payroll_mod.money(max(0.0, (item["net_payable"] or 0) - (line.paid_amount or 0)))
            item["payment_status"] = payroll_mod.display_payment_status(line.paid_amount, item["net_payable"])
            payroll_mod.enrich_line_display(item)
    lines = [payroll_mod.enrich_line_display(x) for x in lines]
    totals = payroll_mod.month_summary_totals(lines)
    warnings = []
    if totals.get("unmarked_days"):
        warnings.append(f"{totals['unmarked_days']} day(s) are still Not Marked.")
    if totals.get("hours_incomplete"):
        warnings.append(f"{totals['hours_incomplete']} Present day(s) have no working hours recorded.")
    if totals.get("overtime_pending"):
        warnings.append(f"{totals['overtime_pending']} day(s) have overtime that is not approved and will not be paid.")
    if totals.get("missing_salary"):
        warnings.append(f"{totals['missing_salary']} labourer(s) are missing salary details.")
    return jsonify({
        "month": month_key,
        "status": settlement.status if settlement else "new",
        "settlement_id": settlement.id if settlement else None,
        "recovery_policy": payroll_mod.recovery_policy_value(),
        "lines": lines,
        "totals": totals,
        "warnings": warnings,
        "labourers": [{"id": x.id, "full_name": x.full_name, "labour_code": x.labour_code, "salary_type": x.salary_type} for x in labourers if x.active or any(l["labourer_id"] == x.id for l in lines)],
    })


@app.get("/api/payroll/settlements")
@auth_required
def list_settlements():
    rows = SalarySettlement.query.order_by(SalarySettlement.month.desc()).all()
    return jsonify([serialize_settlement(x) for x in rows])


@app.get("/api/payroll/settlements/<int:sid>")
@auth_required
def get_settlement(sid):
    settlement = db.get_or_404(SalarySettlement, sid)
    return jsonify(serialize_settlement(settlement, include_lines=True))


@app.post("/api/payroll/settlements")
@auth_required
def create_or_refresh_settlement():
    data = request.get_json(silent=True) or {}
    try:
        year, month, month_key = payroll_mod.parse_month(data.get("month"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    settlement = SalarySettlement.query.filter_by(month=month_key).first()
    if not settlement:
        try:
            settlement = SalarySettlement(month=month_key, status="draft", created_by=g.user.username, notes=data.get("notes") or "")
            db.session.add(settlement)
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            settlement = SalarySettlement.query.filter_by(month=month_key).first()
    if not settlement:
        return jsonify({"error": "Could not prepare payroll for this month."}), 500
    had_lines = bool(SalarySettlementLine.query.filter_by(settlement_id=settlement.id).first())
    if settlement.status == "finalized":
        return jsonify(serialize_settlement(settlement, include_lines=True)), 200
    keep_ids = refresh_settlement_lines(settlement, year, month)
    for line in list(settlement.lines):
        if line.labourer_id not in keep_ids:
            if line.payments:
                return jsonify({"error": f"Cannot drop {line.labourer.full_name} because payments already exist."}), 400
            db.session.delete(line)
    audit("settlement", settlement.id, "prepare", month_key)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        settlement = SalarySettlement.query.filter_by(month=month_key).first()
    return jsonify(serialize_settlement(settlement, include_lines=True)), 200 if had_lines else 201


@app.put("/api/payroll/settlements/<int:sid>/lines/<int:lid>")
@auth_required
def update_settlement_line(sid, lid):
    settlement = db.get_or_404(SalarySettlement, sid)
    if settlement.status == "finalized":
        return jsonify({"error": "This month is finalized and locked. Reopen the payroll month to edit."}), 400
    line = SalarySettlementLine.query.filter_by(id=lid, settlement_id=sid).first()
    if not line:
        abort(404)
    data = request.get_json(silent=True) or {}
    year, month, _ = payroll_mod.parse_month(settlement.month)
    other_additions = data.get("other_additions", data.get("adjustment_amount", line.adjustment_amount))
    other_addition_notes = data.get("other_addition_notes", data.get("adjustment_reason", line.adjustment_reason))
    overrides = {
        "adjustment_amount": other_additions,
        "other_additions": other_additions,
        "adjustment_reason": other_addition_notes,
        "other_addition_notes": other_addition_notes,
        "other_deductions": data.get("other_deductions", line.other_deductions),
        "other_deduction_notes": data.get("other_deduction_notes", line.other_deduction_notes),
        "advance_deduction": data.get("advance_deduction", line.advance_deduction),
        "notes": data.get("notes", line.notes),
        "recovery_policy": load_settings().get("advance_recovery_policy"),
    }
    if data.get("salary_type"):
        overrides["salary_type"] = parse_salary_type(data.get("salary_type"))
    if data.get("assignment_ids") is not None:
        overrides["assignment_ids"] = data.get("assignment_ids")
    preview = payroll_mod.preview_labourer(line.labourer, year, month, overrides, exclude_settlement_id=settlement.id)
    apply_line_preview(line, preview)
    rebuild_line_recoveries(line)
    if payroll_mod.money(line.paid_amount) > 0:
        line.status = payroll_mod.line_payment_status(line)
    audit("settlement", settlement.id, "line-update", line.labourer.full_name if line.labourer else "")
    db.session.commit()
    return jsonify(serialize_settlement_line(line))


@app.post("/api/payroll/settlements/<int:sid>/review")
@auth_required
def review_settlement(sid):
    settlement = db.get_or_404(SalarySettlement, sid)
    if settlement.status == "finalized":
        return jsonify({"error": "This month is finalized and locked. Reopen the payroll month to review."}), 400
    if not settlement.lines:
        return jsonify({"error": "Prepare the settlement before review"}), 400
    settlement.status = "reviewed"
    settlement.reviewed_at = datetime.utcnow()
    settlement.reviewed_by = g.user.username
    for line in settlement.lines:
        if line.status in ("draft", "reviewed"):
            line.status = "reviewed"
    audit("settlement", settlement.id, "review", settlement.month)
    db.session.commit()
    return jsonify(serialize_settlement(settlement, include_lines=True))


@app.post("/api/payroll/settlements/<int:sid>/finalize")
@auth_required
def finalize_settlement(sid):
    settlement = db.get_or_404(SalarySettlement, sid)
    year, month, _ = payroll_mod.parse_month(settlement.month)
    unmarked_total = sum(int(getattr(line, "unmarked_days", 0) or 0) for line in settlement.lines)
    if unmarked_total:
        start, end = attendance_mod.month_bounds(year, month)
        unmarked_total = 0
        for line in settlement.lines:
            if not line.labourer or (line.salary_type or "daily") == "other":
                continue
            totals = attendance_mod.range_summary(line.labourer, start, end)
            unmarked_total += totals.get("unmarked_days") or 0
        if unmarked_total and not (request.get_json(silent=True) or {}).get("confirm_unmarked"):
            return jsonify({
                "error": f"{unmarked_total} day(s) are still Not Marked this month. Unmarked days are not paid. Confirm to finalize anyway.",
                "unmarked_days": unmarked_total,
                "requires_confirmation": True,
            }), 400
    pending_ot = 0
    incomplete_hours = 0
    start, end = attendance_mod.month_bounds(year, month)
    for line in settlement.lines:
        if not line.labourer or (line.salary_type or "daily") == "other":
            continue
        ot_info = attendance_mod.overtime_details_for(line.labourer, start, end)
        pending_ot += ot_info.get("overtime_pending") or 0
        incomplete_hours += ot_info.get("hours_incomplete") or 0
    confirm_data = request.get_json(silent=True) or {}
    if (pending_ot or incomplete_hours) and not confirm_data.get("confirm_overtime"):
        parts = []
        if incomplete_hours:
            parts.append(f"{incomplete_hours} Present day(s) have no working hours")
        if pending_ot:
            parts.append(f"{pending_ot} day(s) have unapproved overtime that will not be paid")
        return jsonify({
            "error": f"{'; '.join(parts)}. Confirm to finalize anyway.",
            "hours_incomplete": incomplete_hours,
            "overtime_pending": pending_ot,
            "requires_confirmation": True,
        }), 400
    settlement.status = "finalized"
    settlement.finalized_at = datetime.utcnow()
    settlement.finalized_by = g.user.username
    for line in settlement.lines:
        rebuild_line_recoveries(line)
        if payroll_mod.money(line.paid_amount) <= 0:
            line.status = "finalized"
        else:
            line.status = payroll_mod.line_payment_status(line)
    audit("settlement", settlement.id, "finalize", settlement.month)
    db.session.commit()
    return jsonify(serialize_settlement(settlement, include_lines=True))


@app.post("/api/payroll/settlements/<int:sid>/reopen")
@auth_required
def reopen_settlement(sid):
    settlement = db.get_or_404(SalarySettlement, sid)
    settlement.status = "draft"
    settlement.finalized_at = None
    settlement.finalized_by = ""
    settlement.reviewed_at = None
    settlement.reviewed_by = ""
    now = datetime.utcnow()
    for line in settlement.lines:
        for recovery in line.recoveries:
            if getattr(recovery, "reversed_at", None):
                continue
            recovery.reversed_at = now
            recovery.reversed_by = g.user.username
            recovery.reversal_reason = recovery.reversal_reason or "Settlement reopened"
        payroll_mod.refresh_advance_status(line.labourer_id)
        if line.status in ("finalized", "reviewed"):
            line.status = "draft" if payroll_mod.money(line.paid_amount) <= 0 else payroll_mod.line_payment_status(line)
    audit("settlement", settlement.id, "reopen", settlement.month)
    db.session.commit()
    return jsonify(serialize_settlement(settlement, include_lines=True))


@app.post("/api/payroll/settlements/<int:sid>/lines/<int:lid>/payments")
@auth_required
def create_salary_payment(sid, lid):
    settlement = db.get_or_404(SalarySettlement, sid)
    line = SalarySettlementLine.query.filter_by(id=lid, settlement_id=sid).first()
    if not line:
        abort(404)
    data = request.get_json(silent=True) or {}
    amount = money(data.get("amount"), "Payment amount")
    if amount <= 0:
        return jsonify({"error": "Payment amount must be greater than zero"}), 400
    remaining = payroll_mod.money(max(0.0, (line.net_payable or 0) - (line.paid_amount or 0)))
    if remaining <= 0:
        return jsonify({"error": "Pay Salary is not available because net payable is Rs 0. Remaining advance is carried forward."}), 400
    if amount - remaining > 0.009:
        return jsonify({"error": f"Payment cannot exceed remaining payable of {remaining}"}), 400
    if payroll_mod.money(line.paid_amount) + 0.009 >= payroll_mod.money(line.net_payable) and payroll_mod.money(line.net_payable) > 0:
        return jsonify({"error": "Salary for this period is already fully paid."}), 400
    try:
        method = payroll_mod.parse_payment_method(data.get("method") or data.get("payment_method"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    reference = (data.get("reference_number") or data.get("reference") or "").strip()
    if method in ("Bank Transfer", "UPI") and not reference:
        return jsonify({"error": "Transaction / reference number is required for digital payments"}), 400
    idempotency_key = (data.get("idempotency_key") or "").strip()
    if idempotency_key:
        existing = SalaryPayment.query.filter_by(line_id=line.id, idempotency_key=idempotency_key).first()
        if existing:
            return jsonify(serialize_settlement_line(line)), 200
    payment = SalaryPayment(
        line_id=line.id,
        labourer_id=line.labourer_id,
        payment_date=parse_date(data.get("payment_date"), "payment date") or date.today(),
        amount=amount,
        method=method,
        reference_number=reference,
        idempotency_key=idempotency_key,
        notes=(data.get("notes") or data.get("remarks") or "").strip(),
        created_by=g.user.username,
    )
    db.session.add(payment)
    line.paid_amount = payroll_mod.money((line.paid_amount or 0) + amount)
    allocate_other_payment(line, amount)
    line.status = payroll_mod.line_payment_status(line)
    audit("salary-payment", line.id, "create", f"{line.labourer.full_name if line.labourer else ''} {amount}")
    db.session.commit()
    return jsonify(serialize_settlement_line(line)), 201


def payroll_workbook_payload(month_key, status, lines):
    advances = []
    recoveries = []
    overtime = []
    payments = []
    outstanding = []
    for line in lines:
        for item in line.get("period_advances") or []:
            advances.append({
                **item,
                "labour_code": line.get("labour_code"),
                "labourer_name": line.get("labourer_name"),
            })
        for item in (line.get("recoveries") or line.get("period_recoveries") or []):
            recoveries.append({
                **item,
                "labour_code": line.get("labour_code"),
                "labourer_name": line.get("labourer_name"),
            })
        details = line.get("overtime_details") or []
        if details:
            for day in details:
                if (day.get("overtime_hours") or 0) > 0 or day.get("hours_incomplete"):
                    overtime.append({
                        "labour_code": line.get("labour_code"),
                        "labourer_name": line.get("labourer_name"),
                        "salary_type": line.get("salary_type"),
                        "work_date": day.get("work_date"),
                        "hours_worked": day.get("hours_worked") or 0,
                        "overtime_hours": day.get("overtime_hours") or 0,
                        "overtime_rate": day.get("overtime_rate") or line.get("overtime_rate") or 0,
                        "overtime_amount": day.get("overtime_amount") or 0,
                        "overtime_approved": day.get("overtime_approved"),
                        "notes": "Approved" if day.get("overtime_approved") else (
                            "Hours missing" if day.get("hours_incomplete") else "Not approved"
                        ),
                    })
        elif (line.get("overtime_hours") or 0) > 0 or (line.get("overtime_amount") or 0) > 0:
            overtime.append(line)
        for item in line.get("payments") or []:
            payments.append({
                **item,
                "labour_code": line.get("labour_code"),
                "labourer_name": line.get("labourer_name"),
            })
        remaining = payroll_mod.money(line.get("remaining") if line.get("remaining") is not None else max(0.0, (line.get("net_payable") or 0) - (line.get("paid_amount") or 0)))
        if remaining > 0:
            outstanding.append({**line, "remaining": remaining})
    return {
        "month": month_key,
        "status": status,
        "totals": payroll_mod.month_summary_totals(lines),
        "lines": lines,
        "advances": advances,
        "recoveries": recoveries,
        "overtime": overtime,
        "payments": payments,
        "outstanding": outstanding,
    }


def filter_payroll_lines(lines, labourer_id="", salary_type="", payment_status="", search=""):
    result = []
    labourer_id = str(labourer_id or "").strip()
    salary_type = (salary_type or "").strip()
    payment_status = (payment_status or "").strip()
    search = (search or "").strip().lower()
    for line in lines:
        if labourer_id and str(line.get("labourer_id") or "") != labourer_id:
            continue
        if salary_type and (line.get("salary_type") or "daily") != salary_type:
            continue
        status = line.get("payment_status") or payroll_mod.display_payment_status(line.get("paid_amount"), line.get("net_payable"))
        if payment_status and status != payment_status:
            continue
        if search:
            blob = f"{line.get('labourer_name') or ''} {line.get('labour_code') or ''} {line.get('category') or ''}".lower()
            if search not in blob:
                continue
        result.append(line)
    return result


@app.get("/api/payroll/export")
@auth_required
def payroll_export():
    try:
        start, end = resolve_payroll_period(request.args)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    payload = build_consolidated_payroll_payload(start, end, {
        "labourer_id": request.args.get("labourer_id"),
        "salary_type": request.args.get("salary_type"),
        "payment_status": request.args.get("payment_status"),
        "search": request.args.get("search"),
    })
    meta = {
        **company_meta(),
        "from": start.strftime("%d-%m-%Y"),
        "to": end.strftime("%d-%m-%Y"),
        "period_text": f"{start.strftime('%d-%m-%Y')} to {end.strftime('%d-%m-%Y')}",
        "generated": datetime.now().strftime("%d-%m-%Y %H:%M"),
    }
    fmt = (request.args.get("format") or "excel").lower()
    if fmt == "pdf":
        buf = build_consolidated_payroll_pdf(payload, meta)
        filename = f"Consolidated_Payroll_Register_{start.isoformat()}_to_{end.isoformat()}.pdf"
        return send_file(buf, as_attachment=True, download_name=filename, mimetype="application/pdf")
    buf = build_consolidated_payroll_workbook(payload, meta)
    filename = f"Consolidated_Payroll_Register_{start.isoformat()}_to_{end.isoformat()}.xlsx"
    return send_file(buf, as_attachment=True, download_name=filename,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def payroll_register_table(lines):
    headers = [
        "Labour ID", "Labourer", "Category", "Salary Type", "Present / Qty", "OT Hrs",
        "Base (INR)", "OT Pay (INR)", "Additions (INR)", "Gross (INR)",
        "Opening Adv (INR)", "Adv Given (INR)", "Adv Deducted (INR)", "Closing Adv (INR)",
        "Other Ded. (INR)", "Net Payable (INR)", "Already Paid (INR)", "Balance Payable (INR)",
        "Status",
    ]
    rows = []
    for row in lines:
        other = (row.get("salary_type") or "daily") == "other"
        paid = row.get("paid_amount") or 0
        net = row.get("net_payable") or 0
        rows.append([
            row.get("labour_code") or "",
            row.get("labourer_name") or "",
            row.get("category") or "",
            payroll_mod.salary_type_label(row.get("salary_type")),
            payroll_mod.quantity_totals_label(row.get("quantity_totals") or row.get("selected_assignments") or []) if other else (row.get("present_days") or 0),
            "" if other else (row.get("overtime_hours") or 0),
            round(row.get("base_earnings") or 0, 2),
            "" if other else round(row.get("overtime_amount") or 0, 2),
            round(row.get("other_additions") or row.get("adjustment_amount") or 0, 2),
            round(row.get("gross_amount") or 0, 2),
            round(row.get("previous_advance") or row.get("advance_outstanding") or row.get("opening_advance") or 0, 2),
            round(row.get("period_advance_total") or 0, 2),
            round(row.get("advance_deduction") or row.get("adjusted_this_month") or 0, 2),
            round(row.get("closing_advance") if row.get("closing_advance") is not None else (row.get("remaining_advance") or 0), 2),
            round(row.get("other_deductions") or 0, 2),
            round(net, 2),
            round(paid, 2),
            round(row.get("remaining") if row.get("remaining") is not None else max(0.0, net - paid), 2),
            row.get("payment_status") or payroll_mod.display_payment_status(paid, net),
        ])
    return headers, rows


@app.get("/api/payroll/settlements/<int:sid>/statement")
@auth_required
def settlement_statement(sid):
    settlement = db.get_or_404(SalarySettlement, sid)
    payload = serialize_settlement(settlement, include_lines=True)
    fmt = (request.args.get("format") or "json").lower()
    if fmt == "json":
        return jsonify(payload)
    lines = payload.get("lines") or []
    headers = [
        "Labour ID", "Labourer", "Category", "Salary type", "Present / Qty", "Absent", "Not Marked",
        "Base earnings", "OT hours", "OT pay", "Other additions", "Gross", "Previous advance", "Advances given",
        "Adjusted this month", "Remaining advance", "Other deductions", "Net payable", "Paid", "Remaining", "Payment status",
    ]
    rows = []
    for line in lines:
        other = (line.get("salary_type") or "daily") == "other"
        rows.append([
            line.get("labour_code") or "",
            line.get("labourer_name") or "",
            line.get("category") or "",
            payroll_mod.salary_type_label(line.get("salary_type")),
            payroll_mod.quantity_totals_label(line.get("quantity_totals") or line.get("selected_assignments") or []) if other else (line.get("present_days") or 0),
            "" if other else (line.get("absent_days") or 0),
            "" if other else (line.get("unmarked_days") or 0),
            line.get("base_earnings") or 0,
            "" if other else (line.get("overtime_hours") or 0),
            "" if other else (line.get("overtime_amount") or 0),
            line.get("other_additions") or line.get("adjustment_amount") or 0,
            line.get("gross_amount") or 0,
            line.get("previous_advance") or line.get("advance_outstanding") or 0,
            line.get("period_advance_total") or 0,
            line.get("adjusted_this_month") or line.get("advance_deduction") or 0,
            line.get("remaining_advance") or line.get("closing_advance") or 0,
            line.get("other_deductions") or 0,
            line.get("net_payable") or 0,
            line.get("paid_amount") or 0,
            line.get("remaining") or 0,
            line.get("payment_status") or payroll_mod.display_payment_status(line.get("paid_amount"), line.get("net_payable")),
        ])
    title = f"Monthly Payroll {settlement.month}"
    meta = {"from": settlement.month, "to": settlement.month, "month": settlement.month, "status": settlement.status, **company_meta()}
    if fmt == "excel":
        buf = build_payroll_workbook(payroll_workbook_payload(settlement.month, settlement.status, lines), meta)
        return send_file(buf, as_attachment=True, download_name=f"payroll-{settlement.month}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    buf = build_pdf_report(title, headers, rows, meta)
    return send_file(buf, as_attachment=True, download_name=f"payroll-{settlement.month}.pdf",
                     mimetype="application/pdf")


# ---------------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------------

def order_pdf(o):
    if not o.pdf_attachment_id:
        return None
    att = db.session.get(Attachment, o.pdf_attachment_id)
    return att.to_dict() if att else None


def order_costs(o):
    assignments = o.assignments
    costs = [assignment_with_costs(a) for a in assignments]
    estimated = round(sum(c["total_estimated"] for c in costs), 2)
    actual = round(sum(c["total_actual"] for c in costs), 2)
    labour_actual = round(sum(c["labour_actual"] for c in costs), 2)
    completed = sum(1 for a in assignments if a.status == "Completed")
    return {
        "assignment_count": len(assignments),
        "completed_count": completed,
        "estimated_cost": estimated,
        "actual_cost": actual,
        "labour_actual": labour_actual,
        "variance": round(estimated - actual, 2),
        "labour_variance": round((o.labour_value or 0) - labour_actual, 2),
        "scheme_variance": round((o.scheme_value or 0) - actual, 2),
        "budget_variance": round((o.scheme_value or 0) - actual, 2),
        "progress": round((completed / len(assignments)) * 100) if assignments else 0,
    }


ORDER_SEARCH_FIELDS = [
    "order_number", "client_name", "project_name", "work_location", "description",
    "remarks", "memo_number", "po_number", "project_id", "wbs_number", "network_number",
    "reservation_number", "serial_number", "reference_number", "req_no", "contractor_name",
    "asset_id", "loi_number", "note_sheet_no", "bill_sent_company_memo",
    "bill_sent_memo_no", "division_memo_no", "mb_no", "br_no", "status",
]


def filter_orders_query(args):
    q = WorkOrder.query
    term = (args.get("search") or "").strip()
    if term:
        like = f"%{term}%"
        clauses = [getattr(WorkOrder, f).ilike(like) for f in ORDER_SEARCH_FIELDS]
        clauses.append(WorkOrder.company_client.has(db.or_(
            CompanyClient.name.ilike(like),
            CompanyClient.short_name.ilike(like),
        )))
        clauses.append(WorkOrder.division.has(Division.name.ilike(like)))
        q = q.filter(db.or_(*clauses))
    if args.get("status"):
        q = q.filter(WorkOrder.status == args["status"])
    if args.get("division_id"):
        q = q.filter(WorkOrder.division_id == int(args["division_id"]))
    if args.get("supply_id"):
        q = q.filter(WorkOrder.supply_id == int(args["supply_id"]))
    if args.get("substation_id"):
        q = q.filter(WorkOrder.substation_id == int(args["substation_id"]))
    if args.get("company_client_id"):
        q = q.filter(WorkOrder.company_client_id == int(args["company_client_id"]))
    if args.get("client_name"):
        cname = args["client_name"].strip()
        q = q.filter(db.or_(
            WorkOrder.client_name == cname,
            WorkOrder.company_client.has(CompanyClient.name == cname),
        ))
    if args.get("from"):
        q = q.filter(WorkOrder.order_date >= parse_date(args["from"], "From date"))
    if args.get("to"):
        q = q.filter(WorkOrder.order_date <= parse_date(args["to"], "To date"))
    return q


def order_register_extra(o):
    asset_ids = order_material_asset_ids(o.id)
    return {
        **order_invoice_fallback(o),
        "material_asset_ids": asset_ids,
        "register": order_register_values(o, material_asset_ids=asset_ids),
        "material_status": order_material_balance(o),
    }


@app.get("/api/orders")
@auth_required
def list_orders():
    orders = filter_orders_query(request.args).order_by(
        db.case((WorkOrder.order_date.is_(None), 1), else_=0),
        WorkOrder.order_date.desc(),
        WorkOrder.id.desc(),
    ).all()
    result = []
    for o in orders:
        extra = {**order_costs(o), "pdf": order_pdf(o), **order_register_extra(o)}
        extra["order_material_count"] = OrderMaterial.query.filter_by(order_id=o.id).count()
        result.append(o.to_dict(extra=extra))
    return jsonify(result)


@app.get("/api/orders/<int:oid>")
@auth_required
def get_order(oid):
    o = db.get_or_404(WorkOrder, oid)
    assignments = sorted(o.assignments, key=lambda x: x.work_date or date.min, reverse=True)
    attachments = Attachment.query.filter_by(order_id=oid).order_by(Attachment.created_at.desc()).all()
    expenses = Expense.query.filter_by(order_id=oid).order_by(Expense.expense_date.desc()).all()
    material_total = 0.0
    material_actual = 0.0
    materials = []
    for a in assignments:
        for m in a.materials:
            materials.append(m.to_dict())
            material_total += m.estimated_total
            material_actual += m.actual_total
    order_materials = OrderMaterial.query.filter_by(order_id=oid).order_by(
        OrderMaterial.table_index, OrderMaterial.row_index, OrderMaterial.id).all()
    returns = MaterialReturn.query.filter_by(order_id=oid).order_by(
        MaterialReturn.return_date.desc(), MaterialReturn.id.desc()).all()
    return_qty = round(sum(r.quantity or 0 for r in returns), 4)
    return_amount = round(sum(r.total_amount or 0 for r in returns), 2)
    receipts = MaterialReceipt.query.filter_by(order_id=oid).order_by(
        MaterialReceipt.receipt_date.desc(), MaterialReceipt.id.desc()).all()
    receipt_lines = [line for rec in receipts for line in (rec.lines or [])]
    receipt_qty = round(sum(r.quantity or 0 for r in receipt_lines), 4)
    receipt_amount = round(sum(r.total_amount or 0 for r in receipt_lines), 2)
    received_map = receipt_progress_map([x.id for x in order_materials])
    returned_map = return_progress_map([x.id for x in order_materials])
    return jsonify(o.to_dict(extra={
        **order_costs(o),
        "scheme_calc": order_scheme_calcs(o),
        "pdf": order_pdf(o),
        "assignments": [assignment_with_costs(x) for x in assignments],
        "attachments": [x.to_dict() for x in attachments],
        "expenses": [x.to_dict() for x in expenses],
        "materials": materials,
        "order_materials": [apply_receipt_progress(x.to_dict(), received_map, returned_map) for x in order_materials],
        "material_returns": [{
            **x.to_dict(),
            "return_type_label": return_type_label(x),
        } for x in returns],
        "material_return_type_labels": RETURN_TYPE_LABELS,
        "material_return_categories": RETURN_CATEGORY_OPTIONS,
        "material_return_conditions": RETURN_CONDITION_OPTIONS,
        "material_return_qty": return_qty,
        "material_return_amount": return_amount,
        "material_receipts": [x.to_dict() for x in receipts],
        "material_receipt_qty": receipt_qty,
        "material_receipt_amount": receipt_amount,
        "next_receipt_number": next_code(MaterialReceipt, "receipt_number", "SIN-"),
        "next_return_number": next_code(MaterialReturn, "return_number", "SRN-"),
        "material_estimated": round(material_total, 2),
        "material_actual": round(material_actual, 2),
        **order_register_extra(o),
        "extract_job": (db.session.get(OrderExtractJob, o.extract_job_id).to_dict()
                        if o.extract_job_id else None),
        "extract_jobs": [j.to_dict() for j in OrderExtractJob.query.filter_by(order_id=oid)
                         .order_by(OrderExtractJob.id.desc())],
    }))


@app.get("/api/orders/<int:oid>/billing-readiness")
@auth_required
def order_billing_readiness(oid):
    o = db.get_or_404(WorkOrder, oid)
    balance = order_material_balance(o)
    settings = load_settings()
    tol = MATERIAL_BALANCE_TOL
    pills = []

    po_date = o.po_date.isoformat() if hasattr(o.po_date, "isoformat") else (o.po_date or "")
    memo_date = o.memo_date.isoformat() if hasattr(o.memo_date, "isoformat") else (o.memo_date or "")
    missing_dates = []
    if not po_date:
        missing_dates.append("PO date")
    if not memo_date:
        missing_dates.append("Memo date")
    pills.append({
        "key": "po_memo",
        "label": "PO/Memo Date",
        "status": "ok" if not missing_dates else "warn",
        "detail": "PO and Memo dates recorded" if not missing_dates else f"Missing {' and '.join(missing_dates)}",
        "action": "edit-order",
        "href": f"/orders?edit={o.id}",
    })

    status_keys = {s["key"] for s in balance.get("statuses") or []}
    balanced = (
        not balance.get("has_items")
        or (balance.get("unreturned", 0) <= tol and "consumption_pending" not in status_keys)
    )
    if not balance.get("has_items"):
        balance_detail = "No material items"
    elif balanced:
        balance_detail = (
            f"Issued {balance['total_issued']:g} · Consumed {balance['total_consumed']:g}"
            f" · Returned {balance['total_returned']:g}"
        )
    elif "consumption_pending" in status_keys:
        balance_detail = f"{balance['unreturned']:g} qty pending consumption / return"
    else:
        balance_detail = f"{balance['unreturned']:g} qty unreturned"
    pills.append({
        "key": "sirn_srn",
        "label": "SIRN/SRN Balanced",
        "status": "ok" if balanced else "warn",
        "detail": balance_detail,
        "action": "order-tab",
        "tab": "receipts",
        "href": f"/orders/{o.id}?tab=receipts",
    })

    has_mb = bool((o.mb_no or "").strip())
    pills.append({
        "key": "mb_no",
        "label": "M.B. No. Entered",
        "status": "ok" if has_mb else "warn",
        "detail": (o.mb_no or "").strip() if has_mb else "M.B. No. not entered",
        "action": "edit-order",
        "href": f"/orders?edit={o.id}",
    })

    pad_name = settings.get("company_pad") or ""
    pad_url = settings.get("company_pad_url") or ""
    pad_file = company_pad_file(pad_name) if pad_name else None
    if pad_name and pad_file and pad_file.exists():
        letter_status = "ok"
        letter_detail = pad_name
    elif pad_name:
        letter_status = "error"
        letter_detail = "Letterhead file missing from uploads"
    else:
        letter_status = "warn"
        letter_detail = "No letterhead configured"
    pills.append({
        "key": "letterhead",
        "label": "Letterhead Active",
        "status": letter_status,
        "detail": letter_detail,
        "action": "settings",
        "href": "/settings",
    })

    invoice = TaxInvoice.query.filter_by(order_id=o.id).order_by(TaxInvoice.id.desc()).first()
    if invoice is None:
        inv_status = "neutral"
        inv_detail = "Not Created"
    elif (invoice.status or "").lower() == "draft":
        inv_status = "warn"
        inv_detail = f"Draft · {invoice.invoice_number}"
    else:
        inv_status = "ok"
        inv_detail = invoice.invoice_number or "Issued"
    pills.append({
        "key": "tax_invoice",
        "label": "Tax Invoice",
        "status": inv_status,
        "detail": inv_detail,
        "action": "tax-invoice",
        "href": f"/bills#tax-invoice-{o.id}",
    })

    attention = sum(1 for p in pills if p["status"] != "ok")
    return jsonify({
        "order_id": o.id,
        "order_number": o.order_number or "",
        "pills": pills,
        "attention_count": attention,
        "ready": attention == 0,
    })


BILL_PACK_DOCUMENTS = (
    ("tax_invoice", "Tax Invoice"),
    ("mb", "MB Bill"),
    ("details", "Details of Measurement"),
    ("mcs", "MCS"),
    ("smb", "SMB"),
    ("abstract", "Abstract"),
    ("certificate", "Certificate"),
    ("declaration", "Supervisor Declaration"),
    ("guarantee", "Guarantee Certificate"),
    ("labour_declaration", "Labour Declaration"),
    ("completion_report", "Completion Report"),
    ("handover_letter", "Handover Letter"),
)


def _bill_pack_tax_buffer(o):
    inv = TaxInvoice.query.filter_by(order_id=o.id).order_by(TaxInvoice.id.desc()).first()
    if inv is not None:
        payload = tax_invoice_stored_payload(inv)
    else:
        payload = tax_invoice_draft_payload(o, {}, invoice_date=date.today(), draft=True)
    return build_tax_invoice_pdf(payload)


def _bill_pack_mb_buffer(o):
    overrides = mb_workspace.load_overrides(Setting, o.id)
    base = mb_bill_payload(o)
    effective = mb_workspace.resolve_header_fields(
        o,
        mb_workspace.apply_overrides(dict(base), overrides),
        {"preview_invoice_number": preview_tax_invoice_number},
    )
    grid = mb_grid.build_grid(effective, {"cell_overrides": overrides.get("cell_overrides") or {}})
    return mb_excel_pdf.build_pdf(grid, paper="yellow")


BILL_PACK_BUILDERS = {
    "tax_invoice": lambda o: _bill_pack_tax_buffer(o),
    "mb": lambda o: _bill_pack_mb_buffer(o),
    "details": lambda o: build_details_of_measurement_pdf(details_of_measurement_payload(o)),
    "mcs": lambda o: build_mcs_pdf(_mcs_effective_payload(o)),
    "smb": lambda o: build_smb_pdf(_smb_effective_payload(o)),
    "abstract": lambda o: build_abstract_pdf(_abstract_effective_payload(o)),
    "certificate": lambda o: build_certificate_pdf(certificate_payload(o)),
    "declaration": lambda o: build_declaration_pdf(declaration_payload(o)),
    "guarantee": lambda o: build_guarantee_pdf(guarantee_payload(o)),
    "labour_declaration": lambda o: build_labour_declaration_pdf(labour_declaration_payload(o)),
    "completion_report": lambda o: build_completion_report_pdf(completion_report_payload(o)),
    "handover_letter": lambda o: build_handover_letter_pdf(handover_letter_payload(o)),
}


@app.post("/api/orders/<int:oid>/bill-pack")
@auth_required
def order_bill_pack(oid):
    o = db.get_or_404(WorkOrder, oid)
    body = request.get_json(silent=True) or {}
    raw_docs = body.get("documents")
    if raw_docs is None:
        selected = [key for key, _label in BILL_PACK_DOCUMENTS]
    else:
        if not isinstance(raw_docs, list):
            return jsonify({"error": "documents must be a list of document keys"}), 400
        known = {key for key, _label in BILL_PACK_DOCUMENTS}
        unknown = [str(k) for k in raw_docs if str(k) not in known]
        if unknown:
            return jsonify({"error": f"Unknown bill pack document(s): {', '.join(unknown)}"}), 400
        wanted = {str(k) for k in raw_docs}
        selected = [key for key, _label in BILL_PACK_DOCUMENTS if key in wanted]
        if not selected:
            return jsonify({"error": "Select at least one document to include in the bill pack"}), 400
    writer = PdfWriter()
    for key, label in BILL_PACK_DOCUMENTS:
        if key not in selected:
            continue
        try:
            buf = BILL_PACK_BUILDERS[key](o)
            if hasattr(buf, "getvalue"):
                data = buf.getvalue()
            elif hasattr(buf, "read"):
                data = buf.read()
            else:
                data = bytes(buf)
            reader = PdfReader(io.BytesIO(data))
            if len(reader.pages) == 0:
                raise ValueError("rendered PDF has no pages")
            for page in reader.pages:
                writer.add_page(page)
        except Exception as exc:  # noqa: BLE001 - surface exact render failure
            app.logger.exception("Bill pack document %s failed", key)
            return jsonify({"error": f"Failed to render {label}: {exc}"}), 422
    out = io.BytesIO()
    writer.write(out)
    out.seek(0)
    safe_number = _safe_filename_part(o.order_number or f"order-{o.id}", f"order-{o.id}")
    return send_file(
        out,
        as_attachment=True,
        download_name=f"{safe_number}_Bill_Pack.pdf",
        mimetype="application/pdf",
    )


def _safe_filename_part(value, fallback="order"):
    text = re.sub(r"[^\w.-]+", "_", str(value or "").strip())
    return (text.strip("._") or fallback)[:80]


def _assignment_work_qty_fields(cost):
    rows = cost.get("labour_allocations") or []
    others = [r for r in rows if (r.get("salary_type") or "daily") == "other"]
    if not rows:
        return "Not recorded", "Not recorded", "Not recorded"
    if not others:
        return "N/A", "N/A", "N/A"
    if len(others) == 1:
        item = others[0]
        qty = item.get("quantity")
        unit = (item.get("unit") or "").strip() or "Not recorded"
        rate = item.get("rate_per_unit")
        qty_value = round(float(qty), 4) if qty not in (None, "") else "Not recorded"
        rate_value = round(float(rate), 2) if rate not in (None, "") else "Not recorded"
        return qty_value, unit, rate_value
    return "Mixed compensation", "Mixed", "Mixed"


def work_order_report_payload(o):
    company = company_meta()
    generated_dt = datetime.now()
    generated = generated_dt.strftime("%d-%m-%Y %H:%M")
    assignments = sorted(o.assignments or [], key=lambda x: (x.work_date or date.min, x.id))
    costs = [assignment_with_costs(a) for a in assignments]
    cost_map = {a.id: c for a, c in zip(assignments, costs)}
    order_cost = order_costs(o)

    order_materials = OrderMaterial.query.filter_by(order_id=o.id).order_by(
        OrderMaterial.table_index, OrderMaterial.row_index, OrderMaterial.id).all()
    desc_rows = [m for m in order_materials if (m.kind or "") == ORDER_MATERIAL_REGISTER_KIND]
    received_map = receipt_progress_map([m.id for m in desc_rows])
    returned_map = return_progress_map([m.id for m in desc_rows])
    desc_items = [apply_receipt_progress(m.to_dict(), received_map, returned_map) for m in desc_rows]

    receipts = MaterialReceipt.query.filter_by(order_id=o.id).order_by(
        MaterialReceipt.receipt_date.asc(), MaterialReceipt.id.asc()).all()
    receipt_lines = []
    for rec in receipts:
        for line in (rec.lines or []):
            receipt_lines.append((rec, line))

    returns = MaterialReturn.query.filter_by(order_id=o.id).order_by(
        MaterialReturn.return_date.asc(), MaterialReturn.id.asc()).all()

    assignment_materials = []
    material_estimated = 0.0
    material_actual = 0.0
    for a in assignments:
        for m in (a.materials or []):
            assignment_materials.append((a, m))
            material_estimated += m.estimated_total
            material_actual += m.actual_total
    material_estimated = round(material_estimated, 2)
    material_actual = round(material_actual, 2)

    expense_seen = set()
    expenses = []
    for e in Expense.query.filter_by(order_id=o.id).order_by(Expense.expense_date.asc(), Expense.id.asc()).all():
        expenses.append(e)
        expense_seen.add(e.id)
    for a in assignments:
        for e in sorted(a.expenses or [], key=lambda x: (x.expense_date or date.min, x.id)):
            if e.id not in expense_seen:
                expenses.append(e)
                expense_seen.add(e.id)

    other_actual_expenses = round(sum((e.actual_amount or 0) for e in expenses if e.category != "Labour"), 2)
    other_estimated = round(sum((a.other_estimated_expenses or 0) for a in assignments), 2)
    labour_actual = order_cost["labour_actual"]
    actual_cost = order_cost["actual_cost"]
    estimated_cost = order_cost["estimated_cost"]
    return_amount = round(sum((r.total_amount or 0) for r in returns), 2)
    receipt_amount = round(sum((line.total_amount or 0) for rec, line in receipt_lines), 2)
    receipt_qty = round(sum((line.quantity or 0) for rec, line in receipt_lines), 4)
    return_qty = round(sum((r.quantity or 0) for r in returns), 4)

    completed_count = order_cost["completed_count"]
    assignment_count = order_cost["assignment_count"]
    in_progress_count = sum(1 for a in assignments if a.status in ("In Progress", "Not Started", "On Hold"))
    completed_dates = [a.completed_at for a in assignments if a.status == "Completed" and a.completed_at]
    actual_completion = max(completed_dates) if o.status == "Completed" and completed_dates else None

    scheme_value = round(o.scheme_value or 0, 2)
    labour_value = round(o.labour_value or 0, 2)
    scheme_remaining = order_cost["scheme_variance"]
    scheme_used_pct = round((actual_cost / scheme_value) * 100) if scheme_value else "N/A"

    order_dict = {
        "order_number": o.order_number,
        "project_name": o.project_name or "",
        "client_name": order_client_name(o),
        "division_name": o.division.name if o.division else "",
        "site_label": org_site_label(o),
        "work_location": o.work_location or "",
        "status": o.status,
        "order_date": o.order_date.isoformat() if o.order_date else None,
        "start_date": o.start_date.isoformat() if o.start_date else None,
        "expected_end_date": o.expected_end_date.isoformat() if o.expected_end_date else None,
        "due_date": o.due_date.isoformat() if o.due_date else None,
        "commencement_date": o.due_date.isoformat() if o.due_date else None,
        "completion_date": o.completion_date.isoformat() if o.completion_date else None,
        "actual_completion_date": actual_completion.isoformat() if actual_completion else None,
    }

    metrics = [
        ["Total Labour Value / Allocated Labour Cost", labour_value, "Work order labour value", "money"],
        ["Total Scheme Value / Approved Scheme Allocation", scheme_value, "Work order scheme value", "money"],
        ["Estimated Assignment Cost", estimated_cost, "Sum of assignment estimated labour, material and other costs", "money"],
        ["Estimated Material Cost", material_estimated, "Sum of assignment material estimated totals", "money"],
        ["Actual Material Cost / Material Consumption Value", material_actual, "Assignment material qty used x actual unit price. Distinct from receipt value.", "money"],
        ["Material Received Value", receipt_amount, "Sum of valid material receipt transactions. Not treated as consumption.", "money"],
        ["Actual Labour Cost", labour_actual, "Assignment labour cost using daily / monthly / Other qty x rate rules", "money"],
        ["Other Actual Expenses", other_actual_expenses, "Non-labour expenses linked to this work order or its assignments", "money"],
        ["Returned Material Value", return_amount, "Shown for reconciliation only. Not added again to actual cost.", "money"],
        ["Total Actual Cost", actual_cost, "Actual labour + material consumption + other expenses from assignments", "money"],
        ["Scheme Budget Remaining", scheme_remaining, "Scheme value minus total actual cost charged against the scheme", "money"],
        ["Work Completion Percentage", order_cost["progress"], "Completed assignments / total assignments", "percent"],
        ["Total Assignments", assignment_count, "All assignments linked to this work order", "int"],
        ["Completed Assignments", completed_count, "", "int"],
        ["Pending / In-progress Assignments", in_progress_count, "Not Started, In Progress and On Hold", "int"],
        ["Total Ordered Material Lines", len(desc_items), "Description of Material rows only", "int"],
        ["Total Material Receipt Transactions", len(receipts), "Receipt notes (SIN). Lines are listed separately.", "int"],
        ["Total Returned Material Lines", len(returns), "Valid return rows for this work order", "int"],
    ]

    order_fields = [
        ("Work Order Number", o.order_number),
        ("Work Order Title", o.project_name or "Not recorded"),
        ("Client / Department", order_client_name(o) or "Not recorded"),
        ("Vendor Code", order_vendor_code(o) or "Not recorded"),
        ("Division", o.division.name if o.division else "Not recorded"),
        ("Supply / Substation", org_site_label(o)),
        ("Work Location", o.work_location or "Not recorded"),
        ("Order Date", o.order_date),
        ("Date of Commencement", o.due_date or "Not recorded"),
        ("Date of Completion", o.completion_date or "Not recorded"),
        ("Start Date", o.start_date or "Not recorded"),
        ("Expected Completion Date", o.expected_end_date or "Not recorded"),
        ("Actual Completion Date", actual_completion or "Not recorded"),
        ("Work Order Status", o.status),
        ("Labour Value", labour_value),
        ("GST Rate %", order_gst_percent(o)),
        ("Supervision Charges %", o.supervision_charges_percent or 0),
        ("Cess %", o.cess_percent or 0),
        ("Scheme Value", scheme_value),
        ("Work Description", o.description or "Not recorded"),
        ("Additional notes", o.remarks or "Not recorded"),
        ("Contractor", o.contractor_name or "Not recorded"),
        ("Plant", o.plant or "Not recorded"),
        ("Store", o.store_name or "Not recorded"),
        ("PO Number", o.po_number or "Not recorded"),
        ("PO Date", o.po_date or "Not recorded"),
        ("Memo Number", o.memo_number or "Not recorded"),
        ("E Office Number", o.wbs_number or "Not recorded"),
        ("Network", o.network_number or "Not recorded"),
        ("Reservation", o.reservation_number or "Not recorded"),
        ("Project Id and Order Number", o.project_id or "Not recorded"),
        ("Req No", o.req_no or "Not recorded"),
        ("Reference", o.reference_number or "Not recorded"),
        ("Document Total", round(o.document_total or 0, 2) if o.document_total else "Not recorded"),
        ("Created", o.created_at.strftime("%d-%m-%Y %H:%M") if o.created_at else "Not recorded"),
        ("Last Updated", o.updated_at.strftime("%d-%m-%Y %H:%M") if o.updated_at else "Not recorded"),
    ]
    order_money_fields = ["Labour Value", "Scheme Value"]
    if o.document_total:
        order_money_fields.append("Document Total")

    material_rows = []
    for idx, item in enumerate(desc_items, start=1):
        material_rows.append([
            item.get("serial_no") or idx,
            item.get("material_code") or "",
            item.get("material_description") or item.get("description") or "",
            item.get("unit") or "",
            round(float(item["unit_rate"]), 2) if item.get("unit_rate") not in (None, "") else "Not recorded",
            round(float(ordered_qty(item)), 4),
            round(float(item["total_quantity"]), 4) if item.get("total_quantity") not in (None, "") else round(float(ordered_qty(item)), 4),
            round(float(item["total_amount"]), 2) if item.get("total_amount") not in (None, "") else 0,
            round(float(approved_qty(item)), 4),
            round(float(item.get("received_quantity") or 0), 4),
            round(float(item.get("consumption") or 0), 4),
            round(float(item.get("returned_quantity") or 0), 4),
            round(max(0.0, float(item.get("available_return_quantity") or 0)), 4),
            ", ".join(item.get("asset_ids") or []) or "—",
            item.get("receipt_status") or "",
        ])

    receipt_rows = []
    for idx, (rec, line) in enumerate(receipt_lines, start=1):
        remarks = " · ".join(x for x in [(line.remarks or "").strip(), (rec.remarks or "").strip()] if x)
        receipt_rows.append([
            idx,
            rec.receipt_number or "",
            rec.receipt_date,
            o.order_number,
            line.material_code or "",
            line.description or "",
            line.unit or "",
            round(float(line.unit_rate), 2) if line.unit_rate not in (None, "") else "Not recorded",
            round(float(line.quantity or 0), 4),
            round(float(line.total_amount or 0), 2),
            rec.recorded_by or "Not recorded",
            remarks or "",
        ])

    return_rows = []
    for idx, row in enumerate(returns, start=1):
        return_rows.append([
            idx,
            row.return_number or row.serial_no or f"RET-{row.id}",
            row.return_date,
            o.order_number,
            row.material_code or "",
            row.description or "",
            row.unit or "",
            round(float(row.unit_rate), 2) if row.unit_rate not in (None, "") else "Not recorded",
            round(float(row.quantity or 0), 4),
            round(float(row.total_amount or 0), 2),
            row.remarks or "",
            row.recorded_by or "Not recorded",
            "Returned from work order — not posted to usable stock",
            return_type_label(row),
            row.return_category or "",
            row.material_condition or "",
        ])

    assignment_rows = []
    for idx, a in enumerate(assignments, start=1):
        cost = cost_map[a.id]
        names = ", ".join((l.full_name or "").strip() for l in (a.labourers or []) if (l.full_name or "").strip())
        qty, unit, rate = _assignment_work_qty_fields(cost)
        labour_actual_value = cost.get("labour_actual")
        assignment_rows.append([
            idx,
            a.assignment_code or "",
            a.work_date,
            a.project_description or "",
            a.division.name if a.division else (o.division.name if o.division else ""),
            names or "Not recorded",
            len(a.labourers or []),
            qty,
            unit,
            rate,
            round(float(a.estimated_labour_cost or 0), 2),
            round(float(labour_actual_value or 0), 2) if labour_actual_value not in (None, "") else "Not recorded",
            cost.get("payment_status") or "Unpaid",
            a.status or "",
            a.remarks or "",
        ])

    assignment_material_rows = []
    issued_statuses = ("Issued", "Partially Used", "Completed")
    for idx, (a, m) in enumerate(assignment_materials, start=1):
        used = round(float(m.qty_used or 0), 4)
        allocated = round(float(m.qty_required or 0), 4)
        issued = used if (m.status or "") in issued_statuses else 0
        rate = m.actual_unit_price if (m.actual_unit_price or 0) else m.estimated_unit_price
        assignment_material_rows.append([
            idx,
            a.assignment_code or "",
            a.work_date,
            m.material_code or "",
            m.name or "",
            m.unit or "",
            allocated,
            issued,
            used,
            "Not tracked",
            used,
            round(float(rate), 2) if rate not in (None, "") else "Not recorded",
            round(float(m.actual_total or 0), 2),
            m.remarks or "",
        ])

    expense_rows = []
    for idx, e in enumerate(expenses, start=1):
        paid = round(float(e.paid_amount or 0), 2)
        actual = round(float(e.actual_amount or 0), 2)
        if paid <= 0:
            pay_status = "Unpaid"
        elif actual > 0 and paid + 0.009 >= actual:
            pay_status = "Paid"
        else:
            pay_status = "Partially Paid"
        expense_rows.append([
            idx,
            e.expense_date,
            e.assignment.assignment_code if e.assignment else f"EXP-{e.id}",
            e.category or "",
            e.description or "",
            actual,
            f"{e.payment_method or 'Cash'} / {pay_status}",
            "Not recorded",
            e.notes or "",
        ])

    consumption_by_code = {}
    for a, m in assignment_materials:
        key = (m.material_code or "").strip().upper() or (m.name or "").strip().upper()
        bucket = consumption_by_code.setdefault(key, {"qty": 0.0, "amount": 0.0})
        bucket["qty"] += m.qty_used or 0
        bucket["amount"] += m.actual_total or 0

    recon_rows = []
    for item in desc_items:
        code = item.get("material_code") or ""
        key = code.strip().upper() or (item.get("material_description") or item.get("description") or "").strip().upper()
        consumed = consumption_by_code.get(key) or {}
        recon_rows.append([
            code,
            item.get("material_description") or item.get("description") or "",
            round(float(ordered_qty(item)), 4),
            round(float(item.get("received_quantity") or 0), 4),
            round(max(0.0, float(item.get("remaining_quantity") or 0)), 4),
            round(float(item.get("returned_quantity") or 0), 4),
            round(max(0.0, float(item.get("net_retained_quantity") or 0)), 4),
            round(float(consumed.get("qty") or 0), 4) if consumed else "Not tracked",
            round(float(item.get("received_amount") or 0), 2),
            round(float(consumed.get("amount") or 0), 2) if consumed else 0,
        ])

    notes = [
        "Figures are based on records saved in the contractor portal as of the report generation time.",
        "Estimated costs and actual costs are shown separately.",
        "Material receipt value is not treated as material consumption. Returned material is listed for reconciliation and is not added again as a cost.",
        "Labour costs follow existing assignment and payroll rules: daily wage uses attendance, monthly salary is not attendance-priced on the assignment, and Other uses quantity x rate.",
        "Assignment Required materials are not Description of Material lines. This workbook is limited to the opened work order.",
    ]

    return {
        "company": company,
        "order": order_dict,
        "generated": generated,
        "notes": notes,
        "summary": {"metrics": metrics},
        "order_fields": order_fields,
        "order_money_fields": order_money_fields,
        "materials": material_rows,
        "receipts": receipt_rows,
        "returns": return_rows,
        "assignments": assignment_rows,
        "assignment_materials": assignment_material_rows,
        "expenses": expense_rows,
        "finance": {
            "budget": [
                ("Labour Value", labour_value),
                ("Scheme Value", scheme_value),
                ("Document Total", round(o.document_total or 0, 2) if o.document_total else "Not recorded"),
                ("Legacy Contract Value", round(o.contract_value or 0, 2) if o.contract_value else "Not recorded"),
            ],
            "estimated": [
                ("Estimated Assignment Cost", estimated_cost),
                ("Estimated Material Cost", material_estimated),
                ("Other Estimated Cost", other_estimated),
                ("Total Estimated Cost", estimated_cost),
            ],
            "actual": [
                ("Actual Labour Cost", labour_actual),
                ("Actual Material Consumption Cost", material_actual),
                ("Other Actual Expenses", other_actual_expenses),
                ("Total Actual Cost", actual_cost),
            ],
            "utilisation": [
                ("Scheme Value", scheme_value),
                ("Actual Cost Charged Against Scheme", actual_cost),
                ("Scheme Budget Remaining", scheme_remaining),
                ("Budget Utilisation Percentage", f"{scheme_used_pct}%" if isinstance(scheme_used_pct, (int, float)) else "N/A"),
            ],
            "reconciliation": recon_rows,
        },
        "filename": f"{_safe_filename_part(o.order_number, f'order-{o.id}')}_Work_Order_Report_{generated_dt.strftime('%Y-%m-%d')}.xlsx",
    }


@app.get("/api/orders/<int:oid>/export")
@auth_required
def export_work_order_report(oid):
    o = db.get_or_404(WorkOrder, oid)
    payload = work_order_report_payload(o)
    buf = build_work_order_workbook(payload)
    return send_file(
        buf,
        as_attachment=True,
        download_name=payload["filename"],
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.get("/api/orders/export")
@auth_required
def export_orders_register():
    args = request.args
    fmt = (args.get("format") or "excel").strip().lower()
    requested = [c.strip() for c in (args.get("columns") or "").split(",") if c.strip()]
    keys = [k for k in ORDER_REGISTER_KEYS if k in requested] if requested else list(ORDER_REGISTER_KEYS)
    if not keys:
        keys = list(ORDER_REGISTER_KEYS)
    label_by_key = dict(ORDER_REGISTER_COLUMNS)
    orders = filter_orders_query(args).order_by(
        db.case((WorkOrder.order_date.is_(None), 1), else_=0),
        WorkOrder.order_date.desc(),
        WorkOrder.id.desc(),
    ).all()
    headers = [label_by_key[k] for k in keys]
    rows = []
    for idx, o in enumerate(orders, start=1):
        values = order_register_values(o, seq=idx)
        rows.append([values.get(k, "") for k in keys])
    meta = {
        "from": args.get("from") or "",
        "to": args.get("to") or "",
        **company_meta(),
    }
    title = "Work Orders Register"
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    if fmt == "csv":
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(headers)
        for row in rows:
            writer.writerow(["" if v is None else v for v in row])
        buf = io.BytesIO(out.getvalue().encode("utf-8-sig"))
        mime = "text/csv"
        filename = f"Work_Orders_Register_{stamp}.csv"
    else:
        buf = build_excel_report(title, headers, rows, meta)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = f"Work_Orders_Register_{stamp}.xlsx"
    return send_file(buf, as_attachment=True, download_name=filename, mimetype=mime)


def _mcs_issued_qty(receipt, material):
    total = 0.0
    matched = False
    code = _normalize_code(material.material_code)
    for line in (receipt.lines or []):
        if line.order_material_id and line.order_material_id == material.id:
            total += float(line.quantity or 0)
            matched = True
        elif not line.order_material_id and code and _normalize_code(line.material_code) == code:
            total += float(line.quantity or 0)
            matched = True
    return round(total, 4) if matched else 0.0


def _mcs_clean_text(value):
    return " ".join(str(value or "").split())


def _mcs_norm_desc(value):
    text = str(value or "").replace("\u00d7", "x").replace("\u2715", "x")
    return re.sub(r"\s+", " ", text).strip().lower()


def mcs_statement_payload(o):
    generated_dt = datetime.now()
    materials = OrderMaterial.query.filter_by(
        order_id=o.id, kind=ORDER_MATERIAL_REGISTER_KIND
    ).order_by(OrderMaterial.table_index, OrderMaterial.row_index, OrderMaterial.id).all()
    material_ids = [m.id for m in materials if m.id]
    receipts = MaterialReceipt.query.filter_by(order_id=o.id).order_by(
        MaterialReceipt.receipt_date.asc(), MaterialReceipt.id.asc()
    ).all()
    returns = MaterialReturn.query.filter_by(order_id=o.id).order_by(
        MaterialReturn.return_date.asc(), MaterialReturn.id.asc()
    ).all()
    received_map = receipt_progress_map(material_ids)
    returned_map = return_progress_map(material_ids)

    sins = [{
        "id": rec.id,
        "number": rec.receipt_number or "",
        "date": rec.receipt_date,
    } for rec in receipts]

    rows = []
    for idx, material in enumerate(materials, start=1):
        sin_quantities = [_mcs_issued_qty(rec, material) for rec in receipts]
        issued_total = round(sum(sin_quantities), 4)
        if issued_total <= 0:
            issued_total = round(float((received_map.get(material.id) or {}).get("qty") or 0), 4)
        returned_qty = round(float((returned_map.get(material.id) or {}).get("qty") or 0), 4)
        consumed_qty = round(max(0.0, float(material.consumption or 0)), 4)
        balance_qty = round(max(0.0, issued_total - consumed_qty), 4)
        rows.append({
            "id": material.id,
            "sl_no": idx,
            "description": _mcs_clean_text(material.material_description or material.description),
            "unit": _mcs_clean_text(material.unit),
            "eo_qty": round(approved_qty(material), 4),
            "sin_quantities": sin_quantities,
            "total": issued_total,
            "consumption": consumed_qty,
            "returned": returned_qty,
            "balance": balance_qty,
            "asset_ids": [a.asset_id for a in (material.assets or []) if a.active],
        })

    # Table B lists every store return recorded against this order (both
    # original order materials and other / scrap returns) with one column per
    # unique Store Return Note.
    note_list = []
    note_keys = []
    for r in returns:
        number = (r.return_number or "").strip()
        key = number if number else f"__date_{r.return_date}"
        if key not in note_keys:
            note_keys.append(key)
            note_list.append((number, r.return_date))
    notes = [{
        "id": i,
        "number": num or "",
        "date": dt,
    } for i, (num, dt) in enumerate(note_list)]
    note_index = {key: i for i, key in enumerate(note_keys)}

    id_map = {m.id: m for m in materials}
    code_map = {}
    desc_map = {}
    for m in materials:
        code_key = _normalize_code(m.material_code)
        if code_key and code_key not in code_map:
            code_map[code_key] = m
        desc_key = _mcs_norm_desc(m.material_description or m.description)
        if desc_key and desc_key not in desc_map:
            desc_map[desc_key] = m

    def _match_order_material(return_row):
        if _row_return_type(return_row) != "original":
            return None
        if return_row.order_material_id and return_row.order_material_id in id_map:
            return id_map[return_row.order_material_id]
        code_key = _normalize_code(return_row.material_code)
        if code_key and code_key in code_map:
            return code_map[code_key]
        desc_key = _mcs_norm_desc(return_row.description)
        if desc_key and desc_key in desc_map:
            return desc_map[desc_key]
        return None

    def _mcs_po_qty(material):
        qty = round(approved_qty(material), 4)
        if qty <= 0:
            qty = round(float(material.quantity or 0), 4)
        return qty

    b_rows_map = {}
    b_row_meta = {}
    for r in returns:
        material = _match_order_material(r)
        if material is not None:
            code = (material.material_code or "").strip()
            desc = _mcs_clean_text(material.material_description or material.description)
            unit = _mcs_clean_text(material.unit)
        else:
            code = (r.material_code or "").strip()
            desc = _mcs_clean_text(r.description or r.material_code)
            unit = _mcs_clean_text(r.unit)
        key = f"{code}|{desc}|{unit}"
        row = b_rows_map.get(key)
        if row is None:
            eo_qty = _mcs_po_qty(material) if material is not None else None
            row = {
                "key": key,
                "description": desc,
                "unit": unit,
                "eo_qty": eo_qty,
                "na": material is None,
                "quantities": [0.0] * len(notes),
                "returned": 0.0,
                "balance": 0.0,
                "code": code,
                "order_material_id": material.id if material is not None else None,
                "return_type_label": "Original Order" if material is not None else "Scrap / Other",
            }
            b_rows_map[key] = row
            b_row_meta[key] = material
        qty = round(float(r.quantity if r.quantity is not None else (r.total_quantity or 0)), 4)
        number = (r.return_number or "").strip()
        ni = note_index[number if number else f"__date_{r.return_date}"]
        row["quantities"][ni] = round(row["quantities"][ni] + qty, 4)

    b_rows = list(b_rows_map.values())
    for row in b_rows:
        material = b_row_meta.get(row["key"])
        returned_total = round(sum(row["quantities"]), 4)
        row["returned"] = returned_total
        if material is not None:
            po_qty = float(row.get("eo_qty") or 0)
            consumed = round(max(0.0, float(material.consumption or 0)), 4)
            available = round(po_qty - consumed, 4)
            balance = round(max(0.0, available - returned_total), 4)
            if abs(balance) < 1e-9:
                balance = 0.0
            row["balance"] = balance
        else:
            row["balance"] = 0.0
    for idx, row in enumerate(b_rows, start=1):
        row["sl_no"] = idx

    party = _mcs_clean_text(o.contractor_name or o.client_name)
    project_id = _mcs_clean_text(o.project_id)
    subject = _mcs_clean_text(o.description or o.project_name)
    safe_number = (o.order_number or f"order-{o.id}").replace("/", "-").replace("\\", "-")
    return {
        "party": party,
        "memo_number": _mcs_clean_text(o.memo_number),
        "memo_date": mcs_workspace.dot_date(o.memo_date),
        "po_number": _mcs_clean_text(o.po_number),
        "po_date": mcs_workspace.dot_date(o.po_date),
        "order_date": mcs_workspace.dot_date(o.order_date or o.po_date or o.memo_date),
        "project_id": project_id,
        "order_number": o.order_number or "",
        "computer_no": _mcs_clean_text(o.serial_number),
        "req_no": _mcs_clean_text(o.req_no),
        "rev_no": _mcs_clean_text(o.reservation_number),
        "reservation_number": o.reservation_number or "",
        "network_number": o.network_number or "",
        "subject": subject,
        "dated": generated_dt.date(),
        "sins": sins,
        "rows": rows,
        "table_b": {"notes": notes, "rows": b_rows},
        "certified": (
            "No other materials received by us from any store of DCL except shown in this MCS. "
            "All the materials regulised against this order and shown MCS.\n"
            "If subsiquently found irregularity of the same may be deducted from any bill laying in W.B.S.E.D.C.L."
        ),
        "generated": generated_dt,
        "filename": f"MCS_{_safe_filename_part(safe_number, f'order-{o.id}')}.pdf",
    }


MCS_WORKSPACE_FIELDS = [
    ("memo_number", "Memo No.", "Work order memo number", False),
    ("memo_date", "Dated", "Work order memo date", False),
    ("po_number", "PO No.", "Work order PO number", False),
    ("po_date", "PO Dated", "Work order PO date", False),
    ("project_id", "Project ID", "Work order project ID", False),
    ("order_number", "Order No.", "Work order number", False),
    ("computer_no", "Computer No.", "Order serial / computer number", False),
    ("req_no", "Req No.", "Order requisition number", False),
    ("rev_no", "REV No.", "Order revision / reservation number", False),
    ("subject", "Subject (SUB)", "Work order description", True),
]


def _mcs_workspace_context(o):
    base = mcs_statement_payload(o)
    overrides = mcs_workspace.load_overrides(Setting, o.id)
    effective = mcs_workspace.apply_overrides(base, overrides)
    return base, effective, overrides


def _mcs_workspace_response(o):
    base, effective, overrides = _mcs_workspace_context(o)
    saved_fields = overrides.get("fields") or {}
    fields = []
    for key, label, source, multiline in MCS_WORKSPACE_FIELDS:
        auto_value = base.get(key) or ""
        value = effective.get(key) or ""
        edited = key in saved_fields and str(saved_fields.get(key) or "") != str(auto_value)
        fields.append({
            "key": key,
            "label": label,
            "source": source,
            "multiline": multiline,
            "value": value,
            "auto_value": auto_value,
            "edited": edited,
            "blank": not str(value).strip(),
        })
    auto_filled = sum(1 for f in fields if str(f["auto_value"]).strip())
    blank_keys = [f["key"] for f in fields if f["blank"] and f["key"] in ("memo_number", "po_number", "computer_no", "req_no")]
    rows_a = [dict(r) for r in (effective.get("rows") or [])]
    table_b = effective.get("table_b") or {}
    rows_b = [dict(r) for r in (table_b.get("rows") or [])]
    notes_b = [dict(n) for n in (table_b.get("notes") or [])]
    auto_rows = {str(r.get("id")): r for r in (base.get("rows") or [])}
    saved_rows = overrides.get("rows") or {}
    saved_b = overrides.get("b_rows") or {}
    for row in rows_a:
        auto = auto_rows.get(str(row.get("id"))) or {}
        row["edited"] = str(row.get("id")) in saved_rows
        row["auto"] = auto
    for row in rows_b:
        row["edited"] = str(row.get("key")) in saved_b
    return {
        "order": {"id": o.id, "order_number": o.order_number or f"order-{o.id}"},
        "fields": fields,
        "rows_a": rows_a,
        "sin_headers": [{
            "id": s.get("id"),
            "number": s.get("number") or "",
            "date": mcs_workspace.dot_date(s.get("date"), two_digit=True),
        } for s in (effective.get("sins") or [])],
        "notes_b": [{
            "id": n.get("id"),
            "number": n.get("number") or "",
            "date": mcs_workspace.dot_date(n.get("date"), two_digit=True),
        } for n in notes_b],
        "rows_b": rows_b,
        "stats": {
            "auto_filled": auto_filled,
            "blank_to_review": len(blank_keys),
            "blank_keys": blank_keys,
            "row_count": len(rows_a),
            "return_count": len(rows_b),
        },
        "saved": bool(overrides.get("fields") or overrides.get("rows") or overrides.get("b_rows")),
        "download": {
            "pdf": f"/api/orders/{o.id}/download-mcs",
        },
    }


@app.get("/api/orders/<int:oid>/mcs-bill")
@auth_required
def get_mcs_bill_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    return jsonify(_mcs_workspace_response(o))


@app.put("/api/orders/<int:oid>/mcs-bill")
@auth_required
def put_mcs_bill_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    body = request.get_json(silent=True) or {}
    base = mcs_statement_payload(o)
    existing = mcs_workspace.load_overrides(Setting, o.id)
    overrides = mcs_workspace.build_overrides_from_body(body, base, existing)
    mcs_workspace.save_overrides(db.session, Setting, o.id, overrides)
    audit("order", o.id, "mcs-bill-save",
          f"{len(overrides.get('fields') or {})} field(s), {len(overrides.get('rows') or {})} row(s)")
    db.session.commit()
    return jsonify(_mcs_workspace_response(o))


@app.delete("/api/orders/<int:oid>/mcs-bill")
@auth_required
def delete_mcs_bill_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    key = f"{mcs_workspace.SETTING_PREFIX}{o.id}"
    row = Setting.query.filter_by(key=key).first()
    if row is not None:
        row.value = "{}"
    audit("order", o.id, "mcs-bill-reset", "")
    db.session.commit()
    return jsonify(_mcs_workspace_response(o))


def _mcs_effective_payload(o, overrides=None):
    base = mcs_statement_payload(o)
    if overrides is None:
        overrides = mcs_workspace.load_overrides(Setting, o.id)
    return mcs_workspace.apply_overrides(base, overrides)


@app.get("/api/orders/<int:oid>/download-mcs")
@auth_required
def download_mcs(oid):
    o = db.get_or_404(WorkOrder, oid)
    payload = _mcs_effective_payload(o)
    buf = build_mcs_pdf(payload)
    return send_file(
        buf,
        as_attachment=True,
        download_name=payload["filename"],
        mimetype="application/pdf",
    )


def _mb_billable_qty(row):
    if row.approved_quantity not in (None, ""):
        try:
            return float(row.approved_quantity)
        except (TypeError, ValueError):
            pass
    if row.quantity not in (None, ""):
        try:
            return float(row.quantity)
        except (TypeError, ValueError):
            pass
    return None


def _mb_item_rate(row, qty, amount):
    rate = derive_unit_rate(row.unit_rate, qty, amount)
    if rate is None:
        return None
    return round(float(rate), 2)


def _mb_item_amount(qty, rate, row):
    if qty not in (None, "") and rate not in (None, ""):
        try:
            return round(float(qty) * float(rate), 2)
        except (TypeError, ValueError):
            pass
    stored = line_amount_value(row)
    if stored is None:
        return None
    return round(float(stored), 2)


def _mb_line_gst(row):
    cgst = sgst = igst = 0.0
    seen = False
    for attr, bucket in (("cgst", "cgst"), ("sgst", "sgst"), ("igst", "igst")):
        value = getattr(row, attr, None)
        if value in (None, ""):
            continue
        try:
            amount = float(value)
        except (TypeError, ValueError):
            continue
        seen = True
        if bucket == "cgst":
            cgst += amount
        elif bucket == "sgst":
            sgst += amount
        else:
            igst += amount
    return seen, round(cgst, 2), round(sgst, 2), round(igst, 2)


def mb_bill_payload(o):
    generated_dt = datetime.now()
    rows = OrderMaterial.query.filter_by(order_id=o.id).filter(
        OrderMaterial.kind != ORDER_MATERIAL_REGISTER_KIND
    ).order_by(OrderMaterial.table_index, OrderMaterial.row_index, OrderMaterial.id).all()
    items = []
    work_total = 0.0
    line_cgst = line_sgst = line_igst = 0.0
    line_gst_seen = False
    for idx, row in enumerate(rows, start=1):
        qty = _mb_billable_qty(row)
        stored_amount = line_amount_value(row)
        rate = _mb_item_rate(row, qty, stored_amount)
        amount = _mb_item_amount(qty, rate, row)
        if amount is not None:
            work_total = round(work_total + amount, 2)
        seen, cgst, sgst, igst = _mb_line_gst(row)
        if seen:
            line_gst_seen = True
            line_cgst = round(line_cgst + cgst, 2)
            line_sgst = round(line_sgst + sgst, 2)
            line_igst = round(line_igst + igst, 2)
        sl = str(row.serial_no or "").strip() or str(idx)
        desc = (row.description or row.material_description or "").strip()
        items.append({
            "sl_no": sl,
            "gl_code": (row.material_code or "").strip(),
            "unit": (row.unit or "").strip(),
            "quantity": None if qty is None else round(qty, 4),
            "description": desc,
            "rate": rate,
            "amount": amount,
            "since_previous": None,
            "remarks": (row.remarks or "").strip(),
        })
    work_total = round(work_total, 2)
    if line_gst_seen:
        cgst_percent = None
        sgst_percent = None
        cgst_amount = line_cgst if line_cgst else None
        sgst_amount = line_sgst if line_sgst else None
        extra_tax = round(line_cgst + line_sgst + line_igst, 2)
    else:
        stored_tax = o.tax_amount
        if stored_tax not in (None, "") and float(stored_tax or 0) != 0:
            extra_tax = round(float(stored_tax), 2)
        else:
            extra_tax = round(work_total * GST_RATE, 2) if work_total else 0.0
        cgst_percent = round(GST_RATE * 50, 4)
        sgst_percent = round(GST_RATE * 50, 4)
        cgst_amount = round(extra_tax / 2.0, 2)
        sgst_amount = round(extra_tax - cgst_amount, 2)
        if extra_tax == 0:
            cgst_percent = sgst_percent = None
            cgst_amount = sgst_amount = None
    bill_total = round(work_total + (extra_tax or 0), 2)
    division_name = o.division.name if o.division else ""
    sub_division = ""
    agreement = (o.memo_number or o.reference_number or "").strip()
    if o.memo_number and o.reference_number and o.memo_number.strip() != o.reference_number.strip():
        agreement = f"{o.memo_number.strip()}  {o.reference_number.strip()}"
    latest_invoice = TaxInvoice.query.filter_by(order_id=o.id).order_by(
        TaxInvoice.invoice_date.desc(), TaxInvoice.id.desc()
    ).first()
    if latest_invoice is not None and (latest_invoice.status or "").strip().lower() == "draft":
        latest_invoice = None
    invoice_no = latest_invoice.invoice_number if latest_invoice else "DRAFT"
    invoice_date = latest_invoice.invoice_date.strftime("%d-%m-%Y") if latest_invoice else ""
    invoice_subject = (latest_invoice.subject or "").strip() if latest_invoice else ""
    name_of_work = invoice_subject or _invoice_default_subject(o)
    safe_number = (o.order_number or f"order-{o.id}").replace("/", "-").replace("\\", "-")
    return {
        "invoice_no": invoice_no,
        "invoice_date": invoice_date,
        "po_number": o.po_number or "",
        "vendor_code": order_vendor_code(o),
        "division": division_name,
        "sub_division": sub_division,
        "voucher_no": "",
        "voucher_date": "",
        "contractor_name": (o.contractor_name or "").strip(),
        "name_of_work": name_of_work,
        "purpose_of_supply": "",
        "bill_serial": (o.serial_number or "").strip(),
        "last_bill_ref": "",
        "agreement_ref": agreement,
        "commencement_date": o.due_date.strftime("%d-%m-%Y") if o.due_date else "",
        "completion_date": o.completion_date.strftime("%d-%m-%Y") if o.completion_date else "",
        "items": items,
        "work_total": work_total,
        "cgst_percent": cgst_percent,
        "sgst_percent": sgst_percent,
        "cgst_amount": cgst_amount,
        "sgst_amount": sgst_amount,
        "bill_total": bill_total,
        "amount_in_words": amount_in_words_inr(bill_total),
        "previous_bill_amount": None,
        "net_since_previous": None,
        "net_since_words": "",
        "withheld_previous": None,
        "withheld_current": None,
        "upto_date_payment": None,
        "payments_already_made": None,
        "net_payable": None,
        "net_payable_words": "",
        "remarks": (o.remarks or "").strip(),
        "generated": generated_dt,
        "filename": f"MB_Bill_{_safe_filename_part(safe_number, f'order-{o.id}')}.pdf",
    }


MB_WORKSPACE_FIELDS = [
    ("invoice_no", "Invoice No.", "Issued tax invoice / DRAFT", False),
    ("invoice_date", "Bill Date", "Bill date", False),
    ("po_number", "PO No.", "Work order PO number", False),
    ("vendor_code", "Vendor Code", "Client vendor code", False),
    ("division", "Division", "Work order division", False),
    ("sub_division", "Sub-Division", "Supply / site unit", False),
    ("contractor_name", "Contractor / Supplier", "Work order contractor", True),
    ("name_of_work", "Name of Work", "Order subject / description", True),
    ("bill_serial", "Serial No. of this Bill", "Order serial number", False),
    ("memo_line", "Memo / Agreement Reference", "Memo number and date", True),
    ("commencement_date", "Date of Commencement", "Order commencement date", False),
    ("completion_date", "Date of Completion", "Order completion date", False),
    ("voucher_no", "Cash Book Voucher No.", "Manual entry", False),
    ("voucher_date", "Voucher Date", "Manual entry", False),
    ("purpose_of_supply", "Purpose of Supply", "Manual entry", True),
    ("remarks", "Remarks (Section IV)", "Manual entry / order remarks", True),
]


def _mb_workspace_context(o):
    base = mb_bill_payload(o)
    overrides = mb_workspace.load_overrides(Setting, o.id)
    helpers = {"preview_invoice_number": preview_tax_invoice_number}
    auto = mb_workspace.resolve_header_fields(o, mb_workspace.recompute(dict(base)), helpers)
    effective = mb_workspace.apply_overrides(dict(base), overrides)
    effective = mb_workspace.resolve_header_fields(o, effective, helpers)
    overrides = mb_workspace.normalize_overrides(overrides, auto)
    cell_overrides = overrides.get("cell_overrides") or {}
    grid = mb_grid.build_grid(effective, {"cell_overrides": cell_overrides})
    if isinstance(cell_overrides, dict):
        # The remarks row can move when extra item rows are inserted, so apply
        # saved cell edits keyed by an explicit cell coordinate last.
        for key, value in cell_overrides.items():
            try:
                r_s, c_s = str(key).split(",")
                rr, cc = int(r_s), int(c_s)
            except (TypeError, ValueError):
                continue
            if 1 <= rr <= len(grid["rows"]) and 1 <= cc <= mb_grid.GRID_COLS:
                mb_grid._set_cell(grid, rr, cc, value)
    return base, auto, effective, overrides, grid


def _mb_grid_json(grid):
    out = dict(grid)
    images = []
    for img in grid.get("images") or []:
        item = {k: v for k, v in img.items() if k != "data"}
        data = img.get("data") or b""
        if isinstance(data, (bytes, bytearray)):
            item["data"] = base64.b64encode(bytes(data)).decode("ascii")
        else:
            item["data"] = str(data)
        images.append(item)
    out["images"] = images
    return out


def _mb_workspace_response(o):
    base, auto, effective, overrides, grid = _mb_workspace_context(o)
    saved_fields = (overrides.get("fields") or {})
    fields = []
    for key, label, source, multiline in MB_WORKSPACE_FIELDS:
        auto_value = auto.get(key) or ""
        value = effective.get(key) or ""
        edited = key in saved_fields and str(saved_fields.get(key) or "") != str(auto_value)
        fields.append({
            "key": key,
            "label": label,
            "source": source,
            "multiline": multiline,
            "value": value,
            "auto_value": auto_value,
            "edited": edited,
            "blank": not str(value).strip(),
        })
    auto_filled = sum(1 for f in fields if str(f["auto_value"]).strip() and not str(f["auto_value"]).strip() == "0")
    blank_keys = [f["key"] for f in fields if f["blank"] and f["key"] in
                  ("sub_division", "bill_serial", "voucher_no", "voucher_date", "purpose_of_supply", "invoice_no", "invoice_date")]
    saved_items = overrides.get("items")
    items = [dict(it) for it in (effective.get("items") or [])]
    item_edited = bool(saved_items)
    remarks_row_no = mb_grid._remarks_row(grid)
    positions = {k: [int(x) for x in v[0].split(",")] for k, v in mb_grid.HEADER_FIELDS.items()}
    positions.update({
        "memo_line": [19, 10],
        "voucher_no": [10, 9],
        "voucher_date": [10, 19],
        "purpose_of_supply": [15, 9],
        "remarks": [remarks_row_no, 1],
    })
    return {
        "order": {"id": o.id, "order_number": o.order_number or f"order-{o.id}"},
        "positions": positions,
        "fields": fields,
        "items": items,
        "auto_items": base.get("items") or [],
        "item_edited": item_edited,
        "gst": {
            "cgst_percent": effective.get("cgst_percent"),
            "sgst_percent": effective.get("sgst_percent"),
            "igst_percent": effective.get("igst_percent") or 0,
        },
        "totals": {
            "work_total": effective.get("work_total"),
            "cgst_amount": effective.get("cgst_amount"),
            "sgst_amount": effective.get("sgst_amount"),
            "igst_amount": effective.get("igst_amount"),
            "bill_total": effective.get("bill_total"),
            "amount_in_words": effective.get("amount_in_words"),
        },
        "stats": {
            "auto_filled": auto_filled,
            "blank_to_review": len(blank_keys),
            "blank_keys": blank_keys,
            "item_count": len(items),
        },
        "saved": bool(overrides.get("fields") or overrides.get("items") or overrides.get("cell_overrides")
                      or overrides.get("cgst_percent") is not None or overrides.get("sgst_percent") is not None),
        "grid": _mb_grid_json(grid),
        "download": {
            "excel": f"/api/orders/{o.id}/mb-bill/download?format=xlsx",
            "pdf": f"/api/orders/{o.id}/mb-bill/download?format=pdf",
        },
    }


@app.get("/api/orders/<int:oid>/mb-bill")
@auth_required
def get_mb_bill_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    return jsonify(_mb_workspace_response(o))


@app.put("/api/orders/<int:oid>/mb-bill")
@auth_required
def put_mb_bill_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    body = request.get_json(silent=True) or {}
    overrides = mb_workspace.build_overrides_from_body(o, body, Setting,
        {"preview_invoice_number": preview_tax_invoice_number}, mb_bill_payload)
    mb_workspace.save_overrides(db.session, Setting, o.id, overrides)
    audit("order", o.id, "mb-bill-save", f"{len(overrides.get('fields') or {})} field(s)")
    db.session.commit()
    return jsonify(_mb_workspace_response(o))


@app.delete("/api/orders/<int:oid>/mb-bill")
@auth_required
def delete_mb_bill_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    key = f"{mb_workspace.SETTING_PREFIX}{o.id}"
    row = Setting.query.filter_by(key=key).first()
    if row is not None:
        row.value = "{}"
    audit("order", o.id, "mb-bill-reset", "")
    db.session.commit()
    return jsonify(_mb_workspace_response(o))


def _mb_export_overrides(o, body):
    if body:
        return mb_workspace.build_overrides_from_body(o, body, Setting,
            {"preview_invoice_number": preview_tax_invoice_number}, mb_bill_payload)
    return mb_workspace.load_overrides(Setting, o.id)


@app.route("/api/orders/<int:oid>/mb-bill/download", methods=["GET", "POST"])
@auth_required
def download_mb_bill_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    fmt = (request.args.get("format") or "pdf").strip().lower()
    paper = (request.args.get("paper") or "yellow").strip().lower()
    body = request.get_json(silent=True) if request.method == "POST" else None
    overrides = _mb_export_overrides(o, body)
    base = mb_bill_payload(o)
    effective = mb_workspace.resolve_header_fields(o, mb_workspace.apply_overrides(dict(base), overrides),
        {"preview_invoice_number": preview_tax_invoice_number})
    grid = mb_grid.build_grid(effective, {"cell_overrides": overrides.get("cell_overrides") or {}})
    safe_no = _safe_filename_part((o.order_number or f"order-{o.id}").replace("/", "-"), f"order-{o.id}")
    if fmt in ("xlsx", "excel"):
        buf = mb_excel_pdf.build_xlsx(grid)
        return send_file(
            buf, as_attachment=True,
            download_name=f"MB_Bill_{safe_no}.xlsx",
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    buf = mb_excel_pdf.build_pdf(grid, paper="white" if paper == "white" else "yellow")
    return send_file(
        buf, as_attachment=True,
        download_name=f"MB_Bill_{safe_no}.pdf",
        mimetype="application/pdf",
    )


@app.get("/api/orders/<int:oid>/download-mb-bill")
@auth_required
def download_mb_bill(oid):
    o = db.get_or_404(WorkOrder, oid)
    payload = mb_bill_payload(o)
    template_path = active_mb_template()
    if template_path:
        try:
            buf = mb_template_mod.build_mb_bill_from_template(payload, template_path)
        except Exception:  # noqa: BLE001 - fall back to the code-built bill
            app.logger.exception("MB Bill template fill failed; using generated PDF")
            buf = build_mb_bill_pdf(payload)
    else:
        buf = build_mb_bill_pdf(payload)
    return send_file(
        buf,
        as_attachment=True,
        download_name=payload["filename"],
        mimetype="application/pdf",
    )


def _bill_order_filename(o):
    safe_number = (o.order_number or f"order-{o.id}").replace("/", "-").replace("\\", "-")
    return _safe_filename_part(safe_number, f"order-{o.id}")


def _bill_dot_date(value):
    if not value:
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%d-%m-%Y")
    return str(value)


def _bill_site_names(name):
    text = " ".join((name or "").split())
    if not text:
        return "", ""
    compact = text.upper().replace("C.C.C.", "CCC").replace("C.C.C", "CCC")
    dotted = compact.replace("CCC", "C.C.C.")
    return compact, dotted


def _bill_office_line(o):
    site = ""
    if o.supply:
        site = (o.supply.name or "").strip()
    elif o.substation:
        site = (o.substation.name or "").strip()
    _, dotted = _bill_site_names(site)
    parts = [p for p in (dotted, "W.B.S.E.D.C.L.") if p]
    return "\n".join(parts)


def _bill_unique_notes(rows, number_attr, date_attr):
    seen = []
    keys = set()
    for row in rows:
        number = (getattr(row, number_attr, None) or "").strip()
        note_date = getattr(row, date_attr, None)
        key = number.lower() if number else f"id-{getattr(row, 'id', id(row))}"
        if key in keys:
            continue
        keys.add(key)
        seen.append({"number": number, "date": note_date})
    return seen


SMB_DEFAULT_LEFT_DESIGNATION = "JE-I"
SMB_DEFAULT_RIGHT_DESIGNATION = "A.E. & S.M."
SMB_DEFAULT_OFFICE_SUFFIX = "WBSEDCL"


def _smb_clean_site(name):
    text = " ".join((name or "").split()).upper()
    for token in ("W.B.S.E.D.C.L.", "WBSEDCL"):
        if text.endswith(token):
            text = text[: -len(token)].strip(" -,")
    return text


def smb_default_office(o):
    site = ""
    if o.supply:
        site = (o.supply.name or "").strip()
    elif o.substation:
        site = (o.substation.name or "").strip()
    site = _smb_clean_site(site)
    if site:
        return f"{site}\n{SMB_DEFAULT_OFFICE_SUFFIX}"
    return SMB_DEFAULT_OFFICE_SUFFIX


def smb_payload(o):
    generated_dt = datetime.now()
    vendor = order_vendor_code(o)
    contractor = (o.contractor_name or "").strip()
    memo = (o.memo_number or "").strip()
    reference = (o.reference_number or "").strip()
    project_id = (o.project_id or "").strip()
    ot_ref = memo or reference
    if project_id and project_id not in ot_ref:
        ot_ref = f"{ot_ref} / {project_id}".strip(" /") if ot_ref else project_id

    po_number = (o.po_number or "").strip()
    po_date = _bill_dot_date(o.po_date)
    if po_number and po_date:
        po_value = f"{po_number} Dated- {po_date}"
    else:
        po_value = po_number or (f"Dated- {po_date}" if po_date else "")

    office_default = smb_default_office(o)
    left_designation = (o.smb_left_designation or "").strip() or SMB_DEFAULT_LEFT_DESIGNATION
    left_office = (o.smb_left_office or "").strip() or office_default
    right_designation = (o.smb_right_designation or "").strip() or SMB_DEFAULT_RIGHT_DESIGNATION
    right_office = (o.smb_right_office or "").strip() or office_default

    rows = [
        {"id": "1", "label": "Name of the Work",
         "value": (o.description or o.project_name or "").strip()},
        {"id": "2", "label": "Reference OT & AA No. / Project ID",
         "value": ot_ref},
        {"id": "3", "label": "Reference PO", "value": po_value},
        {"id": "4", "label": "Working Location",
         "value": (o.work_location or "").strip()},
        {"id": "5", "label": "Name of the Contractor / Vendor ID",
         "value": contractor, "vendor_code": vendor, "bold": True},
        {"id": "6", "label": "Date of Commencement of Work",
         "value": _bill_dot_date(o.due_date)},
        {"id": "7", "label": "Date of Completion of Work",
         "value": _bill_dot_date(o.completion_date)},
        {"id": "8", "label": "Date of Measurement",
         "value": _bill_dot_date(o.measurement_date)},
        {"id": "9", "label": "Measurement Taken by",
         "value": (o.measured_by or "").strip()},
    ]
    signatures = [
        {"id": "left", "designation": left_designation, "office": left_office},
        {"id": "right", "designation": right_designation, "office": right_office},
    ]
    return {
        "kicker": smb_workspace.SMB_TEXT_DEFAULTS["kicker"],
        "title": smb_workspace.SMB_TEXT_DEFAULTS["title"],
        "po_label": smb_workspace.SMB_TEXT_DEFAULTS["po_label"],
        "section_title": smb_workspace.SMB_TEXT_DEFAULTS["section_title"],
        "verification_title": smb_workspace.SMB_TEXT_DEFAULTS["verification_title"],
        "po_number": po_number,
        "rows": rows,
        "signatures": signatures,
        "generated": generated_dt,
        "filename": f"SMB_{_bill_order_filename(o)}.pdf",
    }


def _smb_context(o):
    base = smb_payload(o)
    overrides = smb_workspace.load_overrides(Setting, o.id)
    effective = smb_workspace.apply_overrides(base, overrides)
    return base, effective, overrides


def _smb_workspace_response(o):
    base, effective, overrides = _smb_context(o)
    saved = bool(
        overrides.get("texts")
        or overrides.get("row_overrides")
        or overrides.get("removed_rows")
        or overrides.get("custom_rows")
        or overrides.get("row_order")
        or overrides.get("signature_overrides")
        or overrides.get("custom_signatures")
        or overrides.get("removed_signatures")
    )
    rows = []
    for row in effective.get("rows") or []:
        auto = next((r for r in (base.get("rows") or []) if str(r.get("id")) == str(row.get("id"))), None)
        item = dict(row)
        item["auto_value"] = auto.get("value") if auto else None
        item["auto_label"] = auto.get("label") if auto else None
        item["custom"] = auto is None
        item["edited"] = bool(
            auto and (
                str(item.get("label") or "") != str(auto.get("label") or "")
                or str(item.get("value") or "") != str(auto.get("value") or "")
                or str(item.get("vendor_code") or "") != str(auto.get("vendor_code") or "")
            )
        )
        rows.append(item)
    base_sigs = {str(s.get("id")): s for s in (base.get("signatures") or [])}
    signatures = []
    for sig in effective.get("signatures") or []:
        auto = base_sigs.get(str(sig.get("id")))
        item = dict(sig)
        item["custom"] = auto is None
        item["auto_designation"] = auto.get("designation") if auto else None
        item["auto_office"] = auto.get("office") if auto else None
        item["edited"] = bool(
            auto and (
                str(item.get("designation") or "") != str(auto.get("designation") or "")
                or str(item.get("office") or "") != str(auto.get("office") or "")
            )
        )
        signatures.append(item)
    texts = []
    for key in smb_workspace.SMB_TEXT_KEYS:
        texts.append({
            "key": key,
            "value": effective.get(key) or "",
            "auto_value": base.get(key) or "",
            "edited": str(effective.get(key) or "") != str(base.get(key) or ""),
        })
    return {
        "order": {
            "id": o.id,
            "order_number": o.order_number or f"order-{o.id}",
            "measurement_date": o.measurement_date.isoformat() if o.measurement_date else "",
            "measured_by": o.measured_by or "",
        },
        "texts": texts,
        "rows": rows,
        "signatures": signatures,
        "saved": saved,
        "download": {"pdf": f"/api/orders/{o.id}/download-smb"},
    }


@app.get("/api/orders/<int:oid>/smb-bill")
@auth_required
def get_smb_bill_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    return jsonify(_smb_workspace_response(o))


@app.put("/api/orders/<int:oid>/smb-bill")
@auth_required
def put_smb_bill_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    body = request.get_json(silent=True) or {}

    # Measurement metadata lives on the work order itself (single source of truth).
    if "measurement_date" in body:
        raw = body.get("measurement_date")
        o.measurement_date = parse_date(raw, "Measurement date") if raw not in (None, "") else None
    if "measured_by" in body:
        o.measured_by = (body.get("measured_by") or "").strip()

    base_sig_fields = {
        "left": ("smb_left_designation", "smb_left_office"),
        "right": ("smb_right_designation", "smb_right_office"),
    }
    for raw in body.get("signatures") or []:
        if not isinstance(raw, dict):
            continue
        sid = str(raw.get("id") or "")
        if sid not in base_sig_fields:
            continue
        desig_field, office_field = base_sig_fields[sid]
        if "designation" in raw:
            setattr(o, desig_field, (raw.get("designation") or "").strip())
        if "office" in raw:
            setattr(o, office_field, (raw.get("office") or "").strip())

    # Rows 8/9 mirror the order's measurement fields; normalize so stale modal
    # values do not overwrite the freshly saved measurement details.
    derived_rows = {
        "8": _bill_dot_date(o.measurement_date),
        "9": (o.measured_by or "").strip(),
    }
    if isinstance(body.get("rows"), list):
        for raw in body["rows"]:
            if isinstance(raw, dict):
                rid = str(raw.get("id") or "")
                if rid in derived_rows:
                    raw["value"] = derived_rows[rid]

    base = smb_payload(o)
    existing = smb_workspace.load_overrides(Setting, o.id)
    overrides = smb_workspace.build_overrides_from_body(body, base, existing)
    smb_workspace.save_overrides(db.session, Setting, o.id, overrides)
    audit("order", o.id, "smb-bill-save",
          f"{len(overrides.get('custom_rows') or [])} custom row(s), "
          f"{len(overrides.get('custom_signatures') or [])} custom signature(s)")
    db.session.commit()
    return jsonify(_smb_workspace_response(o))


@app.delete("/api/orders/<int:oid>/smb-bill")
@auth_required
def delete_smb_bill_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    key = f"{smb_workspace.SETTING_PREFIX}{o.id}"
    row = Setting.query.filter_by(key=key).first()
    if row is not None:
        row.value = "{}"
    audit("order", o.id, "smb-bill-reset", "")
    db.session.commit()
    return jsonify(_smb_workspace_response(o))


def _smb_effective_payload(o):
    base = smb_payload(o)
    overrides = smb_workspace.load_overrides(Setting, o.id)
    return smb_workspace.apply_overrides(base, overrides)


def abstract_payload(o):
    generated_dt = datetime.now()
    mb = mb_bill_payload(o)
    items = []
    for row in mb.get("items") or []:
        qty = row.get("quantity")
        rate = row.get("rate")
        amount = row.get("amount")
        items.append({
            "item_no": row.get("sl_no") or "",
            "description": row.get("description") or "",
            "this_qty": qty,
            "prior_qty": None,
            "upto_qty": qty,
            "unit": row.get("unit") or "",
            "rate": rate,
            "actual_rate": rate,
            "rate_reason": "",
            "this_amount": amount,
            "prior_amount": None,
            "upto_amount": amount,
        })
    totals = mb.get("totals") or {}
    gst = mb.get("gst") or {}
    raw_office = (o.smb_right_office or "").strip() or smb_default_office(o)
    office_clean = abstract_workspace.clean_office(raw_office)
    return {
        "order_number": o.order_number or "",
        "po_number": o.po_number or "",
        "contractor_name": (o.contractor_name or "").strip(),
        "items": items,
        "work_total": mb.get("work_total") if mb.get("work_total") is not None else totals.get("work_total"),
        "cgst_percent": mb.get("cgst_percent") if mb.get("cgst_percent") is not None else gst.get("cgst_percent"),
        "sgst_percent": mb.get("sgst_percent") if mb.get("sgst_percent") is not None else gst.get("sgst_percent"),
        "cgst_amount": mb.get("cgst_amount") if mb.get("cgst_amount") is not None else totals.get("cgst_amount"),
        "sgst_amount": mb.get("sgst_amount") if mb.get("sgst_amount") is not None else totals.get("sgst_amount"),
        "bill_total": mb.get("bill_total") if mb.get("bill_total") is not None else totals.get("bill_total"),
        "amount_in_words": mb.get("amount_in_words") or totals.get("amount_in_words") or "",
        "caption": abstract_workspace.CAPTION_DEFAULT,
        "signatures": [
            {
                "id": abstract_workspace.BASE_SIG_ID,
                "caption": abstract_workspace.CAPTION_DEFAULT,
                "designation": (o.smb_right_designation or "").strip() or SMB_DEFAULT_RIGHT_DESIGNATION,
                "office": office_clean,
            }
        ],
        "generated": generated_dt,
        "filename": f"Abstract_{_bill_order_filename(o)}.pdf",
    }


def _certificate_clean_office(text):
    raw = str(text or "")
    for token in ("W.B.S.E.D.C.L.", "W.B.S.E.D.C.L", "WBSEDCL"):
        raw = raw.replace(token, " ")
    return " ".join(raw.split()).strip()


def _certificate_site(o):
    site = ""
    if o.supply:
        site = (o.supply.name or "").strip()
    elif o.substation:
        site = (o.substation.name or "").strip()
    return site


def _certificate_office_line(site):
    clean = _certificate_clean_office(site)
    if clean:
        return f"{clean.upper()}\nW.B.S.E.D.C.L."
    return "W.B.S.E.D.C.L."


def _certificate_auto(o):
    site = _certificate_site(o)
    badge_text = _certificate_clean_office(site)
    if badge_text:
        badge_label = certificate_workspace.DEFAULT_BADGE_LABEL
        badge_value = badge_text
    else:
        badge_label = "ORDER NO."
        badge_value = (o.order_number or "").strip()
    receipts = MaterialReceipt.query.filter_by(order_id=o.id).order_by(
        MaterialReceipt.receipt_date.asc(), MaterialReceipt.id.asc()
    ).all()
    returns = MaterialReturn.query.filter_by(order_id=o.id).order_by(
        MaterialReturn.return_date.asc(), MaterialReturn.id.asc()
    ).all()
    sins = [
        {"number": item.get("number") or "", "date": _bill_dot_date(item.get("date"))}
        for item in _bill_unique_notes(receipts, "receipt_number", "receipt_date")
    ]
    srns = [
        {"number": item.get("number") or "", "date": _bill_dot_date(item.get("date"))}
        for item in _bill_unique_notes(returns, "return_number", "return_date")
    ]
    left_designation = (o.smb_left_designation or "").strip() or SMB_DEFAULT_LEFT_DESIGNATION
    right_designation = (o.smb_right_designation or "").strip() or SMB_DEFAULT_RIGHT_DESIGNATION
    clauses = [
        {"id": "1", "kind": "text", "text": "The work has been executed as per specification of DCL."},
        {"id": "2", "kind": "text", "text": "The work has been completed with full satisfaction."},
        {"id": "3", "kind": "text", "text": "The work shown in the measurement are completed in all respect, there is no objection to release the final bill."},
        {"id": "4", "kind": "text", "text": "No materials has been stolen or damaged during working period."},
        {"id": "5", "kind": "text", "text": "No other materials issued to the contractor except the materials shown in the MCS."},
        {"id": "6", "kind": "text", "text": "The MCS by the contractor & statement has been checked and found correct."},
        {"id": "7", "kind": "text", "text": "The contractor did not engage more than 8 no's labour for the execution of this work."},
        {"id": "8", "kind": "completion", "text": "The work completed by the contractor on"},
        {"id": "9", "kind": "sirn", "text": "The materials received by the contractor from Divisional Store vide SIRN no are given below:"},
        {"id": "10", "kind": "srn", "text": "The contractor returned the unused materials to divisional store vide SRN no are given below:"},
        {"id": "11", "kind": "text", "text": "The amount of this bill was not drawn before."},
    ]
    signatures = [
        {
            "id": "left",
            "caption": certificate_workspace.DEFAULT_LEFT_CAPTION,
            "designation": left_designation,
            "office": badge_text,
        },
        {
            "id": "right",
            "caption": certificate_workspace.DEFAULT_RIGHT_CAPTION,
            "designation": right_designation,
            "office": badge_text,
        },
    ]
    return {
        "eyebrow": certificate_workspace.DEFAULT_EYEBROW,
        "title": certificate_workspace.DEFAULT_TITLE,
        "badge_label": badge_label,
        "badge_value": badge_value,
        "subhead": certificate_workspace.DEFAULT_SUBHEAD,
        "completion_date": _bill_dot_date(o.completion_date),
        "clauses": clauses,
        "sins": sins,
        "srns": srns,
        "signatures": signatures,
    }


def _certificate_context(o):
    auto = certificate_workspace.normalize_document(_certificate_auto(o))
    overrides = certificate_workspace.load_overrides(Setting, o.id)
    effective = certificate_workspace.apply_overrides(auto, overrides)
    return auto, overrides, effective


def certificate_payload(o, context=None):
    generated_dt = datetime.now()
    _auto, _overrides, effective = context or _certificate_context(o)
    payload = dict(effective)
    payload["order_number"] = o.order_number or ""
    payload["generated"] = generated_dt
    payload["filename"] = f"Certificate_{_bill_order_filename(o)}.pdf"
    return payload


def _certificate_workspace_response(o):
    auto, overrides, effective = _certificate_context(o)
    saved = bool(overrides)
    return {
        "order": {
            "id": o.id,
            "order_number": o.order_number or f"order-{o.id}",
        },
        "auto": auto,
        "overrides": overrides,
        "effective": effective,
        "saved": saved,
        "download": {"pdf": f"/api/orders/{o.id}/download-certificate"},
    }


@app.get("/api/orders/<int:oid>/certificate")
@auth_required
def get_certificate_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    return jsonify(_certificate_workspace_response(o))


@app.put("/api/orders/<int:oid>/certificate")
@auth_required
def put_certificate_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    body = request.get_json(silent=True) or {}
    auto = certificate_workspace.normalize_document(_certificate_auto(o))
    existing = certificate_workspace.load_overrides(Setting, o.id)
    overrides = certificate_workspace.build_overrides_from_body(body, auto, existing)
    certificate_workspace.save_overrides(db.session, Setting, o.id, overrides)
    audit("order", o.id, "certificate-save", f"{len(overrides)} saved field(s)")
    db.session.commit()
    return jsonify(_certificate_workspace_response(o))


@app.delete("/api/orders/<int:oid>/certificate")
@auth_required
def delete_certificate_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    key = f"{certificate_workspace.SETTING_PREFIX}{o.id}"
    row = Setting.query.filter_by(key=key).first()
    if row is not None:
        row.value = "{}"
    audit("order", o.id, "certificate-reset", "")
    db.session.commit()
    return jsonify(_certificate_workspace_response(o))


def _measurement_office_text(o):
    site = ""
    if o.supply:
        site = (o.supply.name or "").strip()
    elif o.substation:
        site = (o.substation.name or "").strip()
    clean = _certificate_clean_office(site)
    text = clean.upper()
    for token in ("CUSTOMER CARE CENTER", "CUSTOMER CARE CENTRE", "CUSTOMER CARE"):
        text = text.replace(token, "C.C.C.")
    while "  " in text:
        text = text.replace("  ", " ")
    if text.endswith(" CCC"):
        text = text[:-4] + " C.C.C."
    return " ".join(text.split()).strip(" ,-")


def _measurement_site_display(o):
    site = ""
    if o.supply:
        site = (o.supply.name or "").strip()
    elif o.substation:
        site = (o.substation.name or "").strip()
    clean = _certificate_clean_office(site)
    for token in ("Customer Care Center", "Customer Care Centre", "customer care center", "customer care centre"):
        clean = clean.replace(token, "C.C.C.")
    if clean.upper().endswith(" CCC"):
        clean = clean[:-4] + " C.C.C."
    return " ".join(clean.split()).strip(" ,-")


def _measurement_division_line(o):
    site = _measurement_site_display(o)
    division = (o.division.name or "").strip() if o.division else ""
    parts = [p for p in (site, division) if p]
    return ", ".join(parts)


def _measurement_scheme_line(o):
    parts = []
    project_id = (o.project_id or "").strip()
    wbs_number = (o.wbs_number or "").strip()
    if project_id:
        parts.append(project_id)
    if wbs_number:
        parts.append(wbs_number)
    if not parts and (o.project_name or "").strip():
        parts.append(o.project_name.strip())
    return " \u00b7 ".join(parts)


def _measurement_items(o):
    materials = OrderMaterial.query.filter_by(
        order_id=o.id, kind=ORDER_MATERIAL_REGISTER_KIND
    ).order_by(OrderMaterial.table_index, OrderMaterial.row_index, OrderMaterial.id).all()
    items = []
    for idx, row in enumerate(materials, start=1):
        if row.approved_quantity not in (None, ""):
            po_qty = approved_qty(row)
        else:
            ordered = ordered_qty(row)
            po_qty = ordered if ordered else None
        items.append({
            "item_no": str(row.serial_no or "").strip() or str(idx),
            "description": (row.material_description or row.description or "").strip(),
            "unit": (row.unit or "").strip(),
            "po_qty": None if po_qty in (None, "") else po_qty,
            "measured_qty": None,
            "remarks": (row.remarks or "").strip(),
        })
    return items


def _measurement_auto(o):
    office_text = _measurement_office_text(o)
    division_name = (o.division.name or "").strip() if o.division else ""
    middle_office = " ".join(x for x in (office_text, division_name) if x).strip()
    return {
        "show_middle": False,
        "signatures": {
            "left": {
                "caption": measurement_workspace.DEFAULT_LEFT_CAPTION,
                "org": (o.contractor_name or "").strip() or measurement_workspace.DEFAULT_LEFT_ORG,
                "name": "",
                "designation": "",
                "office": "",
                "date_line": False,
            },
            "right": {
                "caption": measurement_workspace.DEFAULT_RIGHT_CAPTION,
                "org": measurement_workspace.DEFAULT_RIGHT_ORG,
                "name": "",
                "designation": measurement_workspace.DEFAULT_RIGHT_DESIGNATION,
                "office": office_text,
                "date_line": False,
            },
            "middle": {
                "caption": measurement_workspace.DEFAULT_MIDDLE_CAPTION,
                "org": measurement_workspace.DEFAULT_MIDDLE_ORG,
                "name": "",
                "designation": measurement_workspace.DEFAULT_MIDDLE_DESIGNATION,
                "office": middle_office,
                "date_line": False,
            },
        },
    }


def _measurement_context(o):
    auto = measurement_workspace.normalize_document(_measurement_auto(o))
    overrides = measurement_workspace.load_overrides(Setting, o.id)
    effective = measurement_workspace.apply_overrides(auto, overrides)
    return auto, overrides, effective


def _measurement_meta(o):
    return {
        "agency_name": (o.contractor_name or "").strip() or measurement_workspace.DEFAULT_LEFT_ORG,
        "client_name": "W.B.S.E.D.C.L.",
        "order_number": (o.order_number or "").strip(),
        "order_date": _bill_dot_date(o.order_date),
        "po_number": (o.po_number or "").strip(),
        "po_date": _bill_dot_date(o.po_date),
        "division_line": _measurement_division_line(o),
        "scheme_line": _measurement_scheme_line(o),
        "work_name": (o.description or o.project_name or o.work_location or "").strip(),
    }


def details_of_measurement_payload(o, context=None):
    generated_dt = datetime.now()
    _auto, _overrides, effective = context or _measurement_context(o)
    payload = _measurement_meta(o)
    payload.update({
        "items": _measurement_items(o),
        "show_middle": effective.get("show_middle", False),
        "signatures": effective.get("signatures") or {},
        "generated": generated_dt,
        "filename": f"Details_of_Measurement_{_bill_order_filename(o)}.pdf",
    })
    return payload


def _measurement_workspace_response(o):
    auto, overrides, effective = _measurement_context(o)
    return {
        "order": {
            "id": o.id,
            "order_number": o.order_number or f"order-{o.id}",
        },
        "meta": _measurement_meta(o),
        "item_count": len(_measurement_items(o)),
        "auto": auto,
        "overrides": overrides,
        "effective": effective,
        "saved": bool(overrides),
        "download": {"pdf": f"/api/orders/{o.id}/download-details-of-measurement"},
    }


@app.get("/api/orders/<int:oid>/measurement")
@auth_required
def get_measurement_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    return jsonify(_measurement_workspace_response(o))


@app.put("/api/orders/<int:oid>/measurement")
@auth_required
def put_measurement_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    body = request.get_json(silent=True) or {}
    auto = measurement_workspace.normalize_document(_measurement_auto(o))
    existing = measurement_workspace.load_overrides(Setting, o.id)
    overrides = measurement_workspace.build_overrides_from_body(body, auto, existing)
    measurement_workspace.save_overrides(db.session, Setting, o.id, overrides)
    audit("order", o.id, "measurement-save", f"{len(overrides)} saved field(s)")
    db.session.commit()
    return jsonify(_measurement_workspace_response(o))


@app.delete("/api/orders/<int:oid>/measurement")
@auth_required
def delete_measurement_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    key = f"{measurement_workspace.SETTING_PREFIX}{o.id}"
    row = Setting.query.filter_by(key=key).first()
    if row is not None:
        row.value = "{}"
    audit("order", o.id, "measurement-reset", "")
    db.session.commit()
    return jsonify(_measurement_workspace_response(o))


def _send_bill_pdf(payload, builder):
    buf = builder(payload)
    return send_file(
        buf,
        as_attachment=True,
        download_name=payload["filename"],
        mimetype="application/pdf",
    )


@app.get("/api/orders/<int:oid>/download-smb")
@auth_required
def download_smb(oid):
    o = db.get_or_404(WorkOrder, oid)
    return _send_bill_pdf(_smb_effective_payload(o), build_smb_pdf)


def _abstract_base_payload(o):
    payload = abstract_payload(o)
    signatures = []
    for sig in payload.get("signatures") or []:
        item = dict(sig)
        office_norm = abstract_workspace.clean_office(item.get("office") or "")
        item["office"] = office_norm
        signatures.append(item)
    base = {
        "caption": payload.get("caption") or abstract_workspace.CAPTION_DEFAULT,
        "signatures": signatures,
    }
    return payload, base


def _abstract_context(o):
    payload, base = _abstract_base_payload(o)
    overrides = abstract_workspace.load_overrides(Setting, o.id)
    effective = abstract_workspace.apply_overrides(base, overrides)
    return payload, base, effective, overrides


def _abstract_effective_payload(o):
    payload, base, effective, _overrides = _abstract_context(o)
    out = dict(payload)
    out["caption"] = effective.get("caption") or abstract_workspace.CAPTION_DEFAULT
    out["signatures"] = [
        {
            "id": sig.get("id"),
            "caption": (sig.get("caption") or "").strip() or out["caption"],
            "designation": (sig.get("designation") or "").strip(),
            "office": abstract_workspace.clean_office(sig.get("office") or ""),
        }
        for sig in (effective.get("signatures") or [])
    ]
    if out["signatures"]:
        first = out["signatures"][0]
        out["designation"] = first.get("designation") or ""
        out["office_line"] = first.get("office") or ""
    return out


def _abstract_workspace_response(o):
    payload, base, effective, overrides = _abstract_context(o)
    saved = bool(
        overrides.get("caption")
        or overrides.get("signature_overrides")
        or overrides.get("custom_signatures")
        or overrides.get("removed_signatures")
        or overrides.get("signature_order")
    )
    base_sigs = {str(s.get("id")): s for s in (base.get("signatures") or [])}
    signatures = []
    for sig in effective.get("signatures") or []:
        auto = base_sigs.get(str(sig.get("id")))
        item = {
            "id": str(sig.get("id")),
            "caption": sig.get("caption") or "",
            "designation": sig.get("designation") or "",
            "office": abstract_workspace.clean_office(sig.get("office") or ""),
            "custom": auto is None,
            "auto_caption": auto.get("caption") if auto else None,
            "auto_designation": auto.get("designation") if auto else None,
            "auto_office": auto.get("office") if auto else None,
            "edited": bool(
                auto and (
                    str(sig.get("caption") or "") != str(auto.get("caption") or "")
                    or str(sig.get("designation") or "") != str(auto.get("designation") or "")
                    or abstract_workspace.clean_office(sig.get("office") or "") != str(auto.get("office") or "")
                )
            ),
        }
        signatures.append(item)
    mb = mb_bill_payload(o)
    totals = mb.get("totals") or {}
    gst = mb.get("gst") or {}
    return {
        "order": {
            "id": o.id,
            "order_number": o.order_number or f"order-{o.id}",
        },
        "caption": effective.get("caption") or abstract_workspace.CAPTION_DEFAULT,
        "auto_caption": base.get("caption") or abstract_workspace.CAPTION_DEFAULT,
        "signatures": signatures,
        "saved": saved,
        "totals": {
            "work_total": payload.get("work_total"),
            "cgst_percent": payload.get("cgst_percent"),
            "sgst_percent": payload.get("sgst_percent"),
            "cgst_amount": payload.get("cgst_amount"),
            "sgst_amount": payload.get("sgst_amount"),
            "bill_total": payload.get("bill_total"),
            "amount_in_words": payload.get("amount_in_words"),
        },
        "items": payload.get("items") or [],
        "download": {"pdf": f"/api/orders/{o.id}/download-abstract"},
    }


@app.get("/api/orders/<int:oid>/abstract")
@auth_required
def get_abstract_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    return jsonify(_abstract_workspace_response(o))


@app.put("/api/orders/<int:oid>/abstract")
@auth_required
def put_abstract_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    body = request.get_json(silent=True) or {}

    base = abstract_workspace.base_state(
        (o.smb_right_designation or "").strip() or SMB_DEFAULT_RIGHT_DESIGNATION,
        (o.smb_right_office or "").strip() or smb_default_office(o),
        abstract_workspace.CAPTION_DEFAULT,
    )
    existing = abstract_workspace.load_overrides(Setting, o.id)
    overrides = abstract_workspace.build_overrides_from_body(body, base, existing)
    abstract_workspace.save_overrides(db.session, Setting, o.id, overrides)
    audit("order", o.id, "abstract-save",
          f"{len(overrides.get('custom_signatures') or [])} custom signature(s)")
    db.session.commit()
    return jsonify(_abstract_workspace_response(o))


@app.delete("/api/orders/<int:oid>/abstract")
@auth_required
def delete_abstract_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    key = f"{abstract_workspace.SETTING_PREFIX}{o.id}"
    row = Setting.query.filter_by(key=key).first()
    if row is not None:
        row.value = "{}"
    audit("order", o.id, "abstract-reset", "")
    db.session.commit()
    return jsonify(_abstract_workspace_response(o))


@app.get("/api/orders/<int:oid>/download-abstract")
@auth_required
def download_abstract(oid):
    o = db.get_or_404(WorkOrder, oid)
    return _send_bill_pdf(_abstract_effective_payload(o), build_abstract_pdf)


def _declaration_clean_office(text):
    raw = str(text or "").replace("W.B.S.E.D.C.L.", "WBSEDCL").replace("W.B.S.E.D.C.L", "WBSEDCL")
    words = []
    seen_org = False
    for tok in " ".join(raw.split()).split(" "):
        if not tok:
            continue
        if tok.upper() == "WBSEDCL":
            if seen_org:
                continue
            seen_org = True
        words.append(tok)
    return " ".join(words).strip()


def _declaration_contractor(o):
    name = " ".join((o.contractor_name or "").split())
    if not name:
        return "I. S. Enterprise"
    lowered = name.lower()
    for prefix in ("m/s.", "m/s", "messrs.", "messrs"):
        if lowered.startswith(prefix + " "):
            name = name[len(prefix):].strip()
            break
    if name and name.upper() == name:
        parts = []
        for tok in name.split(" "):
            if len(tok) <= 2 and tok.endswith("."):
                parts.append(tok)
            elif tok.upper() in ("PVT", "PVT.", "LTD", "LTD."):
                parts.append(tok.title())
            else:
                parts.append(tok.capitalize())
        name = " ".join(parts)
    return name or "I. S. Enterprise"


def _declaration_auto(o):
    division = o.division
    division_name = (division.name or "").strip() if division else ""
    location = ""
    if division:
        location = _declaration_clean_office(division.location or "")
    return {
        "recipient_designation": "The Divisional Manager",
        "recipient_division": division_name,
        "recipient_location": location,
        "memo_no": (o.memo_number or "").strip(),
        "memo_date": _bill_dot_date(o.memo_date),
        "po_no": (o.po_number or "").strip(),
        "po_date": _bill_dot_date(o.po_date),
        "engaged_against": _declaration_contractor(o),
        "supervisor_name": "",
        "scc_no": "",
        "address": "",
        "licence_valid": "",
    }


def _declaration_context(o):
    auto = _declaration_auto(o)
    overrides = declaration_workspace.load_overrides(Setting, o.id)
    effective = declaration_workspace.apply_overrides(auto, overrides)
    return auto, overrides, effective


def declaration_payload(o, context=None):
    generated_dt = datetime.now()
    auto, _overrides, effective = context or _declaration_context(o)
    payload = dict(effective)
    payload["order_number"] = o.order_number or ""
    payload["generated"] = generated_dt
    payload["filename"] = f"Declaration_{_bill_order_filename(o)}.pdf"
    return payload


def _declaration_workspace_response(o):
    auto, overrides, effective = _declaration_context(o)
    saved = bool(overrides)
    defaults = declaration_workspace.default_content(effective)
    return {
        "order": {
            "id": o.id,
            "order_number": o.order_number or f"order-{o.id}",
        },
        "auto": auto,
        "overrides": overrides,
        "effective": effective,
        "defaults": defaults,
        "saved": saved,
        "download": {"pdf": f"/api/orders/{o.id}/download-declaration"},
    }


@app.get("/api/orders/<int:oid>/declaration")
@auth_required
def get_declaration_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    return jsonify(_declaration_workspace_response(o))


@app.put("/api/orders/<int:oid>/declaration")
@auth_required
def put_declaration_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    body = request.get_json(silent=True) or {}
    auto = _declaration_auto(o)
    existing = declaration_workspace.load_overrides(Setting, o.id)
    overrides = declaration_workspace.build_overrides_from_body(body, auto, existing)
    declaration_workspace.save_overrides(db.session, Setting, o.id, overrides)
    audit("order", o.id, "declaration-save", f"{len(overrides)} saved field(s)")
    db.session.commit()
    return jsonify(_declaration_workspace_response(o))


@app.delete("/api/orders/<int:oid>/declaration")
@auth_required
def delete_declaration_workspace(oid):
    o = db.get_or_404(WorkOrder, oid)
    key = f"{declaration_workspace.SETTING_PREFIX}{o.id}"
    row = Setting.query.filter_by(key=key).first()
    if row is not None:
        row.value = "{}"
    audit("order", o.id, "declaration-reset", "")
    db.session.commit()
    return jsonify(_declaration_workspace_response(o))


@app.get("/api/orders/<int:oid>/download-declaration")
@auth_required
def download_declaration(oid):
    o = db.get_or_404(WorkOrder, oid)
    return _send_bill_pdf(declaration_payload(o), build_declaration_pdf)


def _letter_division_name(o):
    return (o.division.name or "").strip() if o.division else ""


def _letter_location(o, clean_office=False):
    if not o.division:
        return ""
    raw = (o.division.location or "").strip()
    if not raw:
        return ""
    if clean_office:
        return _declaration_clean_office(raw)
    return " ".join(raw.split())


def _letter_work_name(o):
    return " ".join(
        str(o.description or o.project_name or o.work_location or "").split()
    ).strip().rstrip(".")


def _letter_base_auto(o, designation, include_schedule=False, with_dates=False):
    division = _letter_division_name(o)
    auto = {
        "recipient_designation": designation,
        "recipient_division": division,
        "recipient_location": _letter_location(o, clean_office=True) if not with_dates else _letter_location(o),
        "through_line": "",
        "memo_no": (o.memo_number or "").strip(),
        "memo_date": _bill_dot_date(o.memo_date),
        "po_no": (o.po_number or "").strip(),
        "po_date": _bill_dot_date(o.po_date),
        "signatory_name": "M/S I. S. Enterprise",
    }
    if include_schedule:
        auto["commencement_date"] = _bill_dot_date(o.start_date or o.due_date)
        auto["completion_date"] = _bill_dot_date(o.completion_date)
    return auto


def _letter_auto(o, doc):
    if doc == "guarantee":
        auto = _letter_base_auto(o, "The Divisional Manager")
        auto["through_line"] = (
            f"(Through the D.E (TECH) {_letter_division_name(o)})"
            if _letter_division_name(o) else ""
        )
        return auto
    if doc == "labour":
        auto = _letter_base_auto(o, "The Divisional Manager")
        auto["through_line"] = (
            f"(Through the D.E (TECH) {_letter_division_name(o)})"
            if _letter_division_name(o) else ""
        )
        auto["max_labourers"] = "8"
        return auto
    if doc == "completion":
        auto = _letter_base_auto(o, "The DE (TECH)", include_schedule=True)
        auto["work_name"] = _letter_work_name(o)
        return auto
    if doc == "handover":
        auto = _letter_base_auto(o, "The Divisional Manager", include_schedule=True)
        auto["work_name"] = _letter_work_name(o)
        auto["p1_designation"] = "The Client"
        auto["p1_division"] = _letter_division_name(o)
        auto["p1_location"] = _letter_location(o)
        auto["through_line"] = (
            f"(Through the D.E (TECH) {_letter_division_name(o)})"
            if _letter_division_name(o) else ""
        )
        return auto
    raise KeyError(doc)


def _letter_context(o, doc):
    auto = _letter_auto(o, doc)
    overrides = letter_workspace.load_overrides(doc, Setting, o.id)
    effective = letter_workspace.apply_overrides(doc, auto, overrides)
    return auto, overrides, effective


def _letter_payload(o, doc, context=None, filename_prefix="", download_name=None):
    generated_dt = datetime.now()
    auto, _overrides, effective = context or _letter_context(o, doc)
    settings = load_settings()
    payload = dict(effective)
    payload["order_number"] = o.order_number or ""
    payload["po_number"] = o.po_number or ""
    payload["generated"] = generated_dt
    payload["filename"] = f"{filename_prefix}_{_bill_order_filename(o)}.pdf"
    payload.update(pad_payload_fields(settings))
    return payload


def guarantee_payload(o, context=None):
    return _letter_payload(o, "guarantee", context, "Guarantee_Certificate")


def labour_declaration_payload(o, context=None):
    return _letter_payload(o, "labour", context, "Labour_Declaration")


def completion_report_payload(o, context=None):
    return _letter_payload(o, "completion", context, "Completion_Report")


def handover_letter_payload(o, context=None):
    return _letter_payload(o, "handover", context, "Handover_Letter")


LETTER_DOC_SLUGS = {
    "guarantee": "guarantee",
    "labour": "labour-declaration",
    "completion": "completion-report",
    "handover": "handover-letter",
}


def _letter_workspace_response(o, doc):
    auto, overrides, effective = _letter_context(o, doc)
    defaults = letter_workspace.default_content(doc, effective)
    return {
        "order": {
            "id": o.id,
            "order_number": o.order_number or f"order-{o.id}",
        },
        "auto": auto,
        "overrides": overrides,
        "effective": effective,
        "defaults": defaults,
        "saved": bool(overrides),
        "download": {"pdf": f"/api/orders/{o.id}/download-{LETTER_DOC_SLUGS[doc]}"},
    }


LETTER_DOC_ROUTES = (
    ("guarantee", "guarantee", "Guarantee_Certificate", build_guarantee_pdf),
    ("labour", "labour-declaration", "Labour_Declaration", build_labour_declaration_pdf),
    ("completion", "completion-report", "Completion_Report", build_completion_report_pdf),
    ("handover", "handover-letter", "Handover_Letter", build_handover_letter_pdf),
)

LETTER_PAYLOAD_BUILDERS = {
    "guarantee": guarantee_payload,
    "labour": labour_declaration_payload,
    "completion": completion_report_payload,
    "handover": handover_letter_payload,
}


def _register_letter_routes():
    for doc, slug, label, builder in LETTER_DOC_ROUTES:
        anchor = doc

        def make_get(doc_key=doc):
            def get_workspace(oid):
                o = db.get_or_404(WorkOrder, oid)
                return jsonify(_letter_workspace_response(o, doc_key))
            return auth_required(get_workspace)

        def make_put(doc_key=doc):
            def put_workspace(oid):
                o = db.get_or_404(WorkOrder, oid)
                body = request.get_json(silent=True) or {}
                auto = _letter_auto(o, doc_key)
                existing = letter_workspace.load_overrides(doc_key, Setting, o.id)
                overrides = letter_workspace.build_overrides_from_body(doc_key, body, auto, existing)
                letter_workspace.save_overrides(doc_key, db.session, Setting, o.id, overrides)
                audit("order", o.id, f"{doc_key}-save", f"{len(overrides)} saved field(s)")
                db.session.commit()
                return jsonify(_letter_workspace_response(o, doc_key))
            return auth_required(put_workspace)

        def make_delete(doc_key=doc):
            def delete_workspace(oid):
                o = db.get_or_404(WorkOrder, oid)
                key = f"{letter_workspace.spec(doc_key)['prefix']}{o.id}"
                row = Setting.query.filter_by(key=key).first()
                if row is not None:
                    row.value = "{}"
                audit("order", o.id, f"{doc_key}-reset", "")
                db.session.commit()
                return jsonify(_letter_workspace_response(o, doc_key))
            return auth_required(delete_workspace)

        def make_download(doc_key=doc, pdf_builder=builder):
            def download(oid):
                o = db.get_or_404(WorkOrder, oid)
                return _send_bill_pdf(LETTER_PAYLOAD_BUILDERS[doc_key](o), pdf_builder)
            return auth_required(download)

        app.add_url_rule(
            f"/api/orders/<int:oid>/{slug}",
            endpoint=f"{doc}_workspace_get",
            view_func=make_get(),
            methods=["GET"],
        )
        app.add_url_rule(
            f"/api/orders/<int:oid>/{slug}",
            endpoint=f"{doc}_workspace_put",
            view_func=make_put(),
            methods=["PUT"],
        )
        app.add_url_rule(
            f"/api/orders/<int:oid>/{slug}",
            endpoint=f"{doc}_workspace_delete",
            view_func=make_delete(),
            methods=["DELETE"],
        )
        app.add_url_rule(
            f"/api/orders/<int:oid>/download-{slug}",
            endpoint=f"{doc}_download",
            view_func=make_download(),
            methods=["GET"],
        )


_register_letter_routes()


@app.get("/api/orders/<int:oid>/download-certificate")
@auth_required
def download_certificate(oid):
    o = db.get_or_404(WorkOrder, oid)
    return _send_bill_pdf(certificate_payload(o), build_certificate_pdf)


@app.get("/api/orders/<int:oid>/download-details-of-measurement")
@auth_required
def download_details_of_measurement(oid):
    o = db.get_or_404(WorkOrder, oid)
    return _send_bill_pdf(details_of_measurement_payload(o), build_details_of_measurement_pdf)


def _invoice_dot_date(value):
    if not value:
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%d-%m-%Y")
    return str(value)


def _invoice_line_gst(row, taxable):
    seen, cgst, sgst, igst = _mb_line_gst(row)
    taxable = round(float(taxable or 0), 2)
    if seen:
        cgst_rate = round((cgst / taxable) * 100, 2) if taxable else None
        sgst_rate = round((sgst / taxable) * 100, 2) if taxable else None
        igst_rate = round((igst / taxable) * 100, 2) if taxable else None
        return cgst_rate, round(cgst, 2), sgst_rate, round(sgst, 2), igst_rate, round(igst, 2)
    half = round(GST_RATE * 50, 4)
    extra = round(taxable * GST_RATE, 2) if taxable else 0.0
    cgst_amount = round(extra / 2.0, 2)
    sgst_amount = round(extra - cgst_amount, 2)
    return half, cgst_amount, half, sgst_amount, None, 0.0


def _invoice_party_address(o, site=True):
    if site:
        return _invoice_site_address(o)
    if o.division:
        return (o.division.location or "").strip()
    return ""


def _invoice_site_org(o):
    for unit in (o.supply, o.substation):
        if unit and (unit.name or "").strip():
            return (unit.name or "").strip()
    return _invoice_division_value(o, "name")


def _invoice_site_address(o):
    for unit in (o.supply, o.substation):
        if unit:
            value = (getattr(unit, "address", "") or "").strip()
            if value:
                return value
    if o.division:
        return (o.division.location or "").strip()
    return ""


def _invoice_division_value(o, field):
    division = getattr(o, "division", None)
    return (getattr(division, field, "") or "").strip() if division else ""


def _invoice_party_value(data, key, fallback):
    if key in data and data.get(key) is not None:
        value = str(data.get(key)).strip()
        if value:
            return value
    return str(fallback or "").strip()


def _invoice_site_contact(o, field):
    for unit in (o.supply, o.substation):
        if unit:
            value = (getattr(unit, field, "") or "").strip()
            if value:
                return value
    return _invoice_division_value(o, field)


def _invoice_ship_type(value):
    text = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
    if text in ("division", "div"):
        return "division"
    if text in ("supply", "store"):
        return "supply"
    if text in ("sub_station", "substation", "ss"):
        return "sub_station"
    return ""


def _invoice_ship_ref(data):
    data = data or {}
    ship_type = _invoice_ship_type(data.get("ship_to_type"))
    raw_id = data.get("ship_to_entity_id")
    if raw_id in (None, ""):
        raw_id = data.get("ship_to_id")
    try:
        entity_id = int(str(raw_id).strip())
    except (TypeError, ValueError):
        entity_id = None
    if not ship_type or entity_id is None:
        return "", None
    return ship_type, entity_id


def _invoice_ship_entity(data, o):
    ship_type, entity_id = _invoice_ship_ref(data)
    if not ship_type:
        return None
    order_division = getattr(o, "division", None)

    def pick(primary, parent, field):
        value = str(getattr(primary, field, "") or "").strip() if primary is not None else ""
        if not value and parent is not None and parent is not primary:
            value = str(getattr(parent, field, "") or "").strip()
        return value

    if ship_type == "division":
        entity = db.session.get(Division, entity_id)
        if entity is None:
            return None
        parent = order_division if order_division is not None and order_division.id != entity.id else None
        return {
            "type": ship_type,
            "id": entity.id,
            "org": (entity.name or "").strip(),
            "address": (entity.location or "").strip() or pick(entity, parent, "location"),
            "email": pick(entity, parent, "email"),
            "phone": pick(entity, parent, "phone"),
            "gstin": pick(entity, parent, "gstin"),
            "pan": pick(entity, parent, "pan"),
        }

    if ship_type == "supply":
        entity = db.session.get(Supply, entity_id)
        if entity is None:
            return None
        parent = entity.division or order_division
        return {
            "type": ship_type,
            "id": entity.id,
            "org": (entity.name or "").strip(),
            "address": pick(entity, parent, "address") or pick(entity, parent, "location"),
            "email": pick(entity, parent, "email"),
            "phone": pick(entity, parent, "phone"),
            "gstin": pick(entity, parent, "gstin"),
            "pan": pick(entity, parent, "pan"),
        }

    entity = db.session.get(Substation, entity_id)
    if entity is None:
        return None
    parent = entity.division or order_division
    return {
        "type": ship_type,
        "id": entity.id,
        "org": (entity.name or "").strip(),
        "address": pick(entity, parent, "address") or pick(entity, parent, "location"),
        "email": pick(entity, parent, "email"),
        "phone": pick(entity, parent, "phone"),
        "gstin": pick(entity, parent, "gstin"),
        "pan": pick(entity, parent, "pan"),
    }


def _invoice_default_subject(o):
    work = (o.description or o.project_name or "").strip()
    if not work:
        return ""
    if work.lower().startswith("submission") or work.lower().startswith("supply"):
        return work
    return f"Submission of first and final bill for post facto formal order for {work}"


def tax_invoice_compute_items(o):
    rows = OrderMaterial.query.filter_by(order_id=o.id).filter(
        OrderMaterial.kind != ORDER_MATERIAL_REGISTER_KIND
    ).order_by(OrderMaterial.table_index, OrderMaterial.row_index, OrderMaterial.id).all()
    items = []
    taxable_total = cgst_total = sgst_total = igst_total = 0.0
    for idx, row in enumerate(rows, start=1):
        qty = _mb_billable_qty(row)
        stored_amount = line_amount_value(row)
        rate = _mb_item_rate(row, qty, stored_amount)
        amount = _mb_item_amount(qty, rate, row)
        taxable = 0.0 if amount is None else round(float(amount), 2)
        cgst_rate, cgst_amount, sgst_rate, sgst_amount, igst_rate, igst_amount = _invoice_line_gst(row, taxable)
        taxable_total = round(taxable_total + taxable, 2)
        cgst_total = round(cgst_total + (cgst_amount or 0), 2)
        sgst_total = round(sgst_total + (sgst_amount or 0), 2)
        igst_total = round(igst_total + (igst_amount or 0), 2)
        hsn_sac = (row.hsn_sac or "").strip()
        if not hsn_sac and (row.kind or "material_service") == "material_service":
            code = (row.material_code or "").strip()
            if code.isdigit():
                hsn_sac = code
        items.append({
            "line_no": idx,
            "sl_no": str(row.serial_no or "").strip() or str(idx),
            "product": (row.description or row.material_description or "").strip(),
            "hsn_sac": hsn_sac,
            "unit": (row.unit or "").strip(),
            "rate": rate,
            "quantity": None if qty is None else round(qty, 4),
            "taxable_amount": taxable,
            "cgst_rate": cgst_rate,
            "cgst_amount": cgst_amount or 0,
            "sgst_rate": sgst_rate,
            "sgst_amount": sgst_amount or 0,
            "igst_rate": igst_rate,
            "igst_amount": igst_amount or 0,
            "line_total": round(taxable + (cgst_amount or 0) + (sgst_amount or 0) + (igst_amount or 0), 2),
            "order_material_id": row.id,
        })
    grand_total = round(taxable_total + cgst_total + sgst_total + igst_total, 2)
    say_amount = int(round(grand_total))
    return {
        "items": items,
        "taxable_amount": taxable_total,
        "cgst_amount": cgst_total,
        "sgst_amount": sgst_total,
        "igst_amount": igst_total,
        "grand_total": grand_total,
        "say_amount": say_amount,
        "amount_in_words": amount_in_words_inr(say_amount),
    }


PAD_PDF_TOP_RESERVE = 138.0
PAD_PDF_BOTTOM_MARGIN = 78.0
PAD_IMAGE_TOP_RESERVE = 96.0
PAD_IMAGE_BOTTOM_MARGIN = 42.0


def pad_payload_fields(settings):
    """Letterhead geometry + path for an invoice render payload (live Settings)."""
    name = company_pad_filename(settings.get("company_pad"))
    path = company_pad_file(name) if name else None
    warning = ""
    if name and not path:
        warning = f"Company pad {name} is configured in Settings but the file is missing from uploads."
        current_app.logger.error("Tax invoice letterhead: %s", warning)
    is_pdf = bool(path) and path.suffix.lower() == ".pdf"
    return {
        "company_pad_path": str(path) if path else "",
        "company_pad_warning": warning,
        "company_pad_top_reserve": PAD_PDF_TOP_RESERVE if is_pdf else PAD_IMAGE_TOP_RESERVE,
        "company_pad_bottom_margin": PAD_PDF_BOTTOM_MARGIN if is_pdf else PAD_IMAGE_BOTTOM_MARGIN,
    }


def _optional_invoice_text(value):
    cleaned = "" if value is None else str(value).strip()
    if cleaned in ("", "-", "—", "–"):
        return ""
    return cleaned


def tax_invoice_draft_payload(o, data=None, invoice_date=None, invoice_number=None, draft=False):
    data = dict(data or {})
    for optional_key in ("loi_number", "loi_date", "memo_date", "way_bill_no", "way_bill_date", "challan_no", "challan_date"):
        if optional_key in data:
            cleaned = _optional_invoice_text(data.get(optional_key))
            data[optional_key] = cleaned if cleaned else ""
    settings = load_settings()
    invoice_date = invoice_date or parse_date(data.get("invoice_date"), "Invoice date") or date.today()
    if draft:
        invoice_number = invoice_number or ""
    elif not invoice_number:
        invoice_number, _, _, _ = preview_tax_invoice_number(invoice_date)
    totals = tax_invoice_compute_items(o)
    client_name = order_client_name(o)
    bill_to_name = _invoice_party_value(data, "bill_to_name", client_name)
    ship_to_name = _invoice_party_value(data, "ship_to_name", client_name)
    bill_to_org = _invoice_party_value(data, "bill_to_org", o.division.name if o.division else "")
    ship_type, ship_entity_id = _invoice_ship_ref(data)
    ship_entity = _invoice_ship_entity(data, o)
    bill_to_address = _invoice_party_value(data, "bill_to_address", _invoice_party_address(o, site=False))
    bill_to_gstin = _invoice_party_value(data, "bill_to_gstin", _invoice_division_value(o, "gstin")).upper()
    bill_to_pan = _invoice_party_value(data, "bill_to_pan", _invoice_division_value(o, "pan")).upper()
    bill_to_email = _invoice_party_value(data, "bill_to_email", _invoice_division_value(o, "email"))
    bill_to_phone = _invoice_party_value(data, "bill_to_phone", _invoice_division_value(o, "phone"))
    if ship_entity:
        ship_to_org = ship_entity["org"]
        ship_to_address = ship_entity["address"]
        ship_to_gstin = ship_entity["gstin"].upper()
        ship_to_pan = ship_entity["pan"].upper()
        ship_to_email = ship_entity["email"]
        ship_to_phone = ship_entity["phone"]
    else:
        ship_to_org = _invoice_party_value(data, "ship_to_org", _invoice_site_org(o))
        ship_to_address = _invoice_party_value(data, "ship_to_address", _invoice_party_address(o, site=True))
        ship_to_gstin = _invoice_party_value(data, "ship_to_gstin", _invoice_division_value(o, "gstin")).upper()
        ship_to_pan = _invoice_party_value(data, "ship_to_pan", _invoice_division_value(o, "pan")).upper()
        ship_to_email = _invoice_party_value(data, "ship_to_email", _invoice_site_contact(o, "email"))
        ship_to_phone = _invoice_party_value(data, "ship_to_phone", _invoice_site_contact(o, "phone"))
    subject = (data.get("subject") if "subject" in data else _invoice_default_subject(o)) or ""
    generated_dt = datetime.now()
    safe_number = (invoice_number or f"invoice-{o.id}").replace("/", "-").replace("\\", "-")
    return {
        "invoice_number": invoice_number,
        "invoice_date": _invoice_dot_date(invoice_date),
        "invoice_date_iso": invoice_date.isoformat(),
        "subject": str(subject).strip(),
        "place_of_supply": (data.get("place_of_supply") or "West Bengal").strip(),
        "reverse_charge": (data.get("reverse_charge") or "No").strip() or "No",
        "supplier_name": settings.get("company_legal_name") or settings.get("company_name") or "",
        "supplier_tagline": settings.get("company_tagline") or "",
        "supplier_address": settings.get("company_address") or "",
        "supplier_phone": settings.get("company_phone") or "",
        "supplier_email": settings.get("company_email") or "",
        "supplier_gstin": settings.get("gst_number") or "",
        "supplier_pan": settings.get("company_pan") or "",
        "supplier_vendor_no": "",
        **pad_payload_fields(settings),
        "bill_to_name": bill_to_name,
        "bill_to_short": "",
        "bill_to_org": bill_to_org,
        "bill_to_address": bill_to_address,
        "bill_to_gstin": bill_to_gstin,
        "bill_to_pan": bill_to_pan,
        "bill_to_email": bill_to_email,
        "bill_to_phone": bill_to_phone,
        "ship_to_name": ship_to_name,
        "ship_to_short": "",
        "ship_to_org": ship_to_org,
        "ship_to_address": ship_to_address,
        "ship_to_gstin": ship_to_gstin,
        "ship_to_pan": ship_to_pan,
        "ship_to_email": ship_to_email,
        "ship_to_phone": ship_to_phone,
        "ship_to_type": ship_type,
        "ship_to_entity_id": ship_entity_id,
        "way_bill_no": (data.get("way_bill_no") or "").strip(),
        "way_bill_date": _invoice_dot_date(parse_date(data.get("way_bill_date"), "Way bill date") if data.get("way_bill_date") else None),
        "challan_no": (data.get("challan_no") or "").strip(),
        "challan_date": _invoice_dot_date(parse_date(data.get("challan_date"), "Challan date") if data.get("challan_date") else None),
        "po_number": o.po_number or "",
        "po_date": _invoice_dot_date(o.po_date),
        "loi_number": (data.get("loi_number") or "").strip(),
        "loi_date": _invoice_dot_date(parse_date(data.get("loi_date"), "LOI date") if data.get("loi_date") else None),
        "memo_number": o.memo_number or "",
        "memo_date": _invoice_dot_date(parse_date(data.get("memo_date"), "Memo date") if data.get("memo_date") else None),
        "commencement_date": _invoice_dot_date(o.due_date),
        "completion_date": _invoice_dot_date(o.completion_date),
        "order_number": o.order_number or "",
        "vendor_code": order_vendor_code(o),
        "bank_account_name": settings.get("bank_account_name") or "",
        "bank_name": settings.get("bank_name") or "",
        "bank_account_number": settings.get("bank_account_number") or "",
        "bank_branch": settings.get("bank_branch") or "",
        "bank_ifsc": settings.get("bank_ifsc") or "",
        "items": totals["items"],
        "taxable_amount": totals["taxable_amount"],
        "cgst_amount": totals["cgst_amount"],
        "sgst_amount": totals["sgst_amount"],
        "igst_amount": totals["igst_amount"],
        "grand_total": totals["grand_total"],
        "say_amount": totals["say_amount"],
        "amount_in_words": totals["amount_in_words"],
        "generated": generated_dt,
        "filename": f"Tax_Invoice_{_safe_filename_part(safe_number, f'invoice-{o.id}')}.pdf",
        "draft": bool(draft),
    }


def tax_invoice_stored_payload(inv):
    generated_dt = inv.created_at or datetime.now()
    safe_number = (inv.invoice_number or f"invoice-{inv.id}").replace("/", "-").replace("\\", "-")
    pad_fields = pad_payload_fields(load_settings())
    return {
        "invoice_number": inv.invoice_number,
        "invoice_date": _invoice_dot_date(inv.invoice_date),
        "subject": inv.subject or "",
        "place_of_supply": inv.place_of_supply or "",
        "reverse_charge": inv.reverse_charge or "No",
        "supplier_name": inv.supplier_name or "",
        "supplier_tagline": inv.supplier_tagline or "",
        "supplier_address": inv.supplier_address or "",
        "supplier_phone": inv.supplier_phone or "",
        "supplier_email": inv.supplier_email or "",
        "supplier_gstin": inv.supplier_gstin or "",
        "supplier_pan": inv.supplier_pan or "",
        "supplier_vendor_no": inv.supplier_vendor_no or "",
        **pad_fields,
        "bill_to_name": inv.bill_to_name or "",
        "bill_to_short": "",
        "bill_to_org": inv.bill_to_org or "",
        "bill_to_address": inv.bill_to_address or "",
        "bill_to_gstin": inv.bill_to_gstin or "",
        "bill_to_pan": inv.bill_to_pan or "",
        "bill_to_email": inv.bill_to_email or "",
        "bill_to_phone": inv.bill_to_phone or "",
        "ship_to_name": inv.ship_to_name or "",
        "ship_to_short": "",
        "ship_to_org": inv.ship_to_org or "",
        "ship_to_address": inv.ship_to_address or "",
        "ship_to_gstin": inv.ship_to_gstin or "",
        "ship_to_pan": inv.ship_to_pan or "",
        "ship_to_email": inv.ship_to_email or "",
        "ship_to_phone": inv.ship_to_phone or "",
        "ship_to_type": inv.ship_to_type or "",
        "ship_to_entity_id": inv.ship_to_entity_id,
        "way_bill_no": inv.way_bill_no or "",
        "way_bill_date": _invoice_dot_date(inv.way_bill_date),
        "challan_no": inv.challan_no or "",
        "challan_date": _invoice_dot_date(inv.challan_date),
        "po_number": inv.po_number or "",
        "po_date": _invoice_dot_date(inv.po_date),
        "loi_number": inv.loi_number or "",
        "loi_date": _invoice_dot_date(inv.loi_date),
        "memo_number": inv.memo_number or "",
        "memo_date": _invoice_dot_date(inv.memo_date),
        "commencement_date": _invoice_dot_date(inv.commencement_date),
        "completion_date": _invoice_dot_date(inv.completion_date),
        "order_number": inv.order_number or "",
        "vendor_code": inv.vendor_code or "",
        "bank_account_name": inv.bank_account_name or "",
        "bank_name": inv.bank_name or "",
        "bank_account_number": inv.bank_account_number or "",
        "bank_branch": inv.bank_branch or "",
        "bank_ifsc": inv.bank_ifsc or "",
        "items": [row.to_dict() for row in inv.items],
        "taxable_amount": inv.taxable_amount or 0,
        "cgst_amount": inv.cgst_amount or 0,
        "sgst_amount": inv.sgst_amount or 0,
        "igst_amount": inv.igst_amount or 0,
        "grand_total": inv.grand_total or 0,
        "say_amount": inv.say_amount or 0,
        "amount_in_words": inv.amount_in_words or "",
        "generated": generated_dt,
        "filename": f"Tax_Invoice_{_safe_filename_part(safe_number, f'invoice-{inv.id}')}.pdf",
    }


def _parse_invoice_dot_or_iso(value, field):
    if not value:
        return None
    if hasattr(value, "strftime"):
        return value
    text = str(value).strip()
    m = re.match(r"^(\d{2})[.\-/](\d{2})[.\-/](\d{2,4})$", text)
    if m and len(m.group(3)) != 4:
        day, month, year = m.groups()
        text = f"{int(day):02d}.{int(month):02d}.{2000 + int(year):04d}"
    m = re.match(r"^(\d{1,2})[.\-/](\d{1,2})[.\-/](\d{4})$", text)
    if m:
        day, month, year = m.groups()
        return date(int(year), int(month), int(day))
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if m:
        year, month, day = m.groups()
        return date(int(year), int(month), int(day))
    abort(400, description=f"Invalid {field}. Use dd-mm-yyyy.")


def apply_tax_invoice_payload(inv, o, payload):
    inv.subject = payload.get("subject") or ""
    inv.place_of_supply = payload.get("place_of_supply") or ""
    inv.reverse_charge = payload.get("reverse_charge") or "No"
    inv.supplier_name = payload.get("supplier_name") or ""
    inv.supplier_tagline = payload.get("supplier_tagline") or ""
    inv.supplier_address = payload.get("supplier_address") or ""
    inv.supplier_phone = payload.get("supplier_phone") or ""
    inv.supplier_email = payload.get("supplier_email") or ""
    inv.supplier_gstin = payload.get("supplier_gstin") or ""
    inv.supplier_pan = payload.get("supplier_pan") or ""
    inv.supplier_vendor_no = payload.get("supplier_vendor_no") or ""
    inv.bill_to_name = payload.get("bill_to_name") or ""
    inv.bill_to_org = payload.get("bill_to_org") or ""
    inv.bill_to_address = payload.get("bill_to_address") or ""
    inv.bill_to_gstin = payload.get("bill_to_gstin") or ""
    inv.bill_to_pan = payload.get("bill_to_pan") or ""
    inv.bill_to_email = payload.get("bill_to_email") or ""
    inv.bill_to_phone = payload.get("bill_to_phone") or ""
    inv.ship_to_name = payload.get("ship_to_name") or ""
    inv.ship_to_org = payload.get("ship_to_org") or ""
    inv.ship_to_address = payload.get("ship_to_address") or ""
    inv.ship_to_gstin = payload.get("ship_to_gstin") or ""
    inv.ship_to_pan = payload.get("ship_to_pan") or ""
    inv.ship_to_email = payload.get("ship_to_email") or ""
    inv.ship_to_phone = payload.get("ship_to_phone") or ""
    inv.ship_to_type = payload.get("ship_to_type") or ""
    inv.ship_to_entity_id = payload.get("ship_to_entity_id") or None
    inv.way_bill_no = payload.get("way_bill_no") or ""
    inv.way_bill_date = _parse_invoice_dot_or_iso(payload.get("way_bill_date"), "Way bill date") if payload.get("way_bill_date") else None
    inv.challan_no = payload.get("challan_no") or ""
    inv.challan_date = _parse_invoice_dot_or_iso(payload.get("challan_date"), "Challan date") if payload.get("challan_date") else None
    inv.po_number = payload.get("po_number") or ""
    inv.po_date = _parse_invoice_dot_or_iso(payload.get("po_date"), "PO date") if payload.get("po_date") else o.po_date
    inv.loi_number = payload.get("loi_number") or ""
    inv.loi_date = _parse_invoice_dot_or_iso(payload.get("loi_date"), "LOI date") if payload.get("loi_date") else None
    inv.memo_number = payload.get("memo_number") or ""
    inv.memo_date = _parse_invoice_dot_or_iso(payload.get("memo_date"), "Memo date") if payload.get("memo_date") else None
    inv.commencement_date = o.due_date
    inv.completion_date = o.completion_date
    inv.order_number = o.order_number or ""
    inv.vendor_code = payload.get("vendor_code") or ""
    inv.bank_account_name = payload.get("bank_account_name") or ""
    inv.bank_name = payload.get("bank_name") or ""
    inv.bank_account_number = payload.get("bank_account_number") or ""
    inv.bank_branch = payload.get("bank_branch") or ""
    inv.bank_ifsc = payload.get("bank_ifsc") or ""
    inv.taxable_amount = payload.get("taxable_amount") or 0
    inv.cgst_amount = payload.get("cgst_amount") or 0
    inv.sgst_amount = payload.get("sgst_amount") or 0
    inv.igst_amount = payload.get("igst_amount") or 0
    inv.grand_total = payload.get("grand_total") or 0
    inv.say_amount = payload.get("say_amount") or 0
    inv.amount_in_words = payload.get("amount_in_words") or ""
    inv.items.clear()
    db.session.flush()
    for row in payload.get("items") or []:
        inv.items.append(TaxInvoiceItem(
            line_no=row.get("line_no") or 0,
            sl_no=row.get("sl_no") or "",
            product=row.get("product") or "",
            hsn_sac=row.get("hsn_sac") or "",
            unit=row.get("unit") or "",
            rate=row.get("rate"),
            quantity=row.get("quantity"),
            taxable_amount=row.get("taxable_amount") or 0,
            cgst_rate=row.get("cgst_rate"),
            cgst_amount=row.get("cgst_amount") or 0,
            sgst_rate=row.get("sgst_rate"),
            sgst_amount=row.get("sgst_amount") or 0,
            igst_rate=row.get("igst_rate"),
            igst_amount=row.get("igst_amount") or 0,
            line_total=row.get("line_total") or 0,
            order_material_id=row.get("order_material_id"),
        ))


def write_tax_invoice_pdf(inv, payload):
    INVOICE_DIR.mkdir(parents=True, exist_ok=True)
    pdf_name = payload["filename"]
    pdf_path = INVOICE_DIR / pdf_name
    buf = build_tax_invoice_pdf(payload)
    pdf_path.write_bytes(buf.getvalue())
    inv.pdf_path = str(pdf_path.relative_to(BASE_DIR))
    return pdf_path


def persist_tax_invoice(o, payload, invoice_date, fy, month_code, seq, user_name):
    inv = TaxInvoice(
        invoice_number=payload["invoice_number"],
        invoice_date=invoice_date,
        financial_year=fy,
        month_code=month_code,
        sequence=seq,
        order_id=o.id,
        status="issued",
        created_by=user_name or "",
    )
    apply_tax_invoice_payload(inv, o, payload)
    db.session.add(inv)
    db.session.flush()
    write_tax_invoice_pdf(inv, payload)
    return inv


def update_tax_invoice_in_place(inv, o, data, user_name):
    payload = tax_invoice_draft_payload(
        o, data, invoice_date=inv.invoice_date, invoice_number=inv.invoice_number
    )
    apply_tax_invoice_payload(inv, o, payload)
    write_tax_invoice_pdf(inv, payload)
    audit("tax_invoice", inv.id, "update", inv.invoice_number)
    return inv


def _invoice_pdf_response(payload, as_attachment=True):
    buf = build_tax_invoice_pdf(payload)
    resp = send_file(
        buf,
        as_attachment=as_attachment,
        download_name=payload["filename"],
        mimetype="application/pdf",
    )
    resp.headers["Cache-Control"] = "no-store, max-age=0"
    warning = payload.get("company_pad_warning") or ""
    if warning:
        resp.headers["X-Letterhead-Warning"] = warning
    return resp


def _send_invoice_pdf(inv, as_attachment=True):
    return _invoice_pdf_response(tax_invoice_stored_payload(inv), as_attachment=as_attachment)


@app.get("/api/orders/<int:oid>/invoices")
@auth_required
def list_order_invoices(oid):
    o = db.get_or_404(WorkOrder, oid)
    rows = TaxInvoice.query.filter_by(order_id=o.id).order_by(TaxInvoice.id.desc()).all()
    return jsonify([r.to_dict() for r in rows])


@app.post("/api/orders/<int:oid>/invoices/preview")
@auth_required
def preview_order_invoice(oid):
    o = db.get_or_404(WorkOrder, oid)
    data = request.get_json(silent=True) or {}
    invoice_date = parse_date(data.get("invoice_date"), "Invoice date") if data.get("invoice_date") else date.today()
    payload = tax_invoice_draft_payload(o, data, invoice_date=invoice_date, draft=True)
    if request.args.get("pdf") == "1" or data.get("as_pdf"):
        return _invoice_pdf_response(payload, as_attachment=False)
    out = dict(payload)
    generated = out.get("generated")
    out["generated"] = generated.isoformat() if hasattr(generated, "isoformat") else generated
    out.pop("company_pad_path", None)
    out["company_pad_ready"] = bool(payload.get("company_pad_path"))
    out["company_pad_warning"] = payload.get("company_pad_warning") or ""
    return jsonify(out)


@app.get("/api/orders/<int:oid>/invoices/preview.pdf")
@auth_required
def preview_order_invoice_pdf(oid):
    o = db.get_or_404(WorkOrder, oid)
    invoice_date = parse_date(request.args.get("invoice_date"), "Invoice date") if request.args.get("invoice_date") else date.today()
    data = {
        "invoice_date": invoice_date.isoformat(),
        "subject": request.args.get("subject") or "",
        "loi_number": request.args.get("loi_number") or "",
        "loi_date": request.args.get("loi_date") or "",
        "memo_date": request.args.get("memo_date") or "",
        "bill_to_address": request.args.get("bill_to_address") or "",
        "bill_to_org": request.args.get("bill_to_org") or "",
        "bill_to_email": request.args.get("bill_to_email") or "",
        "bill_to_phone": request.args.get("bill_to_phone") or "",
        "ship_to_address": request.args.get("ship_to_address") or "",
        "ship_to_org": request.args.get("ship_to_org") or "",
        "ship_to_email": request.args.get("ship_to_email") or "",
        "ship_to_phone": request.args.get("ship_to_phone") or "",
        "ship_to_type": request.args.get("ship_to_type") or "",
        "ship_to_entity_id": request.args.get("ship_to_entity_id") or "",
        "way_bill_no": request.args.get("way_bill_no") or "",
        "way_bill_date": request.args.get("way_bill_date") or "",
        "challan_no": request.args.get("challan_no") or "",
        "challan_date": request.args.get("challan_date") or "",
    }
    payload = tax_invoice_draft_payload(o, data, invoice_date=invoice_date, draft=True)
    return _invoice_pdf_response(payload, as_attachment=False)


@app.post("/api/orders/<int:oid>/invoices")
@auth_required
def create_order_invoice(oid):
    o = db.get_or_404(WorkOrder, oid)
    data = request.get_json(silent=True) or {}
    existing = TaxInvoice.query.filter_by(order_id=o.id).order_by(TaxInvoice.id.asc()).first()
    if existing:
        update_tax_invoice_in_place(existing, o, data, g.user.username)
        db.session.commit()
        return jsonify(existing.to_dict(include_items=True)), 200
    invoice_date = parse_date(data.get("invoice_date"), "Invoice date") if data.get("invoice_date") else date.today()
    number, fy, month_code, seq = allocate_tax_invoice_number(invoice_date)
    payload = tax_invoice_draft_payload(o, data, invoice_date=invoice_date, invoice_number=number)
    try:
        inv = persist_tax_invoice(o, payload, invoice_date, fy, month_code, seq, g.user.username)
        audit("tax_invoice", inv.id, "create", inv.invoice_number)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        existing = TaxInvoice.query.filter_by(order_id=o.id).order_by(TaxInvoice.id.asc()).first()
        if existing:
            update_tax_invoice_in_place(existing, o, data, g.user.username)
            db.session.commit()
            return jsonify(existing.to_dict(include_items=True)), 200
        return jsonify({"error": "Invoice number already exists. Try again."}), 409
    return jsonify(inv.to_dict(include_items=True)), 201


@app.put("/api/invoices/<int:iid>")
@auth_required
def update_invoice(iid):
    inv = db.get_or_404(TaxInvoice, iid)
    o = inv.order or db.get_or_404(WorkOrder, inv.order_id)
    data = request.get_json(silent=True) or {}
    try:
        update_tax_invoice_in_place(inv, o, data, g.user.username)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "Could not update this invoice."}), 409
    return jsonify(inv.to_dict(include_items=True))


@app.delete("/api/invoices/<int:iid>")
@auth_required
def delete_invoice(iid):
    inv = db.get_or_404(TaxInvoice, iid)
    number = inv.invoice_number
    if inv.pdf_path:
        path = Path(inv.pdf_path)
        if not path.is_absolute():
            path = BASE_DIR / path
        try:
            if path.exists() and path.is_file():
                path.unlink()
        except OSError:
            pass
    db.session.delete(inv)
    audit("tax_invoice", iid, "delete", number)
    db.session.commit()
    return jsonify({"deleted": True, "id": iid, "invoice_number": number})


@app.get("/api/invoices/<int:iid>")
@auth_required
def get_invoice(iid):
    inv = db.get_or_404(TaxInvoice, iid)
    return jsonify(inv.to_dict(include_items=True))


@app.get("/api/invoices/<int:iid>/download")
@auth_required
def download_invoice(iid):
    inv = db.get_or_404(TaxInvoice, iid)
    return _send_invoice_pdf(inv, as_attachment=True)


@app.get("/api/orders/next-number")
@auth_required
def next_work_order_number():
    order_date = parse_date(request.args.get("order_date"), "Order date") if request.args.get("order_date") else date.today()
    number, fy, seq = preview_work_order_number(order_date)
    return jsonify({
        "order_number": number,
        "financial_year": fy,
        "sequence": seq,
        "order_date": order_date.isoformat(),
    })


@app.post("/api/orders/parse-po-pdf")
@auth_required
def parse_order_po_pdf():
    """Read a WBSEDCL purchase-order PDF and return auto-fill data.

    Read-only: nothing is written to the database here. The uploaded PDF is
    persisted later when the order is created.
    """
    if "file" not in request.files:
        return jsonify({"error": "No file was provided"}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"error": "No file selected"}), 400
    ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
    if ext != "pdf":
        return jsonify({"error": "Only PDF documents can be read as a purchase order"}), 400
    data = f.read()
    if len(data) > MAX_FILE_BYTES:
        return jsonify({"error": "PDF exceeds the 10 MB limit"}), 400
    if not data.startswith(b"%PDF"):
        return jsonify({"error": "The uploaded file is not a valid PDF"}), 400
    try:
        result = po_parser.parse_po_pdf(data)
    except Exception as exc:
        return jsonify({"error": f"Could not read the purchase order PDF: {exc}"}), 500
    payload = {
        "header": result.get("header") or {},
        "services": result.get("services") or [],
        "materials": result.get("materials") or [],
        "totals": result.get("totals") or {},
        "warnings": result.get("warnings") or [],
        "confidence": result.get("confidence") or "low",
        "pages": result.get("pages") or [],
        "document_type": result.get("document_type") or "po",
        "filename": f.filename,
        "size_bytes": len(data),
    }
    return jsonify(payload)


@app.post("/api/orders")
@auth_required
def create_order():
    data = request.get_json(silent=True) or {}
    order_date = parse_date(data.get("order_date")) if data.get("order_date") else date.today()
    number = allocate_work_order_number(order_date)
    commencement, completion = resolve_order_schedule_dates(data, required=False)
    o = WorkOrder(
        order_number=number,
        order_date=order_date,
        client_name="",
        project_name=data.get("project_name", ""),
        work_location=data.get("work_location", ""),
        description=data.get("description", ""),
        labour_value=money(data.get("labour_value"), "Labour value"),
        scheme_value=money(data.get("scheme_value"), "Scheme value"),
        start_date=parse_date(data.get("start_date")) if data.get("start_date") else None,
        expected_end_date=parse_date(data.get("expected_end_date")) if data.get("expected_end_date") else None,
        status=data.get("status", "Open"),
        remarks=data.get("remarks", ""),
        plant=data.get("plant", "") or "",
        store_name=data.get("store_name", "") or "",
        memo_number=data.get("memo_number", "") or "",
        memo_date=parse_date(data.get("memo_date"), "Memo date") if data.get("memo_date") else None,
        po_number=data.get("po_number", "") or "",
        po_date=parse_date(data.get("po_date"), "PO date") if data.get("po_date") else None,
        due_date=commencement,
        completion_date=completion,
        project_id=data.get("project_id", "") or "",
        wbs_number=data.get("wbs_number", "") or "",
        network_number=data.get("network_number", "") or "",
        reservation_number=data.get("reservation_number", "") or "",
        serial_number=data.get("serial_number", "") or "",
        reference_number=data.get("reference_number", "") or "",
        req_no=data.get("req_no", "") or "",
        asset_id=(data.get("asset_id") or "").strip(),
        loi_number=(data.get("loi_number") or "").strip(),
        loi_date=parse_date(data.get("loi_date"), "LOI date") if data.get("loi_date") else None,
        note_sheet_no=(data.get("note_sheet_no") or "").strip(),
        note_sheet_date=parse_date(data.get("note_sheet_date"), "Note sheet date") if data.get("note_sheet_date") else None,
        bill_sent_company_memo=(data.get("bill_sent_company_memo") or "").strip(),
        bill_sent_memo_no=(data.get("bill_sent_memo_no") or "").strip(),
        division_memo_no=(data.get("division_memo_no") or "").strip(),
        mb_no=(data.get("mb_no") or "").strip(),
        br_no=(data.get("br_no") or "").strip(),
        contractor_name=(data.get("contractor_name") or "").strip() or (load_settings().get("company_name") or "").strip(),
        measured_by=(data.get("measured_by") or "").strip(),
        measurement_date=parse_date(data.get("measurement_date"), "Measurement date") if data.get("measurement_date") else None,
        smb_left_designation=(data.get("smb_left_designation") or "").strip(),
        smb_left_office=(data.get("smb_left_office") or "").strip(),
        smb_right_designation=(data.get("smb_right_designation") or "").strip(),
        smb_right_office=(data.get("smb_right_office") or "").strip(),
        tax_amount=money(data.get("tax_amount"), "Tax amount") if data.get("tax_amount") not in (None, "") else 0,
        document_total=money(data.get("document_total"), "Document total") if data.get("document_total") not in (None, "") else 0,
        sundry_charges_percent=parse_percent(data.get("sundry_charges_percent"), "Sundry charges"),
        supervision_charges_percent=(
            parse_percent(data.get("supervision_charges_percent"), "Supervision charges")
            if "supervision_charges_percent" in data and data.get("supervision_charges_percent") not in (None, "")
            else 10
        ),
        cess_percent=(
            parse_percent(data.get("cess_percent"), "Cess")
            if "cess_percent" in data and data.get("cess_percent") not in (None, "")
            else 1
        ),
        gst_rate=(
            parse_percent(data.get("gst_rate"), "GST rate")
            if "gst_rate" in data and data.get("gst_rate") not in (None, "")
            else 18.0
        ),
    )
    o.division_id, o.supply_id, o.substation_id = resolve_org_ids(data)
    apply_company_client(o, data, allow_inactive=False)
    if not o.client_name:
        o.client_name = (data.get("client_name") or "").strip()
    db.session.add(o)
    db.session.flush()
    attach_extract_jobs(o, data.get("extract_job_ids") or [], data)
    stats = persist_order_tables(o, data)
    if stats is not None:
        apply_order_value_calcs(o)
    audit("order", o.id, "create", number)
    db.session.commit()
    extra = {**order_costs(o), "pdf": order_pdf(o)}
    if stats is not None:
        extra["material_stats"] = stats
        extra["order_materials"] = [m.to_dict() for m in OrderMaterial.query.filter_by(order_id=o.id)
                                    .order_by(OrderMaterial.table_index, OrderMaterial.row_index, OrderMaterial.id)]
    return jsonify(o.to_dict(extra=extra)), 201


@app.put("/api/orders/<int:oid>")
@auth_required
def update_order(oid):
    o = db.get_or_404(WorkOrder, oid)
    data = request.get_json(silent=True) or {}
    number = o.order_number
    if data.get("order_date"):
        o.order_date = parse_date(data.get("order_date"))
    for f in ORDER_TEXT_FIELDS:
        if f in data:
            setattr(o, f, data[f] or "")
    apply_company_client(o, data, allow_inactive=True)
    if any(k in data for k in ("division_id", "supply_id", "substation_id")):
        o.division_id, o.supply_id, o.substation_id = resolve_org_ids(data, o)
    if "labour_value" in data:
        o.labour_value = money(data.get("labour_value"), "Labour value")
    if "scheme_value" in data:
        o.scheme_value = money(data.get("scheme_value"), "Scheme value")
    if "tax_amount" in data:
        o.tax_amount = money(data.get("tax_amount"), "Tax amount")
    if "document_total" in data:
        o.document_total = money(data.get("document_total"), "Document total")
    if "sundry_charges_percent" in data:
        o.sundry_charges_percent = parse_percent(data.get("sundry_charges_percent"), "Sundry charges")
    if "supervision_charges_percent" in data:
        o.supervision_charges_percent = parse_percent(data.get("supervision_charges_percent"), "Supervision charges")
    if "cess_percent" in data:
        o.cess_percent = parse_percent(data.get("cess_percent"), "Cess")
    if "gst_rate" in data:
        o.gst_rate = parse_percent(data.get("gst_rate"), "GST rate")
    for f in ["po_date", "start_date", "expected_end_date", "order_date"]:
        if data.get(f):
            setattr(o, f, parse_date(data.get(f), f.replace("_", " ")))
    for f in ORDER_REGISTER_EXTRA_FIELDS:
        if f in data:
            setattr(o, f, parse_date(data.get(f), f.replace("_", " ")) if data.get(f) else None)
    if "measurement_date" in data:
        o.measurement_date = parse_date(data.get("measurement_date"), "Measurement date") if data.get("measurement_date") else None
    if any(k in data for k in ("due_date", "commencement_date", "completion_date")):
        o.due_date, o.completion_date = resolve_order_schedule_dates(data, existing=o, required=False)
    o.status = data.get("status", o.status)
    attach_extract_jobs(o, data.get("extract_job_ids") or [], data)
    stats = persist_order_tables(o, data)
    if stats is not None or any(k in data for k in ("sundry_charges_percent", "supervision_charges_percent", "cess_percent", "gst_rate")):
        apply_order_value_calcs(o)
    audit("order", o.id, "update", number)
    db.session.commit()
    extra = {**order_costs(o), "pdf": order_pdf(o)}
    if stats is not None:
        extra["material_stats"] = stats
        extra["order_materials"] = [m.to_dict() for m in OrderMaterial.query.filter_by(order_id=o.id)
                                    .order_by(OrderMaterial.table_index, OrderMaterial.row_index, OrderMaterial.id)]
    return jsonify(o.to_dict(extra=extra))


@app.delete("/api/orders/<int:oid>")
@auth_required
def delete_order(oid):
    o = db.get_or_404(WorkOrder, oid)
    if o.assignments:
        return jsonify({"error": "Order has linked assignments. Close it instead of deleting."}), 400
    for rec in list(o.material_receipts or []):
        db.session.delete(rec)
    for purchase in MaterialPurchase.query.filter_by(order_id=oid).all():
        purchase.order_id = None
    MaterialReturn.query.filter_by(order_id=oid).delete()
    OrderMaterialAsset.query.filter_by(order_id=oid).delete()
    OrderMaterial.query.filter_by(order_id=oid).delete()
    for job in OrderExtractJob.query.filter_by(order_id=oid).all():
        db.session.delete(job)
    for att in Attachment.query.filter_by(order_id=oid).all():
        path = UPLOAD_DIR / att.stored_name
        if path.exists():
            path.unlink()
        db.session.delete(att)
    db.session.delete(o)
    db.session.commit()
    return jsonify({"message": "Order removed"})


@app.post("/api/orders/<int:oid>/pdf")
@auth_required
def upload_order_pdf(oid):
    o = db.get_or_404(WorkOrder, oid)
    if "file" not in request.files:
        return jsonify({"error": "No file was provided"}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"error": "No file selected"}), 400
    ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
    if ext != "pdf":
        return jsonify({"error": "Only PDF documents are allowed for the order document"}), 400
    data = f.read()
    if len(data) > MAX_FILE_BYTES:
        return jsonify({"error": "PDF exceeds the 10 MB limit"}), 400
    if not data.startswith(b"%PDF"):
        return jsonify({"error": "The uploaded file is not a valid PDF"}), 400
    if o.pdf_attachment_id:
        old = db.session.get(Attachment, o.pdf_attachment_id)
        if old:
            path = UPLOAD_DIR / old.stored_name
            if path.exists():
                path.unlink()
            db.session.delete(old)
            db.session.flush()
    safe = secure_filename(f.filename) or "order-document.pdf"
    stored = f"order-{o.id}-{uuid.uuid4().hex}_{safe}"
    (UPLOAD_DIR / stored).write_bytes(data)
    att = Attachment(
        original_name=f.filename, stored_name=stored, mime_type="application/pdf",
        size_bytes=len(data), category="Order PDF", order_id=o.id,
        uploaded_by=g.user.username,
    )
    db.session.add(att)
    db.session.flush()
    o.pdf_attachment_id = att.id
    audit("order", o.id, "pdf-upload", att.original_name)
    db.session.commit()
    return jsonify({"pdf": att.to_dict(), "order": o.to_dict(extra={**order_costs(o), "pdf": order_pdf(o)})}), 201


@app.get("/api/orders/<int:oid>/pdf")
@auth_required
def get_order_pdf(oid):
    o = db.get_or_404(WorkOrder, oid)
    if not o.pdf_attachment_id:
        abort(404)
    att = db.get_or_404(Attachment, o.pdf_attachment_id)
    path = UPLOAD_DIR / att.stored_name
    if not path.exists():
        abort(404)
    return send_file(path, mimetype="application/pdf", as_attachment=False,
                     download_name=att.original_name)


@app.delete("/api/orders/<int:oid>/pdf")
@auth_required
def delete_order_pdf(oid):
    o = db.get_or_404(WorkOrder, oid)
    if o.pdf_attachment_id:
        att = db.session.get(Attachment, o.pdf_attachment_id)
        if att:
            path = UPLOAD_DIR / att.stored_name
            if path.exists():
                path.unlink()
            db.session.delete(att)
        o.pdf_attachment_id = None
        audit("order", o.id, "pdf-remove", o.order_number)
        db.session.commit()
    return jsonify({"message": "Order PDF removed"})


# ---------------------------------------------------------------------------
# Work-order document extraction
# ---------------------------------------------------------------------------

def store_upload(file_storage, data, category, order_id=None):
    ext = file_storage.filename.rsplit(".", 1)[-1].lower() if "." in file_storage.filename else ""
    safe = secure_filename(file_storage.filename) or f"document.{ext or 'bin'}"
    stored = f"{uuid.uuid4().hex}_{safe}"
    (UPLOAD_DIR / stored).write_bytes(data)
    att = Attachment(
        original_name=file_storage.filename, stored_name=stored,
        mime_type=file_storage.mimetype or "", size_bytes=len(data),
        category=category, order_id=order_id, uploaded_by=g.user.username,
    )
    db.session.add(att)
    db.session.flush()
    return att


def match_catalog(code, name):
    code = (code or "").strip().upper()
    if code:
        row = MaterialCatalog.query.filter(
            db.func.upper(MaterialCatalog.material_code) == code,
            db.or_(MaterialCatalog.row_kind.is_(None), MaterialCatalog.row_kind != "section"),
        ).first()
        if row:
            return row
    return None


def optional_money(value, field):
    if value in (None, ""):
        return None
    return money(value, field)


def optional_num(value, field):
    if value in (None, ""):
        return None
    try:
        amount = float(value)
    except (TypeError, ValueError):
        abort(400, description=f"{field} must be a valid number")
    return round(amount, 4)


def optional_int(value):
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def line_total(row):
    qty = row.get("quantity")
    rate = row.get("unit_rate")
    basic = row.get("basic_amount")
    calc = None
    if qty not in (None, "") and rate not in (None, ""):
        try:
            calc = round(float(qty) * float(rate), 2)
        except (TypeError, ValueError):
            calc = None
    elif basic not in (None, ""):
        try:
            calc = round(float(basic), 2)
        except (TypeError, ValueError):
            calc = None
    extras = 0.0
    tax_seen = False
    for key in ("cgst", "sgst", "igst"):
        if row.get(key) not in (None, ""):
            try:
                extras += float(row[key])
                tax_seen = True
            except (TypeError, ValueError):
                pass
    if row.get("other_charges") not in (None, ""):
        try:
            extras += float(row["other_charges"])
        except (TypeError, ValueError):
            pass
    if calc is not None and (tax_seen or row.get("other_charges") not in (None, "")):
        calc = round(calc + extras, 2)
    return calc


GST_RATE = 0.18
DEFAULT_GST_PERCENT = 18.0


def order_gst_percent(order):
    raw = getattr(order, "gst_rate", None)
    if raw in (None, ""):
        return DEFAULT_GST_PERCENT
    try:
        pct = float(raw)
    except (TypeError, ValueError):
        return DEFAULT_GST_PERCENT
    return pct if pct >= 0 else DEFAULT_GST_PERCENT


def order_kind_total(order, kind):
    total = 0.0
    for row in OrderMaterial.query.filter_by(order_id=order.id).all():
        if (row.kind or "material_service") != kind:
            continue
        calc = line_total({
            "quantity": row.quantity,
            "unit_rate": row.unit_rate,
            "basic_amount": row.basic_amount,
            "cgst": row.cgst,
            "sgst": row.sgst,
            "igst": row.igst,
            "other_charges": row.other_charges,
            "total_amount": row.total_amount,
        })
        if calc is not None:
            total += calc
        elif row.total_amount not in (None, ""):
            total += float(row.total_amount or 0)
    return round(total, 2)


def order_scheme_calcs(order):
    labour = order_kind_total(order, "material_service")
    desc = order_kind_total(order, "material_description")
    sundry_pct = float(order.sundry_charges_percent or 0)
    sundry_amount = round(desc * sundry_pct / 100, 2)
    material_cost = round(desc + sundry_amount, 2)
    supervision_pct = float(order.supervision_charges_percent or 0)
    supervision_amount = round((material_cost + labour) * supervision_pct / 100, 2)
    cess_pct = float(order.cess_percent or 0)
    cess_amount = round((material_cost + labour + supervision_amount) * cess_pct / 100, 2)
    gst_pct = order_gst_percent(order)
    tax = round(labour * gst_pct / 100, 2)
    scheme = round(material_cost + labour + supervision_amount + cess_amount + tax, 2)
    return {
        "description_total": desc,
        "sundry_charges_percent": sundry_pct,
        "sundry_charges_amount": sundry_amount,
        "material_cost": material_cost,
        "material_service_total": labour,
        "supervision_charges_percent": supervision_pct,
        "supervision_charges_amount": supervision_amount,
        "cess_percent": cess_pct,
        "cess_amount": cess_amount,
        "gst_rate": gst_pct,
        "gst_rate_percent": round(gst_pct, 2),
        "labour_value": labour,
        "tax_amount": tax,
        "scheme_value": scheme,
    }


def apply_order_value_calcs(order):
    calcs = order_scheme_calcs(order)
    order.labour_value = calcs["labour_value"]
    order.tax_amount = calcs["tax_amount"]
    order.scheme_value = calcs["scheme_value"]
    return calcs


def apply_order_from_payload(o, payload):
    fields = payload.get("fields") or payload
    mapping = {
        "client_name": "client_name",
        "project_name": "project_name",
        "work_location": "work_location",
        "description": "description",
        "plant": "plant",
        "store_name": "store_name",
        "memo_number": "memo_number",
        "po_number": "po_number",
        "project_id": "project_id",
        "wbs_number": "wbs_number",
        "network_number": "network_number",
        "reservation_number": "reservation_number",
        "serial_number": "serial_number",
        "reference_number": "reference_number",
        "req_no": "req_no",
        "contractor_name": "contractor_name",
        "asset_id": "asset_id",
        "loi_number": "loi_number",
        "note_sheet_no": "note_sheet_no",
        "bill_sent_company_memo": "bill_sent_company_memo",
        "bill_sent_memo_no": "bill_sent_memo_no",
        "division_memo_no": "division_memo_no",
        "mb_no": "mb_no",
        "br_no": "br_no",
    }
    for src, dest in mapping.items():
        val = fields.get(src)
        if isinstance(val, dict):
            val = val.get("value")
        if val not in (None, ""):
            setattr(o, dest, str(val).strip())
    apply_company_client(o, {
        "company_client_id": fields.get("company_client_id"),
        "client_name": o.client_name,
    }, allow_inactive=True)
    if fields.get("division_id"):
        o.division_id = fields.get("division_id") or None
    elif fields.get("division"):
        name = fields.get("division")
        if isinstance(name, dict):
            name = name.get("value")
        if name:
            div = Division.query.filter(db.func.lower(Division.name) == str(name).strip().lower()).first()
            if div:
                o.division_id = div.id
    for money_field, label in (("labour_value", "Labour value"), ("scheme_value", "Scheme value"),
                               ("tax_amount", "Tax amount"), ("document_total", "Document total")):
        val = fields.get(money_field)
        if isinstance(val, dict):
            val = val.get("value")
        if val not in (None, ""):
            setattr(o, money_field, money(val, label))
    for date_field in ("order_date", "po_date", "due_date", "completion_date", "memo_date", "loi_date", "note_sheet_date"):
        val = fields.get(date_field)
        if date_field == "due_date":
            val = first_present(val, fields.get("commencement_date"))
        if isinstance(val, dict):
            val = val.get("value")
        if val:
            setattr(o, date_field, parse_date(val, "Date of commencement" if date_field == "due_date" else date_field.replace("_", " ")))
            if date_field == "completion_date" and not o.expected_end_date:
                o.expected_end_date = o.completion_date
    if o.due_date and o.completion_date and o.completion_date < o.due_date:
        abort(400, description="Date of completion must not be earlier than date of commencement")


def attach_extract_jobs(order, job_ids, payload=None):
    last = None
    payload = payload or {}
    service_rows = payload.get("service_materials")
    desc_rows = payload.get("description_materials")
    materials = payload.get("materials")
    for raw_id in job_ids or []:
        try:
            jid = int(raw_id)
        except (TypeError, ValueError):
            continue
        job = db.session.get(OrderExtractJob, jid)
        if not job:
            continue
        job.order_id = order.id
        job.status = "committed"
        job.committed_at = datetime.utcnow()
        kind = job.kind or "material_service"
        reviewed = desc_rows if kind == "material_description" else service_rows
        if reviewed is None:
            reviewed = materials
        if reviewed is not None:
            grid_key = "description_grid" if kind == "material_description" else "service_grid"
            job.reviewed_json = json.dumps({
                "fields": {},
                "materials": reviewed,
                "kind": kind,
                "grid": payload.get(grid_key) or None,
            })
        if job.attachment_id:
            att = db.session.get(Attachment, job.attachment_id)
            if att:
                att.order_id = order.id
                att.category = "Material Description" if kind == "material_description" else "Material / Service"
                if not order.pdf_attachment_id and "pdf" in (att.mime_type or "").lower():
                    order.pdf_attachment_id = att.id
        last = job
    if last:
        order.extract_job_id = last.id
    return last


def persist_order_tables(order, data):
    service_rows = data.get("service_materials")
    desc_rows = data.get("description_materials")
    materials = data.get("materials")
    if isinstance(service_rows, list) or isinstance(desc_rows, list):
        stats = {"created": 0, "updated": 0, "removed": 0, "total": 0}
        if isinstance(service_rows, list):
            part = persist_order_materials(
                order, service_rows, None, replace=True, kind="material_service",
                keep_manual=False, independent=True,
            )
            for key in stats:
                stats[key] += part.get(key, 0)
        if isinstance(desc_rows, list):
            part = persist_order_materials(
                order, desc_rows, None, replace=True, kind="material_description",
                keep_manual=False, independent=True,
            )
            for key in stats:
                stats[key] += part.get(key, 0)
            db.session.flush()
            stamp_description_refs_from_order(order, desc_rows)
        return stats
    if isinstance(materials, list):
        return persist_order_materials(
            order, materials, None, replace=True, kind="material_service", keep_manual=False,
        )
    return None


def stamp_description_refs_from_order(order, incoming_rows=None):
    header = {
        "req_no": (order.req_no or "").strip(),
        "project_id": (order.project_id or "").strip(),
        "order_no": (order.order_number or "").strip(),
        "network_number": (order.network_number or "").strip(),
        "po_number": (order.po_number or "").strip(),
        "reservation_number": (order.reservation_number or "").strip(),
    }
    incoming = list(incoming_rows or [])
    by_id = {}
    for raw in incoming:
        rid = optional_int(raw.get("id")) if isinstance(raw, dict) else None
        if rid:
            by_id[rid] = raw
    rows = OrderMaterial.query.filter_by(order_id=order.id, kind="material_description").all()
    for idx, row in enumerate(rows):
        raw = by_id.get(row.id) if row.id else None
        if raw is None and idx < len(incoming) and isinstance(incoming[idx], dict):
            raw = incoming[idx]
        raw = raw or {}
        for key, value in header.items():
            if key in raw:
                continue
            if not (getattr(row, key, None) or "").strip():
                setattr(row, key, value)
    return header


def parse_asset_ids(value):
    """Normalise incoming Asset IDs to a de-duplicated list of trimmed strings."""
    if value is None:
        return []
    if isinstance(value, str):
        raw = [part for part in value.split(",")]
    elif isinstance(value, (list, tuple)):
        raw = list(value)
    else:
        raw = [value]
    out = []
    seen = set()
    has_any = any(str(entry if entry is not None else "").strip() for entry in raw)
    for entry in raw:
        text = str(entry if entry is not None else "").strip()
        if not text:
            if has_any:
                abort(400, description="Asset ID cannot be empty or whitespace")
            continue
        key = text.casefold()
        if key in seen:
            abort(400, description=f"Duplicate Asset ID {text} is not allowed")
        seen.add(key)
        out.append(text[:160])
    return out


def actor_name():
    user = getattr(g, "user", None)
    return (user.username if user else "") or "system"


def _asset_conflict_ids(order_id, asset_ids, exclude_material_ids=None):
    """Return any Asset ID already used by another active material row in this order."""
    if not asset_ids:
        return []
    excluded = set(exclude_material_ids or [])
    rows = OrderMaterialAsset.query.filter(
        OrderMaterialAsset.order_id == order_id,
        OrderMaterialAsset.active.is_(True),
    ).all()
    taken = {}
    for row in rows:
        if row.order_material_id in excluded:
            continue
        taken.setdefault((row.asset_id or "").strip().casefold(), row)
    return [aid for aid in asset_ids if aid.casefold() in taken]


def _required_asset_count(consumption_value):
    if consumption_value <= 0.0001:
        return 0
    if abs(consumption_value - round(consumption_value)) <= 0.0001:
        return int(round(consumption_value))
    return int(math.ceil(consumption_value))


def _asset_ids_match_consumption(consumption_value, count):
    """Validate the number of Asset IDs against the (possibly fractional) consumption."""
    return count == _required_asset_count(consumption_value)


def sync_material_assets(order, row, asset_ids, consumption_value, actor, material_label="",
                         exclude_material_ids=None, skip_conflicts=False):
    """Keep individual asset records in step with the material row while preserving history."""
    current = [a for a in OrderMaterialAsset.query.filter_by(
        order_material_id=row.id, active=True,
    ).all()]
    wanted = list(asset_ids or [])
    wanted_keys = {a.casefold() for a in wanted}
    active_by_key = {(a.asset_id or "").strip().casefold(): a for a in current}
    excluded = set(exclude_material_ids or [])
    excluded.add(row.id)
    if not skip_conflicts:
        conflicts = _asset_conflict_ids(order.id, wanted, exclude_material_ids=excluded)
        if conflicts:
            abort(400, description=f"Asset ID {conflicts[0]} is already recorded against another material in this work order")
    changed = wanted_keys != set(active_by_key) or any(
        abs(float(a.consumption_quantity or 0) - float(consumption_value or 0)) > 0.0001 for a in current
    )
    if not changed:
        return wanted
    if row.id:
        db.session.flush()
    consumed_at = datetime.utcnow()
    reference = f"order-material-{row.id}-consumption-{consumption_value:g}"
    for aid in wanted:
        key = aid.casefold()
        existing = active_by_key.get(key)
        if existing:
            existing.consumption_quantity = consumption_value
            existing.consumption_reference = reference
            existing.material_code = row.material_code or existing.material_code
            existing.material_id = row.catalog_id or existing.material_id
            existing.updated_by = actor
            existing.updated_at = consumed_at
            continue
        db.session.add(OrderMaterialAsset(
            order_id=order.id,
            order_material_id=row.id,
            material_id=row.catalog_id,
            material_code=row.material_code or "",
            asset_id=aid,
            consumption_reference=reference,
            consumption_quantity=consumption_value,
            active=True,
            created_by=actor,
            updated_by=actor,
        ))
    # Soft-retire any active IDs no longer listed so history remains intact.
    for aid_key, record in active_by_key.items():
        if aid_key in wanted_keys:
            continue
        record.active = False
        record.removed_at = consumed_at
        record.removed_by = actor
        record.updated_by = actor
        record.updated_at = consumed_at
    if changed:
        audit("order-material", row.id, "assets", f"{material_label}: {', '.join(wanted) or 'none'}")
    return wanted


def persist_order_materials(order, rows, job, replace=False, kind="material_service",
                            keep_manual=True, independent=False):
    digest = job.file_hash if job else ""
    kind = (kind or "material_service").strip() or "material_service"
    description_only = kind == "material_description" and not independent
    incoming = []
    for idx, raw in enumerate(rows or []):
        if raw.get("_deleted"):
            continue
        item = {
            "id": optional_int(raw.get("id")),
            "table_index": int(raw.get("table_index") or 0),
            "row_index": int(raw.get("row_index") if raw.get("row_index") not in (None, "") else idx),
            "serial_no": (raw.get("serial_no") or "").strip(),
            "material_code": (raw.get("material_code") or "").strip(),
            "description": (raw.get("description") or "").strip(),
            "material_description": (raw.get("material_description") or "").strip(),
            "hsn_sac": (raw.get("hsn_sac") or "").strip(),
            "unit": (raw.get("unit") or "").strip(),
            "quantity": optional_num(raw.get("quantity"), "Quantity"),
            "total_quantity": optional_num(raw.get("total_quantity"), "Total quantity"),
            "unit_rate": optional_money(raw.get("unit_rate"), "Unit rate"),
            "basic_amount": optional_money(raw.get("basic_amount"), "Basic amount"),
            "cgst": optional_money(raw.get("cgst"), "CGST"),
            "sgst": optional_money(raw.get("sgst"), "SGST"),
            "igst": optional_money(raw.get("igst"), "IGST"),
            "other_charges": optional_money(raw.get("other_charges"), "Other charges"),
            "total_amount": optional_money(raw.get("total_amount"), "Total amount"),
            "remarks": (raw.get("remarks") or "").strip(),
            "source": raw.get("source") or "Extracted",
            "confidence": raw.get("confidence") or "medium",
            "flags": raw.get("flags") or [],
            "catalog_id": raw.get("catalog_id") or None,
            "kind": raw.get("kind") or kind,
            "extract_job_id": raw.get("extract_job_id") or None,
        }
        for key in ("req_no", "project_id", "order_no", "network_number", "po_number", "reservation_number"):
            if key in raw:
                item[key] = (raw.get(key) or "").strip()
        if "approved_quantity" in raw:
            approved = optional_num(raw.get("approved_quantity"), "Approved quantity")
            if approved is not None and approved < 0:
                abort(400, description="Approved quantity must be a valid non-negative number")
            item["approved_quantity"] = approved
            item["has_approved_quantity"] = True
        if "consumption" in raw:
            consumption = optional_num(raw.get("consumption"), "Consumption")
            if consumption is not None and consumption < 0:
                abort(400, description="Consumption must be a valid non-negative number")
            item["consumption"] = consumption
            item["has_consumption"] = True
        if "asset_ids" in raw:
            item["asset_ids"] = parse_asset_ids(raw.get("asset_ids"))
            item["has_asset_ids"] = True
        if not item["description"] and not item["material_description"] and not item["material_code"]:
            continue
        item["calculated_total"] = line_total(item)
        if item["catalog_id"] is None:
            cat = match_catalog(item["material_code"], item["description"])
            if cat:
                item["catalog_id"] = cat.id
        item["dedupe_key"] = extract_mod.material_dedupe_key(item, digest)
        incoming.append(item)

    existing_all = OrderMaterial.query.filter_by(order_id=order.id).all()
    existing = [r for r in existing_all if (r.kind or "material_service") == kind]
    by_key = {r.dedupe_key: r for r in existing if r.dedupe_key}
    by_id = {r.id: r for r in existing}
    by_code = {}
    for r in existing:
        code = (r.material_code or "").strip().upper()
        if code:
            by_code.setdefault(code, []).append(r)
    received_map = receipt_progress_map([r.id for r in existing])

    # Phase 1: resolve target rows and validate ALL rows before mutating anything.
    resolved = []
    seen_ids = set()
    seen_keys = set()
    seen_asset_keys = set()
    for item in incoming:
        row = None
        code = (item["material_code"] or "").strip().upper()
        if item.get("id") and item["id"] in by_id and item["id"] not in seen_ids:
            row = by_id[item["id"]]
        elif code and len(by_code.get(code, [])) == 1 and by_code[code][0].id not in seen_ids:
            row = by_code[code][0]
        elif item["dedupe_key"] in by_key and (not by_key[item["dedupe_key"]].id or by_key[item["dedupe_key"]].id not in seen_ids):
            row = by_key[item["dedupe_key"]]
        is_new = row is None
        if row is not None:
            seen_ids.add(row.id)
            seen_keys.add(row.dedupe_key or item["dedupe_key"])
        previous_consumption = 0.0 if is_new else float(row.consumption or 0)
        if item.get("has_consumption"):
            consumption_value = item.get("consumption") or 0.0
        elif is_new:
            consumption_value = 0.0
        elif row.kind == kind and kind == "material_description":
            consumption_value = float(row.consumption or 0)
        else:
            consumption_value = float(row.consumption or 0)
        if item.get("has_consumption") and not is_admin_user():
            if abs(consumption_value - previous_consumption) > 0.0001:
                abort(403, description="Only an administrator can change material consumption")
        candidate_approved = item.get("approved_quantity") if item.get("has_approved_quantity") else (row.approved_quantity if row else None)
        row_kind = item.get("kind") or kind
        if candidate_approved in (None, "") and row_kind != "material_description":
            candidate_approved = item.get("quantity") if item.get("quantity") is not None else (row.quantity if row else None)
        consumption_value = round(float(consumption_value or 0), 4)
        if consumption_value < 0:
            abort(400, description="Consumption must be a valid non-negative number")
        if candidate_approved not in (None, "") and consumption_value - float(candidate_approved) > 0.0001:
            abort(400, description=(
                f"Consumption {consumption_value} cannot exceed approved quantity {float(candidate_approved)} "
                f"for {(item.get('material_code') or item.get('material_description') or item.get('description') or 'this material')}"
            ))
        if candidate_approved in (None, "") and consumption_value > 0.0001:
            abort(400, description="Consumption cannot exceed approved quantity")
        if row is not None and item.get("quantity") is not None and row.id:
            received = float((received_map.get(row.id) or {}).get("qty") or 0)
            if float(item["quantity"] or 0) + 0.0001 < received:
                abort(400, description=(
                    f"Quantity {item['quantity']} cannot be less than already received {received} "
                    f"for {(item.get('material_code') or item.get('description') or 'this material')}"
                ))
        label = (item.get("material_code") or item.get("material_description") or item.get("description") or "this material")
        requested_assets = item.get("asset_ids") if item.get("has_asset_ids") else None
        if requested_assets is None:
            requested_assets = [a.asset_id for a in OrderMaterialAsset.query.filter_by(
                order_material_id=row.id, active=True,
            ).all()] if row is not None else []
        for aid in requested_assets:
            key = aid.casefold()
            if key in seen_asset_keys:
                abort(400, description=f"Duplicate Asset ID {aid} is not allowed within the same Work Order")
            seen_asset_keys.add(key)
        required_assets = _required_asset_count(consumption_value)
        if consumption_value <= 0.0001 and requested_assets:
            abort(400, description=(
                f"Asset IDs cannot be recorded when consumption is zero for {label}. "
                "Remove all Asset IDs before saving."
            ))
        if len(requested_assets) > required_assets:
            abort(400, description=(
                f"Consumption {consumption_value:g} allows only {required_assets} Asset ID"
                f"{'s' if required_assets != 1 else ''} for {label}; remove "
                f"{len(requested_assets) - required_assets} excess Asset ID"
                f"{'s' if len(requested_assets) - required_assets != 1 else ''} before saving"
            ))
        resolved.append({
            "item": item,
            "row": row,
            "is_new": is_new,
            "consumption": consumption_value,
            "assets": list(requested_assets),
            "label": label,
        })

    # Cross-check duplicate Asset IDs against other rows in the same order (excluding rows in this save).
    incoming_row_ids = {p["row"].id for p in resolved if p["row"] is not None and p["row"].id}
    other_assets = OrderMaterialAsset.query.filter_by(order_id=order.id, active=True).all()
    existing_asset_owner = {}
    for asset in other_assets:
        if asset.order_material_id in incoming_row_ids:
            continue
        existing_asset_owner.setdefault((asset.asset_id or "").strip().casefold(), asset)
    for pending in resolved:
        for aid in pending["assets"]:
            if aid.casefold() in existing_asset_owner:
                abort(400, description=(
                    f"Asset ID {aid} is already recorded against another material in this work order"
                ))

    # Phase 2: apply changes.
    created = 0
    updated = 0
    for pending in resolved:
        item = pending["item"]
        row = pending["row"]
        is_new = pending["is_new"]
        if is_new:
            row = OrderMaterial(order_id=order.id)
            db.session.add(row)
            created += 1
            if description_only:
                flags = list(item["flags"] or [])
                if "unmatched_description" not in flags and "ambiguous_code" not in flags:
                    flags.append("unmatched_description")
                item["flags"] = flags
                item["confidence"] = "low"
        else:
            updated += 1
        row.extract_job_id = job.id if job else (item.get("extract_job_id") or row.extract_job_id)
        row.kind = item.get("kind") or kind
        if description_only and not is_new:
            detail = item["material_description"] or item["description"]
            if detail:
                row.material_description = detail
            if item["material_code"] and not row.material_code:
                row.material_code = item["material_code"]
            flags = list(item["flags"] or [])
            if not (row.description or "").strip() and "unmatched_description" not in flags and "ambiguous_code" not in flags:
                flags.append("unmatched_description")
            row.flags_json = json.dumps(flags)
            if item["confidence"]:
                row.confidence = item["confidence"]
            if "unmatched_description" in flags or "ambiguous_code" in flags:
                row.confidence = "low"
        else:
            row.catalog_id = item["catalog_id"] or row.catalog_id
            row.table_index = item["table_index"]
            row.row_index = item["row_index"]
            row.serial_no = item["serial_no"] or row.serial_no
            row.material_code = item["material_code"] or row.material_code
            if item["description"]:
                row.description = item["description"]
            if item["material_description"] or not description_only:
                row.material_description = item["material_description"]
            row.hsn_sac = item["hsn_sac"] or row.hsn_sac
            row.unit = item["unit"] or row.unit
            row.quantity = item["quantity"] if item["quantity"] is not None else row.quantity
            row.total_quantity = item["total_quantity"] if item["total_quantity"] is not None else row.total_quantity
            row.unit_rate = item["unit_rate"] if item["unit_rate"] is not None else row.unit_rate
            row.basic_amount = item["basic_amount"] if item["basic_amount"] is not None else row.basic_amount
            row.cgst = item["cgst"] if item["cgst"] is not None else row.cgst
            row.sgst = item["sgst"] if item["sgst"] is not None else row.sgst
            row.igst = item["igst"] if item["igst"] is not None else row.igst
            row.other_charges = item["other_charges"] if item["other_charges"] is not None else row.other_charges
            row.calculated_total = item["calculated_total"] if item["calculated_total"] is not None else row.calculated_total
            if item["calculated_total"] is not None:
                row.total_amount = item["calculated_total"]
            elif item["total_amount"] is not None:
                row.total_amount = item["total_amount"]
            row.remarks = item["remarks"] or row.remarks
            for key in ("req_no", "project_id", "order_no", "network_number", "po_number", "reservation_number"):
                if key in item:
                    setattr(row, key, item[key])
            if item.get("has_approved_quantity"):
                row.approved_quantity = item.get("approved_quantity")
            if item.get("has_consumption"):
                row.consumption = 0.0 if item.get("consumption") in (None, "") else item.get("consumption")
            row.source = item["source"]
            row.confidence = item["confidence"]
            row.flags_json = json.dumps(item["flags"])
            row.dedupe_key = item["dedupe_key"] or row.dedupe_key
        # Actually sync assets; for description_only updates still ensure consumption persisted
        if pending["consumption"] is not None and (not is_new or item.get("has_consumption")):
            row.consumption = round(float(pending["consumption"]), 4)
        db.session.flush()
        sync_material_assets(
            order, row, pending["assets"], pending["consumption"], actor_name(),
            material_label=pending["label"], skip_conflicts=True,
        )

    removed = 0
    if replace:
        incoming_row_ids = {p["row"].id for p in resolved if p["row"] is not None}
        linked_ids = {r.id for r in existing if r.id and r.id not in incoming_row_ids}
        receipt_links = set()
        return_links = set()
        if linked_ids:
            receipt_links = {
                mid for (mid,) in db.session.query(MaterialReceiptLine.order_material_id)
                .filter(MaterialReceiptLine.order_material_id.in_(list(linked_ids))).distinct().all()
                if mid
            }
            return_links = {
                mid for (mid,) in db.session.query(MaterialReturn.order_material_id)
                .filter(MaterialReturn.order_material_id.in_(list(linked_ids))).distinct().all()
                if mid
            }
        for row in existing:
            if row.id in seen_ids or (row.dedupe_key and row.dedupe_key in seen_keys):
                continue
            if keep_manual and row.source == "Manual":
                continue
            if row.id in receipt_links or row.id in return_links:
                abort(400, description=(
                    f"Cannot remove {(row.material_code or row.material_description or row.description or 'a material')} "
                    "because it already has receipts or returns. Edit the quantity instead."
                ))
            OrderMaterialAsset.query.filter_by(order_material_id=row.id).delete(synchronize_session=False)
            db.session.delete(row)
            removed += 1
    return {"created": created, "updated": updated, "removed": removed, "total": len(incoming)}

@app.post("/api/extract-jobs")
@auth_required
def create_extract_job():
    if "file" not in request.files:
        return jsonify({"error": "No file was provided"}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"error": "No file selected"}), 400
    ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
    if ext not in EXTRACT_EXTENSIONS:
        return jsonify({"error": "Upload a PDF, image (JPG, JPEG, PNG), or Excel file (.xlsx, .xls)"}), 400
    data = f.read()
    if len(data) > MAX_FILE_BYTES:
        return jsonify({"error": "File exceeds the 10 MB limit"}), 400
    if ext == "pdf" and not data.startswith(b"%PDF"):
        return jsonify({"error": "The uploaded file is not a valid PDF"}), 400
    if ext == "xlsx" and data[:2] != b"PK":
        return jsonify({"error": "The uploaded file is not a valid Excel workbook"}), 400
    order_id = request.form.get("order_id") or None
    kind = (request.form.get("kind") or "material_service").strip()
    sheet_name = (request.form.get("sheet") or "").strip() or None
    if kind not in ("material_service", "material_description"):
        return jsonify({"error": "Unknown extract type. Use material_service or material_description."}), 400
    if order_id:
        db.get_or_404(WorkOrder, int(order_id))
    digest = extract_mod.file_hash(data)
    existing = OrderExtractJob.query.filter_by(
        file_hash=digest, order_id=int(order_id) if order_id else None, kind=kind,
    ).order_by(OrderExtractJob.id.desc()).first()
    category = "Material Description" if kind == "material_description" else "Material / Service"
    att = store_upload(f, data, category, int(order_id) if order_id else None)
    try:
        result = extract_mod.extract_document(
            data, f.filename, f.mimetype or "", kind=kind, sheet_name=sheet_name,
        )
        for row in result.get("materials") or []:
            cat = match_catalog(row.get("material_code"), row.get("description"))
            if cat:
                row["catalog_id"] = cat.id
                row["catalog_name"] = cat.name
                row["catalog_unit"] = cat.unit
                row["catalog_rate"] = cat.rate
    except Exception as exc:
        result = {
            "method": "failed", "page_count": 0, "fields": extract_mod.empty_order_fields(),
            "materials": [], "tables": [], "warnings": [f"Extraction failed: {exc}"], "pages": [],
        }
    job = OrderExtractJob(
        order_id=int(order_id) if order_id else None,
        attachment_id=att.id,
        status="failed" if result.get("method") == "failed" else "ready",
        method=result.get("method") or "",
        page_count=result.get("page_count") or 0,
        file_hash=digest,
        original_name=f.filename,
        mime_type=f.mimetype or "",
        kind=kind,
        extracted_json=json.dumps(result),
        warnings_json=json.dumps(result.get("warnings") or []),
        error_message="" if result.get("method") != "failed" else (result.get("warnings") or ["Extraction failed"])[0],
    )
    db.session.add(job)
    db.session.flush()
    audit("extract-job", job.id, "create", f.filename)
    db.session.commit()
    payload = job.to_dict(include_payload=True)
    if existing and existing.id != job.id:
        payload["duplicate_of"] = existing.id
        payload.setdefault("warnings", []).append(
            "This document was uploaded before. Confirming will update matching material rows instead of duplicating them."
        )
    return jsonify(payload), 201


@app.get("/api/extract-jobs/<int:jid>")
@auth_required
def get_extract_job(jid):
    job = db.get_or_404(OrderExtractJob, jid)
    return jsonify(job.to_dict(include_payload=True))


@app.get("/api/extract-jobs/<int:jid>/file")
@auth_required
def get_extract_job_file(jid):
    job = db.get_or_404(OrderExtractJob, jid)
    if not job.attachment_id:
        abort(404)
    att, path = get_attachment_file(job.attachment_id)
    return send_file(path, mimetype=att.mime_type or None, as_attachment=False,
                     download_name=att.original_name)


@app.post("/api/extract-jobs/<int:jid>/sheet")
@auth_required
def reparse_extract_job_sheet(jid):
    job = db.get_or_404(OrderExtractJob, jid)
    data = request.get_json(silent=True) or {}
    sheet_name = (data.get("sheet") or "").strip() or None
    if not job.attachment_id:
        return jsonify({"error": "This extract has no stored file"}), 400
    att, path = get_attachment_file(job.attachment_id)
    raw = path.read_bytes()
    kind = job.kind or "material_service"
    try:
        result = extract_mod.extract_document(
            raw, job.original_name, job.mime_type or "", kind=kind, sheet_name=sheet_name,
        )
        for row in result.get("materials") or []:
            cat = match_catalog(row.get("material_code"), row.get("description"))
            if cat:
                row["catalog_id"] = cat.id
                row["catalog_name"] = cat.name
                row["catalog_unit"] = cat.unit
                row["catalog_rate"] = cat.rate
    except Exception as exc:
        return jsonify({"error": f"Could not read worksheet: {exc}"}), 400
    job.extracted_json = json.dumps(result)
    job.warnings_json = json.dumps(result.get("warnings") or [])
    job.method = result.get("method") or job.method
    job.page_count = result.get("page_count") or job.page_count
    job.status = "failed" if result.get("method") == "failed" else "ready"
    job.error_message = "" if job.status != "failed" else (result.get("warnings") or ["Could not read worksheet"])[0]
    db.session.commit()
    return jsonify(job.to_dict(include_payload=True))


@app.get("/api/orders/<int:oid>/extract-jobs")
@auth_required
def list_order_extract_jobs(oid):
    db.get_or_404(WorkOrder, oid)
    jobs = OrderExtractJob.query.filter_by(order_id=oid).order_by(OrderExtractJob.id.desc()).all()
    return jsonify([j.to_dict() for j in jobs])


@app.post("/api/extract-jobs/<int:jid>/commit")
@auth_required
def commit_extract_job(jid):
    job = db.get_or_404(OrderExtractJob, jid)
    data = request.get_json(silent=True) or {}
    fields = data.get("fields") or {}
    materials = data.get("materials") or []
    create_new = bool(data.get("create_order"))
    order_id = data.get("order_id") or job.order_id
    kind = job.kind or "material_service"
    excel_job = (job.method or "").startswith("excel")
    description_only = kind == "material_description" and not excel_job

    if create_new or not order_id:
        order_date = parse_date(fields.get("order_date"), "Order date") if fields.get("order_date") else date.today()
        number = allocate_work_order_number(order_date)
        o = WorkOrder(order_number=number, order_date=order_date, status=fields.get("status") or "Open")
        db.session.add(o)
        db.session.flush()
    else:
        o = db.get_or_404(WorkOrder, int(order_id))

    if not description_only and not excel_job:
        apply_order_from_payload(o, {"fields": fields})
    if job.attachment_id:
        att = db.session.get(Attachment, job.attachment_id)
        if att:
            att.order_id = o.id
            att.category = "Material Description" if kind == "material_description" else "Material / Service"
            if not o.pdf_attachment_id and (att.mime_type or "").lower().find("pdf") >= 0:
                o.pdf_attachment_id = att.id
    job.order_id = o.id
    job.reviewed_json = json.dumps({"fields": fields, "materials": materials, "kind": kind})
    replace = bool(data.get("replace_extracted", kind != "material_description" or excel_job))
    stats = persist_order_materials(
        o, materials, job, replace=replace, kind=kind, independent=excel_job,
    )
    if kind == "material_description":
        db.session.flush()
        stamp_description_refs_from_order(o, materials)
    job.status = "committed"
    job.committed_at = datetime.utcnow()
    o.extract_job_id = job.id
    audit("order", o.id, "extract-commit", f"{o.order_number} · {stats['total']} materials")
    db.session.commit()
    return jsonify({
        "order": o.to_dict(extra={**order_costs(o), "pdf": order_pdf(o)}),
        "job": job.to_dict(),
        "materials": [m.to_dict() for m in OrderMaterial.query.filter_by(order_id=o.id)
                      .order_by(OrderMaterial.table_index, OrderMaterial.row_index, OrderMaterial.id)],
        "stats": stats,
    })


INACTIVE_ORDER_STATUSES = ("Cancelled",)
ORDER_MATERIAL_REGISTER_KIND = "material_description"


def serialize_order_material_row(row):
    item = row.to_dict()
    o = row.order
    if o:
        item["order_number"] = o.order_number
        item["project_name"] = o.project_name or ""
        item["client_name"] = o.client_name or ""
        item["division_id"] = o.division_id
        item["division_name"] = o.division.name if o.division else ""
        item["supply_id"] = o.supply_id
        item["substation_id"] = o.substation_id
        item["site_label"] = org_site_label(o)
        item["order_date"] = o.order_date.isoformat() if o.order_date else None
        item["order_status"] = o.status
        item["store_name"] = o.store_name or ""
    else:
        item["order_number"] = ""
        item["project_name"] = ""
        item["client_name"] = ""
        item["division_id"] = None
        item["division_name"] = ""
        item["supply_id"] = None
        item["substation_id"] = None
        item["site_label"] = "Not Applicable"
        item["order_date"] = None
        item["order_status"] = ""
        item["store_name"] = ""
    return item


def query_order_material_register(args=None):
    args = args or {}
    q = OrderMaterial.query.join(WorkOrder, OrderMaterial.order_id == WorkOrder.id)
    q = q.filter(~WorkOrder.status.in_(list(INACTIVE_ORDER_STATUSES)))
    kind = args.get("kind")
    if kind is None:
        kind = ORDER_MATERIAL_REGISTER_KIND
    if kind:
        q = q.filter(OrderMaterial.kind == kind)
    if args.get("search"):
        term = f"%{args['search']}%"
        q = q.filter(db.or_(
            OrderMaterial.description.ilike(term),
            OrderMaterial.material_description.ilike(term),
            OrderMaterial.material_code.ilike(term),
            WorkOrder.order_number.ilike(term),
        ))
    if args.get("order_number"):
        q = q.filter(WorkOrder.order_number.ilike(f"%{args['order_number']}%"))
    if args.get("material_code"):
        q = q.filter(OrderMaterial.material_code.ilike(f"%{args['material_code']}%"))
    if args.get("description"):
        term = f"%{args['description']}%"
        q = q.filter(db.or_(
            OrderMaterial.material_description.ilike(term),
            OrderMaterial.description.ilike(term),
        ))
    if args.get("division_id"):
        q = q.filter(WorkOrder.division_id == int(args["division_id"]))
    if args.get("supply_id"):
        q = q.filter(WorkOrder.supply_id == int(args["supply_id"]))
    if args.get("substation_id"):
        q = q.filter(WorkOrder.substation_id == int(args["substation_id"]))
    if args.get("from_date"):
        q = q.filter(WorkOrder.order_date >= parse_date(args["from_date"], "From date"))
    if args.get("to_date"):
        q = q.filter(WorkOrder.order_date <= parse_date(args["to_date"], "To date"))
    return q.order_by(
        db.case((WorkOrder.order_date.is_(None), 1), else_=0),
        WorkOrder.order_date.desc(),
        WorkOrder.id.desc(),
        OrderMaterial.row_index,
        OrderMaterial.id,
    ).limit(5000).all()


def serialize_order_material_register(rows):
    result = [serialize_order_material_row(r) for r in rows]
    received_map = receipt_progress_map([r.id for r in rows])
    returned_map = return_progress_map([r.id for r in rows])
    return [apply_receipt_progress(item, received_map, returned_map) for item in result]


@app.get("/api/order-materials")
@auth_required
def list_all_order_materials():
    rows = query_order_material_register(request.args)
    return jsonify(serialize_order_material_register(rows))


def _order_material_line_name(item):
    return (
        item.get("material_description")
        or item.get("description")
        or item.get("material_code")
        or "Untitled material"
    )


def filter_order_material_register_items(items, args):
    """Mirror the Order Material page filters exactly so the Excel export matches the view."""
    args = args or {}
    order_number = (args.get("order_number") or "").strip().lower()
    material_code = (args.get("material_code") or "").strip().lower()
    description = (args.get("description") or "").strip().lower()
    search = (args.get("search") or "").strip().lower()
    from_date = (args.get("from_date") or "").strip()
    to_date = (args.get("to_date") or "").strip()
    division_id = (args.get("division_id") or "").strip()
    supply_id = (args.get("supply_id") or "").strip()
    substation_id = (args.get("substation_id") or "").strip()
    out = []
    for item in items or []:
        if division_id and str(item.get("division_id") or "") != division_id:
            continue
        if supply_id and str(item.get("supply_id") or "") != supply_id:
            continue
        if substation_id and str(item.get("substation_id") or "") != substation_id:
            continue
        if order_number and order_number not in str(item.get("order_number") or "").lower():
            continue
        if material_code and material_code not in str(item.get("material_code") or "").lower():
            continue
        if description:
            desc_text = f"{item.get('material_description') or ''} {item.get('description') or ''}".lower()
            if description not in desc_text:
                continue
        order_date = item.get("order_date")
        if from_date and (not order_date or order_date < from_date):
            continue
        if to_date and (not order_date or order_date > to_date):
            continue
        if search:
            hay = " ".join(str(x or "") for x in (
                _order_material_line_name(item),
                item.get("material_code"),
                item.get("unit"),
                item.get("order_number"),
                item.get("project_name"),
                item.get("client_name"),
                item.get("division_name"),
                item.get("site_label"),
            )).lower()
            if search not in hay:
                continue
        out.append(item)
    return out


def _order_material_num(value):
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _order_material_round(value, digits=3):
    if value is None:
        return None
    rounded = round(float(value), digits)
    return 0.0 if rounded == 0 else rounded


def _order_material_pending(item):
    approved = _order_material_num(item.get("approved_quantity"))
    if approved is None:
        return None
    issued = _order_material_num(item.get("received_quantity")) or 0.0
    return _order_material_round(approved - issued, 3)


@app.get("/api/order-materials/export")
@auth_required
def export_order_materials():
    rows = query_order_material_register(request.args)
    items = filter_order_material_register_items(
        serialize_order_material_register(rows), request.args
    )
    data = []
    for idx, item in enumerate(items, start=1):
        approved = _order_material_num(item.get("approved_quantity"))
        issued = _order_material_num(item.get("received_quantity"))
        pending = _order_material_pending(item)
        data.append([
            str(item.get("serial_no") or idx),
            str(item.get("po_number") or ""),
            str(item.get("project_id") or item.get("order_no") or item.get("order_number") or ""),
            str(item.get("req_no") or ""),
            str(item.get("material_code") or ""),
            str(_order_material_line_name(item)),
            _order_material_round(item.get("quantity"), 3),
            _order_material_round(approved, 3),
            _order_material_round(issued, 3),
            pending,
            str(item.get("unit") or ""),
            str(item.get("store_name") or item.get("division_name") or ""),
        ])
    buf = build_order_material_workbook(data)
    filename = f"Order_Material_{date.today().isoformat()}.xlsx"
    return send_file(
        buf,
        as_attachment=True,
        download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.get("/api/inventory-lots")
@auth_required
def list_inventory_lots():
    lots = build_inventory_lots(
        code=request.args.get("material_code") or request.args.get("code"),
        name=request.args.get("name"),
        exclude_assignment_id=request.args.get("exclude_assignment_id"),
        exclude_material_id=request.args.get("exclude_material_id"),
        source_type=(request.args.get("source_type") or "").strip().lower() or None,
        source_id=request.args.get("source_id"),
    )
    grouped = str(request.args.get("grouped") or "").strip().lower() in ("1", "true", "yes")
    return jsonify(consolidate_inventory_lots(lots) if grouped else lots)


def _lot_matches_work_order(lot, term):
    needle = (term or "").strip().lower()
    if not needle:
        return True
    return needle in (lot.get("order_number") or "").lower()


def _lot_matches_material_search(lot, term):
    needle = (term or "").strip().lower()
    if not needle:
        return True
    hay = f"{lot.get('material_code') or ''} {lot.get('name') or ''}"
    return needle in hay.lower()


def _lot_matches_org_filters(lot, args):
    division_id = (args.get("division_id") or "").strip()
    supply_id = (args.get("supply_id") or "").strip()
    substation_id = (args.get("substation_id") or "").strip()
    if division_id and str(lot.get("division_id") or "") != division_id:
        return False
    if supply_id and str(lot.get("supply_id") or "") != supply_id:
        return False
    if substation_id and str(lot.get("substation_id") or "") != substation_id:
        return False
    return True


def filter_material_movement_groups(lots, args):
    work_order = (args.get("work_order") or args.get("order_number") or "").strip()
    search = (args.get("search") or args.get("q") or "").strip()
    source = (args.get("source_type") or args.get("source") or "").strip().lower()
    filtered = [
        lot for lot in (lots or [])
        if _lot_matches_work_order(lot, work_order)
        and _lot_matches_material_search(lot, search)
        and _lot_matches_org_filters(lot, args)
    ]
    groups = consolidate_inventory_lots(filtered)
    if source == "order":
        groups = [g for g in groups if float(g.get("order_quantity") or 0) > 0]
    elif source in ("purchased", "purchase"):
        groups = [g for g in groups if float(g.get("purchased_quantity") or 0) > 0]
    elif source == "stock":
        groups = [g for g in groups if float(g.get("stock_quantity") or 0) > 0]
    return groups


@app.get("/api/inventory-lots/export")
@auth_required
def export_inventory_lots():
    lots = build_inventory_lots()
    groups = filter_material_movement_groups(lots, request.args)
    work_order = (request.args.get("work_order") or request.args.get("order_number") or "").strip()
    search = (request.args.get("search") or request.args.get("q") or "").strip()
    source = (request.args.get("source_type") or request.args.get("source") or "").strip().lower() or "all"
    source_label = {
        "order": "Order Material",
        "purchased": "Purchased Material",
        "purchase": "Purchased Material",
        "stock": "Stock",
    }.get(source, "All")
    meta = {
        **company_meta(),
        "generated": datetime.now().strftime("%d-%m-%Y %H:%M"),
        "work_order": work_order or "All",
        "search": search,
        "source_filter": source_label,
    }
    buf = build_material_movement_workbook(groups, meta)
    filename = f"Material_Movement_Report_{date.today().isoformat()}.xlsx"
    return send_file(
        buf,
        as_attachment=True,
        download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.get("/api/material-consumptions")
@auth_required
def list_material_consumptions():
    q = MaterialConsumption.query
    assignment_id = _parse_optional_int(request.args.get("assignment_id"))
    if assignment_id:
        q = q.filter(MaterialConsumption.assignment_id == assignment_id)
    code = (request.args.get("material_code") or request.args.get("code") or "").strip()
    if code:
        q = q.filter(db.func.upper(MaterialConsumption.material_code) == code.upper())
    source_type = (request.args.get("source_type") or "").strip().lower()
    if source_type:
        q = q.filter(MaterialConsumption.source_type == source_type)
    txn_type = (request.args.get("transaction_type") or "").strip().lower()
    if txn_type:
        q = q.filter(MaterialConsumption.transaction_type == txn_type)
    search = (request.args.get("search") or "").strip()
    if search:
        term = f"%{search}%"
        q = q.filter(db.or_(
            MaterialConsumption.transaction_number.ilike(term),
            MaterialConsumption.assignment_code.ilike(term),
            MaterialConsumption.material_code.ilike(term),
            MaterialConsumption.material_name.ilike(term),
        ))
    rows = q.order_by(MaterialConsumption.id.desc()).limit(2000).all()
    return jsonify([row.to_dict() for row in rows])


@app.get("/api/orders/<int:oid>/materials")
@auth_required
def list_order_materials(oid):
    db.get_or_404(WorkOrder, oid)
    rows = OrderMaterial.query.filter_by(order_id=oid).order_by(
        OrderMaterial.table_index, OrderMaterial.row_index, OrderMaterial.id).all()
    received_map = receipt_progress_map([r.id for r in rows])
    returned_map = return_progress_map([r.id for r in rows])
    return jsonify([apply_receipt_progress(r.to_dict(), received_map, returned_map) for r in rows])


@app.post("/api/orders/<int:oid>/materials")
@auth_required
def create_order_material(oid):
    o = db.get_or_404(WorkOrder, oid)
    data = request.get_json(silent=True) or {}
    data["source"] = data.get("source") or "Manual"
    data["confidence"] = data.get("confidence") or "high"
    stats = persist_order_materials(o, [data], None, replace=False)
    db.session.commit()
    rows = OrderMaterial.query.filter_by(order_id=oid).order_by(OrderMaterial.id.desc()).first()
    audit("order-material", rows.id if rows else o.id, "create", data.get("description") or data.get("material_code") or "")
    db.session.commit()
    return jsonify(rows.to_dict() if rows else {"stats": stats}), 201


@app.put("/api/orders/<int:oid>/materials/<int:mid>")
@auth_required
def update_order_material(oid, mid):
    o = db.get_or_404(WorkOrder, oid)
    row = db.get_or_404(OrderMaterial, mid)
    if row.order_id != oid:
        abort(404)
    data = request.get_json(silent=True) or {}
    data["id"] = mid
    kind = data.get("kind") or row.kind or "material_service"
    persist_order_materials(o, [data], None, replace=False, kind=kind, independent=True)
    db.session.commit()
    return jsonify(row.to_dict())


@app.delete("/api/orders/<int:oid>/materials/<int:mid>")
@auth_required
def delete_order_material(oid, mid):
    db.get_or_404(WorkOrder, oid)
    row = db.get_or_404(OrderMaterial, mid)
    if row.order_id != oid:
        abort(404)
    OrderMaterialAsset.query.filter_by(order_material_id=row.id).delete(synchronize_session=False)
    db.session.delete(row)
    db.session.commit()
    return jsonify({"message": "Material row removed"})


def ordered_qty(row):
    if row is None:
        return 0
    if isinstance(row, dict):
        qty = row.get("quantity")
        total = row.get("total_quantity")
    else:
        qty = row.quantity
        total = row.total_quantity
    if qty is not None:
        return float(qty)
    return float(total or 0)


def approved_qty(row):
    if row is None:
        return 0.0
    if isinstance(row, dict):
        approved = row.get("approved_quantity")
    else:
        approved = getattr(row, "approved_quantity", None)
    if approved in (None, ""):
        return 0.0
    return float(approved)


def line_amount_value(row):
    if row is None:
        return None
    if isinstance(row, dict):
        for key in ("total_amount", "basic_amount", "calculated_total"):
            if row.get(key) not in (None, ""):
                return float(row.get(key))
        return None
    for value in (row.total_amount, row.basic_amount, row.calculated_total):
        if value is not None:
            return float(value)
    return None


def derive_unit_rate(rate, qty=None, amount=None):
    if rate is not None:
        return rate
    quantity = float(qty or 0)
    if amount is None:
        return None
    if quantity > 0:
        return round(float(amount) / quantity, 2)
    if float(amount) == 0:
        return 0.0
    return None


def effective_unit_rate(rate, linked=None, raw=None):
    if rate is not None:
        return rate
    qty = None
    amount = None
    if linked is not None:
        if getattr(linked, "unit_rate", None) is not None:
            return linked.unit_rate
        qty = ordered_qty(linked)
        amount = line_amount_value(linked)
    if raw:
        if qty in (None, 0):
            qty = optional_num(raw.get("quantity"), "Quantity")
        if amount is None:
            amount = optional_money(raw.get("total_amount"), "Amount")
            if amount is None:
                amount = optional_money(raw.get("basic_amount"), "Amount")
    return derive_unit_rate(None, qty, amount)


def receipt_status_for(ordered, received):
    ordered = round(float(ordered or 0), 4)
    received = round(float(received or 0), 4)
    if ordered <= 0:
        if received > 0:
            return "Received"
        return "Not Received"
    if received <= 0:
        return "Not Received"
    if received + 0.0001 >= ordered:
        return "Fully Received"
    return "Partially Received"


def receipt_progress_map(material_ids):
    ids = [mid for mid in (material_ids or []) if mid]
    if not ids:
        return {}
    rows = db.session.query(
        MaterialReceiptLine.order_material_id,
        db.func.coalesce(db.func.sum(MaterialReceiptLine.quantity), 0),
        db.func.coalesce(db.func.sum(MaterialReceiptLine.total_amount), 0),
    ).filter(MaterialReceiptLine.order_material_id.in_(ids)).group_by(
        MaterialReceiptLine.order_material_id
    ).all()
    return {mid: {"qty": float(qty or 0), "amount": float(amount or 0)} for mid, qty, amount in rows}


def return_progress_map(material_ids):
    ids = [mid for mid in (material_ids or []) if mid]
    if not ids:
        return {}
    rows = db.session.query(
        MaterialReturn.order_material_id,
        db.func.coalesce(db.func.sum(MaterialReturn.quantity), 0),
        db.func.coalesce(db.func.sum(MaterialReturn.total_amount), 0),
    ).filter(MaterialReturn.order_material_id.in_(ids)).group_by(
        MaterialReturn.order_material_id
    ).all()
    return {mid: {"qty": float(qty or 0), "amount": float(amount or 0)} for mid, qty, amount in rows}


def apply_receipt_progress(item, received_map=None, returned_map=None):
    data = dict(item or {})
    mid = data.get("id")
    progress = (received_map or {}).get(mid) or {"qty": 0, "amount": 0}
    returned = (returned_map or {}).get(mid) or {"qty": 0, "amount": 0}
    ordered = ordered_qty(data)
    approved = approved_qty(data)
    received = round(float(progress.get("qty") or 0), 4)
    returned_qty = round(float(returned.get("qty") or 0), 4)
    remaining = round(approved - received, 4)
    if data.get("unit_rate") is None:
        derived = derive_unit_rate(None, ordered, line_amount_value(data))
        if derived is not None:
            data["unit_rate"] = derived
    consumption = round(float(data.get("consumption") or 0), 4)
    data["received_quantity"] = received
    data["remaining_quantity"] = remaining
    data["remaining_to_receive"] = remaining
    data["received_amount"] = round(float(progress.get("amount") or 0), 2)
    data["returned_quantity"] = returned_qty
    data["returned_amount"] = round(float(returned.get("amount") or 0), 2)
    data["net_retained_quantity"] = round(received - returned_qty, 4)
    data["available_return_quantity"] = round(max(0.0, received - consumption - returned_qty), 4)
    data["receipt_status"] = receipt_status_for(approved, received)
    return data


MATERIAL_BALANCE_TOL = 0.0005
MATERIAL_STATUS_PRIORITY = ("unreturned", "not_received", "partially_received", "consumption_pending")
MATERIAL_STATUS_META = {
    "unreturned": {"label": "Unreturned Store Material", "tab": "receipts"},
    "not_received": {"label": "Not Received", "tab": "receipts"},
    "partially_received": {"label": "Partially Received", "tab": "receipts"},
    "consumption_pending": {"label": "Consumption Pending", "tab": "materials"},
}


def _row_required_qty(row):
    if getattr(row, "approved_quantity", None) not in (None, ""):
        return approved_qty(row)
    return ordered_qty(row)


def order_material_balance(o, rows=None):
    if rows is None:
        rows = OrderMaterial.query.filter_by(
            order_id=o.id, kind=ORDER_MATERIAL_REGISTER_KIND
        ).order_by(OrderMaterial.table_index, OrderMaterial.row_index, OrderMaterial.id).all()
    ids = [r.id for r in rows if r.id]
    received_map = receipt_progress_map(ids)
    returned_map = return_progress_map(ids)
    tol = MATERIAL_BALANCE_TOL
    total_required = 0.0
    total_issued = 0.0
    total_consumed = 0.0
    total_returned = 0.0
    not_received_count = 0
    not_received_qty = 0.0
    partial_count = 0
    partial_qty = 0.0
    unreturned_count = 0
    unreturned_qty = 0.0
    pending_count = 0
    pending_qty = 0.0
    for r in rows:
        required = float(_row_required_qty(r) or 0)
        issued = float((received_map.get(r.id) or {}).get("qty") or 0)
        returned = float((returned_map.get(r.id) or {}).get("qty") or 0)
        consumed = float(r.consumption or 0)
        total_required += required
        total_issued += issued
        total_consumed += consumed
        total_returned += returned
        if issued <= tol:
            if required > tol:
                not_received_count += 1
                not_received_qty += required
        elif required > tol and issued < required - tol:
            partial_count += 1
            partial_qty += max(0.0, required - issued)
        retained = issued - returned
        gap = retained - consumed
        if gap > tol:
            unreturned_count += 1
            unreturned_qty += gap
            pending_count += 1
            pending_qty += gap
    has_items = bool(rows)
    active = set()
    if has_items:
        if total_issued <= tol:
            active.add("not_received")
        if total_issued > tol and total_required > tol and total_issued < total_required - tol:
            active.add("partially_received")
        if total_issued > tol and total_consumed + tol < total_issued - total_returned:
            active.add("consumption_pending")
        if total_issued - total_consumed - total_returned > tol:
            active.add("unreturned")
    counts = {
        "unreturned": (unreturned_count, unreturned_qty),
        "not_received": (not_received_count, not_received_qty),
        "partially_received": (partial_count, partial_qty),
        "consumption_pending": (pending_count, pending_qty),
    }
    statuses = []
    for key in MATERIAL_STATUS_PRIORITY:
        if key not in active:
            continue
        count, qty = counts.get(key, (0, 0.0))
        statuses.append({
            "key": key,
            "label": MATERIAL_STATUS_META[key]["label"],
            "count": count,
            "quantity": round(qty, 4),
            "tab": MATERIAL_STATUS_META[key]["tab"],
        })
    return {
        "has_items": has_items,
        "total_required": round(total_required, 4),
        "total_issued": round(total_issued, 4),
        "total_consumed": round(total_consumed, 4),
        "total_returned": round(total_returned, 4),
        "unreturned": round(total_issued - total_consumed - total_returned, 4),
        "statuses": statuses,
    }


def _assert_received_covers_returns(order):
    mats = OrderMaterial.query.filter_by(order_id=order.id, kind="material_description").all()
    ids = [m.id for m in mats if m.id]
    rec_map = receipt_progress_map(ids)
    ret_map = return_progress_map(ids)
    for m in mats:
        received = float((rec_map.get(m.id) or {}).get("qty") or 0)
        returned = float((ret_map.get(m.id) or {}).get("qty") or 0)
        if received + 0.0001 < returned:
            label = m.material_code or m.material_description or m.description or "this material"
            abort(400, description=(
                f"Received quantity {received} cannot be less than returned {returned} for {label}"
            ))


INVENTORY_SOURCE_LABELS = {"order": "Order", "purchased": "Purchased", "stock": "Stock"}
ISSUED_STATUSES = ("Issued", "Partially Used", "Completed")


def _parse_optional_int(value):
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def inventory_allocation_map(exclude_assignment_id=None, exclude_material_id=None):
    q = Material.query.join(Assignment, Material.assignment_id == Assignment.id).filter(
        Material.source_type.in_(tuple(INVENTORY_SOURCE_LABELS.keys())),
        Material.source_id.isnot(None),
        Assignment.status != "Cancelled",
    )
    exclude_assignment_id = _parse_optional_int(exclude_assignment_id)
    exclude_material_id = _parse_optional_int(exclude_material_id)
    if exclude_assignment_id:
        q = q.filter(Material.assignment_id != exclude_assignment_id)
    if exclude_material_id:
        q = q.filter(Material.id != exclude_material_id)
    allocated = {}
    for row in q.all():
        key = (row.source_type, int(row.source_id))
        allocated[key] = allocated.get(key, 0.0) + float(row.qty_required or 0)
    return allocated


def inventory_source_label(source_type, source_id, extra=""):
    kind = INVENTORY_SOURCE_LABELS.get(source_type or "", "")
    extra = (extra or "").strip()
    if kind and extra:
        return f"{kind} · {extra}"
    return kind or extra


def material_dict(m):
    data = m.to_dict()
    if not data.get("source_type") and data.get("stock_item_id"):
        data["source_type"] = "stock"
        data["source_id"] = data.get("stock_item_id")
    source_type = data.get("source_type") or ""
    source_id = data.get("source_id")
    extra = ""
    if source_type == "order" and source_id:
        row = db.session.get(OrderMaterial, source_id)
        extra = row.order.order_number if row and row.order else ""
    elif source_type == "purchased" and source_id:
        line = db.session.get(MaterialPurchaseLine, source_id)
        extra = line.purchase.purchase_number if line and line.purchase else ""
    elif source_type == "stock" and source_id:
        item = db.session.get(StockItem, source_id)
        extra = (item.material_code or item.name) if item else ""
    data["source"] = INVENTORY_SOURCE_LABELS.get(source_type, "")
    data["source_label"] = inventory_source_label(source_type, source_id, extra)
    return data


def _lot_matches(code, name, lot_code, lot_name):
    want_code = _normalize_code(code)
    if want_code:
        return _normalize_code(lot_code) == want_code
    want_name = _normalize_desc(name)
    if want_name:
        return _normalize_desc(lot_name) == want_name
    return True


def source_available(source_type, source_id, exclude_assignment_id=None, exclude_material_id=None):
    lots = build_inventory_lots(
        code=None,
        name=None,
        exclude_assignment_id=exclude_assignment_id,
        exclude_material_id=exclude_material_id,
        source_type=source_type,
        source_id=source_id,
    )
    if not lots:
        return None, ""
    lot = lots[0]
    return float(lot.get("available") or 0), lot.get("source_label") or lot.get("source") or ""


def build_inventory_lots(code=None, name=None, exclude_assignment_id=None,
                         exclude_material_id=None, source_type=None, source_id=None):
    exclude_assignment_id = _parse_optional_int(exclude_assignment_id)
    exclude_material_id = _parse_optional_int(exclude_material_id)
    allocated = inventory_allocation_map(exclude_assignment_id, exclude_material_id)
    source_id = _parse_optional_int(source_id)
    lots = []

    if source_type in (None, "", "order"):
        order_rows = serialize_order_material_register(query_order_material_register({}))
        for item in order_rows:
            if source_id and int(item.get("id") or 0) != source_id:
                continue
            lot_name = item.get("material_description") or item.get("description") or item.get("material_code") or "Untitled material"
            if not _lot_matches(code, name, item.get("material_code"), lot_name):
                continue
            qty = float(item.get("quantity") or 0)
            received = float(item.get("received_quantity") or 0)
            returned = float(item.get("returned_quantity") or 0)
            net = float(item.get("net_retained_quantity") or 0)
            approved = float(item.get("approved_quantity") or item.get("quantity") or 0)
            consumption = float(item.get("consumption") or 0)
            net_quantity = float(item.get("net_quantity") or 0)
            remaining = float(item.get("remaining_quantity") or 0)
            used = allocated.get(("order", int(item["id"])), 0.0)
            available = round(max(0.0, net - used), 4)
            rate = item.get("unit_rate")
            lots.append({
                "key": f"order-{item['id']}",
                "source": "Order",
                "source_type": "order",
                "source_id": item["id"],
                "source_label": inventory_source_label("order", item["id"], item.get("order_number") or ""),
                "name": lot_name,
                "material_code": item.get("material_code") or "",
                "unit": item.get("unit") or "",
                "quantity": qty,
                "approved_quantity": approved,
                "consumption": round(consumption, 4),
                "net_quantity": round(net_quantity, 4),
                "received": received,
                "returned": returned,
                "remaining_quantity": remaining,
                "net": net,
                "consumed": round(used, 4),
                "available": available,
                "rate": rate,
                "amount": round(available * float(rate or 0), 2),
                "line_amount": item.get("total_amount"),
                "order_id": item.get("order_id"),
                "order_number": item.get("order_number") or "",
                "assignment_id": None,
                "assignment_code": "",
                "status": item.get("receipt_status") or item.get("order_status") or "",
                "division_id": item.get("division_id"),
                "supply_id": item.get("supply_id"),
                "substation_id": item.get("substation_id"),
                "site_label": item.get("site_label"),
                "division_name": item.get("division_name") or "",
                "project": item.get("project_name") or item.get("client_name") or "",
                "project_name": item.get("project_name") or "",
                "req_no": item.get("req_no") or "",
                "project_id": item.get("project_id") or "",
                "network_number": item.get("network_number") or "",
                "po_number": item.get("po_number") or "",
                "reservation_number": item.get("reservation_number") or "",
                "date": item.get("order_date"),
            })

    if source_type in (None, "", "purchased"):
        purchases = MaterialPurchase.query.order_by(
            MaterialPurchase.purchase_date.desc(), MaterialPurchase.id.desc()
        ).limit(5000).all()
        for purchase in purchases:
            order = purchase.order
            for line in (purchase.lines or []):
                if source_id and int(line.id) != source_id:
                    continue
                lot_name = line.description or line.material_code or "Purchased material"
                if not _lot_matches(code, name, line.material_code, lot_name):
                    continue
                qty = float(line.quantity or 0)
                used = allocated.get(("purchased", int(line.id)), 0.0)
                available = round(max(0.0, qty - used), 4)
                rate = line.unit_rate
                lots.append({
                    "key": f"buy-{line.id}",
                    "source": "Purchased",
                    "source_type": "purchased",
                    "source_id": line.id,
                    "source_label": inventory_source_label("purchased", line.id, purchase.purchase_number or ""),
                    "name": lot_name,
                    "material_code": line.material_code or "",
                    "unit": line.unit or "",
                    "quantity": qty,
                    "received": qty,
                    "returned": 0,
                    "net": qty,
                    "consumed": round(used, 4),
                    "available": available,
                    "rate": rate,
                    "amount": round(available * float(rate or 0), 2),
                    "line_amount": line.total_amount,
                    "order_id": purchase.order_id,
                    "order_number": order.order_number if order else "",
                    "purchase_number": purchase.purchase_number or "",
                    "purchase_date": purchase.purchase_date.isoformat() if purchase.purchase_date else None,
                    "remarks": purchase.remarks or line.remarks or "",
                    "assignment_id": None,
                    "assignment_code": "",
                    "status": "Purchased",
                    "division_id": order.division_id if order else None,
                    "supply_id": order.supply_id if order else None,
                    "substation_id": order.substation_id if order else None,
                    "site_label": org_site_label(order) if order else "Not Applicable",
                    "division_name": order.division.name if order and order.division else "",
                    "project": purchase.purchase_number or (order.order_number if order else ""),
                    "date": purchase.purchase_date.isoformat() if purchase.purchase_date else None,
                })

    if source_type in (None, "", "stock") and stock_enabled():
        stock_rows = StockItem.query.filter_by(active=True).order_by(
            StockItem.stock_date.desc(), StockItem.material_code, StockItem.name
        ).all()
        for item in stock_rows:
            if source_id and int(item.id) != source_id:
                continue
            lot_name = item.name or item.material_code or "Stock item"
            if not _lot_matches(code, name, item.material_code, lot_name):
                continue
            qty = float(item.quantity or 0)
            reserved = 0.0
            for row in Material.query.join(Assignment, Material.assignment_id == Assignment.id).filter(
                Material.source_type == "stock",
                Material.source_id == item.id,
                Assignment.status != "Cancelled",
            ).all():
                if exclude_assignment_id and row.assignment_id == exclude_assignment_id:
                    continue
                if exclude_material_id and row.id == exclude_material_id:
                    continue
                if row.status in ISSUED_STATUSES:
                    continue
                reserved += float(row.qty_required or 0)
            available = round(max(0.0, qty - reserved), 4)
            rate = item.unit_price
            lots.append({
                "key": f"stock-{item.id}",
                "source": "Stock",
                "source_type": "stock",
                "source_id": item.id,
                "source_label": inventory_source_label("stock", item.id, item.material_code or item.name or ""),
                "name": lot_name,
                "material_code": item.material_code or "",
                "unit": item.unit or "",
                "quantity": qty,
                "received": qty,
                "returned": 0,
                "net": qty,
                "consumed": round(reserved, 4),
                "available": available,
                "rate": rate,
                "amount": round(available * float(rate or 0), 2),
                "line_amount": round(qty * float(rate or 0), 2),
                "order_id": None,
                "order_number": "",
                "assignment_id": None,
                "assignment_code": "",
                "status": "Low stock" if qty <= (item.reorder_level or 0) else "In stock",
                "remarks": item.remarks or "",
                "division_id": None,
                "supply_id": None,
                "substation_id": None,
                "site_label": "",
                "division_name": "",
                "project": item.remarks or "",
                "date": item.stock_date.isoformat() if item.stock_date else None,
            })
    return lots


def apply_inventory_source(m, assignment_id=None, extra_used=0, exclude_assignment=False):
    if not m.source_type or not m.source_id:
        return
    if m.source_type not in INVENTORY_SOURCE_LABELS:
        abort(400, description=f"Invalid material source for {m.name}")
    if m.source_type == "stock" and not stock_enabled():
        abort(400, description="Stock management is disabled in Settings.")
    available, label = source_available(
        m.source_type,
        m.source_id,
        exclude_assignment_id=assignment_id if exclude_assignment else None,
        exclude_material_id=m.id,
    )
    if available is None:
        abort(400, description=f"Selected source is not available for {m.name}")
    need = float(m.qty_required or 0) + float(extra_used or 0)
    if need - available > 0.0001:
        source_name = INVENTORY_SOURCE_LABELS.get(m.source_type, label or "this source")
        unit = (m.unit or "").strip()
        abort(400, description=(
            f"Insufficient stock. {source_name} available quantity: {available}{(' ' + unit) if unit else ''}. "
            f"Requested quantity: {need}{(' ' + unit) if unit else ''}."
        ))


def inventory_group_key(lot):
    code = _normalize_code(lot.get("material_code"))
    unit = (lot.get("unit") or "").strip().upper()
    if code:
        return f"code:{code}|{unit}"
    name = _normalize_desc(lot.get("name"))
    return f"name:{name}|{unit}"


def consolidate_inventory_lots(lots):
    groups = {}
    order = []
    for lot in lots or []:
        key = inventory_group_key(lot)
        if key not in groups:
            groups[key] = {
                "key": key,
                "material_code": lot.get("material_code") or "",
                "name": lot.get("name") or "",
                "unit": lot.get("unit") or "",
                "order_quantity": 0.0,
                "purchased_quantity": 0.0,
                "stock_quantity": 0.0,
                "total_available": 0.0,
                "total_amount": 0.0,
                "sources": [],
                "lots": [],
            }
            order.append(key)
        group = groups[key]
        available = round(float(lot.get("available") or 0), 4)
        amount = round(float(lot.get("amount") or 0), 2)
        source_type = lot.get("source_type") or ""
        if source_type == "order":
            group["order_quantity"] = round(group["order_quantity"] + available, 4)
        elif source_type == "purchased":
            group["purchased_quantity"] = round(group["purchased_quantity"] + available, 4)
        elif source_type == "stock":
            group["stock_quantity"] = round(group["stock_quantity"] + available, 4)
        group["total_available"] = round(group["total_available"] + available, 4)
        group["total_amount"] = round(group["total_amount"] + amount, 2)
        if source_type and source_type not in group["sources"]:
            group["sources"].append(source_type)
        if not group["name"] and lot.get("name"):
            group["name"] = lot.get("name")
        if not group["material_code"] and lot.get("material_code"):
            group["material_code"] = lot.get("material_code")
        if not group["unit"] and lot.get("unit"):
            group["unit"] = lot.get("unit")
        group["lots"].append(lot)
    return [groups[key] for key in order]


def record_material_consumption(assignment, material, quantity, transaction_type="consumption"):
    qty = round(float(quantity or 0), 4)
    if qty == 0 or not material or not material.source_type or not material.source_id:
        return None
    row = MaterialConsumption(
        transaction_number=next_code(MaterialConsumption, "transaction_number", "TXN-"),
        assignment_id=assignment.id if assignment else None,
        assignment_code=(assignment.assignment_code if assignment else "") or "",
        material_id=material.id,
        assignment_date=assignment.work_date if assignment else None,
        material_code=material.material_code or "",
        material_name=material.name or "",
        source_type=material.source_type,
        source_id=material.source_id,
        quantity=qty,
        unit=material.unit or "",
        transaction_type=transaction_type,
    )
    db.session.add(row)
    db.session.flush()
    return row


def restore_stock_for_material(material, quantity=None):
    if not material or material.source_type != "stock" or not material.source_id:
        return
    if not stock_enabled():
        return
    if material.status not in ISSUED_STATUSES:
        return
    qty = float(material.qty_used or 0) if quantity is None else float(quantity or 0)
    if qty <= 0:
        return
    item = db.session.get(StockItem, material.source_id or material.stock_item_id)
    if item:
        item.quantity = (item.quantity or 0) + qty


def material_from_snapshot(assignment, row):
    fake = Material(
        assignment_id=assignment.id if assignment else None,
        name=row.get("name") or "",
        material_code=row.get("material_code") or "",
        unit=row.get("unit") or "",
        source_type=row.get("source_type") or "",
        source_id=row.get("source_id"),
        qty_required=row.get("qty_required") or 0,
        qty_used=row.get("qty_used") or 0,
        status=row.get("status") or "Required",
    )
    fake.id = row.get("id")
    return fake


def reverse_assignment_snapshot(assignment, previous=None):
    for row in previous or []:
        qty = float(row.get("qty_required") or 0)
        if qty <= 0 or not row.get("source_type") or not row.get("source_id"):
            continue
        fake = material_from_snapshot(assignment, row)
        restore_stock_for_material(fake)
        record_material_consumption(assignment, fake, qty, "reversal")


def snapshot_assignment_materials(assignment):
    snapshot = []
    for m in list(assignment.materials or []):
        snapshot.append({
            "id": m.id,
            "qty_required": float(m.qty_required or 0),
            "source_type": m.source_type or "",
            "source_id": m.source_id,
            "status": m.status,
            "qty_used": float(m.qty_used or 0),
            "name": m.name or "",
            "material_code": m.material_code or "",
            "unit": m.unit or "",
        })
    return snapshot


def reconcile_assignment_inventory(assignment, previous=None, cancelled=False):
    previous = {row["id"]: row for row in (previous or []) if row.get("id")}
    current_ids = set()
    if cancelled:
        for m in list(assignment.materials or []):
            qty = float(m.qty_required or 0)
            if qty > 0 and m.source_type and m.source_id:
                restore_stock_for_material(m)
                record_material_consumption(assignment, m, qty, "reversal")
        return
    for m in list(assignment.materials or []):
        if not m.id:
            continue
        current_ids.add(m.id)
        qty = float(m.qty_required or 0)
        old = previous.get(m.id)
        if not old:
            if qty > 0 and m.source_type and m.source_id:
                record_material_consumption(assignment, m, qty, "consumption")
            continue
        old_qty = float(old.get("qty_required") or 0)
        old_type = old.get("source_type") or ""
        old_id = old.get("source_id")
        same_source = old_type == (m.source_type or "") and old_id == m.source_id
        if not same_source:
            if old_qty > 0 and old_type and old_id:
                fake = Material(
                    assignment_id=assignment.id,
                    name=old.get("name") or m.name,
                    material_code=old.get("material_code") or m.material_code,
                    unit=old.get("unit") or m.unit,
                    source_type=old_type,
                    source_id=old_id,
                    qty_required=old_qty,
                    qty_used=old.get("qty_used") or 0,
                    status=old.get("status") or m.status,
                )
                fake.id = m.id
                restore_stock_for_material(fake)
                record_material_consumption(assignment, fake, old_qty, "reversal")
            if qty > 0 and m.source_type and m.source_id:
                record_material_consumption(assignment, m, qty, "consumption")
            continue
        delta = round(qty - old_qty, 4)
        if delta > 0.0001:
            record_material_consumption(assignment, m, delta, "consumption")
        elif delta < -0.0001:
            record_material_consumption(assignment, m, abs(delta), "reversal")
    for mid, old in previous.items():
        if mid in current_ids:
            continue
        qty = float(old.get("qty_required") or 0)
        if qty <= 0 or not old.get("source_type") or not old.get("source_id"):
            continue
        fake = Material(
            assignment_id=assignment.id,
            name=old.get("name") or "",
            material_code=old.get("material_code") or "",
            unit=old.get("unit") or "",
            source_type=old.get("source_type"),
            source_id=old.get("source_id"),
            qty_required=qty,
            qty_used=old.get("qty_used") or 0,
            status=old.get("status") or "Required",
        )
        fake.id = mid
        restore_stock_for_material(fake)
        record_material_consumption(assignment, fake, qty, "reversal")


def validate_assignment_inventory(assignment):
    usage = {}
    for m in assignment.materials:
        if not m.source_type or not m.source_id:
            continue
        key = (m.source_type, int(m.source_id))
        usage[key] = usage.get(key, 0.0) + float(m.qty_required or 0)
    seen = set()
    for m in assignment.materials:
        if not m.source_type or not m.source_id:
            continue
        key = (m.source_type, int(m.source_id))
        if key in seen:
            continue
        seen.add(key)
        extra = usage[key] - float(m.qty_required or 0)
        apply_inventory_source(m, assignment.id, extra_used=extra, exclude_assignment=True)


def _normalize_code(value):
    return re.sub(r"\s+", "", str(value or "")).upper()


def _normalize_desc(value):
    return re.sub(r"\s+", " ", str(value or "")).strip().lower()


def _consumption_for_return(order_id, material_code, order_material_id=None):
    q = OrderMaterial.query.filter_by(order_id=order_id, kind="material_description")
    if order_material_id:
        rows = q.filter(OrderMaterial.id == order_material_id).all()
    elif material_code:
        code = _normalize_code(material_code)
        rows = [r for r in q.all() if _normalize_code(r.material_code) == code]
    else:
        rows = []
    return round(sum(float(r.consumption or 0) for r in rows), 4)


def _eligible_return_qty(order_id, material_code, order_material_id=None, extra_returned=0):
    _ordered, received, _remain = _eligible_receipt_qty(order_id, material_code, order_material_id)
    consumption = _consumption_for_return(order_id, material_code, order_material_id)
    prior = MaterialReturn.query.filter_by(order_id=order_id).all()
    if order_material_id:
        returned = sum((r.quantity or 0) for r in prior if r.order_material_id == order_material_id)
    elif material_code:
        code = _normalize_code(material_code)
        returned = sum((r.quantity or 0) for r in prior if _normalize_code(r.material_code) == code)
    else:
        returned = 0
    returned = returned + (extra_returned or 0)
    eligible = round(max(0.0, received - consumption - returned), 4)
    return received, returned, eligible, consumption


def _match_order_material(order_id, material_code, description=""):
    code = _normalize_code(material_code)
    rows = OrderMaterial.query.filter_by(order_id=order_id, kind="material_description").order_by(
        OrderMaterial.row_index, OrderMaterial.id).all()
    if code:
        hits = [r for r in rows if _normalize_code(r.material_code) == code]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            desc = _normalize_desc(description)
            if desc:
                named = [r for r in hits if _normalize_desc(r.material_description or r.description) == desc]
                if len(named) == 1:
                    return named[0]
            return hits[0]
    desc = _normalize_desc(description)
    if desc:
        named = [r for r in rows if _normalize_desc(r.material_description or r.description) == desc]
        if len(named) == 1:
            return named[0]
        if len(named) > 1:
            return named[0]
    return None


def allocate_return_number(value, exclude_ids=None):
    number = (value or "").strip()
    if not number:
        number = next_code(MaterialReturn, "return_number", "SRN-")
    q = MaterialReturn.query.filter(
        db.func.lower(MaterialReturn.return_number) == number.lower(),
        MaterialReturn.return_number != "",
    )
    exclude_ids = [int(x) for x in (exclude_ids or []) if x]
    if exclude_ids:
        q = q.filter(~MaterialReturn.id.in_(exclude_ids))
    if q.first():
        abort(400, description=f"Return number {number} already exists")
    return number


def _return_type(value, linked=None):
    raw = str(value or "").strip().lower()
    if raw in ("scrap", "other", "scrap_other", "scrap-other", "other_material"):
        return "scrap"
    if linked is not None:
        return "original"
    if raw in ("original", "order", "original_order"):
        return "original"
    return "scrap"


def _return_number_conflict(order, number, exclude_ids=None):
    key = str(number or "").strip().lower()
    if not key:
        return False
    exclude = {int(x) for x in (exclude_ids or []) if x}
    query = MaterialReturn.query.filter(
        db.func.lower(MaterialReturn.return_number) == key,
        MaterialReturn.return_number != "",
    )
    if exclude:
        query = query.filter(~MaterialReturn.id.in_(exclude))
    return query.first() is not None


def persist_material_returns(order, rows, return_date, recorded_by, replace=False, existing_ids=None, return_number=None):
    created = []
    batch_qty = {}
    checked_numbers = set()
    keep_ids = set()
    existing_by_id = {}
    if existing_ids:
        for rid in existing_ids:
            row = db.session.get(MaterialReturn, int(rid))
            if row and row.order_id == order.id:
                existing_by_id[row.id] = row
                keep_ids.add(row.id)
    elif replace:
        existing_by_id = {r.id: r for r in MaterialReturn.query.filter_by(order_id=order.id).all()}
    for idx, raw in enumerate(rows or []):
        if raw.get("_deleted"):
            continue
        code = str(raw.get("material_code") or "").strip()
        desc = str(raw.get("description") or raw.get("material_description") or "").strip()
        qty = optional_num(raw.get("quantity"), "Returned quantity")
        rate = optional_money(raw.get("unit_rate"), "Rate")
        total_qty = optional_num(raw.get("total_quantity"), "Total quantity")
        amount = optional_money(raw.get("total_amount"), "Amount")
        if not code and not desc and qty in (None, 0) and rate in (None, 0) and amount in (None, 0):
            continue
        if qty is None:
            abort(400, description=f"Row {idx + 1}: returned quantity is required")
        if qty <= 0:
            abort(400, description=f"Row {idx + 1}: returned quantity must be greater than 0")
        row_id = optional_int(raw.get("id"))
        existing_row = existing_by_id.get(row_id) if row_id else None
        requested_type = raw.get("return_type")
        if not str(requested_type or "").strip() and existing_row is not None:
            requested_type = existing_row.return_type
        linked = None
        if raw.get("order_material_id") not in (None, ""):
            linked = db.session.get(OrderMaterial, int(raw["order_material_id"]))
            if not linked or linked.order_id != order.id:
                abort(400, description=f"Row {idx + 1}: material line does not belong to this order")
            if (linked.kind or "") != "material_description":
                abort(400, description=f"Row {idx + 1}: selected material is not in this order Description of Material")
        return_type = _return_type(requested_type, linked)
        if return_type == "original":
            if linked is None:
                linked = _match_order_material(order.id, code, desc)
            if linked is None or (linked.kind or "") != "material_description":
                abort(400, description=f"Row {idx + 1}: select a material from this order Description of Material")
        else:
            linked = None
        if linked:
            if not code:
                code = linked.material_code or ""
            if not desc:
                desc = linked.material_description or linked.description or ""
            if not str(raw.get("unit") or "").strip():
                raw["unit"] = linked.unit or ""
            if total_qty is None and linked.total_quantity is not None:
                total_qty = linked.total_quantity
        else:
            if not code and not desc:
                abort(400, description=f"Row {idx + 1}: material code or description is required")
        rate = effective_unit_rate(rate, linked, raw) if linked else rate
        amount = None if rate is None else round(float(qty) * float(rate), 2)
        match_code = code or (linked.material_code if linked else "")
        if return_type == "original":
            batch_key = f"original:{linked.id}"
        else:
            normalized = _normalize_code(match_code)
            batch_key = f"scrap:{normalized}" if normalized else f"scrap-desc:{_normalize_desc(desc)}"
        extra_returned = batch_qty.get(batch_key, 0)
        prior_for_row = 0.0
        if existing_row is not None:
            prior_for_row = float(existing_row.quantity or 0)
        if return_type == "original":
            received, already, _eligible, consumption = _eligible_return_qty(
                order.id, match_code, linked.id if linked else None,
            )
            if consumption - received > 0.0001:
                abort(400, description=(
                    f"Row {idx + 1}: consumption {consumption} exceeds received quantity {received} "
                    f"for {code or desc or 'this material'}. Consumed material cannot be returned"
                ))
            if replace:
                already = 0.0
            elif existing_row is not None:
                already = round(max(0.0, already - prior_for_row), 4)
            eligible = round(max(0.0, received - consumption - already - extra_returned), 4)
            if eligible <= 0:
                continue
            if qty - eligible > 0.0001:
                abort(400, description=(
                    f"Row {idx + 1}: returned quantity {qty} exceeds available return quantity {eligible} "
                    f"for {code or desc or 'this material'} (received {received}, consumption {consumption}, "
                    f"already returned {already})"
                ))
        number_for_row = return_number
        raw_number = str(raw.get("return_number") or "").strip()
        if not number_for_row and raw_number:
            number_for_row = raw_number
        if not number_for_row and existing_row is not None:
            number_for_row = existing_row.return_number or ""
        if number_for_row:
            number_key = number_for_row.strip().lower()
            if number_key not in checked_numbers:
                exclude = list(existing_by_id.keys()) + ([existing_row.id] if existing_row is not None else [])
                if _return_number_conflict(order, number_for_row, exclude_ids=exclude):
                    abort(400, description=f"Return number {number_for_row} already exists")
                checked_numbers.add(number_key)
        if existing_row is not None:
            row = existing_row
            keep_ids.add(row.id)
        else:
            row = MaterialReturn(order_id=order.id, recorded_by=recorded_by or "")
            db.session.add(row)
        row.order_material_id = linked.id if linked else None
        row_date = parse_date(raw.get("return_date"), "Return date") if raw.get("return_date") else None
        row.return_date = row_date or return_date
        if number_for_row:
            row.return_number = number_for_row
        elif not (row.return_number or "").strip() and return_type == "original":
            row.return_number = return_number or ""
        row.return_type = return_type
        if return_type == "scrap":
            category = str(raw.get("return_category") or raw.get("category") or "").strip()
            if not category:
                abort(400, description=f"Row {idx + 1}: material category is required for other / scrap material")
            condition = str(raw.get("material_condition") or raw.get("condition") or "").strip() or "Not Specified"
            row.return_category = category
            row.material_condition = condition
        else:
            row.return_category = ""
            row.material_condition = ""
        row.serial_no = str(raw.get("serial_no") or "").strip() or str(idx + 1)
        row.material_code = code
        row.description = desc
        row.unit = str(raw.get("unit") or "").strip()
        row.unit_rate = rate
        row.quantity = qty
        row.total_quantity = total_qty
        row.total_amount = amount
        row.remarks = str(raw.get("remarks") or raw.get("return_note") or "").strip()
        if not row.recorded_by:
            row.recorded_by = recorded_by or ""
        created.append(row)
        batch_qty[batch_key] = batch_qty.get(batch_key, 0) + qty - (prior_for_row if existing_row is not None else 0.0)
    if replace:
        for row in list(existing_by_id.values()):
            if row.id not in keep_ids:
                db.session.delete(row)
    if not created and not replace:
        abort(400, description="Enter at least one return row with a quantity")
    return created


RETURN_TYPE_LABELS = {"original": "Original Order Material", "scrap": "Other / Scrap Material"}
RETURN_CATEGORY_OPTIONS = ["Scrap", "Damaged Material", "Recovered Material", "Unused Material", "Other"]
RETURN_CONDITION_OPTIONS = ["Good", "Usable", "Damaged", "Scrap", "Not Specified"]


def _row_return_type(row):
    kind = row.return_type or ("original" if row.order_material_id else "scrap")
    if row.order_material_id is None and kind == "original" and not ((row.return_category or "").strip() or (row.material_condition or "").strip()):
        return "scrap"
    return kind


def return_type_label(row):
    return RETURN_TYPE_LABELS.get(_row_return_type(row), "Other / Scrap Material")


def _row_consumption(row):
    if not row or not row.order_material_id:
        return 0.0
    material = db.session.get(OrderMaterial, row.order_material_id)
    if not material:
        return 0.0
    return round(float(material.consumption or 0), 4)


def material_return_slip_payload(o, rows, return_number=None):
    company = company_meta()
    rows = sorted(rows or [], key=lambda r: (r.id or 0))
    if not return_number:
        return_number = next((r.return_number for r in rows if (r.return_number or "").strip()), "")
    return {
        **company,
        "return_number": return_number,
        "return_date": rows[0].return_date.isoformat() if rows and rows[0].return_date else "",
        "order_number": o.order_number or "",
        "project_name": o.project_name or "",
        "client_name": order_client_name(o),
        "division_name": o.division.name if o.division else "",
        "site_label": org_site_label(o),
        "recorded_by": next((r.recorded_by for r in rows if (r.recorded_by or "").strip()), ""),
        "total_qty": round(sum(float(r.quantity or 0) for r in rows), 4),
        "rows": [{
            "serial_no": r.serial_no or str(idx),
            "material_code": r.material_code or "",
            "description": r.description or "",
            "unit": r.unit or "",
            "quantity": r.quantity,
            "consumption": _row_consumption(r),
            "return_type_label": return_type_label(r),
            "return_category": r.return_category or "",
            "material_condition": r.material_condition or "",
            "remarks": r.remarks or "",
        } for idx, r in enumerate(rows, start=1)],
        "notes": "Original order materials are validated against received quantity minus consumption and previously returned quantity. Other / scrap materials are recorded as independent returns and are not added to Description of Material.",
    }


@app.get("/api/orders/<int:oid>/returns")
@auth_required
def list_order_returns(oid):
    db.get_or_404(WorkOrder, oid)
    rows = MaterialReturn.query.filter_by(order_id=oid).order_by(
        MaterialReturn.return_date.desc(), MaterialReturn.id.desc()).all()
    return jsonify([r.to_dict() for r in rows])


@app.get("/api/orders/<int:oid>/returns/<int:rid>/pdf")
@auth_required
def download_order_return_pdf(oid, rid):
    o = db.get_or_404(WorkOrder, oid)
    row = db.get_or_404(MaterialReturn, rid)
    if row.order_id != oid:
        abort(404)
    same = []
    if (row.return_number or "").strip():
        same = MaterialReturn.query.filter_by(order_id=oid).filter(
            db.func.lower(MaterialReturn.return_number) == row.return_number.lower()
        ).order_by(MaterialReturn.id.asc()).all()
    payload = material_return_slip_payload(o, same or [row], row.return_number or "")
    buf = build_material_return_pdf(payload)
    stamp = (row.return_date.isoformat() if row.return_date else date.today().isoformat())
    name = f"Material-Return-Slip-{payload['return_number'] or row.id}-{stamp}.pdf"
    return send_file(buf, as_attachment=True, download_name=name, mimetype="application/pdf")


def _lock_order_for_update(order_id):
    order = db.session.query(WorkOrder).filter_by(id=order_id).with_for_update().first()
    if not order:
        abort(404, description="Record not found")
    return order


@app.post("/api/orders/<int:oid>/returns")
@auth_required
def create_order_returns(oid):
    o = _lock_order_for_update(oid)
    data = request.get_json(silent=True) or {}
    rows = data.get("rows")
    if not isinstance(rows, list):
        abort(400, description="Return rows are required")
    return_date = parse_date(data.get("return_date"), "Return date") or date.today()
    return_number = allocate_return_number(data.get("return_number"))
    created = persist_material_returns(
        o, rows, return_date, g.user.username, return_number=return_number,
    )
    db.session.flush()
    audit("material-return", o.id, "create", f"{return_number} · {len(created)} row(s) for {o.order_number}")
    db.session.commit()
    saved = [r.to_dict() for r in created]
    return jsonify({
        "rows": saved,
        "count": len(saved),
        "return_qty": round(sum(r["quantity"] or 0 for r in saved), 4),
        "return_amount": round(sum(r["total_amount"] or 0 for r in saved), 2),
    }), 201


@app.put("/api/orders/<int:oid>/returns/<int:rid>")
@auth_required
def update_order_return(oid, rid):
    o = _lock_order_for_update(oid)
    row = db.get_or_404(MaterialReturn, rid)
    if row.order_id != oid:
        abort(404)
    data = request.get_json(silent=True) or {}
    payload = dict(data)
    payload["id"] = rid
    return_date = parse_date(data.get("return_date"), "Return date") or row.return_date or date.today()
    requested_number = data.get("return_number")
    return_number = allocate_return_number(
        requested_number if requested_number not in (None, "") else (row.return_number or ""),
        exclude_ids=[rid],
    )
    updated = persist_material_returns(
        o, [payload], return_date, g.user.username,
        existing_ids=[rid],
        return_number=return_number,
    )
    db.session.flush()
    audit("material-return", row.id, "update", row.material_code or row.description or "")
    db.session.commit()
    saved = updated[0].to_dict() if updated else row.to_dict()
    return jsonify(saved)


@app.put("/api/orders/<int:oid>/returns")
@auth_required
def replace_order_returns(oid):
    o = _lock_order_for_update(oid)
    data = request.get_json(silent=True) or {}
    rows = data.get("rows")
    if not isinstance(rows, list):
        abort(400, description="Return rows are required")
    return_date = parse_date(data.get("return_date"), "Return date") or date.today()
    existing_ids = [r.id for r in MaterialReturn.query.filter_by(order_id=oid).all()]
    seen_numbers = {}
    for raw in rows or []:
        number = str(raw.get("return_number") or "").strip()
        if not number:
            continue
        key = number.lower()
        if key in seen_numbers:
            continue
        seen_numbers[key] = number
        allocate_return_number(number, exclude_ids=existing_ids)
    updated = persist_material_returns(
        o, rows, return_date, g.user.username, replace=True,
    )
    db.session.flush()
    audit("material-return", o.id, "update", f"{len(updated)} row(s) for {o.order_number}")
    db.session.commit()
    saved = [r.to_dict() for r in updated]
    return jsonify({
        "rows": saved,
        "count": len(saved),
        "return_qty": round(sum(r["quantity"] or 0 for r in saved), 4),
        "return_amount": round(sum(r["total_amount"] or 0 for r in saved), 2),
    })


@app.delete("/api/orders/<int:oid>/returns/<int:rid>")
@auth_required
def delete_order_return(oid, rid):
    db.get_or_404(WorkOrder, oid)
    row = db.get_or_404(MaterialReturn, rid)
    if row.order_id != oid:
        abort(404)
    audit("material-return", row.id, "delete", row.material_code or row.description or "")
    db.session.delete(row)
    db.session.commit()
    return jsonify({"message": "Return row removed"})


@app.get("/api/material-returns")
@auth_required
def list_all_material_returns():
    q = MaterialReturn.query.join(WorkOrder, MaterialReturn.order_id == WorkOrder.id)
    if request.args.get("search"):
        term = f"%{request.args['search']}%"
        q = q.filter(db.or_(
            MaterialReturn.description.ilike(term),
            MaterialReturn.material_code.ilike(term),
            MaterialReturn.return_number.ilike(term),
            WorkOrder.order_number.ilike(term),
        ))
    if request.args.get("order_number"):
        q = q.filter(WorkOrder.order_number.ilike(f"%{request.args['order_number']}%"))
    if request.args.get("division_id"):
        q = q.filter(WorkOrder.division_id == int(request.args["division_id"]))
    rows = q.order_by(MaterialReturn.return_date.desc(), MaterialReturn.id.desc()).limit(5000).all()
    result = []
    for r in rows:
        item = r.to_dict()
        o = r.order
        if o:
            item["division_id"] = o.division_id
            item["division_name"] = o.division.name if o.division else ""
            item["supply_id"] = o.supply_id
            item["substation_id"] = o.substation_id
            item["site_label"] = org_site_label(o)
            item["project_name"] = o.project_name or ""
            item["client_name"] = o.client_name or ""
        result.append(item)
    return jsonify(result)


def _eligible_receipt_qty(order_id, material_code, order_material_id=None, extra_received=0):
    q = OrderMaterial.query.filter_by(order_id=order_id, kind="material_description")
    if order_material_id:
        rows = q.filter(OrderMaterial.id == order_material_id).all()
    elif material_code:
        code = _normalize_code(material_code)
        rows = [r for r in q.all() if _normalize_code(r.material_code) == code]
    else:
        rows = []
    approved = sum(approved_qty(r) for r in rows)
    prior = MaterialReceiptLine.query.join(
        MaterialReceipt, MaterialReceiptLine.receipt_id == MaterialReceipt.id
    ).filter(MaterialReceipt.order_id == order_id).all()
    if order_material_id:
        received = sum((r.quantity or 0) for r in prior if r.order_material_id == order_material_id)
    elif material_code:
        code = _normalize_code(material_code)
        received = sum((r.quantity or 0) for r in prior if _normalize_code(r.material_code) == code)
    else:
        received = 0
    received = received + (extra_received or 0)
    return approved, received, round(approved - received, 4)


def persist_material_receipt(order, data, recorded_by, receipt=None):
    rows = data.get("lines") if isinstance(data.get("lines"), list) else data.get("rows")
    if not isinstance(rows, list):
        abort(400, description="Receipt lines are required")
    receipt_date = parse_date(data.get("receipt_date"), "Receipt date") or date.today()
    receipt_number = (data.get("receipt_number") or "").strip()
    if not receipt_number:
        receipt_number = receipt.receipt_number if receipt and receipt.receipt_number else next_code(
            MaterialReceipt, "receipt_number", "SIN-"
        )
    dup = MaterialReceipt.query.filter(
        db.func.lower(MaterialReceipt.receipt_number) == receipt_number.lower()
    ).first()
    if dup and (receipt is None or dup.id != receipt.id):
        abort(400, description=f"Receipt number {receipt_number} already exists")
    existing_lines = {ln.id: ln for ln in (receipt.lines or [])} if receipt else {}
    keep_ids = set()
    created_lines = []
    batch_qty = {}
    for idx, raw in enumerate(rows or []):
        if raw.get("_deleted"):
            continue
        code = str(raw.get("material_code") or "").strip()
        desc = str(raw.get("description") or raw.get("material_description") or "").strip()
        qty = optional_num(raw.get("quantity") if raw.get("quantity") not in (None, "") else raw.get("receive_now"), "Receive now")
        rate = optional_money(raw.get("unit_rate"), "Rate")
        amount = optional_money(raw.get("total_amount"), "Amount")
        if not code and not desc and qty in (None, 0) and rate in (None, 0) and amount in (None, 0):
            continue
        if qty is None:
            abort(400, description=f"Row {idx + 1}: receive now quantity is required")
        if qty < 0:
            abort(400, description=f"Row {idx + 1}: receive now cannot be negative")
        if qty == 0:
            continue
        linked = None
        if raw.get("order_material_id"):
            linked = db.session.get(OrderMaterial, int(raw["order_material_id"]))
            if not linked or linked.order_id != order.id:
                abort(400, description=f"Row {idx + 1}: material line does not belong to this order")
        if linked is None:
            linked = _match_order_material(order.id, code, desc)
        if linked is None or (linked.kind or "") != "material_description":
            abort(400, description=f"Row {idx + 1}: material is not on this work order Description of Material")
        if not code:
            code = linked.material_code or ""
        if not desc:
            desc = linked.material_description or linked.description or ""
        if not str(raw.get("unit") or "").strip():
            raw["unit"] = linked.unit or ""
        rate = effective_unit_rate(rate, linked, raw)
        if rate is None:
            abort(400, description=f"Row {idx + 1}: rate is required")
        amount = round(float(qty) * float(rate), 2)
        match_id = linked.id
        match_code = code or linked.material_code or ""
        batch_key = f"id:{match_id}"
        line_id = optional_int(raw.get("id"))
        existing_line = existing_lines.get(line_id) if line_id else None
        extra_received = batch_qty.get(batch_key, 0)
        approved, already, _remaining = _eligible_receipt_qty(
            order.id, match_code, match_id,
        )
        if existing_line:
            already = round(max(0.0, already - float(existing_line.quantity or 0)), 4)
        remaining = round(approved - already - extra_received, 4)
        if qty - remaining > 0.0001:
            abort(400, description=(
                f"Row {idx + 1}: receive now {qty} exceeds remaining approved quantity {remaining} "
                f"for {(code or desc or 'this material')} (approved {approved}, already received {already})"
            ))
        payload = {
            "order_material_id": match_id,
            "serial_no": str(raw.get("serial_no") or "").strip() or str(idx + 1),
            "material_code": code,
            "description": desc,
            "unit": str(raw.get("unit") or "").strip(),
            "unit_rate": rate,
            "quantity": qty,
            "total_amount": amount,
            "remarks": str(raw.get("remarks") or "").strip(),
        }
        created_lines.append((existing_line, payload))
        batch_qty[batch_key] = batch_qty.get(batch_key, 0) + qty
    if not created_lines:
        abort(400, description="Enter at least one receive quantity greater than 0")
    if receipt is None:
        receipt = MaterialReceipt(
            order_id=order.id,
            recorded_by=recorded_by or "",
            receipt_number=receipt_number,
            receipt_date=receipt_date,
            remarks=str(data.get("remarks") or "").strip(),
        )
        db.session.add(receipt)
        db.session.flush()
    receipt.receipt_number = receipt_number
    receipt.receipt_date = receipt_date
    receipt.remarks = str(data.get("remarks") or "").strip()
    if not receipt.recorded_by:
        receipt.recorded_by = recorded_by or ""
    for existing_line, item in created_lines:
        if existing_line:
            for key, value in item.items():
                setattr(existing_line, key, value)
            keep_ids.add(existing_line.id)
        else:
            db.session.add(MaterialReceiptLine(receipt_id=receipt.id, **item))
    for line in list(existing_lines.values()):
        if line.id not in keep_ids:
            db.session.delete(line)
    _assert_received_covers_returns(order)
    return receipt


def persist_material_receipts_replace(order, rows, recorded_by):
    if not isinstance(rows, list):
        abort(400, description="Receipt rows are required")
    existing_receipts = {r.id: r for r in MaterialReceipt.query.filter_by(order_id=order.id).all()}
    existing_by_number = {}
    existing_lines = {}
    for rec in existing_receipts.values():
        number_key = (rec.receipt_number or "").strip().lower()
        if number_key:
            existing_by_number[number_key] = rec
        for ln in rec.lines or []:
            existing_lines[ln.id] = ln

    groups = {}
    group_order = []
    for idx, raw in enumerate(rows or []):
        if raw.get("_deleted"):
            continue
        code = str(raw.get("material_code") or "").strip()
        desc = str(raw.get("description") or raw.get("material_description") or "").strip()
        qty = optional_num(
            raw.get("quantity") if raw.get("quantity") not in (None, "") else raw.get("receive_now"),
            "Receive now",
        )
        rate = optional_money(raw.get("unit_rate"), "Rate")
        amount = optional_money(raw.get("total_amount"), "Amount")
        if not code and not desc and qty in (None, 0) and rate in (None, 0) and amount in (None, 0):
            continue
        receipt_id = optional_int(raw.get("receipt_id"))
        number = str(raw.get("receipt_number") or "").strip()
        if receipt_id and receipt_id in existing_receipts:
            key = f"id:{receipt_id}"
        elif number and number.lower() in existing_by_number:
            receipt_id = existing_by_number[number.lower()].id
            key = f"id:{receipt_id}"
        elif number:
            key = f"num:{number.lower()}"
        else:
            key = f"new:{idx}"
        if key not in groups:
            remarks = raw.get("note_remarks")
            if remarks is None:
                remarks = raw.get("remarks")
            groups[key] = {
                "receipt_id": receipt_id if receipt_id in existing_receipts else None,
                "receipt_number": number,
                "receipt_date": raw.get("receipt_date"),
                "remarks": remarks,
                "lines": [],
            }
            group_order.append(key)
        else:
            grp = groups[key]
            if not grp["receipt_number"] and number:
                grp["receipt_number"] = number
            if not grp["receipt_date"] and raw.get("receipt_date"):
                grp["receipt_date"] = raw.get("receipt_date")
        groups[key]["lines"].append((idx, raw))

    batch_qty = {}
    parsed = []
    for key in group_order:
        grp = groups[key]
        parsed_lines = []
        for idx, raw in grp["lines"]:
            code = str(raw.get("material_code") or "").strip()
            desc = str(raw.get("description") or raw.get("material_description") or "").strip()
            qty = optional_num(
                raw.get("quantity") if raw.get("quantity") not in (None, "") else raw.get("receive_now"),
                "Receive now",
            )
            rate = optional_money(raw.get("unit_rate"), "Rate")
            if qty is None:
                abort(400, description=f"Row {idx + 1}: receive now quantity is required")
            if qty < 0:
                abort(400, description=f"Row {idx + 1}: receive now cannot be negative")
            if qty == 0:
                continue
            linked = None
            if raw.get("order_material_id"):
                linked = db.session.get(OrderMaterial, int(raw["order_material_id"]))
                if not linked or linked.order_id != order.id:
                    abort(400, description=f"Row {idx + 1}: material line does not belong to this order")
            if linked is None:
                linked = _match_order_material(order.id, code, desc)
            if linked is None or (linked.kind or "") != "material_description":
                abort(400, description=f"Row {idx + 1}: material is not on this work order Description of Material")
            if not code:
                code = linked.material_code or ""
            if not desc:
                desc = linked.material_description or linked.description or ""
            if not str(raw.get("unit") or "").strip():
                raw["unit"] = linked.unit or ""
            rate = effective_unit_rate(rate, linked, raw)
            if rate is None:
                abort(400, description=f"Row {idx + 1}: rate is required")
            amount = round(float(qty) * float(rate), 2)
            approved = approved_qty(linked)
            extra = batch_qty.get(linked.id, 0)
            remaining = round(approved - extra, 4)
            if qty - remaining > 0.0001:
                abort(400, description=(
                    f"Row {idx + 1}: receive now {qty} exceeds remaining approved quantity {remaining} "
                    f"for {(code or desc or 'this material')} (approved {approved})"
                ))
            parsed_lines.append((optional_int(raw.get("id")), {
                "order_material_id": linked.id,
                "serial_no": str(raw.get("serial_no") or "").strip() or str(idx + 1),
                "material_code": code,
                "description": desc,
                "unit": str(raw.get("unit") or "").strip(),
                "unit_rate": rate,
                "quantity": qty,
                "total_amount": amount,
                "remarks": str(raw.get("remarks") or "").strip(),
            }))
            batch_qty[linked.id] = extra + qty
        if parsed_lines:
            parsed.append((grp, parsed_lines))

    saved = []
    keep_receipt_ids = set()
    for grp, parsed_lines in parsed:
        receipt = existing_receipts.get(grp["receipt_id"]) if grp["receipt_id"] else None
        if receipt is None:
            receipt = MaterialReceipt(order_id=order.id, recorded_by=recorded_by or "")
            db.session.add(receipt)
            db.session.flush()
        receipt_number = (grp["receipt_number"] or "").strip()
        if not receipt_number:
            receipt_number = receipt.receipt_number or next_code(MaterialReceipt, "receipt_number", "SIN-")
        dup = MaterialReceipt.query.filter(
            db.func.lower(MaterialReceipt.receipt_number) == receipt_number.lower()
        ).first()
        if dup and dup.id != receipt.id:
            abort(400, description=f"Receipt number {receipt_number} already exists")
        receipt.receipt_number = receipt_number
        receipt_date = parse_date(grp["receipt_date"], "Receipt date") if grp["receipt_date"] else None
        receipt.receipt_date = receipt_date or receipt.receipt_date or date.today()
        if grp["remarks"] is not None:
            receipt.remarks = str(grp["remarks"] or "").strip()
        if not receipt.recorded_by:
            receipt.recorded_by = recorded_by or ""
        keep_lines = set()
        on_receipt = {ln.id: ln for ln in (receipt.lines or [])}
        for line_id, item in parsed_lines:
            existing_line = existing_lines.get(line_id) if line_id else None
            if existing_line:
                existing_line.receipt_id = receipt.id
                for key, value in item.items():
                    setattr(existing_line, key, value)
                keep_lines.add(existing_line.id)
            else:
                db.session.add(MaterialReceiptLine(receipt_id=receipt.id, **item))
        for line in list(on_receipt.values()):
            if line.id not in keep_lines:
                db.session.delete(line)
        keep_receipt_ids.add(receipt.id)
        saved.append(receipt)

    for rec in list(existing_receipts.values()):
        if rec.id not in keep_receipt_ids:
            db.session.delete(rec)
    db.session.flush()
    _assert_received_covers_returns(order)
    return saved


@app.get("/api/orders/<int:oid>/receipts")
@auth_required
def list_order_receipts(oid):
    db.get_or_404(WorkOrder, oid)
    rows = MaterialReceipt.query.filter_by(order_id=oid).order_by(
        MaterialReceipt.receipt_date.desc(), MaterialReceipt.id.desc()).all()
    return jsonify([r.to_dict() for r in rows])


@app.post("/api/orders/<int:oid>/receipts")
@auth_required
def create_order_receipt(oid):
    o = db.get_or_404(WorkOrder, oid)
    data = request.get_json(silent=True) or {}
    receipt = persist_material_receipt(o, data, g.user.username)
    db.session.flush()
    audit("material-receipt", receipt.id, "create", f"{receipt.receipt_number} for {o.order_number}")
    db.session.commit()
    saved = receipt.to_dict()
    return jsonify(saved), 201


@app.put("/api/orders/<int:oid>/receipts/<int:rid>")
@auth_required
def update_order_receipt(oid, rid):
    o = db.get_or_404(WorkOrder, oid)
    row = db.get_or_404(MaterialReceipt, rid)
    if row.order_id != oid:
        abort(404)
    data = request.get_json(silent=True) or {}
    persist_material_receipt(o, data, g.user.username, receipt=row)
    db.session.flush()
    audit("material-receipt", row.id, "update", f"{row.receipt_number} for {o.order_number}")
    db.session.commit()
    return jsonify(row.to_dict())


@app.put("/api/orders/<int:oid>/receipts")
@auth_required
def replace_order_receipts(oid):
    o = db.get_or_404(WorkOrder, oid)
    data = request.get_json(silent=True) or {}
    rows = data.get("rows") if isinstance(data.get("rows"), list) else data.get("lines")
    if not isinstance(rows, list):
        abort(400, description="Receipt rows are required")
    saved = persist_material_receipts_replace(o, rows, g.user.username)
    db.session.flush()
    audit("material-receipt", o.id, "update", f"{len(saved)} note(s) for {o.order_number}")
    db.session.commit()
    payload = [r.to_dict() for r in saved]
    return jsonify({
        "receipts": payload,
        "count": len(payload),
        "receipt_qty": round(sum(r["total_quantity"] or 0 for r in payload), 4),
        "receipt_amount": round(sum(r["total_amount"] or 0 for r in payload), 2),
    })


@app.delete("/api/orders/<int:oid>/receipts/<int:rid>")
@auth_required
def delete_order_receipt(oid, rid):
    db.get_or_404(WorkOrder, oid)
    row = db.get_or_404(MaterialReceipt, rid)
    if row.order_id != oid:
        abort(404)
    audit("material-receipt", row.id, "delete", row.receipt_number or "")
    db.session.delete(row)
    db.session.commit()
    return jsonify({"message": "Receipt removed"})


@app.get("/api/material-receipts")
@auth_required
def list_all_material_receipts():
    q = MaterialReceipt.query.join(WorkOrder, MaterialReceipt.order_id == WorkOrder.id)
    if request.args.get("search"):
        term = f"%{request.args['search']}%"
        q = q.filter(db.or_(
            MaterialReceipt.receipt_number.ilike(term),
            MaterialReceipt.remarks.ilike(term),
            WorkOrder.order_number.ilike(term),
        ))
    if request.args.get("order_number"):
        q = q.filter(WorkOrder.order_number.ilike(f"%{request.args['order_number']}%"))
    if request.args.get("division_id"):
        q = q.filter(WorkOrder.division_id == int(request.args["division_id"]))
    rows = q.order_by(MaterialReceipt.receipt_date.desc(), MaterialReceipt.id.desc()).limit(5000).all()
    result = []
    for r in rows:
        item = r.to_dict()
        o = r.order
        if o:
            item["division_id"] = o.division_id
            item["division_name"] = o.division.name if o.division else ""
            item["supply_id"] = o.supply_id
            item["substation_id"] = o.substation_id
            item["site_label"] = org_site_label(o)
            item["project_name"] = o.project_name or ""
            item["client_name"] = o.client_name or ""
        result.append(item)
    return jsonify(result)


def persist_material_purchase(data, recorded_by, purchase=None):
    rows = data.get("lines") if isinstance(data.get("lines"), list) else data.get("rows")
    if not isinstance(rows, list):
        abort(400, description="Purchase lines are required")
    purchase_date = parse_date(data.get("purchase_date"), "Purchased date") or date.today()
    purchase_number = (data.get("purchase_number") or "").strip()
    if not purchase_number:
        purchase_number = purchase.purchase_number if purchase and purchase.purchase_number else next_code(
            MaterialPurchase, "purchase_number", "PUR-"
        )
    existing = MaterialPurchase.query.filter(
        db.func.lower(MaterialPurchase.purchase_number) == purchase_number.lower()
    ).first()
    if existing and (purchase is None or existing.id != purchase.id):
        abort(400, description=f"Purchase number {purchase_number} already exists")
    order = None
    order_id = data.get("order_id")
    order_number = (data.get("order_number") or "").strip()
    if order_id:
        order = db.session.get(WorkOrder, int(order_id))
        if not order:
            abort(400, description="Linked work order was not found")
    elif order_number:
        order = WorkOrder.query.filter(db.func.lower(WorkOrder.order_number) == order_number.lower()).first()
        if not order:
            abort(400, description=f"Work order {order_number} was not found")
    elif "order_number" in data or "order_id" in data:
        order = None
    elif purchase is not None:
        order = purchase.order
    existing_lines = {ln.id: ln for ln in (purchase.lines or [])} if purchase else {}
    keep_ids = set()
    created_lines = []
    for idx, raw in enumerate(rows or []):
        if raw.get("_deleted"):
            continue
        code = str(raw.get("material_code") or "").strip()
        desc = str(raw.get("description") or raw.get("material_description") or "").strip()
        qty = optional_num(raw.get("quantity"), "Quantity")
        rate = optional_money(raw.get("unit_rate"), "Rate")
        total_qty = optional_num(raw.get("total_quantity"), "Total quantity")
        pasted_amount = optional_money(raw.get("total_amount"), "Amount")
        if not code and not desc and qty in (None, 0) and rate in (None, 0) and pasted_amount in (None, 0):
            continue
        if qty is None:
            abort(400, description=f"Row {idx + 1}: quantity is required")
        if qty <= 0:
            abort(400, description=f"Row {idx + 1}: quantity must be greater than 0")
        if rate is None:
            abort(400, description=f"Row {idx + 1}: rate is required")
        if rate < 0:
            abort(400, description=f"Row {idx + 1}: rate cannot be negative")
        amount = round(float(qty) * float(rate), 2)
        mismatch = pasted_amount is not None and abs(float(pasted_amount) - amount) > 0.009
        payload = {
            "serial_no": str(raw.get("serial_no") or "").strip() or str(idx + 1),
            "material_code": code,
            "description": desc,
            "unit": str(raw.get("unit") or "").strip(),
            "unit_rate": rate,
            "quantity": qty,
            "total_quantity": total_qty,
            "total_amount": amount,
            "amount_mismatch": mismatch,
            "remarks": str(raw.get("remarks") or "").strip(),
        }
        line_id = optional_int(raw.get("id"))
        created_lines.append((existing_lines.get(line_id) if line_id else None, payload))
    if not created_lines:
        abort(400, description="Enter at least one purchase row with a quantity")
    if purchase is None:
        purchase = MaterialPurchase(
            purchase_number=purchase_number,
            purchase_date=purchase_date,
            recorded_by=recorded_by or "",
        )
        db.session.add(purchase)
        db.session.flush()
    purchase.purchase_number = purchase_number
    purchase.purchase_date = purchase_date
    purchase.order_id = order.id if order else None
    purchase.remarks = str(data.get("remarks") or "").strip()
    if not purchase.recorded_by:
        purchase.recorded_by = recorded_by or ""
    for existing_line, item in created_lines:
        if existing_line:
            for key, value in item.items():
                setattr(existing_line, key, value)
            keep_ids.add(existing_line.id)
        else:
            db.session.add(MaterialPurchaseLine(purchase_id=purchase.id, **item))
    for line in list(existing_lines.values()):
        if line.id not in keep_ids:
            db.session.delete(line)
    return purchase


def serialize_purchase(purchase):
    item = purchase.to_dict()
    o = purchase.order
    if o:
        item["division_id"] = o.division_id
        item["division_name"] = o.division.name if o.division else ""
        item["supply_id"] = o.supply_id
        item["substation_id"] = o.substation_id
        item["site_label"] = org_site_label(o)
        item["project_name"] = o.project_name or ""
        item["client_name"] = o.client_name or ""
    else:
        item["division_id"] = None
        item["division_name"] = ""
        item["supply_id"] = None
        item["substation_id"] = None
        item["site_label"] = "Not Applicable"
        item["project_name"] = ""
        item["client_name"] = ""
    return item


@app.get("/api/material-purchases")
@auth_required
def list_material_purchases():
    q = MaterialPurchase.query.outerjoin(WorkOrder, MaterialPurchase.order_id == WorkOrder.id)
    if request.args.get("search"):
        term = f"%{request.args['search']}%"
        q = q.outerjoin(MaterialPurchaseLine, MaterialPurchaseLine.purchase_id == MaterialPurchase.id).filter(db.or_(
            MaterialPurchase.purchase_number.ilike(term),
            MaterialPurchase.remarks.ilike(term),
            MaterialPurchaseLine.material_code.ilike(term),
            MaterialPurchaseLine.description.ilike(term),
            WorkOrder.order_number.ilike(term),
        )).distinct()
    if request.args.get("purchase_number"):
        q = q.filter(MaterialPurchase.purchase_number.ilike(f"%{request.args['purchase_number']}%"))
    if request.args.get("order_number"):
        q = q.filter(WorkOrder.order_number.ilike(f"%{request.args['order_number']}%"))
    if request.args.get("from_date"):
        q = q.filter(MaterialPurchase.purchase_date >= parse_date(request.args["from_date"], "From date"))
    if request.args.get("to_date"):
        q = q.filter(MaterialPurchase.purchase_date <= parse_date(request.args["to_date"], "To date"))
    if request.args.get("division_id"):
        q = q.filter(WorkOrder.division_id == int(request.args["division_id"]))
    rows = q.order_by(MaterialPurchase.purchase_date.desc(), MaterialPurchase.id.desc()).limit(5000).all()
    return jsonify([serialize_purchase(r) for r in rows])


@app.get("/api/material-purchases/next-number")
@auth_required
def next_purchase_number():
    return jsonify({"purchase_number": next_code(MaterialPurchase, "purchase_number", "PUR-")})


@app.get("/api/material-purchases/<int:pid>")
@auth_required
def get_material_purchase(pid):
    row = db.get_or_404(MaterialPurchase, pid)
    return jsonify(serialize_purchase(row))


@app.post("/api/material-purchases")
@auth_required
def create_material_purchase():
    data = request.get_json(silent=True) or {}
    purchase = persist_material_purchase(data, g.user.username)
    db.session.flush()
    audit("material-purchase", purchase.id, "create", f"{purchase.purchase_number} · {len(purchase.lines)} line(s)")
    db.session.commit()
    return jsonify(serialize_purchase(purchase)), 201


@app.put("/api/material-purchases/<int:pid>")
@auth_required
def update_material_purchase(pid):
    row = db.get_or_404(MaterialPurchase, pid)
    data = request.get_json(silent=True) or {}
    persist_material_purchase(data, g.user.username, purchase=row)
    db.session.flush()
    audit("material-purchase", row.id, "update", f"{row.purchase_number} · {len(row.lines)} line(s)")
    db.session.commit()
    return jsonify(serialize_purchase(row))


@app.delete("/api/material-purchases/<int:pid>")
@auth_required
def delete_material_purchase(pid):
    row = db.get_or_404(MaterialPurchase, pid)
    audit("material-purchase", row.id, "delete", row.purchase_number or "")
    db.session.delete(row)
    db.session.commit()
    return jsonify({"message": "Purchase removed"})


@app.get("/api/material-purchases/export")
@auth_required
def export_material_purchases():
    q = MaterialPurchase.query.outerjoin(WorkOrder, MaterialPurchase.order_id == WorkOrder.id)
    if request.args.get("search"):
        term = f"%{request.args['search']}%"
        q = q.outerjoin(MaterialPurchaseLine, MaterialPurchaseLine.purchase_id == MaterialPurchase.id).filter(db.or_(
            MaterialPurchase.purchase_number.ilike(term),
            MaterialPurchaseLine.material_code.ilike(term),
            MaterialPurchaseLine.description.ilike(term),
            WorkOrder.order_number.ilike(term),
        )).distinct()
    if request.args.get("purchase_number"):
        q = q.filter(MaterialPurchase.purchase_number.ilike(f"%{request.args['purchase_number']}%"))
    if request.args.get("from_date"):
        q = q.filter(MaterialPurchase.purchase_date >= parse_date(request.args["from_date"], "From date"))
    if request.args.get("to_date"):
        q = q.filter(MaterialPurchase.purchase_date <= parse_date(request.args["to_date"], "To date"))
    rows = q.order_by(MaterialPurchase.purchase_date.desc(), MaterialPurchase.id.desc()).limit(5000).all()
    headers = [
        "Purchased Date", "Purchased Invoice No", "Order Number", "Remarks",
        "Material Code", "Description", "Unit", "Rate", "Quantity", "Amount",
    ]
    export_rows = []
    for p in rows:
        for line in (p.lines or []):
            export_rows.append([
                p.purchase_date.isoformat() if p.purchase_date else "",
                p.purchase_number or "",
                p.order.order_number if p.order else "",
                p.remarks or line.remarks or "",
                line.material_code or "",
                line.description or "",
                line.unit or "",
                line.unit_rate if line.unit_rate is not None else "",
                line.quantity if line.quantity is not None else "",
                line.total_amount if line.total_amount is not None else "",
            ])
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    buf = build_excel_report("Purchased Material", headers, export_rows, {
        "Purchases": len(rows),
        "Lines": len(export_rows),
    })
    return send_file(
        buf, as_attachment=True, download_name=f"purchased-material-{stamp}.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


# ---------------------------------------------------------------------------
# Assignments
# ---------------------------------------------------------------------------

@app.get("/api/assignments")
@auth_required
def list_assignments():
    q = assignment_query()
    rows = q.order_by(assignment_report_date_expr().desc(), Assignment.id.desc()).all()
    return jsonify([serialize_assignment(a) for a in rows])


@app.get("/api/assignments/<int:aid>")
@auth_required
def get_assignment(aid):
    a = db.get_or_404(Assignment, aid)
    return jsonify(serialize_assignment(a, include_detail=True))


@app.post("/api/assignments")
@auth_required
def create_assignment():
    data = request.get_json(silent=True) or {}
    if not data.get("work_date"):
        return jsonify({"error": "Work date is required"}), 400
    if not (data.get("project_description") or "").strip():
        return jsonify({"error": "Project or work description is required"}), 400
    a = Assignment(assignment_code="TMP")
    apply_assignment(data, a, is_new=True)
    if a.id is None:
        db.session.add(a)
        db.session.flush()
    audit("assignment", a.id, "create", a.assignment_code)
    db.session.commit()
    return jsonify(serialize_assignment(a)), 201


@app.put("/api/assignments/<int:aid>")
@auth_required
def update_assignment(aid):
    a = db.get_or_404(Assignment, aid)
    data = request.get_json(silent=True) or {}
    apply_assignment(data, a)
    audit("assignment", a.id, "update", a.assignment_code)
    db.session.commit()
    return jsonify(serialize_assignment(a))


@app.delete("/api/assignments/<int:aid>")
@auth_required
def delete_assignment(aid):
    a = db.get_or_404(Assignment, aid)
    if a.expenses:
        return jsonify({"error": "Assignment has recorded expenses. Cancel it instead."}), 400
    if a.payments:
        return jsonify({"error": "Assignment has recorded payments. Cancel it instead."}), 400
    previous = snapshot_assignment_materials(a)
    if a.status != "Cancelled":
        reverse_assignment_snapshot(a, previous)
    for att in Attachment.query.filter_by(assignment_id=aid).all():
        db.session.delete(att)
    db.session.delete(a)
    audit("assignment", aid, "delete", a.assignment_code)
    db.session.commit()
    return jsonify({"message": "Assignment removed"})


@app.get("/api/assignments/<int:aid>/payments")
@auth_required
def list_assignment_payments(aid):
    a = db.get_or_404(Assignment, aid)
    data = serialize_assignment(a, include_detail=True)
    return jsonify({
        "assignment": data,
        "payments": data.get("payments") or [],
    })


@app.post("/api/assignments/<int:aid>/payments")
@auth_required
def create_assignment_payment(aid):
    a = db.get_or_404(Assignment, aid)
    data = request.get_json(silent=True) or {}
    mark_paid = bool(data.get("mark_paid") or data.get("full_payment"))
    if "confirmed_payable" in data and data.get("confirmed_payable") not in (None, ""):
        a.confirmed_payable = money(data.get("confirmed_payable"), "Payable amount")
        db.session.flush()
    payment, reused = record_assignment_payment(a, data, mark_paid=mark_paid)
    if not reused:
        audit("assignment-payment", a.id, "create", f"{a.assignment_code} {payment.amount}")
        db.session.commit()
    payload = serialize_assignment(a, include_detail=True)
    payload["recorded_payment"] = payment.to_dict()
    payload["reused"] = reused
    return jsonify(payload), 200 if reused else 201


@app.post("/api/assignments/<int:aid>/mark-paid")
@auth_required
def mark_assignment_paid(aid):
    a = db.get_or_404(Assignment, aid)
    data = request.get_json(silent=True) or {}
    if "confirmed_payable" in data and data.get("confirmed_payable") not in (None, ""):
        a.confirmed_payable = money(data.get("confirmed_payable"), "Payable amount")
        db.session.flush()
    payment, reused = record_assignment_payment(a, data, mark_paid=True)
    if not reused:
        audit("assignment-payment", a.id, "mark-paid", f"{a.assignment_code} {payment.amount}")
        db.session.commit()
    payload = serialize_assignment(a, include_detail=True)
    payload["recorded_payment"] = payment.to_dict()
    payload["reused"] = reused
    return jsonify(payload), 200 if reused else 201


def assignment_export_payload(args=None):
    args = args if args is not None else request.args
    rows = assignment_query(args).order_by(assignment_report_date_expr().desc(), Assignment.id.desc()).all()
    summaries = []
    labour_rows = []
    material_rows = []
    payment_rows = []
    for a in rows:
        item = serialize_assignment(a, include_detail=True)
        summaries.append(item)
        for row in item.get("labour_allocations") or []:
            labour_rows.append({**row, "assignment_code": a.assignment_code, "work_date": item.get("work_date"), "assignment_type": item.get("assignment_type")})
        for m in item.get("materials") or []:
            material_rows.append(m)
        for p in item.get("payments") or []:
            payment_rows.append(p)
    from_date = args.get("from_date") or ""
    to_date = args.get("to_date") or ""
    assignment_type = args.get("assignment_type") or args.get("type") or "All Types"
    if assignment_type in ("with_order",):
        assignment_type = "With Order"
    elif assignment_type in ("adhoc",):
        assignment_type = "Adhoc"
    meta = {
        "from": from_date,
        "to": to_date,
        "assignment_type": assignment_type or "All Types",
        "generated": datetime.now().strftime("%d-%m-%Y %H:%M"),
        "count": len(summaries),
        "total_estimated_labour": round(sum(x.get("estimated_labour_cost") or 0 for x in summaries), 2),
        "total_payable": round(sum(x.get("payable_amount") or 0 for x in summaries), 2),
        "total_paid": round(sum(x.get("paid_amount") or 0 for x in summaries), 2),
        "total_balance": round(sum(x.get("balance_due") or 0 for x in summaries), 2),
        "date_basis": "Completion date when available, otherwise assignment work date",
        **company_meta(),
    }
    return summaries, labour_rows, material_rows, payment_rows, meta


@app.get("/api/assignments/export")
@auth_required
def export_assignments():
    summaries, labour_rows, material_rows, payment_rows, meta = assignment_export_payload()
    if not summaries:
        return jsonify({"error": "No assignments match the selected filters"}), 404
    buf = build_assignment_workbook(summaries, labour_rows, material_rows, payment_rows, meta)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    kind = (meta.get("assignment_type") or "assignments").lower().replace(" ", "-")
    filename = f"{kind}-assignments-{stamp}.xlsx"
    return send_file(
        buf,
        as_attachment=True,
        download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------

def apply_material(data, m, is_new=False):
    m.name = (data.get("name") or m.name or "").strip()
    m.category = data.get("category", m.category or "Electrical")
    m.specification = data.get("specification", m.specification or "")
    m.qty_required = num(data.get("qty_required"), m.qty_required or 0)
    m.unit = data.get("unit", m.unit or "piece")
    if "estimated_unit_price" in data:
        price = data.get("estimated_unit_price")
        m.estimated_unit_price = None if price in (None, "") else num(price, None)
    elif is_new:
        m.estimated_unit_price = None
    m.qty_used = num(data.get("qty_used"), m.qty_used or 0)
    m.actual_unit_price = num(data.get("actual_unit_price"), m.actual_unit_price or 0)
    m.supplier_name = data.get("supplier_name", m.supplier_name or "")
    m.status = data.get("status", m.status or "Required")
    m.remarks = data.get("remarks", m.remarks or "")
    if "stock_item_id" in data:
        m.stock_item_id = data.get("stock_item_id") or None
    if "material_code" in data:
        m.material_code = (data.get("material_code") or "").strip()
    if "catalog_id" in data:
        m.catalog_id = data.get("catalog_id") or None
    if "source_type" in data or "source_id" in data:
        m.source_type = (data.get("source_type") or "").strip().lower()
        m.source_id = _parse_optional_int(data.get("source_id"))
        if not m.source_type or not m.source_id:
            m.source_type = ""
            m.source_id = None
        if m.source_type == "stock":
            m.stock_item_id = m.source_id
        elif "stock_item_id" not in data:
            m.stock_item_id = None
    if not m.source_type and m.stock_item_id:
        m.source_type = "stock"
        m.source_id = m.stock_item_id


@app.get("/api/materials")
@auth_required
def list_materials():
    q = Material.query
    a = request.args
    if a.get("status"):
        q = q.filter(Material.status == a["status"])
    if a.get("category"):
        q = q.filter(Material.category == a["category"])
    if a.get("assignment_id"):
        q = q.filter(Material.assignment_id == int(a["assignment_id"]))
    if a.get("search"):
        term = f"%{a['search']}%"
        q = q.filter(db.or_(Material.name.ilike(term), Material.specification.ilike(term),
                            Material.supplier_name.ilike(term)))
    rows = q.order_by(Material.id.desc()).all()
    result = []
    for m in rows:
        item = material_dict(m)
        asg = m.assignment
        item["work_date"] = asg.work_date.isoformat() if asg and asg.work_date else None
        item["division_id"] = asg.division_id if asg else None
        item["division_name"] = asg.division.name if asg and asg.division else ""
        item["supply_id"] = asg.supply_id if asg else None
        item["substation_id"] = asg.substation_id if asg else None
        item["site_label"] = org_site_label(asg) if asg else "Not Applicable"
        item["order_number"] = asg.order.order_number if asg and asg.order else ""
        result.append(item)
    return jsonify(result)


def sync_stock(m, old_stock=None, old_used=0, old_status=None, is_new=False):
    """Keep stock quantities aligned with materials issued or returned."""
    if not stock_enabled():
        return
    issued_now = m.status in ISSUED_STATUSES
    issued_before = (old_status in ISSUED_STATUSES) and not is_new
    if is_new:
        if m.stock_item_id and issued_now and (m.qty_used or 0) > 0:
            stock = db.session.get(StockItem, m.stock_item_id)
            if stock:
                stock.quantity = (stock.quantity or 0) - (m.qty_used or 0)
        return
    if old_stock and old_stock != m.stock_item_id:
        old_item = db.session.get(StockItem, old_stock)
        if old_item and issued_before:
            old_item.quantity = (old_item.quantity or 0) + old_used
        if m.stock_item_id and issued_now:
            new_item = db.session.get(StockItem, m.stock_item_id)
            if new_item:
                new_item.quantity = (new_item.quantity or 0) - (m.qty_used or 0)
        return
    if not m.stock_item_id:
        return
    stock = db.session.get(StockItem, m.stock_item_id)
    if not stock:
        return
    if issued_before and issued_now:
        delta = (m.qty_used or 0) - old_used
        stock.quantity = (stock.quantity or 0) - delta
    elif issued_before and not issued_now:
        stock.quantity = (stock.quantity or 0) + old_used
    elif not issued_before and issued_now:
        stock.quantity = (stock.quantity or 0) - (m.qty_used or 0)


@app.post("/api/assignments/<int:aid>/materials")
@auth_required
def create_material(aid):
    a = db.get_or_404(Assignment, aid)
    data = request.get_json(silent=True) or {}
    if not (data.get("name") or "").strip():
        return jsonify({"error": "Material name is required"}), 400
    m = Material(assignment_id=aid)
    apply_material(data, m, True)
    db.session.add(m)
    db.session.flush()
    if a.status != "Cancelled":
        apply_inventory_source(m, aid)
    sync_stock(m, is_new=True)
    if a.status != "Cancelled" and m.source_type and m.source_id and float(m.qty_required or 0) > 0:
        record_material_consumption(a, m, m.qty_required, "consumption")
    audit("material", m.id, "create", f"{m.name} on {a.assignment_code}")
    db.session.commit()
    return jsonify(material_dict(m)), 201


@app.put("/api/materials/<int:mid>")
@auth_required
def update_material(mid):
    m = db.get_or_404(Material, mid)
    a = m.assignment
    data = request.get_json(silent=True) or {}
    old_status = m.status
    old_used = m.qty_used or 0
    old_stock = m.stock_item_id
    previous = snapshot_assignment_materials(a) if a else []
    apply_material(data, m)
    if not a or a.status != "Cancelled":
        apply_inventory_source(m, m.assignment_id)
    sync_stock(m, old_stock=old_stock, old_used=old_used, old_status=old_status)
    if a and a.status != "Cancelled":
        reconcile_assignment_inventory(a, previous)
    audit("material", m.id, "update", m.name)
    db.session.commit()
    return jsonify(material_dict(m))


@app.delete("/api/materials/<int:mid>")
@auth_required
def delete_material(mid):
    m = db.get_or_404(Material, mid)
    a = m.assignment
    previous = [{
        "id": m.id,
        "qty_required": float(m.qty_required or 0),
        "source_type": m.source_type or "",
        "source_id": m.source_id,
        "status": m.status,
        "qty_used": float(m.qty_used or 0),
        "name": m.name or "",
        "material_code": m.material_code or "",
        "unit": m.unit or "",
    }]
    if a and a.status != "Cancelled":
        reverse_assignment_snapshot(a, previous)
    db.session.delete(m)
    db.session.commit()
    return jsonify({"message": "Material removed"})


# ---------------------------------------------------------------------------
# Material catalogue (rate list)
# ---------------------------------------------------------------------------

MATERIAL_UNITS = ["NOS", "PAA", "KG", "ROL", "MT", "SMM", "MTR", "SET", "BOX", "BAG", "LTR", "SQMM"]
CATALOG_LIST_KINDS = ("local", "central")


def catalog_list_kind(value, fallback="local"):
    kind = (value or "").strip().lower()
    return kind if kind in CATALOG_LIST_KINDS else fallback


def catalog_dedupe_key(code, name, list_kind="local", row_kind="item"):
    return sheet_import.dedupe_key(code, name, list_kind=list_kind, row_kind=row_kind)


def catalog_setting_key(list_kind, suffix):
    return f"catalog_{list_kind}_{suffix}"


def catalog_setting(list_kind, suffix, default=""):
    row = Setting.query.filter_by(key=catalog_setting_key(list_kind, suffix)).first()
    return row.value if row and row.value is not None else default


def set_catalog_setting(list_kind, suffix, value):
    key = catalog_setting_key(list_kind, suffix)
    row = Setting.query.filter_by(key=key).first()
    if not row:
        row = Setting(key=key)
        db.session.add(row)
    row.value = value or ""
    return row


def format_catalog_rate(value):
    if value in (None, ""):
        return ""
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return str(value)
    sign = "-" if amount < 0 else ""
    text = f"{abs(amount):.2f}"
    whole, frac = text.split(".")
    if len(whole) > 3:
        last = whole[-3:]
        rest = whole[:-3]
        groups = []
        while rest:
            groups.append(rest[-2:])
            rest = rest[:-2]
        whole = ",".join(list(reversed(groups)) + [last]) if groups else last
    return f"{sign}{whole}.{frac}"


def sheet_meta_for(list_kind):
    kind = catalog_list_kind(list_kind)
    defaults = sheet_import.SHEETS[kind]
    title = catalog_setting(kind, "title") or defaults["title"]
    subtitle = catalog_setting(kind, "subtitle") or defaults["subtitle"]
    headers_raw = catalog_setting(kind, "headers")
    try:
        headers = json.loads(headers_raw) if headers_raw else list(defaults["headers"])
    except (TypeError, ValueError):
        headers = list(defaults["headers"])
    if not isinstance(headers, list) or not headers:
        headers = list(defaults["headers"])
    return {
        "list_kind": kind,
        "label": defaults["label"],
        "title": title,
        "subtitle": subtitle,
        "headers": headers,
        "fields": list(defaults["fields"]),
        "last_import": catalog_setting(kind, "last_import") or (
            Setting.query.filter_by(key="catalog_last_import").first().value
            if Setting.query.filter_by(key="catalog_last_import").first() else ""
        ),
        "file_name": catalog_setting(kind, "file_name"),
    }


def catalog_grid_from_rows(rows, list_kind="local"):
    meta = sheet_meta_for(list_kind)
    headers = list(meta["headers"])
    fields = list(meta["fields"])
    grid_rows = []
    for item in rows:
        if (item.row_kind or "item") == "section":
            line = [""] * len(headers)
            if line:
                line[0] = item.name or item.category or ""
            grid_rows.append(line)
            continue
        values = {
            "sl_no": item.sl_no or "",
            "material_code": item.material_code or "",
            "name": item.name or "",
            "unit": item.unit or "",
            "gst": item.gst or "",
            "rate": format_catalog_rate(item.rate),
        }
        grid_rows.append([values.get(field, "") for field in fields[:len(headers)]])
    return {
        "headers": headers,
        "rows": grid_rows,
        "header_row": 3,
        "title": meta["title"],
        "subtitle": meta["subtitle"],
        "list_kind": meta["list_kind"],
        "label": meta["label"],
        "file_name": meta["file_name"],
        "last_import": meta["last_import"],
    }


def persist_parsed_sheet(parsed, source="Google Sheet", replace=True, file_name="", keep_manual=True):
    kind = catalog_list_kind(parsed.get("list_kind"))
    records = parsed.get("records") or []
    if not records:
        raise RuntimeError("No material rows were found in the sheet")
    created = updated = 0
    skipped = int(parsed.get("skipped") or 0)
    seen = set()
    keep_ids = set()
    for rec in records:
        row_kind = rec.get("row_kind") or "item"
        key = sheet_import.dedupe_key(rec.get("material_code"), rec.get("name"), list_kind=kind, row_kind=row_kind)
        if key in seen:
            skipped += 1
            continue
        seen.add(key)
        item = MaterialCatalog.query.filter_by(dedupe_key=key).first()
        if not item:
            code = (rec.get("material_code") or "").strip().upper()
            if code and row_kind == "item":
                item = MaterialCatalog.query.filter(
                    MaterialCatalog.list_kind == kind,
                    db.func.upper(MaterialCatalog.material_code) == code,
                    db.or_(MaterialCatalog.row_kind.is_(None), MaterialCatalog.row_kind == "item"),
                ).first()
            if not item and code and row_kind == "item":
                item = MaterialCatalog.query.filter_by(dedupe_key=f"code:{code}").first()
                if item and item.list_kind not in (None, "", kind):
                    item = None
        if item:
            item.name = rec["name"]
            item.category = rec.get("category") or item.category or "Other"
            item.unit = rec.get("unit") or item.unit or ""
            item.rate = rec.get("rate") or 0
            item.gst = rec.get("gst") or ""
            item.sl_no = rec.get("sl_no") or ""
            item.row_kind = row_kind
            item.list_kind = kind
            item.sort_order = rec.get("sort_order") or 0
            item.dedupe_key = key
            if item.source != "Manual" or not item.material_code:
                item.material_code = rec.get("material_code") or item.material_code
            if source in ("Google Sheet", "Excel"):
                item.source = source
            updated += 1
        else:
            item = MaterialCatalog(
                material_code=rec.get("material_code") or "",
                name=rec["name"],
                category=rec.get("category") or "Other",
                unit=rec.get("unit") or ("NOS" if row_kind == "item" else ""),
                rate=rec.get("rate") or 0,
                gst=rec.get("gst") or "",
                sl_no=rec.get("sl_no") or "",
                row_kind=row_kind,
                list_kind=kind,
                sort_order=rec.get("sort_order") or 0,
                source=source,
                dedupe_key=key,
            )
            db.session.add(item)
            db.session.flush()
            created += 1
        keep_ids.add(item.id)
    removed = 0
    if replace:
        q = MaterialCatalog.query.filter(MaterialCatalog.list_kind == kind)
        if keep_ids:
            q = q.filter(~MaterialCatalog.id.in_(keep_ids))
        if keep_manual:
            q = q.filter(MaterialCatalog.source != "Manual")
        for extra in q.all():
            db.session.delete(extra)
            removed += 1
    stamp = datetime.utcnow().isoformat(timespec="seconds")
    set_catalog_setting(kind, "title", parsed.get("title") or "")
    set_catalog_setting(kind, "subtitle", parsed.get("subtitle") or "")
    set_catalog_setting(kind, "headers", json.dumps(parsed.get("headers") or []))
    set_catalog_setting(kind, "last_import", stamp)
    if file_name:
        set_catalog_setting(kind, "file_name", file_name)
    legacy = Setting.query.filter_by(key="catalog_last_import").first()
    if not legacy:
        legacy = Setting(key="catalog_last_import")
        db.session.add(legacy)
    legacy.value = stamp
    return {
        "list_kind": kind,
        "created": created,
        "updated": updated,
        "skipped": skipped,
        "removed": removed,
        "imported_at": stamp,
        "title": parsed.get("title") or "",
        "subtitle": parsed.get("subtitle") or "",
        "headers": parsed.get("headers") or [],
        "file_name": file_name,
        "count": len(records),
        "item_count": sum(1 for rec in records if rec.get("row_kind") != "section"),
    }


def apply_catalog(data, item):
    kind = catalog_list_kind(data.get("list_kind"), item.list_kind or "local")
    row_kind = (data.get("row_kind") or item.row_kind or "item").strip() or "item"
    item.material_code = (data.get("material_code") or "").strip()
    item.name = (data.get("name") or "").strip()
    item.category = (data.get("category") or "Other").strip() or "Other"
    item.unit = (data.get("unit") or ("NOS" if row_kind == "item" else "")).strip()
    qty = data.get("quantity")
    try:
        item.quantity = None if qty in (None, "") else float(qty)
    except (TypeError, ValueError):
        abort(400, description="Quantity must be a valid number")
    if item.quantity is not None and item.quantity < 0:
        abort(400, description="Quantity cannot be negative")
    item.rate = money(data.get("rate"), "Rate")
    item.remarks = data.get("remarks", item.remarks or "")
    item.list_kind = kind
    item.gst = (data.get("gst") or item.gst or "").strip()
    item.row_kind = row_kind
    item.sl_no = (data.get("sl_no") or item.sl_no or "").strip()
    if "sort_order" in data and data.get("sort_order") not in (None, ""):
        try:
            item.sort_order = int(data.get("sort_order"))
        except (TypeError, ValueError):
            abort(400, description="Sort order must be a valid number")
    item.dedupe_key = catalog_dedupe_key(item.material_code, item.name, kind, row_kind)


def catalog_query(include_sections=False):
    q = MaterialCatalog.query
    a = request.args
    if a.get("search"):
        term = f"%{a['search']}%"
        q = q.filter(db.or_(
            MaterialCatalog.name.ilike(term), MaterialCatalog.material_code.ilike(term),
            MaterialCatalog.category.ilike(term),
        ))
    if a.get("category"):
        q = q.filter(MaterialCatalog.category == a["category"])
    if a.get("source"):
        q = q.filter(MaterialCatalog.source == a["source"])
    if a.get("list_kind"):
        q = q.filter(MaterialCatalog.list_kind == catalog_list_kind(a.get("list_kind")))
    if not include_sections and a.get("include_sections") not in ("1", "true", "yes"):
        q = q.filter(db.or_(MaterialCatalog.row_kind.is_(None), MaterialCatalog.row_kind != "section"))
    return q.order_by(MaterialCatalog.list_kind, MaterialCatalog.sort_order, MaterialCatalog.id)


@app.get("/api/material-catalog")
@auth_required
def list_material_catalog():
    rows = catalog_query().all()
    return jsonify([r.to_dict() for r in rows])


@app.get("/api/material-catalog/sheets")
@auth_required
def list_material_catalog_sheets():
    sheets = []
    for kind in CATALOG_LIST_KINDS:
        rows = MaterialCatalog.query.filter_by(list_kind=kind).order_by(
            MaterialCatalog.sort_order, MaterialCatalog.id
        ).all()
        grid = catalog_grid_from_rows(rows, kind)
        item_count = sum(1 for r in rows if (r.row_kind or "item") != "section")
        sheets.append({
            **grid,
            "item_count": item_count,
            "row_count": len(grid["rows"]),
        })
    return jsonify({
        "sheets": sheets,
        "count": MaterialCatalog.query.filter(
            db.or_(MaterialCatalog.row_kind.is_(None), MaterialCatalog.row_kind != "section")
        ).count(),
    })


@app.get("/api/material-catalog/meta")
@auth_required
def material_catalog_meta():
    categories = [r[0] for r in db.session.query(MaterialCatalog.category)
                  .distinct().order_by(MaterialCatalog.category).all() if r[0]]
    units = [r[0] for r in db.session.query(MaterialCatalog.unit)
             .distinct().order_by(MaterialCatalog.unit).all() if r[0]]
    sources = [r[0] for r in db.session.query(MaterialCatalog.source)
               .distinct().order_by(MaterialCatalog.source).all() if r[0]]
    last_import = Setting.query.filter_by(key="catalog_last_import").first()
    return jsonify({
        "categories": categories,
        "units": sorted(set(units) | set(MATERIAL_UNITS)),
        "sources": sources,
        "count": MaterialCatalog.query.filter(
            db.or_(MaterialCatalog.row_kind.is_(None), MaterialCatalog.row_kind != "section")
        ).count(),
        "last_import": last_import.value if last_import else "",
        "sheets": [sheet_meta_for(kind) for kind in CATALOG_LIST_KINDS],
    })


@app.post("/api/material-catalog")
@auth_required
def create_catalog_material():
    data = request.get_json(silent=True) or {}
    if not (data.get("name") or "").strip():
        return jsonify({"error": "Material name is required"}), 400
    kind = catalog_list_kind(data.get("list_kind"))
    row_kind = (data.get("row_kind") or "item").strip() or "item"
    key = catalog_dedupe_key(data.get("material_code"), data.get("name"), kind, row_kind)
    if MaterialCatalog.query.filter_by(dedupe_key=key).first():
        return jsonify({"error": "A material with this code or name already exists"}), 400
    item = MaterialCatalog(source="Manual", list_kind=kind, row_kind=row_kind)
    apply_catalog(data, item)
    db.session.add(item)
    db.session.flush()
    audit("material-catalog", item.id, "create", item.name)
    db.session.commit()
    return jsonify(item.to_dict()), 201


@app.put("/api/material-catalog/<int:mid>")
@auth_required
def update_catalog_material(mid):
    item = db.get_or_404(MaterialCatalog, mid)
    data = request.get_json(silent=True) or {}
    kind = catalog_list_kind(data.get("list_kind"), item.list_kind or "local")
    row_kind = (data.get("row_kind") or item.row_kind or "item").strip() or "item"
    key = catalog_dedupe_key(data.get("material_code", item.material_code),
                             data.get("name", item.name), kind, row_kind)
    dup = MaterialCatalog.query.filter(MaterialCatalog.dedupe_key == key,
                                       MaterialCatalog.id != mid).first()
    if dup:
        return jsonify({"error": "Another material already uses this code or name"}), 400
    apply_catalog(data, item)
    audit("material-catalog", item.id, "update", item.name)
    db.session.commit()
    return jsonify(item.to_dict())


@app.delete("/api/material-catalog/<int:mid>")
@auth_required
def delete_catalog_material(mid):
    item = db.get_or_404(MaterialCatalog, mid)
    audit("material-catalog", item.id, "delete", item.name)
    db.session.delete(item)
    db.session.commit()
    return jsonify({"message": "Material removed from the rate list"})


@app.post("/api/material-catalog/import")
@auth_required
def import_material_catalog():
    """Import Local Items and Central Items from the reference Google Sheet."""
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip() or None
    requested = catalog_list_kind(data.get("list_kind"), "") if data.get("list_kind") else None
    kinds = [requested] if requested else list(CATALOG_LIST_KINDS)
    summaries = []
    created = updated = skipped = removed = 0
    try:
        for kind in kinds:
            parsed = sheet_import.fetch_and_parse(kind, url=url if (url and len(kinds) == 1) else None)
            summary = persist_parsed_sheet(parsed, source="Google Sheet", replace=True)
            summaries.append(summary)
            created += summary["created"]
            updated += summary["updated"]
            skipped += summary["skipped"]
            removed += summary["removed"]
    except RuntimeError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 502
    except Exception as exc:  # pragma: no cover - defensive
        db.session.rollback()
        return jsonify({"error": f"Import failed: {exc}"}), 500
    audit("material-catalog", 0, "import",
          f"{created} created, {updated} updated, {skipped} skipped, {removed} removed")
    db.session.commit()
    message = f"Imported {created} new and updated {updated} material records"
    if len(kinds) > 1:
        message = f"Imported Local Items and Central Items · {created} new, {updated} updated"
    return jsonify({
        "created": created, "updated": updated, "skipped": skipped, "removed": removed,
        "total": MaterialCatalog.query.filter(
            db.or_(MaterialCatalog.row_kind.is_(None), MaterialCatalog.row_kind != "section")
        ).count(),
        "imported_at": summaries[-1]["imported_at"] if summaries else "",
        "sheets": summaries,
        "message": message,
    }), 200


@app.post("/api/material-catalog/upload")
@auth_required
def upload_material_catalog():
    """Import Local / Central items from an uploaded Excel workbook."""
    if "file" not in request.files:
        return jsonify({"error": "No file was provided"}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"error": "No file selected"}), 400
    ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
    if ext not in EXCEL_EXTENSIONS:
        return jsonify({"error": "Upload an Excel file (.xlsx or .xls)"}), 400
    data = f.read()
    if len(data) > MAX_FILE_BYTES:
        return jsonify({"error": "File exceeds the 10 MB limit"}), 400
    requested = catalog_list_kind(request.form.get("list_kind"), "") if request.form.get("list_kind") else None
    try:
        from excel_import import load_sheets
        sheets, _method = load_sheets(data, f.filename, f.mimetype or "")
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Could not read the Excel file: {exc}"}), 400
    if not sheets:
        return jsonify({"error": "The workbook did not contain any worksheets"}), 400
    summaries = []
    created = updated = skipped = removed = 0
    used = set()
    try:
        for sheet in sheets:
            kind = sheet_import.detect_list_kind(sheet.get("name") or "", sheet.get("rows") or [], requested or "local")
            if requested and kind != requested and requested not in (sheet.get("name") or "").lower():
                continue
            if kind in used:
                continue
            parsed = sheet_import.parse_rows(sheet.get("rows") or [], list_kind=kind)
            summary = persist_parsed_sheet(
                parsed, source="Excel", replace=True, file_name=f.filename,
            )
            summaries.append(summary)
            used.add(kind)
            created += summary["created"]
            updated += summary["updated"]
            skipped += summary["skipped"]
            removed += summary["removed"]
        if requested and requested not in used and sheets:
            parsed = sheet_import.parse_rows(sheets[0].get("rows") or [], list_kind=requested)
            summary = persist_parsed_sheet(parsed, source="Excel", replace=True, file_name=f.filename)
            summaries.append(summary)
            created += summary["created"]
            updated += summary["updated"]
            skipped += summary["skipped"]
            removed += summary["removed"]
    except RuntimeError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        db.session.rollback()
        return jsonify({"error": f"Import failed: {exc}"}), 500
    if not summaries:
        return jsonify({"error": "No material rows were found in the workbook"}), 400
    audit("material-catalog", 0, "upload",
          f"{f.filename}: {created} created, {updated} updated")
    db.session.commit()
    labels = " and ".join(sheet_import.SHEETS[s["list_kind"]]["label"] for s in summaries)
    return jsonify({
        "created": created, "updated": updated, "skipped": skipped, "removed": removed,
        "total": MaterialCatalog.query.filter(
            db.or_(MaterialCatalog.row_kind.is_(None), MaterialCatalog.row_kind != "section")
        ).count(),
        "imported_at": summaries[-1]["imported_at"],
        "sheets": summaries,
        "file_name": f.filename,
        "message": f"Imported {labels} from {f.filename} · {created} new, {updated} updated",
    }), 200


@app.put("/api/material-catalog/sheets/<list_kind>")
@auth_required
def save_material_catalog_sheet(list_kind):
    kind = catalog_list_kind(list_kind, "")
    if kind not in CATALOG_LIST_KINDS:
        return jsonify({"error": "Unknown materials tab. Use local or central."}), 400
    data = request.get_json(silent=True) or {}
    headers = data.get("headers") or sheet_import.SHEETS[kind]["headers"]
    rows = data.get("rows") or []
    title = (data.get("title") or "").strip()
    subtitle = (data.get("subtitle") or "").strip()
    grid = [list(headers)] + [list(row or []) for row in rows]
    if title or subtitle:
        prefix = []
        if title:
            prefix.append([title])
        if subtitle:
            prefix.append([subtitle])
        grid = prefix + grid
    try:
        parsed = sheet_import.parse_rows(grid, list_kind=kind)
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 400
    if title:
        parsed["title"] = title
    if subtitle:
        parsed["subtitle"] = subtitle
    try:
        summary = persist_parsed_sheet(parsed, source="Manual", replace=True, keep_manual=False)
    except RuntimeError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 400
    audit("material-catalog", 0, "save-sheet", f"{kind}: {summary['created']} created, {summary['updated']} updated")
    db.session.commit()
    saved_rows = MaterialCatalog.query.filter_by(list_kind=kind).order_by(
        MaterialCatalog.sort_order, MaterialCatalog.id
    ).all()
    return jsonify({
        **summary,
        "grid": catalog_grid_from_rows(saved_rows, kind),
        "message": f"Saved {sheet_import.SHEETS[kind]['label']}",
    })


# ---------------------------------------------------------------------------
# Expenses
# ---------------------------------------------------------------------------

def apply_expense(data, e):
    e.expense_date = parse_date(data.get("expense_date")) or e.expense_date or date.today()
    e.assignment_id = data.get("assignment_id") or None
    e.order_id = data.get("order_id") or None
    e.division_id = data.get("division_id") or None
    if e.assignment_id:
        asg = db.session.get(Assignment, e.assignment_id)
        if asg:
            if not e.order_id:
                e.order_id = asg.order_id
            if not e.division_id:
                e.division_id = asg.division_id
    e.category = data.get("category", e.category or "Miscellaneous")
    e.description = data.get("description", e.description or "")
    e.estimated_amount = num(data.get("estimated_amount"), e.estimated_amount or 0)
    e.actual_amount = num(data.get("actual_amount"), e.actual_amount or 0)
    e.paid_amount = num(data.get("paid_amount"), e.paid_amount or 0)
    e.payment_method = data.get("payment_method", e.payment_method or "Cash")
    e.notes = data.get("notes", e.notes or "")


@app.get("/api/expenses")
@auth_required
def list_expenses():
    q = Expense.query
    a = request.args
    if a.get("category"):
        q = q.filter(Expense.category == a["category"])
    if a.get("division_id"):
        q = q.filter(Expense.division_id == int(a["division_id"]))
    if a.get("supply_id"):
        sid = int(a["supply_id"])
        q = q.filter(db.or_(
            Expense.assignment.has(Assignment.supply_id == sid),
            Expense.order.has(WorkOrder.supply_id == sid),
        ))
    if a.get("substation_id"):
        sid = int(a["substation_id"])
        q = q.filter(db.or_(
            Expense.assignment.has(Assignment.substation_id == sid),
            Expense.order.has(WorkOrder.substation_id == sid),
        ))
    if a.get("assignment_id"):
        q = q.filter(Expense.assignment_id == int(a["assignment_id"]))
    if a.get("order_id"):
        q = q.filter(Expense.order_id == int(a["order_id"]))
    if a.get("from_date"):
        q = q.filter(Expense.expense_date >= parse_date(a["from_date"]))
    if a.get("to_date"):
        q = q.filter(Expense.expense_date <= parse_date(a["to_date"]))
    if a.get("payment_method"):
        q = q.filter(Expense.payment_method == a["payment_method"])
    if a.get("search"):
        term = f"%{a['search']}%"
        q = q.filter(db.or_(Expense.description.ilike(term), Expense.notes.ilike(term)))
    rows = q.order_by(Expense.expense_date.desc(), Expense.id.desc()).all()
    result = []
    for e in rows:
        item = e.to_dict()
        item["attachment_count"] = len(e.attachments)
        result.append(item)
    totals = {
        "estimated": round(sum(r["estimated_amount"] for r in result), 2),
        "actual": round(sum(r["actual_amount"] for r in result), 2),
        "paid": round(sum(r["paid_amount"] for r in result), 2),
    }
    return jsonify({"items": result, "totals": totals})


@app.post("/api/expenses")
@auth_required
def create_expense():
    data = request.get_json(silent=True) or {}
    if not (data.get("description") or "").strip():
        return jsonify({"error": "Expense description is required"}), 400
    if num(data.get("actual_amount")) < 0:
        return jsonify({"error": "Amount cannot be negative"}), 400
    e = Expense(expense_date=date.today())
    apply_expense(data, e)
    db.session.add(e)
    db.session.flush()
    audit("expense", e.id, "create", f"{e.category} Rs {e.actual_amount}")
    db.session.commit()
    return jsonify(e.to_dict()), 201


@app.put("/api/expenses/<int:eid>")
@auth_required
def update_expense(eid):
    e = db.get_or_404(Expense, eid)
    data = request.get_json(silent=True) or {}
    apply_expense(data, e)
    audit("expense", e.id, "update", f"{e.category} Rs {e.actual_amount}")
    db.session.commit()
    return jsonify(e.to_dict())


@app.delete("/api/expenses/<int:eid>")
@auth_required
def delete_expense(eid):
    e = db.get_or_404(Expense, eid)
    for att in Attachment.query.filter_by(expense_id=eid).all():
        db.session.delete(att)
    db.session.delete(e)
    db.session.commit()
    return jsonify({"message": "Expense removed"})


# ---------------------------------------------------------------------------
# Stock
# ---------------------------------------------------------------------------

@app.get("/api/stock")
@auth_required
def list_stock():
    if not stock_enabled():
        return jsonify([])
    rows = StockItem.query.order_by(StockItem.stock_date.desc(), StockItem.material_code, StockItem.name).all()
    return jsonify([s.to_dict() for s in rows])


def _stock_item_from_row(data, existing=None):
    name = str(data.get("name") or data.get("description") or data.get("material_description") or "").strip()
    code = str(data.get("material_code") or "").strip()
    if not name:
        return None, "Description is required"
    row = existing or StockItem(name=name)
    row.name = name
    if "material_code" in data or code or not existing:
        row.material_code = code or (existing.material_code if existing else "") or ""
    category = str(data.get("category") or "").strip()
    if category or not existing:
        row.category = category or (existing.category if existing else "Electrical") or "Electrical"
    if "unit" in data or not existing:
        row.unit = str(data.get("unit") or "").strip()
    if "quantity" in data or not existing:
        row.quantity = num(data.get("quantity"), row.quantity if existing else 0)
    if "reorder_level" in data or not existing:
        row.reorder_level = num(data.get("reorder_level"), row.reorder_level if existing else 0)
    if "unit_price" in data or "unit_rate" in data or not existing:
        price = data.get("unit_price")
        if price in (None, ""):
            price = data.get("unit_rate")
        row.unit_price = num(price, row.unit_price if existing else 0)
    supplier = data.get("supplier_name")
    if supplier is not None or not existing:
        row.supplier_name = str(supplier or (existing.supplier_name if existing else "") or "")
    if "remarks" in data or not existing:
        row.remarks = str(data.get("remarks") or (existing.remarks if existing else "") or "")
    if "stock_date" in data:
        row.stock_date = parse_date(data.get("stock_date"), "Stock date") if data.get("stock_date") else None
    if "active" in data:
        row.active = bool(data.get("active"))
    elif not existing:
        row.active = True
    return row, None


@app.post("/api/stock")
@auth_required
def create_stock():
    require_stock_enabled()
    data = request.get_json(silent=True) or {}
    s, err = _stock_item_from_row(data)
    if err:
        return jsonify({"error": err}), 400
    db.session.add(s)
    db.session.commit()
    return jsonify(s.to_dict()), 201


@app.post("/api/stock/import")
@auth_required
def import_stock():
    require_stock_enabled()
    data = request.get_json(silent=True) or {}
    rows = data.get("rows")
    if not isinstance(rows, list):
        abort(400, description="Stock rows are required")
    stock_date = parse_date(data.get("stock_date"), "Stock date")
    if not stock_date:
        abort(400, description="Stock date is required")
    by_code = { (s.material_code or "").strip().lower(): s for s in StockItem.query.all() if (s.material_code or "").strip() }
    by_name = { (s.name or "").strip().lower(): s for s in StockItem.query.all() }
    created = 0
    updated = 0
    saved = []
    for idx, raw in enumerate(rows or []):
        name = str(raw.get("name") or raw.get("description") or raw.get("material_description") or "").strip()
        code = str(raw.get("material_code") or "").strip()
        qty = raw.get("quantity")
        price = raw.get("unit_price") if raw.get("unit_price") not in (None, "") else raw.get("unit_rate")
        remarks = str(raw.get("remarks") or "").strip()
        if not name and not code and qty in (None, "", 0) and price in (None, "", 0) and not remarks:
            continue
        if not name:
            abort(400, description=f"Row {idx + 1}: description is required")
        current = by_code.get(code.lower()) if code else None
        if current is None:
            current = by_name.get(name.lower())
        raw = dict(raw or {})
        raw["stock_date"] = stock_date.isoformat()
        row, err = _stock_item_from_row(raw, current)
        if err:
            abort(400, description=f"Row {idx + 1}: {err}")
        if current:
            updated += 1
        else:
            db.session.add(row)
            created += 1
        if code:
            by_code[code.lower()] = row
        by_name[name.lower()] = row
        saved.append(row)
    if not saved:
        abort(400, description="Paste at least one stock row with a description")
    db.session.commit()
    return jsonify({
        "rows": [s.to_dict() for s in saved],
        "count": len(saved),
        "created": created,
        "updated": updated,
    }), 201


@app.put("/api/stock/<int:sid>")
@auth_required
def update_stock(sid):
    require_stock_enabled()
    s = db.get_or_404(StockItem, sid)
    data = request.get_json(silent=True) or {}
    row, err = _stock_item_from_row(data, s)
    if err:
        return jsonify({"error": err}), 400
    db.session.commit()
    return jsonify(row.to_dict())


@app.delete("/api/stock/<int:sid>")
@auth_required
def delete_stock(sid):
    require_stock_enabled()
    s = db.get_or_404(StockItem, sid)
    if Material.query.filter_by(stock_item_id=sid).count():
        return jsonify({"error": "Stock item is linked to materials. Deactivate instead."}), 400
    db.session.delete(s)
    db.session.commit()
    return jsonify({"message": "Stock item removed"})


# ---------------------------------------------------------------------------
# Attachments
# ---------------------------------------------------------------------------

def file_kind(mime, name):
    lower = (name or "").lower()
    mime = (mime or "").lower()
    if "pdf" in mime or lower.endswith(".pdf"):
        return "pdf"
    if lower.endswith(".xlsx") or lower.endswith(".xls") or "spreadsheet" in mime or "excel" in mime:
        return "excel"
    return "image"


@app.post("/api/attachments")
@auth_required
def upload_attachment():
    if "file" not in request.files:
        return jsonify({"error": "No file was provided"}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"error": "No file selected"}), 400
    ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        return jsonify({"error": "Only images (PNG, JPG, GIF, WEBP), PDF and Excel (.xlsx, .xls) files are allowed"}), 400
    data = f.read()
    if len(data) > MAX_FILE_BYTES:
        return jsonify({"error": "File exceeds the 10 MB limit"}), 400
    safe = secure_filename(f.filename) or f"file.{ext}"
    stored = f"{uuid.uuid4().hex}_{safe}"
    (UPLOAD_DIR / stored).write_bytes(data)
    att = Attachment(
        original_name=f.filename,
        stored_name=stored,
        mime_type=f.mimetype or "",
        size_bytes=len(data),
        category=request.form.get("category", "Other"),
        assignment_id=request.form.get("assignment_id") or None,
        order_id=request.form.get("order_id") or None,
        division_id=request.form.get("division_id") or None,
        labourer_id=request.form.get("labourer_id") or None,
        expense_id=request.form.get("expense_id") or None,
        advance_id=request.form.get("advance_id") or None,
        uploaded_by=g.user.username,
    )
    db.session.add(att)
    db.session.flush()
    audit("attachment", att.id, "upload", att.original_name)
    db.session.commit()
    return jsonify(att.to_dict()), 201


@app.get("/api/attachments")
@auth_required
def list_attachments():
    q = Attachment.query
    for field in ("assignment_id", "order_id", "division_id", "labourer_id", "expense_id", "advance_id"):
        if request.args.get(field):
            q = q.filter(getattr(Attachment, field) == int(request.args[field]))
    if request.args.get("category"):
        q = q.filter(Attachment.category == request.args["category"])
    if request.args.get("search"):
        q = q.filter(Attachment.original_name.ilike(f"%{request.args['search']}%"))
    rows = q.order_by(Attachment.created_at.desc()).all()
    return jsonify([r.to_dict() for r in rows])


def get_attachment_file(aid):
    att = db.get_or_404(Attachment, aid)
    path = UPLOAD_DIR / att.stored_name
    if not path.exists():
        abort(404)
    return att, path


@app.get("/api/attachments/<int:aid>/download")
@auth_required
def download_attachment(aid):
    att, path = get_attachment_file(aid)
    return send_file(path, as_attachment=True, download_name=att.original_name, mimetype=att.mime_type or None)


@app.get("/api/attachments/<int:aid>/preview")
@auth_required
def preview_attachment(aid):
    att, path = get_attachment_file(aid)
    return send_file(path, mimetype=att.mime_type or None)


@app.delete("/api/attachments/<int:aid>")
@auth_required
def delete_attachment(aid):
    att = db.get_or_404(Attachment, aid)
    path = UPLOAD_DIR / att.stored_name
    if path.exists():
        path.unlink()
    if att.order_id:
        order = db.session.get(WorkOrder, att.order_id)
        if order and order.pdf_attachment_id == att.id:
            order.pdf_attachment_id = None
    db.session.delete(att)
    db.session.commit()
    return jsonify({"message": "Attachment removed"})


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@app.get("/api/dashboard")
@auth_required
def dashboard():
    today = date.today()
    args = request.args
    from_date = parse_date(args.get("from_date")) if args.get("from_date") else today - timedelta(days=30)
    to_date = parse_date(args.get("to_date")) if args.get("to_date") else today

    def scoped(q):
        q = q.filter(Assignment.work_date >= from_date, Assignment.work_date <= to_date)
        if args.get("division_id"):
            q = q.filter(Assignment.division_id == int(args["division_id"]))
        if args.get("supply_id"):
            q = q.filter(Assignment.supply_id == int(args["supply_id"]))
        if args.get("substation_id"):
            q = q.filter(Assignment.substation_id == int(args["substation_id"]))
        if args.get("order_id"):
            q = q.filter(Assignment.order_id == int(args["order_id"]))
        if args.get("labourer_id"):
            q = q.filter(Assignment.labourers.any(Labourer.id == int(args["labourer_id"])))
        if args.get("status"):
            q = q.filter(Assignment.status == args["status"])
        return q

    assignments = scoped(Assignment.query).all()
    costs = [assignment_with_costs(a) for a in assignments]

    active_orders = WorkOrder.query.filter(~WorkOrder.status.in_(["Completed", "Cancelled", "Closed"])).count()
    active_labourers = Labourer.query.filter_by(active=True).count()
    todays = Assignment.query.filter(Assignment.work_date == today).all()
    in_progress = sum(1 for a in assignments if a.status == "In Progress")
    completed = sum(1 for a in assignments if a.status == "Completed")
    pending = sum(1 for a in assignments if a.status in ("Not Started", "On Hold"))
    cancelled = sum(1 for a in assignments if a.status == "Cancelled")
    materials_pending = Material.query.filter(Material.status.in_(["Required", "Requested"])).count()
    low_stock = StockItem.query.filter(StockItem.quantity <= StockItem.reorder_level).count() if stock_enabled() else 0

    estimated_total = round(sum(c["total_estimated"] for c in costs), 2)
    actual_total = round(sum(c["total_actual"] for c in costs), 2)
    material_estimated = round(sum(c["estimated_material_cost"] for c in costs), 2)
    material_actual = round(sum(c["material_actual"] for c in costs), 2)
    labour_estimated = round(sum(c["estimated_labour_cost"] for c in costs), 2)
    labour_actual = round(sum(c["labour_actual"] for c in costs), 2)
    other_actual = round(sum(c["expense_actual"] for c in costs), 2)
    paid_total = round(sum(c.get("paid_amount") or 0 for c in costs), 2)
    balance_total = round(sum(c.get("balance_due") or 0 for c in costs), 2)
    payment_breakdown = [
        {"status": s, "count": sum(1 for c in costs if c.get("payment_status") == s)}
        for s in ["Unpaid", "Partially Paid", "Paid"]
    ]
    adhoc_count = sum(1 for a in assignments if not a.order_id)
    with_order_count = sum(1 for a in assignments if a.order_id)
    overdue = sum(1 for a in assignments if a.expected_completion and a.expected_completion < today
                  and a.status not in ("Completed", "Cancelled"))
    budget_util = round((actual_total / estimated_total) * 100, 1) if estimated_total else 0

    # Status breakdown
    statuses = ["Not Started", "In Progress", "On Hold", "Completed", "Cancelled"]
    status_breakdown = [{"status": s, "count": sum(1 for a in assignments if a.status == s)} for s in statuses]
    priority_breakdown = [
        {"priority": p, "count": sum(1 for a in assignments if a.priority == p)}
        for p in ["Low", "Medium", "High", "Urgent"]
    ]

    # Last 7 day trend
    trend = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        day_assignments = Assignment.query.filter(Assignment.work_date == d).all()
        trend.append({
            "date": d.isoformat(),
            "label": d.strftime("%d-%m"),
            "assignments": len(day_assignments),
            "estimated": round(sum(assignment_with_costs(x)["total_estimated"] for x in day_assignments), 2),
            "actual": round(sum(assignment_with_costs(x)["total_actual"] for x in day_assignments), 2),
        })

    divisions = []
    for d in Division.query.filter_by(active=True).order_by(Division.name).all():
        div_assignments = [a for a in assignments if a.division_id == d.id]
        div_costs = [assignment_with_costs(a) for a in div_assignments]
        divisions.append({
            "id": d.id,
            "name": d.name,
            "assignments": len(div_assignments),
            "completed": sum(1 for a in div_assignments if a.status == "Completed"),
            "estimated": round(sum(c["total_estimated"] for c in div_costs), 2),
            "actual": round(sum(c["total_actual"] for c in div_costs), 2),
        })

    recent = sorted(costs, key=lambda x: (x["work_date"] or "", x["id"]), reverse=True)[:8]
    upcoming = sorted(
        [c for c in costs if c["expected_completion"] and c["status"] not in ("Completed", "Cancelled")],
        key=lambda x: x["expected_completion"],
    )[:6]
    overdue_items = [
        c for c in costs
        if c["expected_completion"] and c["expected_completion"] < today.isoformat()
        and c["status"] not in ("Completed", "Cancelled")
    ][:8]

    return jsonify({
        "period": {"from": from_date.isoformat(), "to": to_date.isoformat()},
        "metrics": {
            "active_orders": active_orders,
            "todays_tasks": len(todays),
            "active_labourers": active_labourers,
            "in_progress": in_progress,
            "completed": completed,
            "pending": pending,
            "cancelled": cancelled,
            "materials_pending": materials_pending,
            "low_stock": low_stock,
            "estimated_total": estimated_total,
            "actual_total": actual_total,
            "material_estimated": material_estimated,
            "material_actual": material_actual,
            "labour_estimated": labour_estimated,
            "labour_actual": labour_actual,
            "other_actual": other_actual,
            "budget_utilization": budget_util,
            "overdue": overdue,
            "variance": round(estimated_total - actual_total, 2),
            "paid_total": paid_total,
            "balance_total": balance_total,
            "adhoc_count": adhoc_count,
            "with_order_count": with_order_count,
        },
        "status_breakdown": status_breakdown,
        "priority_breakdown": priority_breakdown,
        "payment_breakdown": payment_breakdown,
        "trend": trend,
        "divisions": divisions,
        "recent_assignments": recent,
        "upcoming": upcoming,
        "overdue_items": overdue_items,
        "labourers_today": [l.to_dict() for l in Labourer.query.filter_by(active=True).order_by(Labourer.full_name).limit(50).all()],
        "attendance_today": attendance_mod.daily_sheet(today, Labourer.query.filter_by(active=True).order_by(Labourer.full_name).all()),
        "settings": company_meta(),
    })


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

REPORTS = {
    "daily-labour": "Daily Labour Allocation",
    "labour-history": "Labourer-wise Work History",
    "order-progress": "Order-wise Work Progress",
    "division": "Division-wise Assignments",
    "materials": "Material Requirements and Usage",
    "expenses": "Daily and Monthly Expenses",
    "costs": "Estimated versus Actual Costs",
    "completed": "Completed Work and Documentation",
    "advances": "Labour Advance Payments",
    "consolidated-payroll": "Consolidated Payroll Register",
}


@app.get("/api/reports/types")
@auth_required
def report_types():
    return jsonify([{"key": k, "label": v} for k, v in REPORTS.items()])


def report_rows(kind):
    a = request.args
    from_date = parse_date(a.get("from_date")) if a.get("from_date") else None
    to_date = parse_date(a.get("to_date")) if a.get("to_date") else None
    division_id = int(a["division_id"]) if a.get("division_id") else None
    supply_id = int(a["supply_id"]) if a.get("supply_id") else None
    substation_id = int(a["substation_id"]) if a.get("substation_id") else None
    order_id = int(a["order_id"]) if a.get("order_id") else None
    labourer_id = int(a["labourer_id"]) if a.get("labourer_id") else None
    status = a.get("status")
    assignment_type = (a.get("assignment_type") or "").strip()

    def site_label(obj):
        if getattr(obj, "supply", None):
            return f"{obj.supply.name} ({obj.supply.code})"
        if getattr(obj, "substation", None):
            return f"{obj.substation.name} ({obj.substation.code})"
        return "Not Applicable"

    def scope_assignments(q):
        if from_date:
            q = q.filter(assignment_report_date_expr() >= from_date)
        if to_date:
            q = q.filter(assignment_report_date_expr() <= to_date)
        if division_id:
            q = q.filter(Assignment.division_id == division_id)
        if supply_id:
            q = q.filter(Assignment.supply_id == supply_id)
        if substation_id:
            q = q.filter(Assignment.substation_id == substation_id)
        if order_id:
            q = q.filter(Assignment.order_id == order_id)
        if labourer_id:
            q = q.filter(Assignment.labourers.any(Labourer.id == labourer_id))
        if status:
            q = q.filter(Assignment.status == status)
        if assignment_type in ("With Order", "with_order"):
            q = q.filter(Assignment.order_id.isnot(None))
        elif assignment_type in ("Adhoc", "adhoc"):
            q = q.filter(Assignment.order_id.is_(None))
        return q.order_by(Assignment.work_date.desc()).all()

    if kind == "daily-labour":
        rows = []
        for asg in scope_assignments(Assignment.query):
            if asg.labourers:
                for l in asg.labourers:
                    att_row = LabourAttendance.query.filter_by(labourer_id=l.id, work_date=asg.work_date).first()
                    rows.append([
                        asg.work_date.strftime("%d-%m-%Y") if asg.work_date else "",
                        asg.assignment_code, l.labour_code, l.full_name, l.category,
                        l.daily_wage or 0, asg.division.name if asg.division else "",
                        site_label(asg),
                        asg.order.order_number if asg.order else "Adhoc",
                        asg.site_location or "", asg.status, asg.assignment_type,
                        att_row.status if att_row else attendance_mod.UNMARKED,
                    ])
            else:
                rows.append([
                    asg.work_date.strftime("%d-%m-%Y") if asg.work_date else "",
                    asg.assignment_code, "", "Unassigned", "", 0,
                    asg.division.name if asg.division else "",
                    site_label(asg),
                    asg.order.order_number if asg.order else "Adhoc",
                    asg.site_location or "", asg.status, asg.assignment_type, "",
                ])
        headers = ["Work Date", "Assignment", "Labour ID", "Labourer", "Category", "Daily Wage",
                   "Division", "Supply / Substation", "Order", "Site", "Status", "Assignment Type", "Attendance"]
        title = "Daily Labour Allocation"

    elif kind == "labour-history":
        rows = []
        for l in Labourer.query.order_by(Labourer.full_name).all():
            for asg in sorted(l.assignments, key=lambda x: x.report_date or date.min, reverse=True):
                report_date = asg.report_date
                if from_date and report_date and report_date < from_date:
                    continue
                if to_date and report_date and report_date > to_date:
                    continue
                if division_id and asg.division_id != division_id:
                    continue
                if supply_id and asg.supply_id != supply_id:
                    continue
                if substation_id and asg.substation_id != substation_id:
                    continue
                if order_id and asg.order_id != order_id:
                    continue
                if labourer_id and l.id != labourer_id:
                    continue
                if status and asg.status != status:
                    continue
                if assignment_type in ("With Order", "with_order") and not asg.order_id:
                    continue
                if assignment_type in ("Adhoc", "adhoc") and asg.order_id:
                    continue
                att_row = LabourAttendance.query.filter_by(labourer_id=l.id, work_date=asg.work_date).first()
                rows.append([
                    l.labour_code, l.full_name, l.category, l.daily_wage or 0,
                    asg.work_date.strftime("%d-%m-%Y") if asg.work_date else "",
                    asg.assignment_code, asg.project_description or "",
                    asg.division.name if asg.division else "",
                    site_label(asg),
                    asg.order.order_number if asg.order else "No order",
                    asg.status,
                    att_row.status if att_row else attendance_mod.UNMARKED,
                    asg.actual_labour_cost or asg.estimated_labour_cost or 0,
                ])
        headers = ["Labour ID", "Labourer", "Category", "Daily Wage", "Work Date", "Assignment",
                   "Work", "Division", "Supply / Substation", "Order", "Status", "Attendance", "Labour Cost"]
        title = "Labourer-wise Work History"

    elif kind == "order-progress":
        rows = []
        for o in WorkOrder.query.order_by(WorkOrder.order_number).all():
            if division_id and o.division_id != division_id:
                continue
            if supply_id and o.supply_id != supply_id:
                continue
            if substation_id and o.substation_id != substation_id:
                continue
            if order_id and o.id != order_id:
                continue
            c = order_costs(o)
            rows.append([
                o.order_number, o.order_date.strftime("%d-%m-%Y") if o.order_date else "",
                o.client_name or "", o.project_name or "", o.division.name if o.division else "",
                site_label(o),
                o.labour_value or 0, o.scheme_value or 0, c["assignment_count"],
                c["completed_count"], f"{c['progress']}%", c["estimated_cost"],
                c["actual_cost"], o.status,
            ])
        headers = ["Order No", "Order Date", "Client", "Project", "Division", "Supply / Substation",
                   "Labour Value", "Scheme Value", "Assignments", "Completed", "Progress", "Est. Cost",
                   "Actual Cost", "Status"]
        title = "Order-wise Work Progress"

    elif kind == "division":
        rows = []
        divisions = Division.query.all()
        for d in divisions:
            if division_id and d.id != division_id:
                continue
            asgs = scope_assignments(Assignment.query.filter(Assignment.division_id == d.id))
            costs = [assignment_with_costs(x) for x in asgs]
            rows.append([
                d.name, d.location or "",
                len(d.supplies), len(d.substations),
                d.orders.__len__(), len(asgs),
                sum(1 for x in asgs if x.status == "Completed"),
                sum(1 for x in asgs if x.status == "In Progress"),
                round(sum(c["estimated_labour_cost"] for c in costs), 2),
                round(sum(c["estimated_material_cost"] for c in costs), 2),
                round(sum(c["total_estimated"] for c in costs), 2),
                round(sum(c["total_actual"] for c in costs), 2),
            ])
        headers = ["Division", "Location", "Supplies", "Substations", "Orders", "Assignments", "Completed", "In Progress",
                   "Est. Labour", "Est. Material", "Total Estimated", "Total Actual"]
        title = "Division-wise Assignments"

    elif kind == "materials":
        rows = []
        q = Material.query
        if status:
            q = q.filter(Material.status == status)
        materials = q.order_by(Material.id.desc()).all()
        for m in materials:
            asg = m.assignment
            if not asg:
                continue
            if division_id and asg.division_id != division_id:
                continue
            if supply_id and asg.supply_id != supply_id:
                continue
            if substation_id and asg.substation_id != substation_id:
                continue
            if order_id and asg.order_id != order_id:
                continue
            if labourer_id and not any(l.id == labourer_id for l in asg.labourers):
                continue
            if from_date and asg.work_date and asg.work_date < from_date:
                continue
            if to_date and asg.work_date and asg.work_date > to_date:
                continue
            rows.append([
                m.name, m.category or "", m.specification or "", m.qty_required or 0, m.unit or "",
                m.estimated_unit_price or 0, m.estimated_total,
                m.qty_used or 0, m.actual_unit_price or 0, m.actual_total,
                m.supplier_name or "", m.status,
                asg.assignment_code, asg.work_date.strftime("%d-%m-%Y") if asg.work_date else "",
                asg.division.name if asg.division else "", site_label(asg),
            ])
        headers = ["Material", "Category", "Specification", "Qty Required", "Unit",
                   "Est. Unit Price", "Est. Total", "Qty Used", "Actual Unit Price",
                   "Actual Total", "Supplier", "Status", "Assignment", "Work Date",
                   "Division", "Supply / Substation"]
        title = "Material Requirements and Usage"

    elif kind == "expenses":
        rows = []
        q = Expense.query
        if from_date:
            q = q.filter(Expense.expense_date >= from_date)
        if to_date:
            q = q.filter(Expense.expense_date <= to_date)
        if division_id:
            q = q.filter(Expense.division_id == division_id)
        if supply_id:
            q = q.filter(db.or_(
                Expense.assignment.has(Assignment.supply_id == supply_id),
                Expense.order.has(WorkOrder.supply_id == supply_id),
            ))
        if substation_id:
            q = q.filter(db.or_(
                Expense.assignment.has(Assignment.substation_id == substation_id),
                Expense.order.has(WorkOrder.substation_id == substation_id),
            ))
        if order_id:
            q = q.filter(Expense.order_id == order_id)
        for e in q.order_by(Expense.expense_date.desc()).all():
            if labourer_id and not (e.assignment and any(l.id == labourer_id for l in e.assignment.labourers)):
                continue
            rows.append([
                e.expense_date.strftime("%d-%m-%Y") if e.expense_date else "",
                e.category, e.description or "",
                e.division.name if e.division else "",
                site_label(e.assignment or e.order) if (e.assignment or e.order) else "Not Applicable",
                e.order.order_number if e.order else "",
                e.assignment.assignment_code if e.assignment else "",
                e.estimated_amount or 0, e.actual_amount or 0, e.paid_amount or 0,
                (e.actual_amount or 0) - (e.paid_amount or 0),
                e.payment_method or "", e.notes or "",
            ])
        headers = ["Date", "Category", "Description", "Division", "Supply / Substation", "Order", "Assignment",
                   "Estimated", "Actual", "Paid", "Balance", "Payment Method", "Notes"]
        title = "Daily and Monthly Expenses"

    elif kind == "costs":
        rows = []
        for asg in scope_assignments(Assignment.query):
            c = assignment_with_costs(asg)
            rows.append([
                asg.assignment_code,
                asg.work_date.strftime("%d-%m-%Y") if asg.work_date else "",
                asg.assignment_type,
                asg.order.order_number if asg.order else "Adhoc",
                asg.division.name if asg.division else "",
                site_label(asg),
                asg.project_description or "",
                c["estimated_labour_cost"], c["labour_actual"],
                c["estimated_material_cost"], c["material_actual"],
                c["other_estimated_expenses"], c["expense_actual"],
                c["total_estimated"], c["total_actual"], c["variance"],
                c.get("payment_status") or "Unpaid", c.get("paid_amount") or 0, c.get("balance_due") or 0,
            ])
        headers = ["Assignment", "Work Date", "Type", "Order", "Division", "Supply / Substation", "Work",
                   "Est. Labour", "Actual Labour", "Est. Material", "Actual Material",
                   "Other Estimated", "Other Actual", "Total Estimated", "Total Actual", "Variance",
                   "Payment Status", "Paid", "Balance"]
        title = "Estimated versus Actual Costs"

    elif kind == "completed":
        rows = []
        asgs = scope_assignments(Assignment.query.filter(Assignment.status == "Completed"))
        for asg in asgs:
            atts = Attachment.query.filter_by(assignment_id=asg.id).count()
            c = assignment_with_costs(asg)
            rows.append([
                asg.assignment_code,
                asg.work_date.strftime("%d-%m-%Y") if asg.work_date else "",
                asg.assignment_type,
                asg.order.order_number if asg.order else "Adhoc",
                asg.division.name if asg.division else "",
                site_label(asg),
                asg.project_description or "",
                asg.completed_at.strftime("%d-%m-%Y") if asg.completed_at else (asg.expected_completion.strftime("%d-%m-%Y") if asg.expected_completion else ""),
                ", ".join(l.full_name for l in asg.labourers),
                c["total_estimated"], c["total_actual"], c.get("payment_status") or "Unpaid",
                c.get("paid_amount") or 0, c.get("balance_due") or 0, atts,
            ])
        headers = ["Assignment", "Work Date", "Type", "Order", "Division", "Supply / Substation", "Work", "Completed On",
                   "Labourers", "Total Estimated", "Total Actual", "Payment Status", "Paid", "Balance", "Documents"]
        title = "Completed Work and Documentation"

    elif kind == "advances":
        method = (a.get("payment_method") or "").strip()
        recovery_status = (a.get("recovery_status") or status or "").strip().lower()
        status_map = {
            "open": "open",
            "pending": "open",
            "partial": "partial",
            "partially recovered": "partial",
            "partially adjusted": "partial",
            "recovered": "recovered",
            "fully recovered": "recovered",
            "fully adjusted": "recovered",
            "outstanding": "open",
            "reversed": "reversed",
        }
        wanted = status_map.get(recovery_status, recovery_status)
        rows = []
        q = LabourAdvance.query.order_by(LabourAdvance.advance_date.desc(), LabourAdvance.id.desc())
        if labourer_id:
            q = q.filter(LabourAdvance.labourer_id == labourer_id)
        if from_date:
            q = q.filter(LabourAdvance.advance_date >= from_date)
        if to_date:
            q = q.filter(LabourAdvance.advance_date <= to_date)
        if method:
            q = q.filter(LabourAdvance.payment_method == method)
        for row in q.all():
            current = row.display_status()
            if wanted and current != wanted:
                continue
            recoveries = [r for r in row.recoveries if not getattr(r, "reversed_at", None)]
            months = ", ".join(sorted({
                r.line.settlement.month for r in recoveries if r.line and r.line.settlement and r.line.settlement.month
            }))
            rows.append([
                row.advance_code or f"ADV-{row.id:04d}",
                row.labourer.labour_code if row.labourer else "",
                row.labourer.full_name if row.labourer else "",
                row.advance_date.strftime("%d-%m-%Y") if row.advance_date else "",
                row.amount or 0,
                row.recovered_amount(),
                row.outstanding_amount(),
                row.payment_method or "Cash",
                row.reference_number or "",
                display_advance_status(current),
                row.notes or "",
                months,
                row.created_by or "",
            ])
        headers = [
            "Advance ID", "Labour ID", "Labourer", "Date", "Amount", "Recovered", "Outstanding",
            "Payment Method", "Reference", "Status", "Remarks", "Settlement periods", "Recorded by",
        ]
        title = "Labour Advance Payments"

    elif kind == "consolidated-payroll":
        try:
            start, end = resolve_payroll_period(a)
        except ValueError as exc:
            abort(400, description=str(exc))
        payload = build_consolidated_payroll_payload(start, end, {
            "labourer_id": str(labourer_id) if labourer_id else a.get("labourer_id") or "",
            "salary_type": a.get("salary_type") or "",
            "payment_status": a.get("payment_status") or "",
            "search": a.get("search") or "",
        })
        headers, rows = payroll_register_table(payload.get("lines") or [])
        title = "Consolidated Payroll Register"
        company = company_meta()
        month_items = payload.get("months") or []
        status_raw = str(payload.get("status") or "new").lower()
        status_text = "Consolidated Report" if len(month_items) > 1 else {
            "finalized": "Finalized", "reviewed": "Reviewed",
        }.get(status_raw, "Draft")
        meta = {
            "from": start.strftime("%d-%m-%Y"),
            "to": end.strftime("%d-%m-%Y"),
            "period_text": f"{start.strftime('%d-%m-%Y')} to {end.strftime('%d-%m-%Y')}",
            "status_text": status_text,
            "months": month_items,
            "totals": payload.get("totals") or {},
            "generated": datetime.now().strftime("%d-%m-%Y %H:%M"),
            **company,
        }
        return title, headers, rows, meta
    else:
        abort(404)

    meta = {
        "from": from_date.strftime("%d-%m-%Y") if from_date else "",
        "to": to_date.strftime("%d-%m-%Y") if to_date else "",
        **company_meta(),
    }
    return title, headers, rows, meta


@app.get("/api/reports/preview")
@auth_required
def report_preview():
    kind = request.args.get("type", "costs")
    if kind not in REPORTS:
        return jsonify({"error": "Unknown report type"}), 400
    title, headers, rows, meta = report_rows(kind)
    numeric_keywords = ["Cost", "Estimated", "Actual", "Paid", "Balance", "Wage",
                        "Price", "Total", "Value", "Qty", "Budget", "Amount", "Recovered", "Outstanding"]
    currency_keywords = ["Cost", "Estimated", "Actual", "Paid", "Balance", "Wage",
                         "Price", "Total", "Value", "Budget", "Amount", "Recovered", "Outstanding"]
    numeric_cols = [i for i, h in enumerate(headers) if any(k in h for k in numeric_keywords)]
    currency_cols = [i for i, h in enumerate(headers)
                     if any(k in h for k in currency_keywords) and "Qty" not in h]
    if kind == "consolidated-payroll":
        numeric_cols = [i for i, h in enumerate(headers) if h in {
            "Present / Qty", "OT Hrs", "Base (INR)", "OT Pay (INR)", "Additions (INR)", "Gross (INR)",
            "Opening Adv (INR)", "Adv Given (INR)", "Adv Deducted (INR)", "Closing Adv (INR)",
            "Other Ded. (INR)", "Net Payable (INR)", "Already Paid (INR)", "Balance Payable (INR)",
        }]
        currency_cols = [i for i in numeric_cols if headers[i] != "Present / Qty"]
    totals = None
    if numeric_cols and rows:
        totals = []
        for i in range(len(headers)):
            if i in numeric_cols:
                values = []
                for r in rows:
                    try:
                        values.append(float(r[i]))
                    except (TypeError, ValueError):
                        pass
                totals.append(round(sum(values), 2))
            else:
                totals.append("")
    return jsonify({"key": kind, "title": title, "headers": headers, "rows": rows,
                    "numeric_cols": numeric_cols, "currency_cols": currency_cols,
                    "totals": totals, "meta": meta})


@app.get("/api/reports/export")
@auth_required
def report_export():
    kind = request.args.get("type", "costs")
    fmt = request.args.get("format", "excel")
    if kind not in REPORTS:
        return jsonify({"error": "Unknown report type"}), 400
    title, headers, rows, meta = report_rows(kind)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    filename = f"{kind}-{stamp}.{'xlsx' if fmt == 'excel' else 'pdf'}"
    if kind == "consolidated-payroll":
        try:
            start, end = resolve_payroll_period(request.args)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        payload = build_consolidated_payroll_payload(start, end, {
            "labourer_id": request.args.get("labourer_id") or "",
            "salary_type": request.args.get("salary_type") or "",
            "payment_status": request.args.get("payment_status") or "",
            "search": request.args.get("search") or "",
        })
        if fmt == "excel":
            buf = build_consolidated_payroll_workbook(payload, meta)
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            filename = f"Consolidated_Payroll_Register_{start.isoformat()}_to_{end.isoformat()}.xlsx"
        else:
            buf = build_consolidated_payroll_pdf(payload, meta)
            mime = "application/pdf"
            filename = f"Consolidated_Payroll_Register_{start.isoformat()}_to_{end.isoformat()}.pdf"
        return send_file(buf, as_attachment=True, download_name=filename, mimetype=mime)
    if fmt == "excel":
        buf = build_excel_report(title, headers, rows, meta)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        buf = build_pdf_report(title, headers, rows, meta)
        mime = "application/pdf"
    return send_file(buf, as_attachment=True, download_name=filename, mimetype=mime)


@app.get("/api/templates/shutdown")
@auth_required
def get_shutdown_template():
    return jsonify({
        "template": shutdown_workspace.TEMPLATE_KEY,
        "document": shutdown_workspace.normalize_document({}),
        "defaults": shutdown_workspace.normalize_document({}),
        "download": "/api/templates/shutdown/download",
        "preview": "/api/templates/shutdown/preview",
    })


@app.post("/api/templates/shutdown/preview")
@auth_required
def preview_shutdown_template():
    body = request.get_json(silent=True) or {}
    document = shutdown_workspace.normalize_document(body.get("document", body))
    buf = build_shutdown_form_pdf({"document": document})
    return send_file(buf, as_attachment=False, mimetype="application/pdf")


@app.post("/api/templates/shutdown/download")
@auth_required
def download_shutdown_template():
    body = request.get_json(silent=True) or {}
    row_id = body.get("id") if isinstance(body, dict) else None
    row = db.session.get(ShutdownForm, int(row_id)) if str(row_id or "").isdigit() else None
    if row is None:
        row = ShutdownForm(created_by=g.user.username, updated_by=g.user.username, status="Draft")
        _apply_shutdown_payload(row, body if isinstance(body, dict) else {})
        db.session.add(row)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            row.tracking_id = _next_shutdown_tracking_id(row.shutdown_date.year if row.shutdown_date else None)
            db.session.add(row)
            db.session.commit()
    elif isinstance(body.get("document"), dict):
        _apply_shutdown_payload(row, {"document": body["document"]}, allow_status=False)
    _issue_shutdown_row(row, g.user.username)
    row.updated_by = g.user.username
    db.session.commit()
    audit("shutdown", row.id, "issued", row.tracking_id or row.memo_no)
    db.session.commit()
    resp = send_file(
        _row_for_form_pdf(row),
        as_attachment=True,
        download_name=_shutdown_pdf_download_name(row),
        mimetype="application/pdf",
    )
    resp.headers["X-Shutdown-Id"] = str(row.id)
    resp.headers["X-Shutdown-Tracking-Id"] = row.tracking_id or ""
    resp.headers["X-Shutdown-Status"] = row.status or "Issued"
    return resp


def _parse_iso_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    return None


def _shutdown_workmen_int(value):
    digits = re.sub(r"[^\d]", "", str(value or ""))
    return int(digits) if digits else 0


def _shutdown_workmen_text(value):
    digits = re.sub(r"[^\d]", "", str(value or ""))[:3]
    if not digits:
        return ""
    return digits.zfill(2) if len(digits) == 1 else digits


def _next_shutdown_tracking_id(year=None):
    year = int(year or date.today().year)
    yy = f"{year % 100:02d}"
    prefix = f"SD-{yy}-"
    highest = 0
    rows = db.session.query(ShutdownForm.tracking_id).filter(
        ShutdownForm.tracking_id.ilike(f"{prefix}%")
    ).all()
    for (value,) in rows:
        m = re.search(r"(\d+)$", str(value or ""))
        if m:
            highest = max(highest, int(m.group(1)))
    return f"{prefix}{highest + 1:03d}"


def _shutdown_order_division(order):
    if not order:
        return ""
    try:
        return (order.division.name if order.division else "") or ""
    except Exception:  # noqa: BLE001
        return ""


def _apply_shutdown_payload(row, data, allow_status=False, default_status="Draft"):
    data = data if isinstance(data, dict) else {}
    raw_doc = None
    if isinstance(data.get("document"), dict):
        raw_doc = data["document"]
    elif isinstance(data.get("template_fields"), dict):
        raw_doc = data["template_fields"]
    document = shutdown_workspace.normalize_document(raw_doc or row.document())

    def pick(*keys):
        for key in keys:
            if key in data and data.get(key) is not None:
                return data.get(key)
        return None

    if "order_id" in data or "work_order_id" in data:
        order_id_raw = data.get("order_id") if "order_id" in data else data.get("work_order_id")
        if order_id_raw in (None, "", 0, "0", "null"):
            order_id = None
        else:
            try:
                order_id = int(order_id_raw)
            except (TypeError, ValueError):
                order_id = None
    else:
        order_id = row.order_id or row.work_order_id
    order = db.session.get(WorkOrder, order_id) if order_id else None
    if not order:
        order_id = None
    order_ref_raw = pick("order_ref", "work_order_number")
    order_ref = (str(order_ref_raw).strip() if order_ref_raw is not None else (row.order_ref or row.work_order_number or ""))
    if order:
        order_ref = order.order_number or order_ref

    status_raw = pick("status")
    if allow_status and status_raw is not None:
        status = str(status_raw).strip()
        valid = {s.lower(): s for s in SHUTDOWN_STATUSES}
        row.status = valid.get(status.lower(), row.status or default_status)
    elif not row.status:
        row.status = default_status
    if getattr(row, "status", None) not in SHUTDOWN_STATUSES:
        row.status = default_status if row.id is None else (row.status or "Draft")

    shutdown_date_raw = pick("shutdown_date", "date_of_works")
    if shutdown_date_raw is not None:
        shutdown_date = _parse_iso_date(shutdown_date_raw)
    else:
        shutdown_date = row.shutdown_date or _parse_iso_date(document.get("date_of_works"))
    memo_no = pick("memo_no")
    memo_no = (str(memo_no).strip() if memo_no is not None else (row.memo_no or document.get("memo_no") or ""))[:160]
    start_time = pick("start_time")
    start_time = (str(start_time).strip() if start_time is not None else (row.start_time or document.get("start_time") or ""))[:20]
    end_time = pick("end_time")
    end_time = (str(end_time).strip() if end_time is not None else (row.end_time or document.get("end_time") or ""))[:20]
    division = pick("division")
    if division is None:
        division = row.division or ""
    division = str(division).strip()[:160]
    if not division and order:
        division = _shutdown_order_division(order)[:160]
    division_region = pick("division_region")
    if division_region is None:
        division_region = row.division_region or document.get("division_region") or ""
    division_region = str(division_region).strip()[:200]
    location = pick("location")
    location = (str(location).strip() if location is not None else (row.location or document.get("location") or ""))[:300]
    work_subject = pick("work_subject", "subject")
    if work_subject is None:
        work_subject = row.work_subject or row.subject or document.get("subject") or ""
    work_subject = str(work_subject).strip()
    loi_no = pick("loi_no")
    loi_no = (str(loi_no).strip() if loi_no is not None else (row.loi_no or document.get("loi_no") or ""))[:160]
    feeder = pick("feeder")
    feeder = (str(feeder).strip() if feeder is not None else (row.feeder or document.get("feeder") or ""))[:300]
    workmen_raw = pick("workmen_count")
    if workmen_raw is not None:
        workmen_count = _shutdown_workmen_text(workmen_raw)
    else:
        workmen_count = _shutdown_workmen_text(row.workmen_count or document.get("workmen_count") or "")

    document["shutdown_date"] = shutdown_date.isoformat() if shutdown_date else ""
    document["date_of_works"] = shutdown_date.isoformat() if shutdown_date else ""
    document["start_time"] = start_time
    document["end_time"] = end_time
    document["memo_no"] = memo_no
    document["division"] = division
    document["division_region"] = division_region
    document["location"] = location
    document["subject"] = work_subject
    document["work_subject"] = work_subject
    document["loi_no"] = loi_no
    document["feeder"] = feeder
    document["workmen_count"] = workmen_count

    row.tracking_id = row.tracking_id or _next_shutdown_tracking_id(shutdown_date.year if shutdown_date else None)
    row.order_id = order_id
    row.work_order_id = order_id
    row.order_ref = order_ref[:120]
    row.work_order_number = order_ref[:80]
    row.memo_no = memo_no
    row.shutdown_date = shutdown_date
    row.start_time = start_time
    row.end_time = end_time
    row.division = division
    row.division_region = division_region
    row.location = location
    row.work_subject = work_subject
    row.subject = work_subject
    row.loi_no = loi_no
    row.feeder = feeder
    row.workmen_count = workmen_count
    document_json = json.dumps(document, ensure_ascii=False)
    row.template_fields_json = document_json
    row.document_json = document_json


def _issue_shutdown_row(row, username=""):
    if not row.tracking_id:
        row.tracking_id = _next_shutdown_tracking_id(row.shutdown_date.year if row.shutdown_date else None)
    status = row.status or "Draft"
    if status == "Draft":
        row.status = "Issued"
    if row.status == "Issued":
        if not row.issued_at:
            row.issued_at = datetime.utcnow()
        if not row.issued_by:
            row.issued_by = username or ""
    return row


def _serialize_shutdown(row):
    return row.to_dict()


def _shutdown_query_from_args(args, default_include_drafts=False):
    q = ShutdownForm.query
    term = (args.get("q") or args.get("search") or "").strip()
    if term:
        like = f"%{term}%"
        q = q.filter(db.or_(
            ShutdownForm.tracking_id.ilike(like),
            ShutdownForm.memo_no.ilike(like),
            ShutdownForm.work_subject.ilike(like),
            ShutdownForm.subject.ilike(like),
            ShutdownForm.feeder.ilike(like),
            ShutdownForm.location.ilike(like),
            ShutdownForm.division.ilike(like),
            ShutdownForm.division_region.ilike(like),
            ShutdownForm.order_ref.ilike(like),
            ShutdownForm.work_order_number.ilike(like),
            ShutdownForm.loi_no.ilike(like),
            ShutdownForm.work_order_number.ilike(like),
            ShutdownForm.subject.ilike(like),
        ))
    status = (args.get("status") or "").strip()
    if status and status.lower() not in ("all", "any"):
        q = q.filter(db.func.lower(ShutdownForm.status) == status.lower())
    division = (args.get("division") or "").strip()
    if division and division.lower() not in ("all", "any"):
        if division.lower() in ("unassigned", "__unassigned__"):
            q = q.filter(db.or_(ShutdownForm.division.is_(None), ShutdownForm.division == ""))
        else:
            q = q.filter(ShutdownForm.division == division)
    date_from = _parse_iso_date(args.get("from") or args.get("from_date"))
    date_to = _parse_iso_date(args.get("to") or args.get("to_date"))
    if date_from:
        q = q.filter(ShutdownForm.shutdown_date >= date_from)
    if date_to:
        q = q.filter(ShutdownForm.shutdown_date <= date_to)
    raw_include = args.get("include_drafts")
    if raw_include is None:
        include_drafts = default_include_drafts
    else:
        include_drafts = str(raw_include).strip().lower() in ("1", "true", "yes", "on")
    if not include_drafts:
        q = q.filter(db.func.lower(db.func.coalesce(ShutdownForm.status, "Draft")) != "draft")
    rows = q.order_by(ShutdownForm.shutdown_date.desc(), ShutdownForm.id.desc()).all()
    return rows, include_drafts


def _shutdown_summary_rows(rows, include_drafts=False):
    buckets = {}
    for row in rows:
        status = row.status or "Draft"
        if not include_drafts and status.lower() == "draft":
            continue
        key = (row.division or "").strip() or "Unassigned"
        bucket = buckets.setdefault(key, {
            "division": key, "total": 0, "issued": 0, "in_progress": 0,
            "completed": 0, "cancelled": 0, "draft": 0, "workmen": 0,
        })
        bucket["total"] += 1
        low = status.lower()
        if low == "issued":
            bucket["issued"] += 1
        elif low == "in progress":
            bucket["in_progress"] += 1
        elif low == "completed":
            bucket["completed"] += 1
        elif low == "cancelled":
            bucket["cancelled"] += 1
        elif low == "draft":
            bucket["draft"] += 1
        bucket["workmen"] += _shutdown_workmen_int(row.workmen_count)
    return [buckets[k] for k in sorted(buckets.keys(), key=lambda x: x.lower())]


def _shutdown_detail_rows(rows):
    out = []
    for row in rows:
        out.append({
            "id": row.id,
            "tracking_id": row.tracking_id or "",
            "shutdown_date": row.shutdown_date.isoformat() if row.shutdown_date else "",
            "start_time": row.start_time or "",
            "end_time": row.end_time or "",
            "status": row.status or "Draft",
            "division": row.division or "Unassigned",
            "division_region": row.division_region or "",
            "feeder": row.feeder or "",
            "location": row.location or "",
            "work_subject": row.work_subject or row.subject or "",
            "memo_no": row.memo_no or "",
            "loi_no": row.loi_no or "",
            "order_ref": row.order_ref or row.work_order_number or "",
            "workmen_count": _shutdown_workmen_int(row.workmen_count),
        })
    return out


def _shutdown_period_text(date_from, date_to):
    if date_from and date_to:
        return f"{date_from.strftime('%d-%m-%Y')} to {date_to.strftime('%d-%m-%Y')}"
    if date_from:
        return f"From {date_from.strftime('%d-%m-%Y')}"
    if date_to:
        return f"Up to {date_to.strftime('%d-%m-%Y')}"
    return "All periods"


def _row_for_form_pdf(row):
    document = shutdown_workspace.normalize_document(row.document())
    document["shutdown_date"] = row.shutdown_date.isoformat() if row.shutdown_date else document.get("shutdown_date", "")
    document["date_of_works"] = row.shutdown_date.isoformat() if row.shutdown_date else document.get("date_of_works", "")
    document["start_time"] = row.start_time or document.get("start_time", "")
    document["end_time"] = row.end_time or document.get("end_time", "")
    document["division"] = row.division or document.get("division", "")
    return build_shutdown_form_pdf({"document": document})


def _shutdown_pdf_download_name(row):
    base = row.tracking_id or _safe_filename_part(row.memo_no or f"shutdown-{row.id}", "Shutdown")
    safe = _safe_filename_part(base, "Shutdown")
    return f"Safety_Induction_Form_{safe}.pdf"


def _apply_legacy_shutdown_form(row, data, document_raw=None):
    data = data if isinstance(data, dict) else {}
    merged = dict(data)
    raw_doc = document_raw if isinstance(document_raw, dict) else data.get("document")
    if isinstance(raw_doc, dict):
        merged["document"] = raw_doc
        for key in ("memo_no", "subject", "feeder", "workmen_count", "loi_no", "division_region", "location", "date_of_works"):
            if key not in merged and raw_doc.get(key) not in (None, ""):
                merged[key] = raw_doc.get(key)
    if merged.get("work_order_id") is not None:
        merged.setdefault("order_id", merged.get("work_order_id"))
    if merged.get("work_order_number"):
        merged.setdefault("order_ref", merged.get("work_order_number"))
    _apply_shutdown_payload(row, merged, allow_status=False)


@app.get("/api/templates/shutdown/forms")
@auth_required
def list_shutdown_forms():
    args = request.args
    rows, _ = _shutdown_query_from_args(args, default_include_drafts=True)
    return jsonify([_serialize_shutdown(r) for r in rows])


@app.get("/api/templates/shutdown/forms/<int:fid>")
@auth_required
def get_shutdown_form(fid):
    row = db.get_or_404(ShutdownForm, fid)
    data = _serialize_shutdown(row)
    data["document"] = row.document()
    return jsonify(data)


@app.post("/api/templates/shutdown/forms")
@auth_required
def create_shutdown_form():
    data = request.get_json(silent=True) or {}
    row = ShutdownForm(created_by=g.user.username, updated_by=g.user.username)
    _apply_legacy_shutdown_form(row, data)
    db.session.add(row)
    db.session.commit()
    audit("shutdown_form", row.id, "create", row.tracking_id or row.memo_no)
    db.session.commit()
    data = _serialize_shutdown(row)
    data["document"] = row.document()
    return jsonify(data), 201


@app.put("/api/templates/shutdown/forms/<int:fid>")
@auth_required
def update_shutdown_form(fid):
    row = db.get_or_404(ShutdownForm, fid)
    data = request.get_json(silent=True) or {}
    _apply_legacy_shutdown_form(row, data)
    row.updated_by = g.user.username
    db.session.commit()
    audit("shutdown_form", row.id, "update", row.tracking_id or row.memo_no)
    db.session.commit()
    data = _serialize_shutdown(row)
    data["document"] = row.document()
    return jsonify(data)


@app.delete("/api/templates/shutdown/forms/<int:fid>")
@auth_required
def delete_shutdown_form(fid):
    row = db.get_or_404(ShutdownForm, fid)
    ident = row.tracking_id or row.memo_no
    db.session.delete(row)
    db.session.commit()
    audit("shutdown_form", fid, "delete", ident)
    db.session.commit()
    return jsonify({"ok": True})


@app.post("/api/templates/shutdown/forms/<int:fid>/preview")
@auth_required
def preview_shutdown_form(fid):
    row = db.get_or_404(ShutdownForm, fid)
    buf = _row_for_form_pdf(row)
    return send_file(buf, as_attachment=False, mimetype="application/pdf")


@app.post("/api/templates/shutdown/forms/<int:fid>/download")
@auth_required
def download_shutdown_form(fid):
    row = db.get_or_404(ShutdownForm, fid)
    body = request.get_json(silent=True) or {}
    if isinstance(body.get("document"), dict):
        _apply_shutdown_payload(row, {"document": body["document"]}, allow_status=False)
    _issue_shutdown_row(row, g.user.username)
    row.updated_by = g.user.username
    db.session.commit()
    audit("shutdown_form", row.id, "issued", row.tracking_id or row.memo_no)
    db.session.commit()
    buf = _row_for_form_pdf(row)
    return send_file(
        buf,
        as_attachment=True,
        download_name=_shutdown_pdf_download_name(row),
        mimetype="application/pdf",
    )


# ---------------------------------------------------------------------------
# Shutdown Register (List + Division-wise Summary)
# ---------------------------------------------------------------------------

@app.get("/api/shutdowns")
@auth_required
def list_shutdowns():
    rows, _ = _shutdown_query_from_args(request.args, default_include_drafts=True)
    return jsonify({
        "items": [_serialize_shutdown(r) for r in rows],
        "total": len(rows),
    })


@app.get("/api/shutdowns/summary-by-division")
@auth_required
def shutdown_summary_by_division():
    rows, include_drafts = _shutdown_query_from_args(request.args, default_include_drafts=False)
    summary = _shutdown_summary_rows(rows, include_drafts=include_drafts)
    return jsonify({
        "summary": summary,
        "include_drafts": include_drafts,
        "total_shutdowns": sum(item["total"] for item in summary),
        "total_workmen": sum(item["workmen"] for item in summary),
    })


@app.get("/api/shutdowns/export")
@auth_required
def export_shutdowns():
    args = request.args
    rows, include_drafts = _shutdown_query_from_args(args, default_include_drafts=False)
    summary = _shutdown_summary_rows(rows, include_drafts=include_drafts)
    details = _shutdown_detail_rows(rows)
    date_from = _parse_iso_date(args.get("from") or args.get("from_date"))
    date_to = _parse_iso_date(args.get("to") or args.get("to_date"))
    period_text = _shutdown_period_text(date_from, date_to) or "All periods"
    meta = {
        **company_meta(),
        "from": date_from.strftime("%d-%m-%Y") if date_from else "",
        "to": date_to.strftime("%d-%m-%Y") if date_to else "",
        "period_text": period_text,
        "generated": datetime.now().strftime("%d-%m-%Y %H:%M"),
    }
    payload = {
        "summary": summary,
        "details": details,
        "include_drafts": include_drafts,
        "from": date_from.isoformat() if date_from else "",
        "to": date_to.isoformat() if date_to else "",
    }
    fmt = (args.get("format") or "xlsx").lower()
    stamp = f"{date_from.isoformat() if date_from else 'all'}_to_{date_to.isoformat() if date_to else 'all'}"
    if fmt in ("pdf", "x-pdf"):
        buf = build_shutdown_summary_pdf(payload, meta)
        return send_file(
            buf, as_attachment=True,
            download_name=f"Shutdown_Summary_{stamp}.pdf",
            mimetype="application/pdf",
        )
    buf = build_shutdown_summary_workbook(payload, meta)
    return send_file(
        buf, as_attachment=True,
        download_name=f"Shutdown_Summary_{stamp}.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.post("/api/shutdowns")
@auth_required
def create_shutdown():
    data = request.get_json(silent=True) or {}
    issue = data.get("issue") is True or str(data.get("issue") or "").lower() in ("1", "true", "yes")
    row = ShutdownForm(created_by=g.user.username, updated_by=g.user.username, status="Draft")
    _apply_shutdown_payload(row, data, allow_status=issue)
    if issue:
        row.status = "Issued"
        _issue_shutdown_row(row, g.user.username)
    db.session.add(row)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        row.tracking_id = _next_shutdown_tracking_id(row.shutdown_date.year if row.shutdown_date else None)
        db.session.add(row)
        db.session.commit()
    audit("shutdown", row.id, "issue" if row.status == "Issued" else "create", row.tracking_id or row.memo_no)
    db.session.commit()
    out = _serialize_shutdown(row)
    out["document"] = row.document()
    return jsonify(out), 201


@app.get("/api/shutdowns/<int:sid>")
@auth_required
def get_shutdown(sid):
    row = db.get_or_404(ShutdownForm, sid)
    out = _serialize_shutdown(row)
    out["document"] = row.document()
    return jsonify(out)


@app.put("/api/shutdowns/<int:sid>")
@auth_required
def update_shutdown(sid):
    row = db.get_or_404(ShutdownForm, sid)
    data = request.get_json(silent=True) or {}
    issue = data.get("issue") is True or str(data.get("issue") or "").lower() in ("1", "true", "yes")
    _apply_shutdown_payload(row, data, allow_status=False)
    if issue:
        _issue_shutdown_row(row, g.user.username)
        row.status = "Issued" if (row.status or "Draft") == "Draft" else row.status
    row.updated_by = g.user.username
    db.session.commit()
    audit("shutdown", row.id, "issue" if issue else "update", row.tracking_id or row.memo_no)
    db.session.commit()
    out = _serialize_shutdown(row)
    out["document"] = row.document()
    return jsonify(out)


@app.patch("/api/shutdowns/<int:sid>/status")
@auth_required
def patch_shutdown_status(sid):
    row = db.get_or_404(ShutdownForm, sid)
    data = request.get_json(silent=True) or {}
    valid = {s.lower(): s for s in SHUTDOWN_STATUSES}
    status = valid.get(str(data.get("status") or "").strip().lower())
    if not status:
        return jsonify({"error": "Select a valid shutdown status."}), 400
    row.status = status
    if status == "Issued":
        _issue_shutdown_row(row, g.user.username)
    row.updated_by = g.user.username
    db.session.commit()
    audit("shutdown", row.id, "status", f"{status} ({row.tracking_id or row.memo_no})")
    db.session.commit()
    return jsonify(_serialize_shutdown(row))


@app.post("/api/shutdowns/<int:sid>/duplicate")
@auth_required
def duplicate_shutdown(sid):
    src = db.get_or_404(ShutdownForm, sid)
    document = shutdown_workspace.normalize_document(src.document())
    row = ShutdownForm(
        created_by=g.user.username,
        updated_by=g.user.username,
        status="Draft",
        tracking_id=None,
    )
    payload = {
        "document": document,
        "memo_no": src.memo_no,
        "shutdown_date": src.shutdown_date.isoformat() if src.shutdown_date else "",
        "start_time": src.start_time,
        "end_time": src.end_time,
        "division": src.division,
        "division_region": src.division_region,
        "location": src.location,
        "work_subject": src.work_subject or src.subject,
        "loi_no": src.loi_no,
        "feeder": src.feeder,
        "workmen_count": src.workmen_count,
        "order_id": src.order_id or src.work_order_id,
        "order_ref": src.order_ref or src.work_order_number,
    }
    _apply_shutdown_payload(row, payload, default_status="Draft")
    row.status = "Draft"
    db.session.add(row)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        row.tracking_id = _next_shutdown_tracking_id(row.shutdown_date.year if row.shutdown_date else None)
        db.session.add(row)
        db.session.commit()
    audit("shutdown", row.id, "duplicate", f"from {src.tracking_id or src.id} as {row.tracking_id}")
    db.session.commit()
    out = _serialize_shutdown(row)
    out["document"] = row.document()
    return jsonify(out), 201


@app.delete("/api/shutdowns/<int:sid>")
@auth_required
def delete_shutdown(sid):
    row = db.get_or_404(ShutdownForm, sid)
    ident = row.tracking_id or row.memo_no
    db.session.delete(row)
    db.session.commit()
    audit("shutdown", sid, "delete", ident)
    db.session.commit()
    return jsonify({"ok": True})


@app.get("/api/shutdowns/<int:sid>/pdf")
@auth_required
def shutdown_form_pdf(sid):
    row = db.get_or_404(ShutdownForm, sid)
    if (row.status or "Draft") == "Draft":
        _issue_shutdown_row(row, g.user.username)
        row.updated_by = g.user.username
        db.session.commit()
        audit("shutdown", row.id, "issued", row.tracking_id or row.memo_no)
        db.session.commit()
    buf = _row_for_form_pdf(row)
    return send_file(
        buf,
        as_attachment=True,
        download_name=_shutdown_pdf_download_name(row),
        mimetype="application/pdf",
    )

# ---------------------------------------------------------------------------
# Search, settings, audit
# ---------------------------------------------------------------------------

@app.get("/api/search")
@auth_required
def global_search():
    term = (request.args.get("q") or "").strip()
    if len(term) < 1:
        return jsonify({"orders": [], "labourers": [], "assignments": [], "materials": [], "catalog": [], "order_materials": []})
    like = f"%{term}%"
    return jsonify({
        "orders": [o.to_dict() for o in WorkOrder.query.filter(db.or_(
            WorkOrder.order_number.ilike(like), WorkOrder.project_name.ilike(like),
            WorkOrder.client_name.ilike(like))).limit(5).all()],
        "labourers": [l.to_dict() for l in Labourer.query.filter(db.or_(
            Labourer.full_name.ilike(like), Labourer.labour_code.ilike(like),
            Labourer.mobile.ilike(like))).limit(5).all()],
        "assignments": [a.to_dict() for a in Assignment.query.filter(db.or_(
            Assignment.assignment_code.ilike(like), Assignment.project_description.ilike(like),
            Assignment.site_location.ilike(like))).limit(5).all()],
        "materials": [m.to_dict() for m in Material.query.filter(Material.name.ilike(like)).limit(5).all()],
        "catalog": [c.to_dict() for c in MaterialCatalog.query.filter(
            db.or_(MaterialCatalog.row_kind.is_(None), MaterialCatalog.row_kind != "section"),
            db.or_(
                MaterialCatalog.name.ilike(like), MaterialCatalog.material_code.ilike(like),
                MaterialCatalog.category.ilike(like),
            )).limit(5).all()],
        "order_materials": [m.to_dict() for m in OrderMaterial.query.filter(db.or_(
            OrderMaterial.description.ilike(like), OrderMaterial.material_description.ilike(like),
            OrderMaterial.material_code.ilike(like))).limit(5).all()],
    })


@app.get("/api/settings/public")
def public_settings():
    return jsonify(company_meta())


@app.get("/api/settings")
@auth_required
def get_settings():
    return jsonify(load_settings())


@app.put("/api/settings")
@auth_required
def update_settings():
    data = request.get_json(silent=True) or {}
    company_name = (data.get("company_name") if "company_name" in data else None)
    if company_name is not None and not str(company_name).strip():
        return jsonify({"error": "Company name is required"}), 400
    email = data.get("company_email") if "company_email" in data else None
    if email not in (None, "") and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", str(email).strip()):
        return jsonify({"error": "Enter a valid company email"}), 400
    phone = data.get("company_phone") if "company_phone" in data else None
    if phone not in (None, ""):
        for entry in parse_phone_list(phone):
            if not re.match(r"^[+]?[\d\s-]{8,20}$", entry):
                return jsonify({"error": f"Enter a valid phone number: {entry}"}), 400
    raw_phones = data.get("company_phones") if "company_phones" in data else None
    normalized_phones = None
    if raw_phones is not None:
        normalized_phones = parse_phone_list(raw_phones)
        for entry in normalized_phones:
            if not re.match(r"^[+]?[\d\s-]{8,20}$", entry):
                return jsonify({"error": f"Enter a valid phone number: {entry}"}), 400
    elif phone is not None:
        normalized_phones = parse_phone_list(phone)
        for entry in normalized_phones:
            if not re.match(r"^[+]?[\d\s-]{8,20}$", entry):
                return jsonify({"error": f"Enter a valid phone number: {entry}"}), 400
    gst = data.get("gst_number") if "gst_number" in data else None
    if gst not in (None, "") and not re.match(r"^[0-9A-Z]{15}$", str(gst).strip().upper()):
        return jsonify({"error": "GST number must be 15 characters"}), 400
    pan = data.get("company_pan") if "company_pan" in data else None
    if pan not in (None, "") and not re.match(r"^[A-Z]{5}[0-9]{4}[A-Z]$", str(pan).strip().upper()):
        return jsonify({"error": "PAN must be 10 characters in the form AAAAA9999A"}), 400
    ifsc = data.get("bank_ifsc") if "bank_ifsc" in data else None
    if ifsc not in (None, "") and not re.match(r"^[A-Z]{4}0[A-Z0-9]{6}$", str(ifsc).strip().upper()):
        return jsonify({"error": "IFSC must be 11 characters"}), 400
    for key in SETTINGS_KEYS:
        if key == "company_phones":
            if normalized_phones is None:
                continue
            row = Setting.query.filter_by(key="company_phones").first()
            if not row:
                row = Setting(key="company_phones")
                db.session.add(row)
            row.value = json.dumps(normalized_phones)
            continue
        if key not in data:
            continue
        value = data[key]
        if key == "stock_enabled":
            value = "true" if str(value).strip().lower() in ("1", "true", "yes", "on") else "false"
        elif key == "advance_recovery_policy":
            value = payroll_mod.recovery_policy_value(value)
        elif key == "company_pad":
            continue
        elif key == "company_phone":
            if normalized_phones is not None:
                value = ", ".join(normalized_phones)
            else:
                value = ", ".join(parse_phone_list(value))
        elif key == "currency":
            value = "INR"
        elif key in ("gst_number", "company_pan", "bank_ifsc"):
            value = str(value or "").strip().upper()
        else:
            value = str(value or "").strip()
        row = Setting.query.filter_by(key=key).first()
        if not row:
            row = Setting(key=key)
            db.session.add(row)
        row.value = value
    if normalized_phones is not None:
        phone_row = Setting.query.filter_by(key="company_phone").first()
        if not phone_row:
            phone_row = Setting(key="company_phone")
            db.session.add(phone_row)
        phone_row.value = ", ".join(normalized_phones)
        phones_row = Setting.query.filter_by(key="company_phones").first()
        if not phones_row:
            phones_row = Setting(key="company_phones")
            db.session.add(phones_row)
        phones_row.value = json.dumps(normalized_phones)
    audit("settings", 0, "update", (data.get("company_name") or load_settings().get("company_name") or "company"))
    db.session.commit()
    return jsonify(load_settings())


def _company_pad_setting(value):
    row = Setting.query.filter_by(key="company_pad").first()
    if not row:
        row = Setting(key="company_pad")
        db.session.add(row)
    row.value = value or ""
    return row


@app.post("/api/settings/company-pad")
@auth_required
def upload_company_pad():
    if "file" not in request.files:
        return jsonify({"error": "No file was provided"}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"error": "No file selected"}), 400
    ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
    if ext not in PAD_EXTENSIONS:
        return jsonify({"error": "Company pad must be a PNG, JPG, GIF, WEBP image or PDF"}), 400
    data = f.read()
    if len(data) > MAX_FILE_BYTES:
        return jsonify({"error": "Company pad exceeds the 10 MB limit"}), 400
    current = company_pad_filename(load_settings().get("company_pad"))
    stored = f"company-pad-{uuid.uuid4().hex}.{ext}"
    (UPLOAD_DIR / stored).write_bytes(data)
    _company_pad_setting(stored)
    if current and current != stored:
        old = UPLOAD_DIR / current
        if old.exists() and old.is_file():
            old.unlink()
    audit("settings", 0, "company-pad", stored)
    db.session.commit()
    return jsonify(load_settings()), 201


@app.get("/api/settings/company-pad")
@auth_required
def get_company_pad():
    path = company_pad_file(load_settings().get("company_pad"))
    if not path:
        abort(404)
    mimetype = "application/pdf" if path.suffix.lower() == ".pdf" else None
    return send_file(path, max_age=86400, mimetype=mimetype)


@app.delete("/api/settings/company-pad")
@auth_required
def delete_company_pad():
    current = company_pad_filename(load_settings().get("company_pad"))
    if current:
        old = UPLOAD_DIR / current
        if old.exists() and old.is_file():
            old.unlink()
        _company_pad_setting("")
        audit("settings", 0, "company-pad-removed", current)
        db.session.commit()
    return jsonify(load_settings())


def _mb_template_setting(value):
    row = Setting.query.filter_by(key="mb_bill_template").first()
    if not row:
        row = Setting(key="mb_bill_template")
        db.session.add(row)
    row.value = value or ""
    return row


@app.post("/api/settings/mb-bill-template")
@auth_required
def upload_mb_bill_template():
    if "file" not in request.files:
        return jsonify({"error": "No file was provided"}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"error": "No file selected"}), 400
    ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
    if ext != "pdf":
        return jsonify({"error": "MB Bill template must be the original PDF"}), 400
    data = f.read()
    if len(data) > MAX_FILE_BYTES:
        return jsonify({"error": "MB Bill template exceeds the 10 MB limit"}), 400
    if not data.startswith(b"%PDF"):
        return jsonify({"error": "The uploaded file is not a valid PDF"}), 400
    try:
        probe = pymupdf.open(stream=data, filetype="pdf")
        if probe.page_count == 0:
            raise ValueError("empty")
        probe.close()
    except Exception:  # noqa: BLE001
        return jsonify({"error": "The uploaded PDF could not be read"}), 400
    current = mb_template_filename(load_settings().get("mb_bill_template"))
    stored = f"mb-bill-template-{uuid.uuid4().hex}.pdf"
    (UPLOAD_DIR / stored).write_bytes(data)
    _mb_template_setting(stored)
    if current and current != stored:
        old = UPLOAD_DIR / current
        if old.exists() and old.is_file():
            old.unlink()
    audit("settings", 0, "mb-bill-template", f.filename)
    db.session.commit()
    return jsonify(load_settings()), 201


@app.get("/api/settings/mb-bill-template")
@auth_required
def get_mb_bill_template():
    path = active_mb_template()
    if not path:
        abort(404)
    return send_file(path, max_age=86400, mimetype="application/pdf")


@app.delete("/api/settings/mb-bill-template")
@auth_required
def delete_mb_bill_template():
    current = mb_template_filename(load_settings().get("mb_bill_template"))
    if current:
        old = UPLOAD_DIR / current
        if old.exists() and old.is_file():
            old.unlink()
        _mb_template_setting("")
        audit("settings", 0, "mb-bill-template-removed", current)
        db.session.commit()
    return jsonify(load_settings())


@app.get("/api/audit-logs")
@auth_required
def audit_logs():
    rows = AuditLog.query.order_by(AuditLog.id.desc()).limit(100).all()
    return jsonify([r.to_dict() for r in rows])


@app.get("/api/meta")
@auth_required
def meta():
    return jsonify({
        "categories": LABOUR_CATEGORIES,
        "priorities": ["Low", "Medium", "High", "Urgent"],
        "assignment_statuses": ["Not Started", "In Progress", "On Hold", "Completed", "Cancelled"],
        "order_statuses": ["Open", "In Progress", "On Hold", "Completed", "Cancelled", "Closed"],
        "material_statuses": ["Required", "Requested", "Purchased", "Issued", "Partially Used", "Completed"],
        "expense_categories": ["Labour", "Material", "Transportation", "Equipment Rental",
                               "Tools", "Food & Accommodation", "Miscellaneous"],
        "payment_methods": ["Cash", "UPI", "Bank Transfer", "Cheque", "Credit"],
        "units": ["piece", "metre", "roll", "kg", "bundle", "box", "litre", "set"],
        "attachment_categories": ["Work Order", "Material / Service", "Material Description", "Site Photo - Before", "Site Photo - During",
                                  "Site Photo - After", "Material List", "Purchase Bill",
                                  "Completion Report", "Other"],
        "material_categories": ["Electrical", "Wiring", "Lighting", "Switchgear", "Conduit",
                                "Cable", "Tools", "Safety", "Hardware", "Other"],
        "material_units": MATERIAL_UNITS,
        "salary_types": [
            {"value": "daily", "label": "Daily Wage"},
            {"value": "monthly", "label": "Monthly Salary"},
            {"value": "other", "label": "Other"},
        ],
        "leave_policies": [{"value": "fixed", "label": "Fixed monthly (no attendance pro-rata)"}, {"value": "pro_rata", "label": "Pro-rata by payable days"}],
        "attendance_statuses": ["Present", "Absent", "Not Marked"],
        "settlement_statuses": ["draft", "reviewed", "finalized", "partial", "paid"],
        "advance_methods": list(payroll_mod.ADVANCE_METHODS),
        "advance_statuses": [
            {"value": "open", "label": "Pending"},
            {"value": "partial", "label": "Partially Adjusted"},
            {"value": "recovered", "label": "Fully Adjusted"},
            {"value": "reversed", "label": "Reversed"},
            {"value": "outstanding", "label": "Outstanding"},
        ],
        "advance_recovery_policies": [
            {"value": "none", "label": "Do not deduct automatically"},
            {"value": "cap_net", "label": "Recover up to net salary"},
            {"value": "full", "label": "Recover full outstanding (capped so net is not negative)"},
        ],
        "settings": company_meta(),
    })


@app.get("/api/health")
def health():
    return jsonify({"status": "ok"})


# ---------------------------------------------------------------------------
# Seed
# ---------------------------------------------------------------------------

def bootstrap_admin():
    """Create the first admin from env vars only when the users table is empty."""
    if User.query.first():
        return
    username = (os.environ.get("ADMIN_USERNAME") or "admin").strip() or "admin"
    password = os.environ.get("ADMIN_PASSWORD") or ""
    full_name = (os.environ.get("ADMIN_FULL_NAME") or "Administrator").strip() or "Administrator"
    if not password:
        if APP_ENV in ("production", "prod"):
            raise RuntimeError("ADMIN_PASSWORD must be set when bootstrapping an empty production database")
        password = "admin123"
    db.session.add(User(
        username=username, full_name=full_name,
        password_hash=generate_password_hash(password), role="admin",
    ))
    for key, value in SETTINGS_DEFAULTS.items():
        if not Setting.query.filter_by(key=key).first():
            db.session.add(Setting(key=key, value=value))
    db.session.commit()


def seed_demo_data():
    if os.environ.get("SEED_DEMO_DATA", "0") != "1":
        return
    if Division.query.first() or WorkOrder.query.first() or Labourer.query.first():
        return
    division_setup = [
        ("Residential", "Housing and apartment electrical works", "Pune"),
        ("Commercial", "Office and retail electrical fit-outs", "Pune"),
        ("Industrial", "Factory and plant electrification", "Chakan"),
        ("Maintenance", "Service, repair and AMC works", "Pimpri"),
    ]
    divisions = [Division(name=name, description=desc, location=loc) for name, desc, loc in division_setup]
    db.session.add_all(divisions)
    db.session.flush()

    supplies = [
        Supply(code="SUP-BANER", name="Baner Feeder Supply", division_id=divisions[0].id,
               address="Baner, Pune", description="Residential feeder supply for Baner / Balewadi."),
        Supply(code="SUP-HADAPSAR", name="Hadapsar Feeder Supply", division_id=divisions[0].id,
               address="Hadapsar, Pune", description="Housing society feeder supply."),
        Supply(code="SUP-VIMAN", name="Viman Nagar Retail Supply", division_id=divisions[1].id,
               address="Viman Nagar, Pune", description="Commercial mall and retail LT supply."),
        Supply(code="SUP-DECCAN", name="Deccan Hospital Supply", division_id=divisions[1].id,
               address="Deccan, Pune", description="Hospital campus LT supply."),
        Supply(code="SUP-CHAKAN", name="Chakan MIDC Supply", division_id=divisions[2].id,
               address="Chakan MIDC", description="Plant incoming HT/LT supply."),
        Supply(code="SUP-PIMPRI", name="Pimpri AMC Supply", division_id=divisions[3].id,
               address="Pimpri", description="Maintenance feeder for AMC sites."),
    ]
    substations = [
        Substation(code="SS-BANER-33", name="Baner 33/11 kV Substation", division_id=divisions[0].id,
                   address="Baner, Pune", description="Primary substation serving Sai Residency."),
        Substation(code="SS-KOTHRUD-11", name="Kothrud 11 kV Substation", division_id=divisions[0].id,
                   address="Kothrud, Pune", description="Distribution substation for west Pune."),
        Substation(code="SS-VIMAN-11", name="Viman Nagar 11 kV Substation", division_id=divisions[1].id,
                   address="Viman Nagar, Pune", description="Retail cluster substation."),
        Substation(code="SS-DECCAN-11", name="Deccan 11 kV Substation", division_id=divisions[1].id,
                   address="Deccan, Pune", description="Hospital wing substation."),
        Substation(code="SS-CHAKAN-33", name="Chakan 33/11 kV Substation", division_id=divisions[2].id,
                   address="Chakan MIDC", description="Industrial plant substation."),
        Substation(code="SS-KONDHWA-11", name="Kondhwa 11 kV Substation", division_id=divisions[3].id,
                   address="Kondhwa, Pune", description="Society common-area substation."),
    ]
    db.session.add_all(supplies + substations)
    db.session.flush()

    labourers = [
        Labourer(labour_code="LAB-0001", full_name="Suresh Patil", mobile="9822011001",
                 address="Kothrud, Pune", category="Skilled", daily_wage=950, salary_type="daily",
                 joining_date=date(2022, 3, 14), remarks="Lead electrician for residential sites."),
        Labourer(labour_code="LAB-0002", full_name="Mahesh Jadhav", mobile="9822011002",
                 address="Hadapsar, Pune", category="Skilled", daily_wage=800, salary_type="daily",
                 joining_date=date(2022, 8, 2)),
        Labourer(labour_code="LAB-0003", full_name="Imran Shaikh", mobile="9822011003",
                 address="Wakad, Pune", category="Skilled", monthly_salary=33000, salary_type="monthly",
                 leave_policy="pro_rata", overtime_rate=1100, joining_date=date(2021, 11, 20)),
        Labourer(labour_code="LAB-0004", full_name="Ganesh More", mobile="9822011004",
                 address="Chakan", category="Unskilled", daily_wage=600, salary_type="daily",
                 joining_date=date(2023, 1, 9)),
        Labourer(labour_code="LAB-0005", full_name="Vijay Kamble", mobile="9822011005",
                 address="Nigdi, Pune", category="Skilled", daily_wage=900, salary_type="daily",
                 joining_date=date(2023, 6, 15)),
        Labourer(labour_code="LAB-0006", full_name="Ramesh Pawar", mobile="9822011006",
                 address="Pimpri", category="Supervisor", monthly_salary=39000, salary_type="monthly",
                 leave_policy="fixed", overtime_rate=1300, joining_date=date(2020, 5, 4),
                 remarks="Site supervisor for industrial projects."),
        Labourer(labour_code="LAB-0007", full_name="Amit Gaikwad", mobile="9822011007",
                 address="Katraj, Pune", category="Unskilled", daily_wage=500, salary_type="daily",
                 joining_date=date(2024, 2, 1), active=True),
    ]
    db.session.add_all(labourers)
    db.session.flush()

    orders = [
        WorkOrder(order_number="ORD-2026-001", order_date=date(2026, 8, 12),
                  client_name="Sai Developers", project_name="Sai Residency - Tower B",
                  division_id=divisions[0].id, supply_id=supplies[0].id, work_location="Baner, Pune",
                  description="Electrical wiring, DB installation and fixtures for 24 flats.",
                  labour_value=420000, scheme_value=1850000,
                  start_date=date(2026, 8, 18),
                  expected_end_date=date(2026, 12, 20), status="In Progress"),
        WorkOrder(order_number="ORD-2026-002", order_date=date(2026, 8, 20),
                  client_name="Nexus Retail Pvt Ltd", project_name="Nexus Mall Fit-out",
                  division_id=divisions[1].id, substation_id=substations[2].id, work_location="Viman Nagar, Pune",
                  description="Lighting, power distribution and HVAC power supply for retail units.",
                  labour_value=560000, scheme_value=2400000,
                  start_date=date(2026, 9, 1),
                  expected_end_date=date(2026, 11, 30), status="In Progress"),
        WorkOrder(order_number="ORD-2026-003", order_date=date(2026, 9, 3),
                  client_name="Bharat Auto Components", project_name="Plant 2 Panel Upgrade",
                  division_id=divisions[2].id, substation_id=substations[4].id, work_location="Chakan MIDC",
                  description="MCC panel replacement, cable tray work and earthing.",
                  labour_value=780000, scheme_value=3200000,
                  start_date=date(2026, 9, 10),
                  expected_end_date=date(2026, 12, 15), status="In Progress"),
        WorkOrder(order_number="ORD-2026-004", order_date=date(2026, 9, 18),
                  client_name="Green Valley Society", project_name="Common Area Maintenance",
                  division_id=divisions[3].id, work_location="Kondhwa, Pune",
                  description="Common area lighting repair and pump room maintenance.",
                  labour_value=68000, scheme_value=280000,
                  start_date=date(2026, 9, 22),
                  expected_end_date=date(2026, 10, 30), status="Open"),
        WorkOrder(order_number="ORD-2026-005", order_date=date(2026, 7, 5),
                  client_name="Sunrise Hospitals", project_name="Emergency Wing Rewiring",
                  division_id=divisions[1].id, supply_id=supplies[3].id, work_location="Deccan, Pune",
                  description="Rewiring of emergency wing with UPS-backed circuits.",
                  labour_value=210000, scheme_value=950000,
                  start_date=date(2026, 7, 10),
                  expected_end_date=date(2026, 9, 15), status="Completed"),
    ]
    db.session.add_all(orders)
    db.session.flush()

    today = date.today()
    assignments_data = [
        dict(code="WA-0001", work_date=today - timedelta(days=2), order=orders[0],
             project="Tower B - 3rd floor conduit and wiring", site="Baner, Pune",
             instructions="Complete conduit runs for flats 301-306. Use 25mm PVC conduit.",
             lab=[labourers[0], labourers[1]], est_lab=3800, est_mat=24500, other=600,
             priority="High", status="Completed", start=today - timedelta(days=2),
             expected=today - timedelta(days=1),
             remarks="Conduit work completed and inspected."),
        dict(code="WA-0002", work_date=today - timedelta(days=1), order=orders[1],
             project="Unit 12-14 lighting circuit installation", site="Viman Nagar, Pune",
             instructions="Install track lighting circuits and test RCD protection.",
             lab=[labourers[2], labourers[3]], est_lab=3000, est_mat=18500, other=1200,
             priority="Medium", status="In Progress", start=today - timedelta(days=1),
             expected=today + timedelta(days=2)),
        dict(code="WA-0003", work_date=today, order=orders[2],
             project="MCC panel cable termination - Bay 4", site="Chakan MIDC",
             instructions="Terminate 3-phase cables and torque all lugs as per schedule.",
             lab=[labourers[3], labourers[5]], est_lab=4500, est_mat=42000, other=2500,
             priority="Urgent", status="In Progress", start=today,
             expected=today + timedelta(days=3)),
        dict(code="WA-0004", work_date=today, order=orders[3],
             project="Pump room DB and starter repair", site="Kondhwa, Pune",
             instructions="Replace faulty starter and re-terminate DB feeders.",
             lab=[labourers[4]], est_lab=1200, est_mat=6800, other=300,
             priority="High", status="Not Started", start=today,
             expected=today + timedelta(days=1)),
        dict(code="WA-0005", work_date=today + timedelta(days=1), order=None,
             project="Emergency call-out - shop meter fault", site="FC Road, Pune",
             instructions="Inspect meter panel, replace burnt neutral link.",
             lab=[labourers[2]], est_lab=1100, est_mat=2400, other=400,
             priority="Urgent", status="Not Started", start=today + timedelta(days=1),
             expected=today + timedelta(days=1)),
        dict(code="WA-0006", work_date=today - timedelta(days=5), order=orders[4],
             project="Emergency wing final fixture installation", site="Deccan, Pune",
             instructions="Install 42 LED panels and complete final testing.",
             lab=[labourers[0], labourers[6]], est_lab=3600, est_mat=58000, other=900,
             priority="Medium", status="Completed", start=today - timedelta(days=6),
             expected=today - timedelta(days=4),
             remarks="Handover completed with client sign-off and photos."),
        dict(code="WA-0007", work_date=today - timedelta(days=7), order=orders[0],
             project="Tower B - DB installation 1st floor", site="Baner, Pune",
             instructions="Mount and wire 8-way DBs for flats 101-108.",
             lab=[labourers[1], labourers[3], labourers[6]], est_lab=4200, est_mat=36500,
             other=800, priority="Medium", status="Completed",
             start=today - timedelta(days=8), expected=today - timedelta(days=6)),
        dict(code="WA-0008", work_date=today + timedelta(days=2), order=orders[2],
             project="Earthing pit installation - north yard", site="Chakan MIDC",
             instructions="Dig and install 2 chemical earthing pits with test links.",
             lab=[labourers[4], labourers[3]], est_lab=2600, est_mat=17500, other=1500,
             priority="Low", status="Not Started", start=today + timedelta(days=2),
             expected=today + timedelta(days=5)),
        dict(code="WA-0009", work_date=today - timedelta(days=3), order=orders[1],
             project="Main LT panel inspection and cleaning", site="Viman Nagar, Pune",
             instructions="Shutdown-based inspection, torque check and cleaning.",
             lab=[labourers[5]], est_lab=1400, est_mat=1500, other=500,
             priority="Medium", status="On Hold", start=today - timedelta(days=3),
             expected=today - timedelta(days=1),
             remarks="Awaiting client shutdown approval."),
        dict(code="WA-0010", work_date=today, order=None,
             project="Society common area LED retrofit", site="Kothrud, Pune",
             instructions="Replace 18 fluorescent fittings with LED battens.",
             lab=[labourers[0]], est_lab=950, est_mat=5200, other=200,
             priority="Low", status="In Progress", start=today,
             expected=today + timedelta(days=2)),
    ]

    created = []
    for item in assignments_data:
        a = Assignment(
            assignment_code=item["code"], work_date=item["work_date"],
            order_id=item["order"].id if item["order"] else None,
            division_id=(item["order"].division_id if item["order"] else divisions[3].id),
            supply_id=(item["order"].supply_id if item["order"] else None),
            substation_id=(item["order"].substation_id if item["order"] else None),
            project_description=item["project"], site_location=item["site"],
            instructions=item["instructions"],
            estimated_labour_cost=item["est_lab"],
            estimated_material_cost=item["est_mat"],
            other_estimated_expenses=item["other"],
            actual_labour_cost=0,
            priority=item["priority"], start_date=item["start"],
            expected_completion=item["expected"], status=item["status"],
            remarks=item.get("remarks", ""),
        )
        a.labourers = item["lab"]
        db.session.add(a)
        created.append(a)
    db.session.flush()

    material_specs = [
        (created[0], [("PVC Conduit 25mm", "Conduit", "ISI 25mm heavy gauge", 120, "metre", 48, 118, 50, "Kirti Electricals", "Completed"),
                      ("2.5 sq mm Copper Wire", "Cable", "FR copper flexible", 8, "roll", 2450, 8, 2500, "Kirti Electricals", "Completed"),
                      ("Modular Switch Box", "Switchgear", "8-module GI box", 6, "piece", 210, 6, 205, "Shree Traders", "Completed")]),
        (created[1], [("LED Track Light 20W", "Lighting", "3000K, 20W", 24, "piece", 620, 14, 610, "Lumina Distributors", "Partially Used"),
                      ("3 Core 4 sq mm Cable", "Cable", "FR copper", 60, "metre", 78, 30, 80, "Kirti Electricals", "Issued"),
                      ("MCB 16A", "Switchgear", "C-curve single pole", 12, "piece", 180, 0, 0, "", "Required")]),
        (created[2], [("Armoured Cable 4C x 35 sq mm", "Cable", "XLPE armoured", 85, "metre", 420, 70, 435, "Bharat Cables", "Partially Used"),
                      ("Cable Gland 35mm", "Hardware", "Brass double compression", 12, "piece", 140, 12, 138, "Bharat Cables", "Completed"),
                      ("Cable Lug 35 sq mm", "Hardware", "Copper tinned", 24, "piece", 65, 20, 68, "Bharat Cables", "Partially Used"),
                      ("MCC Panel Contactors", "Switchgear", "40A AC contactor", 6, "piece", 2150, 4, 2200, "Volt Systems", "Partially Used")]),
        (created[3], [("DOL Starter 7.5HP", "Switchgear", "With overload relay", 1, "piece", 4200, 1, 4150, "Volt Systems", "Purchased"),
                      ("PVC Cable 3C x 6 sq mm", "Cable", "Copper", 25, "metre", 118, 0, 0, "", "Required")]),
        (created[4], [("Neutral Link", "Hardware", "Brass 100A", 1, "piece", 850, 1, 900, "Local Purchase", "Purchased"),
                      ("PVC Insulation Tape", "Hardware", "Black", 4, "piece", 25, 4, 25, "Local Purchase", "Completed")]),
        (created[5], [("LED Panel 24W", "Lighting", "600x600 recessed", 42, "piece", 1250, 42, 1210, "Lumina Distributors", "Completed"),
                      ("Cat 6 Cable", "Cable", "Networking, 305m box", 2, "box", 6200, 2, 6100, "NetPro", "Completed")]),
        (created[6], [("8-Way DB", "Switchgear", "Double door, IP43", 8, "piece", 2350, 8, 2300, "Volt Systems", "Completed"),
                      ("1.5 sq mm Wire", "Cable", "FR copper", 12, "roll", 1550, 11, 1560, "Kirti Electricals", "Partially Used")]),
        (created[7], [("Chemical Earthing Pit", "Hardware", "50mm x 3m with compound", 2, "set", 7500, 0, 0, "", "Requested"),
                      ("GI Strip 25x6mm", "Hardware", "Galvanised", 18, "metre", 155, 0, 0, "", "Requested")]),
        (created[8], [("Insulation Cleaning Kit", "Tools", "Anti-static kit", 1, "set", 1200, 1, 1150, "Volt Systems", "Purchased")]),
        (created[9], [("LED Batten 20W", "Lighting", "4 ft, 20W", 18, "piece", 280, 12, 275, "Lumina Distributors", "Partially Used")]),
    ]
    for asg, items in material_specs:
        for (name, cat, spec, qty, unit, price, used, actual, supplier, status) in items:
            db.session.add(Material(
                assignment_id=asg.id, name=name, category=cat, specification=spec,
                qty_required=qty, unit=unit, estimated_unit_price=price, qty_used=used,
                actual_unit_price=actual, supplier_name=supplier, status=status,
            ))

    expense_specs = [
        (created[0], "Labour", "Daily wages for 2 electricians", 3800, 3650, 3650, "Cash", today - timedelta(days=2)),
        (created[0], "Transportation", "Material transport from store to site", 600, 650, 650, "UPI", today - timedelta(days=2)),
        (created[1], "Equipment Rental", "Scaffolding rental for 3 days", 1200, 1200, 800, "Cash", today - timedelta(days=1)),
        (created[2], "Labour", "Panel termination crew", 4500, 4600, 4600, "Bank Transfer", today),
        (created[2], "Equipment Rental", "Cable pulling winch", 2500, 2400, 1200, "UPI", today),
        (created[5], "Labour", "Final fixture installation crew", 3600, 3500, 3500, "Cash", today - timedelta(days=5)),
        (created[5], "Miscellaneous", "Testing certificates and printing", 900, 850, 850, "Cash", today - timedelta(days=5)),
        (created[6], "Transportation", "DB delivery to site", 800, 800, 800, "UPI", today - timedelta(days=7)),
    ]
    for asg, cat, desc, est, actual, paid, method, d in expense_specs:
        db.session.add(Expense(
            assignment_id=asg.id, order_id=asg.order_id, division_id=asg.division_id,
            expense_date=d, category=cat, description=desc, estimated_amount=est,
            actual_amount=actual, paid_amount=paid, payment_method=method,
        ))

    db.session.add_all([
        LabourAdvance(labourer_id=labourers[0].id, advance_date=today - timedelta(days=10),
                      amount=2000, notes="Festival advance", created_by="admin"),
        LabourAdvance(labourer_id=labourers[2].id, advance_date=today - timedelta(days=12),
                      amount=3000, notes="Travel advance", created_by="admin"),
        LabourAdvance(labourer_id=labourers[5].id, advance_date=today - timedelta(days=8),
                      amount=5000, notes="Family emergency", created_by="admin"),
    ])
    for labourer in labourers:
        payroll_mod.record_wage_history(
            labourer,
            effective_from=labourer.joining_date or today,
            notes="Initial rate",
            created_by="system",
        )

    stock = [
        StockItem(material_code="WIRE-25", name="2.5 sq mm Copper Wire", category="Cable", unit="roll", quantity=24,
                  reorder_level=10, unit_price=2450, supplier_name="Kirti Electricals"),
        StockItem(material_code="LED-24", name="LED Panel 24W", category="Lighting", unit="piece", quantity=8,
                  reorder_level=12, unit_price=1210, supplier_name="Lumina Distributors"),
        StockItem(material_code="PVC-25", name="PVC Conduit 25mm", category="Conduit", unit="metre", quantity=420,
                  reorder_level=150, unit_price=48, supplier_name="Kirti Electricals"),
        StockItem(material_code="MCB-16", name="MCB 16A", category="Switchgear", unit="piece", quantity=64,
                  reorder_level=25, unit_price=180, supplier_name="Volt Systems"),
        StockItem(material_code="LUG-35", name="Cable Lug 35 sq mm", category="Hardware", unit="piece", quantity=18,
                  reorder_level=20, unit_price=65, supplier_name="Bharat Cables"),
        StockItem(material_code="DOL-75", name="DOL Starter 7.5HP", category="Switchgear", unit="piece", quantity=3,
                  reorder_level=2, unit_price=4150, supplier_name="Volt Systems"),
    ]
    db.session.add_all(stock)
    db.session.commit()


def slug_code(prefix, name, idx):
    token = re.sub(r"[^A-Z0-9]+", "-", (name or "UNIT").upper()).strip("-")[:12] or "UNIT"
    return f"{prefix}-{token}-{idx}"


def backfill_org_units():
    named = {
        "Residential": {
            "supplies": [
                ("SUP-BANER", "Baner Feeder Supply", "Baner, Pune", "Residential feeder supply for Baner / Balewadi."),
                ("SUP-HADAPSAR", "Hadapsar Feeder Supply", "Hadapsar, Pune", "Housing society feeder supply."),
            ],
            "substations": [
                ("SS-BANER-33", "Baner 33/11 kV Substation", "Baner, Pune", "Primary substation serving Sai Residency."),
                ("SS-KOTHRUD-11", "Kothrud 11 kV Substation", "Kothrud, Pune", "Distribution substation for west Pune."),
            ],
        },
        "Commercial": {
            "supplies": [
                ("SUP-VIMAN", "Viman Nagar Retail Supply", "Viman Nagar, Pune", "Commercial mall and retail LT supply."),
                ("SUP-DECCAN", "Deccan Hospital Supply", "Deccan, Pune", "Hospital campus LT supply."),
            ],
            "substations": [
                ("SS-VIMAN-11", "Viman Nagar 11 kV Substation", "Viman Nagar, Pune", "Retail cluster substation."),
                ("SS-DECCAN-11", "Deccan 11 kV Substation", "Deccan, Pune", "Hospital wing substation."),
            ],
        },
        "Industrial": {
            "supplies": [
                ("SUP-CHAKAN", "Chakan MIDC Supply", "Chakan MIDC", "Plant incoming HT/LT supply."),
            ],
            "substations": [
                ("SS-CHAKAN-33", "Chakan 33/11 kV Substation", "Chakan MIDC", "Industrial plant substation."),
            ],
        },
        "Maintenance": {
            "supplies": [
                ("SUP-PIMPRI", "Pimpri AMC Supply", "Pimpri", "Maintenance feeder for AMC sites."),
            ],
            "substations": [
                ("SS-KONDHWA-11", "Kondhwa 11 kV Substation", "Kondhwa, Pune", "Society common-area substation."),
            ],
        },
    }
    created_supplies = {}
    created_substations = {}
    changed = False
    for div in Division.query.all():
        has_supply = Supply.query.filter_by(division_id=div.id).count()
        has_ss = Substation.query.filter_by(division_id=div.id).count()
        if has_supply or has_ss:
            continue
        units = named.get(div.name)
        if not units:
            continue
        supply_specs = units["supplies"]
        ss_specs = units["substations"]
        for code, name, address, description in supply_specs:
            row = Supply(code=code, name=name, division_id=div.id, address=address, description=description)
            db.session.add(row)
            created_supplies[code] = row
            changed = True
        for code, name, address, description in ss_specs:
            row = Substation(code=code, name=name, division_id=div.id, address=address, description=description)
            db.session.add(row)
            created_substations[code] = row
            changed = True
    if changed:
        db.session.flush()

    order_sites = {
        "ORD-2026-001": ("supply", "SUP-BANER"),
        "ORD-2026-002": ("substation", "SS-VIMAN-11"),
        "ORD-2026-003": ("substation", "SS-CHAKAN-33"),
        "ORD-2026-005": ("supply", "SUP-DECCAN"),
    }
    for order in WorkOrder.query.all():
        spec = order_sites.get(order.order_number)
        if not spec or order.supply_id or order.substation_id:
            continue
        kind, code = spec
        if kind == "supply" and code in created_supplies:
            order.supply_id = created_supplies[code].id
            order.division_id = created_supplies[code].division_id
            changed = True
        elif kind == "substation" and code in created_substations:
            order.substation_id = created_substations[code].id
            order.division_id = created_substations[code].division_id
            changed = True
    db.session.flush()
    for asg in Assignment.query.all():
        if asg.supply_id or asg.substation_id:
            continue
        if asg.order:
            asg.supply_id = asg.order.supply_id
            asg.substation_id = asg.order.substation_id
            if not asg.division_id:
                asg.division_id = asg.order.division_id
            changed = True
    if changed:
        db.session.commit()


def backfill_payroll():
    for labourer in Labourer.query.all():
        if not labourer.salary_type:
            labourer.salary_type = "daily"
        if not labourer.leave_policy:
            labourer.leave_policy = "fixed"
        if not WageHistory.query.filter_by(labourer_id=labourer.id).first():
            payroll_mod.record_wage_history(
                labourer,
                effective_from=labourer.joining_date or date.today(),
                notes="Migrated current rate",
                created_by="system",
            )
    db.session.commit()


if os.environ.get("SKIP_DB_BOOTSTRAP") != "1":
    with app.app_context():
        db.create_all()
        ensure_schema()
        bootstrap_admin()
        seed_demo_data()
        backfill_org_units()
        backfill_payroll()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=3001, debug=False)
