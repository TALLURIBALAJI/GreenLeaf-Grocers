"""CSV export and validated product CSV import helpers."""

import csv
import io
from decimal import Decimal

from flask import Response

from models import Product, Supplier, db
from utils.validators import validate_product_data

REQUIRED_IMPORT_COLUMNS = {"name", "category", "unit_price", "stock_qty"}


def _sanitize_csv_cell(value):
    """Mitigate CSV formula injection for text values while keeping numbers clean."""
    if isinstance(value, str) and value and value[0] in ("=", "+", "@", "\t", "\r"):
        return "'" + value
    return value


def build_csv_response(headers: list[str], rows: list[list], filename: str) -> Response:
    """Return a UTF-8 CSV download Flask Response."""
    output = io.StringIO()
    output.write("\ufeff")  # UTF-8 BOM for Excel compatibility
    writer = csv.writer(output)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([_sanitize_csv_cell(cell) for cell in row])

    data = output.getvalue()
    output.close()
    return Response(
        data,
        mimetype="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


def import_products_from_csv(file_stream) -> dict:
    """Parse, validate, and insert non-duplicate products from an uploaded CSV stream."""
    raw_bytes = file_stream.read()
    try:
        content = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            content = raw_bytes.decode("latin-1")
        except UnicodeDecodeError:
            return {
                "success": False,
                "error": "Unable to decode CSV file. Please upload a UTF-8 encoded CSV.",
                "imported": 0,
                "skipped": 0,
                "errors": [],
            }

    reader = csv.DictReader(io.StringIO(content))
    if not reader.fieldnames:
        return {
            "success": False,
            "error": "The CSV file is empty or missing a header row.",
            "imported": 0,
            "skipped": 0,
            "errors": [],
        }

    normalized_headers = {h.strip().lower() for h in reader.fieldnames if h}
    missing = REQUIRED_IMPORT_COLUMNS - normalized_headers
    if missing:
        return {
            "success": False,
            "error": f"Missing required CSV column(s): {', '.join(sorted(missing))}. "
                     "Required: name, category, unit_price, stock_qty. "
                     "Optional: reorder_level, expiry_date, supplier_id, supplier_name.",
            "imported": 0,
            "skipped": 0,
            "errors": [],
        }

    suppliers = Supplier.query.all()
    if not suppliers:
        return {
            "success": False,
            "error": "No suppliers exist in the database. Please add at least one supplier before importing.",
            "imported": 0,
            "skipped": 0,
            "errors": [],
        }

    supplier_by_id = {s.supplier_id: s for s in suppliers}
    supplier_by_name = {s.name.strip().lower(): s for s in suppliers}
    existing_names = {name.strip().lower() for (name,) in db.session.query(Product.name).all()}
    seen_in_file = set()

    imported_products = []
    row_errors = []
    skipped = 0

    for idx, raw_row in enumerate(reader, start=2):
        row = {(k.strip().lower() if k else ""): (v.strip() if isinstance(v, str) else v) for k, v in raw_row.items()}

        # Skip completely blank lines
        if not any(row.values()):
            continue

        raw_name = row.get("name", "")
        name_key = raw_name.lower()
        if name_key and (name_key in existing_names or name_key in seen_in_file):
            skipped += 1
            row_errors.append(f"Row {idx}: Skipped duplicate product '{raw_name}'.")
            continue

        # Resolve supplier by id or name
        supplier_id = row.get("supplier_id", "")
        supplier_name = row.get("supplier_name", "") or row.get("supplier", "")
        resolved_supplier_id = None
        if supplier_id:
            try:
                sid = int(supplier_id)
                if sid in supplier_by_id:
                    resolved_supplier_id = sid
                else:
                    row_errors.append(f"Row {idx}: Supplier ID {sid} not found.")
                    skipped += 1
                    continue
            except ValueError:
                row_errors.append(f"Row {idx}: Invalid supplier_id '{supplier_id}'.")
                skipped += 1
                continue
        elif supplier_name:
            sup = supplier_by_name.get(supplier_name.lower())
            if sup:
                resolved_supplier_id = sup.supplier_id
            else:
                row_errors.append(f"Row {idx}: Supplier '{supplier_name}' not found.")
                skipped += 1
                continue
        else:
            row_errors.append(f"Row {idx}: Missing supplier_id or supplier_name.")
            skipped += 1
            continue

        payload = {
            "name": raw_name,
            "category": row.get("category", ""),
            "unit_price": row.get("unit_price", ""),
            "stock_qty": row.get("stock_qty", ""),
            "reorder_level": row.get("reorder_level", "") or "10",
            "expiry_date": row.get("expiry_date", ""),
            "supplier_id": resolved_supplier_id,
        }
        cleaned, errs = validate_product_data(payload, valid_supplier_ids=set(supplier_by_id.keys()))
        if errs:
            skipped += 1
            row_errors.append(f"Row {idx}: " + "; ".join(errs))
            continue

        product = Product(
            name=cleaned["name"],
            category=cleaned["category"],
            unit_price=Decimal(str(cleaned["unit_price"])),
            stock_qty=cleaned["stock_qty"],
            reorder_level=cleaned["reorder_level"],
            expiry_date=cleaned["expiry_date"],
            supplier_id=cleaned["supplier_id"],
        )
        imported_products.append(product)
        seen_in_file.add(name_key)

    if imported_products:
        try:
            db.session.add_all(imported_products)
            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            return {
                "success": False,
                "error": f"Database error during CSV import: {exc}",
                "imported": 0,
                "skipped": skipped + len(imported_products),
                "errors": row_errors,
            }

    return {
        "success": True,
        "imported": len(imported_products),
        "skipped": skipped,
        "errors": row_errors,
    }
