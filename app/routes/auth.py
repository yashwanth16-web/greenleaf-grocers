"""Authentication routes: login, logout, and role-based home redirect."""

from urllib.parse import urlparse

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.models.user import User

auth_bp = Blueprint("auth", __name__)


def _is_safe_next_url(target: str | None) -> bool:
    """Prevent open-redirect attacks by ensuring next URL stays on this host."""
    if not target:
        return False
    parsed = urlparse(target)
    return parsed.scheme == "" and parsed.netloc == "" and target.startswith("/")


@auth_bp.route("/")
def index():
    """Send visitors to their dashboard or the login page."""
    if current_user.is_authenticated:
        if current_user.is_admin:
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("billing.cashier_dashboard"))
    return redirect(url_for("auth.login"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate staff using hashed passwords."""
    if current_user.is_authenticated:
        if current_user.is_admin:
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("billing.cashier_dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            flash("Please enter both your username and password.", "danger")
            return render_template("auth/login.html", username=username), 400

        user = User.query.filter_by(username=username).first()
        if user is None or not user.check_password(password):
            flash("Invalid username or password. Please try again.", "danger")
            return render_template("auth/login.html", username=username), 401

        login_user(user)
        flash(f"Welcome back, {user.username}!", "success")

        next_page = request.args.get("next") or request.form.get("next")
        if _is_safe_next_url(next_page):
            return redirect(next_page)

        if user.is_admin:
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("billing.cashier_dashboard"))

    return render_template("auth/login.html", username="")


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    """End the user's session securely via POST (CSRF-protected)."""
    logout_user()
    flash("You have been logged out safely.", "info")
    return redirect(url_for("auth.login"))
