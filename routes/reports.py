"""Analytics and reports routes with Pandas calculations and CSV exports."""

from datetime import date

from flask import Blueprint, jsonify, render_template, request

from services.analytics_service import get_reports_data
from utils.csv_utils import build_csv_response
from utils.decorators import admin_required

reports_bp = Blueprint("reports", __name__)


@reports_bp.route("/reports")
@admin_required
def reports_view():
    period = request.args.get("period", "30d")
    start_str = request.args.get("start_date")
    end_str = request.args.get("end_date")
    view_mode = request.args.get("view", "revenue")
    data = get_reports_data(period=period, start_str=start_str, end_str=end_str, view_mode=view_mode)
    return render_template("reports.html", data=data)


@reports_bp.route("/api/reports")
@admin_required
def api_reports():
    period = request.args.get("period", "30d")
    start_str = request.args.get("start_date")
    end_str = request.args.get("end_date")
    view_mode = request.args.get("view", "revenue")
    data = get_reports_data(period=period, start_str=start_str, end_str=end_str, view_mode=view_mode)
    return jsonify({"success": True, "data": data})


@reports_bp.route("/reports/export/daily")
@admin_required
def export_daily_report():
    period = request.args.get("period", "30d")
    start_str = request.args.get("start_date")
    end_str = request.args.get("end_date")
    data = get_reports_data(period=period, start_str=start_str, end_str=end_str)

    headers = ["date", "bills_count", "units_sold", "subtotal", "discount", "net_revenue", "avg_bill_value"]
    rows = [
        [
            r["date"],
            r["bills"],
            r["units"],
            f"{r['subtotal']:.2f}",
            f"{r['discount']:.2f}",
            f"{r['revenue']:.2f}",
            f"{r['avg_bill']:.2f}",
        ]
        for r in data["daily_report"]
    ]
    return build_csv_response(
        headers, rows, f"greenleaf_daily_report_{data['start_date']}_to_{data['end_date']}.csv"
    )


@reports_bp.route("/reports/export/monthly")
@admin_required
def export_monthly_report():
    data = get_reports_data(period="30d")
    headers = ["month", "bills_count", "units_sold", "discount", "net_revenue", "avg_bill_value"]
    rows = [
        [
            r["month"],
            r["bills"],
            r["units"],
            f"{r['discount']:.2f}",
            f"{r['revenue']:.2f}",
            f"{r['avg_bill']:.2f}",
        ]
        for r in data["monthly_report"]
    ]
    return build_csv_response(headers, rows, f"greenleaf_monthly_report_{date.today().isoformat()}.csv")
