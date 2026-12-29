"""Supplier model for grocery vendors."""

from app.database import db


class Supplier(db.Model):
    """Stores vendor contact details linked to one or more products."""

    __tablename__ = "suppliers"

    supplier_id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    email = db.Column(db.String(120), nullable=False)

    products = db.relationship("Product", back_populates="supplier", lazy="dynamic")

    @property
    def active_product_count(self) -> int:
        return self.products.filter_by(is_active=True).count()

    def __repr__(self) -> str:
        return f"<Supplier {self.name}>"
