"""Validation helpers for products, suppliers, users, dates, and billing."""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from models.product import PRODUCT_CATEGORIES

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[0-9+\-\s()]{7,20}$")
USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,40}$")


def parse_decimal(value, field_name: str = "Value", allow_zero: bool = False) -> Decimal:
    if value is None or str(value).strip() == "":
        raise ValueError(f"{field_name} is required.")
    try:
        dec = Decimal(str(value).strip()).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field_name} must be a valid number.")
    if allow_zero:
        if dec < Decimal("0.00"):
            raise ValueError(f"{field_name} cannot be negative.")
    else:
        if dec <= Decimal("0.00"):
            raise ValueError(f"{field_name} must be greater than zero.")
    return dec


def parse_int(value, field_name: str = "Value", min_value: int = 0) -> int:
    if value is None or str(value).strip() == "":
        raise ValueError(f"{field_name} is required.")
    raw = str(value).strip()
    try:
        # Reject floats like "2.5" cleanly
        if "." in raw:
            fval = float(raw)
            if not fval.is_integer():
                raise ValueError
            ival = int(fval)
        else:
            ival = int(raw)
    except ValueError:
        raise ValueError(f"{field_name} must be a whole number.")
    if ival < min_value:
        if min_value == 0:
            raise ValueError(f"{field_name} cannot be negative.")
        raise ValueError(f"{field_name} must be at least {min_value}.")
    return ival


def parse_iso_date(value, field_name: str = "Date", required: bool = False) -> date | None:
    if value is None or str(value).strip() == "":
        if required:
            raise ValueError(f"{field_name} is required.")
        return None
    raw = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"{field_name} must be a valid date (YYYY-MM-DD).")


def validate_product_data(data: dict, valid_supplier_ids: set[int] | None = None) -> tuple[dict, list[str]]:
    """Validate and normalize product input payload."""
    errors = []
    cleaned = {}

    name = str(data.get("name", "")).strip()
    if not name:
        errors.append("Product name is required.")
    elif len(name) < 2 or len(name) > 150:
        errors.append("Product name must be between 2 and 150 characters.")
    cleaned["name"] = name

    category = str(data.get("category", "")).strip()
    if category not in PRODUCT_CATEGORIES:
        errors.append(f"Category must be one of: {', '.join(PRODUCT_CATEGORIES)}.")
    cleaned["category"] = category

    try:
        cleaned["unit_price"] = parse_decimal(data.get("unit_price"), "Unit price", allow_zero=False)
    except ValueError as exc:
        errors.append(str(exc))

    try:
        cleaned["stock_qty"] = parse_int(data.get("stock_qty"), "Stock quantity", min_value=0)
    except ValueError as exc:
        errors.append(str(exc))

    try:
        reorder_raw = data.get("reorder_level", 10)
        if reorder_raw is None or str(reorder_raw).strip() == "":
            reorder_raw = 10
        cleaned["reorder_level"] = parse_int(reorder_raw, "Reorder level", min_value=0)
    except ValueError as exc:
        errors.append(str(exc))

    try:
        cleaned["expiry_date"] = parse_iso_date(data.get("expiry_date"), "Expiry date", required=False)
    except ValueError as exc:
        errors.append(str(exc))

    try:
        supplier_id = parse_int(data.get("supplier_id"), "Supplier", min_value=1)
        if valid_supplier_ids is not None and supplier_id not in valid_supplier_ids:
            errors.append("Selected supplier does not exist.")
        cleaned["supplier_id"] = supplier_id
    except ValueError as exc:
        errors.append(str(exc))

    return cleaned, errors


def validate_supplier_data(data: dict) -> tuple[dict, list[str]]:
    """Validate and normalize supplier input payload."""
    errors = []
    cleaned = {}

    name = str(data.get("name", "")).strip()
    if not name or len(name) < 2 or len(name) > 120:
        errors.append("Supplier name must be between 2 and 120 characters.")
    cleaned["name"] = name

    phone = str(data.get("phone", "")).strip()
    if not phone or not PHONE_RE.match(phone):
        errors.append("Enter a valid phone number (7–20 digits/symbols).")
    cleaned["phone"] = phone

    email = str(data.get("email", "")).strip().lower()
    if not email or not EMAIL_RE.match(email):
        errors.append("Enter a valid email address.")
    cleaned["email"] = email

    return cleaned, errors


def validate_user_data(data: dict, require_password: bool = True) -> tuple[dict, list[str]]:
    """Validate user creation/update payload."""
    errors = []
    cleaned = {}

    username = str(data.get("username", "")).strip().lower()
    if not USERNAME_RE.match(username):
        errors.append("Username must be 3–40 characters (letters, numbers, _, ., -).")
    cleaned["username"] = username

    full_name = str(data.get("full_name", "")).strip()
    if len(full_name) > 120:
        errors.append("Full name must be under 120 characters.")
    cleaned["full_name"] = full_name or username.title()

    role = str(data.get("role", "cashier")).strip().lower()
    if role not in ("admin", "cashier"):
        errors.append("Role must be either admin or cashier.")
    cleaned["role"] = role

    password = str(data.get("password", ""))
    if require_password or password:
        if len(password) < 6:
            errors.append("Password must be at least 6 characters long.")
        cleaned["password"] = password

    return cleaned, errors


def validate_registration_data(data: dict) -> tuple[dict, list[str]]:
    """Validate public staff registration payload (role is always forced to cashier)."""
    errors = []
    cleaned = {}

    full_name = str(data.get("full_name", "")).strip()
    if not full_name or len(full_name) < 2 or len(full_name) > 120:
        errors.append("Full name must be between 2 and 120 characters.")
    cleaned["full_name"] = full_name

    username = str(data.get("username", "")).strip().lower()
    if not USERNAME_RE.match(username):
        errors.append("Username must be 3–40 characters (letters, numbers, _, ., -).")
    cleaned["username"] = username

    email = str(data.get("email", "")).strip().lower()
    if not email or not EMAIL_RE.match(email):
        errors.append("Enter a valid email address.")
    cleaned["email"] = email

    password = str(data.get("password", ""))
    confirm_password = str(data.get("confirm_password", ""))
    if len(password) < 6:
        errors.append("Password must be at least 6 characters long.")
    if password != confirm_password:
        errors.append("Password and confirm password do not match.")
    cleaned["password"] = password

    return cleaned, errors


def allowed_csv_file(filename: str) -> bool:
    return bool(filename and "." in filename and filename.rsplit(".", 1)[1].lower() == "csv")
