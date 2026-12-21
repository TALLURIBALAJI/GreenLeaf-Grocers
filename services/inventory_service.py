"""Inventory health, stock alerts, expiry checks, and slow-moving product detection."""

from datetime import date, timedelta

from sqlalchemy import func

from models import Product, Sale, SaleItem, db


def get_slow_moving_threshold() -> int:
    """Products selling <= 5 units in the past 30 days are flagged as slow-moving."""
    return 5


def get_recent_units_sold_map(days: int = 30) -> dict[int, int]:
    """Return mapping of product_id -> total units sold in the last `days` days."""
    cutoff = date.today() - timedelta(days=days - 1)
    rows = (
        db.session.query(SaleItem.product_id, func.coalesce(func.sum(SaleItem.quantity), 0))
        .join(Sale, Sale.sale_id == SaleItem.sale_id)
        .filter(Sale.sale_date >= cutoff)
        .group_by(SaleItem.product_id)
        .all()
    )
    return {int(pid): int(qty) for pid, qty in rows}


def get_inventory_alerts(warning_days: int = 15, slow_moving_days: int = 30) -> dict:
    """Compute all inventory alert groups and summary counts from live database state."""
    today = date.today()
    expiry_limit = today + timedelta(days=warning_days)

    products = Product.query.order_by(Product.stock_qty.asc(), Product.name.asc()).all()
    recent_sales_map = get_recent_units_sold_map(slow_moving_days)
    slow_threshold = get_slow_moving_threshold()

    low_stock = []
    out_of_stock = []
    near_expiry = []
    expired = []
    slow_moving = []
    healthy = []

    for product in products:
        units_sold_30d = recent_sales_map.get(product.product_id, 0)
        entry = product.to_dict(warning_days=warning_days)
        entry["units_sold_30d"] = units_sold_30d

        is_oos = product.stock_qty == 0
        is_low = product.stock_qty <= product.reorder_level
        is_exp = bool(product.expiry_date and product.expiry_date < today)
        is_near = bool(product.expiry_date and today <= product.expiry_date <= expiry_limit)
        is_slow = units_sold_30d <= slow_threshold and product.stock_qty > 0

        if is_oos:
            out_of_stock.append(entry)
        if is_low:
            low_stock.append(entry)
        if is_exp:
            expired.append(entry)
        elif is_near:
            near_expiry.append(entry)
        if is_slow:
            slow_moving.append(entry)
        if not is_low and not is_exp and not is_near:
            healthy.append(entry)

    # Sort expiry lists soonest first
    near_expiry.sort(key=lambda x: x["expiry_date"] or "9999-12-31")
    expired.sort(key=lambda x: x["expiry_date"] or "9999-12-31")
    slow_moving.sort(key=lambda x: (x["units_sold_30d"], -x["stock_qty"]))

    total_stock_value = sum(p.stock_value for p in products)

    return {
        "summary": {
            "total_products": len(products),
            "in_stock_count": sum(1 for p in products if p.stock_qty > p.reorder_level),
            "low_stock_count": len(low_stock),
            "low_stock_only_count": sum(1 for p in products if 0 < p.stock_qty <= p.reorder_level),
            "out_of_stock_count": len(out_of_stock),
            "near_expiry_count": len(near_expiry),
            "expired_count": len(expired),
            "slow_moving_count": len(slow_moving),
            "total_units_in_stock": sum(p.stock_qty for p in products),
            "total_stock_value": float(total_stock_value),
            "warning_days": warning_days,
            "slow_moving_days": slow_moving_days,
            "slow_moving_threshold": slow_threshold,
        },
        "low_stock": low_stock,
        "out_of_stock": out_of_stock,
        "near_expiry": near_expiry,
        "expired": expired,
        "slow_moving": slow_moving,
        "healthy": healthy,
        "all_products": [
            {**p.to_dict(warning_days=warning_days), "units_sold_30d": recent_sales_map.get(p.product_id, 0)}
            for p in products
        ],
    }
