"""Authentication and role-based access control tests."""

from app.database import db
from app.models.user import User
from sqlalchemy.exc import IntegrityError
import pytest

from tests.conftest import login


def test_correct_login_redirects_by_role(client):
    resp_admin = login(client, "admin", "Admin@123")
    assert resp_admin.status_code == 302
    assert "/admin/dashboard" in resp_admin.headers["Location"]
    client.post("/logout")

    resp_cashier = login(client, "priya", "Cashier@123")
    assert resp_cashier.status_code == 302
    assert "/cashier/dashboard" in resp_cashier.headers["Location"]


def test_wrong_login_rejected(client):
    resp = login(client, "admin", "WrongPassword!")
    assert resp.status_code == 401
    assert b"Invalid username or password" in resp.data

    resp_unknown = login(client, "ghost_user", "Admin@123")
    assert resp_unknown.status_code == 401
    assert b"Invalid username or password" in resp_unknown.data


def test_cashier_blocked_from_admin_pages(cashier_client):
    admin_urls = [
        "/admin/dashboard",
        "/products/",
        "/products/new",
        "/products/import",
        "/suppliers/",
        "/suppliers/new",
        "/reports/",
        "/reports/export",
    ]
    for url in admin_urls:
        resp = cashier_client.get(url)
        assert resp.status_code == 403, f"Expected 403 for cashier on {url}, got {resp.status_code}"


def test_unauthenticated_user_redirected_to_login(client):
    resp = client.get("/billing/new", follow_redirects=False)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_duplicate_username_constraint(app):
    with app.app_context():
        dup = User(username="admin", role="cashier")
        dup.set_password("Test@123")
        db.session.add(dup)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
