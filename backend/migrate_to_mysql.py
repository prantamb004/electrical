"""Copy portal.db (SQLite) into MySQL 8.4 electrical_contractor_portal.

Usage:
    python3 migrate_to_mysql.py
    python3 migrate_to_mysql.py --force

Preserves primary keys, password hashes, and file path references.
Does not modify or delete backend/portal.db.
"""
import argparse
import os
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

os.environ["SKIP_DB_BOOTSTRAP"] = "1"

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from app import DEFAULT_DATABASE_URL, app
from models import db

SQLITE_PATH = Path(__file__).resolve().parent / "portal.db"

TABLE_ORDER = [
    "users",
    "divisions",
    "labourers",
    "material_catalog",
    "stock_items",
    "settings",
    "audit_logs",
    "work_order_sequences",
    "material_consumptions",
    "supplies",
    "substations",
    "wage_history",
    "labour_advances",
    "labour_attendance",
    "salary_settlements",
    "work_orders",
    "assignments",
    "material_receipts",
    "material_purchases",
    "assignment_labourers",
    "materials",
    "assignment_payments",
    "expenses",
    "salary_settlement_lines",
    "salary_payments",
    "advance_recoveries",
    "salary_assignment_items",
    "attachments",
    "order_extract_jobs",
    "order_materials",
    "order_material_assets",
    "material_returns",
    "material_receipt_lines",
    "material_purchase_lines",
]


def sqlite_tables(conn):
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    return [r[0] for r in rows]


def sqlite_columns(conn, table):
    return [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")').fetchall()]


def mysql_columns(engine, table):
    insp = inspect(engine)
    return [c["name"] for c in insp.get_columns(table)]


def quote_ident(name):
    return "`" + name.replace("`", "``") + "`"


def convert_value(value):
    if isinstance(value, bytes):
        return value.decode("utf-8")
    return value


def table_counts(conn, tables, quoted=False):
    out = {}
    for table in tables:
        ident = quote_ident(table) if quoted else f'"{table}"'
        out[table] = conn.execute(f"SELECT COUNT(*) FROM {ident}").fetchone()[0]
    return out


def mysql_counts(engine, tables):
    out = {}
    with engine.connect() as conn:
        for table in tables:
            out[table] = conn.execute(text(f"SELECT COUNT(*) FROM {quote_ident(table)}")).scalar()
    return out


def reset_auto_increment(engine, table):
    with engine.begin() as conn:
        pk = conn.execute(
            text(
                "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t "
                "AND EXTRA LIKE '%auto_increment%'"
            ),
            {"t": table},
        ).fetchone()
        if not pk:
            return
        col = pk[0]
        max_id = conn.execute(text(f"SELECT MAX({quote_ident(col)}) FROM {quote_ident(table)}")).scalar()
        next_id = int(max_id or 0) + 1
        conn.execute(text(f"ALTER TABLE {quote_ident(table)} AUTO_INCREMENT = {next_id}"))


def copy_table(sqlite_conn, engine, table, source_cols, dest_cols):
    cols = [c for c in source_cols if c in dest_cols]
    if not cols:
        return 0
    col_list = ", ".join('"' + c + '"' for c in cols)
    rows = sqlite_conn.execute(f'SELECT {col_list} FROM "{table}"').fetchall()
    if not rows:
        return 0
    placeholders = ", ".join([f":{c}" for c in cols])
    col_sql = ", ".join(quote_ident(c) for c in cols)
    sql = text(f"INSERT INTO {quote_ident(table)} ({col_sql}) VALUES ({placeholders})")
    payload = [dict(zip(cols, [convert_value(v) for v in row])) for row in rows]
    with engine.begin() as conn:
        conn.execute(sql, payload)
    return len(payload)


def mysql_has_rows(engine, tables):
    counts = mysql_counts(engine, tables)
    return any(n > 0 for n in counts.values()), counts


def truncate_mysql(engine, tables):
    with engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for table in tables:
            conn.execute(text(f"TRUNCATE TABLE {quote_ident(table)}"))
        conn.execute(text("SET FOREIGN_KEY_CHECKS=1"))


def print_report(sqlite_counts, mysql_counts_map, missing):
    width = max((len(t) for t in sqlite_counts), default=8)
    print(f"{'table'.ljust(width)}  sqlite  mysql  status")
    ok = True
    for table in sorted(set(sqlite_counts) | set(mysql_counts_map)):
        s = sqlite_counts.get(table, 0)
        m = mysql_counts_map.get(table, 0)
        status = "OK" if s == m else "MISMATCH"
        if s != m:
            ok = False
        print(f"{table.ljust(width)}  {s:6d}  {m:5d}  {status}")
    if missing:
        print("SQLite tables not in MySQL schema:", ", ".join(missing))
        ok = False
    return ok


def main():
    parser = argparse.ArgumentParser(description="Migrate portal.db to MySQL 8.4")
    parser.add_argument("--force", action="store_true", help="Replace existing MySQL rows")
    parser.add_argument("--sqlite", default=str(SQLITE_PATH), help="Path to SQLite file")
    args = parser.parse_args()

    sqlite_path = Path(args.sqlite)
    if not sqlite_path.exists():
        print(f"SQLite file not found: {sqlite_path}")
        return 1

    uri = app.config["SQLALCHEMY_DATABASE_URI"]
    url = make_url(uri)
    print(f"Source: {sqlite_path}")
    print(f"Target: {url.render_as_string(hide_password=True)}")

    engine = create_engine(uri, pool_pre_ping=True)
    with app.app_context():
        db.create_all()
        from app import ensure_schema
        ensure_schema()

    sqlite_conn = sqlite3.connect(str(sqlite_path))
    sqlite_conn.row_factory = sqlite3.Row
    src_tables = sqlite_tables(sqlite_conn)
    dest_tables = inspect(engine).get_table_names()
    missing = [t for t in src_tables if t not in dest_tables]
    ordered = [t for t in TABLE_ORDER if t in src_tables and t in dest_tables]
    extras = [t for t in src_tables if t not in TABLE_ORDER and t in dest_tables]
    ordered.extend(extras)

    populated, existing = mysql_has_rows(engine, ordered)
    if populated and not args.force:
        print("MySQL already has data. Re-run with --force to replace it.")
        print_report(table_counts(sqlite_conn, src_tables), existing, missing)
        sqlite_conn.close()
        return 1
    if populated and args.force:
        print("Clearing existing MySQL rows (--force).")
        truncate_mysql(engine, ordered)

    src_counts = table_counts(sqlite_conn, src_tables)
    copied = {}
    for table in ordered:
        src_cols = sqlite_columns(sqlite_conn, table)
        dest_cols = mysql_columns(engine, table)
        n = copy_table(sqlite_conn, engine, table, src_cols, dest_cols)
        copied[table] = n
        reset_auto_increment(engine, table)
        print(f"copied {table}: {n}")

    dest_counts = mysql_counts(engine, ordered)
    print()
    ok = print_report(src_counts, dest_counts, missing)
    sqlite_conn.close()
    if not ok:
        print("Migration finished with mismatches.")
        return 1
    print("Migration complete. portal.db was not modified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
