"""Authentication, password hashing, and role-based access control tests."""

from models import User, db
from tests.conftest import login, logout


def test_password_hashing(app):
    with app.app_context():
        user = User.query.filter_by(username="admin").first()
        assert user.password_hash != "Admin@123"
        assert user.check_password("Admin@123") is True
        assert user.check_password("WrongPassword") is False


def test_admin_login_redirects_to_dashboard(client):
    resp = login(client, "admin", "Admin@123")
    assert resp.status_code == 302
    assert "/dashboard" in resp.headers["Location"]


def test_cashier_login_redirects_to_billing(client):
    resp = login(client, "cashier", "Cashier@123")
    assert resp.status_code == 302
    assert "/billing" in resp.headers["Location"]


def test_invalid_login_rejected(client):
    resp = login(client, "admin", "Incorrect!1")
    assert resp.status_code == 401
    assert b"Invalid username or password" in resp.data


def test_cashier_cannot_access_admin_pages_or_apis(client):
    login(client, "cashier", "Cashier@123")

    for url in ["/dashboard", "/products", "/suppliers", "/inventory", "/reports", "/users"]:
        resp = client.get(url, follow_redirects=False)
        assert resp.status_code == 302
        assert "/billing" in resp.headers["Location"]

    for api_url in ["/api/dashboard", "/api/reports"]:
        resp = client.get(api_url)
        assert resp.status_code == 403


def test_inactive_user_cannot_login(app, client):
    with app.app_context():
        u = User.query.filter_by(username="cashier2").first()
        u.is_active_account = False
        db.session.commit()

    resp = login(client, "cashier2", "Cashier@123")
    assert resp.status_code == 403
    assert b"deactivated" in resp.data


def test_logout_clears_session(client):
    login(client, "admin", "Admin@123")
    resp = logout(client)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]

    after = client.get("/dashboard", follow_redirects=False)
    assert after.status_code == 302
    assert "/login" in after.headers["Location"]
