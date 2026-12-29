# Design and Implementation of a Transactional Inventory, Point-of-Sale Billing, and Analytics System for Small Retail Stores: A Case Study of GreenLeaf Grocers

**Author:** Student Project Team *(Python Developer / Computer Science)*  
**System:** GreenLeaf Grocers — Flask + SQLAlchemy + Streamlit Analytics Platform  
**Live Deployment:** https://greenleaf-grocers-kdva9dhmcnsiz3ynfvqdlf.streamlit.app/  
**Source Repository:** https://github.com/yashwanth16-web/greenleaf-grocers  
**Date:** December 2026

---

## Abstract

Small neighborhood grocery retailers frequently rely on paper registers and ad-hoc spreadsheets to manage stock, billing, and sales tracking. This manual workflow leads to stock-outs, unmonitored product expiry, arithmetic and floating-point billing errors, lack of cashier accountability, and zero visibility into daily revenue or product velocity. This paper presents **GreenLeaf Grocers**, a normalized, web-based Inventory & Sales Management System featuring a dual-interface architecture: a role-based **Flask** web application (Jinja2 + Bootstrap 5) for local counter operations and a cloud-deployed **Streamlit** analytics frontend sharing the same transactional backend. To eliminate IEEE 754 floating-point drift in Indian Rupee (INR) transactions, we introduce a custom SQLAlchemy `MoneyType` column that persists currency as exact integer **paise** while exposing quantized `Decimal` rupees to Python. Billing executes atomically within a single database transaction using conditional stock decrements (`stock_qty >= qty`), historical price snapshots, server-side expiry blocking, and automatic rollback on failure. Across a deterministic 180-day seeded evaluation dataset (`n = 560` bills, `56` SKUs, `7` categories, `7` suppliers, total revenue `Rs. 3,33,670.00`), the analytics engine identifies `11` low-stock SKUs, `4` expired items, `12` near-expiry SKUs, and `10` slow-moving products while maintaining a **100% pass rate across 16 automated `pytest` tests** on an isolated in-memory database.

**Keywords:** Retail Inventory Management, Transactional Billing, Exact Currency Arithmetic, Role-Based Access Control, Flask, SQLAlchemy, Streamlit, Retail Analytics, SQLite.

---

## 1. Introduction & Problem Statement

Micro- and small-scale grocery stores constitute a foundational segment of urban retail in India. Unlike enterprise supermarket chains equipped with commercial ERP suites, independent stores such as *GreenLeaf Grocers* commonly track inventory and daily receipts using paper registers and disconnected spreadsheets. This creates five recurring operational failures:

1. **Stock-outs of fast-moving staples** caused by the absence of automated reorder-level thresholds.
2. **Revenue loss and food-safety risk from expired stock**, since expiry dates are checked manually and expired products can still be rung up at the counter.
3. **Billing and rounding errors**, particularly when discounts are subtracted manually or when spreadsheet/program code relies on IEEE 754 binary floating-point numbers.
4. **No cashier accountability**, making it difficult to audit which staff member generated a given invoice.
5. **Lack of analytical visibility** into daily revenue trends, average bill value, best-selling SKUs, category mix, and slow-moving stock tying up shelf space.

Our objective is to design, implement, verify, and cloud-deploy a single maintainable, student-explainable web system solving all five problems without expensive enterprise licensing.

---

## 2. Related Work & Comparison with Existing Approaches

Conventional small-retail workflows fall into three categories: (a) paper ledgers, (b) spreadsheet templates, and (c) commercial cloud POS SaaS platforms. Table 1 compares these approaches against GreenLeaf Grocers.

| Capability | Paper Register | Spreadsheets | Commercial POS SaaS | **GreenLeaf Grocers (Proposed)** |
|---|---|---|---|---|
| Exact INR money (no float drift) | Manual | Partial (error-prone) | Yes | **Yes (`MoneyType` integer paise)** |
| Atomic multi-item stock update | No | No | Yes | **Yes (single SQL transaction)** |
| Expired-item billing block | No | No | Paid tier | **Yes (server-enforced)** |
| Role-based access (HTTP 403) | No | Weak | Yes | **Yes (Flask-Login + decorators)** |
| Bulk CSV import (all-or-nothing) | No | Manual copy | Varies | **Yes (row-numbered rollback)** |
| Interactive analytics + PDF bills | No | Static | Paid tier | **Yes (pandas + Plotly + ReportLab)** |
| Automated unit/integration tests | No | No | Closed source | **Yes (16/16 `pytest` passed)** |
| Software cost | Zero | Low | Recurring fee | **Open-source / Free Cloud** |

---

## 3. System Architecture (Dual-Interface Design)

GreenLeaf Grocers adopts a **layered dual-interface architecture** (Figure 1) that cleanly separates presentation from business rules and persistence:

![Figure 1: Dual-Interface System Architecture](figures/fig1_architecture.png)

- **Presentation Layer — Flask (`app/`)**: Built using the **application factory pattern** (`create_app`) and **6 Blueprints** (`auth`, `admin`, `products`, `suppliers`, `billing`, `reports`). Renders responsive Bootstrap 5 templates suitable for laptops and tablets, print-ready invoices (`@media print`), custom HTTP `403`/`404`/`500` error pages, and a locally bundled `plotly.min.js` (eliminating CDN failures and version mismatch).
- **Presentation Layer — Streamlit Cloud (`streamlit_app.py`)**: Because Streamlit Community Cloud executes Streamlit scripts rather than Flask WSGI servers, a companion Streamlit interface reuses **100% of the exact same ORM models, `MoneyType`, validation helpers, `pandas` analytics, and ReportLab PDF engine**, automatically seeding SQLite on first boot inside fresh cloud containers.
- **Business & Analytics Layer**: Encapsulates RBAC decorators (`app/utils/decorators.py`), exact currency math (`app/utils/money.py`), CSV row validation (`app/utils/validators.py`), `pandas` analytics (`app/reports/analytics.py`), and ReportLab invoice generation (`app/reports/pdf_bill.py`).
- **Persistence Layer**: 3NF-normalized SQLite database accessed through SQLAlchemy ORM with connection-level foreign-key enforcement (`PRAGMA foreign_keys = ON`) and indexed analytical columns.

---

## 4. Database Design & Exact Currency Arithmetic

### 4.1 Normalized Relational Schema (3NF)

Five tables eliminate data redundancy while maintaining historical fidelity (Table 2).

| Table | Primary Key | Foreign Keys | Key Constraints & Indexes | Purpose |
|---|---|---|---|---|
| `users` | `user_id` | — | `username UNIQUE`, `role IN ('admin','cashier')` | Staff accounts with salted password hashes |
| `suppliers` | `supplier_id` | — | `name UNIQUE`, non-null phone/email | Grocery vendor directory |
| `products` | `product_id` | `supplier_id` | `unit_price > 0`, `stock_qty >= 0`, `reorder_level >= 0` | Active/inactive SKUs (`is_active` soft delete) |
| `sales` | `sale_id` | `user_id` | `discount >= 0`, `total_amount >= 0`, **idx(`sale_date`)** | Customer bill header records |
| `sale_items` | `sale_item_id` | `sale_id`, `product_id` | `quantity > 0`, `price > 0`, **idx(`product_id`)** | Bill line items with price snapshot |

Three deliberate relational safeguards prevent historical corruption:
1. **`PRAGMA foreign_keys = ON`**: SQLite ignores foreign keys by default; a SQLAlchemy `Engine.connect` listener enforces them on every connection.
2. **Historical Price Snapshot (`sale_items.price`)**: Capturing `unit_price` at billing time ensures future price revisions never retroactively modify past invoices or revenue reports.
3. **Soft Deletion (`products.is_active`)**: Deleting a SKU sets `is_active = False`, hiding it from billing while keeping all linked `sale_items` intact.

### 4.2 Eliminating Floating-Point Errors with `MoneyType`

In IEEE 754 binary floating-point arithmetic, decimal fractions such as `0.10` and `0.20` have non-terminating binary representations (`0.1 + 0.2 = 0.30000000000000004`). Across hundreds of bills, such drift causes invoice mismatches and audit discrepancies.

Our custom SQLAlchemy `TypeDecorator` (`MoneyType`) stores every INR amount in SQLite as **exact integer paise** (`1 rupee = 100 paise`):

```text
p_paise = round_half_up(Decimal(rupees) * 100)
rupees  = Decimal(p_paise) / Decimal(100)   [quantized to 0.01]
```

This guarantees exact SQL `SUM()` and `CHECK` constraint comparisons in SQLite while exposing clean `Decimal` values to Python. Indian numbering format (`₹1,23,456.50`) is applied at display time, while ReportLab PDFs use `Rs. ` so built-in Helvetica never renders missing Unicode glyph squares.

---

## 5. Security, Access Control & Transactional Integrity

1. **Authentication & CSRF**: Passwords are stored exclusively as salted hashes via `werkzeug.security.generate_password_hash` and verified with `check_password_hash`. Every HTML form POST (including logout) is protected by `Flask-WTF` CSRF tokens; `next` redirect parameters are checked to prevent open-redirect attacks.
2. **Server-Side RBAC**: Hiding navbar links is purely cosmetic. Every admin endpoint uses `@admin_required`, returning HTTP `403 Forbidden` to cashiers. Bill view/PDF/CSV endpoints enforce `current_user.is_admin or sale.user_id == current_user.user_id`, blocking cashiers from accessing peers' invoices.
3. **Atomic Multi-Item Billing**: Rather than trusting client-side totals, the server recomputes prices from the database, merges duplicate product IDs, rejects zero/negative quantities, rejects expired/inactive SKUs, caps discounts to `[0, subtotal]`, and performs an atomic conditional update:
   ```sql
   UPDATE products
      SET stock_qty = stock_qty - :qty
    WHERE product_id = :pid AND is_active = 1 AND stock_qty >= :qty;
   ```
   If any item fails validation or affects `!= 1` row, `db.session.rollback()` reverts the entire bill and all prior stock decrements.
4. **All-or-Nothing CSV Import**: `validate_products_csv()` validates header columns, types, positive prices (≤2 decimals), integer stock, `YYYY-MM-DD` expiry dates, and supplier existence across **all** rows before writing to SQLite. If even one row is invalid, exact row numbers (`Row 2..N`) are returned and **zero** rows are inserted.

---

## 6. Analytics Methodology & KPI Formulations

Using `pandas` DataFrames constructed from exact integer-paise line totals, the reporting engine computes five core KPIs over any user-selected interval `[t_start, t_end]`:

- **Total Revenue**: $R = \sum_{s \in S} \text{total\_amount}_s$
- **Average Bill Value (ABV)**: $\text{ABV} = R / |S|$ (0 if $|S| = 0$)
- **Stock Turnover (Estimated)**: Because this store database maintains live stock counts rather than a historical daily restock ledger, opening stock is transparently estimated assuming no restocks during the window:
  $$\text{Opening}_{est} = \text{Closing} + U_{sold}, \quad \overline{I}_{est} = \frac{\text{Opening}_{est} + \text{Closing}}{2}, \quad \text{Turnover} = \frac{U_{sold}}{\overline{I}_{est}}$$
- **Low-Stock Item Count**: Active SKUs satisfying `stock_qty <= reorder_level`
- **Top Category Share (%)**: $\max_c (\text{Rev}_c / \sum_k \text{Rev}_k) \times 100$

Operational exception alerts run continuously: **Expired** (`expiry_date < today`), **Expiring Soon** (`today ≤ expiry_date ≤ today + 15 days`), and **Slow-Moving** (`< 5` units sold across the rolling 30-day window).

---

## 7. Empirical Results & Evaluation

Using a deterministic random seed (`SEED = 42` in `seed_data.py`), we populated **7 suppliers**, **56 realistic Indian grocery SKUs** across **7 categories**, **3 staff accounts** (1 admin, 2 cashiers), and **560 completed sales** spanning **180 days** (July–December 2026).

### 7.1 Overall KPI Summary

| Metric | Last 30 Days | Full 180 Days |
|---|---|---|
| Total Revenue | `Rs. 82,749.00` | `Rs. 3,33,670.00` |
| Total Discounts Given | `Rs. 660.00` | `Rs. 3,365.00` |
| Total Completed Bills | `158` | `560` |
| Total Units Sold | `798` | `2,949` |
| Average Bill Value | `Rs. 523.73` | `Rs. 595.84` |
| Closing Active Stock (Units) | `1,552` | `1,552` |
| Estimated Average Stock (Units) | `1,951.0` | `3,026.5` |
| Stock Turnover Ratio | `0.41×` | `0.97×` |
| Top Category (Revenue Share) | Grains & Pulses (`27.6%`) | Grains & Pulses (`27.9%`) |

### 7.2 Sales Trend Analysis

![Figure 2: Monthly Revenue, Bill Volume, and 60-Day Daily Sales Trend](figures/fig2_sales_trend.png)

Monthly sales expanded steadily from **40 bills (`Rs. 23,596.00`)** in July 2026 to **145 bills (`Rs. 87,542.00`)** in November and **151 bills (`Rs. 79,273.00`)** in December 2026 (Table 3). The 7-day rolling mean highlights steady late-quarter store growth while smoothing single-day variance.

| Month | Bills | Units Sold | Revenue (Rs.) |
|---|---|---|---|
| 2026-07 | 40 | 207 | `23,596.00` |
| 2026-08 | 51 | 328 | `41,201.00` |
| 2026-09 | 55 | 259 | `28,923.00` |
| 2026-10 | 118 | 612 | `73,135.00` |
| 2026-11 | 145 | 782 | `87,542.00` |
| 2026-12 | 151 | 761 | `79,273.00` |

### 7.3 Category Mix & Best Sellers

![Figure 3: Category Share (Revenue vs. Units) and Top 10 Products](figures/fig3_categories_top10.png)

Figure 3 exposes a classic grocery-retail divergence: **Fresh Produce** accounts for the **largest unit share (`18.9%`, 556 units)** yet the **smallest revenue share (`8.5%`, Rs. 28,788.00)** because produce items have lower unit prices. Conversely, **Grains & Pulses** leads revenue (`27.9%`, Rs. 94,020.00) with **Sona Masoori Rice (5 kg)** as the #1 SKU (`Rs. 25,920.00`), followed by **Extra Virgin Olive Oil (500ml)** (`Rs. 21,060.00`).

### 7.4 Inventory Health & Alert Engine

![Figure 4: Active Inventory Health Breakdown and 30-Day Velocity Distribution](figures/fig4_inventory_health.png)

The automated alert engine flagged **11 low-stock SKUs** (including 2 out-of-stock at `0`), **4 expired SKUs** (automatically blocked from billing), **12 SKUs expiring within 15 days**, and **10 slow-moving SKUs** selling fewer than 5 units over the last 30 days.

---

## 8. Software Verification & Automated Testing

An isolated `TestingConfig` (`sqlite:///:memory:`) executes **16 automated `pytest` tests** covering authentication, RBAC, duplicate constraints, exact decimal billing, discount boundaries, overselling rollback, negative/zero quantities, expired-item blocking, bill-ownership authorization, PDF/CSV downloads, atomic CSV import errors, soft-delete integrity, and reporting endpoints. All **16 tests passed (100%)** in `12.86s`–`20.07s`.

Live browser verification also caught and resolved a frontend script-ordering defect (`Plotly is not defined`) in the Flask app by bundling the exact version-matched `plotly.min.js` (v7.3.0) inside `<head>`, confirming **0 console errors** on both Flask (`http://127.0.0.1:5000`) and Streamlit (`http://127.0.0.1:8501`).

---

## 9. Cloud Deployment

The source code is version-controlled across meaningful stage commits on GitHub (`https://github.com/yashwanth16-web/greenleaf-grocers`, `main` branch) and deployed live on **Streamlit Community Cloud** (`https://greenleaf-grocers-kdva9dhmcnsiz3ynfvqdlf.streamlit.app/`). The Streamlit container auto-creates tables and invokes `seed_data.py` on startup when the database is empty.

---

## 10. Limitations & Future Scope

1. **Ephemeral SQLite on Free Cloud Containers**: Moving to managed PostgreSQL (e.g., Supabase or Neon) would persist transactions across container restarts.
2. **No Historical Stock-Movement Ledger**: Adding a `stock_movements` table for restocks and wastage would replace estimated average stock with exact stock turnover.
3. **Planned Optional Enhancements**: (a) 7-day rolling/ARIMA sales forecasting, (b) USB/camera barcode input at POS, (c) scheduled SMTP low-stock email alerts, and (d) Docker containerization.

---

## 11. Conclusion

GreenLeaf Grocers demonstrates that a lightweight, well-architected Python stack—Flask, SQLAlchemy, SQLite, `pandas`, Plotly, ReportLab, and Streamlit—can eliminate paper-register errors, prevent expired-stock billing, guarantee exact INR accounting via integer paise, enforce strict server-side role security, and deliver actionable retail analytics at zero software cost. The project achieves full functional parity across both local Flask operations and public Streamlit Cloud deployment, backed by a 100% passing automated test suite.

---

## References

1. Pallets Projects, *Flask Web Framework Documentation (v3.1)*, https://flask.palletsprojects.com/
2. SQLAlchemy Authors, *SQLAlchemy 2.0 ORM & Core Documentation*, https://docs.sqlalchemy.org/
3. IEEE Computer Society, *IEEE Standard for Floating-Point Arithmetic (IEEE 754-2019)*.
4. SQLite Consortium, *SQLite Foreign Key Support (`PRAGMA foreign_keys`)*, https://www.sqlite.org/foreignkeys.html
5. OWASP Foundation, *Cross-Site Request Forgery Prevention & Access Control Cheat Sheets*, https://cheatsheetseries.owasp.org/
6. McKinney, W., *Data Structures for Statistical Computing in Python (pandas)*, Proc. 9th Python in Science Conf., 2010.
7. Plotly Technologies Inc., *Collaborative Data Science & Interactive Graphing (Plotly.py)*, https://plotly.com/python/
8. ReportLab Europe Ltd., *ReportLab PDF Generation Toolkit User Guide*, https://www.reportlab.com/docs/
9. Snowflake Inc., *Streamlit Community Cloud Documentation*, https://docs.streamlit.io/
10. Krekel, H. et al., *pytest: Simple Powerful Testing with Python*, https://docs.pytest.org/
