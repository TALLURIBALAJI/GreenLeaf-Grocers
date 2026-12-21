"""Product management CRUD, search, filtering, pagination, and CSV import/export routes."""

from datetime import date
from decimal import Decimal

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from sqlalchemy import or_

from models import PRODUCT_CATEGORIES, Product, Supplier, db
from utils.csv_utils import build_csv_response, import_products_from_csv
from utils.decorators import admin_required
from utils.validators import allowed_csv_file, validate_product_data

products_bp = Blueprint("products", __name__)


@products_bp.route("/products")
@admin_required
def list_products():
    search = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    stock_filter = request.args.get("stock_status", "").strip()
    sort_by = request.args.get("sort", "name_asc").strip()
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = current_app.config.get("DEFAULT_PAGE_SIZE", 12)

    query = Product.query.join(Supplier, Product.supplier_id == Supplier.supplier_id)

    if search:
        like = f"%{search}%"
        if search.isdigit():
            query = query.filter(
                or_(
                    Product.product_id == int(search),
                    Product.name.ilike(like),
                    Product.category.ilike(like),
                    Supplier.name.ilike(like),
                )
            )
        else:
            query = query.filter(
                or_(
                    Product.name.ilike(like),
                    Product.category.ilike(like),
                    Supplier.name.ilike(like),
                )
            )

    if category and category in PRODUCT_CATEGORIES:
        query = query.filter(Product.category == category)

    if stock_filter == "in_stock":
        query = query.filter(Product.stock_qty > Product.reorder_level)
    elif stock_filter == "low_stock":
        query = query.filter(Product.stock_qty > 0, Product.stock_qty <= Product.reorder_level)
    elif stock_filter == "out_of_stock":
        query = query.filter(Product.stock_qty == 0)
    elif stock_filter == "near_expiry":
        from datetime import timedelta
        today = date.today()
        limit = today + timedelta(days=current_app.config.get("EXPIRY_WARNING_DAYS", 15))
        query = query.filter(Product.expiry_date.isnot(None), Product.expiry_date >= today, Product.expiry_date <= limit)
    elif stock_filter == "expired":
        query = query.filter(Product.expiry_date.isnot(None), Product.expiry_date < date.today())

    sort_map = {
        "name_asc": Product.name.asc(),
        "name_desc": Product.name.desc(),
        "price_asc": Product.unit_price.asc(),
        "price_desc": Product.unit_price.desc(),
        "stock_asc": Product.stock_qty.asc(),
        "stock_desc": Product.stock_qty.desc(),
        "expiry_asc": Product.expiry_date.asc(),
        "newest": Product.product_id.desc(),
    }
    query = query.order_by(sort_map.get(sort_by, Product.name.asc()))

    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    suppliers = Supplier.query.order_by(Supplier.name.asc()).all()

    total_products = Product.query.count()
    low_count = Product.query.filter(Product.stock_qty > 0, Product.stock_qty <= Product.reorder_level).count()
    oos_count = Product.query.filter(Product.stock_qty == 0).count()

    return render_template(
        "products.html",
        products=pagination.items,
        pagination=pagination,
        suppliers=suppliers,
        categories=PRODUCT_CATEGORIES,
        filters={
            "q": search,
            "category": category,
            "stock_status": stock_filter,
            "sort": sort_by,
        },
        counts={
            "total": total_products,
            "low_stock": low_count,
            "out_of_stock": oos_count,
        },
    )


@products_bp.route("/products/add", methods=["POST"])
@admin_required
def add_product():
    valid_supplier_ids = {s.supplier_id for s in Supplier.query.with_entities(Supplier.supplier_id).all()}
    cleaned, errors = validate_product_data(request.form, valid_supplier_ids=valid_supplier_ids)

    if cleaned.get("name"):
        existing = Product.query.filter(Product.name.ilike(cleaned["name"])).first()
        if existing:
            errors.append(f"A product named '{cleaned['name']}' already exists.")

    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("products.list_products"))

    product = Product(
        name=cleaned["name"],
        category=cleaned["category"],
        unit_price=Decimal(str(cleaned["unit_price"])),
        stock_qty=cleaned["stock_qty"],
        reorder_level=cleaned["reorder_level"],
        expiry_date=cleaned["expiry_date"],
        supplier_id=cleaned["supplier_id"],
    )
    try:
        db.session.add(product)
        db.session.commit()
        flash(f"Product '{product.name}' added successfully.", "success")
    except Exception as exc:
        db.session.rollback()
        current_app.logger.exception("Error adding product: %s", exc)
        flash("Could not add product due to a database error.", "danger")

    return redirect(url_for("products.list_products"))


@products_bp.route("/products/<int:product_id>/edit", methods=["POST"])
@admin_required
def edit_product(product_id: int):
    product = db.session.get(Product, product_id)
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("products.list_products"))

    valid_supplier_ids = {s.supplier_id for s in Supplier.query.with_entities(Supplier.supplier_id).all()}
    cleaned, errors = validate_product_data(request.form, valid_supplier_ids=valid_supplier_ids)

    if cleaned.get("name"):
        dup = Product.query.filter(
            Product.name.ilike(cleaned["name"]),
            Product.product_id != product_id,
        ).first()
        if dup:
            errors.append(f"Another product named '{cleaned['name']}' already exists.")

    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("products.list_products"))

    product.name = cleaned["name"]
    product.category = cleaned["category"]
    product.unit_price = Decimal(str(cleaned["unit_price"]))
    product.stock_qty = cleaned["stock_qty"]
    product.reorder_level = cleaned["reorder_level"]
    product.expiry_date = cleaned["expiry_date"]
    product.supplier_id = cleaned["supplier_id"]

    try:
        db.session.commit()
        flash(f"Product '{product.name}' updated successfully.", "success")
    except Exception as exc:
        db.session.rollback()
        current_app.logger.exception("Error updating product %s: %s", product_id, exc)
        flash("Could not update product due to a database error.", "danger")

    return redirect(url_for("products.list_products"))


@products_bp.route("/products/<int:product_id>/delete", methods=["POST"])
@admin_required
def delete_product(product_id: int):
    product = db.session.get(Product, product_id)
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("products.list_products"))

    if product.sale_items.count() > 0:
        flash(
            f"Cannot delete '{product.name}' because it appears in historical sales records. "
            "You can set its stock to 0 instead.",
            "warning",
        )
        return redirect(url_for("products.list_products"))

    name = product.name
    try:
        db.session.delete(product)
        db.session.commit()
        flash(f"Product '{name}' deleted successfully.", "success")
    except Exception as exc:
        db.session.rollback()
        current_app.logger.exception("Error deleting product %s: %s", product_id, exc)
        flash("Could not delete product due to existing references.", "danger")

    return redirect(url_for("products.list_products"))


@products_bp.route("/products/import", methods=["POST"])
@admin_required
def import_products():
    upload = request.files.get("csv_file")
    if not upload or not upload.filename:
        flash("Please select a CSV file to upload.", "warning")
        return redirect(url_for("products.list_products"))

    if not allowed_csv_file(upload.filename):
        flash("Invalid file type. Only .csv files are permitted.", "danger")
        return redirect(url_for("products.list_products"))

    result = import_products_from_csv(upload.stream)
    if not result["success"]:
        flash(result["error"], "danger")
        return redirect(url_for("products.list_products"))

    if result["imported"] > 0:
        flash(
            f"Imported {result['imported']} product(s) successfully."
            + (f" Skipped {result['skipped']} row(s)." if result["skipped"] else ""),
            "success",
        )
    else:
        flash(f"No new products were imported. Skipped {result['skipped']} row(s).", "warning")

    if result["errors"]:
        preview = " | ".join(result["errors"][:5])
        extra = f" (+{len(result['errors']) - 5} more)" if len(result["errors"]) > 5 else ""
        flash(f"Import notes: {preview}{extra}", "info")

    return redirect(url_for("products.list_products"))


@products_bp.route("/products/export")
@admin_required
def export_products():
    products = Product.query.order_by(Product.product_id.asc()).all()
    headers = [
        "product_id",
        "name",
        "category",
        "unit_price",
        "stock_qty",
        "reorder_level",
        "expiry_date",
        "supplier_id",
        "supplier_name",
        "stock_status",
    ]
    rows = [
        [
            p.product_id,
            p.name,
            p.category,
            f"{p.unit_price:.2f}",
            p.stock_qty,
            p.reorder_level,
            p.expiry_date.isoformat() if p.expiry_date else "",
            p.supplier_id,
            p.supplier.name if p.supplier else "",
            p.stock_status,
        ]
        for p in products
    ]
    return build_csv_response(headers, rows, f"greenleaf_products_{date.today().isoformat()}.csv")


@products_bp.route("/products/template-csv")
@admin_required
def download_template_csv():
    first_supplier = Supplier.query.order_by(Supplier.supplier_id.asc()).first()
    sup_name = first_supplier.name if first_supplier else "Fresh Valley Farms"
    headers = ["name", "category", "unit_price", "stock_qty", "reorder_level", "expiry_date", "supplier_name"]
    sample_rows = [
        ["Organic Baby Spinach 250g", "Vegetables", "65.00", "40", "10", "2027-01-15", sup_name],
        ["Cold Pressed Orange Juice 1L", "Beverages", "145.00", "25", "8", "2027-02-20", sup_name],
    ]
    return build_csv_response(headers, sample_rows, "greenleaf_product_import_template.csv")
