"""Safe, one-time SQLite-to-PostgreSQL data migration script for GreenLeaf Grocers.

Safety guarantees:
- Opens the source SQLite database strictly READ-ONLY (mode=ro); never modifies or deletes it.
- Reads target PostgreSQL URL from --target or DATABASE_URL env var (never hardcoded, masked in logs).
- Refuses to write into a non-empty target database (prevents overwriting live data).
- Transfers all 5 tables inside a single database transaction in strict foreign-key order:
    users -> suppliers -> products -> sales -> sale_items
- Preserves exact primary key IDs, Werkzeug password hashes, Decimal monetary values,
  booleans, dates, times, and timestamps.
- Resets all 5 PostgreSQL SERIAL sequences after insert so future inserts never collide.
- Verifies exact row counts AND monetary SUM totals before committing; rolls back on mismatch.

Usage:
    # 1. Inspect source data & validate (no writes):
    python migrate_sqlite_to_postgres.py --dry-run

    # 2. Run actual migration (PowerShell example):
    $env:DATABASE_URL="postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require"
    python migrate_sqlite_to_postgres.py
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from dotenv import load_dotenv
from sqlalchemy import create_engine, func, insert, select, text
from sqlalchemy.engine import Engine

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

from flask import Flask  # noqa: E402
from models import Product, Sale, SaleItem, Supplier, User, db  # noqa: E402

TABLE_SPECS = [
    ("users", User, "user_id"),
    ("suppliers", Supplier, "supplier_id"),
    ("products", Product, "product_id"),
    ("sales", Sale, "sale_id"),
    ("sale_items", SaleItem, "sale_item_id"),
]


def _mask_url(url: str) -> str:
    """Redact credentials before printing any database URL."""
    try:
        parts = urlsplit(url)
        if not parts.password:
            return url
        netloc = f"{parts.username or ''}:***@{parts.hostname or ''}"
        if parts.port:
            netloc += f":{parts.port}"
        return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))
    except Exception:
        return "<redacted-url>"


def _normalize_pg_url(raw_url: str) -> str:
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


def _parse_iso_date(val) -> date | None:
    if val is None or val == "":
        return None
    if isinstance(val, date) and not isinstance(val, datetime):
        return val
    return date.fromisoformat(str(val)[:10])


def _parse_iso_time(val) -> time:
    if isinstance(val, time):
        return val
    raw = str(val).strip()
    # Handle fractional seconds if present
    if "." in raw:
        raw = raw.split(".", 1)[0]
    return time.fromisoformat(raw)


def _parse_iso_datetime(val) -> datetime:
    if isinstance(val, datetime):
        return val.replace(tzinfo=None)
    return datetime.fromisoformat(str(val).strip().replace("Z", "")).replace(tzinfo=None)


def _to_decimal(val) -> Decimal:
    if val is None:
        return Decimal("0.00")
    return Decimal(str(val)).quantize(Decimal("0.01"))


def _read_sqlite_readonly(source_path: Path) -> tuple[dict[str, list[dict]], dict[str, Decimal]]:
    """Read all 5 tables from SQLite using strict read-only URI mode."""
    if not source_path.is_file():
        raise FileNotFoundError(f"Source SQLite file not found: {source_path}")

    uri = f"file:{source_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows_by_table: dict[str, list[dict]] = {}

        # Users
        users = []
        for r in conn.execute("SELECT * FROM users ORDER BY user_id ASC").fetchall():
            users.append(
                {
                    "user_id": int(r["user_id"]),
                    "username": r["username"],
                    "full_name": r["full_name"] or "",
                    "password_hash": r["password_hash"],
                    "role": r["role"],
                    "is_active_account": bool(r["is_active_account"]),
                    "created_at": _parse_iso_datetime(r["created_at"]),
                }
            )
        rows_by_table["users"] = users

        # Suppliers
        suppliers = []
        for r in conn.execute("SELECT * FROM suppliers ORDER BY supplier_id ASC").fetchall():
            suppliers.append(
                {
                    "supplier_id": int(r["supplier_id"]),
                    "name": r["name"],
                    "phone": r["phone"],
                    "email": r["email"],
                }
            )
        rows_by_table["suppliers"] = suppliers

        # Products
        products = []
        for r in conn.execute("SELECT * FROM products ORDER BY product_id ASC").fetchall():
            products.append(
                {
                    "product_id": int(r["product_id"]),
                    "name": r["name"],
                    "category": r["category"],
                    "unit_price": _to_decimal(r["unit_price"]),
                    "stock_qty": int(r["stock_qty"]),
                    "reorder_level": int(r["reorder_level"]),
                    "expiry_date": _parse_iso_date(r["expiry_date"]),
                    "supplier_id": int(r["supplier_id"]),
                    "created_at": _parse_iso_datetime(r["created_at"]),
                }
            )
        rows_by_table["products"] = products

        # Sales
        sales = []
        sales_total = Decimal("0.00")
        for r in conn.execute("SELECT * FROM sales ORDER BY sale_id ASC").fetchall():
            total_amt = _to_decimal(r["total_amount"])
            sales_total += total_amt
            sales.append(
                {
                    "sale_id": int(r["sale_id"]),
                    "invoice_number": r["invoice_number"],
                    "sale_date": _parse_iso_date(r["sale_date"]),
                    "sale_time": _parse_iso_time(r["sale_time"]),
                    "user_id": int(r["user_id"]),
                    "subtotal": _to_decimal(r["subtotal"]),
                    "discount": _to_decimal(r["discount"]),
                    "total_amount": total_amt,
                }
            )
        rows_by_table["sales"] = sales

        # Sale Items
        sale_items = []
        items_total = Decimal("0.00")
        for r in conn.execute("SELECT * FROM sale_items ORDER BY sale_item_id ASC").fetchall():
            line_amt = _to_decimal(r["item_total"])
            items_total += line_amt
            sale_items.append(
                {
                    "sale_item_id": int(r["sale_item_id"]),
                    "sale_id": int(r["sale_id"]),
                    "product_id": int(r["product_id"]),
                    "quantity": int(r["quantity"]),
                    "price": _to_decimal(r["price"]),
                    "item_total": line_amt,
                }
            )
        rows_by_table["sale_items"] = sale_items

        totals = {
            "sales_total_amount": sales_total.quantize(Decimal("0.01")),
            "sale_items_total": items_total.quantize(Decimal("0.01")),
        }
        return rows_by_table, totals
    finally:
        conn.close()


def _ensure_schema(engine: Engine) -> None:
    """Create all GreenLeaf tables on the target engine using ORM metadata."""
    temp_app = Flask("greenleaf_migrate_schema")
    temp_app.config["SQLALCHEMY_DATABASE_URI"] = str(engine.url)
    db.metadata.create_all(bind=engine)


def _reset_pg_sequences(conn) -> None:
    """Advance PostgreSQL SERIAL sequences to match imported explicit primary keys."""
    for table_name, _model, pk_col in TABLE_SPECS:
        sql = text(
            f"SELECT setval("
            f"pg_get_serial_sequence('{table_name}', '{pk_col}'), "
            f"COALESCE((SELECT MAX({pk_col}) FROM {table_name}), 1), "
            f"EXISTS (SELECT 1 FROM {table_name})"
            f")"
        )
        conn.execute(sql)


def migrate(
    source_path: Path,
    target_url: str | None,
    dry_run: bool = False,
    allow_sqlite_target: bool = False,
    auto_yes: bool = False,
) -> int:
    print("=" * 64)
    print("  GreenLeaf Grocers — SQLite -> PostgreSQL Migration")
    print("=" * 64)
    print(f"  Source SQLite : {source_path} (read-only)")

    rows_by_table, src_totals = _read_sqlite_readonly(source_path)

    print("\n  Source Row Counts:")
    for table_name, _model, _pk in TABLE_SPECS:
        print(f"    {table_name:<12}: {len(rows_by_table[table_name])}")
    print(f"    Sales SUM   : Rs. {src_totals['sales_total_amount']:,.2f}")
    print(f"    Items SUM   : Rs. {src_totals['sale_items_total']:,.2f}")

    # Integrity quick-check on source FK IDs before touching target
    user_ids = {r["user_id"] for r in rows_by_table["users"]}
    sup_ids = {r["supplier_id"] for r in rows_by_table["suppliers"]}
    prod_ids = {r["product_id"] for r in rows_by_table["products"]}
    sale_ids = {r["sale_id"] for r in rows_by_table["sales"]}

    missing_sup = [p["product_id"] for p in rows_by_table["products"] if p["supplier_id"] not in sup_ids]
    missing_usr = [s["sale_id"] for s in rows_by_table["sales"] if s["user_id"] not in user_ids]
    missing_sale = [i["sale_item_id"] for i in rows_by_table["sale_items"] if i["sale_id"] not in sale_ids]
    missing_prod = [i["sale_item_id"] for i in rows_by_table["sale_items"] if i["product_id"] not in prod_ids]
    if missing_sup or missing_usr or missing_sale or missing_prod:
        print("\n[ERROR] Source SQLite failed foreign-key integrity check:")
        print(f"  products missing supplier: {missing_sup}")
        print(f"  sales missing user       : {missing_usr}")
        print(f"  items missing sale       : {missing_sale}")
        print(f"  items missing product    : {missing_prod}")
        return 1

    print("\n  Source FK Integrity: OK (0 orphan rows)")

    if dry_run and not target_url:
        print("\n[DRY RUN] Completed source validation. No target database contacted or modified.")
        return 0

    if not target_url:
        print("\n[ERROR] No target DATABASE_URL provided. Pass --target or set $env:DATABASE_URL.")
        return 1

    normalized = _normalize_pg_url(target_url)
    is_pg = normalized.startswith("postgresql://")
    if not is_pg and not allow_sqlite_target:
        print("\n[ERROR] Target DATABASE_URL must start with postgresql:// (or postgres://).")
        print(f"        Received: {_mask_url(normalized)}")
        return 1

    print(f"  Target DB     : {_mask_url(normalized)}")
    engine_opts = {"pool_pre_ping": True} if is_pg else {}
    engine = create_engine(normalized, **engine_opts)

    try:
        # Ensure schema exists before checking existing counts
        _ensure_schema(engine)

        with engine.connect() as conn:
            existing_counts = {}
            for table_name, model, _pk in TABLE_SPECS:
                existing_counts[table_name] = conn.execute(select(func.count()).select_from(model.__table__)).scalar() or 0

        print("\n  Target Existing Row Counts:")
        for table_name, cnt in existing_counts.items():
            print(f"    {table_name:<12}: {cnt}")

        if dry_run:
            print("\n[DRY RUN] Target connection & schema verified. No rows were written.")
            return 0

        if any(cnt > 0 for cnt in existing_counts.values()):
            print("\n[ABORT] Target database is NOT empty. Refusing to overwrite or duplicate existing data.")
            return 2

        if not auto_yes:
            confirm = input("\nProceed with copying all rows into the target database? (yes/no): ").strip().lower()
            if confirm != "yes":
                print("[CANCELLED] Migration aborted by user. No data was modified.")
                return 0

        # Perform full migration inside a single atomic transaction
        with engine.begin() as conn:
            for table_name, model, _pk in TABLE_SPECS:
                rows = rows_by_table[table_name]
                if rows:
                    conn.execute(insert(model.__table__), rows)

            if is_pg:
                _reset_pg_sequences(conn)

            # Verify exact counts & monetary totals BEFORE commit
            print("\n  Verifying Target After Insert (pre-commit):")
            for table_name, model, _pk in TABLE_SPECS:
                dst_cnt = conn.execute(select(func.count()).select_from(model.__table__)).scalar() or 0
                src_cnt = len(rows_by_table[table_name])
                status = "OK" if dst_cnt == src_cnt else "MISMATCH"
                print(f"    {table_name:<12}: {dst_cnt} (source: {src_cnt}) [{status}]")
                if dst_cnt != src_cnt:
                    raise RuntimeError(f"Row count mismatch on {table_name}: {dst_cnt} != {src_cnt}")

            dst_sales_total = _to_decimal(
                conn.execute(select(func.coalesce(func.sum(Sale.total_amount), 0))).scalar()
            )
            dst_items_total = _to_decimal(
                conn.execute(select(func.coalesce(func.sum(SaleItem.item_total), 0))).scalar()
            )
            print(f"    Sales SUM   : Rs. {dst_sales_total:,.2f} (source: Rs. {src_totals['sales_total_amount']:,.2f})")
            print(f"    Items SUM   : Rs. {dst_items_total:,.2f} (source: Rs. {src_totals['sale_items_total']:,.2f})")

            if dst_sales_total != src_totals["sales_total_amount"] or dst_items_total != src_totals["sale_items_total"]:
                raise RuntimeError("Monetary total mismatch between source SQLite and target database!")

        print("\n[SUCCESS] Migration committed and verified cleanly!")
        if is_pg:
            print("          All 5 PostgreSQL SERIAL sequences were synchronized.")
        print("          Source SQLite file was untouched.")
        return 0

    except Exception as exc:
        print(f"\n[FAILED] Migration rolled back due to error: {exc}")
        return 1
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Safely migrate GreenLeaf Grocers SQLite data to PostgreSQL.")
    parser.add_argument(
        "--source",
        type=Path,
        default=BASE_DIR / "database" / "greenleaf.db",
        help="Path to source SQLite database (default: database/greenleaf.db).",
    )
    parser.add_argument(
        "--target",
        type=str,
        default=os.environ.get("DATABASE_URL"),
        help="Target PostgreSQL DATABASE_URL (default: $DATABASE_URL).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate source data (and target connectivity if provided) without writing anything.",
    )
    parser.add_argument(
        "--allow-sqlite-target",
        action="store_true",
        help="Allow a SQLite URL as target for isolated local dry-run testing.",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip interactive confirmation prompt.",
    )
    args = parser.parse_args()
    raise SystemExit(
        migrate(
            source_path=args.source,
            target_url=args.target,
            dry_run=args.dry_run,
            allow_sqlite_target=args.allow_sqlite_target,
            auto_yes=args.yes,
        )
    )


if __name__ == "__main__":
    main()
