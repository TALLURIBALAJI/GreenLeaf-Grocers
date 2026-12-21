"""Point of Sale (POS) billing, invoice rendering, PDF download, and sales history routes."""

from datetime import date

from flask import Blueprint, abort, current_app, jsonify, render_template, request, send_file
from flask_login import current_user, login_required
from sqlalchemy import or_

from models import PRODUCT_CATEGORIES, Product, Sale, db
from services.billing_service import BillingError, process_sale
from services.pdf_service import generate_invoice_pdf
from utils.csv_utils import build_csv_response
from utils.decorators import admin_required

billing_bp = Blueprint("billing", __name__)


@billing_bp.route("/billing")
@login_required
def pos_view():
    products = Product.query.order_by(Product.name.asc()).all()
    warning_days = current_app.config.get("EXPIRY_WARNING_DAYS", 15)
    serialized = [p.to_dict(warning_days=warning_days) for p in products]
    return render_template(
        "billing.html",
        products=serialized,
        categories=PRODUCT_CATEGORIES,
    )


@billing_bp.route("/api/billing/products")
@login_required
def search_products_api():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()

    query = Product.query
    if q:
        like = f"%{q}%"
        if q.isdigit():
            query = query.filter(or_(Product.product_id == int(q), Product.name.ilike(like)))
        else:
            query = query.filter(or_(Product.name.ilike(like), Product.category.ilike(like)))
    if category and category in PRODUCT_CATEGORIES:
        query = query.filter(Product.category == category)

    products = query.order_by(Product.name.asc()).limit(100).all()
    warning_days = current_app.config.get("EXPIRY_WARNING_DAYS", 15)
    return jsonify({"success": True, "products": [p.to_dict(warning_days=warning_days) for p in products]})


@billing_bp.route("/api/billing/checkout", methods=["POST"])
@login_required
def checkout():
    payload = request.get_json(silent=True)
    if not payload:
        return jsonify({"success": False, "error": "Invalid JSON checkout payload."}), 400

    items = payload.get("items", [])
    discount_value = payload.get("discount", 0)
    discount_type = payload.get("discount_type", "amount")

    try:
        sale = process_sale(
            user_id=current_user.user_id,
            cart_items=items,
            discount_value=discount_value,
            discount_type=discount_type,
        )
    except BillingError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    except Exception as exc:
        current_app.logger.exception("Unexpected error during checkout: %s", exc)
        return jsonify({"success": False, "error": "Transaction failed and was rolled back. Please try again."}), 500

    return (
        jsonify(
            {
                "success": True,
                "message": f"Invoice {sale.invoice_number} created successfully.",
                "sale": sale.to_dict(),
                "invoice_url": f"/billing/invoice/{sale.sale_id}",
                "pdf_url": f"/billing/invoice/{sale.sale_id}/pdf",
            }
        ),
        201,
    )


def _authorize_sale_view(sale: Sale) -> None:
    if not current_user.is_admin and sale.user_id != current_user.user_id:
        abort(403)


@billing_bp.route("/billing/invoice/<int:sale_id>")
@login_required
def view_invoice(sale_id: int):
    sale = db.session.get(Sale, sale_id)
    if not sale:
        abort(404)
    _authorize_sale_view(sale)
    return render_template("invoice.html", sale=sale)


@billing_bp.route("/billing/invoice/<int:sale_id>/pdf")
@login_required
def download_invoice_pdf(sale_id: int):
    sale = db.session.get(Sale, sale_id)
    if not sale:
        abort(404)
    _authorize_sale_view(sale)
    pdf_buffer = generate_invoice_pdf(sale, current_app.config)
    return send_file(
        pdf_buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"{sale.invoice_number}.pdf",
    )


@billing_bp.route("/sales")
@login_required
def sales_history():
    search = request.args.get("q", "").strip()
    start_str = request.args.get("start_date", "").strip()
    end_str = request.args.get("end_date", "").strip()
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = 15

    query = Sale.query
    if not current_user.is_admin:
        query = query.filter(Sale.user_id == current_user.user_id)

    if search:
        query = query.filter(Sale.invoice_number.ilike(f"%{search}%"))

    if start_str:
        try:
            query = query.filter(Sale.sale_date >= date.fromisoformat(start_str))
        except ValueError:
            pass
    if end_str:
        try:
            query = query.filter(Sale.sale_date <= date.fromisoformat(end_str))
        except ValueError:
            pass

    pagination = query.order_by(Sale.sale_date.desc(), Sale.sale_time.desc(), Sale.sale_id.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    total_shown_revenue = sum(float(s.total_amount) for s in pagination.items)

    return render_template(
        "sales_history.html",
        sales=pagination.items,
        pagination=pagination,
        filters={"q": search, "start_date": start_str, "end_date": end_str},
        total_shown_revenue=total_shown_revenue,
    )


@billing_bp.route("/sales/export")
@admin_required
def export_sales():
    start_str = request.args.get("start_date", "").strip()
    end_str = request.args.get("end_date", "").strip()
    query = Sale.query
    if start_str:
        try:
            query = query.filter(Sale.sale_date >= date.fromisoformat(start_str))
        except ValueError:
            pass
    if end_str:
        try:
            query = query.filter(Sale.sale_date <= date.fromisoformat(end_str))
        except ValueError:
            pass

    sales = query.order_by(Sale.sale_date.desc(), Sale.sale_time.desc()).all()
    headers = ["sale_id", "invoice_number", "sale_date", "sale_time", "cashier", "items_count", "subtotal", "discount", "total_amount"]
    rows = [
        [
            s.sale_id,
            s.invoice_number,
            s.sale_date.isoformat(),
            s.sale_time.strftime("%H:%M:%S"),
            s.cashier.display_name if s.cashier else "",
            s.item_count,
            f"{s.subtotal:.2f}",
            f"{s.discount:.2f}",
            f"{s.total_amount:.2f}",
        ]
        for s in sales
    ]
    return build_csv_response(headers, rows, f"greenleaf_sales_{date.today().isoformat()}.csv")
