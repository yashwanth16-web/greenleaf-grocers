"""Sale and SaleItem models representing completed bills and their line items."""

from decimal import Decimal

from app.database import MoneyType, db
from app.utils.money import ZERO, to_decimal


class Sale(db.Model):
    """Header record for one customer bill."""

    __tablename__ = "sales"
    __table_args__ = (
        db.CheckConstraint("discount >= 0", name="ck_sales_discount_non_negative"),
        db.CheckConstraint("total_amount >= 0", name="ck_sales_total_non_negative"),
    )

    sale_id = db.Column(db.Integer, primary_key=True)
    # Indexed because almost every report and dashboard filters by sale_date.
    sale_date = db.Column(db.Date, nullable=False, index=True)
    sale_time = db.Column(db.Time, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.user_id"), nullable=False)
    discount = db.Column(MoneyType, nullable=False, default=ZERO)
    total_amount = db.Column(MoneyType, nullable=False)

    cashier = db.relationship("User", back_populates="sales")
    items = db.relationship(
        "SaleItem",
        back_populates="sale",
        cascade="all, delete-orphan",
        lazy="joined",
    )

    @property
    def subtotal(self) -> Decimal:
        """Exact sum of (unit price snapshot * quantity) across all line items."""
        total = ZERO
        for item in self.items:
            total += item.line_total
        return to_decimal(total)

    @property
    def total_items(self) -> int:
        return sum(item.quantity for item in self.items)

    @property
    def invoice_number(self) -> str:
        return f"GLG-{self.sale_date.strftime('%Y%m%d')}-{self.sale_id:04d}"

    def __repr__(self) -> str:
        return f"<Sale {self.invoice_number} total={self.total_amount}>"


class SaleItem(db.Model):
    """Single product line inside a Sale bill.

    Stores `price` as a historical snapshot of unit_price at the time of billing,
    so future price updates never alter past invoices or revenue reports.
    """

    __tablename__ = "sale_items"
    __table_args__ = (
        db.CheckConstraint("quantity > 0", name="ck_sale_items_quantity_positive"),
        db.CheckConstraint("price > 0", name="ck_sale_items_price_positive"),
    )

    sale_item_id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey("sales.sale_id"), nullable=False)
    # Indexed for fast product-level analytics and sales-history lookups.
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.product_id"), nullable=False, index=True
    )
    quantity = db.Column(db.Integer, nullable=False)
    price = db.Column(MoneyType, nullable=False)

    sale = db.relationship("Sale", back_populates="items")
    product = db.relationship("Product", back_populates="sale_items")

    @property
    def line_total(self) -> Decimal:
        return to_decimal(to_decimal(self.price) * self.quantity)

    def __repr__(self) -> str:
        return f"<SaleItem sale={self.sale_id} product={self.product_id} qty={self.quantity}>"
