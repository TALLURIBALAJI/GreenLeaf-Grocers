"""Product CRUD, input validation, and CSV import/export tests."""

import io
from decimal import Decimal

from models import Product, Supplier, db
from tests.conftest import login


def test_product_create_edit_delete_flow(app, client):
    login(client, "admin", "Admin@123")

    with app.app_context():
        sup_id = Supplier.query.first().supplier_id

    # Create
    resp = client.post(
        "/products/add",
        data={
            "name": "Organic Green Tea 100g",
            "category": "Beverages",
            "unit_price": "220.50",
            "stock_qty": "25",
            "reorder_level": "8",
            "expiry_date": "2027-06-30",
            "supplier_id": str(sup_id),
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    with app.app_context():
        prod = Product.query.filter_by(name="Organic Green Tea 100g").first()
        assert prod is not None
        assert prod.unit_price == Decimal("220.50")
        assert prod.stock_qty == 25
        pid = prod.product_id

    # Edit
    resp = client.post(
        f"/products/{pid}/edit",
        data={
            "name": "Organic Green Tea Premium 100g",
            "category": "Beverages",
            "unit_price": "249.00",
            "stock_qty": "40",
            "reorder_level": "10",
            "expiry_date": "2027-08-31",
            "supplier_id": str(sup_id),
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    with app.app_context():
        updated = db.session.get(Product, pid)
        assert updated.name == "Organic Green Tea Premium 100g"
        assert updated.stock_qty == 40
        assert updated.unit_price == Decimal("249.00")

    # Delete
    resp = client.post(f"/products/{pid}/delete", follow_redirects=True)
    assert resp.status_code == 200
    with app.app_context():
        assert db.session.get(Product, pid) is None


def test_product_negative_price_and_quantity_rejected(app, client):
    login(client, "admin", "Admin@123")
    with app.app_context():
        sup_id = Supplier.query.first().supplier_id
        before_count = Product.query.count()

    client.post(
        "/products/add",
        data={
            "name": "Invalid Price Item",
            "category": "Fruits",
            "unit_price": "-10.00",
            "stock_qty": "-5",
            "reorder_level": "5",
            "supplier_id": str(sup_id),
        },
        follow_redirects=True,
    )
    with app.app_context():
        assert Product.query.count() == before_count
        assert Product.query.filter_by(name="Invalid Price Item").first() is None


def test_product_csv_import_validates_and_skips_duplicates(app, client):
    login(client, "admin", "Admin@123")
    csv_content = (
        "name,category,unit_price,stock_qty,reorder_level,expiry_date,supplier_name\n"
        "Red Apples 1kg,Fruits,150.00,10,5,2027-01-01,Fresh Valley Farms\n"  # Duplicate in DB
        "Basmati Rice 2kg,Grains,260.00,20,6,2027-12-01,Fresh Valley Farms\n"  # Valid
        "Bad Negative Item,Grains,-50,10,5,2027-12-01,Fresh Valley Farms\n"  # Invalid negative price
    )
    resp = client.post(
        "/products/import",
        data={"csv_file": (io.BytesIO(csv_content.encode("utf-8")), "import.csv")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200
    with app.app_context():
        assert Product.query.filter_by(name="Basmati Rice 2kg").first() is not None
        assert Product.query.filter_by(name="Bad Negative Item").first() is None


def test_product_csv_export(client):
    login(client, "admin", "Admin@123")
    resp = client.get("/products/export")
    assert resp.status_code == 200
    assert "text/csv" in resp.content_type
    assert b"Red Apples 1kg" in resp.data
