"""POS billing calculation, stock deduction, validation, rollback, and PDF tests."""

from decimal import Decimal

import pytest

from models import Product, Sale, SaleItem, User, db
from services.billing_service import BillingError, calculate_totals
from tests.conftest import login, logout


def test_billing_calculation_decimal_precision():
    sub, disc, total = calculate_totals(
        [(Decimal("150.00"), 2), (Decimal("45.50"), 3)],
        discount_value=Decimal("10.00"),
        discount_type="percent",
    )
    assert sub == Decimal("436.50")
    assert disc == Decimal("43.65")
    assert total == Decimal("392.85")


def test_billing_rejects_invalid_discount():
    with pytest.raises(BillingError):
        calculate_totals([(Decimal("100.00"), 1)], discount_value=Decimal("-5"), discount_type="amount")
    with pytest.raises(BillingError):
        calculate_totals([(Decimal("100.00"), 1)], discount_value=Decimal("150"), discount_type="amount")
    with pytest.raises(BillingError):
        calculate_totals([(Decimal("100.00"), 1)], discount_value=Decimal("120"), discount_type="percent")


def test_checkout_persists_sale_and_deducts_stock(app, client):
    login(client, "cashier", "Cashier@123")
    with app.app_context():
        apples = Product.query.filter_by(name="Red Apples 1kg").first()
        milk = Product.query.filter_by(name="Fresh Milk 1L").first()
        apple_id, milk_id = apples.product_id, milk.product_id
        orig_apple_stock, orig_milk_stock = apples.stock_qty, milk.stock_qty

    resp = client.post(
        "/api/billing/checkout",
        json={
            "items": [
                {"product_id": apple_id, "quantity": 3},
                {"product_id": milk_id, "quantity": 2},
            ],
            "discount": 20,
            "discount_type": "amount",
        },
    )
    assert resp.status_code == 201
    data = resp.get_json()
    assert data["success"] is True
    assert data["sale"]["subtotal"] == 570.0  # (3*150)+(2*60)
    assert data["sale"]["discount"] == 20.0
    assert data["sale"]["total_amount"] == 550.0
    assert data["sale"]["invoice_number"].startswith("GL-")

    # Verify DB persistence & exact stock deduction
    with app.app_context():
        sale = Sale.query.filter_by(invoice_number=data["sale"]["invoice_number"]).first()
        assert sale is not None
        assert SaleItem.query.filter_by(sale_id=sale.sale_id).count() == 2
        assert db.session.get(Product, apple_id).stock_qty == orig_apple_stock - 3
        assert db.session.get(Product, milk_id).stock_qty == orig_milk_stock - 2

    # Verify PDF invoice generation works and returns a valid PDF document
    pdf_resp = client.get(data["pdf_url"])
    assert pdf_resp.status_code == 200
    assert pdf_resp.content_type == "application/pdf"
    assert pdf_resp.data.startswith(b"%PDF-")


def test_checkout_rejects_insufficient_stock_and_rolls_back(app, client):
    login(client, "cashier", "Cashier@123")
    with app.app_context():
        apples = Product.query.filter_by(name="Red Apples 1kg").first()
        milk = Product.query.filter_by(name="Fresh Milk 1L").first()
        apple_id, milk_id = apples.product_id, milk.product_id
        orig_apple_stock = apples.stock_qty

    resp = client.post(
        "/api/billing/checkout",
        json={
            "items": [
                {"product_id": apple_id, "quantity": 2},
                {"product_id": milk_id, "quantity": 999},  # Exceeds stock (5)
            ],
            "discount": 0,
            "discount_type": "amount",
        },
    )
    assert resp.status_code == 400
    assert "Insufficient stock" in resp.get_json()["error"]

    with app.app_context():
        # Ensure first valid item was NOT deducted (transaction rolled back!)
        assert db.session.get(Product, apple_id).stock_qty == orig_apple_stock
        assert Sale.query.count() == 0


def test_checkout_rejects_negative_and_zero_quantities(app, client):
    login(client, "cashier", "Cashier@123")
    with app.app_context():
        apple_id = Product.query.filter_by(name="Red Apples 1kg").first().product_id

    for bad_qty in (0, -3):
        resp = client.post(
            "/api/billing/checkout",
            json={"items": [{"product_id": apple_id, "quantity": bad_qty}]},
        )
        assert resp.status_code == 400
        assert "greater than zero" in resp.get_json()["error"]


def test_checkout_blocks_expired_product(app, client):
    login(client, "cashier", "Cashier@123")
    with app.app_context():
        expired_id = Product.query.filter_by(name="Expired Cheese Pack").first().product_id

    resp = client.post(
        "/api/billing/checkout",
        json={"items": [{"product_id": expired_id, "quantity": 1}]},
    )
    assert resp.status_code == 400
    assert "expired" in resp.get_json()["error"].lower()


def test_cashier_cannot_view_other_cashier_invoice(app, client):
    login(client, "cashier", "Cashier@123")
    with app.app_context():
        apple_id = Product.query.filter_by(name="Red Apples 1kg").first().product_id

    checkout = client.post(
        "/api/billing/checkout",
        json={"items": [{"product_id": apple_id, "quantity": 1}]},
    )
    sale_id = checkout.get_json()["sale"]["sale_id"]
    logout(client)

    login(client, "cashier2", "Cashier@123")
    resp = client.get(f"/billing/invoice/{sale_id}")
    assert resp.status_code == 403
