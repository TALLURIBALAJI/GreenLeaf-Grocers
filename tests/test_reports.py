"""Inventory alert logic, Pandas analytics, dashboard API, and CSV export tests."""

from models import Product
from services.analytics_service import get_dashboard_data, get_reports_data
from services.inventory_service import get_inventory_alerts
from tests.conftest import login


def test_inventory_alerts_classify_all_states(app):
    with app.app_context():
        alerts = get_inventory_alerts(warning_days=15, slow_moving_days=30)
        low_names = {p["name"] for p in alerts["low_stock"]}
        oos_names = {p["name"] for p in alerts["out_of_stock"]}
        near_names = {p["name"] for p in alerts["near_expiry"]}
        exp_names = {p["name"] for p in alerts["expired"]}

        assert "Fresh Milk 1L" in low_names
        assert "Whole Wheat Bread" in low_names
        assert "Whole Wheat Bread" in oos_names
        assert "Fresh Milk 1L" in near_names
        assert "Expired Cheese Pack" in exp_names


def test_dashboard_and_reports_reflect_real_sales(app, client):
    login(client, "admin", "Admin@123")

    with app.app_context():
        apple_id = Product.query.filter_by(name="Red Apples 1kg").first().product_id

    # Create a real sale of 4 apples @ 150 = 600, discount 50 -> 550
    checkout = client.post(
        "/api/billing/checkout",
        json={
            "items": [{"product_id": apple_id, "quantity": 4}],
            "discount": 50,
            "discount_type": "amount",
        },
    )
    assert checkout.status_code == 201

    with app.app_context():
        dash = get_dashboard_data(period="today")
        assert dash["kpis"]["total_sales"] == 1
        assert dash["kpis"]["total_revenue"] == 550.0
        assert dash["kpis"]["avg_bill_value"] == 550.0
        assert "data" in dash["charts"]["daily_revenue"]

        report = get_reports_data(period="today", view_mode="revenue")
        assert report["kpis"]["total_revenue"] == 550.0
        assert report["kpis"]["top_category_name"] == "Fruits"
        assert report["kpis"]["top_category_share"] == 100.0
        assert report["kpis"]["stock_turnover"] > 0


def test_report_csv_exports_succeed(client):
    login(client, "admin", "Admin@123")
    for endpoint in [
        "/reports/export/daily",
        "/reports/export/monthly",
        "/sales/export",
        "/inventory/export",
    ]:
        resp = client.get(endpoint)
        assert resp.status_code == 200
        assert "text/csv" in resp.content_type
