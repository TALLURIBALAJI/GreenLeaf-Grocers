"""Supplier model."""

from models import db


class Supplier(db.Model):
    __tablename__ = "suppliers"

    supplier_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(120), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(30), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)

    products = db.relationship("Product", back_populates="supplier", lazy="select")

    @property
    def product_count(self) -> int:
        return len(self.products)

    def to_dict(self) -> dict:
        return {
            "supplier_id": self.supplier_id,
            "name": self.name,
            "phone": self.phone,
            "email": self.email,
            "product_count": self.product_count,
        }

    def __repr__(self) -> str:
        return f"<Supplier {self.supplier_id}: {self.name}>"
