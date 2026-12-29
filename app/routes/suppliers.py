"""Supplier management routes (admin-only)."""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError

from app.database import db
from app.models.supplier import Supplier
from app.utils.decorators import admin_required
from app.utils.validators import validate_email, validate_phone

suppliers_bp = Blueprint("suppliers", __name__, url_prefix="/suppliers")


def _validate_supplier_form(form, exclude_id: int | None = None):
    """Validate add/edit supplier form fields and return (clean_data, errors)."""
    name = form.get("name", "").strip()
    phone = form.get("phone", "").strip()
    email = form.get("email", "").strip()
    errors = []

    if not name:
        errors.append("Supplier name is required.")
    elif len(name) > 120:
        errors.append("Supplier name must be 120 characters or fewer.")
    else:
        existing = Supplier.query.filter(db.func.lower(Supplier.name) == name.lower()).first()
        if existing and existing.supplier_id != exclude_id:
            errors.append(f"A supplier named '{name}' already exists.")

    if not phone:
        errors.append("Phone number is required.")
    elif not validate_phone(phone):
        errors.append("Enter a valid phone number (7–20 digits, spaces, +, -, or parentheses).")

    if not email:
        errors.append("Email address is required.")
    elif not validate_email(email):
        errors.append("Enter a valid email address.")

    return {"name": name, "phone": phone, "email": email}, errors


@suppliers_bp.route("/")
@admin_required
def list_suppliers():
    """List all suppliers ordered alphabetically."""
    suppliers = Supplier.query.order_by(Supplier.name.asc()).all()
    return render_template("suppliers/list.html", suppliers=suppliers)


@suppliers_bp.route("/new", methods=["GET", "POST"])
@admin_required
def create_supplier():
    """Create a new supplier."""
    if request.method == "POST":
        data, errors = _validate_supplier_form(request.form)
        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("suppliers/form.html", supplier=None, form_data=data), 400

        supplier = Supplier(**data)
        db.session.add(supplier)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Could not save supplier because that name already exists.", "danger")
            return render_template("suppliers/form.html", supplier=None, form_data=data), 400

        flash(f"Supplier '{supplier.name}' added successfully.", "success")
        return redirect(url_for("suppliers.list_suppliers"))

    return render_template("suppliers/form.html", supplier=None, form_data={})


@suppliers_bp.route("/<int:supplier_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_supplier(supplier_id: int):
    """Edit an existing supplier's contact details."""
    supplier = db.session.get(Supplier, supplier_id)
    if supplier is None:
        return render_template("errors/404.html"), 404

    if request.method == "POST":
        data, errors = _validate_supplier_form(request.form, exclude_id=supplier.supplier_id)
        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("suppliers/form.html", supplier=supplier, form_data=data), 400

        supplier.name = data["name"]
        supplier.phone = data["phone"]
        supplier.email = data["email"]
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Could not update supplier due to a duplicate name.", "danger")
            return render_template("suppliers/form.html", supplier=supplier, form_data=data), 400

        flash(f"Supplier '{supplier.name}' updated.", "success")
        return redirect(url_for("suppliers.list_suppliers"))

    form_data = {"name": supplier.name, "phone": supplier.phone, "email": supplier.email}
    return render_template("suppliers/form.html", supplier=supplier, form_data=form_data)
