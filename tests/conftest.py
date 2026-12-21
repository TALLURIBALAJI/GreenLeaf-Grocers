"""Shared pytest fixtures using an isolated temporary in-memory SQLite database."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app import create_app
from models import Product, Supplier, User, db


@pytest.fixture()
def app():
    """Create a fresh Flask app backed by an isolated in-memory test database."""
    test_app = create_app("testing")
    with test_app.app_context():
        db.drop_all()
        db.create_all()

        # Seed baseline users
        admin = User(username="admin", full_name="Test Admin", role="admin", is_active_account=True)
        admin.set_password("Admin@123")
        cashier = User(username="cashier", full_name="Test Cashier", role="cashier", is_active_account=True)
        cashier.set_password("Cashier@123")
        cashier2 = User(username="cashier2", full_name="Second Cashier", role="cashier", is_active_account=True)
        cashier2.set_password("Cashier@123")
        db.session.add_all([admin, cashier, cashier2])

        # Seed baseline supplier
        sup = Supplier(name="Fresh Valley Farms", phone="+91 98450 11223", email="orders@freshvalley.test")
        db.session.add(sup)
        db.session.flush()

        # Seed baseline products covering healthy, low-stock, OOS, near-expiry, expired
        today = date.today()
        products = [
            Product(
                name="Red Apples 1kg",
                category="Fruits",
                unit_price=Decimal("150.00"),
                stock_qty=30,
                reorder_level=10,
                expiry_date=today + timedelta(days=30),
                supplier_id=sup.supplier_id,
            ),
            Product(
                name="Fresh Milk 1L",
                category="Dairy",
                unit_price=Decimal("60.00"),
                stock_qty=5,
                reorder_level=10,
                expiry_date=today + timedelta(days=4),
                supplier_id=sup.supplier_id,
            ),
            Product(
                name="Whole Wheat Bread",
                category="Bakery",
                unit_price=Decimal("50.00"),
                stock_qty=0,
                reorder_level=8,
                expiry_date=today + timedelta(days=5),
                supplier_id=sup.supplier_id,
            ),
            Product(
                name="Expired Cheese Pack",
                category="Dairy",
                unit_price=Decimal("180.00"),
                stock_qty=12,
                reorder_level=5,
                expiry_date=today - timedelta(days=3),
                supplier_id=sup.supplier_id,
            ),
        ]
        db.session.add_all(products)
        db.session.commit()

        yield test_app

        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def login(client, username: str, password: str):
    return client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=False,
    )


def logout(client):
    return client.post("/logout", follow_redirects=False)
