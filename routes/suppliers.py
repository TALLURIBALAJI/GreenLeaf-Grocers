"""Supplier management routes."""

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for
from sqlalchemy import or_

from models import Product, Supplier, db
from utils.decorators import admin_required
from utils.validators import validate_supplier_data

suppliers_bp = Blueprint("suppliers", __name__)


@suppliers_bp.route("/suppliers")
@admin_required
def list_suppliers():
    search = request.args.get("q", "").strip()
    query = Supplier.query
    if search:
        like = f"%{search}%"
        query = query.filter(
            or_(
                Supplier.name.ilike(like),
                Supplier.phone.ilike(like),
                Supplier.email.ilike(like),
            )
        )
    suppliers = query.order_by(Supplier.name.asc()).all()
    total_products = Product.query.count()
    return render_template(
        "suppliers.html",
        suppliers=suppliers,
        search=search,
        total_products=total_products,
    )


@suppliers_bp.route("/suppliers/add", methods=["POST"])
@admin_required
def add_supplier():
    cleaned, errors = validate_supplier_data(request.form)
    if cleaned.get("name") and Supplier.query.filter(Supplier.name.ilike(cleaned["name"])).first():
        errors.append(f"Supplier '{cleaned['name']}' already exists.")
    if cleaned.get("email") and Supplier.query.filter(Supplier.email.ilike(cleaned["email"])).first():
        errors.append(f"Email '{cleaned['email']}' is already registered to another supplier.")

    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("suppliers.list_suppliers"))

    supplier = Supplier(name=cleaned["name"], phone=cleaned["phone"], email=cleaned["email"])
    try:
        db.session.add(supplier)
        db.session.commit()
        flash(f"Supplier '{supplier.name}' added successfully.", "success")
    except Exception as exc:
        db.session.rollback()
        current_app.logger.exception("Error adding supplier: %s", exc)
        flash("Could not add supplier due to a database error.", "danger")

    return redirect(url_for("suppliers.list_suppliers"))


@suppliers_bp.route("/suppliers/<int:supplier_id>/edit", methods=["POST"])
@admin_required
def edit_supplier(supplier_id: int):
    supplier = db.session.get(Supplier, supplier_id)
    if not supplier:
        flash("Supplier not found.", "danger")
        return redirect(url_for("suppliers.list_suppliers"))

    cleaned, errors = validate_supplier_data(request.form)
    if cleaned.get("name") and Supplier.query.filter(
        Supplier.name.ilike(cleaned["name"]), Supplier.supplier_id != supplier_id
    ).first():
        errors.append(f"Another supplier named '{cleaned['name']}' already exists.")
    if cleaned.get("email") and Supplier.query.filter(
        Supplier.email.ilike(cleaned["email"]), Supplier.supplier_id != supplier_id
    ).first():
        errors.append(f"Email '{cleaned['email']}' is already used by another supplier.")

    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("suppliers.list_suppliers"))

    supplier.name = cleaned["name"]
    supplier.phone = cleaned["phone"]
    supplier.email = cleaned["email"]
    try:
        db.session.commit()
        flash(f"Supplier '{supplier.name}' updated successfully.", "success")
    except Exception as exc:
        db.session.rollback()
        current_app.logger.exception("Error updating supplier %s: %s", supplier_id, exc)
        flash("Could not update supplier.", "danger")

    return redirect(url_for("suppliers.list_suppliers"))


@suppliers_bp.route("/suppliers/<int:supplier_id>/delete", methods=["POST"])
@admin_required
def delete_supplier(supplier_id: int):
    supplier = db.session.get(Supplier, supplier_id)
    if not supplier:
        flash("Supplier not found.", "danger")
        return redirect(url_for("suppliers.list_suppliers"))

    if supplier.products:
        flash(
            f"Cannot delete '{supplier.name}' because {len(supplier.products)} product(s) are linked to it. "
            "Reassign or remove those products first.",
            "warning",
        )
        return redirect(url_for("suppliers.list_suppliers"))

    name = supplier.name
    try:
        db.session.delete(supplier)
        db.session.commit()
        flash(f"Supplier '{name}' deleted successfully.", "success")
    except Exception as exc:
        db.session.rollback()
        current_app.logger.exception("Error deleting supplier %s: %s", supplier_id, exc)
        flash("Could not delete supplier.", "danger")

    return redirect(url_for("suppliers.list_suppliers"))


@suppliers_bp.route("/api/suppliers/<int:supplier_id>/products")
@admin_required
def supplier_products(supplier_id: int):
    supplier = db.session.get(Supplier, supplier_id)
    if not supplier:
        return jsonify({"success": False, "error": "Supplier not found."}), 404
    products = (
        Product.query.filter_by(supplier_id=supplier_id)
        .order_by(Product.name.asc())
        .all()
    )
    return jsonify(
        {
            "success": True,
            "supplier": supplier.to_dict(),
            "products": [p.to_dict() for p in products],
        }
    )
