"""Billing, cashier dashboard, and invoice export routes (PDF/CSV)."""

from collections import OrderedDict
import csv
from datetime import date, datetime
import io

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from app.database import db
from app.models.product import Product
from app.models.sale import Sale, SaleItem
from app.reports.pdf_bill import generate_bill_pdf
from app.utils.decorators import role_required
from app.utils.money import ZERO, from_paise, to_decimal, to_paise
from app.utils.validators import parse_non_negative_decimal, parse_positive_int

billing_bp = Blueprint("billing", __name__)


def _check_bill_access(sale: Sale) -> None:
    """Allow bill view/download only to admins or the cashier who created the bill."""
    if not current_user.is_admin and sale.user_id != current_user.user_id:
        abort(403)


def _serialize_products_for_pos(products: list[Product]) -> list[dict]:
    """Serialize active products for client-side live search & cart building."""
    return [
        {
            "product_id": p.product_id,
            "name": p.name,
            "category": p.category,
            "unit_price": f"{p.unit_price:.2f}",
            "unit_price_num": float(p.unit_price),
            "stock_qty": p.stock_qty,
            "reorder_level": p.reorder_level,
            "expiry_date": p.expiry_date.isoformat() if p.expiry_date else "",
            "is_expired": p.is_expired,
            "is_expiring_soon": p.is_expiring_soon,
            "is_out_of_stock": p.is_out_of_stock,
            "billable": (not p.is_expired and p.stock_qty > 0),
        }
        for p in products
    ]


@billing_bp.route("/cashier/dashboard")
@role_required("cashier", "admin")
def cashier_dashboard():
    """Cashier home showing a quick New Bill button and their own bills for today."""
    today = date.today()
    my_bills = (
        Sale.query.filter_by(user_id=current_user.user_id, sale_date=today)
        .order_by(Sale.sale_time.desc())
        .all()
    )
    my_revenue = from_paise(sum(to_paise(b.total_amount) for b in my_bills))
    my_units = sum(b.total_items for b in my_bills)

    return render_template(
        "cashier/dashboard.html",
        today=today,
        bills=my_bills,
        my_revenue=my_revenue,
        my_bill_count=len(my_bills),
        my_units=my_units,
    )


@billing_bp.route("/billing/new", methods=["GET", "POST"])
@role_required("cashier", "admin")
def new_bill():
    """Create a new customer bill and deduct stock atomically in one transaction."""
    active_products = (
        Product.query.filter_by(is_active=True)
        .order_by(Product.name.asc())
        .all()
    )
    pos_products = _serialize_products_for_pos(active_products)
    categories = sorted({p.category for p in active_products})

    if request.method == "POST":
        product_ids_raw = request.form.getlist("product_id")
        quantities_raw = request.form.getlist("quantity")
        discount_raw = request.form.get("discount", "0")

        # Validate discount format early
        try:
            discount = parse_non_negative_decimal(discount_raw, "Discount")
        except ValueError as exc:
            flash(str(exc), "danger")
            return (
                render_template(
                    "billing/pos.html",
                    products=pos_products,
                    categories=categories,
                ),
                400,
            )

        if not product_ids_raw or len(product_ids_raw) != len(quantities_raw):
            flash("Please add at least one valid product to the bill.", "danger")
            return (
                render_template(
                    "billing/pos.html",
                    products=pos_products,
                    categories=categories,
                ),
                400,
            )

        # Merge duplicate product IDs so combined quantity is validated against stock
        merged_qty: OrderedDict[int, int] = OrderedDict()
        for pid_raw, qty_raw in zip(product_ids_raw, quantities_raw):
            try:
                pid = int(pid_raw)
            except (TypeError, ValueError):
                flash("Invalid product selected in the bill.", "danger")
                return (
                    render_template(
                        "billing/pos.html",
                        products=pos_products,
                        categories=categories,
                    ),
                    400,
                )
            try:
                qty = parse_positive_int(qty_raw, "Quantity")
            except ValueError as exc:
                flash(str(exc), "danger")
                return (
                    render_template(
                        "billing/pos.html",
                        products=pos_products,
                        categories=categories,
                    ),
                    400,
                )
            merged_qty[pid] = merged_qty.get(pid, 0) + qty

        if not merged_qty:
            flash("Cannot create an empty bill. Add at least one item.", "danger")
            return (
                render_template(
                    "billing/pos.html",
                    products=pos_products,
                    categories=categories,
                ),
                400,
            )

        # Execute ALL checks, stock updates, Sale, and SaleItem inserts in ONE transaction.
        try:
            subtotal = ZERO
            line_items = []
            today = date.today()

            for pid, qty in merged_qty.items():
                product = db.session.get(Product, pid)
                if product is None:
                    raise ValueError(f"Product ID #{pid} does not exist.")
                if not product.is_active:
                    raise ValueError(f"'{product.name}' is inactive and cannot be billed.")
                if product.expiry_date and product.expiry_date < today:
                    raise ValueError(
                        f"'{product.name}' expired on {product.expiry_date.strftime('%d %b %Y')} "
                        "and cannot be billed."
                    )
                if qty > product.stock_qty:
                    raise ValueError(
                        f"Insufficient stock for '{product.name}'. "
                        f"Requested {qty}, but only {product.stock_qty} available."
                    )

                # Atomic conditional decrement ensures stock can never drop below zero.
                rows_updated = (
                    db.session.query(Product)
                    .filter(
                        Product.product_id == pid,
                        Product.is_active.is_(True),
                        Product.stock_qty >= qty,
                    )
                    .update(
                        {Product.stock_qty: Product.stock_qty - qty},
                        synchronize_session="fetch",
                    )
                )
                if rows_updated != 1:
                    raise ValueError(
                        f"Stock changed for '{product.name}'. Please review availability and retry."
                    )

                unit_price = to_decimal(product.unit_price)
                subtotal = to_decimal(subtotal + to_decimal(unit_price * qty))
                line_items.append(
                    {
                        "product_id": pid,
                        "quantity": qty,
                        "price": unit_price,  # Snapshot price at time of sale
                    }
                )

            if discount > subtotal:
                raise ValueError(
                    f"Discount (₹{discount:.2f}) cannot exceed the bill subtotal (₹{subtotal:.2f})."
                )

            total_amount = to_decimal(subtotal - discount)
            now = datetime.now()
            sale = Sale(
                sale_date=now.date(),
                sale_time=now.time().replace(microsecond=0),
                user_id=current_user.user_id,
                discount=discount,
                total_amount=total_amount,
            )
            db.session.add(sale)
            db.session.flush()  # Obtain sale.sale_id before inserting items

            for item in line_items:
                db.session.add(
                    SaleItem(
                        sale_id=sale.sale_id,
                        product_id=item["product_id"],
                        quantity=item["quantity"],
                        price=item["price"],
                    )
                )

            db.session.commit()
            flash(f"Bill {sale.invoice_number} saved successfully!", "success")
            return redirect(url_for("billing.view_bill", sale_id=sale.sale_id))

        except (ValueError, IntegrityError) as exc:
            # Roll back ALL stock updates and bill writes if ANY single item fails.
            db.session.rollback()
            message = str(exc) if isinstance(exc, ValueError) else (
                "Could not save bill due to a database constraint error. No changes were saved."
            )
            flash(message, "danger")
            refreshed = (
                Product.query.filter_by(is_active=True)
                .order_by(Product.name.asc())
                .all()
            )
            return (
                render_template(
                    "billing/pos.html",
                    products=_serialize_products_for_pos(refreshed),
                    categories=categories,
                ),
                400,
            )

    return render_template(
        "billing/pos.html",
        products=pos_products,
        categories=categories,
    )


@billing_bp.route("/billing/<int:sale_id>")
@login_required
def view_bill(sale_id: int):
    """Display a printable invoice (admin or owning cashier only)."""
    sale = db.session.get(Sale, sale_id)
    if sale is None:
        return render_template("errors/404.html"), 404
    _check_bill_access(sale)
    return render_template("billing/bill_view.html", sale=sale)


@billing_bp.route("/billing/<int:sale_id>/pdf")
@login_required
def download_bill_pdf(sale_id: int):
    """Generate and download a PDF bill via ReportLab."""
    sale = db.session.get(Sale, sale_id)
    if sale is None:
        return render_template("errors/404.html"), 404
    _check_bill_access(sale)

    pdf_bytes = generate_bill_pdf(sale, current_app.config)
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename={sale.invoice_number}.pdf"
        },
    )


@billing_bp.route("/billing/<int:sale_id>/csv")
@login_required
def download_bill_csv(sale_id: int):
    """Download an itemized CSV copy of a single bill."""
    sale = db.session.get(Sale, sale_id)
    if sale is None:
        return render_template("errors/404.html"), 404
    _check_bill_access(sale)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Invoice No",
            "Date",
            "Time",
            "Cashier",
            "Product",
            "Category",
            "Quantity",
            "Unit Price (INR)",
            "Line Total (INR)",
        ]
    )
    for item in sale.items:
        writer.writerow(
            [
                sale.invoice_number,
                sale.sale_date.isoformat(),
                sale.sale_time.strftime("%H:%M:%S"),
                sale.cashier.username,
                item.product.name if item.product else f"Product #{item.product_id}",
                item.product.category if item.product else "-",
                item.quantity,
                f"{item.price:.2f}",
                f"{item.line_total:.2f}",
            ]
        )
    writer.writerow([])
    writer.writerow(["", "", "", "", "", "", "", "Subtotal (INR)", f"{sale.subtotal:.2f}"])
    writer.writerow(["", "", "", "", "", "", "", "Discount (INR)", f"{sale.discount:.2f}"])
    writer.writerow(["", "", "", "", "", "", "", "Total Amount (INR)", f"{sale.total_amount:.2f}"])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename={sale.invoice_number}.csv"
        },
    )
