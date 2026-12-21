"""Admin user & cashier account management routes."""

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user

from models import User, db
from utils.decorators import admin_required
from utils.validators import validate_user_data

users_bp = Blueprint("users", __name__)


@users_bp.route("/users")
@admin_required
def list_users():
    users = User.query.order_by(User.role.asc(), User.created_at.desc()).all()
    user_sales_counts = {u.user_id: u.sales.count() for u in users}
    return render_template("users.html", users=users, user_sales_counts=user_sales_counts)


@users_bp.route("/users/add", methods=["POST"])
@admin_required
def add_user():
    cleaned, errors = validate_user_data(request.form, require_password=True)
    if cleaned.get("username") and User.query.filter_by(username=cleaned["username"]).first():
        errors.append(f"Username '{cleaned['username']}' is already taken.")

    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("users.list_users"))

    user = User(
        username=cleaned["username"],
        full_name=cleaned["full_name"],
        role=cleaned["role"],
        is_active_account=True,
    )
    user.set_password(cleaned["password"])
    try:
        db.session.add(user)
        db.session.commit()
        flash(f"User '{user.username}' ({user.role}) created successfully.", "success")
    except Exception as exc:
        db.session.rollback()
        current_app.logger.exception("Error creating user: %s", exc)
        flash("Could not create user account.", "danger")

    return redirect(url_for("users.list_users"))


@users_bp.route("/users/<int:user_id>/edit", methods=["POST"])
@admin_required
def edit_user(user_id: int):
    user = db.session.get(User, user_id)
    if not user:
        flash("User account not found.", "danger")
        return redirect(url_for("users.list_users"))

    form_data = dict(request.form)
    form_data["username"] = user.username  # Keep immutable username safe
    cleaned, errors = validate_user_data(form_data, require_password=False)

    if user.user_id == current_user.user_id and cleaned.get("role") != "admin":
        errors.append("You cannot remove admin role from your own active account.")

    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("users.list_users"))

    user.full_name = cleaned["full_name"]
    user.role = cleaned["role"]
    if cleaned.get("password"):
        user.set_password(cleaned["password"])

    try:
        db.session.commit()
        flash(f"Updated account '{user.username}'.", "success")
    except Exception as exc:
        db.session.rollback()
        current_app.logger.exception("Error updating user %s: %s", user_id, exc)
        flash("Could not update user account.", "danger")

    return redirect(url_for("users.list_users"))


@users_bp.route("/users/<int:user_id>/toggle", methods=["POST"])
@admin_required
def toggle_user(user_id: int):
    user = db.session.get(User, user_id)
    if not user:
        flash("User account not found.", "danger")
        return redirect(url_for("users.list_users"))

    if user.user_id == current_user.user_id:
        flash("You cannot deactivate your own account.", "warning")
        return redirect(url_for("users.list_users"))

    user.is_active_account = not user.is_active_account
    state = "activated" if user.is_active_account else "deactivated"
    try:
        db.session.commit()
        flash(f"Account '{user.username}' {state}.", "success")
    except Exception as exc:
        db.session.rollback()
        current_app.logger.exception("Error toggling user %s: %s", user_id, exc)
        flash("Could not update account status.", "danger")

    return redirect(url_for("users.list_users"))


@users_bp.route("/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def delete_user(user_id: int):
    user = db.session.get(User, user_id)
    if not user:
        flash("User account not found.", "danger")
        return redirect(url_for("users.list_users"))

    if user.user_id == current_user.user_id:
        flash("You cannot delete your own account.", "warning")
        return redirect(url_for("users.list_users"))

    if user.sales.count() > 0:
        flash(
            f"Cannot delete '{user.username}' because they have recorded sales history. "
            "Deactivate the account instead.",
            "warning",
        )
        return redirect(url_for("users.list_users"))

    username = user.username
    try:
        db.session.delete(user)
        db.session.commit()
        flash(f"Account '{username}' deleted successfully.", "success")
    except Exception as exc:
        db.session.rollback()
        current_app.logger.exception("Error deleting user %s: %s", user_id, exc)
        flash("Could not delete user account.", "danger")

    return redirect(url_for("users.list_users"))
