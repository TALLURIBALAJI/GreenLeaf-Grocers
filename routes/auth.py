"""Authentication routes (login, public sign-up pending approval, logout)."""

from urllib.parse import urlparse

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from models import RegistrationRequest, User, db
from utils.validators import validate_registration_data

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
        if not user:
            # Give honest status feedback only when the password matches a submitted request
            reg_req = (
                RegistrationRequest.query.filter_by(username=username)
                .order_by(RegistrationRequest.created_at.desc())
                .first()
            )
            if reg_req and reg_req.check_password(password):
                if reg_req.status == "pending":
                    flash("Your registration request is pending administrator approval.", "warning")
                    return render_template("login.html", username=username), 403
                if reg_req.status == "rejected":
                    flash("Your registration request was rejected. Contact an administrator.", "danger")
                    return render_template("login.html", username=username), 403

            flash("Invalid username or password. Please try again.", "danger")
            return render_template("login.html", username=username), 401

        if not user.check_password(password):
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


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index" if current_user.is_admin else "billing.pos_view"))

    form_values = {"full_name": "", "username": "", "email": ""}
    if request.method == "POST":
        form_values = {
            "full_name": request.form.get("full_name", "").strip(),
            "username": request.form.get("username", "").strip().lower(),
            "email": request.form.get("email", "").strip().lower(),
        }
        cleaned, errors = validate_registration_data(request.form)

        if cleaned.get("username"):
            if User.query.filter_by(username=cleaned["username"]).first():
                errors.append(f"Username '{cleaned['username']}' is already registered.")
            elif RegistrationRequest.query.filter_by(username=cleaned["username"], status="pending").first():
                errors.append(f"A registration request for '{cleaned['username']}' is already pending approval.")

        if cleaned.get("email") and RegistrationRequest.query.filter_by(email=cleaned["email"], status="pending").first():
            errors.append(f"A registration request for '{cleaned['email']}' is already pending approval.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("register.html", form_values=form_values), 400

        # Always store public sign-ups as pending cashier requests — never admin.
        reg_req = RegistrationRequest(
            full_name=cleaned["full_name"],
            username=cleaned["username"],
            email=cleaned["email"],
            requested_role="cashier",
            status="pending",
        )
        reg_req.set_password(cleaned["password"])
        try:
            db.session.add(reg_req)
            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            current_app.logger.exception("Error submitting registration request: %s", exc)
            flash("Could not submit your registration request. Please try again.", "danger")
            return render_template("register.html", form_values=form_values), 500

        flash(
            "Registration submitted! Your account is pending administrator approval before you can sign in.",
            "success",
        )
        return redirect(url_for("auth.login"))

    return render_template("register.html", form_values=form_values)


@auth_bp.route("/logout", methods=["POST", "GET"])
@login_required
def logout():
    logout_user()
    flash("You have been signed out successfully.", "info")
    return redirect(url_for("auth.login"))
