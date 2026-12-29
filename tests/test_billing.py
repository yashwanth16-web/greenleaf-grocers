"""Billing business rules, money precision, atomic stock rollback, and bill access tests."""

from decimal import Decimal

from app.database import db
from app.models.product import Product
from app.models.sale import Sale
from tests.conftest import login


def test_bill_total_exact_decimal_and_stock_deduction(app, cashier_client):
    with app.app_context():
        milk = Product.query.filter_by(name="Fresh Milk (1L)").first()
        rice = Product.query.filter_by(name="Basmati Rice (1kg)").first()
        milk_id, rice_id = milk.product_id, rice.product_id

    # 2 * 50.10 = 100.20; 1 * 100.20 = 100.20 -> subtotal = 200.40; discount = 10.40 -> total = 190.00
    resp = cashier_client.post(
        "/billing/new",
        data={
            "product_id": [str(milk_id), str(rice_id)],
            "quantity": ["2", "1"],
            "discount": "10.40",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302

    with app.app_context():
        sale = Sale.query.first()
        assert sale is not None
        assert sale.subtotal == Decimal("200.40")
        assert sale.discount == Decimal("10.40")
        assert sale.total_amount == Decimal("190.00")

        # Verify stock deducted
        assert db.session.get(Product, milk_id).stock_qty == 8
        assert db.session.get(Product, rice_id).stock_qty == 4

        # Verify price snapshot stored on SaleItem
        price_map = {i.product_id: i.price for i in sale.items}
        assert price_map[milk_id] == Decimal("50.10")
        assert price_map[rice_id] == Decimal("100.20")


def test_discount_above_subtotal_and_negative_rejected(app, cashier_client):
    with app.app_context():
        milk = Product.query.filter_by(name="Fresh Milk (1L)").first()
        milk_id = milk.product_id

    # Excess discount (bill = 50.10, discount = 60.00)
    resp = cashier_client.post(
        "/billing/new",
        data={"product_id": [str(milk_id)], "quantity": ["1"], "discount": "60.00"},
    )
    assert resp.status_code == 400
    assert b"cannot exceed the bill subtotal" in resp.data

    # Negative discount
    resp_neg = cashier_client.post(
        "/billing/new",
        data={"product_id": [str(milk_id)], "quantity": ["1"], "discount": "-5"},
    )
    assert resp_neg.status_code == 400
    assert b"cannot be negative" in resp_neg.data

    with app.app_context():
        assert Sale.query.count() == 0
        assert db.session.get(Product, milk_id).stock_qty == 10


def test_overselling_rolls_back_entire_transaction(app, cashier_client):
    with app.app_context():
        milk = Product.query.filter_by(name="Fresh Milk (1L)").first()
        rice = Product.query.filter_by(name="Basmati Rice (1kg)").first()
        milk_id, rice_id = milk.product_id, rice.product_id

    # Item 1 (milk qty 2) is valid, Item 2 (rice qty 99 > stock 5) fails -> NOTHING saved!
    resp = cashier_client.post(
        "/billing/new",
        data={
            "product_id": [str(milk_id), str(rice_id)],
            "quantity": ["2", "99"],
            "discount": "0",
        },
    )
    assert resp.status_code == 400
    assert b"Insufficient stock" in resp.data

    with app.app_context():
        assert Sale.query.count() == 0
        assert db.session.get(Product, milk_id).stock_qty == 10  # Rolled back!
        assert db.session.get(Product, rice_id).stock_qty == 5


def test_negative_and_zero_quantity_rejected(app, cashier_client):
    with app.app_context():
        milk_id = Product.query.filter_by(name="Fresh Milk (1L)").first().product_id

    for bad_qty in ["0", "-3", "1.5", "abc"]:
        resp = cashier_client.post(
            "/billing/new",
            data={"product_id": [str(milk_id)], "quantity": [bad_qty], "discount": "0"},
        )
        assert resp.status_code == 400

    with app.app_context():
        assert Sale.query.count() == 0
        assert db.session.get(Product, milk_id).stock_qty == 10


def test_expired_product_cannot_be_billed(app, cashier_client):
    with app.app_context():
        expired = Product.query.filter_by(name="Expired Yogurt").first()
        expired_id = expired.product_id

    resp = cashier_client.post(
        "/billing/new",
        data={"product_id": [str(expired_id)], "quantity": ["1"], "discount": "0"},
    )
    assert resp.status_code == 400
    assert b"expired" in resp.data.lower()

    with app.app_context():
        assert Sale.query.count() == 0
        assert db.session.get(Product, expired_id).stock_qty == 8


def test_bill_view_access_and_pdf_csv_downloads(app, client):
    # Priya creates a bill
    login(client, "priya", "Cashier@123")
    with app.app_context():
        milk_id = Product.query.filter_by(name="Fresh Milk (1L)").first().product_id
    resp = client.post(
        "/billing/new",
        data={"product_id": [str(milk_id)], "quantity": ["1"], "discount": "0"},
    )
    assert resp.status_code == 302
    with app.app_context():
        sale_id = Sale.query.first().sale_id

    # Priya can view PDF & CSV of her own bill
    assert client.get(f"/billing/{sale_id}").status_code == 200
    pdf_resp = client.get(f"/billing/{sale_id}/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.mimetype == "application/pdf"
    assert pdf_resp.data.startswith(b"%PDF")

    csv_resp = client.get(f"/billing/{sale_id}/csv")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.mimetype

    # Arjun (another cashier) is blocked (403)
    client.post("/logout")
    login(client, "arjun", "Cashier@123")
    assert client.get(f"/billing/{sale_id}").status_code == 403
    assert client.get(f"/billing/{sale_id}/pdf").status_code == 403

    # Admin can view Priya's bill
    client.post("/logout")
    login(client, "admin", "Admin@123")
    assert client.get(f"/billing/{sale_id}").status_code == 200
