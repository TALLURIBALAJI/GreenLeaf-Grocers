"""Product model with stock and expiry status helpers."""

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import CheckConstraint

from models import db

PRODUCT_CATEGORIES = [
    "Fruits",
    "Vegetables",
    "Dairy",
    "Beverages",
    "Snacks",
    "Bakery",
    "Grains",
    "Household",
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Product(db.Model):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("unit_price > 0", name="ck_products_positive_price"),
        CheckConstraint("stock_qty >= 0", name="ck_products_nonneg_stock"),
        CheckConstraint("reorder_level >= 0", name="ck_products_nonneg_reorder"),
    )

    product_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(150), unique=True, nullable=False, index=True)
    category = db.Column(db.String(60), nullable=False, index=True)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)
    stock_qty = db.Column(db.Integer, nullable=False, default=0)
    reorder_level = db.Column(db.Integer, nullable=False, default=10)
    expiry_date = db.Column(db.Date, nullable=True, index=True)
    supplier_id = db.Column(
        db.Integer,
        db.ForeignKey("suppliers.supplier_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow)

    supplier = db.relationship("Supplier", back_populates="products")
    sale_items = db.relationship("SaleItem", back_populates="product", lazy="dynamic")

    @property
    def stock_status(self) -> str:
        if self.stock_qty <= 0:
            return "Out of Stock"
        if self.stock_qty <= self.reorder_level:
            return "Low Stock"
        return "In Stock"

    @property
    def is_expired(self) -> bool:
        return bool(self.expiry_date and self.expiry_date < date.today())

    def is_near_expiry(self, warning_days: int = 15) -> bool:
        if not self.expiry_date:
            return False
        delta = (self.expiry_date - date.today()).days
        return 0 <= delta <= warning_days

    @property
    def days_to_expiry(self) -> int | None:
        if not self.expiry_date:
            return None
        return (self.expiry_date - date.today()).days

    @property
    def stock_value(self) -> Decimal:
        return (Decimal(str(self.unit_price)) * Decimal(self.stock_qty)).quantize(Decimal("0.01"))

    def to_dict(self, warning_days: int = 15) -> dict:
        return {
            "product_id": self.product_id,
            "name": self.name,
            "category": self.category,
            "unit_price": float(self.unit_price),
            "stock_qty": self.stock_qty,
            "reorder_level": self.reorder_level,
            "expiry_date": self.expiry_date.isoformat() if self.expiry_date else None,
            "supplier_id": self.supplier_id,
            "supplier_name": self.supplier.name if self.supplier else None,
            "stock_status": self.stock_status,
            "is_expired": self.is_expired,
            "is_near_expiry": self.is_near_expiry(warning_days),
            "days_to_expiry": self.days_to_expiry,
            "stock_value": float(self.stock_value),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self) -> str:
        return f"<Product {self.product_id}: {self.name}>"
