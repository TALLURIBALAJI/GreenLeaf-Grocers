"""Safe, one-time SQLite-to-PostgreSQL data migration script for GreenLeaf Grocers.

Safety guarantees:
- Opens the source SQLite database strictly READ-ONLY (mode=ro); never modifies or deletes it.
- --dry-run performs ZERO writes (no DDL table creation, no DML inserts/updates/deletes).
- Reads target PostgreSQL URL from --target or DATABASE_URL env var (never hardcoded, masked in logs).
- Refuses to write into a non-empty target database (prevents overwriting live data).
- Transfers all 5 tables inside a single atomic transaction in strict foreign-key order:
    users -> suppliers -> products -> sales -> sale_items
- Preserves exact primary key IDs, Werkzeug password hashes, Decimal monetary values,
  booleans, dates, times, and timestamps.
- Resets all 5 PostgreSQL SERIAL sequences after insert so future inserts never collide.
- Verifies BEFORE commit (rolling back on any mismatch):
    * Exact row counts for all 5 tables
    * Exact primary-key ID sets for all 5 tables
    * Exact foreign-key relationship mappings (products->suppliers, sales->users, sale_items->sales/products)
    * Exact password hashes (in-memory equality check; never printed or logged)
    * Exact per-row & aggregate Decimal monetary values across products, sales, and sale_items

Usage:
    # 1. Source-only dry-run (no target connection, zero writes):
    python migrate_sqlite_to_postgres.py --dry-run

    # 2. Target-connected dry-run (read-only SELECT 1 & table check, zero writes):
    $env:DATABASE_URL="postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require"
    python migrate_sqlite_to_postgres.py --dry-run

    # 3. Actual one-time migration (PowerShell):
    python migrate_sqlite_to_postgres.py
"""

from __future__ import annotations

import argparse
import os
import sqlite3
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from dotenv import load_dotenv
from flask import Flask
from sqlalchemy import create_engine, func, insert, inspect, select, text
from sqlalchemy.engine import Engine

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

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

        products = []
        products_price_sum = Decimal("0.00")
        for r in conn.execute("SELECT * FROM products ORDER BY product_id ASC").fetchall():
            unit_price = _to_decimal(r["unit_price"])
            products_price_sum += unit_price
            products.append(
                {
                    "product_id": int(r["product_id"]),
                    "name": r["name"],
                    "category": r["category"],
                    "unit_price": unit_price,
                    "stock_qty": int(r["stock_qty"]),
                    "reorder_level": int(r["reorder_level"]),
                    "expiry_date": _parse_iso_date(r["expiry_date"]),
                    "supplier_id": int(r["supplier_id"]),
                    "created_at": _parse_iso_datetime(r["created_at"]),
                }
            )
        rows_by_table["products"] = products

        sales = []
        sales_subtotal_sum = Decimal("0.00")
        sales_discount_sum = Decimal("0.00")
        sales_total_sum = Decimal("0.00")
        for r in conn.execute("SELECT * FROM sales ORDER BY sale_id ASC").fetchall():
            subtotal = _to_decimal(r["subtotal"])
            discount = _to_decimal(r["discount"])
            total_amt = _to_decimal(r["total_amount"])
            sales_subtotal_sum += subtotal
            sales_discount_sum += discount
            sales_total_sum += total_amt
            sales.append(
                {
                    "sale_id": int(r["sale_id"]),
                    "invoice_number": r["invoice_number"],
                    "sale_date": _parse_iso_date(r["sale_date"]),
                    "sale_time": _parse_iso_time(r["sale_time"]),
                    "user_id": int(r["user_id"]),
                    "subtotal": subtotal,
                    "discount": discount,
                    "total_amount": total_amt,
                }
            )
        rows_by_table["sales"] = sales

        sale_items = []
        items_price_sum = Decimal("0.00")
        items_total_sum = Decimal("0.00")
        for r in conn.execute("SELECT * FROM sale_items ORDER BY sale_item_id ASC").fetchall():
            price = _to_decimal(r["price"])
            line_amt = _to_decimal(r["item_total"])
            items_price_sum += price
            items_total_sum += line_amt
            sale_items.append(
                {
                    "sale_item_id": int(r["sale_item_id"]),
                    "sale_id": int(r["sale_id"]),
                    "product_id": int(r["product_id"]),
                    "quantity": int(r["quantity"]),
                    "price": price,
                    "item_total": line_amt,
                }
            )
        rows_by_table["sale_items"] = sale_items

        totals = {
            "products_price_sum": products_price_sum.quantize(Decimal("0.01")),
            "sales_subtotal_sum": sales_subtotal_sum.quantize(Decimal("0.01")),
            "sales_discount_sum": sales_discount_sum.quantize(Decimal("0.01")),
            "sales_total_amount": sales_total_sum.quantize(Decimal("0.01")),
            "sale_items_price_sum": items_price_sum.quantize(Decimal("0.01")),
            "sale_items_total": items_total_sum.quantize(Decimal("0.01")),
        }
        return rows_by_table, totals
    finally:
        conn.close()


def _inspect_target_readonly(engine: Engine) -> dict[str, int | None]:
    """Read-only check of target tables and row counts (never creates tables or writes data)."""
    counts: dict[str, int | None] = {}
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
        inspector = inspect(conn)
        existing_tables = set(inspector.get_table_names())
        for table_name, model, _pk in TABLE_SPECS:
            if table_name not in existing_tables:
                counts[table_name] = None
            else:
                counts[table_name] = conn.execute(select(func.count()).select_from(model.__table__)).scalar() or 0
    return counts


def _ensure_schema(engine: Engine) -> None:
    """Create all GreenLeaf tables on the target engine using ORM metadata (write mode only)."""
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


def _verify_target_full(conn, rows_by_table: dict[str, list[dict]], src_totals: dict[str, Decimal]) -> None:
    """Verify counts, PK IDs, FK relationships, password hashes (redacted), and exact money values."""
    print("\n  Deep Verification (pre-commit):")

    # 1. Exact row counts & primary-key ID sets
    for table_name, model, pk_col in TABLE_SPECS:
        pk_attr = getattr(model, pk_col)
        dst_ids = {int(row[0]) for row in conn.execute(select(pk_attr)).all()}
        src_ids = {int(row[pk_col]) for row in rows_by_table[table_name]}
        if dst_ids != src_ids:
            raise RuntimeError(f"Primary-key mismatch on {table_name}: src={len(src_ids)}, dst={len(dst_ids)}")
        print(f"    [OK] {table_name:<12}: {len(dst_ids)} rows, exact PK IDs matched")

    # 2. Foreign-key relationship mappings
    src_prod_fk = {(r["product_id"], r["supplier_id"]) for r in rows_by_table["products"]}
    dst_prod_fk = {(int(a), int(b)) for a, b in conn.execute(select(Product.product_id, Product.supplier_id)).all()}
    if dst_prod_fk != src_prod_fk:
        raise RuntimeError("Foreign-key mismatch: products -> suppliers")

    src_sale_fk = {(r["sale_id"], r["user_id"]) for r in rows_by_table["sales"]}
    dst_sale_fk = {(int(a), int(b)) for a, b in conn.execute(select(Sale.sale_id, Sale.user_id)).all()}
    if dst_sale_fk != src_sale_fk:
        raise RuntimeError("Foreign-key mismatch: sales -> users")

    src_item_fk = {(r["sale_item_id"], r["sale_id"], r["product_id"]) for r in rows_by_table["sale_items"]}
    dst_item_fk = {
        (int(a), int(b), int(c))
        for a, b, c in conn.execute(select(SaleItem.sale_item_id, SaleItem.sale_id, SaleItem.product_id)).all()
    }
    if dst_item_fk != src_item_fk:
        raise RuntimeError("Foreign-key mismatch: sale_items -> sales/products")
    print("    [OK] Foreign keys: products->suppliers, sales->users, sale_items->sales/products matched 100%")

    # 3. Password hashes preserved identically (never printed)
    src_pw_map = {r["user_id"]: r["password_hash"] for r in rows_by_table["users"]}
    dst_pw_map = {int(uid): pwh for uid, pwh in conn.execute(select(User.user_id, User.password_hash)).all()}
    if dst_pw_map != src_pw_map:
        raise RuntimeError("Password hash mismatch detected between source and target users table!")
    print(f"    [OK] Password hashes: {len(dst_pw_map)}/{len(src_pw_map)} matched verbatim (values redacted)")

    # 4. Exact per-row & aggregate monetary preservation
    src_prod_money = {r["product_id"]: r["unit_price"] for r in rows_by_table["products"]}
    dst_prod_money = {int(pid): _to_decimal(p) for pid, p in conn.execute(select(Product.product_id, Product.unit_price)).all()}
    if dst_prod_money != src_prod_money:
        raise RuntimeError("Per-row monetary mismatch in products.unit_price!")

    src_sale_money = {r["sale_id"]: (r["subtotal"], r["discount"], r["total_amount"]) for r in rows_by_table["sales"]}
    dst_sale_money = {
        int(sid): (_to_decimal(sub), _to_decimal(disc), _to_decimal(tot))
        for sid, sub, disc, tot in conn.execute(select(Sale.sale_id, Sale.subtotal, Sale.discount, Sale.total_amount)).all()
    }
    if dst_sale_money != src_sale_money:
        raise RuntimeError("Per-row monetary mismatch in sales (subtotal/discount/total_amount)!")

    src_item_money = {r["sale_item_id"]: (r["price"], r["item_total"]) for r in rows_by_table["sale_items"]}
    dst_item_money = {
        int(iid): (_to_decimal(pr), _to_decimal(tot))
        for iid, pr, tot in conn.execute(select(SaleItem.sale_item_id, SaleItem.price, SaleItem.item_total)).all()
    }
    if dst_item_money != src_item_money:
        raise RuntimeError("Per-row monetary mismatch in sale_items (price/item_total)!")

    checks = [
        ("products.unit_price", sum(dst_prod_money.values(), Decimal("0.00")), src_totals["products_price_sum"]),
        ("sales.subtotal", sum((v[0] for v in dst_sale_money.values()), Decimal("0.00")), src_totals["sales_subtotal_sum"]),
        ("sales.discount", sum((v[1] for v in dst_sale_money.values()), Decimal("0.00")), src_totals["sales_discount_sum"]),
        ("sales.total_amount", sum((v[2] for v in dst_sale_money.values()), Decimal("0.00")), src_totals["sales_total_amount"]),
        ("sale_items.price", sum((v[0] for v in dst_item_money.values()), Decimal("0.00")), src_totals["sale_items_price_sum"]),
        ("sale_items.item_total", sum((v[1] for v in dst_item_money.values()), Decimal("0.00")), src_totals["sale_items_total"]),
    ]
    for label, dst_sum, src_sum in checks:
        dst_q = _to_decimal(dst_sum)
        if dst_q != src_sum:
            raise RuntimeError(f"Aggregate sum mismatch for {label}: dst={dst_q}, src={src_sum}")
        print(f"    [OK] {label:<21}: Rs. {dst_q:,.2f} (exact row & sum match)")


def migrate(
    source_path: Path,
    target_url: str | None,
    dry_run: bool = False,
    allow_sqlite_target: bool = False,
    auto_yes: bool = False,
) -> int:
    print("=" * 66)
    print("  GreenLeaf Grocers — SQLite -> PostgreSQL Migration")
    print("=" * 66)
    print(f"  Source SQLite : {source_path} (read-only)")

    rows_by_table, src_totals = _read_sqlite_readonly(source_path)

    print("\n  Source Row Counts & Monetary Sums:")
    for table_name, _model, _pk in TABLE_SPECS:
        print(f"    {table_name:<12}: {len(rows_by_table[table_name])}")
    print(f"    products.unit_price SUM   : Rs. {src_totals['products_price_sum']:,.2f}")
    print(f"    sales.subtotal SUM        : Rs. {src_totals['sales_subtotal_sum']:,.2f}")
    print(f"    sales.discount SUM        : Rs. {src_totals['sales_discount_sum']:,.2f}")
    print(f"    sales.total_amount SUM    : Rs. {src_totals['sales_total_amount']:,.2f}")
    print(f"    sale_items.price SUM      : Rs. {src_totals['sale_items_price_sum']:,.2f}")
    print(f"    sale_items.item_total SUM : Rs. {src_totals['sale_items_total']:,.2f}")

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
        print("\n[DRY RUN] Completed source validation. Zero target connections and zero writes performed.")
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
        # Strict read-only inspection FIRST — zero DDL or DML executed in dry-run mode
        existing_counts = _inspect_target_readonly(engine)
        print("\n  Target Existing Table Status (read-only check):")
        for table_name, cnt in existing_counts.items():
            label = "not created yet" if cnt is None else f"{cnt} rows"
            print(f"    {table_name:<12}: {label}")

        if dry_run:
            print("\n[DRY RUN] Target connectivity verified. ZERO tables created and ZERO rows written.")
            return 0

        if any((cnt or 0) > 0 for cnt in existing_counts.values()):
            print("\n[ABORT] Target database is NOT empty. Refusing to overwrite or duplicate existing data.")
            return 2

        if not auto_yes:
            confirm = input("\nProceed with creating schema (if missing) and copying all rows? (yes/no): ").strip().lower()
            if confirm != "yes":
                print("[CANCELLED] Migration aborted by user. No data or schema was modified.")
                return 0

        # Schema creation runs ONLY after user confirmation and empty-target check
        _ensure_schema(engine)

        # Perform full migration + deep verification inside one atomic transaction
        with engine.begin() as conn:
            for table_name, model, _pk in TABLE_SPECS:
                rows = rows_by_table[table_name]
                if rows:
                    conn.execute(insert(model.__table__), rows)

            if is_pg:
                _reset_pg_sequences(conn)

            _verify_target_full(conn, rows_by_table, src_totals)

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
        help="Read-only validation of source (and target connection if provided). ZERO DDL or DML writes.",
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
