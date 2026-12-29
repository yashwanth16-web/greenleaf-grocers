"""Admin dashboard route showing KPIs, today's bills, and inventory alerts."""

from flask import Blueprint, render_template

from app.reports.analytics import get_today_admin_snapshot
from app.reports.charts import build_daily_sales_chart
from app.utils.decorators import admin_required

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    """Render the admin overview with KPIs, today's bills, and alerts."""
    snapshot = get_today_admin_snapshot()
    trend_chart = build_daily_sales_chart(snapshot["daily_sales"], metric="revenue")
    return render_template(
        "admin/dashboard.html",
        snapshot=snapshot,
        trend_chart=trend_chart,
    )
