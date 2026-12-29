"""Product model representing store inventory items."""

from datetime import date, timedelta

from app.database import MoneyType, db


class Product(db.Model):
    """A single sellable grocery SKU with stock, reorder threshold, and expiry tracking."""

    __tablename__ = "products"
    __table_args__ = (
        db.CheckConstraint("unit_price > 0", name="ck_products_unit_price_positive"),
        db.CheckConstraint("stock_qty >= 0", name="ck_products_stock_non_negative"),
        db.CheckConstraint("reorder_level >= 0", name="ck_products_reorder_non_negative"),
    )

    product_id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, index=True)
    category = db.Column(db.String(60), nullable=False, index=True)
    unit_price = db.Column(MoneyType, nullable=False)
    stock_qty = db.Column(db.Integer, nullable=False, default=0)
    reorder_level = db.Column(db.Integer, nullable=False, default=10)
    expiry_date = db.Column(db.Date, nullable=True)
    supplier_id = db.Column(
        db.Integer, db.ForeignKey("suppliers.supplier_id"), nullable=False
    )
    # Soft-delete flag: deleting a product sets is_active = False so historical bills remain valid.
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    supplier = db.relationship("Supplier", back_populates="products")
    sale_items = db.relationship("SaleItem", back_populates="product", lazy="dynamic")

    @property
    def is_expired(self) -> bool:
        """True if expiry_date is strictly before today."""
        return bool(self.expiry_date and self.expiry_date < date.today())

    @property
    def is_expiring_soon(self) -> bool:
        """True if product expires today or within the next 15 days."""
        if not self.expiry_date:
            return False
        today = date.today()
        return today <= self.expiry_date <= today + timedelta(days=15)

    @property
    def days_to_expiry(self) -> int | None:
        if not self.expiry_date:
            return None
        return (self.expiry_date - date.today()).days

    @property
    def is_out_of_stock(self) -> bool:
        return self.stock_qty == 0

    @property
    def is_low_stock(self) -> bool:
        """True when active stock is at or below reorder_level."""
        return self.is_active and self.stock_qty <= self.reorder_level

    @property
    def stock_status(self) -> str:
        if not self.is_active:
            return "Inactive"
        if self.is_expired:
            return "Expired"
        if self.stock_qty == 0:
            return "Out of Stock"
        if self.stock_qty <= self.reorder_level:
            return "Low Stock"
        if self.is_expiring_soon:
            return "Expiring Soon"
        return "In Stock"

    def __repr__(self) -> str:
        return f"<Product {self.name} qty={self.stock_qty}>"
