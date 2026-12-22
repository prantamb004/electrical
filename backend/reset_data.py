"""Reset portal business data while keeping admin login, settings and materials catalog.

Usage:
    python3 reset_data.py --yes

Clears labourers, orders, assignments, divisions, stock, payroll, attendance,
expenses, attachments and audit logs. Material catalog, users and settings stay.
"""
import os
import shutil
import sys
from datetime import datetime

from app import app, db
from models import (
    AdvanceRecovery, Assignment, AssignmentPayment, Attachment, AuditLog,
    Division, Expense, LabourAdvance, LabourAttendance, Labourer, Material,
    MaterialCatalog, OrderExtractJob, OrderMaterial, OrderMaterialAsset, SalaryPayment,
    SalarySettlement, SalarySettlementLine, StockItem, Substation, Supply,
    WageHistory, WorkOrder, assignment_labourers,
)

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
BACKUP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads_backup")


def _safe_uri(uri):
    if not uri:
        return "(unset)"
    if "://" not in uri:
        return uri
    scheme, rest = uri.split("://", 1)
    if "@" in rest:
        rest = rest.split("@", 1)[1]
        return f"{scheme}://***@{rest}"
    return uri


def reset():
    with app.app_context():
        uri = app.config.get("SQLALCHEMY_DATABASE_URI", "")
        print(f"Target database: {_safe_uri(uri)}")
        if "mysql" in (uri or "").lower():
            print("Refusing to wipe MySQL unless --yes is passed (already required).")
        catalog_count = MaterialCatalog.query.count()
        models = (
            AdvanceRecovery, SalaryPayment, SalarySettlementLine, SalarySettlement,
            LabourAttendance, LabourAdvance, WageHistory, AssignmentPayment,
            OrderMaterialAsset, OrderMaterial, OrderExtractJob, Attachment, Expense, Material,
            Assignment, WorkOrder, Labourer, Supply, Substation, Division,
            StockItem, AuditLog,
        )
        db.session.execute(assignment_labourers.delete())
        print("cleared assignment_labourers")
        for model in models:
            deleted = db.session.query(model).delete()
            print(f"cleared {model.__tablename__}: {deleted} rows")
        db.session.commit()
        print(f"kept material_catalog: {catalog_count} rows")
        print("kept users and settings")

        if os.path.isdir(UPLOAD_DIR):
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            dest = os.path.join(BACKUP_DIR, stamp)
            moved = 0
            for name in os.listdir(UPLOAD_DIR):
                path = os.path.join(UPLOAD_DIR, name)
                if name == ".gitkeep" or not os.path.isfile(path):
                    continue
                os.makedirs(dest, exist_ok=True)
                shutil.copy2(path, os.path.join(dest, name))
                moved += 1
            if moved:
                print(f"copied {moved} upload files to {dest}")

    print("Reset complete. Materials catalog, admin login and settings were preserved.")


if __name__ == "__main__":
    if "--yes" not in sys.argv:
        print("This will permanently clear portal business data except the materials catalog.")
        print("Re-run with: python3 reset_data.py --yes")
        sys.exit(1)
    reset()
