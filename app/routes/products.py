"""Product inventory management and bulk CSV import routes (admin-only)."""

from datetime import date, timedelta
from pathlib import Path

from flask import (
    Blueprint,
    Response,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)

from app.database import db
from app.models.product import Product
from app.models.supplier import Supplier
from app.utils.decorators import admin_required
from app.utils.validators import (
    parse_non_negative_int,
    parse_optional_date,
    parse_positive_price,
    validate_products_csv,
)

products_bp = Blueprint("products", __name__, url_prefix="/products")

SAMPLE_CSV_PATH = Path(__file__).resolve().parents[2] / "sample_data" / "products_sample.csv"


def _validate_product_form(form):
    """Parse and validate product create/edit form fields."""
    errors = []
    name = form.get("name", "").strip()
    category = form.get("category", "").strip()
    unit_price_raw = form.get("unit_price", "")
    stock_qty_raw = form.get("stock_qty", "")
    reorder_level_raw = form.get("reorder_level", "")
    expiry_date_raw = form.get("expiry_date", "")
    supplier_id_raw = form.get("supplier_id", "").strip()

    if not name:
        errors.append("Product name is required.")
    elif len(name) > 120:
        errors.append("Product name must be 120 characters or fewer.")

    if not category:
        errors.append("Category is required.")
    elif len(category) > 60:
        errors.append("Category must be 60 characters or fewer.")

    unit_price = None
    try:
        unit_price = parse_positive_price(unit_price_raw, "Unit price")
    except ValueError as exc:
        errors.append(str(exc))

    stock_qty = None
    try:
        stock_qty = parse_non_negative_int(stock_qty_raw, "Stock quantity")
    except ValueError as exc:
        errors.append(str(exc))

    reorder_level = None
    try:
        reorder_level = parse_non_negative_int(reorder_level_raw, "Reorder level")
    except ValueError as exc:
        errors.append(str(exc))

    expiry_date = None
    try:
        expiry_date = parse_optional_date(expiry_date_raw, "Expiry date")
    except ValueError as exc:
        errors.append(str(exc))

    supplier_id = None
    if not supplier_id_raw:
        errors.append("Please select a supplier.")
    else:
        try:
            supplier_id = int(supplier_id_raw)
        except ValueError:
            errors.append("Invalid supplier selected.")
        else:
            if db.session.get(Supplier, supplier_id) is None:
                errors.append("Selected supplier does not exist.")

    form_data = {
        "name": name,
        "category": category,
        "unit_price": unit_price_raw.strip(),
        "stock_qty": stock_qty_raw.strip(),
        "reorder_level": reorder_level_raw.strip(),
        "expiry_date": expiry_date_raw.strip(),
        "supplier_id": supplier_id_raw,
    }
    clean_data = {
        "name": name,
        "category": category,
        "unit_price": unit_price,
        "stock_qty": stock_qty,
        "reorder_level": reorder_level,
        "expiry_date": expiry_date,
        "supplier_id": supplier_id,
    }
    return clean_data, form_data, errors


def _get_categories() -> list[str]:
    rows = (
        db.session.query(Product.category)
        .distinct()
        .order_by(Product.category.asc())
        .all()
    )
    return [r[0] for r in rows]


@products_bp.route("/")
@admin_required
def list_products():
    """Search and filter inventory products by name, category, and stock status."""
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    status = request.args.get("status", "active").strip()

    query = Product.query

    if q:
        query = query.filter(Product.name.ilike(f"%{q}%"))
    if category:
        query = query.filter(Product.category == category)

    today = date.today()
    soon_cutoff = today + timedelta(days=15)

    if status == "active":
        query = query.filter(Product.is_active.is_(True))
    elif status == "in_stock":
        query = query.filter(
            Product.is_active.is_(True),
            Product.stock_qty > Product.reorder_level,
            db.or_(Product.expiry_date.is_(None), Product.expiry_date >= today),
        )
    elif status == "low_stock":
        query = query.filter(
            Product.is_active.is_(True),
            Product.stock_qty <= Product.reorder_level,
        )
    elif status == "out_of_stock":
        query = query.filter(Product.is_active.is_(True), Product.stock_qty == 0)
    elif status == "expired":
        query = query.filter(
            Product.is_active.is_(True),
            Product.expiry_date.isnot(None),
            Product.expiry_date < today,
        )
    elif status == "expiring_soon":
        query = query.filter(
            Product.is_active.is_(True),
            Product.expiry_date.isnot(None),
            Product.expiry_date >= today,
            Product.expiry_date <= soon_cutoff,
        )
    elif status == "inactive":
        query = query.filter(Product.is_active.is_(False))
    # "all" shows both active and inactive products

    products = query.order_by(Product.is_active.desc(), Product.name.asc()).all()
    categories = _get_categories()

    return render_template(
        "products/list.html",
        products=products,
        categories=categories,
        q=q,
        selected_category=category,
        selected_status=status,
    )


@products_bp.route("/new", methods=["GET", "POST"])
@admin_required
def create_product():
    """Add a new product to inventory."""
    suppliers = Supplier.query.order_by(Supplier.name.asc()).all()
    categories = _get_categories()

    if request.method == "POST":
        clean_data, form_data, errors = _validate_product_form(request.form)
        if errors:
            for err in errors:
                flash(err, "danger")
            return (
                render_template(
                    "products/form.html",
                    product=None,
                    form_data=form_data,
                    suppliers=suppliers,
                    categories=categories,
                ),
                400,
            )

        product = Product(**clean_data, is_active=True)
        db.session.add(product)
        db.session.commit()
        flash(f"Product '{product.name}' added to inventory.", "success")
        return redirect(url_for("products.list_products"))

    return render_template(
        "products/form.html",
        product=None,
        form_data={"reorder_level": "10"},
        suppliers=suppliers,
        categories=categories,
    )


@products_bp.route("/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_product(product_id: int):
    """Edit product details, pricing, stock, reorder level, or expiry date."""
    product = db.session.get(Product, product_id)
    if product is None:
        return render_template("errors/404.html"), 404

    suppliers = Supplier.query.order_by(Supplier.name.asc()).all()
    categories = _get_categories()

    if request.method == "POST":
        clean_data, form_data, errors = _validate_product_form(request.form)
        if errors:
            for err in errors:
                flash(err, "danger")
            return (
                render_template(
                    "products/form.html",
                    product=product,
                    form_data=form_data,
                    suppliers=suppliers,
                    categories=categories,
                ),
                400,
            )

        product.name = clean_data["name"]
        product.category = clean_data["category"]
        product.unit_price = clean_data["unit_price"]
        product.stock_qty = clean_data["stock_qty"]
        product.reorder_level = clean_data["reorder_level"]
        product.expiry_date = clean_data["expiry_date"]
        product.supplier_id = clean_data["supplier_id"]
        db.session.commit()
        flash(f"Product '{product.name}' updated.", "success")
        return redirect(url_for("products.list_products"))

    form_data = {
        "name": product.name,
        "category": product.category,
        "unit_price": f"{product.unit_price:.2f}",
        "stock_qty": str(product.stock_qty),
        "reorder_level": str(product.reorder_level),
        "expiry_date": product.expiry_date.strftime("%Y-%m-%d") if product.expiry_date else "",
        "supplier_id": str(product.supplier_id),
    }
    return render_template(
        "products/form.html",
        product=product,
        form_data=form_data,
        suppliers=suppliers,
        categories=categories,
    )


@products_bp.route("/<int:product_id>/delete", methods=["POST"])
@admin_required
def delete_product(product_id: int):
    """Soft-delete a product by marking is_active = False.

    Historical sales referencing this product remain completely intact.
    """
    product = db.session.get(Product, product_id)
    if product is None:
        return render_template("errors/404.html"), 404

    product.is_active = False
    db.session.commit()
    flash(
        f"'{product.name}' was deactivated (hidden from billing, past sales preserved).",
        "info",
    )
    return redirect(url_for("products.list_products"))


@products_bp.route("/<int:product_id>/restore", methods=["POST"])
@admin_required
def restore_product(product_id: int):
    """Reactivate a previously deactivated product."""
    product = db.session.get(Product, product_id)
    if product is None:
        return render_template("errors/404.html"), 404

    product.is_active = True
    db.session.commit()
    flash(f"'{product.name}' is active again.", "success")
    return redirect(url_for("products.list_products", status="active"))


@products_bp.route("/import", methods=["GET", "POST"])
@admin_required
def import_csv():
    """Bulk-import products from a CSV file with all-or-nothing validation."""
    errors = []
    if request.method == "POST":
        uploaded = request.files.get("csv_file")
        if not uploaded or not uploaded.filename:
            errors = ["Please choose a CSV file to upload."]
            return render_template("products/import_csv.html", errors=errors), 400

        if not uploaded.filename.lower().endswith(".csv"):
            errors = ["Only .csv files are supported."]
            return render_template("products/import_csv.html", errors=errors), 400

        try:
            raw_bytes = uploaded.read()
            csv_text = raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            errors = ["Could not read file as UTF-8 text. Please save your CSV in UTF-8 format."]
            return render_template("products/import_csv.html", errors=errors), 400

        suppliers = Supplier.query.all()
        supplier_lookup = {s.name.strip().lower(): s.supplier_id for s in suppliers}

        valid_rows, errors = validate_products_csv(csv_text, supplier_lookup)
        if errors:
            return render_template("products/import_csv.html", errors=errors), 400

        # Atomic batch insert: if any DB constraint fails, roll back everything.
        try:
            for row in valid_rows:
                db.session.add(Product(**row, is_active=True))
            db.session.commit()
        except Exception:
            db.session.rollback()
            errors = ["Database error while saving products. Nothing was imported."]
            return render_template("products/import_csv.html", errors=errors), 500

        flash(f"Successfully imported {len(valid_rows)} product(s) from CSV!", "success")
        return redirect(url_for("products.list_products"))

    return render_template("products/import_csv.html", errors=errors)


@products_bp.route("/import/sample")
@admin_required
def download_sample_csv():
    """Serve a ready-to-use sample CSV file matching the import specification."""
    if SAMPLE_CSV_PATH.exists():
        return send_file(
            SAMPLE_CSV_PATH,
            mimetype="text/csv",
            as_attachment=True,
            download_name="products_sample.csv",
        )
    # Fallback generated dynamically if file is missing
    supplier = Supplier.query.order_by(Supplier.name.asc()).first()
    sname = supplier.name if supplier else "FreshFarm Produce"
    content = (
        "name,category,unit_price,stock_qty,reorder_level,expiry_date,supplier_name\n"
        f"Organic Brown Eggs (12 pcs),Dairy,115.00,40,10,{(date.today() + timedelta(days=20)).isoformat()},{sname}\n"
        f"GreenLeaf Sea Salt (1 kg),Spices & Oils,42.50,60,15,,{sname}\n"
    )
    return Response(
        content,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=products_sample.csv"},
    )
