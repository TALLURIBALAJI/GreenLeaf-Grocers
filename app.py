"""GreenLeaf Grocers – Flask application factory and entry point."""

import logging
import os
from datetime import date, timedelta
from decimal import Decimal
from logging.handlers import RotatingFileHandler
from pathlib import Path

from flask import Flask, jsonify, render_template, request
from flask_login import LoginManager, current_user
from flask_wtf.csrf import CSRFError, CSRFProtect

from config import config_by_name
from models import Product, User, db

login_manager = LoginManager()
csrf = CSRFProtect()


def _configure_logging(app: Flask) -> None:
    if app.testing:
        return
    logs_dir = Path(app.root_path) / "logs"
    logs_dir.mkdir(exist_ok=True)
    handler = RotatingFileHandler(logs_dir / "greenleaf.log", maxBytes=1_048_576, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)s in %(module)s: %(message)s"))
    level = getattr(logging, app.config.get("LOG_LEVEL", "INFO").upper(), logging.INFO)
    handler.setLevel(level)
    app.logger.setLevel(level)
    if not any(isinstance(h, RotatingFileHandler) for h in app.logger.handlers):
        app.logger.addHandler(handler)


def create_app(config_name: str | None = None) -> Flask:
    default_env = "production" if os.environ.get("RENDER") == "true" else "default"
    env_name = config_name or os.environ.get("FLASK_ENV", default_env)
    cfg = config_by_name.get(env_name, config_by_name["default"])

    app = Flask(__name__)
    app.config.from_object(cfg)

    if env_name == "production" and not os.environ.get("SECRET_KEY"):
        app.logger.warning(
            "SECURITY WARNING: SECRET_KEY environment variable is not set in production. "
            "Configure a strong random SECRET_KEY in your host environment."
        )

    # Ensure database directory exists for SQLite file URIs
    db_dir = Path(app.root_path) / "database"
    db_dir.mkdir(exist_ok=True)

    _configure_logging(app)

    # Initialize extensions
    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please sign in to access GreenLeaf Grocers."
    login_manager.login_message_category = "warning"

    @login_manager.user_loader
    def load_user(user_id: str):
        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    # Register blueprints
    from routes.auth import auth_bp
    from routes.billing import billing_bp
    from routes.dashboard import dashboard_bp
    from routes.inventory import inventory_bp
    from routes.products import products_bp
    from routes.reports import reports_bp
    from routes.suppliers import suppliers_bp
    from routes.users import users_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(products_bp)
    app.register_blueprint(suppliers_bp)
    app.register_blueprint(billing_bp)
    app.register_blueprint(inventory_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(users_bp)

    # Jinja template filters
    @app.template_filter("currency")
    def format_currency(value) -> str:
        if value is None:
            value = 0
        try:
            dec = Decimal(str(value)).quantize(Decimal("0.01"))
        except Exception:
            dec = Decimal("0.00")
        symbol = app.config.get("CURRENCY_SYMBOL", "₹")
        return f"{symbol}{dec:,.2f}"

    @app.template_filter("fmt_date")
    def format_date(value) -> str:
        if not value:
            return "—"
        if isinstance(value, str):
            try:
                value = date.fromisoformat(value)
            except ValueError:
                return value
        return value.strftime("%d %b %Y")

    # Global template context
    @app.context_processor
    def inject_globals():
        alert_count = 0
        if current_user.is_authenticated and current_user.is_admin:
            try:
                today = date.today()
                limit = today + timedelta(days=app.config.get("EXPIRY_WARNING_DAYS", 15))
                low_stock = Product.query.filter(Product.stock_qty <= Product.reorder_level).count()
                exp_alert = Product.query.filter(Product.expiry_date.isnot(None), Product.expiry_date <= limit).count()
                alert_count = low_stock + exp_alert
            except Exception:
                alert_count = 0
        return {
            "app_name": app.config.get("APP_NAME", "GreenLeaf Grocers"),
            "currency_symbol": app.config.get("CURRENCY_SYMBOL", "₹"),
            "sidebar_alert_count": alert_count,
            "current_year": date.today().year,
        }

    # Security response headers
    @app.after_request
    def apply_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    # Friendly error handlers
    def _render_error(code: int, title: str, message: str):
        tpl = "error_auth.html" if current_user.is_authenticated else "error.html"
        return render_template(tpl, code=code, title=title, message=message), code

    @app.errorhandler(CSRFError)
    def handle_csrf_error(exc):
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"success": False, "error": "Security token expired or invalid. Refresh the page and retry."}), 400
        return _render_error(400, "Security Token Expired", exc.description)

    @app.errorhandler(403)
    def forbidden(_exc):
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"success": False, "error": "Access forbidden."}), 403
        return _render_error(403, "Access Denied", "You do not have permission to view this page.")

    @app.errorhandler(404)
    def not_found(_exc):
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"success": False, "error": "Resource not found."}), 404
        return _render_error(404, "Page Not Found", "The page or record you requested could not be found.")

    @app.errorhandler(413)
    def too_large(_exc):
        return _render_error(413, "File Too Large", "Uploaded files must be 5 MB or smaller.")

    @app.errorhandler(500)
    def server_error(exc):
        db.session.rollback()
        app.logger.exception("Unhandled server error: %s", exc)
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"success": False, "error": "An unexpected server error occurred."}), 500
        return _render_error(500, "Something Went Wrong", "An unexpected error occurred on the server. Please try again.")

    # CLI commands
    @app.cli.command("init-db")
    def init_db_command():
        """Create all database tables."""
        with app.app_context():
            db.create_all()
        print("Initialized the GreenLeaf Grocers database.")

    with app.app_context():
        db.create_all()

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug_mode = os.environ.get("FLASK_DEBUG", "true").lower() == "true"
    app.run(host="127.0.0.1", port=port, debug=debug_mode)
