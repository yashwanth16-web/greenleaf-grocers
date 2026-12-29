"""CSV import validation, product soft-delete integrity, and reporting tests."""

from decimal import Decimal
import io

from app.database import db
from app.models.product import Product
from app.models.sale import Sale, SaleItem
from tests.conftest import login


def test_csv_import_errors_import_nothing(app, admin_client):
    bad_csv = (
        "name,category,unit_price,stock_qty,reorder_level,expiry_date,supplier_name\n"
        "Valid Honey,Spices & Oils,199.00,15,5,2027-06-01,FreshValley Farms\n"
        "Bad Price,Dairy,-10.00,10,5,2027-06-01,FreshValley Farms\n"
        "Bad Date,Dairy,50.00,10,5,15-06-2027,FreshValley Farms\n"
        "Unknown Supplier,Dairy,50.00,10,5,,No Such Vendor\n"
    )
    resp = admin_client.post(
        "/products/import",
        data={"csv_file": (io.BytesIO(bad_csv.encode("utf-8")), "bad.csv")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400
    assert b"Row 3" in resp.data
    assert b"Row 4" in resp.data
    assert b"Row 5" in resp.data

    with app.app_context():
        # All-or-nothing: even "Valid Honey" on row 2 must NOT have been saved!
        assert Product.query.filter_by(name="Valid Honey").first() is None
        assert Product.query.count() == 3


def test_csv_import_valid_succeeds(app, admin_client):
    good_csv = (
        "name,category,unit_price,stock_qty,reorder_level,expiry_date,supplier_name\n"
        "Organic Honey (500g),Spices & Oils,295.50,20,5,2027-09-10,FreshValley Farms\n"
        "Rock Salt (1kg),Spices & Oils,45.00,40,10,,freshvalley farms\n"
    )
    resp = admin_client.post(
        "/products/import",
        data={"csv_file": (io.BytesIO(good_csv.encode("utf-8")), "good.csv")},
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert resp.status_code == 302

    with app.app_context():
        honey = Product.query.filter_by(name="Organic Honey (500g)").first()
        salt = Product.query.filter_by(name="Rock Salt (1kg)").first()
        assert honey is not None and honey.unit_price == Decimal("295.50")
        assert salt is not None and salt.expiry_date is None
        assert Product.query.count() == 5


def test_product_soft_delete_keeps_sales_history(app, client):
    # Cashier sells 2 units of Basmati Rice
    login(client, "priya", "Cashier@123")
    with app.app_context():
        rice = Product.query.filter_by(name="Basmati Rice (1kg)").first()
        rice_id = rice.product_id

    bill_resp = client.post(
        "/billing/new",
        data={"product_id": [str(rice_id)], "quantity": ["2"], "discount": "0"},
    )
    assert bill_resp.status_code == 302

    # Admin soft-deletes Basmati Rice
    client.post("/logout")
    login(client, "admin", "Admin@123")
    del_resp = client.post(f"/products/{rice_id}/delete", follow_redirects=False)
    assert del_resp.status_code == 302

    with app.app_context():
        rice = db.session.get(Product, rice_id)
        assert rice is not None
        assert rice.is_active is False

        # Old sale and line item remain completely intact!
        sale = Sale.query.first()
        assert sale is not None
        item = SaleItem.query.filter_by(product_id=rice_id).first()
        assert item is not None
        assert item.quantity == 2
        assert item.price == Decimal("100.20")

    # Inactive product cannot be billed anymore
    client.post("/logout")
    login(client, "priya", "Cashier@123")
    blocked_resp = client.post(
        "/billing/new",
        data={"product_id": [str(rice_id)], "quantity": ["1"], "discount": "0"},
    )
    assert blocked_resp.status_code == 400
    assert b"inactive" in blocked_resp.data.lower()


def test_admin_product_validation_rejects_negative_price_and_stock(app, admin_client):
    with app.app_context():
        supplier_id = Product.query.first().supplier_id

    resp = admin_client.post(
        "/products/new",
        data={
            "name": "Bad Item",
            "category": "Dairy",
            "unit_price": "-12.50",
            "stock_qty": "-4",
            "reorder_level": "5",
            "expiry_date": "",
            "supplier_id": str(supplier_id),
        },
    )
    assert resp.status_code == 400
    assert b"greater than 0" in resp.data
    assert b"cannot be negative" in resp.data


def test_reports_page_and_csv_export(admin_client):
    resp = admin_client.get("/reports/?metric=quantity")
    assert resp.status_code == 200
    assert b"Stock Turnover Method" in resp.data

    exp = admin_client.get("/reports/export?type=sales")
    assert exp.status_code == 200
    assert "text/csv" in exp.mimetype
