"""Pandas-based sales analytics, KPIs, and inventory alert queries.

All currency calculations inside aggregations use exact integer paise before
converting back to Decimal rupees, so totals never drift from rounding error.
"""

from datetime import date, timedelta
from decimal import Decimal

import pandas as pd

from app.database import db
from app.models.product import Product
from app.models.sale import Sale, SaleItem
from app.utils.money import ZERO, from_paise, to_decimal, to_paise


def _sales_dataframe(start_date: date, end_date: date) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load bills and line items between start_date and end_date (inclusive) into DataFrames."""
    sales_rows = (
        db.session.query(
            Sale.sale_id,
            Sale.sale_date,
            Sale.discount,
            Sale.total_amount,
        )
        .filter(Sale.sale_date >= start_date, Sale.sale_date <= end_date)
        .all()
    )

    if not sales_rows:
        empty_sales = pd.DataFrame(
            columns=["sale_id", "sale_date", "discount_paise", "total_paise"]
        )
        empty_items = pd.DataFrame(
            columns=[
                "sale_id",
                "sale_date",
                "product_id",
                "product_name",
                "category",
                "quantity",
                "line_paise",
            ]
        )
        return empty_sales, empty_items

    sales_df = pd.DataFrame(
        [
            {
                "sale_id": r.sale_id,
                "sale_date": pd.to_datetime(r.sale_date),
                "discount_paise": to_paise(r.discount),
                "total_paise": to_paise(r.total_amount),
            }
            for r in sales_rows
        ]
    )

    item_rows = (
        db.session.query(
            SaleItem.sale_id,
            Sale.sale_date,
            SaleItem.product_id,
            Product.name,
            Product.category,
            SaleItem.quantity,
            SaleItem.price,
        )
        .join(Sale, SaleItem.sale_id == Sale.sale_id)
        .join(Product, SaleItem.product_id == Product.product_id)
        .filter(Sale.sale_date >= start_date, Sale.sale_date <= end_date)
        .all()
    )

    if item_rows:
        items_df = pd.DataFrame(
            [
                {
                    "sale_id": r.sale_id,
                    "sale_date": pd.to_datetime(r.sale_date),
                    "product_id": r.product_id,
                    "product_name": r.name,
                    "category": r.category,
                    "quantity": int(r.quantity),
                    # Allocate exact line revenue in paise (note: bill discount is at bill level)
                    "line_paise": to_paise(r.price) * int(r.quantity),
                }
                for r in item_rows
            ]
        )
    else:
        items_df = pd.DataFrame(
            columns=[
                "sale_id",
                "sale_date",
                "product_id",
                "product_name",
                "category",
                "quantity",
                "line_paise",
            ]
        )

    return sales_df, items_df


def get_inventory_alerts(expiry_days: int = 15, slow_days: int = 30, slow_threshold: int = 5):
    """Return low-stock, expired, expiring-soon, and slow-moving active products."""
    today = date.today()
    expiry_cutoff = today + timedelta(days=expiry_days)
    slow_since = today - timedelta(days=slow_days)

    active_products = Product.query.filter_by(is_active=True).order_by(Product.name.asc()).all()

    low_stock = sorted(
        [p for p in active_products if p.stock_qty <= p.reorder_level],
        key=lambda p: (p.stock_qty, p.name.lower()),
    )
    expired = sorted(
        [p for p in active_products if p.expiry_date and p.expiry_date < today],
        key=lambda p: p.expiry_date,
    )
    expiring_soon = sorted(
        [
            p
            for p in active_products
            if p.expiry_date and today <= p.expiry_date <= expiry_cutoff
        ],
        key=lambda p: p.expiry_date,
    )

    # Calculate units sold per product in the last 30 days using SQL sum
    sold_rows = (
        db.session.query(SaleItem.product_id, db.func.sum(SaleItem.quantity))
        .join(Sale, SaleItem.sale_id == Sale.sale_id)
        .filter(Sale.sale_date >= slow_since, Sale.sale_date <= today)
        .group_by(SaleItem.product_id)
        .all()
    )
    sold_map = {pid: int(qty or 0) for pid, qty in sold_rows}

    slow_moving = []
    for p in active_products:
        qty_sold = sold_map.get(p.product_id, 0)
        if qty_sold < slow_threshold:
            slow_moving.append({"product": p, "units_sold_30d": qty_sold})
    slow_moving.sort(key=lambda row: (row["units_sold_30d"], row["product"].name.lower()))

    return {
        "low_stock": low_stock,
        "expired": expired,
        "expiring_soon": expiring_soon,
        "slow_moving": slow_moving,
        "expiry_days": expiry_days,
        "slow_days": slow_days,
        "slow_threshold": slow_threshold,
    }


def get_report_data(start_date: date, end_date: date) -> dict:
    """Compute all KPIs and report tables for the selected date range."""
    sales_df, items_df = _sales_dataframe(start_date, end_date)
    alerts = get_inventory_alerts()

    active_products = Product.query.filter_by(is_active=True).all()
    closing_stock = sum(p.stock_qty for p in active_products)

    # 1. Core KPIs
    total_bills = int(len(sales_df))
    total_revenue_paise = int(sales_df["total_paise"].sum()) if not sales_df.empty else 0
    total_discount_paise = int(sales_df["discount_paise"].sum()) if not sales_df.empty else 0
    total_revenue = from_paise(total_revenue_paise)
    total_discount = from_paise(total_discount_paise)
    total_units_sold = int(items_df["quantity"].sum()) if not items_df.empty else 0

    avg_bill_value = (
        to_decimal(total_revenue / Decimal(total_bills)) if total_bills > 0 else ZERO
    )

    # Stock turnover estimation method:
    # Since we store current stock snapshots (not daily stock ledgers), we estimate:
    #   opening_stock_estimate = closing_stock + units_sold_in_period
    #   estimated_avg_stock    = (opening_stock_estimate + closing_stock) / 2
    #                          = closing_stock + (units_sold_in_period / 2)
    opening_stock_estimate = closing_stock + total_units_sold
    estimated_avg_stock = (opening_stock_estimate + closing_stock) / 2.0
    stock_turnover = (
        round(total_units_sold / estimated_avg_stock, 2)
        if estimated_avg_stock > 0
        else 0.0
    )

    # 2. Daily sales summary
    daily_sales = []
    if not sales_df.empty:
        daily_grp = (
            sales_df.groupby(sales_df["sale_date"].dt.date)
            .agg(revenue_paise=("total_paise", "sum"), bill_count=("sale_id", "count"))
            .reset_index()
            .sort_values("sale_date")
        )
        units_by_day = {}
        if not items_df.empty:
            u_grp = items_df.groupby(items_df["sale_date"].dt.date)["quantity"].sum()
            units_by_day = {d: int(q) for d, q in u_grp.items()}

        for _, row in daily_grp.iterrows():
            d = row["sale_date"]
            rev = from_paise(int(row["revenue_paise"]))
            daily_sales.append(
                {
                    "date": d.strftime("%Y-%m-%d"),
                    "label": d.strftime("%d %b %Y"),
                    "revenue": rev,
                    "revenue_float": float(rev),
                    "bill_count": int(row["bill_count"]),
                    "units_sold": units_by_day.get(d, 0),
                }
            )

    # 3. Monthly sales trend
    monthly_sales = []
    if not sales_df.empty:
        sales_df["month"] = sales_df["sale_date"].dt.to_period("M").astype(str)
        m_grp = (
            sales_df.groupby("month")
            .agg(revenue_paise=("total_paise", "sum"), bill_count=("sale_id", "count"))
            .reset_index()
            .sort_values("month")
        )
        units_by_month = {}
        if not items_df.empty:
            items_df["month"] = items_df["sale_date"].dt.to_period("M").astype(str)
            mu_grp = items_df.groupby("month")["quantity"].sum()
            units_by_month = {m: int(q) for m, q in mu_grp.items()}

        for _, row in m_grp.iterrows():
            m = row["month"]
            rev = from_paise(int(row["revenue_paise"]))
            monthly_sales.append(
                {
                    "month": m,
                    "revenue": rev,
                    "revenue_float": float(rev),
                    "bill_count": int(row["bill_count"]),
                    "units_sold": units_by_month.get(m, 0),
                }
            )

    # 4. Top 10 products by revenue & by quantity
    top_by_revenue = []
    top_by_quantity = []
    if not items_df.empty:
        prod_grp = (
            items_df.groupby(["product_id", "product_name", "category"])
            .agg(revenue_paise=("line_paise", "sum"), units_sold=("quantity", "sum"))
            .reset_index()
        )
        for _, row in prod_grp.sort_values(
            ["revenue_paise", "units_sold"], ascending=False
        ).head(10).iterrows():
            rev = from_paise(int(row["revenue_paise"]))
            top_by_revenue.append(
                {
                    "product_id": int(row["product_id"]),
                    "name": row["product_name"],
                    "category": row["category"],
                    "revenue": rev,
                    "revenue_float": float(rev),
                    "units_sold": int(row["units_sold"]),
                }
            )
        for _, row in prod_grp.sort_values(
            ["units_sold", "revenue_paise"], ascending=False
        ).head(10).iterrows():
            rev = from_paise(int(row["revenue_paise"]))
            top_by_quantity.append(
                {
                    "product_id": int(row["product_id"]),
                    "name": row["product_name"],
                    "category": row["category"],
                    "revenue": rev,
                    "revenue_float": float(rev),
                    "units_sold": int(row["units_sold"]),
                }
            )

    # 5. Category-wise sales share
    category_share = []
    top_category_name = "—"
    top_category_share = 0.0
    if not items_df.empty:
        gross_paise = int(items_df["line_paise"].sum())
        gross_qty = int(items_df["quantity"].sum())
        cat_grp = (
            items_df.groupby("category")
            .agg(revenue_paise=("line_paise", "sum"), units_sold=("quantity", "sum"))
            .reset_index()
            .sort_values("revenue_paise", ascending=False)
        )
        for _, row in cat_grp.iterrows():
            rev_p = int(row["revenue_paise"])
            qty = int(row["units_sold"])
            rev = from_paise(rev_p)
            rev_pct = round((rev_p / gross_paise) * 100, 1) if gross_paise > 0 else 0.0
            qty_pct = round((qty / gross_qty) * 100, 1) if gross_qty > 0 else 0.0
            category_share.append(
                {
                    "category": row["category"],
                    "revenue": rev,
                    "revenue_float": float(rev),
                    "units_sold": qty,
                    "revenue_share_pct": rev_pct,
                    "qty_share_pct": qty_pct,
                }
            )
        if category_share:
            top_category_name = category_share[0]["category"]
            top_category_share = category_share[0]["revenue_share_pct"]

    return {
        "start_date": start_date,
        "end_date": end_date,
        "kpis": {
            "total_revenue": total_revenue,
            "total_discount": total_discount,
            "total_bills": total_bills,
            "total_units_sold": total_units_sold,
            "avg_bill_value": avg_bill_value,
            "stock_turnover": stock_turnover,
            "closing_stock": closing_stock,
            "opening_stock_estimate": opening_stock_estimate,
            "estimated_avg_stock": round(estimated_avg_stock, 1),
            "low_stock_count": len(alerts["low_stock"]),
            "top_category_name": top_category_name,
            "top_category_share": top_category_share,
        },
        "daily_sales": daily_sales,
        "monthly_sales": monthly_sales,
        "top_by_revenue": top_by_revenue,
        "top_by_quantity": top_by_quantity,
        "category_share": category_share,
        "alerts": alerts,
    }


def get_today_admin_snapshot() -> dict:
    """Quick snapshot for the Admin Dashboard landing page."""
    today = date.today()
    month_start = today - timedelta(days=29)
    report = get_report_data(month_start, today)

    today_sales = (
        Sale.query.filter_by(sale_date=today)
        .order_by(Sale.sale_time.desc())
        .all()
    )
    today_revenue_paise = sum(to_paise(s.total_amount) for s in today_sales)
    today_revenue = from_paise(today_revenue_paise)
    today_bills = len(today_sales)
    today_avg = (
        to_decimal(today_revenue / Decimal(today_bills)) if today_bills > 0 else ZERO
    )

    return {
        "today": today,
        "today_sales": today_sales,
        "today_revenue": today_revenue,
        "today_bills": today_bills,
        "today_avg_bill": today_avg,
        "kpis_30d": report["kpis"],
        "alerts": report["alerts"],
        "daily_sales": report["daily_sales"],
    }
