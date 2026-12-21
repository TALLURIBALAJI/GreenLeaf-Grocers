"""Sale and SaleItem models using Decimal-backed Numeric columns."""

from datetime import date, datetime

from sqlalchemy import CheckConstraint

from models import db


class Sale(db.Model):
    __tablename__ = "sales"
    __table_args__ = (
        CheckConstraint("subtotal >= 0", name="ck_sales_nonneg_subtotal"),
        CheckConstraint("discount >= 0", name="ck_sales_nonneg_discount"),
        CheckConstraint("total_amount >= 0", name="ck_sales_nonneg_total"),
        CheckConstraint("discount <= subtotal", name="ck_sales_discount_lte_subtotal"),
    )

    sale_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    invoice_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    sale_date = db.Column(db.Date, nullable=False, default=date.today, index=True)
    sale_time = db.Column(db.Time, nullable=False, default=lambda: datetime.now().time().replace(microsecond=0))
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    subtotal = db.Column(db.Numeric(12, 2), nullable=False)
    discount = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    total_amount = db.Column(db.Numeric(12, 2), nullable=False)

    cashier = db.relationship("User", back_populates="sales")
    items = db.relationship(
        "SaleItem",
        back_populates="sale",
        cascade="all, delete-orphan",
        lazy="select",
    )

    @property
    def item_count(self) -> int:
        return sum(item.quantity for item in self.items)

    def to_dict(self) -> dict:
        return {
            "sale_id": self.sale_id,
            "invoice_number": self.invoice_number,
            "sale_date": self.sale_date.isoformat() if self.sale_date else None,
            "sale_time": self.sale_time.strftime("%H:%M:%S") if self.sale_time else None,
            "user_id": self.user_id,
            "cashier_name": self.cashier.display_name if self.cashier else None,
            "cashier_username": self.cashier.username if self.cashier else None,
            "subtotal": float(self.subtotal),
            "discount": float(self.discount),
            "total_amount": float(self.total_amount),
            "item_count": self.item_count,
            "items": [item.to_dict() for item in self.items],
        }

    def __repr__(self) -> str:
        return f"<Sale {self.invoice_number} total={self.total_amount}>"


class SaleItem(db.Model):
    __tablename__ = "sale_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_sale_items_positive_qty"),
        CheckConstraint("price >= 0", name="ck_sale_items_nonneg_price"),
        CheckConstraint("item_total >= 0", name="ck_sale_items_nonneg_total"),
    )

    sale_item_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    sale_id = db.Column(
        db.Integer,
        db.ForeignKey("sales.sale_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id = db.Column(
        db.Integer,
        db.ForeignKey("products.product_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    quantity = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    item_total = db.Column(db.Numeric(12, 2), nullable=False)

    sale = db.relationship("Sale", back_populates="items")
    product = db.relationship("Product", back_populates="sale_items")

    def to_dict(self) -> dict:
        return {
            "sale_item_id": self.sale_item_id,
            "sale_id": self.sale_id,
            "product_id": self.product_id,
            "product_name": self.product.name if self.product else f"Product #{self.product_id}",
            "category": self.product.category if self.product else "",
            "quantity": self.quantity,
            "price": float(self.price),
            "item_total": float(self.item_total),
        }

    def __repr__(self) -> str:
        return f"<SaleItem sale={self.sale_id} prod={self.product_id} qty={self.quantity}>"
