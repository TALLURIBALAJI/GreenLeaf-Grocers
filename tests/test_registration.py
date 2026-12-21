"""Tests for public demo credentials display, registration requests, and admin approval workflow."""

from models import RegistrationRequest, User, db
from tests.conftest import login, logout


def test_login_page_shows_admin_demo_credentials_and_signup_link(client):
    resp = client.get("/login")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Admin Demo Credentials" in html
    assert "Public Demo" in html
    assert "Use these demo credentials to explore the application." in html
    assert 'data-copy="admin"' in html
    assert 'data-copy="Admin@123"' in html
    assert "/register" in html
    assert 'id="togglePwdBtn"' in html


def test_register_creates_pending_cashier_even_if_admin_role_posted(app, client):
    resp = client.post(
        "/register",
        data={
            "full_name": "Priya Nair",
            "username": "priya.nair",
            "email": "priya@example.com",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "role": "admin",  # Attempted privilege escalation must be ignored!
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]

    with app.app_context():
        assert User.query.filter_by(username="priya.nair").first() is None
        req = RegistrationRequest.query.filter_by(username="priya.nair").first()
        assert req is not None
        assert req.status == "pending"
        assert req.requested_role == "cashier"
        assert req.password_hash != "Password@123"
        assert req.check_password("Password@123") is True


def test_register_validation_rejects_bad_inputs_and_duplicates(app, client):
    # Mismatched password
    r1 = client.post(
        "/register",
        data={
            "full_name": "Test One",
            "username": "testone",
            "email": "one@example.com",
            "password": "Password@123",
            "confirm_password": "Different@123",
        },
    )
    assert r1.status_code == 400
    assert b"do not match" in r1.data

    # Existing user username
    r2 = client.post(
        "/register",
        data={
            "full_name": "Fake Admin",
            "username": "admin",
            "email": "fake@example.com",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
    )
    assert r2.status_code == 400
    assert b"already registered" in r2.data

    # Invalid email
    r3 = client.post(
        "/register",
        data={
            "full_name": "Bad Email",
            "username": "bademail",
            "email": "not-an-email",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
    )
    assert r3.status_code == 400
    assert b"valid email" in r3.data


def test_pending_user_cannot_login(app, client):
    client.post(
        "/register",
        data={
            "full_name": "Pending User",
            "username": "pending.user",
            "email": "pending@example.com",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
    )
    resp = login(client, "pending.user", "Password@123")
    assert resp.status_code == 403
    assert b"pending administrator approval" in resp.data


def test_only_admin_can_approve_or_reject_registration(app, client):
    client.post(
        "/register",
        data={
            "full_name": "Awaiting Staff",
            "username": "awaiting.staff",
            "email": "await@example.com",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
    )
    with app.app_context():
        rid = RegistrationRequest.query.filter_by(username="awaiting.staff").first().request_id

    # Anonymous blocked
    r_anon = client.post(f"/users/requests/{rid}/approve", follow_redirects=False)
    assert r_anon.status_code == 302
    assert "/login" in r_anon.headers["Location"]

    # Cashier blocked
    login(client, "cashier", "Cashier@123")
    r_cash_app = client.post(f"/users/requests/{rid}/approve", follow_redirects=False)
    r_cash_rej = client.post(f"/users/requests/{rid}/reject", follow_redirects=False)
    assert r_cash_app.status_code == 302 and "/billing" in r_cash_app.headers["Location"]
    assert r_cash_rej.status_code == 302 and "/billing" in r_cash_rej.headers["Location"]

    with app.app_context():
        assert db.session.get(RegistrationRequest, rid).status == "pending"
        assert User.query.filter_by(username="awaiting.staff").first() is None


def test_admin_approve_creates_cashier_with_restricted_access(app, client):
    client.post(
        "/register",
        data={
            "full_name": "Kavya Rao",
            "username": "kavya.rao",
            "email": "kavya@example.com",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
    )
    with app.app_context():
        req = RegistrationRequest.query.filter_by(username="kavya.rao").first()
        rid, orig_hash = req.request_id, req.password_hash

    login(client, "admin", "Admin@123")
    # Admin sees pending request on /users
    users_page = client.get("/users")
    assert users_page.status_code == 200
    assert b"Pending Registration Requests" in users_page.data
    assert b"kavya.rao" in users_page.data

    # Approve
    r_app = client.post(f"/users/requests/{rid}/approve", follow_redirects=True)
    assert r_app.status_code == 200
    with app.app_context():
        u = User.query.filter_by(username="kavya.rao").first()
        assert u is not None
        assert u.role == "cashier"
        assert u.is_active_account is True
        assert u.password_hash == orig_hash
        assert db.session.get(RegistrationRequest, rid).status == "approved"

    logout(client)
    # Approved user logs in -> lands on /billing, blocked from /dashboard and /users
    r_login = login(client, "kavya.rao", "Password@123")
    assert r_login.status_code == 302 and "/billing" in r_login.headers["Location"]
    assert client.get("/dashboard", follow_redirects=False).status_code == 302
    assert client.get("/users", follow_redirects=False).status_code == 302


def test_admin_reject_prevents_account_creation_and_login(app, client):
    client.post(
        "/register",
        data={
            "full_name": "Rejected Person",
            "username": "rejected.user",
            "email": "rejected@example.com",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
    )
    with app.app_context():
        rid = RegistrationRequest.query.filter_by(username="rejected.user").first().request_id

    login(client, "admin", "Admin@123")
    r_rej = client.post(f"/users/requests/{rid}/reject", follow_redirects=True)
    assert r_rej.status_code == 200

    with app.app_context():
        assert db.session.get(RegistrationRequest, rid).status == "rejected"
        assert User.query.filter_by(username="rejected.user").first() is None

    logout(client)
    r_try = login(client, "rejected.user", "Password@123")
    assert r_try.status_code == 403
    assert b"rejected" in r_try.data
