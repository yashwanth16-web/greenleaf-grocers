"""Analytics reports, Plotly charts, and CSV export routes (admin-only)."""

import csv
from datetime import date, datetime, timedelta
import io

from flask import Blueprint, Response, flash, render_template, request

from app.database import db
from app.models.product import Product
from app.models.sale import Sale, SaleItem
from app.models.user import User
from app.reports.analytics import get_report_data
from app.reports.charts import (
    build_category_share_chart,
    build_daily_sales_chart,
    build_monthly_sales_chart,
    build_top_products_chart,
)
from app.utils.decorators import admin_required

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")


def _parse_date_range(args) -> tuple[date, date]:
    """Read start/end query params safely, defaulting to the last 30 days."""
    today = date.today()
    default_start = today - timedelta(days=29)

    start_raw = args.get("start", "").strip()
    end_raw = args.get("end", "").strip()

    try:
        start_date = datetime.strptime(start_raw, "%Y-%m-%d").date() if start_raw else default_start
    except ValueError:
        flash("Invalid start date. Showing the last 30 days instead.", "warning")
        start_date = default_start

    try:
        end_date = datetime.strptime(end_raw, "%Y-%m-%d").date() if end_raw else today
    except ValueError:
        flash("Invalid end date. Using today instead.", "warning")
        end_date = today

    if start_date > end_date:
        flash("Start date was after end date — dates have been swapped automatically.", "warning")
        start_date, end_date = end_date, start_date

    return start_date, end_date


@reports_bp.route("/")
@admin_required
def index():
    """Render full analytics dashboard with tables, charts, toggles, and alerts."""
    start_date, end_date = _parse_date_range(request.args)
    metric = request.args.get("metric", "revenue").strip().lower()
    if metric not in ("revenue", "quantity"):
        metric = "revenue"

    report = get_report_data(start_date, end_date)
    top_list = (
        report["top_by_quantity"] if metric == "quantity" else report["top_by_revenue"]
    )

    charts = {
        "daily": build_daily_sales_chart(report["daily_sales"], metric=metric),
        "monthly": build_monthly_sales_chart(report["monthly_sales"], metric=metric),
        "top_products": build_top_products_chart(top_list, metric=metric),
        "categories": build_category_share_chart(report["category_share"], metric=metric),
    }

    today = date.today()
    presets = {
        "7d": ((today - timedelta(days=6)).isoformat(), today.isoformat()),
        "30d": ((today - timedelta(days=29)).isoformat(), today.isoformat()),
        "90d": ((today - timedelta(days=89)).isoformat(), today.isoformat()),
        "180d": ((today - timedelta(days=179)).isoformat(), today.isoformat()),
    }

    return render_template(
        "reports/index.html",
        report=report,
        charts=charts,
        metric=metric,
        presets=presets,
        top_active=top_list,
    )


@reports_bp.route("/export")
@admin_required
def export_csv():
    """Export sales or report data for the selected date range as CSV."""
    start_date, end_date = _parse_date_range(request.args)
    report_type = request.args.get("type", "sales").strip().lower()

    output = io.StringIO()
    writer = csv.writer(output)
    filename = f"greenleaf_{report_type}_{start_date}_{end_date}.csv"

    if report_type == "daily":
        report = get_report_data(start_date, end_date)
        writer.writerow(["Date", "Bills", "Units Sold", "Revenue (INR)"])
        for row in report["daily_sales"]:
            writer.writerow([row["date"], row["bill_count"], row["units_sold"], f"{row['revenue']:.2f}"])
    elif report_type == "monthly":
        report = get_report_data(start_date, end_date)
        writer.writerow(["Month", "Bills", "Units Sold", "Revenue (INR)"])
        for row in report["monthly_sales"]:
            writer.writerow([row["month"], row["bill_count"], row["units_sold"], f"{row['revenue']:.2f}"])
    elif report_type == "top_products":
        report = get_report_data(start_date, end_date)
        writer.writerow(["Rank", "Product", "Category", "Units Sold", "Gross Revenue (INR)"])
        for idx, row in enumerate(report["top_by_revenue"], start=1):
            writer.writerow([idx, row["name"], row["category"], row["units_sold"], f"{row['revenue']:.2f}"])
    elif report_type == "categories":
        report = get_report_data(start_date, end_date)
        writer.writerow(["Category", "Units Sold", "Gross Revenue (INR)", "Revenue Share (%)", "Qty Share (%)"])
        for row in report["category_share"]:
            writer.writerow([
                row["category"],
                row["units_sold"],
                f"{row['revenue']:.2f}",
                row["revenue_share_pct"],
                row["qty_share_pct"],
            ])
    elif report_type == "low_stock":
        report = get_report_data(start_date, end_date)
        writer.writerow(["Product", "Category", "Supplier", "Stock Qty", "Reorder Level", "Expiry Date"])
        for p in report["alerts"]["low_stock"]:
            writer.writerow([
                p.name,
                p.category,
                p.supplier.name if p.supplier else "",
                p.stock_qty,
                p.reorder_level,
                p.expiry_date.isoformat() if p.expiry_date else "",
            ])
    else:
        # Full itemized sales CSV
        rows = (
            db.session.query(Sale, SaleItem, Product, User)
            .join(SaleItem, Sale.sale_id == SaleItem.sale_id)
            .join(Product, SaleItem.product_id == Product.product_id)
            .join(User, Sale.user_id == User.user_id)
            .filter(Sale.sale_date >= start_date, Sale.sale_date <= end_date)
            .order_by(Sale.sale_date.asc(), Sale.sale_id.asc())
            .all()
        )
        writer.writerow([
            "Invoice No",
            "Date",
            "Time",
            "Cashier",
            "Product",
            "Category",
            "Quantity",
            "Unit Price (INR)",
            "Line Total (INR)",
            "Bill Discount (INR)",
            "Bill Total (INR)",
        ])
        for sale, item, product, user in rows:
            writer.writerow([
                sale.invoice_number,
                sale.sale_date.isoformat(),
                sale.sale_time.strftime("%H:%M:%S"),
                user.username,
                product.name,
                product.category,
                item.quantity,
                f"{item.price:.2f}",
                f"{item.line_total:.2f}",
                f"{sale.discount:.2f}",
                f"{sale.total_amount:.2f}",
            ])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
