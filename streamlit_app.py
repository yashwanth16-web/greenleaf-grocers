"""GreenLeaf Grocers — Streamlit Cloud Entry Point.

This Streamlit interface reuses 100% of the existing Flask project's backend:
  - SQLAlchemy models & exact integer-paise MoneyType (`app/models/`, `app/database.py`)
  - Seed script (`seed_data.py`)
  - Business validation helpers (`app/utils/money.py`, `app/utils/validators.py`)
  - pandas analytics (`app/reports/analytics.py`)
  - ReportLab PDF invoice generator (`app/reports/pdf_bill.py`)

Run locally:
    streamlit run streamlit_app.py

Deploy on Streamlit Community Cloud:
    Main file path: streamlit_app.py
"""

from collections import OrderedDict
import csv
from datetime import date, datetime, timedelta
from decimal import Decimal
import io
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from sqlalchemy.exc import IntegrityError
import streamlit as st

from app import create_app
from app.database import db
from app.models.product import Product
from app.models.sale import Sale, SaleItem
from app.models.supplier import Supplier
from app.models.user import User
from app.reports.analytics import get_report_data, get_today_admin_snapshot
from app.reports.pdf_bill import generate_bill_pdf
from app.utils.money import ZERO, format_inr, from_paise, to_decimal, to_paise
from app.utils.validators import (
    parse_non_negative_decimal,
    parse_non_negative_int,
    parse_optional_date,
    parse_positive_price,
    validate_email,
    validate_phone,
    validate_products_csv,
)
from seed_data import seed as run_seed

# ---------- Page Setup & Theme ----------
st.set_page_config(
    page_title="GreenLeaf Grocers — Inventory & Sales",
    page_icon="🥬",
    layout="wide",
    initial_sidebar_state="expanded",
)

GREEN_PRIMARY = "#1B5E20"
GREEN_ACCENT = "#43A047"
GREEN_PALETTE = [
    "#1B5E20",
    "#2E7D32",
    "#43A047",
    "#66BB6A",
    "#81C784",
    "#F59E0B",
    "#0284C7",
    "#7C3AED",
]


@st.cache_resource
def get_flask_app():
    """Create one shared Flask app context and auto-seed if the SQLite DB is empty."""
    application = create_app("default")
    needs_seed = False
    with application.app_context():
        db.create_all()
        needs_seed = User.query.first() is None
    if needs_seed:
        run_seed(reset=False)
    return application


flask_app = get_flask_app()


def _bill_csv_bytes(sale: Sale) -> bytes:
    """Export one Sale bill to CSV bytes."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Invoice No",
            "Date",
            "Time",
            "Cashier",
            "Product",
            "Category",
            "Quantity",
            "Unit Price (INR)",
            "Line Total (INR)",
        ]
    )
    for item in sale.items:
        writer.writerow(
            [
                sale.invoice_number,
                sale.sale_date.isoformat(),
                sale.sale_time.strftime("%H:%M:%S"),
                sale.cashier.username,
                item.product.name if item.product else f"Product #{item.product_id}",
                item.product.category if item.product else "-",
                item.quantity,
                f"{item.price:.2f}",
                f"{item.line_total:.2f}",
            ]
        )
    writer.writerow([])
    writer.writerow(["", "", "", "", "", "", "", "Subtotal (INR)", f"{sale.subtotal:.2f}"])
    writer.writerow(["", "", "", "", "", "", "", "Discount (INR)", f"{sale.discount:.2f}"])
    writer.writerow(["", "", "", "", "", "", "", "Total Amount (INR)", f"{sale.total_amount:.2f}"])
    return output.getvalue().encode("utf-8")


def _df_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


def _build_daily_fig(daily_sales: list[dict], metric: str) -> go.Figure:
    fig = go.Figure()
    if not daily_sales:
        fig.add_annotation(text="No sales data for selected period", showarrow=False)
        fig.update_layout(height=300, xaxis={"visible": False}, yaxis={"visible": False})
        return fig
    dates = [r["date"] for r in daily_sales]
    if metric == "quantity":
        y = [r["units_sold"] for r in daily_sales]
        y_title, color = "Units Sold", "#0284C7"
        fill = "rgba(2, 132, 199, 0.12)"
        hover = "<b>%{x}</b><br>Units: %{y}<br>Bills: %{customdata}<extra></extra>"
    else:
        y = [r["revenue_float"] for r in daily_sales]
        y_title, color = "Revenue (₹)", GREEN_PRIMARY
        fill = "rgba(46, 125, 50, 0.12)"
        hover = "<b>%{x}</b><br>Revenue: ₹%{y:,.2f}<br>Bills: %{customdata}<extra></extra>"
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=y,
            mode="lines+markers",
            line={"color": color, "width": 2.5},
            fill="tozeroy",
            fillcolor=fill,
            customdata=[r["bill_count"] for r in daily_sales],
            hovertemplate=hover,
        )
    )
    fig.update_layout(
        height=320,
        margin={"l": 40, "r": 16, "t": 20, "b": 36},
        yaxis_title=y_title,
        xaxis_title="Date",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def _build_monthly_fig(monthly_sales: list[dict], metric: str) -> go.Figure:
    fig = go.Figure()
    if not monthly_sales:
        fig.add_annotation(text="No sales data for selected period", showarrow=False)
        fig.update_layout(height=300, xaxis={"visible": False}, yaxis={"visible": False})
        return fig
    months = [r["month"] for r in monthly_sales]
    if metric == "quantity":
        y = [r["units_sold"] for r in monthly_sales]
        y_title, color = "Units Sold", "#0284C7"
        hover = "<b>%{x}</b><br>Units: %{y}<br>Bills: %{customdata}<extra></extra>"
    else:
        y = [r["revenue_float"] for r in monthly_sales]
        y_title, color = "Revenue (₹)", GREEN_ACCENT
        hover = "<b>%{x}</b><br>Revenue: ₹%{y:,.2f}<br>Bills: %{customdata}<extra></extra>"
    fig.add_trace(
        go.Bar(
            x=months,
            y=y,
            marker_color=color,
            customdata=[r["bill_count"] for r in monthly_sales],
            hovertemplate=hover,
        )
    )
    fig.update_layout(
        height=320,
        margin={"l": 40, "r": 16, "t": 20, "b": 36},
        yaxis_title=y_title,
        xaxis_title="Month",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def _build_top_fig(top_products: list[dict], metric: str) -> go.Figure:
    fig = go.Figure()
    if not top_products:
        fig.add_annotation(text="No product sales in selected period", showarrow=False)
        fig.update_layout(height=320, xaxis={"visible": False}, yaxis={"visible": False})
        return fig
    ordered = list(reversed(top_products))
    if metric == "quantity":
        vals = [r["units_sold"] for r in ordered]
        x_title, color = "Units Sold", "#0284C7"
        hover = "<b>%{y}</b><br>Units: %{x}<extra></extra>"
    else:
        vals = [r["revenue_float"] for r in ordered]
        x_title, color = "Gross Revenue (₹)", GREEN_PRIMARY
        hover = "<b>%{y}</b><br>Revenue: ₹%{x:,.2f}<extra></extra>"
    fig.add_trace(
        go.Bar(
            x=vals,
            y=[r["name"] for r in ordered],
            orientation="h",
            marker_color=color,
            hovertemplate=hover,
        )
    )
    fig.update_layout(
        height=360,
        margin={"l": 160, "r": 20, "t": 16, "b": 36},
        xaxis_title=x_title,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def _build_category_fig(category_share: list[dict], metric: str) -> go.Figure:
    fig = go.Figure()
    if not category_share:
        fig.add_annotation(text="No category sales in selected period", showarrow=False)
        fig.update_layout(height=320, xaxis={"visible": False}, yaxis={"visible": False})
        return fig
    values = [
        r["units_sold"] if metric == "quantity" else r["revenue_float"]
        for r in category_share
    ]
    hover = (
        "<b>%{label}</b><br>Units: %{value}<br>Share: %{percent}<extra></extra>"
        if metric == "quantity"
        else "<b>%{label}</b><br>Revenue: ₹%{value:,.2f}<br>Share: %{percent}<extra></extra>"
    )
    fig.add_trace(
        go.Pie(
            labels=[r["category"] for r in category_share],
            values=values,
            hole=0.48,
            marker={"colors": GREEN_PALETTE[: len(category_share)]},
            hovertemplate=hover,
            textinfo="label+percent",
        )
    )
    fig.update_layout(
        height=360,
        margin={"l": 12, "r": 12, "t": 16, "b": 12},
        showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def _inject_styles():
    st.markdown(
        """
        <style>
        .gl-banner {
            background: linear-gradient(135deg, #164B1A 0%, #1B5E20 60%, #2E7D32 100%);
            color: #FFFFFF;
            padding: 1.25rem 1.5rem;
            border-radius: 14px;
            margin-bottom: 1.25rem;
        }
        .gl-banner h1, .gl-banner h2, .gl-banner p {
            color: #FFFFFF !important;
            margin: 0;
        }
        div[data-testid="stMetric"] {
            background: #FFFFFF;
            border: 1px solid #E2E8E0;
            border-radius: 12px;
            padding: 0.85rem 1rem;
            box-shadow: 0 2px 8px rgba(27, 94, 32, 0.05);
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _init_session():
    st.session_state.setdefault("user_id", None)
    st.session_state.setdefault("username", None)
    st.session_state.setdefault("role", None)
    st.session_state.setdefault("cart", {})  # {product_id: qty}
    st.session_state.setdefault("last_sale_id", None)


def render_login():
    _inject_styles()
    col_l, col_c, col_r = st.columns([1, 1.4, 1])
    with col_c:
        st.markdown(
            """
            <div class="gl-banner">
              <h2>🥬 GreenLeaf Grocers</h2>
              <p style="opacity:0.9;margin-top:0.35rem;">
                Inventory &amp; Sales Management System · Exact INR · Analytics Dashboard
              </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.form("login_form"):
            username = st.text_input("Username", placeholder="Enter username")
            password = st.text_input("Password", type="password", placeholder="Enter password")
            submitted = st.form_submit_button("Sign In", type="primary", use_container_width=True)

        if submitted:
            with flask_app.app_context():
                user = User.query.filter_by(username=username.strip()).first()
                if user is None or not user.check_password(password):
                    st.error("Invalid username or password. Please try again.")
                else:
                    st.session_state["user_id"] = user.user_id
                    st.session_state["username"] = user.username
                    st.session_state["role"] = user.role
                    st.session_state["cart"] = {}
                    st.session_state["last_sale_id"] = None
                    st.rerun()

        with st.expander("Demo Accounts (seeded automatically)", expanded=True):
            st.markdown(
                """
                | Role | Username | Password |
                |---|---|---|
                | **Admin** | `admin` | `Admin@123` |
                | **Cashier** | `priya` | `Cashier@123` |
                | **Cashier** | `arjun` | `Cashier@123` |
                """
            )
            st.caption(
                "Note: This Streamlit deployment reuses the exact same SQLAlchemy database, "
                "money rules, validation, PDF billing, and pandas analytics as the Flask app in this repo."
            )


def render_bill_receipt(sale_id: int, current_user_id: int, is_admin: bool):
    """Display an invoice with PDF & CSV downloads (owner cashier or admin only)."""
    with flask_app.app_context():
        sale = db.session.get(Sale, sale_id)
        if sale is None:
            st.error("Bill not found.")
            return
        if not is_admin and sale.user_id != current_user_id:
            st.error("403 Forbidden: You can only view bills you created.")
            return

        st.markdown(f"### Invoice `{sale.invoice_number}`")
        meta1, meta2, meta3, meta4 = st.columns(4)
        meta1.metric("Date", sale.sale_date.strftime("%d %b %Y"))
        meta2.metric("Time", sale.sale_time.strftime("%I:%M %p"))
        meta3.metric("Cashier", sale.cashier.username)
        meta4.metric("Grand Total", format_inr(sale.total_amount))

        rows = [
            {
                "Product": i.product.name if i.product else f"Product #{i.product_id}",
                "Category": i.product.category if i.product else "—",
                "Qty": i.quantity,
                "Unit Price": format_inr(i.price),
                "Line Total": format_inr(i.line_total),
            }
            for i in sale.items
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

        t1, t2, t3 = st.columns(3)
        t1.write(f"**Subtotal:** {format_inr(sale.subtotal)}")
        t2.write(f"**Discount:** − {format_inr(sale.discount)}")
        t3.write(f"**Grand Total:** {format_inr(sale.total_amount)}")

        pdf_bytes = generate_bill_pdf(sale, flask_app.config)
        csv_bytes = _bill_csv_bytes(sale)
        d1, d2 = st.columns(2)
        d1.download_button(
            "Download PDF Invoice",
            data=pdf_bytes,
            file_name=f"{sale.invoice_number}.pdf",
            mime="application/pdf",
            type="primary",
            use_container_width=True,
            key=f"pdf_{sale.sale_id}",
        )
        d2.download_button(
            "Download CSV Copy",
            data=csv_bytes,
            file_name=f"{sale.invoice_number}.csv",
            mime="text/csv",
            use_container_width=True,
            key=f"csv_{sale.sale_id}",
        )


def render_admin_dashboard():
    st.markdown(
        """<div class="gl-banner"><h2>Admin Dashboard</h2><p>Today's live snapshot &amp; 30-day rolling store KPIs</p></div>""",
        unsafe_allow_html=True,
    )
    with flask_app.app_context():
        snap = get_today_admin_snapshot()

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Revenue (30d)", format_inr(snap["kpis_30d"]["total_revenue"]), f"Today: {format_inr(snap['today_revenue'])}")
        c2.metric("Avg Bill Value", format_inr(snap["kpis_30d"]["avg_bill_value"]), f"{snap['kpis_30d']['total_bills']} bills")
        c3.metric("Stock Turnover", f"{snap['kpis_30d']['stock_turnover']}×", f"{snap['kpis_30d']['total_units_sold']} units sold")
        c4.metric("Low Stock Items", snap["kpis_30d"]["low_stock_count"])
        c5.metric("Top Category", f"{snap['kpis_30d']['top_category_share']}%", snap["kpis_30d"]["top_category_name"])

        left, right = st.columns([2, 1])
        with left:
            st.subheader("Daily Revenue (Last 30 Days)")
            st.plotly_chart(_build_daily_fig(snap["daily_sales"], "revenue"), use_container_width=True)
        with right:
            st.subheader("Inventory Alerts")
            st.error(f"**Expired Products:** {len(snap['alerts']['expired'])} (blocked from billing)")
            st.warning(f"**Expiring Within 15 Days:** {len(snap['alerts']['expiring_soon'])}")
            st.info(f"**Low / Out of Stock:** {len(snap['alerts']['low_stock'])}")
            st.info(f"**Slow-Moving (<5 units / 30d):** {len(snap['alerts']['slow_moving'])}")

        st.subheader(f"Today's Sales ({snap['today_bills']} bills · {format_inr(snap['today_revenue'])})")
        if snap["today_sales"]:
            rows = [
                {
                    "Invoice": s.invoice_number,
                    "Time": s.sale_time.strftime("%I:%M %p"),
                    "Cashier": s.cashier.username,
                    "Units": s.total_items,
                    "Discount": format_inr(s.discount),
                    "Total": format_inr(s.total_amount),
                }
                for s in snap["today_sales"]
            ]
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

            pick_map = {f"{s.invoice_number} — {format_inr(s.total_amount)} ({s.cashier.username})": s.sale_id for s in snap["today_sales"]}
            chosen = st.selectbox("Inspect / Download Today's Bill", list(pick_map.keys()))
            if chosen:
                render_bill_receipt(pick_map[chosen], st.session_state["user_id"], True)
        else:
            st.info("No bills recorded yet today.")


def render_cashier_dashboard():
    uid = st.session_state["user_id"]
    uname = st.session_state["username"]
    st.markdown(
        f"""<div class="gl-banner"><h2>Hello, {uname}!</h2><p>Your shift summary for {date.today().strftime('%A, %d %B %Y')}</p></div>""",
        unsafe_allow_html=True,
    )
    with flask_app.app_context():
        bills = (
            Sale.query.filter_by(user_id=uid, sale_date=date.today())
            .order_by(Sale.sale_time.desc())
            .all()
        )
        rev = from_paise(sum(to_paise(b.total_amount) for b in bills))
        units = sum(b.total_items for b in bills)

        c1, c2, c3 = st.columns(3)
        c1.metric("My Sales Today", format_inr(rev))
        c2.metric("Bills Completed", len(bills))
        c3.metric("Units Billed", units)

        st.subheader("My Bills for Today")
        if bills:
            rows = [
                {
                    "Invoice": b.invoice_number,
                    "Time": b.sale_time.strftime("%I:%M %p"),
                    "Units": b.total_items,
                    "Discount": format_inr(b.discount),
                    "Total": format_inr(b.total_amount),
                }
                for b in bills
            ]
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            pick_map = {f"{b.invoice_number} — {format_inr(b.total_amount)}": b.sale_id for b in bills}
            chosen = st.selectbox("View / Download Bill", list(pick_map.keys()))
            if chosen:
                render_bill_receipt(pick_map[chosen], uid, False)
        else:
            st.info("No bills created today yet. Open **POS Billing** from the sidebar to create one.")


def render_products():
    st.title("Products & Inventory")
    with flask_app.app_context():
        categories = sorted({r[0] for r in db.session.query(Product.category).distinct().all()})
        suppliers = Supplier.query.order_by(Supplier.name.asc()).all()
        supplier_opts = {s.name: s.supplier_id for s in suppliers}

        f1, f2, f3 = st.columns([2, 1, 1])
        search = f1.text_input("Search by name", placeholder="e.g. Milk, Rice, Apples")
        cat_filter = f2.selectbox("Category", ["All"] + categories)
        status_filter = f3.selectbox(
            "Stock Status",
            ["Active", "Healthy In Stock", "Low Stock", "Out of Stock", "Expiring Soon", "Expired", "Inactive", "All"],
        )

        products = Product.query.order_by(Product.is_active.desc(), Product.name.asc()).all()
        filtered = []
        for p in products:
            if search and search.lower() not in p.name.lower():
                continue
            if cat_filter != "All" and p.category != cat_filter:
                continue
            if status_filter == "Active" and not p.is_active:
                continue
            if status_filter == "Healthy In Stock" and p.stock_status != "In Stock":
                continue
            if status_filter == "Low Stock" and not p.is_low_stock:
                continue
            if status_filter == "Out of Stock" and (not p.is_active or p.stock_qty != 0):
                continue
            if status_filter == "Expiring Soon" and (not p.is_active or not p.is_expiring_soon):
                continue
            if status_filter == "Expired" and (not p.is_active or not p.is_expired):
                continue
            if status_filter == "Inactive" and p.is_active:
                continue
            filtered.append(p)

        rows = [
            {
                "ID": p.product_id,
                "Product": p.name,
                "Category": p.category,
                "Supplier": p.supplier.name if p.supplier else "—",
                "Price": format_inr(p.unit_price),
                "Stock": p.stock_qty,
                "Reorder": p.reorder_level,
                "Expiry": p.expiry_date.isoformat() if p.expiry_date else "—",
                "Status": p.stock_status,
            }
            for p in filtered
        ]
        st.caption(f"Showing {len(rows)} product(s)")
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

        tab_add, tab_edit, tab_toggle = st.tabs(["Add Product", "Edit Product", "Deactivate / Restore"])
        with tab_add:
            with st.form("add_product_form", clear_on_submit=True):
                c1, c2 = st.columns(2)
                name = c1.text_input("Product Name *")
                category = c2.text_input("Category *", placeholder="e.g. Dairy")
                c3, c4, c5 = st.columns(3)
                price_raw = c3.text_input("Unit Price (₹) *", value="50.00")
                stock_raw = c4.text_input("Stock Quantity *", value="20")
                reorder_raw = c5.text_input("Reorder Level *", value="10")
                c6, c7 = st.columns(2)
                sup_name = c6.selectbox("Supplier *", list(supplier_opts.keys()))
                exp_raw = c7.text_input("Expiry Date (YYYY-MM-DD, optional)", value="")
                if st.form_submit_button("Create Product", type="primary"):
                    errs = []
                    if not name.strip():
                        errs.append("Product name is required.")
                    if not category.strip():
                        errs.append("Category is required.")
                    try:
                        price = parse_positive_price(price_raw)
                    except ValueError as e:
                        errs.append(str(e))
                    try:
                        stock = parse_non_negative_int(stock_raw, "Stock quantity")
                    except ValueError as e:
                        errs.append(str(e))
                    try:
                        reorder = parse_non_negative_int(reorder_raw, "Reorder level")
                    except ValueError as e:
                        errs.append(str(e))
                    try:
                        exp_date = parse_optional_date(exp_raw)
                    except ValueError as e:
                        errs.append(str(e))
                    if errs:
                        for e in errs:
                            st.error(e)
                    else:
                        db.session.add(
                            Product(
                                name=name.strip(),
                                category=category.strip(),
                                unit_price=price,
                                stock_qty=stock,
                                reorder_level=reorder,
                                expiry_date=exp_date,
                                supplier_id=supplier_opts[sup_name],
                                is_active=True,
                            )
                        )
                        db.session.commit()
                        st.success(f"Added '{name.strip()}'!")
                        st.rerun()

        with tab_edit:
            prod_map = {f"{p.name} (#{p.product_id})": p for p in products}
            selected_label = st.selectbox("Select product to edit", list(prod_map.keys()))
            target = prod_map[selected_label]
            with st.form("edit_product_form"):
                c1, c2 = st.columns(2)
                e_name = c1.text_input("Name", value=target.name)
                e_cat = c2.text_input("Category", value=target.category)
                c3, c4, c5 = st.columns(3)
                e_price = c3.text_input("Unit Price (₹)", value=f"{target.unit_price:.2f}")
                e_stock = c4.text_input("Stock Qty", value=str(target.stock_qty))
                e_reorder = c5.text_input("Reorder Level", value=str(target.reorder_level))
                c6, c7 = st.columns(2)
                sup_names = list(supplier_opts.keys())
                cur_idx = sup_names.index(target.supplier.name) if target.supplier and target.supplier.name in sup_names else 0
                e_sup = c6.selectbox("Supplier", sup_names, index=cur_idx)
                e_exp = c7.text_input("Expiry (YYYY-MM-DD, optional)", value=target.expiry_date.isoformat() if target.expiry_date else "")
                if st.form_submit_button("Save Changes", type="primary"):
                    errs = []
                    if not e_name.strip() or not e_cat.strip():
                        errs.append("Name and category are required.")
                    try:
                        p_val = parse_positive_price(e_price)
                    except ValueError as e:
                        errs.append(str(e))
                    try:
                        s_val = parse_non_negative_int(e_stock, "Stock quantity")
                    except ValueError as e:
                        errs.append(str(e))
                    try:
                        r_val = parse_non_negative_int(e_reorder, "Reorder level")
                    except ValueError as e:
                        errs.append(str(e))
                    try:
                        ex_val = parse_optional_date(e_exp)
                    except ValueError as e:
                        errs.append(str(e))
                    if errs:
                        for e in errs:
                            st.error(e)
                    else:
                        target.name = e_name.strip()
                        target.category = e_cat.strip()
                        target.unit_price = p_val
                        target.stock_qty = s_val
                        target.reorder_level = r_val
                        target.expiry_date = ex_val
                        target.supplier_id = supplier_opts[e_sup]
                        db.session.commit()
                        st.success(f"Updated '{target.name}'.")
                        st.rerun()

        with tab_toggle:
            st.caption("Soft delete marks `is_active = False` so historical bills remain intact.")
            prod_map2 = {f"{p.name} — {'Active' if p.is_active else 'Inactive'} (#{p.product_id})": p for p in products}
            sel2 = st.selectbox("Select product", list(prod_map2.keys()), key="toggle_prod")
            p2 = prod_map2[sel2]
            btn_text = "Deactivate Product" if p2.is_active else "Restore Product"
            if st.button(btn_text):
                p2.is_active = not p2.is_active
                db.session.commit()
                st.success(f"'{p2.name}' is now {'active' if p2.is_active else 'inactive'}.")
                st.rerun()


def render_suppliers():
    st.title("Suppliers")
    with flask_app.app_context():
        suppliers = Supplier.query.order_by(Supplier.name.asc()).all()
        rows = [
            {
                "ID": s.supplier_id,
                "Name": s.name,
                "Phone": s.phone,
                "Email": s.email,
                "Active Products": s.active_product_count,
            }
            for s in suppliers
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

        tab_add, tab_edit = st.tabs(["Add Supplier", "Edit Supplier"])
        with tab_add:
            with st.form("add_sup_form", clear_on_submit=True):
                name = st.text_input("Supplier Name *")
                phone = st.text_input("Phone *", placeholder="+91 98450 12345")
                email = st.text_input("Email *", placeholder="orders@vendor.in")
                if st.form_submit_button("Add Supplier", type="primary"):
                    if not name.strip() or not validate_phone(phone) or not validate_email(email):
                        st.error("Please provide a valid name, phone number, and email.")
                    elif Supplier.query.filter(db.func.lower(Supplier.name) == name.strip().lower()).first():
                        st.error("A supplier with that name already exists.")
                    else:
                        db.session.add(Supplier(name=name.strip(), phone=phone.strip(), email=email.strip()))
                        db.session.commit()
                        st.success(f"Added supplier '{name.strip()}'.")
                        st.rerun()

        with tab_edit:
            sup_map = {f"{s.name} (#{s.supplier_id})": s for s in suppliers}
            sel = st.selectbox("Select supplier", list(sup_map.keys()))
            target = sup_map[sel]
            with st.form("edit_sup_form"):
                e_name = st.text_input("Name", value=target.name)
                e_phone = st.text_input("Phone", value=target.phone)
                e_email = st.text_input("Email", value=target.email)
                if st.form_submit_button("Save Changes", type="primary"):
                    if not e_name.strip() or not validate_phone(e_phone) or not validate_email(e_email):
                        st.error("Please provide valid name, phone, and email.")
                    else:
                        target.name = e_name.strip()
                        target.phone = e_phone.strip()
                        target.email = e_email.strip()
                        try:
                            db.session.commit()
                            st.success("Supplier updated.")
                            st.rerun()
                        except IntegrityError:
                            db.session.rollback()
                            st.error("Another supplier already uses that name.")


def render_pos_billing():
    st.title("Point of Sale — New Bill")
    st.caption("Expired and out-of-stock products are blocked. Saving a bill and reducing stock happen in one atomic transaction.")

    if st.session_state.get("last_sale_id"):
        with st.expander("Last Saved Invoice", expanded=True):
            render_bill_receipt(
                st.session_state["last_sale_id"],
                st.session_state["user_id"],
                st.session_state["role"] == "admin",
            )

    with flask_app.app_context():
        active_products = Product.query.filter_by(is_active=True).order_by(Product.name.asc()).all()
        prod_by_id = {p.product_id: p for p in active_products}
        categories = sorted({p.category for p in active_products})

        left, right = st.columns([1.4, 1])
        with left:
            c_q, c_cat = st.columns([1.5, 1])
            query = c_q.text_input("Search products", placeholder="Type product name...")
            cat = c_cat.selectbox("Category", ["All"] + categories, key="pos_cat")

            matches = [
                p
                for p in active_products
                if (not query or query.lower() in p.name.lower())
                and (cat == "All" or p.category == cat)
            ]

            st.caption(f"{len(matches)} product(s)")
            for p in matches[:40]:
                billable = (not p.is_expired) and p.stock_qty > 0
                badge = (
                    "🔴 Expired"
                    if p.is_expired
                    else ("🔴 Out of Stock" if p.stock_qty == 0 else (f"🟠 Low · {p.stock_qty}" if p.stock_qty <= p.reorder_level else f"🟢 Stock: {p.stock_qty}"))
                )
                rc1, rc2, rc3 = st.columns([2.3, 1.2, 0.8])
                rc1.markdown(f"**{p.name}**  \n<small>{p.category} · {badge}</small>", unsafe_allow_html=True)
                rc2.markdown(f"**{format_inr(p.unit_price)}**")
                if rc3.button("Add", key=f"add_{p.product_id}", disabled=not billable, use_container_width=True):
                    cart = st.session_state["cart"]
                    cur = cart.get(p.product_id, 0)
                    if cur >= p.stock_qty:
                        st.warning(f"Only {p.stock_qty} unit(s) of '{p.name}' available.")
                    else:
                        cart[p.product_id] = cur + 1
                        st.rerun()

        with right:
            st.subheader("Current Bill")
            cart = st.session_state["cart"]
            if not cart:
                st.info("Add products from the left panel to build a bill.")
                return

            subtotal = ZERO
            to_remove = []
            for pid, qty in list(cart.items()):
                prod = prod_by_id.get(pid)
                if not prod:
                    to_remove.append(pid)
                    continue
                new_qty = st.number_input(
                    f"{prod.name} ({format_inr(prod.unit_price)} each · max {prod.stock_qty})",
                    min_value=0,
                    max_value=max(prod.stock_qty, 1),
                    value=min(qty, max(prod.stock_qty, 1)),
                    step=1,
                    key=f"qty_{pid}",
                )
                if new_qty == 0:
                    to_remove.append(pid)
                else:
                    cart[pid] = int(new_qty)
                    subtotal = to_decimal(subtotal + to_decimal(prod.unit_price * int(new_qty)))

            for pid in to_remove:
                cart.pop(pid, None)
            if to_remove:
                st.rerun()

            discount_raw = st.text_input("Flat Discount (₹)", value="0.00")
            try:
                discount = parse_non_negative_decimal(discount_raw, "Discount")
            except ValueError as e:
                st.error(str(e))
                discount = None

            if discount is not None:
                if discount > subtotal:
                    st.error(f"Discount ({format_inr(discount)}) cannot exceed subtotal ({format_inr(subtotal)}).")
                else:
                    st.markdown("---")
                    st.write(f"**Subtotal:** {format_inr(subtotal)}")
                    st.write(f"**Discount:** − {format_inr(discount)}")
                    st.markdown(f"### Grand Total: {format_inr(to_decimal(subtotal - discount))}")

            b1, b2 = st.columns(2)
            if b1.button("Clear Cart", use_container_width=True):
                st.session_state["cart"] = {}
                st.rerun()

            if b2.button("Confirm & Save Bill", type="primary", use_container_width=True):
                try:
                    if discount is None:
                        raise ValueError("Enter a valid discount.")
                    merged = OrderedDict((pid, int(q)) for pid, q in cart.items() if q > 0)
                    if not merged:
                        raise ValueError("Cart is empty.")

                    check_subtotal = ZERO
                    items_to_save = []
                    today = date.today()
                    for pid, qty in merged.items():
                        prod = db.session.get(Product, pid)
                        if prod is None or not prod.is_active:
                            raise ValueError("Product is inactive or missing.")
                        if prod.expiry_date and prod.expiry_date < today:
                            raise ValueError(f"'{prod.name}' is expired and cannot be billed.")
                        if qty > prod.stock_qty:
                            raise ValueError(f"Insufficient stock for '{prod.name}'.")

                        updated = (
                            db.session.query(Product)
                            .filter(
                                Product.product_id == pid,
                                Product.is_active.is_(True),
                                Product.stock_qty >= qty,
                            )
                            .update({Product.stock_qty: Product.stock_qty - qty}, synchronize_session="fetch")
                        )
                        if updated != 1:
                            raise ValueError(f"Stock changed for '{prod.name}'. Please retry.")
                        check_subtotal = to_decimal(check_subtotal + to_decimal(prod.unit_price * qty))
                        items_to_save.append((pid, qty, to_decimal(prod.unit_price)))

                    if discount > check_subtotal:
                        raise ValueError(
                            f"Discount ({format_inr(discount)}) cannot exceed subtotal ({format_inr(check_subtotal)})."
                        )

                    now = datetime.now()
                    sale = Sale(
                        sale_date=now.date(),
                        sale_time=now.time().replace(microsecond=0),
                        user_id=st.session_state["user_id"],
                        discount=discount,
                        total_amount=to_decimal(check_subtotal - discount),
                    )
                    db.session.add(sale)
                    db.session.flush()
                    for pid, qty, price in items_to_save:
                        db.session.add(SaleItem(sale_id=sale.sale_id, product_id=pid, quantity=qty, price=price))
                    db.session.commit()

                    st.session_state["cart"] = {}
                    st.session_state["last_sale_id"] = sale.sale_id
                    st.success(f"Bill {sale.invoice_number} saved atomically!")
                    st.rerun()
                except (ValueError, IntegrityError) as exc:
                    db.session.rollback()
                    st.error(str(exc))


def render_reports():
    st.title("Sales & Inventory Analytics")
    today = date.today()
    c1, c2, c3, c4 = st.columns([1.2, 1.2, 1.2, 1.4])
    preset = c4.selectbox("Quick Range", ["Last 30 Days", "Last 7 Days", "Last 90 Days", "Last 6 Months", "Custom"])
    if preset == "Last 7 Days":
        start_default, end_default = today - timedelta(days=6), today
    elif preset == "Last 90 Days":
        start_default, end_default = today - timedelta(days=89), today
    elif preset == "Last 6 Months":
        start_default, end_default = today - timedelta(days=179), today
    else:
        start_default, end_default = today - timedelta(days=29), today

    start_date = c1.date_input("From Date", value=start_default)
    end_date = c2.date_input("To Date", value=end_default)
    metric_label = c3.radio("Metric", ["Revenue (₹)", "Quantity (Units)"], horizontal=True)
    metric = "quantity" if "Quantity" in metric_label else "revenue"

    if start_date > end_date:
        start_date, end_date = end_date, start_date
        st.warning("Start date was after end date — swapped automatically.")

    with flask_app.app_context():
        report = get_report_data(start_date, end_date)
        k = report["kpis"]
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Total Revenue", format_inr(k["total_revenue"]), f"Discounts: {format_inr(k['total_discount'])}")
        m2.metric("Avg Bill Value", format_inr(k["avg_bill_value"]), f"{k['total_bills']} bills")
        m3.metric("Stock Turnover", f"{k['stock_turnover']}×", f"{k['total_units_sold']} ÷ {k['estimated_avg_stock']}")
        m4.metric("Low Stock", k["low_stock_count"])
        m5.metric("Top Category", f"{k['top_category_share']}%", k["top_category_name"])

        st.caption(
            f"**Stock Turnover Formula:** `units_sold ÷ estimated_average_stock`, where "
            f"`opening_estimate = closing_stock ({k['closing_stock']}) + units_sold ({k['total_units_sold']})` "
            f"and `estimated_average_stock = (opening_estimate + closing_stock) ÷ 2`."
        )

        g1, g2 = st.columns([1.4, 1])
        with g1:
            st.subheader(f"Daily Sales ({metric_label})")
            st.plotly_chart(_build_daily_fig(report["daily_sales"], metric), use_container_width=True)
        with g2:
            st.subheader(f"Monthly Trend ({metric_label})")
            st.plotly_chart(_build_monthly_fig(report["monthly_sales"], metric), use_container_width=True)

        top_list = report["top_by_quantity"] if metric == "quantity" else report["top_by_revenue"]
        g3, g4 = st.columns([1.3, 1])
        with g3:
            st.subheader(f"Top 10 Products ({metric_label})")
            st.plotly_chart(_build_top_fig(top_list, metric), use_container_width=True)
        with g4:
            st.subheader(f"Category-Wise Share ({metric_label})")
            st.plotly_chart(_build_category_fig(report["category_share"], metric), use_container_width=True)

        tab_top, tab_cat, tab_daily, tab_alerts = st.tabs(["Top 10 Table", "Category Share", "Daily & Monthly", "Alerts (Low / Slow / Expiry)"])
        with tab_top:
            top_df = pd.DataFrame(
                [
                    {
                        "Rank": idx,
                        "Product": r["name"],
                        "Category": r["category"],
                        "Units Sold": r["units_sold"],
                        "Gross Revenue (INR)": float(r["revenue"]),
                    }
                    for idx, r in enumerate(top_list, start=1)
                ]
            )
            st.dataframe(top_df, use_container_width=True, hide_index=True)
            st.download_button("Export Top 10 CSV", _df_csv_bytes(top_df), "top_products.csv", "text/csv")

        with tab_cat:
            cat_df = pd.DataFrame(
                [
                    {
                        "Category": r["category"],
                        "Units Sold": r["units_sold"],
                        "Gross Revenue (INR)": float(r["revenue"]),
                        "Revenue Share (%)": r["revenue_share_pct"],
                        "Qty Share (%)": r["qty_share_pct"],
                    }
                    for r in report["category_share"]
                ]
            )
            st.dataframe(cat_df, use_container_width=True, hide_index=True)
            st.download_button("Export Category Share CSV", _df_csv_bytes(cat_df), "category_share.csv", "text/csv")

        with tab_daily:
            daily_df = pd.DataFrame(
                [
                    {
                        "Date": r["date"],
                        "Bills": r["bill_count"],
                        "Units": r["units_sold"],
                        "Revenue (INR)": float(r["revenue"]),
                    }
                    for r in reversed(report["daily_sales"])
                ]
            )
            monthly_df = pd.DataFrame(
                [
                    {
                        "Month": r["month"],
                        "Bills": r["bill_count"],
                        "Units": r["units_sold"],
                        "Revenue (INR)": float(r["revenue"]),
                    }
                    for r in report["monthly_sales"]
                ]
            )
            st.markdown("**Monthly Summary**")
            st.dataframe(monthly_df, use_container_width=True, hide_index=True)
            st.markdown("**Daily Summary**")
            st.dataframe(daily_df, use_container_width=True, hide_index=True)
            st.download_button("Export Daily Sales CSV", _df_csv_bytes(daily_df), "daily_sales.csv", "text/csv")

        with tab_alerts:
            a1, a2 = st.columns(2)
            with a1:
                st.markdown(f"**Low Stock ({len(report['alerts']['low_stock'])})**")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {"Product": p.name, "Supplier": p.supplier.name if p.supplier else "—", "Stock": p.stock_qty, "Reorder": p.reorder_level}
                            for p in report["alerts"]["low_stock"]
                        ]
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
                st.markdown(f"**Expired ({len(report['alerts']['expired'])})**")
                st.dataframe(
                    pd.DataFrame(
                        [{"Product": p.name, "Stock": p.stock_qty, "Expired On": p.expiry_date.isoformat()} for p in report["alerts"]["expired"]]
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
            with a2:
                st.markdown(f"**Slow-Moving <5 units / 30d ({len(report['alerts']['slow_moving'])})**")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {"Product": r["product"].name, "Category": r["product"].category, "Sold (30d)": r["units_sold_30d"], "Stock": r["product"].stock_qty}
                            for r in report["alerts"]["slow_moving"]
                        ]
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
                st.markdown(f"**Expiring Within 15 Days ({len(report['alerts']['expiring_soon'])})**")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {"Product": p.name, "Stock": p.stock_qty, "Expiry": p.expiry_date.isoformat(), "Days Left": p.days_to_expiry}
                            for p in report["alerts"]["expiring_soon"]
                        ]
                    ),
                    use_container_width=True,
                    hide_index=True,
                )


def render_csv_import():
    st.title("Bulk CSV Import (All-or-Nothing)")
    st.write("Every row is validated before saving. If **any** row has an error, **nothing is imported**.")

    sample_path = Path(__file__).resolve().parent / "sample_data" / "products_sample.csv"
    if sample_path.exists():
        st.download_button(
            "Download Sample CSV",
            data=sample_path.read_bytes(),
            file_name="products_sample.csv",
            mime="text/csv",
        )

    uploaded = st.file_uploader("Upload products CSV (UTF-8)", type=["csv"])
    if uploaded and st.button("Validate & Import", type="primary"):
        try:
            csv_text = uploaded.getvalue().decode("utf-8-sig")
        except UnicodeDecodeError:
            st.error("File must be valid UTF-8 CSV.")
            return

        with flask_app.app_context():
            lookup = {s.name.strip().lower(): s.supplier_id for s in Supplier.query.all()}
            valid_rows, errors = validate_products_csv(csv_text, lookup)
            if errors:
                st.error(f"Import cancelled — {len(errors)} error(s) found (0 products imported):")
                for err in errors:
                    st.write(f"- {err}")
            else:
                for row in valid_rows:
                    db.session.add(Product(**row, is_active=True))
                db.session.commit()
                st.success(f"Successfully imported {len(valid_rows)} product(s)!")


def main():
    _init_session()
    if not st.session_state["user_id"]:
        render_login()
        return

    _inject_styles()
    role = st.session_state["role"]
    is_admin = role == "admin"

    with st.sidebar:
        st.markdown(f"### 🥬 GreenLeaf Grocers")
        st.caption(f"Signed in as **{st.session_state['username']}** (`{role.upper()}`)")
        st.markdown("---")
        pages = (
            ["Dashboard", "POS Billing", "Products", "Suppliers", "Reports & Analytics", "CSV Import"]
            if is_admin
            else ["My Dashboard", "POS Billing"]
        )
        page = st.radio("Navigation", pages, label_visibility="collapsed")
        st.markdown("---")
        if st.button("Logout", use_container_width=True):
            st.session_state["user_id"] = None
            st.session_state["username"] = None
            st.session_state["role"] = None
            st.session_state["cart"] = {}
            st.session_state["last_sale_id"] = None
            st.rerun()

    if page == "Dashboard" and is_admin:
        render_admin_dashboard()
    elif page == "My Dashboard":
        render_cashier_dashboard()
    elif page == "POS Billing":
        render_pos_billing()
    elif page == "Products" and is_admin:
        render_products()
    elif page == "Suppliers" and is_admin:
        render_suppliers()
    elif page == "Reports & Analytics" and is_admin:
        render_reports()
    elif page == "CSV Import" and is_admin:
        render_csv_import()
    else:
        st.error("403 Forbidden: You do not have permission to view this page.")


if __name__ == "__main__":
    main()
