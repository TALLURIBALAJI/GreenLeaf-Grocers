"""Authorization decorators for role-based access control."""

from functools import wraps

from flask import flash, jsonify, redirect, request, url_for
from flask_login import current_user


def _wants_json() -> bool:
    return (
        request.path.startswith("/api/")
        or request.is_json
        or request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or (
            request.accept_mimetypes.best == "application/json"
            and request.accept_mimetypes["application/json"] > request.accept_mimetypes["text/html"]
        )
    )


def roles_required(*allowed_roles: str):
    """Restrict view access to authenticated users with one of the allowed roles."""

    def decorator(view_func):
        @wraps(view_func)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                if _wants_json():
                    return jsonify({"success": False, "error": "Authentication required."}), 401
                flash("Please sign in to continue.", "warning")
                return redirect(url_for("auth.login", next=request.full_path))

            if current_user.role not in allowed_roles:
                if _wants_json():
                    return (
                        jsonify({"success": False, "error": "You do not have permission to perform this action."}),
                        403,
                    )
                flash("Access denied. You do not have permission to view that page.", "danger")
                return redirect(url_for("billing.pos_view"))

            return view_func(*args, **kwargs)

        return wrapped

    return decorator


def admin_required(view_func):
    """Shortcut decorator for admin-only views and API endpoints."""
    return roles_required("admin")(view_func)
