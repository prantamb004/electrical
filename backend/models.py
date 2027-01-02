import json
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.dialects.mysql import DATETIME as MYSQL_DATETIME

db = SQLAlchemy()
DateTime = db.DateTime().with_variant(MYSQL_DATETIME(fsp=6), "mysql")


def category_label(value):
    text = (value or "").strip()
    if text.lower() == "superviser":
        return "Supervisor"
    return text


def org_site_label(obj):
    supply = getattr(obj, "supply", None)
    if supply:
        return f"{supply.name} ({supply.code})"
    substation = getattr(obj, "substation", None)
    if substation:
        return f"{substation.name} ({substation.code})"
    return "Not Applicable"


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(40), default="admin")
    active = db.Column(db.Boolean, default=True)
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "username": self.username,
            "full_name": self.full_name,
            "role": self.role,
            "active": self.active,
        }


class Division(db.Model):
    __tablename__ = "divisions"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), unique=True, nullable=False)
    description = db.Column(db.Text, default="")
    location = db.Column(db.String(200), default="")
    gstin = db.Column(db.String(20), default="")
    pan = db.Column(db.String(20), default="")
    email = db.Column(db.String(160), default="")
    phone = db.Column(db.String(40), default="")
    active = db.Column(db.Boolean, default=True)
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    orders = db.relationship("WorkOrder", backref="division", lazy=True)
    assignments = db.relationship("Assignment", backref="division", lazy=True)
    supplies = db.relationship("Supply", backref="division", lazy=True, cascade="all, delete-orphan")
    substations = db.relationship("Substation", backref="division", lazy=True, cascade="all, delete-orphan")

    def to_dict(self, extra=None):
        data = {
            "id": self.id,
            "name": self.name,
            "description": self.description or "",
            "location": self.location or "",
            "gstin": self.gstin or "",
            "pan": self.pan or "",
            "email": self.email or "",
            "phone": self.phone or "",
            "active": self.active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if extra:
            data.update(extra)
        return data


CLIENT_SHORT_STOPWORDS = {"of", "and", "the", "&"}


def derive_client_short_name(name):
    text = "".join(ch if ch.isalnum() else " " for ch in (name or ""))
    words = [w for w in text.split() if w]
    if not words:
        return ""
    if len(words) == 1:
        return words[0][:20].upper()
    letters = [w[0].upper() for w in words if w.lower() not in CLIENT_SHORT_STOPWORDS]
    return "".join(letters)[:20]


class CompanyClient(db.Model):
    __tablename__ = "company_clients"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), unique=True, nullable=False)
    short_name = db.Column(db.String(40), default="")
    vendor_code = db.Column(db.String(80), default="")
    active = db.Column(db.Boolean, default=True)
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    orders = db.relationship("WorkOrder", backref="company_client", lazy=True)

    def to_dict(self, extra=None):
        data = {
            "id": self.id,
            "name": self.name,
            "company_client_name": self.name,
            "short_name": (self.short_name or "").strip() or derive_client_short_name(self.name),
            "vendor_code": self.vendor_code or "",
            "active": self.active,
            "status": "Active" if self.active else "Inactive",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if extra:
            data.update(extra)
        return data


class Supply(db.Model):
    __tablename__ = "supplies"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), nullable=False)
    name = db.Column(db.String(160), nullable=False)
    division_id = db.Column(db.Integer, db.ForeignKey("divisions.id"), nullable=False)
    address = db.Column(db.String(200), default="")
    description = db.Column(db.Text, default="")
    gstin = db.Column(db.String(20), default="")
    pan = db.Column(db.String(20), default="")
    email = db.Column(db.String(160), default="")
    phone = db.Column(db.String(40), default="")
    active = db.Column(db.Boolean, default=True)
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint("division_id", "code", name="uq_supply_division_code"),)

    def to_dict(self, extra=None):
        data = {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "division_id": self.division_id,
            "division_name": self.division.name if self.division else "",
            "address": self.address or "",
            "description": self.description or "",
            "gstin": self.gstin or "",
            "pan": self.pan or "",
            "email": self.email or "",
            "phone": self.phone or "",
            "active": self.active,
            "kind": "supply",
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if extra:
            data.update(extra)
        return data


class Substation(db.Model):
    __tablename__ = "substations"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), nullable=False)
    name = db.Column(db.String(160), nullable=False)
    division_id = db.Column(db.Integer, db.ForeignKey("divisions.id"), nullable=False)
    address = db.Column(db.String(200), default="")
    description = db.Column(db.Text, default="")
    active = db.Column(db.Boolean, default=True)
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint("division_id", "code", name="uq_substation_division_code"),)

    def to_dict(self, extra=None):
        data = {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "division_id": self.division_id,
            "division_name": self.division.name if self.division else "",
            "address": self.address or "",
            "description": self.description or "",
            "active": self.active,
            "kind": "substation",
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if extra:
            data.update(extra)
        return data


class Labourer(db.Model):
    __tablename__ = "labourers"
    id = db.Column(db.Integer, primary_key=True)
    labour_code = db.Column(db.String(20), unique=True, nullable=False)
    full_name = db.Column(db.String(160), nullable=False)
    mobile = db.Column(db.String(20), default="")
    address = db.Column(db.Text, default="")
    category = db.Column(db.String(80), default="Skilled")
    photo = db.Column(db.String(255), default="")
    daily_wage = db.Column(db.Double, default=0)
    salary_type = db.Column(db.String(20), default="daily")
    monthly_salary = db.Column(db.Double, default=0)
    leave_policy = db.Column(db.String(20), default="fixed")
    overtime_rate = db.Column(db.Double, default=0)
    joining_date = db.Column(db.Date, nullable=True)
    active = db.Column(db.Boolean, default=True)
    remarks = db.Column(db.Text, default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self, extra=None):
        data = {
            "id": self.id,
            "labour_code": self.labour_code,
            "full_name": self.full_name,
            "mobile": self.mobile or "",
            "address": self.address or "",
            "category": category_label(self.category),
            "photo": self.photo or "",
            "photo_url": f"/api/labourers/{self.id}/photo" if self.photo else "",
            "daily_wage": self.daily_wage or 0,
            "salary_type": self.salary_type or "daily",
            "monthly_salary": self.monthly_salary or 0,
            "leave_policy": self.leave_policy or "fixed",
            "overtime_rate": self.overtime_rate or 0,
            "joining_date": self.joining_date.isoformat() if self.joining_date else None,
            "active": self.active,
            "remarks": self.remarks or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if extra:
            data.update(extra)
        return data


assignment_labourers = db.Table(
    "assignment_labourers",
    db.Column("assignment_id", db.Integer, db.ForeignKey("assignments.id"), primary_key=True),
    db.Column("labourer_id", db.Integer, db.ForeignKey("labourers.id"), primary_key=True),
    db.Column("days", db.Double, default=1),
    db.Column("wage_override", db.Double, nullable=True),
    db.Column("quantity", db.Double, nullable=True),
    db.Column("unit", db.String(40), default=""),
    db.Column("rate_per_unit", db.Double, nullable=True),
    db.Column("line_amount", db.Double, default=0),
    db.Column("paid_amount", db.Double, default=0),
    db.Column("remarks", db.Text, default=""),
)


class WorkOrder(db.Model):
    __tablename__ = "work_orders"
    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(60), unique=True, nullable=False)
    order_date = db.Column(db.Date, nullable=True)
    client_name = db.Column(db.String(200), default="")
    project_name = db.Column(db.String(200), default="")
    division_id = db.Column(db.Integer, db.ForeignKey("divisions.id"), nullable=True)
    company_client_id = db.Column(db.Integer, db.ForeignKey("company_clients.id"), nullable=True)
    supply_id = db.Column(db.Integer, db.ForeignKey("supplies.id"), nullable=True)
    substation_id = db.Column(db.Integer, db.ForeignKey("substations.id"), nullable=True)
    work_location = db.Column(db.String(200), default="")
    description = db.Column(db.Text, default="")
    contract_value = db.Column(db.Double, default=0)
    labour_value = db.Column(db.Double, default=0)
    scheme_value = db.Column(db.Double, default=0)
    pdf_attachment_id = db.Column(db.Integer, nullable=True)
    plant = db.Column(db.String(160), default="")
    store_name = db.Column(db.String(200), default="")
    memo_number = db.Column(db.String(80), default="")
    memo_date = db.Column(db.Date, nullable=True)
    po_number = db.Column(db.String(80), default="")
    po_date = db.Column(db.Date, nullable=True)
    due_date = db.Column(db.Date, nullable=True)
    completion_date = db.Column(db.Date, nullable=True)
    asset_id = db.Column(db.String(160), default="")
    loi_number = db.Column(db.String(80), default="")
    loi_date = db.Column(db.Date, nullable=True)
    note_sheet_no = db.Column(db.String(160), default="")
    note_sheet_date = db.Column(db.Date, nullable=True)
    bill_sent_company_memo = db.Column(db.String(200), default="")
    bill_sent_memo_no = db.Column(db.String(200), default="")
    division_memo_no = db.Column(db.String(160), default="")
    mb_no = db.Column(db.String(80), default="")
    br_no = db.Column(db.String(80), default="")
    project_id = db.Column(db.String(80), default="")
    wbs_number = db.Column(db.String(80), default="")
    network_number = db.Column(db.String(80), default="")
    reservation_number = db.Column(db.String(80), default="")
    serial_number = db.Column(db.String(80), default="")
    reference_number = db.Column(db.String(80), default="")
    req_no = db.Column(db.String(80), default="")
    contractor_name = db.Column(db.String(200), default="")
    tax_amount = db.Column(db.Double, default=0)
    document_total = db.Column(db.Double, default=0)
    sundry_charges_percent = db.Column(db.Double, default=0)
    supervision_charges_percent = db.Column(db.Double, default=10)
    cess_percent = db.Column(db.Double, default=1)
    gst_rate = db.Column(db.Double, nullable=True)
    extract_job_id = db.Column(db.Integer, nullable=True)
    start_date = db.Column(db.Date, nullable=True)
    expected_end_date = db.Column(db.Date, nullable=True)
    measurement_date = db.Column(db.Date, nullable=True)
    measured_by = db.Column(db.String(200), default="")
    smb_left_designation = db.Column(db.String(200), nullable=True)
    smb_left_office = db.Column(db.String(300), nullable=True)
    smb_right_designation = db.Column(db.String(200), nullable=True)
    smb_right_office = db.Column(db.String(300), nullable=True)
    status = db.Column(db.String(40), default="Open")
    remarks = db.Column(db.Text, default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    assignments = db.relationship("Assignment", backref="order", lazy=True)
    order_materials = db.relationship("OrderMaterial", backref="order", lazy=True, cascade="all, delete-orphan")
    material_returns = db.relationship("MaterialReturn", backref="order", lazy=True, cascade="all, delete-orphan")
    material_receipts = db.relationship("MaterialReceipt", backref="order", lazy=True, cascade="all, delete-orphan")
    material_purchases = db.relationship("MaterialPurchase", backref="order", lazy=True)
    supply = db.relationship("Supply", foreign_keys=[supply_id])
    substation = db.relationship("Substation", foreign_keys=[substation_id])

    def to_dict(self, extra=None):
        data = {
            "id": self.id,
            "order_number": self.order_number,
            "order_date": self.order_date.isoformat() if self.order_date else None,
            "client_name": (self.company_client.name if self.company_client else self.client_name) or "",
            "company_client_id": self.company_client_id,
            "project_name": self.project_name or "",
            "division_id": self.division_id,
            "division_name": self.division.name if self.division else "",
            "vendor_code": (self.company_client.vendor_code or "").strip() if self.company_client else "",
            "supply_id": self.supply_id,
            "supply_name": self.supply.name if self.supply else "",
            "supply_code": self.supply.code if self.supply else "",
            "substation_id": self.substation_id,
            "substation_name": self.substation.name if self.substation else "",
            "substation_code": self.substation.code if self.substation else "",
            "site_kind": "supply" if self.supply_id else ("substation" if self.substation_id else ""),
            "site_label": org_site_label(self),
            "work_location": self.work_location or "",
            "description": self.description or "",
            "labour_value": self.labour_value or 0,
            "scheme_value": self.scheme_value or 0,
            "legacy_contract_value": self.contract_value or 0,
            "pdf_attachment_id": self.pdf_attachment_id,
            "plant": self.plant or "",
            "store_name": self.store_name or "",
            "memo_number": self.memo_number or "",
            "memo_date": self.memo_date.isoformat() if self.memo_date else None,
            "po_number": self.po_number or "",
            "po_date": self.po_date.isoformat() if self.po_date else None,
            "due_date": self.due_date.isoformat() if self.due_date else None,
            "asset_id": self.asset_id or "",
            "loi_number": self.loi_number or "",
            "loi_date": self.loi_date.isoformat() if self.loi_date else None,
            "note_sheet_no": self.note_sheet_no or "",
            "note_sheet_date": self.note_sheet_date.isoformat() if self.note_sheet_date else None,
            "bill_sent_company_memo": self.bill_sent_company_memo or "",
            "bill_sent_memo_no": self.bill_sent_memo_no or "",
            "division_memo_no": self.division_memo_no or "",
            "mb_no": self.mb_no or "",
            "br_no": self.br_no or "",
            "commencement_date": self.due_date.isoformat() if self.due_date else None,
            "completion_date": self.completion_date.isoformat() if self.completion_date else None,
            "project_id": self.project_id or "",
            "wbs_number": self.wbs_number or "",
            "network_number": self.network_number or "",
            "reservation_number": self.reservation_number or "",
            "serial_number": self.serial_number or "",
            "reference_number": self.reference_number or "",
            "req_no": self.req_no or "",
            "contractor_name": self.contractor_name or "",
            "tax_amount": self.tax_amount or 0,
            "document_total": self.document_total or 0,
            "sundry_charges_percent": self.sundry_charges_percent or 0,
            "supervision_charges_percent": self.supervision_charges_percent or 0,
            "cess_percent": self.cess_percent or 0,
            "gst_rate": self.gst_rate if self.gst_rate is not None else 18.0,
            "extract_job_id": self.extract_job_id,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "expected_end_date": self.expected_end_date.isoformat() if self.expected_end_date else None,
            "measurement_date": self.measurement_date.isoformat() if self.measurement_date else None,
            "measured_by": self.measured_by or "",
            "smb_left_designation": self.smb_left_designation or "",
            "smb_left_office": self.smb_left_office or "",
            "smb_right_designation": self.smb_right_designation or "",
            "smb_right_office": self.smb_right_office or "",
            "status": self.status,
            "remarks": self.remarks or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if extra:
            data.update(extra)
        return data


class WorkOrderSequence(db.Model):
    __tablename__ = "work_order_sequences"
    financial_year = db.Column(db.String(8), primary_key=True)
    last_number = db.Column(db.Integer, nullable=False, default=0)


class Assignment(db.Model):
    __tablename__ = "assignments"
    id = db.Column(db.Integer, primary_key=True)
    assignment_code = db.Column(db.String(20), unique=True, nullable=False)
    work_date = db.Column(db.Date, nullable=False)
    order_id = db.Column(db.Integer, db.ForeignKey("work_orders.id"), nullable=True)
    division_id = db.Column(db.Integer, db.ForeignKey("divisions.id"), nullable=True)
    supply_id = db.Column(db.Integer, db.ForeignKey("supplies.id"), nullable=True)
    substation_id = db.Column(db.Integer, db.ForeignKey("substations.id"), nullable=True)
    project_description = db.Column(db.Text, default="")
    site_location = db.Column(db.String(200), default="")
    instructions = db.Column(db.Text, default="")
    estimated_labour_cost = db.Column(db.Double, default=0)
    estimated_material_cost = db.Column(db.Double, default=0)
    other_estimated_expenses = db.Column(db.Double, default=0)
    actual_labour_cost = db.Column(db.Double, default=0)
    priority = db.Column(db.String(20), default="Medium")
    start_date = db.Column(db.Date, nullable=True)
    expected_completion = db.Column(db.Date, nullable=True)
    completed_at = db.Column(db.Date, nullable=True)
    confirmed_payable = db.Column(db.Double, nullable=True)
    status = db.Column(db.String(40), default="Not Started")
    remarks = db.Column(db.Text, default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    labourers = db.relationship("Labourer", secondary=assignment_labourers, backref="assignments")
    materials = db.relationship("Material", backref="assignment", lazy=True, cascade="all, delete-orphan")
    expenses = db.relationship("Expense", backref="assignment", lazy=True, cascade="all, delete-orphan")
    attachments = db.relationship("Attachment", backref="assignment", lazy=True)
    payments = db.relationship("AssignmentPayment", backref="assignment", lazy=True, cascade="all, delete-orphan")
    supply = db.relationship("Supply", foreign_keys=[supply_id])
    substation = db.relationship("Substation", foreign_keys=[substation_id])

    @property
    def assignment_type(self):
        return "With Order" if self.order_id else "Adhoc"

    @property
    def report_date(self):
        if self.status == "Completed" and self.completed_at:
            return self.completed_at
        return self.work_date

    @property
    def total_estimated(self):
        return round(
            (self.estimated_labour_cost or 0)
            + (self.estimated_material_cost or 0)
            + (self.other_estimated_expenses or 0),
            2,
        )

    def to_dict(self, extra=None):
        data = {
            "id": self.id,
            "assignment_code": self.assignment_code,
            "work_date": self.work_date.isoformat() if self.work_date else None,
            "order_id": self.order_id,
            "order_number": self.order.order_number if self.order else ("Linked order" if self.order_id else ""),
            "assignment_type": self.assignment_type,
            "report_date": self.report_date.isoformat() if self.report_date else None,
            "division_id": self.division_id,
            "division_name": self.division.name if self.division else "",
            "supply_id": self.supply_id,
            "supply_name": self.supply.name if self.supply else "",
            "supply_code": self.supply.code if self.supply else "",
            "substation_id": self.substation_id,
            "substation_name": self.substation.name if self.substation else "",
            "substation_code": self.substation.code if self.substation else "",
            "site_kind": "supply" if self.supply_id else ("substation" if self.substation_id else ""),
            "site_label": org_site_label(self),
            "project_description": self.project_description or "",
            "site_location": self.site_location or "",
            "instructions": self.instructions or "",
            "estimated_labour_cost": self.estimated_labour_cost or 0,
            "estimated_material_cost": self.estimated_material_cost or 0,
            "other_estimated_expenses": self.other_estimated_expenses or 0,
            "actual_labour_cost": self.actual_labour_cost or 0,
            "total_estimated": self.total_estimated,
            "priority": self.priority,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "expected_completion": self.expected_completion.isoformat() if self.expected_completion else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "confirmed_payable": self.confirmed_payable,
            "status": self.status,
            "remarks": self.remarks or "",
            "labourers": [l.to_dict() for l in self.labourers],
            "labourer_ids": [l.id for l in self.labourers],
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if extra:
            data.update(extra)
        return data


class Material(db.Model):
    __tablename__ = "materials"
    id = db.Column(db.Integer, primary_key=True)
    assignment_id = db.Column(db.Integer, db.ForeignKey("assignments.id"), nullable=False)
    catalog_id = db.Column(db.Integer, db.ForeignKey("material_catalog.id"), nullable=True)
    material_code = db.Column(db.String(40), default="")
    name = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(80), default="Electrical")
    specification = db.Column(db.Text, default="")
    qty_required = db.Column(db.Double, default=0)
    unit = db.Column(db.String(40), default="piece")
    estimated_unit_price = db.Column(db.Double, nullable=True)
    qty_used = db.Column(db.Double, default=0)
    actual_unit_price = db.Column(db.Double, default=0)
    supplier_name = db.Column(db.String(160), default="")
    status = db.Column(db.String(40), default="Required")
    remarks = db.Column(db.Text, default="")
    stock_item_id = db.Column(db.Integer, db.ForeignKey("stock_items.id"), nullable=True)
    source_type = db.Column(db.String(20), default="")
    source_id = db.Column(db.Integer, nullable=True)
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def estimated_total(self):
        return round((self.qty_required or 0) * (self.estimated_unit_price or 0), 2)

    @property
    def actual_total(self):
        return round((self.qty_used or 0) * (self.actual_unit_price or 0), 2)

    def to_dict(self):
        return {
            "id": self.id,
            "assignment_id": self.assignment_id,
            "assignment_code": self.assignment.assignment_code if self.assignment else "",
            "catalog_id": self.catalog_id,
            "material_code": self.material_code or "",
            "name": self.name,
            "category": self.category or "",
            "specification": self.specification or "",
            "qty_required": self.qty_required or 0,
            "unit": self.unit or "piece",
            "estimated_unit_price": self.estimated_unit_price,
            "estimated_total": self.estimated_total,
            "qty_used": self.qty_used or 0,
            "actual_unit_price": self.actual_unit_price or 0,
            "actual_total": self.actual_total,
            "supplier_name": self.supplier_name or "",
            "status": self.status,
            "remarks": self.remarks or "",
            "stock_item_id": self.stock_item_id,
            "source_type": self.source_type or "",
            "source_id": self.source_id,
            "division_id": self.assignment.division_id if self.assignment else None,
            "division_name": self.assignment.division.name if self.assignment and self.assignment.division else "",
            "supply_id": self.assignment.supply_id if self.assignment else None,
            "substation_id": self.assignment.substation_id if self.assignment else None,
            "site_label": org_site_label(self.assignment) if self.assignment else "Not Applicable",
        }


INVENTORY_SOURCE_NAMES = {
    "order": "Order Material",
    "purchased": "Purchased Material",
    "stock": "Stock",
}


class MaterialConsumption(db.Model):
    __tablename__ = "material_consumptions"
    id = db.Column(db.Integer, primary_key=True)
    transaction_number = db.Column(db.String(40), unique=True, nullable=False)
    assignment_id = db.Column(db.Integer, nullable=True)
    assignment_code = db.Column(db.String(40), default="")
    material_id = db.Column(db.Integer, nullable=True)
    assignment_date = db.Column(db.Date, nullable=True)
    material_code = db.Column(db.String(80), default="")
    material_name = db.Column(db.String(200), default="")
    source_type = db.Column(db.String(20), default="")
    source_id = db.Column(db.Integer, nullable=True)
    quantity = db.Column(db.Double, default=0)
    unit = db.Column(db.String(40), default="")
    transaction_type = db.Column(db.String(20), default="consumption")
    created_at = db.Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "transaction_id": self.transaction_number,
            "transaction_number": self.transaction_number,
            "assignment_id": self.assignment_id,
            "assignment_code": self.assignment_code or "",
            "material_id": self.material_id,
            "assignment_date": self.assignment_date.isoformat() if self.assignment_date else None,
            "material_code": self.material_code or "",
            "material_name": self.material_name or "",
            "source": INVENTORY_SOURCE_NAMES.get(self.source_type or "", self.source_type or ""),
            "source_type": self.source_type or "",
            "source_id": self.source_id,
            "quantity": self.quantity or 0,
            "unit": self.unit or "",
            "transaction_type": self.transaction_type or "consumption",
            "transaction_date": self.created_at.isoformat() if self.created_at else None,
        }


class AssignmentPayment(db.Model):
    __tablename__ = "assignment_payments"
    id = db.Column(db.Integer, primary_key=True)
    assignment_id = db.Column(db.Integer, db.ForeignKey("assignments.id"), nullable=False)
    amount = db.Column(db.Double, default=0)
    payment_date = db.Column(db.Date, nullable=False)
    method = db.Column(db.String(40), default="Cash")
    reference_number = db.Column(db.String(80), default="")
    remarks = db.Column(db.Text, default="")
    idempotency_key = db.Column(db.String(80), default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)
    created_by = db.Column(db.String(80), default="admin")

    __table_args__ = (
        db.Index("ix_assignment_payment_assignment", "assignment_id"),
        db.Index("ix_assignment_payment_idempotency", "assignment_id", "idempotency_key"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "assignment_id": self.assignment_id,
            "assignment_code": self.assignment.assignment_code if self.assignment else "",
            "amount": round(self.amount or 0, 2),
            "payment_date": self.payment_date.isoformat() if self.payment_date else None,
            "method": self.method or "Cash",
            "reference_number": self.reference_number or "",
            "remarks": self.remarks or "",
            "idempotency_key": self.idempotency_key or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "created_by": self.created_by or "",
        }


class Expense(db.Model):
    __tablename__ = "expenses"
    id = db.Column(db.Integer, primary_key=True)
    assignment_id = db.Column(db.Integer, db.ForeignKey("assignments.id"), nullable=True)
    order_id = db.Column(db.Integer, db.ForeignKey("work_orders.id"), nullable=True)
    division_id = db.Column(db.Integer, db.ForeignKey("divisions.id"), nullable=True)
    expense_date = db.Column(db.Date, nullable=False)
    category = db.Column(db.String(80), default="Miscellaneous")
    description = db.Column(db.Text, default="")
    estimated_amount = db.Column(db.Double, default=0)
    actual_amount = db.Column(db.Double, default=0)
    paid_amount = db.Column(db.Double, default=0)
    payment_method = db.Column(db.String(40), default="Cash")
    notes = db.Column(db.Text, default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    order = db.relationship("WorkOrder", backref="expenses")
    division = db.relationship("Division", backref="expenses")
    attachments = db.relationship("Attachment", backref="expense", lazy=True)

    def to_dict(self):
        return {
            "id": self.id,
            "assignment_id": self.assignment_id,
            "assignment_code": self.assignment.assignment_code if self.assignment else "",
            "order_id": self.order_id,
            "order_number": self.order.order_number if self.order else "",
            "division_id": self.division_id,
            "division_name": self.division.name if self.division else "",
            "supply_id": self.assignment.supply_id if self.assignment else (self.order.supply_id if self.order else None),
            "substation_id": self.assignment.substation_id if self.assignment else (self.order.substation_id if self.order else None),
            "site_label": org_site_label(self.assignment or self.order) if (self.assignment or self.order) else "Not Applicable",
            "expense_date": self.expense_date.isoformat() if self.expense_date else None,
            "category": self.category,
            "description": self.description or "",
            "estimated_amount": self.estimated_amount or 0,
            "actual_amount": self.actual_amount or 0,
            "paid_amount": self.paid_amount or 0,
            "payment_method": self.payment_method or "Cash",
            "notes": self.notes or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Attachment(db.Model):
    __tablename__ = "attachments"
    id = db.Column(db.Integer, primary_key=True)
    original_name = db.Column(db.String(255), nullable=False)
    stored_name = db.Column(db.String(255), nullable=False)
    mime_type = db.Column(db.String(120), default="")
    size_bytes = db.Column(db.Integer, default=0)
    category = db.Column(db.String(80), default="Other")
    assignment_id = db.Column(db.Integer, db.ForeignKey("assignments.id"), nullable=True)
    order_id = db.Column(db.Integer, db.ForeignKey("work_orders.id"), nullable=True)
    division_id = db.Column(db.Integer, db.ForeignKey("divisions.id"), nullable=True)
    labourer_id = db.Column(db.Integer, db.ForeignKey("labourers.id"), nullable=True)
    expense_id = db.Column(db.Integer, db.ForeignKey("expenses.id"), nullable=True)
    advance_id = db.Column(db.Integer, db.ForeignKey("labour_advances.id"), nullable=True)
    uploaded_by = db.Column(db.String(80), default="admin")
    created_at = db.Column(DateTime, default=datetime.utcnow)

    order = db.relationship("WorkOrder", backref="attachments")
    labourer = db.relationship("Labourer", backref="attachments")

    def to_dict(self):
        return {
            "id": self.id,
            "original_name": self.original_name,
            "mime_type": self.mime_type,
            "size_bytes": self.size_bytes,
            "category": self.category,
            "assignment_id": self.assignment_id,
            "order_id": self.order_id,
            "division_id": self.division_id,
        "labourer_id": self.labourer_id,
        "expense_id": self.expense_id,
        "advance_id": self.advance_id,
        "uploaded_by": self.uploaded_by,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "url": f"/api/attachments/{self.id}/download",
            "preview_url": f"/api/attachments/{self.id}/preview",
            "kind": self.file_kind(),
        }

    def file_kind(self):
        name = (self.original_name or "").lower()
        mime = (self.mime_type or "").lower()
        if "pdf" in mime or name.endswith(".pdf"):
            return "pdf"
        if name.endswith(".xlsx") or name.endswith(".xls") or "spreadsheet" in mime or "excel" in mime:
            return "excel"
        return "image"


class MaterialCatalog(db.Model):
    """Rate list of materials imported from the schedule or added manually."""
    __tablename__ = "material_catalog"
    id = db.Column(db.Integer, primary_key=True)
    material_code = db.Column(db.String(40), default="")
    name = db.Column(db.String(300), nullable=False)
    category = db.Column(db.String(160), default="Other")
    unit = db.Column(db.String(40), default="NOS")
    quantity = db.Column(db.Double, nullable=True)
    rate = db.Column(db.Double, default=0)
    remarks = db.Column(db.Text, default="")
    source = db.Column(db.String(40), default="Manual")
    dedupe_key = db.Column(db.String(320), unique=True, nullable=False)
    list_kind = db.Column(db.String(20), default="local")
    gst = db.Column(db.String(40), default="")
    row_kind = db.Column(db.String(20), default="item")
    sort_order = db.Column(db.Integer, default=0)
    sl_no = db.Column(db.String(40), default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "material_code": self.material_code or "",
            "name": self.name,
            "category": self.category or "",
            "unit": self.unit or "",
            "quantity": self.quantity,
            "rate": self.rate or 0,
            "remarks": self.remarks or "",
            "source": self.source or "Manual",
            "list_kind": self.list_kind or "local",
            "gst": self.gst or "",
            "row_kind": self.row_kind or "item",
            "sort_order": self.sort_order or 0,
            "sl_no": self.sl_no or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class StockItem(db.Model):
    __tablename__ = "stock_items"
    id = db.Column(db.Integer, primary_key=True)
    material_code = db.Column(db.String(80), default="")
    name = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(80), default="Electrical")
    unit = db.Column(db.String(40), default="")
    quantity = db.Column(db.Double, default=0)
    reorder_level = db.Column(db.Double, default=0)
    unit_price = db.Column(db.Double, default=0)
    supplier_name = db.Column(db.String(160), default="")
    remarks = db.Column(db.Text, default="")
    stock_date = db.Column(db.Date, nullable=True)
    active = db.Column(db.Boolean, default=True)
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        qty = self.quantity or 0
        rate = self.unit_price or 0
        return {
            "id": self.id,
            "material_code": self.material_code or "",
            "name": self.name,
            "description": self.name or "",
            "category": self.category or "",
            "unit": self.unit or "",
            "quantity": qty,
            "reorder_level": self.reorder_level or 0,
            "unit_price": rate,
            "unit_rate": rate,
            "amount": round(float(qty) * float(rate), 2),
            "supplier_name": self.supplier_name or "",
            "remarks": self.remarks or "",
            "stock_date": self.stock_date.isoformat() if self.stock_date else None,
            "active": self.active,
            "low_stock": qty <= (self.reorder_level or 0),
        }


class Setting(db.Model):
    __tablename__ = "settings"
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(80), unique=True, nullable=False)
    value = db.Column(db.Text, default="")


class AuditLog(db.Model):
    __tablename__ = "audit_logs"
    id = db.Column(db.Integer, primary_key=True)
    entity = db.Column(db.String(80), nullable=False)
    entity_id = db.Column(db.Integer, nullable=True)
    action = db.Column(db.String(40), nullable=False)
    details = db.Column(db.Text, default="")
    user_name = db.Column(db.String(80), default="admin")
    created_at = db.Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "entity": self.entity,
            "entity_id": self.entity_id,
            "action": self.action,
            "details": self.details or "",
            "user_name": self.user_name,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class OrderExtractJob(db.Model):
    __tablename__ = "order_extract_jobs"
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("work_orders.id"), nullable=True)
    attachment_id = db.Column(db.Integer, db.ForeignKey("attachments.id"), nullable=True)
    status = db.Column(db.String(40), default="ready")
    method = db.Column(db.String(40), default="")
    page_count = db.Column(db.Integer, default=0)
    file_hash = db.Column(db.String(64), default="")
    original_name = db.Column(db.String(255), default="")
    mime_type = db.Column(db.String(120), default="")
    kind = db.Column(db.String(40), default="material_service")
    extracted_json = db.Column(db.Text, default="")
    reviewed_json = db.Column(db.Text, default="")
    warnings_json = db.Column(db.Text, default="")
    error_message = db.Column(db.Text, default="")
    committed_at = db.Column(DateTime, nullable=True)
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    attachment = db.relationship("Attachment", foreign_keys=[attachment_id])
    order = db.relationship("WorkOrder", foreign_keys=[order_id])

    def to_dict(self, include_payload=False):
        data = {
            "id": self.id,
            "order_id": self.order_id,
            "attachment_id": self.attachment_id,
            "status": self.status,
            "method": self.method or "",
            "page_count": self.page_count or 0,
            "file_hash": self.file_hash or "",
            "original_name": self.original_name or "",
            "mime_type": self.mime_type or "",
            "size_bytes": self.attachment.size_bytes if self.attachment else 0,
            "kind": self.kind or "material_service",
            "error_message": self.error_message or "",
            "committed_at": self.committed_at.isoformat() if self.committed_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "file_url": f"/api/extract-jobs/{self.id}/file" if self.attachment_id else "",
        }
        if include_payload:
            data["extracted"] = json.loads(self.extracted_json) if self.extracted_json else {}
            data["reviewed"] = json.loads(self.reviewed_json) if self.reviewed_json else None
            data["warnings"] = json.loads(self.warnings_json) if self.warnings_json else []
        return data


class OrderMaterial(db.Model):
    __tablename__ = "order_materials"
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("work_orders.id"), nullable=False)
    extract_job_id = db.Column(db.Integer, db.ForeignKey("order_extract_jobs.id"), nullable=True)
    catalog_id = db.Column(db.Integer, db.ForeignKey("material_catalog.id"), nullable=True)
    kind = db.Column(db.String(40), default="material_service")
    table_index = db.Column(db.Integer, default=0)
    row_index = db.Column(db.Integer, default=0)
    serial_no = db.Column(db.String(40), default="")
    material_code = db.Column(db.String(80), default="")
    description = db.Column(db.Text, default="")
    material_description = db.Column(db.Text, default="")
    hsn_sac = db.Column(db.String(40), default="")
    unit = db.Column(db.String(40), default="")
    quantity = db.Column(db.Double, nullable=True)
    total_quantity = db.Column(db.Double, nullable=True)
    unit_rate = db.Column(db.Double, nullable=True)
    basic_amount = db.Column(db.Double, nullable=True)
    cgst = db.Column(db.Double, nullable=True)
    sgst = db.Column(db.Double, nullable=True)
    igst = db.Column(db.Double, nullable=True)
    other_charges = db.Column(db.Double, nullable=True)
    total_amount = db.Column(db.Double, nullable=True)
    calculated_total = db.Column(db.Double, nullable=True)
    remarks = db.Column(db.Text, default="")
    req_no = db.Column(db.String(80), default="")
    project_id = db.Column(db.String(80), default="")
    order_no = db.Column(db.String(80), default="")
    network_number = db.Column(db.String(80), default="")
    po_number = db.Column(db.String(80), default="")
    reservation_number = db.Column(db.String(80), default="")
    approved_quantity = db.Column(db.Double, nullable=True)
    consumption = db.Column(db.Double, nullable=True, default=0)
    source = db.Column(db.String(40), default="Extracted")
    confidence = db.Column(db.String(20), default="medium")
    flags_json = db.Column(db.Text, default="")
    dedupe_key = db.Column(db.String(400), default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    catalog = db.relationship("MaterialCatalog", foreign_keys=[catalog_id])
    extract_job = db.relationship("OrderExtractJob", foreign_keys=[extract_job_id])
    assets = db.relationship(
        "OrderMaterialAsset", backref="order_material", lazy="select",
        foreign_keys="OrderMaterialAsset.order_material_id", order_by="OrderMaterialAsset.id",
    )

    def to_dict(self):
        flags = []
        if self.flags_json:
            try:
                flags = json.loads(self.flags_json)
            except (TypeError, ValueError):
                flags = []
        kind = self.kind or "material_service"
        consumption = self.consumption
        consumption_value = 0.0 if consumption in (None, "") else float(consumption)
        approved = self.approved_quantity
        if approved in (None, "") and kind != "material_description":
            approved = self.quantity if self.quantity not in (None, "") else self.total_quantity
        net_quantity = round(max(0.0, float(approved or 0) - consumption_value), 4)
        return {
            "id": self.id,
            "order_id": self.order_id,
            "extract_job_id": self.extract_job_id,
            "kind": self.kind or "material_service",
            "catalog_id": self.catalog_id,
            "catalog_name": self.catalog.name if self.catalog else "",
            "table_index": self.table_index or 0,
            "row_index": self.row_index or 0,
            "serial_no": self.serial_no or "",
            "material_code": self.material_code or "",
            "description": self.description or "",
            "material_description": self.material_description or "",
            "hsn_sac": self.hsn_sac or "",
            "unit": self.unit or "",
            "quantity": self.quantity,
            "total_quantity": self.total_quantity,
            "unit_rate": self.unit_rate,
            "basic_amount": self.basic_amount,
            "cgst": self.cgst,
            "sgst": self.sgst,
            "igst": self.igst,
            "other_charges": self.other_charges,
            "total_amount": self.total_amount,
            "calculated_total": self.calculated_total,
            "remarks": self.remarks or "",
            "req_no": self.req_no or "",
            "project_id": self.project_id or "",
            "order_no": self.order_no or "",
            "network_number": self.network_number or "",
            "po_number": self.po_number or "",
            "reservation_number": self.reservation_number or "",
            "approved_quantity": self.approved_quantity,
            "consumption": round(consumption_value, 4),
            "net_quantity": net_quantity,
            "asset_ids": [a.asset_id for a in (self.assets or []) if a.active],
            "assets": [a.to_dict() for a in (self.assets or []) if a.active],
            "source": self.source or "Extracted",
            "confidence": self.confidence or "medium",
            "flags": flags,
            "dedupe_key": self.dedupe_key or "",
        }


class OrderMaterialAsset(db.Model):
    """Individual Asset ID linked to a Description of Material consumption entry."""
    __tablename__ = "order_material_assets"
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("work_orders.id"), nullable=False)
    order_material_id = db.Column(db.Integer, db.ForeignKey("order_materials.id"), nullable=False)
    material_id = db.Column(db.Integer, nullable=True)
    material_code = db.Column(db.String(80), default="")
    asset_id = db.Column(db.String(160), nullable=False)
    consumption_reference = db.Column(db.String(160), default="")
    consumption_quantity = db.Column(db.Double, default=0)
    active = db.Column(db.Boolean, default=True)
    created_at = db.Column(DateTime, default=datetime.utcnow)
    created_by = db.Column(db.String(80), default="admin")
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    updated_by = db.Column(db.String(80), default="admin")
    removed_at = db.Column(DateTime, nullable=True)
    removed_by = db.Column(db.String(80), default="")

    __table_args__ = (
        db.Index("ix_order_material_assets_order_id", "order_id"),
        db.Index("ix_order_material_assets_material_row", "order_material_id"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "order_id": self.order_id,
            "work_order_id": self.order_id,
            "order_material_id": self.order_material_id,
            "material_row_id": self.order_material_id,
            "material_id": self.material_id,
            "material_code": self.material_code or "",
            "asset_id": self.asset_id,
            "consumption_reference": self.consumption_reference or "",
            "consumption_quantity": self.consumption_quantity,
            "active": bool(self.active),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "created_by": self.created_by or "",
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "updated_by": self.updated_by or "",
        }


class MaterialReturn(db.Model):
    __tablename__ = "material_returns"
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("work_orders.id"), nullable=False)
    order_material_id = db.Column(db.Integer, db.ForeignKey("order_materials.id"), nullable=True)
    return_number = db.Column(db.String(80), default="")
    return_date = db.Column(db.Date, nullable=False)
    return_type = db.Column(db.String(30), default="original")
    return_category = db.Column(db.String(80), default="")
    material_condition = db.Column(db.String(80), default="")
    serial_no = db.Column(db.String(40), default="")
    material_code = db.Column(db.String(80), default="")
    description = db.Column(db.Text, default="")
    unit = db.Column(db.String(40), default="")
    unit_rate = db.Column(db.Double, nullable=True)
    quantity = db.Column(db.Double, nullable=True)
    total_quantity = db.Column(db.Double, nullable=True)
    total_amount = db.Column(db.Double, nullable=True)
    remarks = db.Column(db.Text, default="")
    recorded_by = db.Column(db.String(80), default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)

    order_material = db.relationship("OrderMaterial", foreign_keys=[order_material_id])

    def to_dict(self):
        o = self.order
        return_type = self.return_type or ("original" if self.order_material_id else "scrap")
        if self.order_material_id is None and return_type == "original" and not ((self.return_category or "").strip() or (self.material_condition or "").strip()):
            return_type = "scrap"
        return {
            "id": self.id,
            "order_id": self.order_id,
            "order_number": o.order_number if o else "",
            "order_date": o.order_date.isoformat() if o and o.order_date else None,
            "order_material_id": self.order_material_id,
            "not_on_original_order": self.order_material_id is None,
            "return_number": self.return_number or "",
            "return_date": self.return_date.isoformat() if self.return_date else None,
            "return_type": return_type,
            "return_category": self.return_category or "",
            "material_condition": self.material_condition or "",
            "serial_no": self.serial_no or "",
            "material_code": self.material_code or "",
            "description": self.description or "",
            "unit": self.unit or "",
            "unit_rate": self.unit_rate,
            "quantity": self.quantity,
            "total_quantity": self.total_quantity,
            "total_amount": self.total_amount,
            "remarks": self.remarks or "",
            "recorded_by": self.recorded_by or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class MaterialReceipt(db.Model):
    __tablename__ = "material_receipts"
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("work_orders.id"), nullable=False)
    receipt_number = db.Column(db.String(80), default="")
    receipt_date = db.Column(db.Date, nullable=False)
    remarks = db.Column(db.Text, default="")
    recorded_by = db.Column(db.String(80), default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)

    lines = db.relationship("MaterialReceiptLine", backref="receipt", lazy=True,
                            cascade="all, delete-orphan", order_by="MaterialReceiptLine.id")

    def to_dict(self, include_lines=True):
        o = self.order
        data = {
            "id": self.id,
            "order_id": self.order_id,
            "order_number": o.order_number if o else "",
            "receipt_number": self.receipt_number or "",
            "receipt_date": self.receipt_date.isoformat() if self.receipt_date else None,
            "remarks": self.remarks or "",
            "recorded_by": self.recorded_by or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "line_count": len(self.lines or []),
            "total_quantity": round(sum((x.quantity or 0) for x in (self.lines or [])), 4),
            "total_amount": round(sum((x.total_amount or 0) for x in (self.lines or [])), 2),
        }
        if include_lines:
            data["lines"] = [x.to_dict() for x in (self.lines or [])]
        return data


class MaterialReceiptLine(db.Model):
    __tablename__ = "material_receipt_lines"
    id = db.Column(db.Integer, primary_key=True)
    receipt_id = db.Column(db.Integer, db.ForeignKey("material_receipts.id"), nullable=False)
    order_material_id = db.Column(db.Integer, db.ForeignKey("order_materials.id"), nullable=True)
    serial_no = db.Column(db.String(40), default="")
    material_code = db.Column(db.String(80), default="")
    description = db.Column(db.Text, default="")
    unit = db.Column(db.String(40), default="")
    unit_rate = db.Column(db.Double, nullable=True)
    quantity = db.Column(db.Double, nullable=True)
    total_amount = db.Column(db.Double, nullable=True)
    remarks = db.Column(db.Text, default="")

    order_material = db.relationship("OrderMaterial", foreign_keys=[order_material_id])

    def to_dict(self):
        rec = self.receipt
        return {
            "id": self.id,
            "receipt_id": self.receipt_id,
            "order_id": rec.order_id if rec else None,
            "order_number": rec.order.order_number if rec and rec.order else "",
            "receipt_number": rec.receipt_number if rec else "",
            "receipt_date": rec.receipt_date.isoformat() if rec and rec.receipt_date else None,
            "recorded_by": rec.recorded_by if rec else "",
            "note_remarks": rec.remarks if rec else "",
            "order_material_id": self.order_material_id,
            "serial_no": self.serial_no or "",
            "material_code": self.material_code or "",
            "description": self.description or "",
            "unit": self.unit or "",
            "unit_rate": self.unit_rate,
            "quantity": self.quantity,
            "total_amount": self.total_amount,
            "remarks": self.remarks or "",
        }


class MaterialPurchase(db.Model):
    __tablename__ = "material_purchases"
    id = db.Column(db.Integer, primary_key=True)
    purchase_number = db.Column(db.String(80), default="")
    purchase_date = db.Column(db.Date, nullable=False)
    order_id = db.Column(db.Integer, db.ForeignKey("work_orders.id"), nullable=True)
    remarks = db.Column(db.Text, default="")
    recorded_by = db.Column(db.String(80), default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)

    lines = db.relationship("MaterialPurchaseLine", backref="purchase", lazy=True,
                            cascade="all, delete-orphan", order_by="MaterialPurchaseLine.id")

    def to_dict(self, include_lines=True):
        o = self.order
        data = {
            "id": self.id,
            "purchase_number": self.purchase_number or "",
            "purchase_date": self.purchase_date.isoformat() if self.purchase_date else None,
            "order_id": self.order_id,
            "order_number": o.order_number if o else "",
            "remarks": self.remarks or "",
            "recorded_by": self.recorded_by or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "line_count": len(self.lines or []),
            "total_quantity": round(sum((x.quantity or 0) for x in (self.lines or [])), 4),
            "total_amount": round(sum((x.total_amount or 0) for x in (self.lines or [])), 2),
        }
        if include_lines:
            data["lines"] = [x.to_dict() for x in (self.lines or [])]
        return data


class MaterialPurchaseLine(db.Model):
    __tablename__ = "material_purchase_lines"
    id = db.Column(db.Integer, primary_key=True)
    purchase_id = db.Column(db.Integer, db.ForeignKey("material_purchases.id"), nullable=False)
    serial_no = db.Column(db.String(40), default="")
    material_code = db.Column(db.String(80), default="")
    description = db.Column(db.Text, default="")
    unit = db.Column(db.String(40), default="")
    unit_rate = db.Column(db.Double, nullable=True)
    quantity = db.Column(db.Double, nullable=True)
    total_quantity = db.Column(db.Double, nullable=True)
    total_amount = db.Column(db.Double, nullable=True)
    amount_mismatch = db.Column(db.Boolean, default=False)
    remarks = db.Column(db.Text, default="")

    def to_dict(self):
        pur = self.purchase
        o = pur.order if pur else None
        return {
            "id": self.id,
            "purchase_id": self.purchase_id,
            "purchase_number": pur.purchase_number if pur else "",
            "purchase_date": pur.purchase_date.isoformat() if pur and pur.purchase_date else None,
            "order_id": pur.order_id if pur else None,
            "order_number": o.order_number if o else "",
            "recorded_by": pur.recorded_by if pur else "",
            "note_remarks": pur.remarks if pur else "",
            "serial_no": self.serial_no or "",
            "material_code": self.material_code or "",
            "description": self.description or "",
            "unit": self.unit or "",
            "unit_rate": self.unit_rate,
            "quantity": self.quantity,
            "total_quantity": self.total_quantity,
            "total_amount": self.total_amount,
            "amount_mismatch": bool(self.amount_mismatch),
            "remarks": self.remarks or "",
        }


class WageHistory(db.Model):
    __tablename__ = "wage_history"
    id = db.Column(db.Integer, primary_key=True)
    labourer_id = db.Column(db.Integer, db.ForeignKey("labourers.id"), nullable=False)
    salary_type = db.Column(db.String(20), default="daily")
    daily_wage = db.Column(db.Double, default=0)
    monthly_salary = db.Column(db.Double, default=0)
    leave_policy = db.Column(db.String(20), default="fixed")
    overtime_rate = db.Column(db.Double, default=0)
    effective_from = db.Column(db.Date, nullable=False)
    notes = db.Column(db.Text, default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)
    created_by = db.Column(db.String(80), default="admin")

    labourer = db.relationship("Labourer", backref="wage_history")

    def to_dict(self):
        return {
            "id": self.id,
            "labourer_id": self.labourer_id,
            "salary_type": self.salary_type or "daily",
            "daily_wage": self.daily_wage or 0,
            "monthly_salary": self.monthly_salary or 0,
            "leave_policy": self.leave_policy or "fixed",
            "overtime_rate": self.overtime_rate or 0,
            "effective_from": self.effective_from.isoformat() if self.effective_from else None,
            "notes": self.notes or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "created_by": self.created_by or "",
        }


class LabourAdvance(db.Model):
    __tablename__ = "labour_advances"
    id = db.Column(db.Integer, primary_key=True)
    labourer_id = db.Column(db.Integer, db.ForeignKey("labourers.id"), nullable=False)
    advance_code = db.Column(db.String(20), unique=True, nullable=True)
    advance_date = db.Column(db.Date, nullable=False)
    amount = db.Column(db.Double, default=0)
    payment_method = db.Column(db.String(40), default="Cash")
    reference_number = db.Column(db.String(80), default="")
    notes = db.Column(db.Text, default="")
    status = db.Column(db.String(40), default="open")
    idempotency_key = db.Column(db.String(80), default="")
    reversed_at = db.Column(DateTime, nullable=True)
    reversed_by = db.Column(db.String(80), default="")
    reversal_reason = db.Column(db.Text, default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by = db.Column(db.String(80), default="admin")

    labourer = db.relationship("Labourer", backref="advances")
    recoveries = db.relationship("AdvanceRecovery", backref="advance", lazy=True, cascade="all, delete-orphan")
    attachments = db.relationship("Attachment", backref="advance", lazy=True)

    def recovered_amount(self, include_reversed=False):
        total = 0.0
        for recovery in self.recoveries:
            if not include_reversed and getattr(recovery, "reversed_at", None):
                continue
            total += recovery.amount or 0
        return round(total, 2)

    def outstanding_amount(self):
        if self.status == "reversed" or self.reversed_at:
            return 0.0
        return round(max(0.0, (self.amount or 0) - self.recovered_amount()), 2)

    def display_status(self):
        if self.status == "reversed" or self.reversed_at:
            return "reversed"
        outstanding = self.outstanding_amount()
        if outstanding <= 0:
            return "recovered"
        if outstanding < round(self.amount or 0, 2):
            return "partial"
        return "open"

    def to_dict(self, extra=None):
        recovered = self.recovered_amount()
        outstanding = self.outstanding_amount()
        data = {
            "id": self.id,
            "advance_code": self.advance_code or f"ADV-{self.id:04d}",
            "labourer_id": self.labourer_id,
            "labourer_name": self.labourer.full_name if self.labourer else "",
            "labour_code": self.labourer.labour_code if self.labourer else "",
            "advance_date": self.advance_date.isoformat() if self.advance_date else None,
            "amount": self.amount or 0,
            "recovered": recovered,
            "outstanding": outstanding,
            "payment_method": self.payment_method or "Cash",
            "reference_number": self.reference_number or "",
            "notes": self.notes or "",
            "status": self.display_status(),
            "idempotency_key": self.idempotency_key or "",
            "reversed_at": self.reversed_at.isoformat() if self.reversed_at else None,
            "reversed_by": self.reversed_by or "",
            "reversal_reason": self.reversal_reason or "",
            "attachments": [x.to_dict() for x in (self.attachments or [])],
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "created_by": self.created_by or "",
        }
        if extra:
            data.update(extra)
        return data


class SalarySettlement(db.Model):
    __tablename__ = "salary_settlements"
    id = db.Column(db.Integer, primary_key=True)
    month = db.Column(db.String(7), unique=True, nullable=False)
    status = db.Column(db.String(40), default="draft")
    notes = db.Column(db.Text, default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(DateTime, nullable=True)
    finalized_at = db.Column(DateTime, nullable=True)
    reviewed_by = db.Column(db.String(80), default="")
    finalized_by = db.Column(db.String(80), default="")
    created_by = db.Column(db.String(80), default="admin")

    lines = db.relationship("SalarySettlementLine", backref="settlement", lazy=True, cascade="all, delete-orphan")

    def to_dict(self, extra=None):
        data = {
            "id": self.id,
            "month": self.month,
            "status": self.status or "draft",
            "notes": self.notes or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "reviewed_at": self.reviewed_at.isoformat() if self.reviewed_at else None,
            "finalized_at": self.finalized_at.isoformat() if self.finalized_at else None,
            "reviewed_by": self.reviewed_by or "",
            "finalized_by": self.finalized_by or "",
            "created_by": self.created_by or "",
        }
        if extra:
            data.update(extra)
        return data


class SalarySettlementLine(db.Model):
    __tablename__ = "salary_settlement_lines"
    __table_args__ = (
        db.UniqueConstraint("settlement_id", "labourer_id", name="uq_settlement_line_labourer"),
    )
    id = db.Column(db.Integer, primary_key=True)
    settlement_id = db.Column(db.Integer, db.ForeignKey("salary_settlements.id"), nullable=False)
    labourer_id = db.Column(db.Integer, db.ForeignKey("labourers.id"), nullable=False)
    salary_type = db.Column(db.String(20), default="daily")
    daily_wage = db.Column(db.Double, default=0)
    monthly_salary = db.Column(db.Double, default=0)
    leave_policy = db.Column(db.String(20), default="fixed")
    overtime_rate = db.Column(db.Double, default=0)
    payable_days = db.Column(db.Double, default=0)
    present_days = db.Column(db.Double, default=0)
    absent_days = db.Column(db.Double, default=0)
    unmarked_days = db.Column(db.Double, default=0)
    working_days = db.Column(db.Double, default=0)
    overtime_days = db.Column(db.Double, default=0)
    overtime_hours = db.Column(db.Double, default=0)
    overtime_amount = db.Column(db.Double, default=0)
    base_earnings = db.Column(db.Double, default=0)
    gross_amount = db.Column(db.Double, default=0)
    opening_advance = db.Column(db.Double, default=0)
    period_advance_total = db.Column(db.Double, default=0)
    closing_advance = db.Column(db.Double, default=0)
    advance_outstanding = db.Column(db.Double, default=0)
    advance_deduction = db.Column(db.Double, default=0)
    other_deductions = db.Column(db.Double, default=0)
    other_deduction_notes = db.Column(db.Text, default="")
    adjustment_amount = db.Column(db.Double, default=0)
    adjustment_reason = db.Column(db.Text, default="")
    net_payable = db.Column(db.Double, default=0)
    paid_amount = db.Column(db.Double, default=0)
    status = db.Column(db.String(40), default="draft")
    notes = db.Column(db.Text, default="")
    warnings_json = db.Column(db.Text, default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    labourer = db.relationship("Labourer")
    payments = db.relationship("SalaryPayment", backref="line", lazy=True, cascade="all, delete-orphan")
    recoveries = db.relationship("AdvanceRecovery", backref="line", lazy=True, cascade="all, delete-orphan")
    assignment_items = db.relationship("SalaryAssignmentItem", backref="line", lazy=True, cascade="all, delete-orphan")

    def to_dict(self, extra=None):
        warnings = []
        if self.warnings_json:
            try:
                warnings = json.loads(self.warnings_json)
            except (TypeError, ValueError):
                warnings = []
        remaining = round(max(0.0, (self.net_payable or 0) - (self.paid_amount or 0)), 2)
        data = {
            "id": self.id,
            "settlement_id": self.settlement_id,
            "labourer_id": self.labourer_id,
            "labourer_name": self.labourer.full_name if self.labourer else "",
            "labour_code": self.labourer.labour_code if self.labourer else "",
            "category": category_label(self.labourer.category) if self.labourer else "",
            "photo_url": f"/api/labourers/{self.labourer_id}/photo" if self.labourer and self.labourer.photo else "",
            "salary_type": self.salary_type or "daily",
            "daily_wage": self.daily_wage or 0,
            "monthly_salary": self.monthly_salary or 0,
            "leave_policy": self.leave_policy or "fixed",
            "overtime_rate": self.overtime_rate or 0,
            "payable_days": self.payable_days or 0,
            "present_days": self.present_days or 0,
            "absent_days": self.absent_days or 0,
            "unmarked_days": self.unmarked_days or 0,
            "working_days": self.working_days or 0,
            "overtime_days": self.overtime_days or 0,
            "overtime_hours": self.overtime_hours or 0,
            "overtime_amount": self.overtime_amount or 0,
            "base_earnings": self.base_earnings or 0,
            "gross_amount": self.gross_amount or 0,
            "opening_advance": self.opening_advance or 0,
            "period_advance_total": self.period_advance_total or 0,
            "closing_advance": self.closing_advance or 0,
            "advance_outstanding": self.advance_outstanding or 0,
            "advance_deduction": self.advance_deduction or 0,
            "other_deductions": self.other_deductions or 0,
            "other_deduction_notes": self.other_deduction_notes or "",
            "adjustment_amount": self.adjustment_amount or 0,
            "adjustment_reason": self.adjustment_reason or "",
            "other_additions": self.adjustment_amount or 0,
            "other_addition_notes": self.adjustment_reason or "",
            "net_payable": self.net_payable or 0,
            "paid_amount": self.paid_amount or 0,
            "remaining": remaining,
            "status": self.status or "draft",
            "notes": self.notes or "",
            "warnings": warnings,
        }
        if extra:
            data.update(extra)
        return data


class SalaryAssignmentItem(db.Model):
    __tablename__ = "salary_assignment_items"
    id = db.Column(db.Integer, primary_key=True)
    settlement_line_id = db.Column(db.Integer, db.ForeignKey("salary_settlement_lines.id"), nullable=False)
    assignment_id = db.Column(db.Integer, db.ForeignKey("assignments.id"), nullable=False)
    labourer_id = db.Column(db.Integer, db.ForeignKey("labourers.id"), nullable=False)
    quantity = db.Column(db.Double, default=0)
    unit = db.Column(db.String(40), default="")
    rate_per_unit = db.Column(db.Double, default=0)
    amount = db.Column(db.Double, default=0)
    paid_amount = db.Column(db.Double, default=0)
    work_date = db.Column(db.Date, nullable=True)
    order_number = db.Column(db.String(60), default="")
    assignment_code = db.Column(db.String(20), default="")
    project_description = db.Column(db.Text, default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)

    assignment = db.relationship("Assignment")
    labourer = db.relationship("Labourer")

    def to_dict(self):
        amount = round(self.amount or 0, 2)
        paid = round(self.paid_amount or 0, 2)
        remaining = round(max(0.0, amount - paid), 2)
        if paid <= 0:
            status = "Unpaid"
        elif remaining <= 0:
            status = "Paid"
        else:
            status = "Partially Paid"
        return {
            "id": self.id,
            "settlement_line_id": self.settlement_line_id,
            "assignment_id": self.assignment_id,
            "labourer_id": self.labourer_id,
            "quantity": self.quantity or 0,
            "unit": self.unit or "",
            "rate_per_unit": self.rate_per_unit or 0,
            "amount": amount,
            "paid_amount": paid,
            "remaining": remaining,
            "payment_status": status,
            "work_date": self.work_date.isoformat() if self.work_date else None,
            "order_number": self.order_number or "",
            "assignment_code": self.assignment_code or "",
            "project_description": self.project_description or "",
        }


class SalaryPayment(db.Model):
    __tablename__ = "salary_payments"
    id = db.Column(db.Integer, primary_key=True)
    line_id = db.Column(db.Integer, db.ForeignKey("salary_settlement_lines.id"), nullable=False)
    labourer_id = db.Column(db.Integer, db.ForeignKey("labourers.id"), nullable=False)
    payment_date = db.Column(db.Date, nullable=False)
    amount = db.Column(db.Double, default=0)
    method = db.Column(db.String(40), default="Cash")
    reference_number = db.Column(db.String(80), default="")
    idempotency_key = db.Column(db.String(80), default="")
    notes = db.Column(db.Text, default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)
    created_by = db.Column(db.String(80), default="admin")

    labourer = db.relationship("Labourer")

    def to_dict(self):
        return {
            "id": self.id,
            "line_id": self.line_id,
            "labourer_id": self.labourer_id,
            "labourer_name": self.labourer.full_name if self.labourer else "",
            "payment_date": self.payment_date.isoformat() if self.payment_date else None,
            "amount": self.amount or 0,
            "method": self.method or "Cash",
            "reference_number": self.reference_number or "",
            "idempotency_key": self.idempotency_key or "",
            "notes": self.notes or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "created_by": self.created_by or "",
        }


class LabourAttendance(db.Model):
    __tablename__ = "labour_attendance"
    id = db.Column(db.Integer, primary_key=True)
    labourer_id = db.Column(db.Integer, db.ForeignKey("labourers.id"), nullable=False)
    work_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), nullable=False)
    hours_worked = db.Column(db.Double, default=0)
    overtime_hours = db.Column(db.Double, default=0)
    overtime_approved = db.Column(db.Boolean, default=False)
    overtime_rate = db.Column(db.Double, default=0)
    start_time = db.Column(db.String(10), default="")
    end_time = db.Column(db.String(10), default="")
    break_minutes = db.Column(db.Integer, default=0)
    notes = db.Column(db.Text, default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by = db.Column(db.String(80), default="admin")
    updated_by = db.Column(db.String(80), default="admin")

    labourer = db.relationship("Labourer", backref="attendance_records")

    __table_args__ = (
        db.UniqueConstraint("labourer_id", "work_date", name="uq_attendance_labourer_date"),
        db.Index("ix_attendance_date", "work_date"),
        db.Index("ix_attendance_labourer", "labourer_id"),
    )

    def to_dict(self, extra=None):
        data = {
            "id": self.id,
            "labourer_id": self.labourer_id,
            "labourer_name": self.labourer.full_name if self.labourer else "",
            "labour_code": self.labourer.labour_code if self.labourer else "",
            "work_date": self.work_date.isoformat() if self.work_date else None,
            "status": self.status,
            "hours_worked": self.hours_worked or 0,
            "overtime_hours": self.overtime_hours or 0,
            "overtime_approved": bool(self.overtime_approved),
            "overtime_rate": self.overtime_rate or 0,
            "start_time": self.start_time or "",
            "end_time": self.end_time or "",
            "break_minutes": self.break_minutes or 0,
            "notes": self.notes or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "created_by": self.created_by or "",
            "updated_by": self.updated_by or "",
        }
        if extra:
            data.update(extra)
        return data


class AdvanceRecovery(db.Model):
    __tablename__ = "advance_recoveries"
    id = db.Column(db.Integer, primary_key=True)
    advance_id = db.Column(db.Integer, db.ForeignKey("labour_advances.id"), nullable=False)
    settlement_line_id = db.Column(db.Integer, db.ForeignKey("salary_settlement_lines.id"), nullable=False)
    amount = db.Column(db.Double, default=0)
    created_at = db.Column(DateTime, default=datetime.utcnow)
    created_by = db.Column(db.String(80), default="admin")
    reversed_at = db.Column(DateTime, nullable=True)
    reversed_by = db.Column(db.String(80), default="")
    reversal_reason = db.Column(db.Text, default="")

    def to_dict(self):
        line = self.line
        settlement = line.settlement if line else None
        return {
            "id": self.id,
            "advance_id": self.advance_id,
            "advance_code": self.advance.advance_code if self.advance else "",
            "settlement_line_id": self.settlement_line_id,
            "settlement_id": settlement.id if settlement else None,
            "settlement_month": settlement.month if settlement else "",
            "settlement_status": settlement.status if settlement else "",
            "amount": self.amount or 0,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "created_by": self.created_by or "",
            "reversed_at": self.reversed_at.isoformat() if self.reversed_at else None,
            "reversed_by": self.reversed_by or "",
            "reversal_reason": self.reversal_reason or "",
        }


class TaxInvoiceSequence(db.Model):
    __tablename__ = "tax_invoice_sequences"
    financial_year = db.Column(db.String(8), primary_key=True)
    month_code = db.Column(db.String(3), primary_key=True)
    last_number = db.Column(db.Integer, nullable=False, default=0)


class TaxInvoice(db.Model):
    __tablename__ = "tax_invoices"
    id = db.Column(db.Integer, primary_key=True)
    invoice_number = db.Column(db.String(40), unique=True, nullable=False)
    invoice_date = db.Column(db.Date, nullable=False)
    financial_year = db.Column(db.String(8), nullable=False)
    month_code = db.Column(db.String(3), nullable=False)
    sequence = db.Column(db.Integer, nullable=False)
    order_id = db.Column(db.Integer, db.ForeignKey("work_orders.id"), nullable=False, unique=True)
    status = db.Column(db.String(20), default="issued")
    subject = db.Column(db.Text, default="")
    place_of_supply = db.Column(db.String(200), default="")
    reverse_charge = db.Column(db.String(10), default="No")
    supplier_name = db.Column(db.String(200), default="")
    supplier_tagline = db.Column(db.String(400), default="")
    supplier_address = db.Column(db.Text, default="")
    supplier_phone = db.Column(db.String(80), default="")
    supplier_email = db.Column(db.String(160), default="")
    supplier_gstin = db.Column(db.String(20), default="")
    supplier_pan = db.Column(db.String(20), default="")
    supplier_vendor_no = db.Column(db.String(40), default="")
    bill_to_name = db.Column(db.String(200), default="")
    bill_to_org = db.Column(db.String(200), default="")
    bill_to_address = db.Column(db.Text, default="")
    bill_to_gstin = db.Column(db.String(20), default="")
    bill_to_pan = db.Column(db.String(20), default="")
    bill_to_email = db.Column(db.String(160), default="")
    bill_to_phone = db.Column(db.String(80), default="")
    ship_to_name = db.Column(db.String(200), default="")
    ship_to_org = db.Column(db.String(200), default="")
    ship_to_address = db.Column(db.Text, default="")
    ship_to_gstin = db.Column(db.String(20), default="")
    ship_to_pan = db.Column(db.String(20), default="")
    ship_to_email = db.Column(db.String(160), default="")
    ship_to_phone = db.Column(db.String(80), default="")
    ship_to_type = db.Column(db.String(20), default="")
    ship_to_entity_id = db.Column(db.Integer, nullable=True)
    way_bill_no = db.Column(db.String(80), default="")
    way_bill_date = db.Column(db.Date, nullable=True)
    challan_no = db.Column(db.String(80), default="")
    challan_date = db.Column(db.Date, nullable=True)
    po_number = db.Column(db.String(80), default="")
    po_date = db.Column(db.Date, nullable=True)
    loi_number = db.Column(db.String(80), default="")
    loi_date = db.Column(db.Date, nullable=True)
    memo_number = db.Column(db.String(80), default="")
    memo_date = db.Column(db.Date, nullable=True)
    commencement_date = db.Column(db.Date, nullable=True)
    completion_date = db.Column(db.Date, nullable=True)
    order_number = db.Column(db.String(60), default="")
    vendor_code = db.Column(db.String(80), default="")
    bank_account_name = db.Column(db.String(200), default="")
    bank_name = db.Column(db.String(160), default="")
    bank_account_number = db.Column(db.String(40), default="")
    bank_branch = db.Column(db.String(160), default="")
    bank_ifsc = db.Column(db.String(20), default="")
    taxable_amount = db.Column(db.Double, default=0)
    cgst_amount = db.Column(db.Double, default=0)
    sgst_amount = db.Column(db.Double, default=0)
    igst_amount = db.Column(db.Double, default=0)
    grand_total = db.Column(db.Double, default=0)
    say_amount = db.Column(db.Double, default=0)
    amount_in_words = db.Column(db.String(400), default="")
    pdf_path = db.Column(db.String(400), default="")
    created_by = db.Column(db.String(80), default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    cancelled_at = db.Column(DateTime, nullable=True)
    cancelled_by = db.Column(db.String(80), default="")
    cancel_reason = db.Column(db.Text, default="")

    items = db.relationship(
        "TaxInvoiceItem",
        backref="invoice",
        lazy=True,
        cascade="all, delete-orphan",
        order_by="TaxInvoiceItem.line_no",
    )
    order = db.relationship("WorkOrder", foreign_keys=[order_id])

    def to_dict(self, extra=None, include_items=False):
        data = {
            "id": self.id,
            "invoice_number": self.invoice_number,
            "invoice_date": self.invoice_date.isoformat() if self.invoice_date else None,
            "financial_year": self.financial_year or "",
            "month_code": self.month_code or "",
            "sequence": self.sequence,
            "order_id": self.order_id,
            "order_number": self.order_number or "",
            "status": self.status or "issued",
            "subject": self.subject or "",
            "place_of_supply": self.place_of_supply or "",
            "reverse_charge": self.reverse_charge or "No",
            "supplier_name": self.supplier_name or "",
            "supplier_tagline": self.supplier_tagline or "",
            "supplier_address": self.supplier_address or "",
            "supplier_phone": self.supplier_phone or "",
            "supplier_email": self.supplier_email or "",
            "supplier_gstin": self.supplier_gstin or "",
            "supplier_pan": self.supplier_pan or "",
            "supplier_vendor_no": self.supplier_vendor_no or "",
            "bill_to_name": self.bill_to_name or "",
            "bill_to_org": self.bill_to_org or "",
            "bill_to_address": self.bill_to_address or "",
            "bill_to_gstin": self.bill_to_gstin or "",
            "bill_to_pan": self.bill_to_pan or "",
            "bill_to_email": self.bill_to_email or "",
            "bill_to_phone": self.bill_to_phone or "",
            "ship_to_name": self.ship_to_name or "",
            "ship_to_org": self.ship_to_org or "",
            "ship_to_address": self.ship_to_address or "",
            "ship_to_gstin": self.ship_to_gstin or "",
            "ship_to_pan": self.ship_to_pan or "",
            "ship_to_email": self.ship_to_email or "",
            "ship_to_phone": self.ship_to_phone or "",
            "ship_to_type": self.ship_to_type or "",
            "ship_to_entity_id": self.ship_to_entity_id,
            "way_bill_no": self.way_bill_no or "",
            "way_bill_date": self.way_bill_date.isoformat() if self.way_bill_date else None,
            "challan_no": self.challan_no or "",
            "challan_date": self.challan_date.isoformat() if self.challan_date else None,
            "po_number": self.po_number or "",
            "po_date": self.po_date.isoformat() if self.po_date else None,
            "loi_number": self.loi_number or "",
            "loi_date": self.loi_date.isoformat() if self.loi_date else None,
            "memo_number": self.memo_number or "",
            "memo_date": self.memo_date.isoformat() if self.memo_date else None,
            "commencement_date": self.commencement_date.isoformat() if self.commencement_date else None,
            "completion_date": self.completion_date.isoformat() if self.completion_date else None,
            "vendor_code": self.vendor_code or "",
            "bank_account_name": self.bank_account_name or "",
            "bank_name": self.bank_name or "",
            "bank_account_number": self.bank_account_number or "",
            "bank_branch": self.bank_branch or "",
            "bank_ifsc": self.bank_ifsc or "",
            "taxable_amount": self.taxable_amount or 0,
            "cgst_amount": self.cgst_amount or 0,
            "sgst_amount": self.sgst_amount or 0,
            "igst_amount": self.igst_amount or 0,
            "grand_total": self.grand_total or 0,
            "say_amount": self.say_amount or 0,
            "amount_in_words": self.amount_in_words or "",
            "created_by": self.created_by or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "cancelled_at": self.cancelled_at.isoformat() if self.cancelled_at else None,
            "cancelled_by": self.cancelled_by or "",
            "cancel_reason": self.cancel_reason or "",
        }
        if include_items:
            data["items"] = [row.to_dict() for row in self.items]
        if extra:
            data.update(extra)
        return data


class TaxInvoiceItem(db.Model):
    __tablename__ = "tax_invoice_items"
    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey("tax_invoices.id"), nullable=False)
    line_no = db.Column(db.Integer, default=0)
    sl_no = db.Column(db.String(40), default="")
    product = db.Column(db.Text, default="")
    hsn_sac = db.Column(db.String(40), default="")
    unit = db.Column(db.String(40), default="")
    rate = db.Column(db.Double, nullable=True)
    quantity = db.Column(db.Double, nullable=True)
    taxable_amount = db.Column(db.Double, default=0)
    cgst_rate = db.Column(db.Double, nullable=True)
    cgst_amount = db.Column(db.Double, default=0)
    sgst_rate = db.Column(db.Double, nullable=True)
    sgst_amount = db.Column(db.Double, default=0)
    igst_rate = db.Column(db.Double, nullable=True)
    igst_amount = db.Column(db.Double, default=0)
    line_total = db.Column(db.Double, default=0)
    order_material_id = db.Column(db.Integer, nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "invoice_id": self.invoice_id,
            "line_no": self.line_no or 0,
            "sl_no": self.sl_no or "",
            "product": self.product or "",
            "hsn_sac": self.hsn_sac or "",
            "unit": self.unit or "",
            "rate": self.rate,
            "quantity": self.quantity,
            "taxable_amount": self.taxable_amount or 0,
            "cgst_rate": self.cgst_rate,
            "cgst_amount": self.cgst_amount or 0,
            "sgst_rate": self.sgst_rate,
            "sgst_amount": self.sgst_amount or 0,
            "igst_rate": self.igst_rate,
            "igst_amount": self.igst_amount or 0,
            "line_total": self.line_total or 0,
            "order_material_id": self.order_material_id,
        }


SHUTDOWN_STATUSES = ("Draft", "Issued", "In Progress", "Completed", "Cancelled")


class ShutdownForm(db.Model):
    __tablename__ = "shutdown_forms"
    id = db.Column(db.Integer, primary_key=True)
    tracking_id = db.Column(db.String(40), unique=True, nullable=True)
    order_id = db.Column(db.Integer, nullable=True)
    order_ref = db.Column(db.String(120), default="")
    memo_no = db.Column(db.String(160), default="")
    shutdown_date = db.Column(db.Date, nullable=True)
    start_time = db.Column(db.String(20), default="")
    end_time = db.Column(db.String(20), default="")
    status = db.Column(db.String(30), default="Draft")
    division = db.Column(db.String(160), default="")
    division_region = db.Column(db.String(200), default="")
    location = db.Column(db.String(300), default="")
    work_subject = db.Column(db.Text, default="")
    loi_no = db.Column(db.String(160), default="")
    subject = db.Column(db.Text, default="")
    feeder = db.Column(db.String(300), default="")
    workmen_count = db.Column(db.String(40), default="")
    work_order_id = db.Column(db.Integer, nullable=True)
    work_order_number = db.Column(db.String(80), default="")
    template_fields_json = db.Column(db.Text, default="{}")
    document_json = db.Column(db.Text, default="{}")
    issued_by = db.Column(db.String(120), default="")
    issued_at = db.Column(DateTime, nullable=True)
    created_by = db.Column(db.String(80), default="")
    updated_by = db.Column(db.String(80), default="")
    created_at = db.Column(DateTime, default=datetime.utcnow)
    updated_at = db.Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def document(self):
        raw = self.template_fields_json
        if not raw or raw == "{}":
            raw = self.document_json
        try:
            data = json.loads(raw or "{}")
        except (TypeError, ValueError):
            data = {}
        return data if isinstance(data, dict) else {}

    def to_dict(self, include_document=False):
        legacy_doc = {}
        if include_document:
            legacy_doc = self.document()
        data = {
            "id": self.id,
            "tracking_id": self.tracking_id or "",
            "order_id": self.order_id or self.work_order_id,
            "order_ref": self.order_ref or self.work_order_number or "",
            "memo_no": self.memo_no or "",
            "shutdown_date": self.shutdown_date.isoformat() if self.shutdown_date else "",
            "start_time": self.start_time or "",
            "end_time": self.end_time or "",
            "status": self.status or "Draft",
            "division": self.division or "",
            "division_region": self.division_region or "",
            "location": self.location or "",
            "work_subject": self.work_subject or self.subject or "",
            "subject": self.subject or self.work_subject or "",
            "loi_no": self.loi_no or "",
            "feeder": self.feeder or "",
            "workmen_count": self.workmen_count or "",
            "work_order_id": self.work_order_id or self.order_id,
            "work_order_number": self.work_order_number or self.order_ref or "",
            "issued_by": self.issued_by or "",
            "issued_at": self.issued_at.isoformat() if self.issued_at else None,
            "created_by": self.created_by or "",
            "updated_by": self.updated_by or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_document:
            data["document"] = legacy_doc
            data["template_fields"] = legacy_doc
        return data
