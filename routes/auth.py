"""Authentication routes (login/logout)."""

from urllib.parse import urlparse

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from models import User

auth_bp = Blueprint("auth", __name__)


def _is_safe_next_url(target: str | None) -> bool:
    if not target:
        return False
    parsed = urlparse(target)
    return parsed.scheme == "" and parsed.netloc == "" and target.startswith("/")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index" if current_user.is_admin else "billing.pos_view"))

    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        remember = bool(request.form.get("remember"))

        if not username or not password:
            flash("Please enter both your username and password.", "danger")
            return render_template("login.html", username=username), 400

        user = User.query.filter_by(username=username).first()
        if not user or not user.check_password(password):
            flash("Invalid username or password. Please try again.", "danger")
            return render_template("login.html", username=username), 401

        if not user.is_active_account:
            flash("This account has been deactivated. Contact an administrator.", "warning")
            return render_template("login.html", username=username), 403

        login_user(user, remember=remember)
        flash(f"Welcome back, {user.display_name}!", "success")

        next_page = request.args.get("next") or request.form.get("next")
        if _is_safe_next_url(next_page):
            return redirect(next_page)

        return redirect(url_for("dashboard.index" if user.is_admin else "billing.pos_view"))

    return render_template("login.html")


@auth_bp.route("/logout", methods=["POST", "GET"])
@login_required
def logout():
    logout_user()
    flash("You have been signed out successfully.", "info")
    return redirect(url_for("auth.login"))
