"""Main home redirect and Admin Analytics Dashboard routes."""

from flask import Blueprint, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from services.analytics_service import get_dashboard_data
from utils.decorators import admin_required

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
@login_required
def home():
    if current_user.is_admin:
        return redirect(url_for("dashboard.index"))
    return redirect(url_for("billing.pos_view"))


@dashboard_bp.route("/dashboard")
@admin_required
def index():
    period = request.args.get("period", "30d")
    start_str = request.args.get("start_date")
    end_str = request.args.get("end_date")
    data = get_dashboard_data(period=period, start_str=start_str, end_str=end_str)
    return render_template("dashboard.html", data=data)


@dashboard_bp.route("/api/dashboard")
@admin_required
def api_dashboard():
    period = request.args.get("period", "30d")
    start_str = request.args.get("start_date")
    end_str = request.args.get("end_date")
    data = get_dashboard_data(period=period, start_str=start_str, end_str=end_str)
    return jsonify({"success": True, "data": data})
