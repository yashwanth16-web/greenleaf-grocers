"""Pytest fixtures using an isolated temporary SQLite database.

Every test gets a clean database so tests never touch instance/greenleaf.db
and never leak rows into each other.
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app import create_app
from app.database import db
from app.models.product import Product
from app.models.supplier import Supplier
from app.models.user import User


@pytest.fixture()
def app():
    """Create a fresh Flask app configured for isolated testing."""
    application = create_app("testing")
    with application.app_context():
        db.drop_all()
        db.create_all()

        # Seed minimal baseline users, supplier, and products
        admin = User(username="admin", role="admin")
        admin.set_password("Admin@123")
        cashier1 = User(username="priya", role="cashier")
        cashier1.set_password("Cashier@123")
        cashier2 = User(username="arjun", role="cashier")
        cashier2.set_password("Cashier@123")

        supplier = Supplier(
            name="FreshValley Farms",
            phone="+91 98450 11223",
            email="orders@freshvalley.in",
        )
        db.session.add_all([admin, cashier1, cashier2, supplier])
        db.session.flush()

        p_milk = Product(
            name="Fresh Milk (1L)",
            category="Dairy",
            unit_price=Decimal("50.10"),
            stock_qty=10,
            reorder_level=3,
            expiry_date=date.today() + timedelta(days=5),
            supplier_id=supplier.supplier_id,
            is_active=True,
        )
        p_rice = Product(
            name="Basmati Rice (1kg)",
            category="Grains & Pulses",
            unit_price=Decimal("100.20"),
            stock_qty=5,
            reorder_level=2,
            expiry_date=None,
            supplier_id=supplier.supplier_id,
            is_active=True,
        )
        p_expired = Product(
            name="Expired Yogurt",
            category="Dairy",
            unit_price=Decimal("40.00"),
            stock_qty=8,
            reorder_level=2,
            expiry_date=date.today() - timedelta(days=3),
            supplier_id=supplier.supplier_id,
            is_active=True,
        )
        db.session.add_all([p_milk, p_rice, p_expired])
        db.session.commit()

        yield application

        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def login(client, username: str, password: str):
    return client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=False,
    )


@pytest.fixture()
def admin_client(client):
    resp = login(client, "admin", "Admin@123")
    assert resp.status_code == 302
    return client


@pytest.fixture()
def cashier_client(client):
    resp = login(client, "priya", "Cashier@123")
    assert resp.status_code == 302
    return client
