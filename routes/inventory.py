"""Inventory alerts, restock action, and inventory CSV export routes."""

from datetime import date

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for

from models import Product, db
from services.inventory_service import get_inventory_alerts
from utils.csv_utils import build_csv_response
from utils.decorators import admin_required
from utils.validators import parse_int

inventory_bp = Blueprint("inventory", __name__)


@inventory_bp.route("/inventory")
@admin_required
def inventory_view():
    active_tab = request.args.get("tab", "low_stock").strip().lower()
    valid_tabs = {"low_stock", "out_of_stock", "near_expiry", "expired", "slow_moving", "all"}
    if active_tab not in valid_tabs:
        active_tab = "low_stock"

    warning_days = current_app.config.get("EXPIRY_WARNING_DAYS", 15)
    slow_days = current_app.config.get("SLOW_MOVING_DAYS", 30)
    data = get_inventory_alerts(warning_days=warning_days, slow_moving_days=slow_days)

    return render_template("inventory.html", data=data, active_tab=active_tab)


@inventory_bp.route("/inventory/<int:product_id>/restock", methods=["POST"])
@admin_required
def restock_product(product_id: int):
    product = db.session.get(Product, product_id)
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("inventory.inventory_view"))

    try:
        add_qty = parse_int(request.form.get("add_qty"), "Restock quantity", min_value=1)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("inventory.inventory_view", tab=request.form.get("return_tab", "low_stock")))

    product.stock_qty += add_qty
    try:
        db.session.commit()
        flash(f"Restocked '{product.name}' by +{add_qty} units (new stock: {product.stock_qty}).", "success")
    except Exception as exc:
        db.session.rollback()
        current_app.logger.exception("Error restocking product %s: %s", product_id, exc)
        flash("Could not update stock.", "danger")

    return redirect(url_for("inventory.inventory_view", tab=request.form.get("return_tab", "low_stock")))


@inventory_bp.route("/inventory/export")
@admin_required
def export_inventory():
    warning_days = current_app.config.get("EXPIRY_WARNING_DAYS", 15)
    slow_days = current_app.config.get("SLOW_MOVING_DAYS", 30)
    data = get_inventory_alerts(warning_days=warning_days, slow_moving_days=slow_days)

    headers = [
        "product_id",
        "name",
        "category",
        "supplier",
        "unit_price",
        "stock_qty",
        "reorder_level",
        "stock_value",
        "stock_status",
        "expiry_date",
        "days_to_expiry",
        "expiry_flag",
        "units_sold_30d",
    ]
    rows = []
    for item in data["all_products"]:
        if item["is_expired"]:
            exp_flag = "EXPIRED"
        elif item["is_near_expiry"]:
            exp_flag = "NEAR EXPIRY"
        else:
            exp_flag = "OK"
        rows.append(
            [
                item["product_id"],
                item["name"],
                item["category"],
                item["supplier_name"] or "",
                f"{item['unit_price']:.2f}",
                item["stock_qty"],
                item["reorder_level"],
                f"{item['stock_value']:.2f}",
                item["stock_status"],
                item["expiry_date"] or "",
                "" if item["days_to_expiry"] is None else item["days_to_expiry"],
                exp_flag,
                item["units_sold_30d"],
            ]
        )
    return build_csv_response(headers, rows, f"greenleaf_inventory_report_{date.today().isoformat()}.csv")
