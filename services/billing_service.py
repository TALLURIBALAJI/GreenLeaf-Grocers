"""Transactional POS billing service with Decimal precision and stock protection."""

import secrets
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from models import Product, Sale, SaleItem, db


class BillingError(ValueError):
    """Raised when a billing request fails business validation."""


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def generate_invoice_number(sale_date: date | None = None) -> str:
    """Generate a unique invoice number in the format GL-YYYYMMDD-XXXX."""
    target_date = sale_date or date.today()
    date_part = target_date.strftime("%Y%m%d")
    for _ in range(25):
        suffix = f"{secrets.randbelow(9000) + 1000}"
        candidate = f"GL-{date_part}-{suffix}"
        if not Sale.query.filter_by(invoice_number=candidate).first():
            return candidate
    # Ultra-rare collision fallback using hex token
    return f"GL-{date_part}-{secrets.token_hex(3).upper()}"


def calculate_totals(
    line_items: list[tuple[Decimal, int]],
    discount_value: Decimal = Decimal("0.00"),
    discount_type: str = "amount",
) -> tuple[Decimal, Decimal, Decimal]:
    """Return (subtotal, discount_amount, total_amount) using Decimal arithmetic."""
    subtotal = Decimal("0.00")
    for price, qty in line_items:
        subtotal += _money(price) * Decimal(qty)
    subtotal = _money(subtotal)

    if discount_value < Decimal("0.00"):
        raise BillingError("Discount cannot be negative.")

    if discount_type == "percent":
        if discount_value > Decimal("100.00"):
            raise BillingError("Discount percentage cannot exceed 100%.")
        discount_amount = _money(subtotal * (discount_value / Decimal("100.00")))
    else:
        discount_amount = _money(discount_value)
        if discount_amount > subtotal:
            raise BillingError("Discount cannot exceed the bill subtotal.")

    total_amount = _money(subtotal - discount_amount)
    return subtotal, discount_amount, total_amount


def _parse_discount(raw_discount) -> Decimal:
    if raw_discount is None or str(raw_discount).strip() == "":
        return Decimal("0.00")
    try:
        return Decimal(str(raw_discount).strip()).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        raise BillingError("Discount must be a valid number.")


def process_sale(
    user_id: int,
    cart_items: list[dict],
    discount_value=0,
    discount_type: str = "amount",
    sale_date: date | None = None,
) -> Sale:
    """Atomically validate cart, persist Sale + SaleItems, and deduct product stock.

    Uses a single database transaction: any failure rolls back all inserts and updates.
    """
    if not cart_items or not isinstance(cart_items, list):
        raise BillingError("Cart is empty. Add at least one product before completing checkout.")

    if discount_type not in ("amount", "percent"):
        raise BillingError("Invalid discount type. Choose flat amount or percentage.")

    parsed_discount = _parse_discount(discount_value)

    # Aggregate duplicate product entries cleanly while validating quantities
    requested_qty: dict[int, int] = {}
    for entry in cart_items:
        if not isinstance(entry, dict):
            raise BillingError("Invalid cart item format.")
        try:
            product_id = int(entry.get("product_id"))
        except (TypeError, ValueError):
            raise BillingError("Invalid product ID in cart.")

        raw_qty = entry.get("quantity")
        try:
            if isinstance(raw_qty, bool) or raw_qty is None or str(raw_qty).strip() == "":
                raise ValueError
            qty_str = str(raw_qty).strip()
            if "." in qty_str:
                fqty = float(qty_str)
                if not fqty.is_integer():
                    raise ValueError
                qty = int(fqty)
            else:
                qty = int(qty_str)
        except ValueError:
            raise BillingError("Quantity must be a whole positive number.")

        if qty <= 0:
            raise BillingError("Quantity must be greater than zero.")

        requested_qty[product_id] = requested_qty.get(product_id, 0) + qty

    today = date.today()
    tx_date = sale_date or today
    tx_time = datetime.now().time().replace(microsecond=0)

    try:
        # Lock/load products inside the current transaction
        products = Product.query.filter(Product.product_id.in_(requested_qty.keys())).all()
        product_map = {p.product_id: p for p in products}

        if len(product_map) != len(requested_qty):
            missing = sorted(set(requested_qty.keys()) - set(product_map.keys()))
            raise BillingError(f"Product ID(s) not found: {', '.join(map(str, missing))}.")

        validated_lines = []
        price_qty_pairs = []

        for product_id, qty in requested_qty.items():
            product = product_map[product_id]

            if product.expiry_date and product.expiry_date < today:
                raise BillingError(
                    f"Cannot sell '{product.name}' because it expired on {product.expiry_date.isoformat()}."
                )

            if product.stock_qty <= 0:
                raise BillingError(f"'{product.name}' is currently out of stock.")

            if qty > product.stock_qty:
                raise BillingError(
                    f"Insufficient stock for '{product.name}'. Available: {product.stock_qty}, requested: {qty}."
                )

            unit_price = _money(Decimal(str(product.unit_price)))
            line_total = _money(unit_price * Decimal(qty))
            price_qty_pairs.append((unit_price, qty))
            validated_lines.append((product, qty, unit_price, line_total))

        subtotal, discount_amount, total_amount = calculate_totals(
            price_qty_pairs,
            discount_value=parsed_discount,
            discount_type=discount_type,
        )

        sale = Sale(
            invoice_number=generate_invoice_number(tx_date),
            sale_date=tx_date,
            sale_time=tx_time,
            user_id=user_id,
            subtotal=subtotal,
            discount=discount_amount,
            total_amount=total_amount,
        )
        db.session.add(sale)
        db.session.flush()  # Assign sale_id before inserting SaleItems

        for product, qty, unit_price, line_total in validated_lines:
            sale_item = SaleItem(
                sale_id=sale.sale_id,
                product_id=product.product_id,
                quantity=qty,
                price=unit_price,
                item_total=line_total,
            )
            db.session.add(sale_item)
            product.stock_qty = product.stock_qty - qty

        db.session.commit()
        return sale

    except BillingError:
        db.session.rollback()
        raise
    except Exception:
        db.session.rollback()
        raise
